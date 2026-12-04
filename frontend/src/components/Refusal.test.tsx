import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { refusalMessage } from "../lib/refusal";
import type { RefusalReason } from "../types";
import { Refusal } from "./Refusal";

const reasons: RefusalReason[] = [
  "company_not_in_base",
  "quarter_not_in_base",
  "out_of_scope",
  "no_relevant_context",
];

describe("Refusal", () => {
  it.each(reasons)("mostra mensagem amigável para %s", (reason) => {
    render(<Refusal reason={reason} onAction={() => undefined} />);

    expect(screen.getByRole("status")).toHaveTextContent(refusalMessage(reason));
  });

  it("não mostra recomendação de investimento como resposta", () => {
    expect(refusalMessage("out_of_scope")).toContain("Não dou opinião");
  });

  it("usa mensagem genérica quando o motivo não vem", () => {
    render(<Refusal reason={null} onAction={() => undefined} />);

    expect(screen.getByRole("status")).toHaveTextContent("Não consegui responder");
  });
});
