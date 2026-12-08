import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import type { AskResponse, CitationOut, CompanyOut } from "./types";

const TABLE =
  "Receita Operacional Líquida | 3T26: 10.860.809 | 2T26: 10.143.555 | AH% 3T26 vs 2T26: 7,1% | " +
  "3T25: 10.271.522 | AH% 3T26 vs 3T25: 5,7% Lucro Líquido do Exercício | 3T26: 1.665.222 | " +
  "2T26: 1.558.633 | AH% 3T26 vs 2T26: -6,8%";

const CATALOG: CompanyOut[] = [
  { ticker: "ITUB4", name: "Itaú Unibanco Holding S.A.", quarters: ["2T26", "3T26"] },
  { ticker: "WEGE3", name: "WEG S.A.", quarters: ["2T26", "3T26"] },
];

const LATENCY = { embed: 100, search: 200, llm: 1200, total: 1500 };

function citation(n: number, excerpt: string, page = 5): CitationOut {
  return {
    n,
    ticker: "WEGE3",
    quarter: "3T26",
    page,
    excerpt,
    source_url: `https://files.example.invalid/weg-3t26.pdf#page=${page}`,
  };
}

const ANSWERED: AskResponse = {
  answer:
    "A receita operacional líquida foi R$ 10.860.809 mil [1]. O lucro líquido foi de R$ 1.665.222 mil [2].",
  refused: false,
  refusal_reason: null,
  citations: [
    citation(1, TABLE),
    citation(2, "Texto do release: o lucro líquido foi de R$ 1.665.222 mil no período.", 7),
  ],
  usage: {
    input_tokens: 900,
    output_tokens: 40,
    cache_hit_tokens: 512,
    latency_ms: LATENCY,
  },
  retrieval: { top_k: 8, retrieved: 5, top_similarity: 0.81, min_similarity: 0.68 },
};

const REFUSED: AskResponse = {
  answer: null,
  refused: true,
  refusal_reason: "no_relevant_context",
  citations: [],
  usage: { input_tokens: 0, output_tokens: 0, cache_hit_tokens: 0, latency_ms: LATENCY },
  retrieval: { top_k: 8, retrieved: 5, top_similarity: 0.61, min_similarity: 0.68 },
};

function json(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

interface Call {
  url: string;
  body: unknown;
}

// Simula a API: /catalog, /health e /ask. Devolve as chamadas feitas a /ask e /health.
function mockApi(
  ask: () => Response | Promise<Response>,
  options: { health?: boolean } = {},
): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      calls.push({ url, body });
      if (url.endsWith("/catalog")) return json(CATALOG);
      if (url.endsWith("/health")) {
        if (options.health === false) throw new TypeError("Failed to fetch");
        return json({ status: "ok" });
      }
      if (url.endsWith("/ask")) return ask();
      throw new Error(`rota inesperada: ${url}`);
    }),
  );
  return calls;
}

async function askQuestion(question: string) {
  const user = userEvent.setup();
  await user.type(screen.getByRole("textbox", { name: "Pergunta" }), question);
  await user.click(screen.getByRole("button", { name: /EXECUTAR/ }));
}

