import { numbersIn, sentenceForMarker } from "../lib/citation";
import type { CitationOut, CompanyOut } from "../types";
import { SourceCard } from "./SourceCard";

interface Props {
  answer: string;
  citations: CitationOut[];
  companies: CompanyOut[];
  activeN: number | null;
}

export function Sources({ answer, citations, companies, activeN }: Props) {
  if (citations.length === 0) return null;
  const names = new Map(companies.map((c) => [c.ticker, c.name]));
  return (
    <section aria-labelledby="fontes-titulo" className="space-y-3">
      <h2 id="fontes-titulo" className="font-display text-base font-semibold text-ink">
        Fontes
      </h2>
      {citations.map((citation) => (
        <SourceCard
          key={citation.n}
          citation={citation}
          companyName={names.get(citation.ticker) ?? citation.ticker}
          active={activeN === citation.n}
          numbers={numbersIn(sentenceForMarker(answer, citation.n))}
        />
      ))}
    </section>
  );
}
