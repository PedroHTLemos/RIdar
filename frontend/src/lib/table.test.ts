import { describe, expect, it } from "vitest";
import { deltaLabel, isTable, parseRows } from "./table";

const TWO_ROWS =
  "Receita Operacional Líquida | 3T26: 10.860.809 | 2T26: 10.143.555 | AH% 3T26 vs 2T26: 7,1% | " +
  "3T25: 10.271.522 | AH% 3T26 vs 3T25: 5,7% Lucro Líquido do Exercício | 3T26: 1.665.222 | " +
  "2T26: 1.558.633 | AH% 3T26 vs 2T26: -6,8% | 3T25: 1.650.469 | AH% 3T26 vs 3T25: (0,9%)";

describe("parseRows", () => {
  it("separa as linhas coladas no mesmo texto e lê rótulo, valores e Δ%", () => {
    const rows = parseRows(TWO_ROWS);

    expect(rows).toHaveLength(2);
    expect(rows[0].label).toBe("Receita Operacional Líquida");
    expect(rows[0].cells[0]).toEqual({ kind: "value", col: "3T26", raw: "10.860.809" });
    expect(rows[0].cells[2]).toEqual({
      kind: "delta",
      left: "3T26",
      right: "2T26",
      raw: "7,1%",
      negative: false,
    });
    expect(rows[1].label).toBe("Lucro Líquido do Exercício");
  });

  it("marca Δ% negativo, com sinal ou entre parênteses", () => {
    const rows = parseRows(TWO_ROWS);
    const negatives = rows[1].cells.filter((c) => c.kind === "delta");

    expect(negatives.map((c) => c.kind === "delta" && c.negative)).toEqual([true, true]);
  });

  it("separa linhas com variação em pontos percentuais", () => {
    const text =
      "Retorno Sobre o Capital | 3T26: 33,2% | 2T26: 33,6% | AH% 3T26 vs 2T26: -0,4 pp " +
      "Mercado Interno | 3T26: 4.073.420 | 2T26: 3.972.553 | AH% 3T26 vs 2T26: 2,5%";

    const rows = parseRows(text);

    expect(rows.map((row) => row.label)).toEqual(["Retorno Sobre o Capital", "Mercado Interno"]);
  });

  it("não encontra tabela em texto corrido", () => {
    const text = "Destaques A Receita Operacional Líquida foi de R$ 10.860,8 milhões, 5,7% superior.";

    expect(parseRows(text)).toEqual([]);
    expect(isTable(text)).toBe(false);
  });
});

describe("deltaLabel", () => {
  it("põe sinal explícito em Δ% positivo, negativo e entre parênteses", () => {
    const rows = parseRows(TWO_ROWS);
    const receita = rows[0].cells.filter((c) => c.kind === "delta");
    const lucro = rows[1].cells.filter((c) => c.kind === "delta");

    expect(deltaLabel(receita[0] as never)).toBe("+7,1%");
    expect(deltaLabel(lucro[0] as never)).toBe("-6,8%");
    expect(deltaLabel(lucro[1] as never)).toBe("-0,9%");
  });
});

describe("coluna D", () => {
  it("o D logo depois das duas primeiras colunas é a variação entre elas", () => {
    const [row] = parseRows("Receita Líquida | 3T26: 10.860.809 | 2T26: 10.143.555 | D: 7,1%");

    expect(row.cells).toEqual([
      { kind: "value", col: "3T26", raw: "10.860.809" },
      { kind: "value", col: "2T26", raw: "10.143.555" },
      { kind: "delta", left: "3T26", right: "2T26", raw: "7,1%", negative: false },
    ]);
  });

  it("outros D não viram coluna de período chamada D", () => {
    const [row] = parseRows(
      "Margem Financeira | 3T26: 1.325 | 2T26: 931 | D: 42,3% | 3T25: 902 | D: 46,9%",
    );

    expect(row.cells.filter((c) => c.kind === "value").map((c) => c.col)).toEqual(["3T26", "2T26", "3T25"]);
    expect(row.cells.filter((c) => c.kind === "value" && c.col === "D")).toHaveLength(0);
  });
});

