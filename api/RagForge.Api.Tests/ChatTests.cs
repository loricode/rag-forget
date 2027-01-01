using System.Net;
using System.Net.Http.Json;
using System.Text;
using System.Text.Json;
using Npgsql;
using Xunit;

namespace RagForge.Api.Tests;

public class ChatTests : IDisposable
{
    private readonly ChatApp _app = new();
    private readonly HttpClient _http;
    private static CancellationToken Stop => TestContext.Current.CancellationToken;

    public ChatTests() => _http = _app.CreateClient();
    public void Dispose() => _app.Dispose();

    private async Task<string> NewConversation() =>
        (await (await _http.PostAsync("/api/conversations", null, Stop)).Content.ReadFromJsonAsync<JsonElement>(Stop)).GetProperty("id").GetString()!;

    private Task<HttpResponseMessage> Ask(string id, object body) => _http.SendAsync(
        new HttpRequestMessage(HttpMethod.Post, $"/api/conversations/{id}/turns") { Content = JsonContent.Create(body) },
        HttpCompletionOption.ResponseHeadersRead, Stop);

    private async Task<JsonElement[]> Turns(string id) =>
        [.. (await _http.GetFromJsonAsync<JsonElement>($"/api/conversations/{id}", Stop)).GetProperty("turns").EnumerateArray()];

    private static List<(string Name, JsonElement Data)> Events(string text) => text.Trim().Split("\n\n").Select(block =>
    {
        var lines = block.Split('\n');
        return (lines[0]["event: ".Length..], JsonSerializer.Deserialize<JsonElement>(lines[1]["data: ".Length..]));
    }).ToList();

    private async Task<List<(string Name, JsonElement Data)>> Complete(string id, object body, string answer = "Usa UDP [1]")
    {
        _app.Engine.Next();
        await _app.Engine.Reply(answer, 1);
        return Events(await (await Ask(id, body)).Content.ReadAsStringAsync(Stop));
    }

    /// <summary>El guardado tras cortar la conexión ocurre después: hay que darle un momento.</summary>
    private async Task<JsonElement> LastTurnWith(string id, string status)
    {
        for (var i = 0; i < 200; i++)
        {
            if (await Turns(id) is [.., var last] && last.GetProperty("status").GetString() == status) return last;
            await Task.Delay(20, Stop);
        }
        throw new TimeoutException($"Ningún turno llegó a {status}");
    }

    [Fact]
    public async Task The_answer_is_forwarded_and_saved()
    {
        var id = await NewConversation();
        var events = await Complete(id, new { question = " ¿red? " });
        Assert.Equal(["turn", "sources", "token", "done"], events.Select(e => e.Name));
        var turn = Assert.Single(await Turns(id));
        Assert.Equal("¿red?", turn.GetProperty("question").GetString());
        Assert.Equal(events[^1].Data.GetProperty("text").GetString(), turn.GetProperty("answer").GetString());
        Assert.Equal("complete", turn.GetProperty("status").GetString());
        Assert.Equal("a.md", turn.GetProperty("sources")[0].GetProperty("path").GetString());
        Assert.Equal(1, turn.GetProperty("cited")[0].GetInt32());
        var listed = await _http.GetFromJsonAsync<JsonElement>("/api/conversations", Stop);
        Assert.Equal("¿red?", listed[0].GetProperty("title").GetString());
    }

    [Fact]
    public async Task Text_arrives_before_the_answer_ends()
    {
        var response = await Ask(await NewConversation(), new { question = "¿red?" });
        await _app.Engine.Send("token", new { text = "Usa" });
        using var reader = new StreamReader(await response.Content.ReadAsStreamAsync(Stop));
        string? line;
        while ((line = await reader.ReadLineAsync(Stop)) != "event: token") Assert.NotNull(line);
        Assert.Contains("Usa", await reader.ReadLineAsync(Stop));
    }

