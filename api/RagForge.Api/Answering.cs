using System.Text;
using System.Text.Json;

namespace RagForge.Api;

/// <summary>Una respuesta a la vez: dos irían a la mitad de velocidad y gastarían más RAM.</summary>
public class AnswerSlot
{
    private int _busy;
    public bool TryTake() => Interlocked.CompareExchange(ref _busy, 1, 0) == 0;
    public void Release() => Volatile.Write(ref _busy, 0);
}

/// <summary>Reenvía la respuesta al navegador mientras llega y guarda el resultado.</summary>
public class Answering(IChatStore store, EngineClient engine, AnswerSlot slot, ILogger<Answering> log)
{
    public const int MaxQuestion = 2000;
    private static readonly JsonSerializerOptions Json = JsonSerializerOptions.Web;

    public async Task<IResult> Handle(Guid id, AskRequest ask, HttpContext http)
    {
        var stop = http.RequestAborted;
        var question = ask.Question?.Trim() ?? "";
        if (ask.Retry is null && question.Length == 0) return Fail(400, "Escribe una pregunta");
        if (question.Length > MaxQuestion) return Fail(400, $"La pregunta no puede pasar de {MaxQuestion} caracteres");
        if (!slot.TryTake()) return Fail(429, "Ya se está escribiendo otra respuesta. Espera a que termine o detenla.");
        try
        {
            if (await store.Find(id, stop) is not { } conversation) return Fail(404, "Esa conversación no existe");
            var follows = ask.FollowsUp;
            Turn? replaced = null;
            if (ask.Retry is { } retry)
            {
                // Repetir sustituye el turno fallido. Solo el último: los demás ya forman parte de la conversación.
                if (conversation.Turns.LastOrDefault() is not { } failed || failed.Id != retry || failed.Status == TurnStatus.Complete)
                    return Fail(409, "Solo se puede repetir la última pregunta, si falló o se detuvo");
                (question, follows) = (failed.Question, failed.FollowsUp);
                replaced = failed;
            }
            var previous = follows ? conversation.Turns.LastOrDefault(t => t.Status == TurnStatus.Complete) : null;
            var turn = new Turn { ConversationId = id, Question = question, FollowsUp = previous is not null };
            if (conversation.Title.Length == 0)
                conversation.Title = question.Length <= 80 ? question : question[..79] + "…";
            await store.Save(conversation, turn, stop);
            if (replaced is not null) await store.Remove(replaced, stop); // después: así la pregunta nunca se pierde
            await Stream(conversation, turn, previous, http);
            return Results.Empty;
        }
        finally
        {
            slot.Release();
        }
    }

    private async Task Stream(Conversation conversation, Turn turn, Turn? previous, HttpContext http)
    {
        var stop = http.RequestAborted;
        var text = new StringBuilder();
        http.Response.ContentType = "text/event-stream; charset=utf-8";
        http.Response.Headers.CacheControl = "no-store";
        try
        {
            await Send(http, "turn", new { turn.Id, turn.Question, turn.FollowsUp, conversation.Title });
            await foreach (var (name, data) in engine.Answer(turn.Question, previous, stop))
            {
                switch (name)
                {
                    case "sources":
                        turn.Sources = data.GetProperty("sources").Deserialize<List<Source>>(Json)!;
                        break;
                    case "token":
                        text.Append(data.GetProperty("text").GetString());
                        break;
                    case "restart":
                        text.Clear();
                        break;
                    case "error":
                        throw new EngineException(data.GetProperty("message").GetString()!);
                    case "done":
                        turn.Answer = data.GetProperty("text").GetString()!;
                        turn.Cited = data.GetProperty("cited").Deserialize<int[]>()!;
                        turn.Invalid = data.GetProperty("invalid").Deserialize<int[]>()!;
                        turn.Seconds = data.GetProperty("seconds").GetDouble();
                        turn.Status = TurnStatus.Complete;
                        // Primero se guarda: si el usuario ve la respuesta terminada, es que está guardada.
                        await store.Save(conversation, turn, CancellationToken.None);
                        break;
                    default:
                        continue; // un evento nuevo que esta versión no conoce
                }
                await Send(http, name, data);
                if (name == "done") return;
            }
            throw new EngineException("La respuesta se cortó a mitad. Repite la pregunta.");
        }
        catch (Exception) when (turn.Status == TurnStatus.Complete)
        {
            // Se fue justo al terminar: la respuesta ya está guardada.
        }
        catch (Exception) when (stop.IsCancellationRequested)
        {
            await Finish(conversation, turn, text, TurnStatus.Interrupted, null);
        }
        catch (Exception e)
        {
            // Los detalles van al registro; al navegador, solo mensajes escritos para él.
            if (e is not EngineException) log.LogError(e, "Fallo al responder");
            var message = e is EngineException ? e.Message : "Error interno. Mira la consola de la API.";
            await Finish(conversation, turn, text, TurnStatus.Failed, message);
            await Send(http, "error", new Problem(message));
        }
    }

    private async Task Finish(Conversation conversation, Turn turn, StringBuilder text, TurnStatus status, string? error)
    {
        (turn.Answer, turn.Status, turn.Error) = (text.ToString().Trim(), status, error);
        try
        {
            await store.Save(conversation, turn, CancellationToken.None); // el navegador ya no está, pero hay que guardarlo
        }
        catch (Exception e)
        {
            log.LogError(e, "No se pudo guardar el turno");
        }
    }

    private static async Task Send(HttpContext http, string name, object data)
    {
        await http.Response.WriteAsync($"event: {name}\ndata: {JsonSerializer.Serialize(data, Json)}\n\n", http.RequestAborted);
        await http.Response.Body.FlushAsync(http.RequestAborted);
    }

    private static IResult Fail(int status, string message) => Results.Json(new Problem(message), statusCode: status);
}
