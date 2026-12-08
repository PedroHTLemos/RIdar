import type { CitationOut } from "../types";
import { numbersIn, sentenceForMarker } from "./citation";
import { deltaLabel, parseRows, type DeltaCell } from "./table";

export interface KpiDelta {
  right: string;
  text: string;
  negative: boolean;
}

export interface Kpi {
  label: string;
  col: string;
  value: string;
  // Unidade gravada pela ingestão no chunk. Omitida quando o valor é percentual.
  unit: string | null;
  deltas: KpiDelta[];
}

// Números das citações na ordem em que aparecem no texto da resposta (cada n uma vez).
// Essa é a ordem de leitura: não é a de n, que o backend numera por similaridade.
export function citedInOrder(answer: string | null): number[] {
  if (!answer) return [];
  const seen = new Set<number>();
  for (const match of answer.matchAll(/\[(\d+)\]/g)) seen.add(Number(match[1]));
  return [...seen];
}

// Cláusulas que terminam em cada ocorrência do marcador [n], na ordem do texto. Cláusula: do começo
// da frase, ou do marcador anterior, até [n]. Em "lucro R$ 12.181 milhões [4]; recorrente R$ 12.407
// milhões [3]", a de [4] é "lucro R$ 12.181 milhões ".
export function clausesForMarker(answer: string, n: number): string[] {
  const clauses: string[] = [];
  for (const match of answer.matchAll(new RegExp(`\\[${n}\\]`, "g"))) {
    const before = answer.slice(0, match.index);
    const sentenceEnd = [...before.matchAll(/[.!?](?=\s)/g)].at(-1)?.index ?? -1;
    const start = Math.max(before.lastIndexOf("]"), sentenceEnd);
    clauses.push(before.slice(start + 1));
  }
  return clauses;
}

// Cláusula da primeira ocorrência de [n] ("" se o marcador não está no texto).
export function clauseForMarker(answer: string, n: number): string {
  return clausesForMarker(answer, n)[0] ?? "";
}

// Números de todas as cláusulas do marcador [n]. Sem número nelas (ex.: "... mil. [1]"), vale a frase.
export function numbersForMarker(answer: string, n: number): string[] {
  const clause = numbersIn(clausesForMarker(answer, n).join(" "));
  return clause.length > 0 ? clause : numbersIn(sentenceForMarker(answer, n));
}

// KPI de uma citação: a linha de tabela cujo valor aparece nos números citados. Só o que está na
// linha entra; sem tabela ou sem o valor na linha, não há KPI.
export function kpiFor(citation: CitationOut, numbers: string[]): Kpi | null {
  for (const row of parseRows(citation.excerpt)) {
    for (const cell of row.cells) {
      if (cell.kind !== "value" || !numbers.includes(cell.raw)) continue;
      const deltas = row.cells
        .filter((c): c is DeltaCell => c.kind === "delta" && c.left === cell.col)
        .map((c) => ({ right: c.right, text: deltaLabel(c), negative: c.negative }));
      const isPercent = /%|\bpp\b/.test(cell.raw);
      return {
        label: row.label,
        col: cell.col,
        value: cell.raw,
        unit: isPercent ? null : (citation.unit ?? null),
        deltas,
      };
    }
  }
  return null;
}

// KPI da pergunta simples: a primeira citação no texto da resposta que dá um KPI.
export function buildKpi(answer: string | null, citations: CitationOut[]): Kpi | null {
  if (!answer) return null;
  for (const n of citedInOrder(answer)) {
    const citation = citations.find((c) => c.n === n);
    if (!citation) continue;
    const kpi = kpiFor(citation, numbersForMarker(answer, n));
    if (kpi) return kpi;
  }
  return null;
}
