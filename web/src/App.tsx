import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import * as api from "./api";
import { Answer } from "./Answer";

const EMPTY: api.Turn = {
  id: "", question: "", followsUp: false, answer: "", status: "pending", error: null, sources: [], cited: [], invalid: [], seconds: 0,
};
const MAX_QUESTION = 2000;
const message = (e: unknown) => (e instanceof api.ApiError ? e.message : "Algo ha fallado. Recarga la página.");
const fromUrl = () => location.hash.slice(1) || null; // la conversación abierta va en la dirección: sobrevive a recargar

export function App() {
  const [list, setList] = useState<api.Summary[]>([]);
  const [current, setCurrent] = useState<string | null>(fromUrl);
  const [turns, setTurns] = useState<api.Turn[]>([]);
  const [live, setLive] = useState<api.Turn | null>(null); // la respuesta que se está escribiendo
  const [problems, setProblems] = useState<string[]>([]);
  const [notice, setNotice] = useState("");
  const [question, setQuestion] = useState("");
  const [follows, setFollows] = useState(false);
  const [showList, setShowList] = useState(false);
  const stop = useRef<AbortController | null>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const end = useRef<HTMLDivElement>(null);

  const refreshList = useCallback(() => api.listConversations().then(setList, (e) => setNotice(message(e))), []);
  const checkHealth = useCallback(
    () => api.getHealth().then((h) => setProblems(h.problems), (e) => setProblems([message(e)])), []);

  useEffect(() => {
    void checkHealth();
    void refreshList();
    const changed = () => setCurrent(fromUrl());
    window.addEventListener("hashchange", changed);
    return () => window.removeEventListener("hashchange", changed);
  }, [checkHealth, refreshList]);

  const load = useCallback(async (id: string, ignore: () => boolean) => {
    try {
      const found = await api.getConversation(id);
      if (!ignore()) setTurns(found.turns);
    } catch (e) {
      if (!ignore()) {
        setNotice(message(e));
        if (e instanceof api.ApiError && e.status === 404) location.hash = "";
      }
    }
  }, []);

  // `skip`: al crear una conversación ya tenemos sus turnos en pantalla y no hay que pedirlos.
  const skip = useRef<string | null>(null);
  useEffect(() => {
    if (current && skip.current === current) return;
    let old = false;
    stop.current?.abort();
    setTurns([]);
    setNotice("");
    setFollows(false);
    if (current) void load(current, () => old);
    return () => { old = true; };
  }, [current, load]);

  // Un turno pendiente que no escribe esta pestaña: se está guardando o lo responde otra. Se vuelve a mirar.
  const waiting = !live && turns.some((t) => t.status === "pending");
  useEffect(() => {
    if (!waiting || !current) return;
    let old = false;
    const timer = setInterval(() => void load(current, () => old), 2000);
    return () => { old = true; clearInterval(timer); };
  }, [waiting, current, load]);

  useEffect(() => { end.current?.scrollIntoView?.({ block: "end" }); }, [turns.length, live?.question]);

  async function send(body: api.Ask, shown: string) {
    const control = new AbortController();
    stop.current = control;
    let turn: api.Turn = { ...EMPTY, question: shown };
    let started = false;
    let id = current;
    setNotice("");
    setLive(turn);
    if (body.retry) setTurns((all) => all.filter((t) => t.id !== body.retry));
    const before = turns;
    try {
      if (!id) {
        id = (await api.createConversation()).id;
        skip.current = id;
        location.hash = id;
        setCurrent(id);
      }
      for await (const event of api.ask(id, body, control.signal)) {
        started = true;
        turn = api.applyEvent(turn, event);
        setLive(turn);
      }
      if (turn.status === "pending") turn = { ...turn, status: "failed", error: "La respuesta se cortó a mitad. Repite la pregunta." };
    } catch (e) {
      if (control.signal.aborted) turn = { ...turn, status: "interrupted" };
      else if (started) turn = { ...turn, status: "failed", error: "Se perdió la conexión. Repite la pregunta." };
      else {
        // No llegó a empezar: nada se ha guardado, así que se devuelve la pregunta a su sitio.
        setLive(null);
        setNotice(message(e));
        setTurns(before);
        if (!body.retry) setQuestion(shown);
        return;
      }
    } finally {
      if (stop.current === control) stop.current = null;
    }
    setLive(null);
    // Si mientras tanto se abrió otra conversación, este turno no es suyo.
    if (fromUrl() === id) setTurns((all) => [...all, turn]);
    void refreshList();
    input.current?.focus();
  }

  const canFollow = turns.some((t) => t.status === "complete");

  function submit(event?: FormEvent) {
    event?.preventDefault();
    const text = question.trim();
    if (!text || live) return;
    setQuestion("");
    setFollows(false); // se decide en cada pregunta: olvidarla marcada empeora los cambios de tema
    void send({ question: text, followsUp: follows && canFollow }, text);
  }

  function keys(event: KeyboardEvent) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    }
  }

  function open(id: string | null) {
    skip.current = null;
    location.hash = id ?? "";
    setShowList(false);
    input.current?.focus();
  }

  async function remove(c: api.Summary) {
    if (!confirm(`¿Borrar «${c.title || "Sin título"}» y sus respuestas? No se puede deshacer.`)) return;
    try {
      await api.deleteConversation(c.id);
      if (c.id === current) open(null);
      await refreshList();
    } catch (e) {
      setNotice(message(e));
    }
  }

  const step = !live ? "" : !live.sources.length ? "Buscando en tus archivos…"
    : !live.answer ? `Leyendo ${live.sources.length} fragmentos…` : "Escribiendo…";

  return (
    <div className="app">
      <header>
        <button type="button" className="menu" aria-expanded={showList} aria-controls="list" onClick={() => setShowList(!showList)}>
          Conversaciones
        </button>
        <h1>rag-forge</h1>
      </header>

      <nav id="list" className={showList ? "open" : ""} aria-label="Conversaciones">
        <button type="button" className="new" onClick={() => open(null)}>Nueva conversación</button>
        <ul>
          {list.map((c) => (
            <li key={c.id}>
              <button type="button" aria-current={c.id === current ? "page" : undefined} onClick={() => open(c.id)}>
                {c.title || "Sin título"}
              </button>
              <button type="button" className="delete" aria-label={`Borrar «${c.title || "Sin título"}»`} onClick={() => void remove(c)}>
                ×
              </button>
            </li>
          ))}
        </ul>
      </nav>

      <main>
        {problems.length > 0 && (
          <div className="problems" role="alert">
            <p>Falta algo para poder responder:</p>
            <ul>{problems.map((p) => <li key={p}>{p}</li>)}</ul>
            <button type="button" onClick={() => void checkHealth()}>Comprobar de nuevo</button>
          </div>
        )}
        <div className="turns">
          {!turns.length && !live && (
            <div className="welcome">
              <h2>Pregunta sobre tu proyecto</h2>
              <p>Cada respuesta cita el archivo y las líneas de donde sale. Pulsa un número para leer el original.</p>
            </div>
          )}
          {turns.map((t, i) => (
            <article key={t.id || i}>
              <h2>{t.followsUp && <span className="follows">sigue el tema</span>}{t.question}</h2>
              {t.status === "pending" ? <p className="note">Esperando a que termine…</p>
                : <Answer turn={t} onRetry={!live && i === turns.length - 1 && t.status !== "complete" && t.id
                    ? () => void send({ retry: t.id }, t.question) : undefined} />}
            </article>
          ))}
          {live && (
            <article>
              <h2>{live.followsUp && <span className="follows">sigue el tema</span>}{live.question}</h2>
              <Answer turn={live} />
            </article>
          )}
          <p className="step" role="status">{step}</p>
          <div ref={end} />
        </div>

        <form onSubmit={submit}>
          {notice && <p className="note error" role="alert">{notice}</p>}
          <label htmlFor="question">Tu pregunta</label>
          <textarea id="question" ref={input} rows={2} maxLength={MAX_QUESTION} value={question} autoFocus
            placeholder="¿Cómo se gana una vida?" onChange={(e) => setQuestion(e.target.value)} onKeyDown={keys} />
          <div className="actions">
            <label className="follow" title={canFollow ? undefined : "Disponible después de la primera respuesta"}>
              <input type="checkbox" checked={follows && canFollow} disabled={!canFollow} onChange={(e) => setFollows(e.target.checked)} />
              Sigue el tema anterior
            </label>
            {live ? <button type="button" className="main" onClick={() => stop.current?.abort()}>Detener</button>
              : <button type="submit" className="main" disabled={!question.trim()}>Preguntar</button>}
          </div>
        </form>
      </main>
    </div>
  );
}