describe("App", () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("mostra a API online, a cobertura do catálogo e a matriz no estado vazio", async () => {
    mockApi(() => json(ANSWERED));
    render(<App />);

    expect(await screen.findByText("API ONLINE")).toBeInTheDocument();
    const coverage = screen.getByRole("complementary", { name: "Cobertura" });
    expect(within(coverage).getByRole("button", { name: /WEGE3/ })).toBeInTheDocument();
    expect(screen.getByRole("table")).toHaveTextContent("3T26");
    expect(screen.getByRole("button", { name: /Qual a receita operacional/ })).toBeInTheDocument();
  });

  it("mostra 'Acordando o servidor…' enquanto /health demora, e some ao responder", async () => {
    let answerHealth: (response: Response) => void = () => undefined;
    const slowHealth = new Promise<Response>((resolve) => {
      answerHealth = resolve;
    });
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url.endsWith("/catalog")) return json(CATALOG);
        if (url.endsWith("/health")) return slowHealth;
        throw new Error(`rota inesperada: ${url}`);
      }),
    );
    render(<App />);

    expect(await screen.findByText("Acordando o servidor…", {}, { timeout: 3500 })).toBeInTheDocument();
    answerHealth(json({ status: "ok" }));
    expect(await screen.findByText("API ONLINE")).toBeInTheDocument();
    expect(screen.queryByText("Acordando o servidor…")).not.toBeInTheDocument();
  });

  it("mostra o status OFFLINE quando /health falha", async () => {
    mockApi(() => json(ANSWERED), { health: false });
    render(<App />);

    expect(await screen.findByText("API OFFLINE")).toBeInTheDocument();
  });

  it("monta o KPI e as fontes da resposta, com o PDF em nova aba", async () => {
    const calls = mockApi(() => json(ANSWERED));
    render(<App />);
    await screen.findByText("API ONLINE");

    await askQuestion("Qual a receita da WEG no 3T26?");

    const answer = await screen.findByRole("region", { name: "Resposta" });
    expect(within(answer).getByText("10.860.809", { selector: "b" })).toBeInTheDocument();
    expect(within(answer).getByText("+7,1%")).toBeInTheDocument();
    expect(within(answer).getByText("vs 3T25")).toBeInTheDocument();
    expect(within(answer).getByText("1,5 s")).toBeInTheDocument();
    const pdf = screen.getAllByRole("link", { name: /abrir PDF p\. 5/ })[0];
    expect(pdf).toHaveAttribute("target", "_blank");
    expect(pdf).toHaveAttribute("rel", "noopener noreferrer");
    expect(calls.find((c) => c.url.endsWith("/ask"))?.body).toEqual({
      question: "Qual a receita da WEG no 3T26?",
      ticker: null,
      quarter: null,
    });
  });

  it("marcador ativa o cartão da fonte e o destaca", async () => {
    mockApi(() => json(ANSWERED));
    render(<App />);
    await screen.findByText("API ONLINE");
    await askQuestion("Qual a receita da WEG no 3T26?");
    const user = userEvent.setup();

    const marker = await screen.findByRole("button", { name: "Ver fonte 2" });
    await user.click(marker);

    expect(marker).toHaveAttribute("aria-pressed", "true");
    expect(document.getElementById("fonte-2")).toHaveAttribute("data-active");
    expect(document.getElementById("fonte-1")).not.toHaveAttribute("data-active");
  });

  it("mostra até 3 fontes e deixa o resto atrás de '+ N fontes'", async () => {
    const four: AskResponse = {
      ...ANSWERED,
      answer: "Receita [1] e lucro [2] e margem [3] e dívida [4].",
      citations: [1, 2, 3, 4].map((n) => citation(n, `Trecho ${n} com 1.${n}00 mil.`, n)),
    };
    mockApi(() => json(four));
    render(<App />);
    await screen.findByText("API ONLINE");
    await askQuestion("Quais os números do release?");
    const user = userEvent.setup();

    expect(await screen.findByRole("button", { name: "+ 1 fonte" })).toBeInTheDocument();
    expect(document.getElementById("fonte-4")).toBeNull();
    await user.click(screen.getByRole("button", { name: "+ 1 fonte" }));
    expect(document.getElementById("fonte-4")).not.toBeNull();
  });

  it("recusa mostra o código, o log de similaridade e que não há fontes", async () => {
    mockApi(() => json(REFUSED));
    render(<App />);
    await screen.findByText("API ONLINE");
    await askQuestion("Qual o número de funcionários da Magalu no 3T26?");

    expect(await screen.findByText("RECUSADA · no_relevant_context")).toBeInTheDocument();
    expect(
      screen.getByText("similaridade 0,61 < mínimo 0,68"),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Sem fontes: respostas recusadas não citam trechos."),
    ).toBeInTheDocument();
  });

  it("Reformular na recusa devolve o foco à pergunta", async () => {
    mockApi(() => json(REFUSED));
    render(<App />);
    await screen.findByText("API ONLINE");
    await askQuestion("Qual o número de funcionários da Magalu no 3T26?");
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Reformular" }));

    expect(screen.getByRole("textbox", { name: "Pergunta" })).toHaveFocus();
  });

  it("clicar no ticker da cobertura preenche o filtro e vai na próxima pergunta", async () => {
    const calls = mockApi(() => json(ANSWERED));
    render(<App />);
    await screen.findByText("API ONLINE");
    const user = userEvent.setup();

    const coverage = screen.getByRole("complementary", { name: "Cobertura" });
    await user.click(within(coverage).getByRole("button", { name: /WEGE3/ }));
    expect(screen.getByRole("combobox", { name: "Empresa" })).toHaveValue("WEGE3");

    const row = within(coverage).getByRole("button", { name: /WEGE3/ }).closest("li") as HTMLElement;
    await user.click(within(row).getByRole("button", { name: "2T26" }));
    expect(screen.getByRole("combobox", { name: "Trimestre" })).toHaveValue("2T26");

    await askQuestion("Qual a receita da WEG?");
    expect(calls.find((c) => c.url.endsWith("/ask"))?.body).toMatchObject({
      ticker: "WEGE3",
      quarter: "2T26",
    });
  });

  it("erro da API mostra o código HTTP e 'Tentar de novo' refaz a pergunta", async () => {
    let attempt = 0;
    mockApi(() => {
      attempt += 1;
      return attempt === 1 ? json({ detail: "falha" }, 502) : json(ANSWERED);
    });
    render(<App />);
    await screen.findByText("API ONLINE");
    await askQuestion("Qual a receita da WEG no 3T26?");
    const user = userEvent.setup();

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("ERRO · HTTP 502");
    await user.click(within(alert).getByRole("button", { name: "Tentar de novo" }));

    expect(await screen.findByRole("button", { name: "Ver fonte 1" })).toBeInTheDocument();
    expect(attempt).toBe(2);
  });

  it("pergunta com menos de 3 caracteres não chama a API", async () => {
    const calls = mockApi(() => json(ANSWERED));
    render(<App />);
    await screen.findByText("API ONLINE");
    await askQuestion("ok");

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Escreva pelo menos 3 caracteres.",
    );
    expect(calls.some((c) => c.url.endsWith("/ask"))).toBe(false);
  });

  it("a tecla '/' foca a pergunta", async () => {
    mockApi(() => json(ANSWERED));
    render(<App />);
    await screen.findByText("API ONLINE");
    const user = userEvent.setup();

    await user.keyboard("/");

    await waitFor(() => expect(screen.getByRole("textbox", { name: "Pergunta" })).toHaveFocus());
  });

  it("sem tabela no trecho, não há KPI", async () => {
    const textOnly: AskResponse = {
      ...ANSWERED,
      answer: "A receita foi R$ 10.860.809 mil [1].",
      citations: [citation(1, "Destaques: a receita foi de R$ 10.860.809 mil no período.")],
    };
    mockApi(() => json(textOnly));
    render(<App />);
    await screen.findByText("API ONLINE");
    await askQuestion("Qual a receita da WEG?");

    const answer = await screen.findByRole("region", { name: "Resposta" });
    expect(within(answer).queryByText(/^vs /)).toBeNull();
    expect(within(answer).queryByText(/· 3T26$/)).toBeNull();
  });
});
