using Microsoft.EntityFrameworkCore;
using Npgsql;
using Xunit;

namespace RagForge.Api.Tests;

/// <summary>Con la base de datos en marcha: dotnet test --explicit only. Usan una base propia.</summary>
public class PostgresTests : IAsyncLifetime
{
    private const string Name = "ragforge_chat_test";
    private static readonly string Connection =
        $"Host=127.0.0.1;Port={Environment.GetEnvironmentVariable("RAG_DB_PORT") ?? "5433"};Username=ragforge;" +
        $"Password={Environment.GetEnvironmentVariable("RAG_DB_PASSWORD") ?? "ragforge"};Database=";
    private static CancellationToken Stop => TestContext.Current.CancellationToken;

    private class Factory : IDbContextFactory<ChatDb>
    {
        public ChatDb CreateDbContext()
        {
            var options = new DbContextOptionsBuilder<ChatDb>();
            ChatDb.Configure(options, Connection + Name);
            return new ChatDb(options.Options);
        }
    }

    private static async Task<object?> Sql(string sql, string database = Name)
    {
        await using var db = new NpgsqlConnection(Connection + database);
        await db.OpenAsync(Stop);
        await using var command = new NpgsqlCommand(sql, db);
        return await command.ExecuteScalarAsync(Stop);
    }

    public async ValueTask InitializeAsync()
    {
        await Sql($"DROP DATABASE IF EXISTS {Name} WITH (FORCE)", "ragforge");
        await Sql($"CREATE DATABASE {Name}", "ragforge");
        await Sql("CREATE TABLE chunks (id int); INSERT INTO chunks VALUES (1), (2)"); // como la del índice
    }

    public async ValueTask DisposeAsync()
    {
        NpgsqlConnection.ClearAllPools();
        await Sql($"DROP DATABASE {Name} WITH (FORCE)", "ragforge");
    }

    [Fact(Explicit = true)]
    public async Task Conversations_survive_a_restart_with_their_sources()
    {
        var store = new PostgresChatStore(new Factory());
        var conversation = await store.Create(Stop);
        conversation.Title = "¿red?";
        var turn = new Turn
        {
            ConversationId = conversation.Id, Question = "¿red?", Answer = "ENet [1]", Status = TurnStatus.Complete,
            Sources = [new Source(1, "a.md", 1, 9, "usa \"ENet\" ñ")], Cited = [1], Invalid = [7], Seconds = 1.5,
        };
        await store.Save(conversation, turn, Stop);
        var pending = new Turn { ConversationId = conversation.Id, Question = "¿y eso?" };
        await store.Save(conversation, pending, Stop);

        var found = (await new PostgresChatStore(new Factory()).Find(conversation.Id, Stop))!; // otra API
        Assert.Equal("¿red?", found.Title);
        Assert.Equal(["¿red?", "¿y eso?"], found.Turns.Select(t => t.Question));
        Assert.Equal(turn.Sources, found.Turns[0].Sources);
        Assert.Equal("1 7", $"{found.Turns[0].Cited.Single()} {found.Turns[0].Invalid.Single()}");
        Assert.Equal(TurnStatus.Interrupted, found.Turns[1].Status); // se cerró sin terminar
    }

    [Fact(Explicit = true)]
    public async Task Saving_twice_updates_and_deleting_removes_everything()
    {
        var store = new PostgresChatStore(new Factory());
        var conversation = await store.Create(Stop);
        var turn = new Turn { ConversationId = conversation.Id, Question = "a" };
        await store.Save(conversation, turn, Stop);
        (turn.Status, turn.Answer, turn.Sources) = (TurnStatus.Complete, "b", [new Source(1, "x", 1, 1, "y")]);
        await store.Save(conversation, turn, Stop);
        var saved = Assert.Single((await store.Find(conversation.Id, Stop))!.Turns);
        Assert.Equal(("b", 1), (saved.Answer, saved.Sources.Count));

        Assert.True(await store.Delete(conversation.Id, Stop));
        Assert.Equal(0L, await Sql("SELECT count(*) FROM chat.turns"));
        await store.Save(conversation, turn, Stop); // borrada mientras se respondía: no falla ni reaparece
        Assert.Null(await store.Find(conversation.Id, Stop));
    }

    [Fact(Explicit = true)]
    public async Task The_index_tables_are_not_touched()
    {
        await new PostgresChatStore(new Factory()).Check(Stop);
        Assert.Equal(2L, await Sql("SELECT count(*) FROM public.chunks"));
        Assert.Equal(1L, await Sql("SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'"));
    }
}
