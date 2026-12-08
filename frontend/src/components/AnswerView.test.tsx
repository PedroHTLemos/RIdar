import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { AskResponse, CitationOut } from "../types";
import { AnswerView } from "./AnswerView";

const LATENCY = { embed: 1, search: 1, llm: 1, total: 1200 };
const TABELA_3T26 =
  "Receita Operacional Líquida | 3T26: 10.860.809 | 2T26: 10.143.555 | D: 7,1% | 3T25: 10.271.522 | D: 5,7%";
const TABELA_2T26 = "Receita Operacional Líquida | 2T26: 10.143.555 | 1T26: 9.466.000 | D: 7,1%";

const cit = (n: number, quarter: string, page: number, excerpt: string): CitationOut => ({
  n,
  ticker: "WEGE3",
  quarter,
  page,
  excerpt,
  source_url: "https://files.example.invalid/weg.pdf",
  unit: "R$ mil",
});

function resposta(over: Partial<AskResponse>): AskResponse {
  return {
    answer: null,
    refused: false,
    refusal_reason: null,
    citations: [],
    usage: { input_tokens: 0, output_tokens: 0, cache_hit_tokens: 0, latency_ms: LATENCY },
    ...over,
  };
}

const CT01 = resposta({
  answer:
    "A receita operacional líquida da WEG foi R$ 10.143,6 milhões no 2T26 [2] e R$ 10.860,8 milhões " +
    "no 3T26 [1]. A variação publicada foi de 7,1% [1].",
  citations: [cit(1, "3T26", 1, TABELA_3T26), cit(2, "2T26", 1, TABELA_2T26)],
  lados: [
    { ticker: "WEGE3", trimestre: "2T26", presente: true },
    { ticker: "WEGE3", trimestre: "3T26", presente: true },
  ],
});

function renderAnswer(response: AskResponse, onSelect = vi.fn()) {
  return render(
    <AnswerView
      question="pergunta"
      response={response}
      activeN={null}
      onSelect={onSelect}
      onHover={vi.fn()}
    />,
  );
}

describe("AnswerView em comparação", () => {
  it("um chip por lado, com as páginas de cada um", () => {
    renderAnswer(CT01);

    expect(screen.getByText("WEGE3 · 2T26 · p. 1")).toBeInTheDocument();
    expect(screen.getByText("WEGE3 · 3T26 · p. 1")).toBeInTheDocument();
  });

  it("lado ausente aparece como fora da base, sem card", () => {
    renderAnswer(
      resposta({
        answer: "A receita da WEG foi R$ 10.143,6 milhões no 2T26 [2]. NATU3 · 2T26 não está na base.",
        citations: [cit(2, "2T26", 1, TABELA_2T26)],
        lados: [
          { ticker: "WEGE3", trimestre: "2T26", presente: true },
          { ticker: "NATU3", trimestre: "2T26", presente: false },
        ],
      }),
    );

    expect(screen.getByText("NATU3 · 2T26 · fora da base")).toBeInTheDocument();
    expect(screen.queryByText(/NATU3 · 2T26 ·\s*$/)).toBeNull();
  });

  it("um card por lado, com o valor da primeira citação daquele lado no texto", () => {
    renderAnswer(CT01);

    const card2 = screen.getByText("WEGE3 · 2T26").closest("div") as HTMLElement;
    const card3 = screen.getByText("WEGE3 · 3T26").closest("div") as HTMLElement;
    expect(within(card2).getByText("R$ 10.143,6 milhões")).toBeInTheDocument();
    expect(within(card3).getByText("R$ 10.860,8 milhões")).toBeInTheDocument();
  });

  it("mostra a variação publicada entre os cards, com a citação que a traz", async () => {
    const onSelect = vi.fn();
    renderAnswer(CT01, onSelect);

    const variacao = screen.getByText("+7,1%").closest("button") as HTMLElement;
    expect(variacao).toHaveTextContent("+7,1%");
    expect(variacao).toHaveTextContent("3T26 vs 2T26");
    await userEvent.click(variacao);
    expect(onSelect).toHaveBeenCalledWith(1);
  });

  it("sem a variação no texto, não há variação nos cards", () => {
    renderAnswer(
      resposta({
        ...CT01,
        answer: CT01.answer?.replace(" A variação publicada foi de 7,1% [1].", ""),
      }),
    );

    expect(screen.queryByText(/variação publicada/)).toBeNull();
    expect(screen.queryByText(/vs 2T26/)).toBeNull();
  });

  it("não mostra as colunas 'vs' dos cards de comparação", () => {
    renderAnswer(CT01);

    expect(screen.queryByText(/^vs 1T26/)).toBeNull();
    expect(screen.queryByText(/^vs 2T25/)).toBeNull();
  });
});

describe("AnswerView com resposta em cache", () => {
  it("mostra o rótulo EM CACHE e não mostra 0,0 s", () => {
    renderAnswer(
      resposta({
        ...CT01,
        cached: true,
        retrieval: { top_k: 16, retrieved: 16, top_similarity: 0.75, min_similarity: 0.5 },
        usage: {
          input_tokens: 0,
          output_tokens: 0,
          cache_hit_tokens: 0,
          latency_ms: { embed: 0, search: 0, llm: 0, total: 0 },
        },
      }),
    );

    expect(screen.getByText("EM CACHE")).toBeInTheDocument();
    expect(screen.queryByText(/LATÊNCIA/)).toBeNull();
    expect(screen.queryByText(/BUSCA/)).toBeNull();
    expect(screen.queryByText("0,0 s")).toBeNull();
    expect(screen.getByText(/TRECHOS/)).toBeInTheDocument();
    expect(screen.getByText(/SIMILARIDADE/)).toBeInTheDocument();
  });
});

describe("AnswerView com resposta normal", () => {
  it("mostra a latência e a busca, sem o rótulo de cache", () => {
    renderAnswer(resposta({ ...CT01, cached: false }));

    expect(screen.getByText(/LATÊNCIA/)).toBeInTheDocument();
    expect(screen.getByText(/BUSCA/)).toBeInTheDocument();
    expect(screen.queryByText("EM CACHE")).toBeNull();
  });
});

describe("AnswerView em pergunta simples", () => {
  it("o KPI usa a primeira citação no texto, não a de menor n", () => {
    renderAnswer(
      resposta({
        answer:
          "Lucro líquido contábil R$ 12.181 milhões [2]; resultado recorrente gerencial R$ 12.407 milhões [1].",
        citations: [
          cit(1, "2T26", 3, "Resultado recorrente gerencial | 2T26: 12.407 | 1T26: 11.000"),
          cit(2, "2T26", 4, "Lucro Líquido | 2T26: 12.181 | 1T26: 10.900"),
        ],
      }),
    );

    expect(screen.getByText("Lucro Líquido · 2T26")).toBeInTheDocument();
    expect(screen.queryByText("Resultado recorrente gerencial · 2T26")).toBeNull();
  });
});
