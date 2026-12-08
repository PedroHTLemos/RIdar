import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { EXCERPT_4 } from "../lib/fixtures";
import type { CitationOut } from "../types";
import { SourceCard } from "./SourceCard";

const citation = (excerpt: string, extra: Partial<CitationOut> = {}): CitationOut => ({
  n: 1,
  ticker: "WEGE3",
  quarter: "3T26",
  page: 5,
  excerpt,
  source_url: "https://files.example.invalid/weg-3t26.pdf#page=5",
  ...extra,
});

function renderCard(item: CitationOut, numbers: string[]) {
  return render(
    <SourceCard citation={item} numbers={numbers} active={false} onActivate={vi.fn()} />,
  );
}

describe("SourceCard", () => {
  it("trecho 4 real: mostra só o período citado, o comparável e a Δ% entre eles", () => {
    renderCard(citation(EXCERPT_4), ["10.860.809"]);

    const table = screen.getByRole("table");
    const headers = within(table)
      .getAllByRole("columnheader")
      .map((th) => th.textContent);
    expect(headers).toEqual(["", "3T26", "2T26", "Δ%"]);
    expect(within(table).queryByText("09M26")).toBeNull();
  });

  it("'+ linhas do trecho' mostra todas as colunas e recolhe de volta", async () => {
    renderCard(citation(EXCERPT_4), ["10.860.809"]);
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "+ linhas do trecho" }));

    expect(within(screen.getByRole("table")).getByText("09M26")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "− recolher" }));
    expect(within(screen.getByRole("table")).queryByText("09M26")).toBeNull();
  });

  it("realça o valor citado e marca Δ% positivo e negativo", () => {
    renderCard(citation(EXCERPT_4), ["10.860.809"]);

    const cited = screen.getByText("10.860.809");
    expect(cited.className).toContain("bg-amber");
    expect(screen.getByText("+7,1%").className).toContain("text-green");
  });

  it("mostra a unidade gravada no cabeçalho quando o valor citado não é percentual", () => {
    renderCard(citation(EXCERPT_4, { unit: "R$ mil" }), ["10.860.809"]);

    expect(within(screen.getByRole("table")).getByText("R$ mil")).toBeInTheDocument();
  });

  it("não mostra unidade em linha percentual", () => {
    renderCard(citation(EXCERPT_4, { unit: "R$ mil" }), ["33,2"]);

    expect(within(screen.getByRole("table")).queryByText("R$ mil")).toBeNull();
  });

  it("a coluna do rótulo fica fixa na rolagem horizontal", () => {
    renderCard(citation(EXCERPT_4), ["10.860.809"]);

    const label = screen.getByText("Receita Operacional Líquida");
    expect(label.className).toContain("sticky");
    expect(label.className).toContain("left-0");
  });

  it("trecho de texto marca só os números citados", () => {
    renderCard(citation("A receita foi de R$ 10.860.809 mil, e a margem de 32,3%."), [
      "10.860.809",
    ]);

    const marks = document.querySelectorAll("mark");
    expect([...marks].map((m) => m.textContent)).toEqual(["10.860.809"]);
  });

  it("link do PDF abre em nova aba com rel seguro", () => {
    renderCard(citation("Trecho qualquer."), []);

    const link = screen.getByRole("link", { name: /abrir PDF p\. 5/ });
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("trecho de texto mostra a unidade do release junto do excerto", () => {
    renderCard(
      citation("A receita líquida foi de 10.860.809 no trimestre.", { unit: "R$ mil" }),
      ["10.860.809"],
    );

    expect(screen.getByText("unidade: R$ mil")).toBeInTheDocument();
  });

  it("trecho de texto sem unidade não mostra a linha de unidade", () => {
    renderCard(citation("A receita líquida foi de 10.860.809 no trimestre."), ["10.860.809"]);

    expect(screen.queryByText(/^unidade:/)).toBeNull();
  });
});
