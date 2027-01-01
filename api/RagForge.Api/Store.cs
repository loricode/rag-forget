using System.Text.Json;
using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.ChangeTracking;
using Microsoft.EntityFrameworkCore.Design;

namespace RagForge.Api;

/// <summary>Dónde se guardan las conversaciones. Los tests rápidos usan otro en memoria.</summary>
public interface IChatStore
{
    Task<List<ConversationSummary>> List(CancellationToken stop);
    Task<Conversation> Create(CancellationToken stop);
    Task<Conversation?> Find(Guid id, CancellationToken stop); // con sus turnos en orden
    Task<bool> Delete(Guid id, CancellationToken stop);
    Task Save(Conversation conversation, Turn turn, CancellationToken stop); // crea o actualiza el turno
    Task Remove(Turn turn, CancellationToken stop);
    Task Check(CancellationToken stop);
}

public class ChatDb(DbContextOptions<ChatDb> options) : DbContext(options)
{
    public const string Schema = "chat"; // separado de las tablas del índice, que son de Python

    public DbSet<Conversation> Conversations => Set<Conversation>();
    public DbSet<Turn> Turns => Set<Turn>();

    protected override void OnModelCreating(ModelBuilder model)
    {
        model.HasDefaultSchema(Schema);
        model.Entity<Conversation>(c =>
        {
            c.ToTable("conversations");
            c.Property(x => x.Id).ValueGeneratedNever();
            c.HasMany(x => x.Turns).WithOne().HasForeignKey(t => t.ConversationId).OnDelete(DeleteBehavior.Cascade);
            c.HasIndex(x => x.UpdatedAt);
        });
        model.Entity<Turn>(t =>
        {
            t.ToTable("turns");
            t.Property(x => x.Id).ValueGeneratedNever();
            t.Property(x => x.Status).HasConversion<string>();
            t.Property(x => x.Sources).HasColumnType("jsonb").HasConversion(
                list => JsonSerializer.Serialize(list, JsonSerializerOptions.Default),
                json => JsonSerializer.Deserialize<List<Source>>(json, JsonSerializerOptions.Default)!,
                new ValueComparer<List<Source>>((a, b) => a!.SequenceEqual(b!), list => list.Count, list => list.ToList()));
        });
    }

    public static void Configure(DbContextOptionsBuilder options, string connection) =>
        options.UseNpgsql(connection, pg => pg.MigrationsHistoryTable("__EFMigrationsHistory", Schema));
}

/// <summary>Solo para `dotnet ef`, que crea las migraciones sin arrancar la API.</summary>
public class ChatDbFactory : IDesignTimeDbContextFactory<ChatDb>
{
    public ChatDb CreateDbContext(string[] args)
    {
        var options = new DbContextOptionsBuilder<ChatDb>();
        ChatDb.Configure(options, "Host=127.0.0.1");
        return new ChatDb(options.Options);
    }
}

public class PostgresChatStore(IDbContextFactory<ChatDb> factory) : IChatStore
{
    private readonly SemaphoreSlim _gate = new(1, 1);
    private bool _ready;

    /// <summary>Crea o actualiza las tablas la primera vez. No al arrancar: la base puede encenderse más tarde.</summary>
    private async Task<ChatDb> Open(CancellationToken stop)
    {
        var db = await factory.CreateDbContextAsync(stop);
        if (_ready) return db;
        await _gate.WaitAsync(stop);
        try
        {
            if (!_ready)
            {
                await db.Database.MigrateAsync(stop);
                // Si la API se cerró a mitad de una respuesta, ese turno ya no va a terminar.
                await db.Turns.Where(t => t.Status == TurnStatus.Pending)
                    .ExecuteUpdateAsync(t => t.SetProperty(x => x.Status, TurnStatus.Interrupted), stop);
                _ready = true;
            }
            return db;
        }
        catch
        {
            await db.DisposeAsync();
            throw;
        }
        finally
        {
            _gate.Release();
        }
    }

    public async Task<List<ConversationSummary>> List(CancellationToken stop)
    {
        await using var db = await Open(stop);
        return await db.Conversations.OrderByDescending(c => c.UpdatedAt)
            .Select(c => new ConversationSummary(c.Id, c.Title, c.UpdatedAt)).ToListAsync(stop);
    }

    public async Task<Conversation> Create(CancellationToken stop)
    {
        await using var db = await Open(stop);
        var conversation = new Conversation();
        db.Add(conversation);
        await db.SaveChangesAsync(stop);
        return conversation;
    }

    public async Task<Conversation?> Find(Guid id, CancellationToken stop)
    {
        await using var db = await Open(stop);
        return await db.Conversations.AsNoTracking()
            .Include(c => c.Turns.OrderBy(t => t.CreatedAt).ThenBy(t => t.Id))
            .SingleOrDefaultAsync(c => c.Id == id, stop);
    }

    public async Task<bool> Delete(Guid id, CancellationToken stop)
    {
        await using var db = await Open(stop);
        return await db.Conversations.Where(c => c.Id == id).ExecuteDeleteAsync(stop) > 0; // y sus turnos, en cascada
    }

    public async Task Save(Conversation conversation, Turn turn, CancellationToken stop)
    {
        await using var db = await Open(stop);
        await using var transaction = await db.Database.BeginTransactionAsync(stop);
        conversation.UpdatedAt = DateTimeOffset.UtcNow;
        var found = await db.Conversations.Where(c => c.Id == conversation.Id).ExecuteUpdateAsync(c => c
            .SetProperty(x => x.Title, conversation.Title).SetProperty(x => x.UpdatedAt, conversation.UpdatedAt), stop);
        if (found == 0) return; // la borraron mientras se respondía
        db.Entry(turn).State = await db.Turns.AnyAsync(t => t.Id == turn.Id, stop) ? EntityState.Modified : EntityState.Added;
        await db.SaveChangesAsync(stop);
        await transaction.CommitAsync(stop);
    }

    public async Task Remove(Turn turn, CancellationToken stop)
    {
        await using var db = await Open(stop);
        await db.Turns.Where(t => t.Id == turn.Id).ExecuteDeleteAsync(stop);
    }

    public async Task Check(CancellationToken stop)
    {
        await using var db = await Open(stop);
        await db.Database.ExecuteSqlRawAsync("SELECT 1", stop);
    }
}
