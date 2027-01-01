import { expect, test } from "vitest";
import { applyEvent, type Turn } from "./api";
import { readEvents } from "./sse";

const bytes = new TextEncoder().encode(
  'event: token\ndata: {"text":"Así empieza\\n\\n"}\n\nevent: done\ndata: {"text":"ñ"}\n\nevent: token\ndata: {"te');

async function read(size: number) {
  const stream = new ReadableStream<Uint8Array>({
    start(c) {
      for (let i = 0; i < bytes.length; i += size) c.enqueue(bytes.slice(i, i + size));
      c.close();
    },
  });
  const events = [];
  for await (const e of readEvents(stream)) events.push(e);
  return events;
}

// De byte en byte parte también las tildes y los saltos de línea. El último evento llega incompleto y se descarta.
test.each([1, 2, 3, 7, 1000])("eventos partidos en trozos de %i bytes", async (size) => {
  expect(await read(size)).toEqual([
    { name: "token", data: { text: "Así empieza\n\n" } },
    { name: "done", data: { text: "ñ" } },
  ]);
});

test("restart borra lo escrito y un evento desconocido no cambia nada", () => {
  let turn = { answer: "[1]", status: "pending" } as Turn;
  turn = applyEvent(turn, { name: "restart", data: {} });
  turn = applyEvent(turn, { name: "token", data: { text: "Usa" } });
  expect(applyEvent(turn, { name: "nuevo", data: {} })).toEqual({ answer: "Usa", status: "pending" });
});
