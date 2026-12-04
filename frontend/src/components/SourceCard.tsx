import { highlightSegments } from "../lib/citation";
import type { CitationOut } from "../types";
import { IconExternal } from "./icons";

interface Props {
  citation: CitationOut;
  companyName: string;
  active: boolean;
  numbers: string[];
}

export function SourceCard({ citation, companyName, active, numbers }: Props) {
  // O #page=N é lido pelos leitores de PDF do navegador; o link abre em nova aba.
  const href = `${citation.source_url}#page=${citation.page}`;
  return (
    <article
      id={`source-${citation.n}`}
      data-active={active}
      className={`rounded-2xl border bg-surface p-4 transition duration-200 ${
        active ? "border-accent shadow-[0_0_0_3px_color-mix(in_srgb,var(--c-accent)_45%,transparent)]" : "border-line"
      }`}
    >
      <header className="flex items-start gap-3">
        <span className="flex size-7 shrink-0 items-center justify-center rounded-lg bg-primary font-mono text-xs font-semibold text-on-primary">
          {citation.n}
        </span>
        <div className="min-w-0 flex-1">
          <h3 className="text-sm font-semibold text-ink">{companyName}</h3>
          <p className="font-mono text-xs tabular-nums text-ink-soft">
            {citation.ticker} · {citation.quarter} · p. {citation.page}
          </p>
        </div>
      </header>
      <p className="mt-3 text-sm leading-relaxed text-ink-soft">
        {highlightSegments(citation.excerpt, numbers).map((segment, index) =>
          segment.hit ? (
            <mark key={index} className="rounded-sm bg-accent px-0.5 font-semibold text-on-accent">
              {segment.text}
            </mark>
          ) : (
            <span key={index}>{segment.text}</span>
          ),
        )}
      </p>
      <a
        href={href}
        target="_blank"
        rel="noopener noreferrer"
        className="mt-4 inline-flex min-h-11 items-center gap-1.5 rounded-lg border border-line px-3 text-sm font-medium text-link transition hover:border-primary focus-visible:outline-2 focus-visible:outline-primary"
      >
        Abrir PDF <IconExternal />
      </a>
    </article>
  );
}
