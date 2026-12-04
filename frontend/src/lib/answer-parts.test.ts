import { describe, expect, it } from "vitest";
import { splitAnswer, splitEmphasis } from "./answer-parts";

describe("splitAnswer", () => {
  it("separa texto e marcadores na ordem em que aparecem", () => {
    expect(splitAnswer("A receita foi R$ 10 mil [1] e o lucro [2].")).toEqual([
      { kind: "text", text: "A receita foi R$ 10 mil " },
      { kind: "marker", n: 1 },
      { kind: "text", text: " e o lucro " },
      { kind: "marker", n: 2 },
      { kind: "text", text: "." },
    ]);
  });

  it("aceita marcadores colados e resposta sem marcador", () => {
    expect(splitAnswer("Sem fonte.")).toEqual([{ kind: "text", text: "Sem fonte." }]);
    expect(splitAnswer("[1][2]")).toEqual([
      { kind: "marker", n: 1 },
      { kind: "marker", n: 2 },
    ]);
  });
});

describe("splitEmphasis", () => {
  it("destaca a unidade inteira, sem cortar 'milhões' em 'mil'", () => {
    const parts = splitEmphasis("equivalente a R$ 10.860,8 milhões no texto.");

    expect(parts.filter((p) => p.strong).map((p) => p.text)).toEqual(["R$ 10.860,8 milhões"]);
  });
});
