import { numbersIn, sentenceForMarker } from "../lib/citation";
import { gruposDeFontes, ordemDeFontes } from "../lib/comparacao";
import type { CitationOut, LadoOut } from "../types";
import { cn } from "../lib/cn";
import { Panel, PanelHeader } from "./Panel";
import { SourceCard } from "./SourceCard";

export const VISIBLE_SOURCES = 3;

interface Props {
  citations: CitationOut[];
  lados?: LadoOut[] | null;
  answer: string | null;
  activeN: number | null;
  showAll: boolean;
  onShowAll: () => void;
  onActivate: (n: number) => void;
}

export function SourcesPanel({
  citations,
  lados,
  answer,
  activeN,
  showAll,
  onShowAll,
  onActivate,
}: Props) {
  const ordered = ordemDeFontes(citations, lados);
  const visible = showAll ? ordered : ordered.slice(0, VISIBLE_SOURCES);
  const hidden = ordered.length - visible.length;
  const visibleNs = new Set(visible.map((c) => c.n));

  const card = (citation: CitationOut) => (
    <SourceCard
      key={citation.n}
      citation={citation}
      numbers={answer ? numbersIn(sentenceForMarker(answer, citation.n)) : []}
      active={activeN === citation.n}
      onActivate={onActivate}
    />
  );

  // Comparação: os cartões visíveis, agrupados por lado com um cabeçalho curto em cada grupo.
  const grupos = lados && lados.length > 0 ? gruposDeFontes(citations, lados) : null;

  return (
    <Panel label="Fontes">
      <PanelHeader
        title="FONTES"
        right={`${ordered.length} · ${grupos ? "por lado" : "por similaridade"}`}
      />
      <div className={cn(ordered.length === 0 && "p-3.5")}>
        {ordered.length === 0 ? (
          <p className="font-mono text-xs text-fg-3">Sem fontes para esta resposta.</p>
        ) : null}
        {grupos
          ? grupos
              .map((grupo) => ({
                ...grupo,
                visible: grupo.citations.filter((c) => visibleNs.has(c.n)),
              }))
              .filter((grupo) => grupo.visible.length > 0)
              .map((grupo) => (
                <section key={grupo.key} aria-label={`Fontes de ${grupo.label}`}>
                  <h3 className="border-b border-line bg-panel-2 px-3.5 py-1.5 font-mono text-[11px] tracking-[0.06em] text-fg-2 uppercase">
                    {grupo.label}
                  </h3>
                  {grupo.visible.map(card)}
                </section>
              ))
          : visible.map(card)}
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
