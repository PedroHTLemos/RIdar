import { describe, expect, it } from "vitest";
import { highlightSegments, numbersIn, sentenceForMarker, unitForText } from "./citation";

describe("sentenceForMarker", () => {
  it("pega a frase que contém o marcador, sem os colchetes", () => {
    const answer = "O lucro foi R$ 12.164 milhões [1]. O retorno foi 24,3% [2].";
    expect(sentenceForMarker(answer, 2)).toBe("O retorno foi 24,3%.");
    expect(sentenceForMarker(answer, 1)).toBe("O lucro foi R$ 12.164 milhões.");
  });
});

describe("numbersIn", () => {
  it("extrai valores e ignora rótulos de trimestre", () => {
    expect(numbersIn("A receita foi R$ 10.860.809 mil em 3T26, alta de 24,3%.")).toEqual([
      "10.860.809",
      "24,3",
    ]);
  });
});

describe("highlightSegments", () => {
  it("marca somente os números citados", () => {
    const segments = highlightSegments("Receita 10.860.809 e 3T26 e 1.646.544.", ["10.860.809"]);
    expect(segments).toEqual([
      { text: "Receita ", hit: false },
      { text: "10.860.809", hit: true },
      { text: " e 3T26 e 1.646.544.", hit: false },
    ]);
  });

  it("não marca parte de outro número", () => {
    const segments = highlightSegments("valor 110.860.809", ["10.860.809"]);
    expect(segments.some((s) => s.hit)).toBe(false);
  });

  it("devolve o trecho inteiro quando não há número", () => {
    expect(highlightSegments("sem número", [])).toEqual([{ text: "sem número", hit: false }]);
  });
});

describe("unitForText", () => {
  it("mostra a unidade do trecho quando o valor citado não é percentual", () => {
    expect(
      unitForText("Receita líquida de 10.860.809 no trimestre.", ["10.860.809"], "R$ mil"),
    ).toBe("R$ mil");
  });

  it("não mostra a unidade quando o número citado é percentual", () => {
    expect(unitForText("A margem ficou em 24,3% no trimestre.", ["24,3"], "R$ mil")).toBeNull();
  });

  it("sem unidade ou sem número no trecho, não mostra nada", () => {
    expect(unitForText("Texto sem valores.", ["10.860.809"], "R$ mil")).toBeNull();
    expect(unitForText("Receita de 10.860.809.", ["10.860.809"], null)).toBeNull();
  });
});
