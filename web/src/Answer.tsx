import { useId, useState, type ReactNode } from "react";
import type { Source, Turn } from "./api";

const INLINE = /(`[^`]+`|\*\*[^*]+\*\*|\[\d+(?:\s*,\s*\d+)*\])/;

/**
 * Markdown mínimo: listas, negrita, código y citas. Crea elementos de React, nunca HTML a partir de texto:
 * si un archivo indexado contiene una etiqueta, se ve escrita y no se ejecuta.
 */
export function Markdown({ text, cite }: { text: string; cite: (n: number) => ReactNode }) {
  const inline = (line: string): ReactNode[] =>
    line.split(INLINE).map((part, i) => {
      if (/^`.+`$/.test(part)) return <code key={i}>{part.slice(1, -1)}</code>;
      if (/^\*\*.+\*\*$/.test(part)) return <strong key={i}>{inline(part.slice(2, -2))}</strong>;
      if (/^\[\d/.test(part))
        return <span key={i}>{part.match(/\d+/g)!.map((n, j) => <span key={j}>{cite(Number(n))}</span>)}</span>;
      return part;
    });

  const blocks: ReactNode[] = [];
  let items: ReactNode[] = [];
  const closeList = () => {
    if (items.length) blocks.push(<ul key={`l${blocks.length}`}>{items}</ul>);
    items = [];
  };
  for (const line of text.split("\n")) {
    const item = line.match(/^\s*(?:[-*]|\d+\.)\s+(.*)/);
    if (item) items.push(<li key={items.length}>{inline(item[1]!)}</li>);
    else {
      closeList();
      if (line.trim()) blocks.push(<p key={blocks.length}>{inline(line.replace(/^#+\s+/, ""))}</p>);
    }
  }
  closeList();
  return <>{blocks}</>;
}

const where = (s: Source) => `${s.path}, líneas ${s.start}-${s.end}`;

export function Answer({ turn, onRetry }: { turn: Turn; onRetry?: () => void }) {
  const [open, setOpen] = useState<number | null>(null);
  const panel = useId();
  const source = turn.sources.find((s) => s.n === open);
  const complete = turn.status === "complete";
  const empty = complete && !/[\p{L}\p{N}]/u.test(turn.answer.replace(/\[[\d\s,]+\]/g, ""));
  const toggle = (n: number) => setOpen(open === n ? null : n);

  // Hasta el final no se sabe qué citas son válidas: mientras tanto se ven como texto.
  const cite = (n: number) => {
    const cited = complete && turn.cited.includes(n) && turn.sources.find((s) => s.n === n);
    if (!cited) return <span className={turn.invalid.includes(n) ? "cite bad" : "cite"}>[{n}]</span>;
    return (
      <button type="button" className="cite" aria-expanded={open === n} aria-controls={panel}
        aria-label={`Fuente ${n}: ${where(cited)}`} onClick={() => toggle(n)}>
        {n}
      </button>
    );
  };

  return (
    <div className="answer">
      {empty ? <p className="note">El modelo no redactó una respuesta. Mira las fuentes o cambia la pregunta.</p>
        : <Markdown text={turn.answer} cite={cite} />}

      {turn.status === "interrupted" && <p className="note">Respuesta interrumpida.</p>}
      {turn.status === "failed" && <p className="note error" role="alert">{turn.error}</p>}
      {complete && turn.invalid.length > 0 && (
        <p className="note error">El modelo citó fuentes que no existen: {turn.invalid.join(", ")}. No te fíes de esas frases.</p>
      )}
      {complete && turn.cited.length === 0 && !empty && <p className="note">Esta respuesta no cita ninguna fuente.</p>}

      {complete && turn.cited.length > 0 && (
        <ul className="sources" aria-label="Fuentes citadas">
          {turn.sources.filter((s) => turn.cited.includes(s.n)).map((s) => (
            <li key={s.n}>
              <button type="button" aria-expanded={open === s.n} aria-controls={panel} onClick={() => toggle(s.n)}>
                <b>{s.n}</b> {s.path}<span>:{s.start}-{s.end}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <div id={panel}>
        {source && (
          <figure className="fragment">
            <figcaption>
              {where(source)}
              <button type="button" onClick={() => setOpen(null)}>Cerrar</button>
            </figcaption>
            <pre tabIndex={0}>{source.text}</pre>
          </figure>
        )}
      </div>
      {onRetry && <button type="button" className="retry" onClick={onRetry}>Repetir la pregunta</button>}
      {complete && <p className="time">{Math.round(turn.seconds)} s</p>}
    </div>
  );
}
