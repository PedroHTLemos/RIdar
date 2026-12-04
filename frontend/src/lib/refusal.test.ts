import { describe, expect, it } from "vitest";
import { refusalLog } from "./refusal";

describe("refusalLog", () => {
  it("limiar: similaridade abaixo do mínimo, com vírgula decimal", () => {
    const lines = refusalLog("no_relevant_context", {
      top_k: 8,
      retrieved: 5,
      top_similarity: 0.61,
      min_similarity: 0.68,
    });

    expect(lines).toContainEqual({ ok: false, text: "similaridade 0,61 < mínimo 0,68" });
    expect(lines.some((line) => line.text.includes("o modelo"))).toBe(false);
  });

  it("modelo: similaridade acima do mínimo e o modelo não achou o dado", () => {
    const lines = refusalLog("no_relevant_context", {
      top_k: 8,
      retrieved: 8,
      top_similarity: 0.76,
      min_similarity: 0.68,
    });

    expect(lines.slice(-2)).toEqual([
      { ok: true, text: "similaridade 0,76 ≥ mínimo 0,68" },
      { ok: false, text: "o modelo não encontrou o dado nos trechos recuperados" },
    ]);
  });

  it("recusa antecipada (empresa fora da base) mostra só o motivo, sem busca", () => {
    const lines = refusalLog("company_not_in_base", null);

    expect(lines).toEqual([{ ok: false, text: "empresa fora da base" }]);
  });
});