    [Fact]
    public async Task The_previous_turn_is_sent_only_when_asked()
    {
        var id = await NewConversation();
        await Complete(id, new { question = "uno", followsUp = true }); // todavía no hay nada que seguir
        await Complete(id, new { question = "dos" });
        await Complete(id, new { question = "tres", followsUp = true }, "3");
        var previous = _app.Engine.Requests.Select(r => r.GetProperty("previous")).ToList();
        Assert.Equal([JsonValueKind.Null, JsonValueKind.Null, JsonValueKind.Object], previous.Select(p => p.ValueKind));
        Assert.Equal("dos", previous[2].GetProperty("question").GetString());
        Assert.Equal([false, false, true], (await Turns(id)).Select(t => t.GetProperty("followsUp").GetBoolean()));
    }

    [Fact]
    public async Task Stopping_cancels_the_model_and_keeps_the_text()
    {
        var id = await NewConversation();
        await Complete(id, new { question = "completa" });
        _app.Engine.Next();
        var response = await Ask(id, new { question = "¿red?" });
        await _app.Engine.Send("token", new { text = "A medias" });
        using (var reader = new StreamReader(await response.Content.ReadAsStreamAsync(Stop)))
            while (await reader.ReadLineAsync(Stop) != "event: token") { }
        response.Dispose();
        var turn = await LastTurnWith(id, "interrupted");
        Assert.Equal("A medias", turn.GetProperty("answer").GetString());
        await _app.Engine.Closed.Task.WaitAsync(TimeSpan.FromSeconds(5), Stop);
        // El sitio queda libre, y como turno anterior se usa el último completo, no el interrumpido.
        await Complete(id, new { question = "otra", followsUp = true });
        Assert.Equal("completa", _app.Engine.Requests[^1].GetProperty("previous").GetProperty("question").GetString());
    }

    [Fact]
    public async Task A_second_question_is_rejected_while_answering()
    {
        var id = await NewConversation();
        var first = await Ask(id, new { question = "uno" });
        var second = await Ask(id, new { question = "dos" });
        Assert.Equal(HttpStatusCode.TooManyRequests, second.StatusCode);
        Assert.Contains("Espera", await second.Content.ReadAsStringAsync(Stop));
        await _app.Engine.Reply("bien [1]", 1);
        Assert.Equal("done", Events(await first.Content.ReadAsStringAsync(Stop))[^1].Name);
        Assert.Single(await Turns(id)); // la rechazada no se guarda
    }

    [Fact]
    public async Task Restart_discards_what_was_written()
    {
        var id = await NewConversation();
        await _app.Engine.Send("token", new { text = "[1]" });
        await _app.Engine.Send("restart", new { });
        await _app.Engine.Send("token", new { text = "Usa" });
        _app.Engine.End(); // se corta antes de «done»
        var events = Events(await (await Ask(id, new { question = "¿red?" })).Content.ReadAsStringAsync(Stop));
        Assert.Equal("error", events[^1].Name);
        var turn = Assert.Single(await Turns(id));
        Assert.Equal(("Usa", "failed"), (turn.GetProperty("answer").GetString(), turn.GetProperty("status").GetString()));
    }

    [Fact]
    public async Task A_failed_question_is_kept_and_can_be_repeated()
    {
        var id = await NewConversation();
        await _app.Engine.Send("error", new { message = "No puedo conectar con Ollama." });
        var events = Events(await (await Ask(id, new { question = "¿red?" })).Content.ReadAsStringAsync(Stop));
        Assert.Equal("No puedo conectar con Ollama.", events[^1].Data.GetProperty("message").GetString());
        var failed = Assert.Single(await Turns(id));
        Assert.Equal("No puedo conectar con Ollama.", failed.GetProperty("error").GetString());

        await Complete(id, new { retry = failed.GetProperty("id").GetString() });
        var turn = Assert.Single(await Turns(id));
        Assert.Equal(("¿red?", "complete"), (turn.GetProperty("question").GetString(), turn.GetProperty("status").GetString()));
        var again = await Ask(id, new { retry = turn.GetProperty("id").GetString() });
        Assert.Equal(HttpStatusCode.Conflict, again.StatusCode); // una respuesta buena no se sustituye
    }

    [Fact]
    public async Task Python_problems_are_explained()
    {
        var id = await NewConversation();
        _app.Engine.Down = true;
        var down = Events(await (await Ask(id, new { question = "a" })).Content.ReadAsStringAsync(Stop));
        Assert.Contains("ragforge serve", down[^1].Data.GetProperty("message").GetString());
        (_app.Engine.Down, _app.Engine.Status, _app.Engine.Body) = (false, HttpStatusCode.TooManyRequests, """{"message":"Ocupado"}""");
        var busy = Events(await (await Ask(id, new { question = "a" })).Content.ReadAsStringAsync(Stop));
        Assert.Equal("Ocupado", busy[^1].Data.GetProperty("message").GetString());
    }

