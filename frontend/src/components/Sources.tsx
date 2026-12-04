import type { CitationOut, CompanyOut } from "../types";
import { SourceCard } from "./SourceCard";

interface Props {
  citations: CitationOut[];
  companies: CompanyOut[];
  activeN: number | null;
}

export function Sources({ citations, companies, activeN }: Props) {
  if (citations.length === 0) return null;
  const names = new Map(companies.map((c) => [c.ticker, c.name]));
  return (
    <section aria-label="Fontes" className="mt-6 space-y-3">
      <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-500">Fontes</h2>
      {citations.map((citation) => (
        <SourceCard
          key={citation.n}
          citation={citation}
          companyName={names.get(citation.ticker) ?? citation.ticker}
          active={activeN === citation.n}
        />
      ))}
    </section>
  );
}
