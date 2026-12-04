import { describe, expect, it } from "vitest";
import { splitAnswer } from "./answer-parts";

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