    [Theory]
    [InlineData("""{"question":"  "}""", "application/json", 400)]
    [InlineData("""{}""", "application/json", 400)]
    [InlineData("""{""", "application/json", 400)]
    [InlineData("""{"question":"a"}""", "text/plain", 404)] // esa ruta solo existe para JSON
    public async Task Bad_questions_never_reach_the_model(string body, string type, int status)
    {
        var id = await NewConversation();
        var response = await _http.PostAsync($"/api/conversations/{id}/turns", new StringContent(body, Encoding.UTF8, type), Stop);
        Assert.Equal(status, (int)response.StatusCode);
        Assert.NotEmpty((await response.Content.ReadFromJsonAsync<Problem>(Stop))!.Message);
        Assert.Empty(_app.Engine.Requests);
        Assert.Empty(await Turns(id));
    }

    [Fact]
    public async Task Long_questions_are_rejected()
    {
        var response = await Ask(await NewConversation(), new { question = new string('a', Answering.MaxQuestion + 1) });
        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
    }

    [Fact]
    public async Task Deleted_conversations_are_gone()
    {
        var id = await NewConversation();
        Assert.Equal(HttpStatusCode.NoContent, (await _http.DeleteAsync($"/api/conversations/{id}", Stop)).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await _http.DeleteAsync($"/api/conversations/{id}", Stop)).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await _http.GetAsync($"/api/conversations/{id}", Stop)).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await Ask(id, new { question = "a" })).StatusCode);
    }

    [Theory]
    [InlineData("Origin", "https://mala.example", 403)]
    [InlineData("Origin", "http://localhost:3000", 403)] // otra web de este mismo equipo
    [InlineData("Origin", "null", 403)]
    [InlineData("Host", "mala.example", 403)]
    [InlineData("Origin", "http://localhost", 200)]
    public async Task Other_web_pages_are_rejected(string header, string value, int status)
    {
        var request = new HttpRequestMessage(HttpMethod.Post, "/api/conversations");
        request.Headers.TryAddWithoutValidation(header, value);
        Assert.Equal(status, (int)(await _http.SendAsync(request, Stop)).StatusCode);
        var saved = await _http.GetFromJsonAsync<JsonElement>("/api/conversations", Stop);
        Assert.Equal(status == 200 ? 1 : 0, saved.GetArrayLength());
    }

    [Fact]
    public async Task Internal_details_are_not_shown()
    {
        _app.Store.Failure = new InvalidOperationException(@"C:\Users\alguien Password=secreta");
        var response = await _http.GetAsync("/api/conversations", Stop);
        Assert.Equal(HttpStatusCode.InternalServerError, response.StatusCode);
        Assert.DoesNotContain("secreta", await response.Content.ReadAsStringAsync(Stop));
        _app.Store.Failure = new InvalidOperationException("transitorio", new NpgsqlException("127.0.0.1"));
        response = await _http.GetAsync("/api/conversations", Stop);
        Assert.Equal(HttpStatusCode.ServiceUnavailable, response.StatusCode);
        Assert.Contains("docker compose up", await response.Content.ReadAsStringAsync(Stop));
    }

    [Fact]
    public async Task Health_lists_what_is_missing()
    {
        _app.Engine.Body = """{"checks":[{"name":"index","ok":false,"help":"Ejecuta: python -m ragforge index"},{"name":"model","ok":true,"help":""}]}""";
        _app.Store.Failure = new NpgsqlException("apagada");
        var health = await _http.GetFromJsonAsync<JsonElement>("/api/health", Stop);
        Assert.False(health.GetProperty("ready").GetBoolean());
        var problems = health.GetProperty("problems").EnumerateArray().Select(p => p.GetString()!).ToList();
        Assert.Equal(2, problems.Count);
        Assert.Contains("docker compose", problems[0]);
        Assert.Contains("ragforge index", problems[1]);
    }
}
