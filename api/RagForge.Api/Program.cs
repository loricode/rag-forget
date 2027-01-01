using System.Text.Json.Serialization;
using Microsoft.AspNetCore.Diagnostics;
using Npgsql;
using RagForge.Api;

var builder = WebApplication.CreateBuilder(args);

// Las mismas variables que usa Python para la base de datos.
var connection = new NpgsqlConnectionStringBuilder
{
    Host = "127.0.0.1",
    Port = builder.Configuration.GetValue("RAG_DB_PORT", 5433),
    Username = "ragforge",
    Password = builder.Configuration["RAG_DB_PASSWORD"] ?? "ragforge",
    Database = "ragforge",
    Timeout = 5,
};
builder.Services.AddDbContextFactory<ChatDb>(options => ChatDb.Configure(options, connection.ConnectionString));
builder.Services.AddSingleton<IChatStore, PostgresChatStore>();
builder.Services.AddSingleton<AnswerSlot>();
builder.Services.AddScoped<Answering>();
builder.Services.AddHttpClient<EngineClient>(http =>
{
    http.BaseAddress = new Uri(builder.Configuration["Engine"]!);
    http.Timeout = Timeout.InfiniteTimeSpan; // una respuesta puede tardar minutos; el usuario puede detenerla
});
builder.Services.ConfigureHttpJsonOptions(json =>
    json.SerializerOptions.Converters.Add(new JsonStringEnumConverter(System.Text.Json.JsonNamingPolicy.CamelCase)));
// Así los errores de formato pasan por nuestro mensaje, también fuera de desarrollo.
builder.Services.Configure<RouteHandlerOptions>(routes => routes.ThrowOnBadRequest = true);

var app = builder.Build();

app.UseExceptionHandler(errors => errors.Run(async http =>
{
    var error = http.Features.Get<IExceptionHandlerFeature>()?.Error;
    var (status, message) = error switch
    {
        BadHttpRequestException bad => (bad.StatusCode, "La petición no es válida"),
        _ when IsDatabase(error) => (503, Messages.Database),
        _ => (500, "Error interno. Mira la consola de la API."),
    };
    http.Response.StatusCode = status;
    await http.Response.WriteAsJsonAsync(new Problem(message));
}));

// Escuchar solo en 127.0.0.1 no basta: cualquier web abierta en el navegador puede enviar peticiones a localhost.
app.Use(async (http, next) =>
{
    var host = http.Request.Host;
    var origin = http.Request.Headers.Origin.ToString();
    if (host.Host is not ("localhost" or "127.0.0.1") || (origin != "" && origin != $"http://{host}"))
    {
        http.Response.StatusCode = 403;
        await http.Response.WriteAsJsonAsync(new Problem("Acceso no permitido"));
        return;
    }
    // Aunque un archivo indexado tuviera código malicioso, el navegador no lo ejecutaría.
    http.Response.Headers.ContentSecurityPolicy = "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'";
    http.Response.Headers.XContentTypeOptions = "nosniff";
    await next();
});
app.UseDefaultFiles();
app.UseStaticFiles(); // el chat ya compilado, en wwwroot

var api = app.MapGroup("/api");
api.MapGet("/conversations", (IChatStore store, CancellationToken stop) => store.List(stop));
api.MapPost("/conversations", async (IChatStore store, CancellationToken stop) => await store.Create(stop));
api.MapGet("/conversations/{id:guid}", async (Guid id, IChatStore store, CancellationToken stop) =>
    await store.Find(id, stop) is { } found ? Results.Ok(found) : NotFound());
api.MapDelete("/conversations/{id:guid}", async (Guid id, IChatStore store, CancellationToken stop) =>
    await store.Delete(id, stop) ? Results.NoContent() : NotFound());
api.MapPost("/conversations/{id:guid}/turns", (Guid id, AskRequest ask, Answering answering, HttpContext http) =>
    answering.Handle(id, ask, http));
api.MapGet("/health", async (IChatStore store, EngineClient engine, CancellationToken stop) =>
{
    var problems = new List<string>();
    try
    {
        await store.Check(stop);
    }
    catch (Exception e) when (IsDatabase(e))
    {
        problems.Add(Messages.Database);
    }
    try
    {
        var health = await engine.Health(stop);
        problems.AddRange(health.GetProperty("checks").EnumerateArray()
            .Where(c => !c.GetProperty("ok").GetBoolean()).Select(c => c.GetProperty("help").GetString()!));
    }
    catch (EngineException e)
    {
        problems.Add(e.Message);
    }
    return new { Ready = problems.Count == 0, Problems = problems.Distinct() };
});
api.MapFallback(() => Results.Json(new Problem("No existe"), statusCode: 404));

app.Run();

static IResult NotFound() => Results.Json(new Problem("Esa conversación no existe"), statusCode: 404);

static bool IsDatabase(Exception? e) => e is NpgsqlException || e?.InnerException is { } inner && IsDatabase(inner);

internal static class Messages
{
    public const string Database = "No puedo conectar con PostgreSQL. Arráncalo con: docker compose up -d --wait";
}

public partial class Program; // para los tests
