using System.IO.Pipelines;
using System.Net;
using System.Net.Http.Json;
using System.Text;
using System.Text.Json;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.AspNetCore.TestHost;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging;

namespace RagForge.Api.Tests;

/// <summary>El servicio de Python simulado: el test decide qué envía y cuándo.</summary>
public class FakeEngine : HttpMessageHandler
{
    private Pipe _pipe = new();
    public List<JsonElement> Requests { get; } = [];
    public HttpStatusCode Status { get; set; } = HttpStatusCode.OK;
    public string Body { get; set; } = "{}";
    public bool Down { get; set; }
    public TaskCompletionSource Closed { get; private set; } = new(TaskCreationOptions.RunContinuationsAsynchronously);

    public async Task Send(string name, object data)
    {
        await _pipe.Writer.WriteAsync(Encoding.UTF8.GetBytes($"event: {name}\ndata: {JsonSerializer.Serialize(data)}\n\n"));
    }

    public void End() => _pipe.Writer.Complete();

    /// <summary>Una respuesta normal, completa.</summary>
    public async Task Reply(string text, params int[] cited)
    {
        await Send("sources", new { sources = new[] { new { n = 1, path = "a.md", start = 1, end = 9, text = "uno" } } });
        await Send("token", new { text });
        await Send("done", new { text, cited, invalid = Array.Empty<int>(), empty = false, search_seconds = 1.0, seconds = 2.5 });
        End();
    }

    protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken stop)
    {
        if (Down) throw new HttpRequestException("rechazada");
        if (request.Method == HttpMethod.Get || Status != HttpStatusCode.OK)
            return new HttpResponseMessage(Status) { Content = new StringContent(Body, Encoding.UTF8, "application/json") };
        if (request.Content!.Headers.ContentLength is null) throw new InvalidOperationException("Python necesita el tamaño");
        Requests.Add(await request.Content!.ReadFromJsonAsync<JsonElement>(stop));
        var stream = new ClosingStream(_pipe.Reader.AsStream(), Closed);
        return new HttpResponseMessage { Content = new StreamContent(stream) };
    }

    public void Next() => (_pipe, Closed) = (new Pipe(), new(TaskCreationOptions.RunContinuationsAsynchronously));

    private class ClosingStream(Stream inner, TaskCompletionSource closed) : Stream
    {
        public override ValueTask<int> ReadAsync(Memory<byte> buffer, CancellationToken stop = default) => inner.ReadAsync(buffer, stop);
        public override Task<int> ReadAsync(byte[] buffer, int offset, int count, CancellationToken stop) => inner.ReadAsync(buffer, offset, count, stop);
        protected override void Dispose(bool disposing) { closed.TrySetResult(); base.Dispose(disposing); }
        public override bool CanRead => true;
        public override bool CanSeek => false;
        public override bool CanWrite => false;
        public override long Length => throw new NotSupportedException();
        public override long Position { get => throw new NotSupportedException(); set => throw new NotSupportedException(); }
        public override void Flush() { }
        public override int Read(byte[] buffer, int offset, int count) => inner.Read(buffer, offset, count);
        public override long Seek(long offset, SeekOrigin origin) => throw new NotSupportedException();
        public override void SetLength(long value) => throw new NotSupportedException();
        public override void Write(byte[] buffer, int offset, int count) => throw new NotSupportedException();
    }
}

/// <summary>Conversaciones en memoria. Guarda copias, como una base de datos.</summary>
public class MemoryStore : IChatStore
{
    private readonly Dictionary<Guid, Conversation> _all = [];
    public Exception? Failure { get; set; }

    private static Conversation Copy(Conversation c) => JsonSerializer.Deserialize<Conversation>(JsonSerializer.Serialize(c))!;

    public Task<List<ConversationSummary>> List(CancellationToken stop) => Do(() =>
        _all.Values.OrderByDescending(c => c.UpdatedAt).Select(c => new ConversationSummary(c.Id, c.Title, c.UpdatedAt)).ToList());
    public Task<Conversation> Create(CancellationToken stop) => Do(() =>
    {
        var created = new Conversation();
        _all[created.Id] = Copy(created);
        return created;
    });
    public Task<Conversation?> Find(Guid id, CancellationToken stop) => Do(() => _all.TryGetValue(id, out var c) ? Copy(c) : null);
    public Task<bool> Delete(Guid id, CancellationToken stop) => Do(() => _all.Remove(id));
    public Task Save(Conversation conversation, Turn turn, CancellationToken stop) => Do(() =>
    {
        if (!_all.TryGetValue(conversation.Id, out var mine)) return 0;
        mine.Title = conversation.Title;
        mine.Turns.RemoveAll(t => t.Id == turn.Id);
        mine.Turns.Add(JsonSerializer.Deserialize<Turn>(JsonSerializer.Serialize(turn))!);
        return 1;
    });
    public Task Remove(Turn turn, CancellationToken stop) => Do(() => _all[turn.ConversationId].Turns.RemoveAll(t => t.Id == turn.Id));
    public Task Check(CancellationToken stop) => Do(() => 0);

    private Task<T> Do<T>(Func<T> action)
    {
        if (Failure is not null) return Task.FromException<T>(Failure);
        lock (_all) return Task.FromResult(action());
    }
}

public class ChatApp : WebApplicationFactory<Program>
{
    public FakeEngine Engine { get; } = new();
    public MemoryStore Store { get; } = new();

    protected override void ConfigureWebHost(IWebHostBuilder builder)
    {
        builder.UseEnvironment("Production"); // como se usa de verdad: los errores no enseñan detalles
        builder.ConfigureLogging(logs => logs.ClearProviders()); // los fallos simulados llenarían la consola
        builder.ConfigureTestServices(services =>
        {
            services.AddSingleton<IChatStore>(Store);
            services.AddHttpClient<EngineClient>().ConfigurePrimaryHttpMessageHandler(() => Engine);
        });
    }
}
