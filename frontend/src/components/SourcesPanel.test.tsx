import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { CitationOut } from "../types";
import { SourcesPanel } from "./SourcesPanel";

const citation = (n: number): CitationOut => ({
  n,
  ticker: "WEGE3",
  quarter: "3T26",
  page: n,
  excerpt: "Receita líquida de 10.860.809 no trimestre.",
  source_url: "https://files.example.invalid/weg-3t26.pdf",
  unit: null,
});

describe("SourcesPanel", () => {
  it("o cabeçalho diz que as fontes estão por similaridade, com a contagem", () => {
    render(
      <SourcesPanel
        citations={[citation(2), citation(1)]}
        answer="A receita foi 10.860.809 [1][2]."
        activeN={null}
        showAll
        onShowAll={vi.fn()}
        onActivate={vi.fn()}
      />,
    );

    expect(screen.getByText("2 · por similaridade")).toBeInTheDocument();
    expect(screen.queryByText(/ordenadas/)).toBeNull();
  });
});
