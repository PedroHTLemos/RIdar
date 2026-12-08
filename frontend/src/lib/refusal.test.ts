import { describe, expect, it } from "vitest";
import { refusalLog, refusalMessage, refusalTitle } from "./refusal";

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

describe("mensagens dos limites da demo", () => {
  it("limite diário tem título e texto próprios", () => {
    expect(refusalTitle("daily_limit")).toBe("Limite diário da demo.");
    expect(refusalMessage("daily_limit")).toBe("A demo atingiu o limite de hoje. Volta amanhã.");
  });

  it("orçamento esgotado aponta para o GitHub só quando o link do repositório está visível", () => {
    expect(refusalTitle("budget_exhausted")).toBe("Orçamento da demo esgotado.");
    expect(refusalMessage("budget_exhausted", "https://github.com/PedroHTLemos/RIdar")).toBe(
      "A demo atingiu o orçamento. Veja o código no GitHub.",
    );
  });

  it("sem link do repositório, a mensagem de orçamento não cita o GitHub", () => {
    const texto = refusalMessage("budget_exhausted", null);
    expect(texto).toBe("A demo atingiu o orçamento de uso.");
    expect(texto).not.toMatch(/github/i);
  });

  it("os motivos novos não mostram busca no log", () => {
    expect(refusalLog("daily_limit", null)).toEqual([
      { ok: false, text: "limite diário da demo atingido" },
    ]);
    expect(refusalLog("budget_exhausted", null)[0]?.text).toContain("nenhuma chamada ao modelo");
  });
});
