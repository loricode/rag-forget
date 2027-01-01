using System.Net;
using System.Net.ServerSentEvents;
using System.Runtime.CompilerServices;
using System.Text;
using System.Text.Json;

namespace RagForge.Api;

/// <summary>Un fallo que el usuario puede entender.</summary>
public class EngineException(string message, Exception? inner = null) : Exception(message, inner);

public record EngineEvent(string Name, JsonElement Data);

/// <summary>Habla con el servicio de Python, que busca y responde.</summary>
public class EngineClient(HttpClient http)
{
    private const string Down = "El servicio de Python no responde. Arráncalo con: python -m ragforge serve";

    /// <summary>Los eventos según llegan. Al cancelar se corta la conexión y el modelo deja de escribir.</summary>
    public async IAsyncEnumerable<EngineEvent> Answer(string question, Turn? previous,
        [EnumeratorCancellation] CancellationToken stop)
    {
        var body = new { question, previous = previous is null ? null : new { question = previous.Question, answer = previous.Answer } };
        // Como texto y no con JsonContent, que no indica el tamaño: el servidor de Python lo necesita.
        using var content = new StringContent(JsonSerializer.Serialize(body), Encoding.UTF8, "application/json");
        using var request = new HttpRequestMessage(HttpMethod.Post, "/answer") { Content = content };
        // ResponseHeadersRead: sin esto esperaría a tener la respuesta completa.
        using var response = await Guard(() => http.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, stop));
        if (response.StatusCode != HttpStatusCode.OK)
            throw new EngineException(await Message(response, stop));
        await using var stream = await response.Content.ReadAsStreamAsync(stop);
        await using var events = SseParser.Create(stream).EnumerateAsync(stop).GetAsyncEnumerator(stop);
        while (await Guard(async () => await events.MoveNextAsync()))
            yield return new EngineEvent(events.Current.EventType, Parse(events.Current.Data));
    }

    public async Task<JsonElement> Health(CancellationToken stop)
    {
        using var response = await Guard(() => http.GetAsync("/health", stop));
        return Parse(await response.Content.ReadAsStringAsync(stop));
    }

    private static async Task<T> Guard<T>(Func<Task<T>> call)
    {
        try
        {
            return await call();
        }
        catch (Exception e) when (e is HttpRequestException or IOException)
        {
            throw new EngineException(Down, e);
        }
    }

    private static JsonElement Parse(string json)
    {
        try
        {
            return JsonSerializer.Deserialize<JsonElement>(json);
        }
        catch (JsonException e)
        {
            throw new EngineException("El servicio de Python envió algo que no se entiende.", e);
        }
    }

    private static async Task<string> Message(HttpResponseMessage response, CancellationToken stop)
    {
        try
        {
            return (await response.Content.ReadFromJsonAsync<Problem>(stop))?.Message ?? Down;
        }
        catch (JsonException)
        {
            return $"El servicio de Python respondió {(int)response.StatusCode}.";
        }
    }
}
