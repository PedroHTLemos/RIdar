import { numbersIn, sentenceForMarker } from "../lib/citation";
import type { CitationOut } from "../types";
import { cn } from "../lib/cn";
import { Panel, PanelHeader } from "./Panel";
import { SourceCard } from "./SourceCard";

export const VISIBLE_SOURCES = 3;

interface Props {
  citations: CitationOut[];
  answer: string | null;
  activeN: number | null;
  showAll: boolean;
  onShowAll: () => void;
  onActivate: (n: number) => void;
}

export function SourcesPanel({ citations, answer, activeN, showAll, onShowAll, onActivate }: Props) {
  const sorted = [...citations].sort((a, b) => a.n - b.n);
  const visible = showAll ? sorted : sorted.slice(0, VISIBLE_SOURCES);
  const hidden = sorted.length - visible.length;
  return (
    <Panel label="Fontes">
      <PanelHeader title="FONTES" right={`${sorted.length} · ordenadas por citação`} />
      <div className={cn(sorted.length === 0 && "p-3.5")}>
        {sorted.length === 0 ? (
          <p className="font-mono text-xs text-fg-3">Sem fontes para esta resposta.</p>
        ) : null}
        {visible.map((citation) => (
          <SourceCard
            key={citation.n}
            citation={citation}
            numbers={answer ? numbersIn(sentenceForMarker(answer, citation.n)) : []}
            active={activeN === citation.n}
            onActivate={onActivate}
          />
        ))}
        {hidden > 0 ? (
          <button
            type="button"
            onClick={onShowAll}
            className="flex min-h-11 w-full items-center px-3.5 text-left font-mono text-[11.5px] text-fg-3 hover:text-fg"
          >
            + {hidden} {hidden === 1 ? "fonte" : "fontes"}
          </button>
        ) : null}
      </div>
    </Panel>
  );
}
