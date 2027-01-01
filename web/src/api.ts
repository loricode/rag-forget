import { readEvents, type ServerEvent } from "./sse";

export type Source = { n: number; path: string; start: number; end: number; text: string };
export type Status = "pending" | "complete" | "interrupted" | "failed";
export type Turn = {
  id: string;
  question: string;
  followsUp: boolean;
  answer: string;
  status: Status;
  error: string | null;
  sources: Source[];
  cited: number[];
  invalid: number[];
  seconds: number;
};
export type Summary = { id: string; title: string; updatedAt: string };
export type Conversation = Summary & { turns: Turn[] };
export type Health = { ready: boolean; problems: string[] };
export type Ask = { question?: string; followsUp?: boolean; retry?: string };

/** Un fallo con un mensaje escrito para el usuario. */
export class ApiError extends Error {
  constructor(message: string, readonly status = 0) {
    super(message);
  }
}

async function call(path: string, options?: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, options);
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new ApiError("No puedo conectar con la API. ¿Está en marcha?");
  }
  if (!response.ok) {
    const problem = await response.json().catch(() => null);
    throw new ApiError(problem?.message ?? `La API respondió ${response.status}`, response.status);
  }
  return response;
}

const json = async <T>(path: string, options?: RequestInit) => (await (await call(path, options)).json()) as T;

export const getHealth = () => json<Health>("/health");
export const listConversations = () => json<Summary[]>("/conversations");
export const createConversation = () => json<Conversation>("/conversations", { method: "POST" });
export const getConversation = (id: string) => json<Conversation>(`/conversations/${id}`);
export const deleteConversation = (id: string) => call(`/conversations/${id}`, { method: "DELETE" });

export async function* ask(id: string, body: Ask, signal: AbortSignal): AsyncGenerator<ServerEvent> {
  const response = await call(`/conversations/${id}/turns`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  yield* readEvents(response.body!);
}

/** Aplica un evento a la respuesta que se está escribiendo. Función pura: fácil de probar. */
export function applyEvent(turn: Turn, { name, data }: ServerEvent): Turn {
  switch (name) {
    case "turn":
      return { ...turn, id: data.id, question: data.question, followsUp: data.followsUp };
    case "sources":
      return { ...turn, sources: data.sources };
    case "token":
      return { ...turn, answer: turn.answer + data.text };
    case "restart":
      return { ...turn, answer: "" };
    case "done":
      return { ...turn, answer: data.text, cited: data.cited, invalid: data.invalid, seconds: data.seconds, status: "complete" };
    case "error":
      return { ...turn, status: "failed", error: data.message };
    default:
      return turn;
  }
}
