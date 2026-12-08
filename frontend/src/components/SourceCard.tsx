import { useState } from "react";
import { highlightSegments, unitForText } from "../lib/citation";
import { cn } from "../lib/cn";
import { focusedColumns, parseBlocks, type TableBlock } from "../lib/table";
import type { CitationOut } from "../types";
import { SourceTable } from "./SourceTable";

const TEXT_LONG = 240;

interface Props {
  citation: CitationOut;
  numbers: string[];
  active: boolean;
  onActivate: (n: number) => void;
}

// Unidade da ingestão só aparece onde o valor não é percentual.
function unitFor(block: TableBlock, numbers: string[], unit: string | null): string | null {
  if (!unit) return null;
  const values = block.rows.flatMap((row) => row.cells).filter((c) => c.kind === "value");
  const cited = values.find((c) => c.kind === "value" && numbers.includes(c.raw));
  const sample = cited ?? values[0];
  if (!sample || sample.kind !== "value") return null;
  return /%|\bpp\b/.test(sample.raw) ? null : unit;
}

export function SourceCard({ citation, numbers, active, onActivate }: Props) {
  const [expanded, setExpanded] = useState(false);
  const blocks = parseBlocks(citation.excerpt);
  const isTable = blocks.length > 0;
  const focus = blocks.map((block) => focusedColumns(block, numbers));
  const hasHiddenColumns = blocks.some((block, index) => block.columns.length > focus[index].keys.length);
  const canExpand = isTable ? hasHiddenColumns : citation.excerpt.length > TEXT_LONG;

  return (
    <article
      id={`fonte-${citation.n}`}
      data-active={active || undefined}
      onMouseEnter={() => onActivate(citation.n)}
      className={cn(
        "border-b border-line border-l-2",
        active ? "border-l-amber bg-panel-2" : "border-l-transparent",
      )}
    >
      <div className="flex items-center gap-2.5 px-3.5 pt-3 pb-2 font-mono text-xs">
        <span
          className={cn(
            "grid size-5 shrink-0 place-items-center text-[11px] font-semibold",
            active ? "bg-amber text-on-amber" : "bg-green-dim text-green",
          )}
          aria-hidden="true"
        >
          {citation.n}
        </span>
        <span className="font-semibold text-fg">{citation.ticker}</span>
        <span className="truncate text-fg-3">Release {citation.quarter}</span>
        <span className="ml-auto shrink-0 border border-line-2 px-1.5 py-px text-fg-2">
          p. {citation.page}
        </span>
      </div>

      {isTable ? (
        blocks.map((block, index) => (
          <SourceTable
            key={index}
            block={block}
            visibleKeys={expanded ? null : focus[index].keys}
            numbers={numbers}
            unit={unitFor(block, numbers, citation.unit ?? null)}
            active={active}
          />
        ))
      ) : (
        // O padding fica fora do parágrafo recolhido: dentro dele, o corte do line-clamp deixaria
        // aparecer um pedaço da 5ª linha na área de padding.
        <div className="px-3.5 pb-3">
          {unitForText(citation.excerpt, numbers, citation.unit ?? null) && (
            <p className="mb-1 font-mono text-[11px] text-fg-3">
              unidade: {unitForText(citation.excerpt, numbers, citation.unit ?? null)}
            </p>
          )}
          <p
            className={cn(
              "text-[13px] leading-[1.6] text-fg-2",
              canExpand && !expanded && "line-clamp-4",
            )}
          >
            {highlightSegments(citation.excerpt, numbers).map((segment, index) =>
              segment.hit ? (
                <mark
                  key={index}
                  className="bg-amber px-[3px] font-mono font-semibold text-on-amber"
                >
                  {segment.text}
                </mark>
              ) : (
                <span key={index}>{segment.text}</span>
              ),
            )}
          </p>
        </div>
      )}

      <div className="flex items-center justify-between gap-3 px-3.5 pb-3 font-mono text-[11.5px]">
        {canExpand ? (
          <button
            type="button"
            onClick={() => setExpanded((value) => !value)}
            aria-expanded={expanded}
            className="relative min-h-11 py-3 text-fg-3 after:absolute after:-inset-2 after:content-[''] hover:text-fg"
          >
            {expanded ? "− recolher" : "+ linhas do trecho"}
          </button>
        ) : (
          <span />
        )}
        <a
          href={citation.source_url}
          target="_blank"
          rel="noopener noreferrer"
          className="min-h-11 py-3 text-green hover:underline"
        >
          abrir PDF p. {citation.page} ↗
        </a>
      </div>
    </article>
  );
}
