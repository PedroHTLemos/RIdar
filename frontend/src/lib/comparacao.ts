// Comparação (dois ou mais lados, empresa x trimestre). Tudo vem da API e do texto citado: o
// frontend não calcula variação. A variação só aparece quando um trecho citado a publica.

import type { CitationOut, LadoOut } from "../types";
import { citedInOrder, clausesForMarker, kpiFor, numbersForMarker } from "./kpi";
import { deltaLabel, parseRows } from "./table";

export function rotuloLado(lado: LadoOut): string {
  return `${lado.ticker} · ${lado.trimestre ?? "—"}`;
}

export function citacaoDoLado(citation: CitationOut, lado: LadoOut): boolean {
  return citation.ticker === lado.ticker && citation.quarter === lado.trimestre;
}

// Chip do topo: um por lado, com as páginas citadas desse lado. Lado ausente fica sem páginas.
export interface ChipLado {
  key: string;
  label: string;
  presente: boolean;
  pages: number[];
}

export function chipsDeLados(citations: CitationOut[], lados: LadoOut[]): ChipLado[] {
  return lados.map((lado) => ({
    key: rotuloLado(lado),
    label: rotuloLado(lado),
    presente: lado.presente,
    pages: lado.presente
      ? [...new Set(citations.filter((c) => citacaoDoLado(c, lado)).map((c) => c.page))].sort(
          (a, b) => a - b,
        )
      : [],
  }));
}

// Card de um lado: o valor da primeira citação desse lado no texto da resposta, como está escrito
// na frase citada (ex.: "R$ 10.143,6 milhões"). A métrica vem da tabela do trecho, quando há.
export interface CardLado {
  key: string;
  n: number | null;
  valor: string | null;
  metrica: string | null;
}

const VALOR =
  /(?<![\w.,])((?:R\$|US\$)\s?)?\d[\d.,]*\d(?:\s?%|\s(?:milhões|milhão|bilhões|bilhão|mil)(?!\w))?(?!\w)/;

// Primeiro valor (moeda, escala ou percentual) da cláusula; null se a cláusula não traz valor.
export function valorDaClausula(clause: string): string | null {
  return VALOR.exec(clause)?.[0] ?? null;
}

export function cardsDeLados(answer: string | null, citations: CitationOut[], lados: LadoOut[]): CardLado[] {
  if (!answer) return [];
  const ordem = citedInOrder(answer);
  return lados
    .filter((lado) => lado.presente)
    .map((lado) => {
      const doLadoNoTexto = ordem.filter((n) =>
        citations.some((c) => c.n === n && citacaoDoLado(c, lado)),
      );
      for (const n of doLadoNoTexto) {
        const citation = citations.find((c) => c.n === n);
        if (!citation) continue;
        const valor = clausesForMarker(answer, n).map(valorDaClausula).find((v) => v !== null) ?? null;
        if (valor === null) continue;
        const metrica = kpiFor(citation, numbersForMarker(answer, n))?.label ?? null;
        return { key: rotuloLado(lado), n, valor, metrica };
      }
      return { key: rotuloLado(lado), n: doLadoNoTexto[0] ?? null, valor: null, metrica: null };
    });
}

// Variação publicada entre os dois lados (mesma empresa, trimestres diferentes), só quando um
// trecho citado traz essa Δ% na linha e o número aparece na frase citada.
export interface VariacaoPublicada {
  n: number;
  label: string;
  text: string;
}

export function variacaoPublicada(
  answer: string | null,
  citations: CitationOut[],
  lados: LadoOut[],
): VariacaoPublicada | null {
  if (!answer) return null;
  const presentes = lados.filter((lado) => lado.presente && lado.trimestre);
  if (presentes.length !== 2) return null;
  const [a, b] = presentes;
  if (a.ticker !== b.ticker || a.trimestre === b.trimestre) return null;
  for (const n of citedInOrder(answer)) {
    const citation = citations.find((c) => c.n === n);
    if (!citation || citation.ticker !== a.ticker) continue;
    const numbers = numbersForMarker(answer, n);
    for (const row of parseRows(citation.excerpt)) {
      for (const cell of row.cells) {
        if (cell.kind !== "delta") continue;
        const mesmoPar =
          (cell.left === a.trimestre && cell.right === b.trimestre) ||
          (cell.left === b.trimestre && cell.right === a.trimestre);
        if (!mesmoPar || !numbers.includes(numeroDaVariacao(cell.raw))) continue;
        return {
          n,
          label: `${cell.left} vs ${cell.right}`,
          text: deltaLabel(cell),
        };
      }
    }
  }
  return null;
}

// "7,1%" -> "7,1"; "(0,9%)" -> "0,9"; "-0,3 pp" -> "0,3". É o número como aparece na frase citada.
function numeroDaVariacao(raw: string): string {
  return raw
    .replace(/[()]/g, "")
    .replace(/\s*(%|pp)\s*$/, "")
    .replace(/^[+-]/, "")
    .trim();
}

// Fontes agrupadas por lado, cada grupo com a ordem de n. Citação de nenhum lado vai ao fim.
export interface GrupoFontes {
  key: string;
  label: string;
  citations: CitationOut[];
}

export function gruposDeFontes(citations: CitationOut[], lados: LadoOut[]): GrupoFontes[] {
  const sorted = [...citations].sort((a, b) => a.n - b.n);
  const presentes = lados.filter((lado) => lado.presente);
  const grupos: GrupoFontes[] = presentes
    .map((lado) => ({
      key: rotuloLado(lado),
      label: rotuloLado(lado),
      citations: sorted.filter((c) => citacaoDoLado(c, lado)),
    }))
    .filter((grupo) => grupo.citations.length > 0);
  const sobra = sorted.filter((c) => !presentes.some((lado) => citacaoDoLado(c, lado)));
  if (sobra.length > 0) grupos.push({ key: "outras", label: "Outras fontes", citations: sobra });
  return grupos;
}

// Ordem de exibição das fontes (a que o painel mostra): pergunta simples segue n; comparação,
// agrupada por lado.
export function ordemDeFontes(citations: CitationOut[], lados: LadoOut[] | null | undefined): CitationOut[] {
  if (!lados || lados.length === 0) return [...citations].sort((a, b) => a.n - b.n);
  return gruposDeFontes(citations, lados).flatMap((grupo) => grupo.citations);
}
