import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import type { AskResponse, CompanyOut } from "./types";

const catalog: CompanyOut[] = [
  { ticker: "WEGE3", name: "WEG S.A.", quarters: ["2T26", "3T26"] },
];

const answered: AskResponse = {
  answer: "A Receita Operacional Líquida foi de R$ 10.860.809 mil [1].",
  refused: false,
  refusal_reason: null,
  citations: [
    {
      n: 1,
      ticker: "WEGE3",
      quarter: "3T26",
      page: 4,
      excerpt: "Receita Operacional Líquida | 3T26: 10.860.809",
      source_url: "https://files.example.invalid/weg-3t26.pdf",
    },
  ],
  usage: {
    input_tokens: 900,
    output_tokens: 40,
    cache_hit_tokens: 0,
    latency_ms: { embed: 400, search: 50, llm: 700, total: 1234 },
  },
};

const refused: AskResponse = {
  answer: null,
  refused: true,
  refusal_reason: "quarter_not_in_base",
  citations: [],
  usage: {
    input_tokens: 0,
    output_tokens: 0,
    cache_hit_tokens: 0,
    latency_ms: { embed: 0, search: 0, llm: 0, total: 2 },
  },
};

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function mockApi(ask: () => Promise<Response>) {
  return vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
    const url = String(input);
    if (url.endsWith("/catalog")) return Promise.resolve(jsonResponse(catalog));
    if (url.endsWith("/ask")) return ask();
    return Promise.reject(new Error(`rota inesperada: ${url}`));
  });
}

async function ask(question: string) {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("Sua pergunta"), question);
  await user.click(screen.getByRole("button", { name: "Perguntar" }));
}

describe("App", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("mostra a resposta com fontes clicáveis e link para o PDF na página citada", async () => {
    mockApi(() => Promise.resolve(jsonResponse(answered)));
    render(<App />);

    await ask("Qual a receita da WEG no 3T26?");

    expect(await screen.findByText(/A Receita Operacional Líquida foi de/)).toBeInTheDocument();
    const link = screen.getByRole("link", { name: "Abrir PDF" });
    expect(link).toHaveAttribute("href", "https://files.example.invalid/weg-3t26.pdf#page=4");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(screen.getByText("1,2 s")).toBeInTheDocument();
  });

  it("destaca a fonte correspondente ao clicar no marcador", async () => {
    mockApi(() => Promise.resolve(jsonResponse(answered)));
    render(<App />);
    await ask("Qual a receita da WEG no 3T26?");

    await userEvent.click(await screen.findByRole("button", { name: "Ver fonte 1" }));

    const source = document.getElementById("source-1");
    expect(source).toHaveAttribute("data-active", "true");
    expect(within(source as HTMLElement).getByText(/3T26 · p\. 4/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Ver fonte 1" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("mostra a recusa com mensagem própria e sem cartões de fonte", async () => {
    mockApi(() => Promise.resolve(jsonResponse(refused)));
    render(<App />);

    await ask("Qual a receita da WEG no 1T20?");

    expect(
      await screen.findByText("Esse trimestre ainda não está na base de releases. Tente outro trimestre disponível."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Abrir PDF" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Fontes" })).not.toBeInTheDocument();
  });

  it("mostra erro claro quando a API está fora do ar, sem travar a tela", async () => {
    mockApi(() => Promise.reject(new TypeError("Failed to fetch")));
    render(<App />);

    await ask("Qual a receita da WEG no 3T26?");

    expect(await screen.findByRole("alert")).toHaveTextContent("A API não respondeu");
    expect(screen.getByRole("button", { name: "Perguntar" })).toBeEnabled();
  });

  it("mostra mensagem própria para 502 do provedor", async () => {
    mockApi(() => Promise.resolve(jsonResponse({ detail: "falha no provedor" }, 502)));
    render(<App />);

    await ask("Qual a receita da WEG no 3T26?");

    expect(await screen.findByRole("alert")).toHaveTextContent("Tente de novo em instantes");
  });

  it("não envia pergunta com menos de 3 caracteres", async () => {
    const spy = mockApi(() => Promise.resolve(jsonResponse(answered)));
    render(<App />);

    await ask("ok");

    expect(await screen.findByRole("alert")).toHaveTextContent("de 3 a 500 caracteres");
    expect(spy.mock.calls.some(([input]) => String(input).endsWith("/ask"))).toBe(false);
  });

  it("envia a pergunta com Enter e mostra o estado de carregamento", async () => {
    let resolveAsk: (value: Response) => void = () => undefined;
    mockApi(() => new Promise<Response>((resolve) => (resolveAsk = resolve)));
    render(<App />);
    const user = userEvent.setup();

    await user.type(screen.getByLabelText("Sua pergunta"), "Qual a receita da WEG no 3T26?{Enter}");

    expect(await screen.findByText(/Buscando nos releases/)).toBeInTheDocument();
    resolveAsk(jsonResponse(answered));
    expect(await screen.findByText(/A Receita Operacional Líquida foi de/)).toBeInTheDocument();
  });

  it("exibe o rodapé com o aviso de que não é recomendação de investimento", () => {
    mockApi(() => Promise.resolve(jsonResponse(answered)));
    render(<App />);

    expect(
      screen.getByText("Informação extraída dos releases oficiais. Não é recomendação de investimento."),
    ).toBeVisible();
  });

  it("carrega as empresas do catálogo nos filtros", async () => {
    mockApi(() => Promise.resolve(jsonResponse(answered)));
    render(<App />);

    await waitFor(() =>
      expect(screen.getByRole("option", { name: "WEG S.A. (WEGE3)" })).toBeInTheDocument(),
    );
  });

  it("realça no trecho da fonte o valor citado na frase", async () => {
    mockApi(() => Promise.resolve(jsonResponse(answered)));
    render(<App />);
    await ask("Qual a receita da WEG no 3T26?");

    expect(await screen.findByText("10.860.809", { selector: "mark" })).toBeInTheDocument();
  });

  it("alterna o tema, grava a escolha e aplica o tema escuro", async () => {
    mockApi(() => Promise.resolve(jsonResponse(catalog)));
    render(<App />);
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "Usar tema escuro" }));

    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(localStorage.getItem("ridar-tema")).toBe("dark");
    expect(screen.getByRole("button", { name: "Usar tema claro" })).toBeInTheDocument();
    localStorage.removeItem("ridar-tema");
    document.documentElement.dataset.theme = "light";
  });

  it("mostra o estado vazio com 'Como funciona' antes da primeira pergunta", () => {
    mockApi(() => Promise.resolve(jsonResponse(answered)));
    render(<App />);

    expect(screen.getByRole("heading", { name: "Como funciona" })).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Perguntas de exemplo" })).toBeInTheDocument();
  });

  it("leva o foco ao filtro de trimestre pela ação da recusa", async () => {
    mockApi(() => Promise.resolve(jsonResponse(refused)));
    render(<App />);
    await ask("Qual a receita da WEG no 1T20?");

    await userEvent.click(await screen.findByRole("button", { name: "Escolha outro trimestre" }));

    expect(document.getElementById("quarter")).toHaveFocus();
  });
});
