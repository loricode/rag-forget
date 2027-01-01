namespace RagForge.Api;

/// <summary>Una conversación: una lista de turnos, cada uno con su pregunta y su respuesta.</summary>
public class Conversation
{
    public Guid Id { get; init; } = Guid.CreateVersion7(); // v7: ordenados por fecha de creación
    public string Title { get; set; } = "";
    public DateTimeOffset CreatedAt { get; init; } = DateTimeOffset.UtcNow;
    public DateTimeOffset UpdatedAt { get; set; } = DateTimeOffset.UtcNow;
    public List<Turn> Turns { get; init; } = [];
}

public class Turn
{
    public Guid Id { get; init; } = Guid.CreateVersion7();
    public Guid ConversationId { get; init; }
    public required string Question { get; init; }
    /// <summary>El usuario marcó «Sigue el tema anterior» y había un turno completo que usar.</summary>
    public bool FollowsUp { get; set; }
    public string Answer { get; set; } = "";
    public TurnStatus Status { get; set; } = TurnStatus.Pending;
    public string? Error { get; set; }
    /// <summary>Lo que leyó el modelo. Se guarda aquí porque el índice puede cambiar después.</summary>
    public List<Source> Sources { get; set; } = [];
    public int[] Cited { get; set; } = [];
    public int[] Invalid { get; set; } = [];
    public double Seconds { get; set; }
    public DateTimeOffset CreatedAt { get; init; } = DateTimeOffset.UtcNow;
}

public enum TurnStatus { Pending, Complete, Interrupted, Failed }

public record Source(int N, string Path, int Start, int End, string Text);

// Lo que entra y sale por HTTP.
public record AskRequest(string? Question, bool FollowsUp = false, Guid? Retry = null);
public record ConversationSummary(Guid Id, string Title, DateTimeOffset UpdatedAt);
public record Problem(string Message);
