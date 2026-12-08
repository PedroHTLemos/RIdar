import { describe, expect, it } from "vitest";
import type { CitationOut } from "../types";
import {
  cardsDeLados,
  chipsDeLados,
  gruposDeFontes,
  ordemDeFontes,
  valorDaClausula,
  variacaoPublicada,
} from "./comparacao";

// Trecho de tabela com a variação publicada entre 3T26 e 2T26 (coluna D logo depois das duas).
const TABELA_3T26 =
  "Receita Operacional Líquida | 3T26: 10.860.809 | 2T26: 10.143.555 | D: 7,1% | 3T25: 10.271.522 | D: 5,7%";
const TABELA_2T26 = "Receita Operacional Líquida | 2T26: 10.143.555 | 1T26: 9.466.000 | D: 7,1%";

const cit = (n: number, ticker: string, quarter: string, page: number, excerpt: string): CitationOut => ({
  n,
  ticker,
  quarter,
  page,
  excerpt,
  source_url: "https://files.example.invalid/release.pdf",
  unit: "R$ mil",
});

const WEG_2T26 = { ticker: "WEGE3", trimestre: "2T26", presente: true };
const WEG_3T26 = { ticker: "WEGE3", trimestre: "3T26", presente: true };
const NATU_2T26 = { ticker: "NATU3", trimestre: "2T26", presente: false };

// ct01: duas citações da mesma empresa, em trimestres diferentes. O n não segue a ordem do texto.
const CT01_CITACOES = [
  cit(1, "WEGE3", "3T26", 1, TABELA_3T26),
  cit(2, "WEGE3", "2T26", 1, TABELA_2T26),
];
const CT01_TEXTO =
  "A receita operacional líquida da WEG foi R$ 10.143,6 milhões no 2T26 [2] e R$ 10.860,8 milhões " +
  "no 3T26 [1]. A variação publicada foi de 7,1% [1].";

describe("chipsDeLados", () => {
  it("um chip por lado, com as páginas citadas daquele lado", () => {
    const chips = chipsDeLados(CT01_CITACOES, [WEG_2T26, WEG_3T26]);

    expect(chips.map((c) => [c.label, c.pages])).toEqual([
      ["WEGE3 · 2T26", [1]],
      ["WEGE3 · 3T26", [1]],
    ]);
  });

  it("lado ausente fica marcado como ausente, sem página", () => {
    const chips = chipsDeLados([cit(1, "WEGE3", "2T26", 4, TABELA_2T26)], [WEG_2T26, NATU_2T26]);

    expect(chips[1]).toMatchObject({ label: "NATU3 · 2T26", presente: false, pages: [] });
    expect(chips[0].presente).toBe(true);
  });
});

describe("cardsDeLados", () => {
  it("um card por lado presente, com o valor da primeira citação daquele lado no texto", () => {
    const cards = cardsDeLados(CT01_TEXTO, CT01_CITACOES, [WEG_2T26, WEG_3T26]);

    expect(cards.map((c) => [c.key, c.valor, c.n])).toEqual([
      ["WEGE3 · 2T26", "R$ 10.143,6 milhões", 2],
      ["WEGE3 · 3T26", "R$ 10.860,8 milhões", 1],
    ]);
  });

  it("lado ausente não ganha card", () => {
    const texto = "A receita da WEG foi R$ 10.143,6 milhões no 2T26 [2]. NATU3 · 2T26 não está na base.";
    const cards = cardsDeLados(texto, [cit(2, "WEGE3", "2T26", 1, TABELA_2T26)], [WEG_2T26, NATU_2T26]);

    expect(cards.map((c) => c.key)).toEqual(["WEGE3 · 2T26"]);
  });

  it("sem variação nos cards de comparação", () => {
    const cards = cardsDeLados(CT01_TEXTO, CT01_CITACOES, [WEG_2T26, WEG_3T26]);

    expect(cards.every((c) => !("deltas" in c))).toBe(true);
    expect(cards.map((c) => c.valor).join(" ")).not.toMatch(/7,1/);
  });

  it("a métrica vem da linha da tabela quando o valor citado bate com ela", () => {
    const texto = "Receita de 10.860.809 mil no 3T26 [1].";
    const cards = cardsDeLados(texto, [cit(1, "WEGE3", "3T26", 1, TABELA_3T26)], [WEG_3T26]);

    expect(cards[0]).toMatchObject({ valor: "10.860.809 mil", metrica: "Receita Operacional Líquida" });
  });
});

describe("variacaoPublicada", () => {
  it("aparece quando a resposta cita a variação do trecho que a publica", () => {
    expect(variacaoPublicada(CT01_TEXTO, CT01_CITACOES, [WEG_2T26, WEG_3T26])).toEqual({
      n: 1,
      label: "3T26 vs 2T26",
      text: "+7,1%",
    });
  });

  it("não aparece quando a resposta não cita a variação", () => {
    const texto =
      "A receita foi R$ 10.143,6 milhões no 2T26 [2] e R$ 10.860,8 milhões no 3T26 [1].";

    expect(variacaoPublicada(texto, CT01_CITACOES, [WEG_2T26, WEG_3T26])).toBeNull();
  });

  it("não aparece quando a Δ% é de outro par de trimestres", () => {
    const texto = "A variação foi de 7,1% [2]. A receita foi R$ 10.143,6 milhões no 2T26 [2].";

    expect(variacaoPublicada(texto, [cit(2, "WEGE3", "2T26", 1, TABELA_2T26)], [WEG_2T26, WEG_3T26]))
      .toBeNull();
  });

  it("não aparece com empresas diferentes", () => {
    const texto = "Variação de 7,1% [1].";
    const citacoes = [cit(1, "WEGE3", "3T26", 1, TABELA_3T26)];

    expect(variacaoPublicada(texto, citacoes, [WEG_3T26, { ...WEG_2T26, ticker: "ITUB4" }])).toBeNull();
  });
});

describe("valorDaClausula", () => {
  it("pega o valor com escala, e ignora o trimestre do próprio texto", () => {
    expect(valorDaClausula("receita de R$ 10.143,6 milhões no 2T26 ")).toBe("R$ 10.143,6 milhões");
    expect(valorDaClausula("lucro líquido 1.558.633 mil no 2T26 ")).toBe("1.558.633 mil");
    expect(valorDaClausula("margem de 32,9% no 3T26 ")).toBe("32,9%");
  });

  it("cláusula sem valor não dá nada", () => {
    expect(valorDaClausula("no 2T26 ")).toBeNull();
  });
});

describe("fontes por lado", () => {
  const citacoes = [
    cit(1, "WEGE3", "3T26", 1, TABELA_3T26),
    cit(2, "WEGE3", "2T26", 1, TABELA_2T26),
    cit(3, "WEGE3", "3T26", 9, "Trecho de texto."),
  ];

  it("agrupa por lado, com a ordem de n dentro de cada grupo", () => {
    const grupos = gruposDeFontes(citacoes, [WEG_2T26, WEG_3T26]);

    expect(grupos.map((g) => [g.label, g.citations.map((c) => c.n)])).toEqual([
      ["WEGE3 · 2T26", [2]],
      ["WEGE3 · 3T26", [1, 3]],
    ]);
    expect(ordemDeFontes(citacoes, [WEG_2T26, WEG_3T26]).map((c) => c.n)).toEqual([2, 1, 3]);
  });

  it("sem lados, a ordem é a de n (similaridade)", () => {
    expect(ordemDeFontes(citacoes, null).map((c) => c.n)).toEqual([1, 2, 3]);
  });
});
