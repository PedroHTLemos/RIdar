import { describe, expect, it } from "vitest";
import { refusalLog } from "./refusal";

describe("refusalLog", () => {
  it("mostra a similaridade abaixo do mínimo, com vírgula decimal", () => {
    const lines = refusalLog("no_relevant_context", {
      top_k: 8,
      retrieved: 5,
      top_similarity: 0.61,
      min_similarity: 0.68,
    });

    expect(lines.map((line) => line.text)).toContain(
      "similaridade do melhor trecho 0,61 < mínimo 0,68",
    );
    expect(lines.find((line) => line.text.startsWith("similaridade"))?.ok).toBe(false);
  });

  it("recusa antecipada não tem linha de busca", () => {
    const lines = refusalLog("company_not_in_base", null);

    expect(lines).toEqual([{ ok: false, text: "empresa fora da base" }]);
  });
});
