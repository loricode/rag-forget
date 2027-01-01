import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";

/** La API simulada: guarda conversaciones y deja que el test envíe los eventos cuando quiera. */
class FakeApi {
  turns: Record<string, any[]> = {};
  health = { ready: true, problems: [] as string[] };
  asked: any[] = [];
  refuse: { status: number; message: string } | null = null;
  aborted = false;
  private controller!: ReadableStreamDefaultController<Uint8Array>;

  send(name: string, data: unknown) {
    this.controller.enqueue(new TextEncoder().encode(`event: ${name}\ndata: ${JSON.stringify(data)}\n\n`));
  }
  end = () => this.controller.close();

  fetch = async (url: string, options: RequestInit = {}) => {
    const reply = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status });
    const [, , kind, id, turns] = url.split("/");
    if (kind === "health") return reply(this.health);
    if (turns) {
      if (this.refuse) return reply({ message: this.refuse.message }, this.refuse.status);
      this.asked.push(JSON.parse(options.body as string));
      return new Response(new ReadableStream<Uint8Array>({
        start: (c) => {
          this.controller = c;
          options.signal!.addEventListener("abort", () => {
            this.aborted = true;
            c.error(new DOMException("cancelada", "AbortError"));
          });
        },
      }));
    }
    if (options.method === "POST") {
      this.turns["c1"] = [];
      return reply({ id: "c1", title: "", turns: [] });
    }
    if (options.method === "DELETE") {
      delete this.turns[id!];
      return new Response(null, { status: 204 });
    }
    if (id) return this.turns[id] ? reply({ id, title: id, turns: this.turns[id] }) : reply({ message: "No existe" }, 404);
    return reply(Object.keys(this.turns).map((key) => ({ id: key, title: `Charla ${key}`, updatedAt: "" })));
  };
}

const SOURCES = [
  { n: 1, path: "a.md", start: 1, end: 9, text: "texto uno" },
  { n: 2, path: "b.cpp", start: 5, end: 7, text: "<img src=x onerror=alert(1)>" },
];
const DONE = { id: "t1", question: "¿red?", followsUp: false, answer: "Usa **ENet** [2].", status: "complete", error: null,
  sources: SOURCES, cited: [2], invalid: [], seconds: 3 };

let fake: FakeApi;
let user: ReturnType<typeof userEvent.setup>;

beforeEach(() => {
  fake = new FakeApi();
  user = userEvent.setup();
  location.hash = "";
  vi.stubGlobal("fetch", fake.fetch);
});
afterEach(cleanup);

async function start(question = "¿red?") {
  await user.type(screen.getByLabelText("Tu pregunta"), `${question}{Enter}`);
  await waitFor(() => expect(fake.asked.length).toBeGreaterThan(0));
  fake.send("turn", { id: "t1", question, followsUp: false });
}

test("la respuesta aparece poco a poco y las citas se abren al final", async () => {
  render(<App />);
  await start();
  await screen.findByText("Buscando en tus archivos…");
  fake.send("sources", { sources: SOURCES });
  await screen.findByText("Leyendo 2 fragmentos…");
  fake.send("token", { text: "Usa ENet [2]" });
  await screen.findByText(/Usa ENet/);
  expect(screen.queryByRole("button", { name: /Fuente 2/ })).toBeNull(); // aún sin comprobar
  fake.send("done", { text: "Usa ENet [2]", cited: [2], invalid: [], seconds: 3 });
  fake.end();
  await user.click(await screen.findByRole("button", { name: "Fuente 2: b.cpp, líneas 5-7" }));
  expect(screen.getByText("<img src=x onerror=alert(1)>").tagName).toBe("PRE"); // texto, no una imagen
  expect(document.querySelector("img")).toBeNull();
  expect(location.hash).toBe("#c1");
});

