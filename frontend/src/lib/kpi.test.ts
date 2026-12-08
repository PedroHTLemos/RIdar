import { describe, expect, it } from "vitest";
import type { CitationOut } from "../types";
import { buildKpi } from "./kpi";

const TABLE =
  "Receita Operacional Líquida | 3T26: 10.860.809 | 2T26: 10.143.555 | AH% 3T26 vs 2T26: 7,1% | " +
  "3T25: 10.271.522 | AH% 3T26 vs 3T25: 5,7% Lucro Líquido do Exercício | 3T26: 1.665.222";

const citation = (n: number, excerpt: string): CitationOut => ({
  n,
  ticker: "WEGE3",
  quarter: "3T26",
  page: 5,
  excerpt,
  source_url: "https://files.example.invalid/weg.pdf#page=5",
});

describe("buildKpi", () => {
  it("monta o KPI com a célula citada e os Δ% da mesma linha", () => {
    const answer = "A receita foi R$ 10.860.809 mil [1].";

    expect(buildKpi(answer, [citation(1, TABLE)])).toEqual({
      label: "Receita Operacional Líquida",
      col: "3T26",
      value: "10.860.809",
      deltas: [
        { right: "2T26", text: "+7,1%", negative: false },
        { right: "3T25", text: "+5,7%", negative: false },
      ],
      unit: null,
    });
  });

  it("usa a primeira fonte citada que contém o valor", () => {
    const answer = "Lucro de 1.665.222 mil [2]. Receita de 10.860.809 mil [1].";
    const kpi = buildKpi(answer, [citation(1, "Trecho sem tabela."), citation(2, TABLE)]);

    expect(kpi?.value).toBe("1.665.222");
    expect(kpi?.label).toBe("Lucro Líquido do Exercício");
  });

  it("não existe KPI sem tabela ou sem o valor na linha", () => {
    const text = "A receita foi R$ 10.860.809 mil [1].";

    expect(buildKpi(text, [citation(1, "Destaques sem tabela, 10.860.809.")])).toBeNull();
    expect(buildKpi("Sem número nenhum [1].", [citation(1, TABLE)])).toBeNull();
    expect(buildKpi(null, [citation(1, TABLE)])).toBeNull();
  });

  it("mostra a unidade gravada no chunk, e omite em valor percentual", () => {
    const withUnit = { ...citation(1, TABLE), unit: "R$ mil" };
    const answer = "A receita foi R$ 10.860.809 mil [1].";

    expect(buildKpi(answer, [withUnit])?.unit).toBe("R$ mil");
  });

  it("valor percentual não vira KPI, então não há unidade para mostrar", () => {
    const margin = {
      ...citation(1, "Margem Bruta | 3T26: 32,9% | 2T26: 33,2% | AH% 3T26 vs 2T26: -0,3 pp"),
      unit: "R$ mil",
    };

    expect(buildKpi("A margem foi de 32,9% [1].", [margin])).toBeNull();
  });

  it("usa a primeira citação no texto, não a de menor n (ce01: lucro contábil antes do recorrente)", () => {
    // n segue a similaridade: o recorrente (n=3) é o mais similar, mas o texto cita o contábil antes.
    const answer =
      "Lucro líquido contábil R$ 12.181 milhões [4]; resultado recorrente gerencial R$ 12.407 milhões [3].";
    const recorrente = "Resultado recorrente gerencial | 2T26: 12.407 | 1T26: 11.000";
    const contabil = "Lucro Líquido | 2T26: 12.181 | 1T26: 10.900";
    const kpi = buildKpi(answer, [citation(3, recorrente), { ...citation(4, contabil), ticker: "ITUB4" }]);

    expect(kpi?.label).toBe("Lucro Líquido");
    expect(kpi?.value).toBe("12.181");
  });

  it("cada número fica com a sua citação, mesmo na mesma frase", () => {
    const answer = "Receita de 10.860.809 mil [1] e lucro de 1.665.222 mil [2].";
    const kpi = buildKpi(answer, [citation(1, TABLE), citation(2, TABLE)]);

    expect(kpi?.value).toBe("10.860.809");
  });
});
