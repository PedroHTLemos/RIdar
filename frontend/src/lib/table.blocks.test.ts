import { describe, expect, it } from "vitest";
import { EXCERPT_4, EXCERPT_7 } from "./fixtures";
import { cellKey, focusedColumns, parseBlocks } from "./table";

describe("parseBlocks", () => {
  it("trecho 4 real: as quatro linhas usam as mesmas colunas e ficam alinhadas", () => {
    const blocks = parseBlocks(EXCERPT_4);

    expect(blocks).toHaveLength(1);
    expect(blocks[0].columns.map((c) => c.header)).toEqual([
      "3T26",
      "2T26",
      "Δ%",
      "3T25",
      "Δ%",
      "09M26",
      "09M25",
      "Δ%",
    ]);
    expect(blocks[0].rows.map((row) => row.label)).toEqual([
      "Retorno Sobre o Capital Investido",
      "Receita Operacional Líquida",
      "Mercado Interno",
      "Mercado Externo",
    ]);
  });

  it("trecho 4 real: cada valor fica na chave do próprio período", () => {
    const [block] = parseBlocks(EXCERPT_4);
    const receita = block.rows.find((row) => row.label === "Receita Operacional Líquida");

    const byKey = new Map(receita!.cells.map((cell) => [cellKey(cell), cell]));
    const cell3T26 = byKey.get("v:3T26");
    const cell09M25 = byKey.get("v:09M25");
    expect(cell3T26?.kind === "value" && cell3T26.raw).toBe("10.860.809");
    expect(cell09M25?.kind === "value" && cell09M25.raw).toBe("30.557.320");
  });

  it("trecho 7 real: linhas com a mesma estrutura formam um só bloco", () => {
    const blocks = parseBlocks(EXCERPT_7);

    expect(blocks).toHaveLength(1);
    expect(blocks[0].rows).toHaveLength(3);
  });

  it("estrutura diferente começa um bloco novo, com cabeçalho próprio", () => {
    const text =
      "Receita | 3T26: 10 | 2T26: 9 | AH% 3T26 vs 2T26: 11,1%\n" +
      "Dívida | 2T26: 5 | 1T26: 4 | AH% 2T26 vs 1T26: 25,0%";

    const blocks = parseBlocks(text);

    expect(blocks).toHaveLength(2);
    expect(blocks[0].columns.map((c) => c.header)).toEqual(["3T26", "2T26", "Δ%"]);
    expect(blocks[1].columns.map((c) => c.header)).toEqual(["2T26", "1T26", "Δ%"]);
  });

  it("texto corrido não vira bloco", () => {
    expect(parseBlocks("Destaques: a receita foi de R$ 10.860,8 milhões.")).toEqual([]);
  });
});

describe("focusedColumns", () => {
  it("trecho 4 real: mostra o período citado, o comparável e a Δ% entre eles", () => {
    const [block] = parseBlocks(EXCERPT_4);

    const focus = focusedColumns(block, ["10.860.809"]);

    expect(focus.cited).toBe("3T26");
    expect(focus.comparable).toBe("2T26");
    expect(focus.keys).toEqual(["v:3T26", "v:2T26", "d:3T26:2T26"]);
  });

  it("sem número citado na tabela, mostra os dois primeiros períodos", () => {
    const [block] = parseBlocks(EXCERPT_4);

    expect(focusedColumns(block, ["99,9"]).keys).toEqual([
      "v:3T26",
      "v:2T26",
      "d:3T26:2T26",
    ]);
  });
});
