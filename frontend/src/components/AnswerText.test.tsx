import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { CitationOut } from "../types";
import { AnswerText } from "./AnswerText";

const citation: CitationOut = {
  n: 1,
  ticker: "WEGE3",
  quarter: "3T26",
  page: 1,
  excerpt: "Receita Operacional Líquida",
  source_url: "https://files.example.invalid/weg.pdf",
};

describe("AnswerText", () => {
  it("transforma marcadores com fonte em botões e chama onSelect ao clicar", async () => {
    const onSelect = vi.fn();
    render(
      <AnswerText
        answer="A receita foi R$ 10.860.809 mil [1]."
        citations={[citation]}
        activeN={null}
        onSelect={onSelect}
        onHover={() => undefined}
      />,
    );

    await userEvent.click(screen.getByRole("button", { name: "Ver fonte 1" }));

    expect(onSelect).toHaveBeenCalledWith(1);
    expect(screen.getByText(/A receita foi R\$ 10\.860\.809 mil/)).toBeInTheDocument();
  });

  it("mostra marcador sem fonte correspondente como texto, sem botão", () => {
    render(
      <AnswerText
        answer="Valor citado [7]."
        citations={[citation]}
        activeN={null}
        onSelect={() => undefined}
        onHover={() => undefined}
      />,
    );

    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(screen.getByText("[7]")).toBeInTheDocument();
  });

  it("marca o botão da fonte ativa com aria-pressed", () => {
    render(
      <AnswerText
        answer="Receita [1]."
        citations={[citation]}
        activeN={1}
        onSelect={() => undefined}
        onHover={() => undefined}
      />,
    );

    expect(screen.getByRole("button", { name: "Ver fonte 1" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });
});
