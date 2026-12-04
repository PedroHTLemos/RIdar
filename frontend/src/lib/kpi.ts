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

// KPI da resposta: a linha de tabela da primeira fonte (por número) cujo valor aparece na
// frase citada. Só o que está na linha entra; sem tabela, não há KPI.
export function buildKpi(answer: string | null, citations: CitationOut[]): Kpi | null {
  if (!answer) return null;
  for (const citation of [...citations].sort((a, b) => a.n - b.n)) {
    const numbers = numbersIn(sentenceForMarker(answer, citation.n));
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
  }
  return null;
}