test("detener conserva lo escrito y permite repetir", async () => {
  render(<App />);
  await start();
  fake.send("token", { text: "A medias" });
  await screen.findByText("A medias");
  await user.click(screen.getByRole("button", { name: "Detener" }));
  await screen.findByText("Respuesta interrumpida.");
  expect(fake.aborted).toBe(true);
  expect(screen.getByText("A medias")).toBeTruthy();
  await user.click(screen.getByRole("button", { name: "Repetir la pregunta" }));
  await waitFor(() => expect(fake.asked[1]).toEqual({ retry: "t1" }));
  expect(screen.getAllByText("¿red?")).toHaveLength(1);
});

test("un fallo se ve junto a la pregunta y se puede repetir", async () => {
  render(<App />);
  await start();
  fake.send("error", { message: "No puedo conectar con Ollama." });
  fake.end();
  const turn = (await screen.findByText("No puedo conectar con Ollama.")).closest("article")!;
  expect(within(turn).getByRole("button", { name: "Repetir la pregunta" })).toBeTruthy();
});

test("si la API está ocupada, la pregunta vuelve al cuadro de texto", async () => {
  fake.refuse = { status: 429, message: "Ya se está escribiendo otra respuesta." };
  render(<App />);
  await user.type(screen.getByLabelText("Tu pregunta"), "¿red?{Enter}");
  await screen.findByText("Ya se está escribiendo otra respuesta.");
  expect((screen.getByLabelText("Tu pregunta") as HTMLTextAreaElement).value).toBe("¿red?");
});

test("seguir el tema solo está disponible tras una respuesta, y se desmarca cada vez", async () => {
  fake.turns["c9"] = [DONE];
  render(<App />);
  const follow = screen.getByLabelText("Sigue el tema anterior") as HTMLInputElement;
  expect(follow.disabled).toBe(true);
  await user.click(await screen.findByRole("button", { name: "Charla c9" }));
  await waitFor(() => expect(follow.disabled).toBe(false));
  await user.click(follow);
  await start("¿y eso?");
  expect(fake.asked[0]).toEqual({ question: "¿y eso?", followsUp: true });
  expect(follow.checked).toBe(false);
});

test("al recargar se abre la misma conversación", async () => {
  fake.turns["c9"] = [DONE];
  location.hash = "c9";
  render(<App />);
  expect((await screen.findByText("ENet")).tagName).toBe("STRONG");
});

test("avisa de citas inventadas y de respuestas sin citas", async () => {
  fake.turns["c9"] = [{ ...DONE, answer: "Usa X [9].", cited: [], invalid: [9] }];
  location.hash = "c9";
  render(<App />);
  await screen.findByText(/fuentes que no existen: 9/);
  await screen.findByText("Esta respuesta no cita ninguna fuente.");
  expect(screen.queryByRole("button", { name: /Fuente 9/ })).toBeNull();
});

test("borrar pide confirmación", async () => {
  fake.turns["c9"] = [DONE];
  const confirm = vi.fn().mockReturnValueOnce(false).mockReturnValueOnce(true);
  vi.stubGlobal("confirm", confirm);
  render(<App />);
  const button = await screen.findByRole("button", { name: "Borrar «Charla c9»" });
  await user.click(button);
  expect(fake.turns["c9"]).toBeTruthy();
  await user.click(button);
  await waitFor(() => expect(screen.queryByRole("button", { name: "Charla c9" })).toBeNull());
});

test("empezar otra conversación corta la respuesta y no la mezcla", async () => {
  render(<App />);
  await start();
  fake.send("token", { text: "A medias" });
  await screen.findByText("A medias");
  await user.click(screen.getByRole("button", { name: "Nueva conversación" }));
  await waitFor(() => expect(fake.aborted).toBe(true));
  await screen.findByText("Pregunta sobre tu proyecto");
  expect(screen.queryByText("A medias")).toBeNull();
});

test("dice qué falta para poder responder", async () => {
  fake.health = { ready: false, problems: ["Arranca Ollama"] };
  render(<App />);
  await screen.findByText("Arranca Ollama");
  fake.health = { ready: true, problems: [] };
  await user.click(screen.getByRole("button", { name: "Comprobar de nuevo" }));
  await waitFor(() => expect(screen.queryByText("Arranca Ollama")).toBeNull());
});
