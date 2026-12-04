import type { CompanyOut } from "../types";

interface Props {
  companies: CompanyOut[];
}

export function Coverage({ companies }: Props) {
  if (companies.length === 0) return null;
  return (
    <section id="cobertura" aria-labelledby="cobertura-titulo" className="space-y-3">
      <h2 id="cobertura-titulo" className="font-display text-lg font-semibold text-ink">
        Empresas e trimestres na base
      </h2>
      <ul className="grid gap-2 sm:grid-cols-2">
        {companies.map((company) => (
          <li
            key={company.ticker}
            className="flex min-w-0 items-center justify-between gap-3 rounded-xl border border-line bg-surface px-4 py-3"
          >
            <div className="min-w-0">
              <p className="font-mono text-sm font-semibold tracking-wide text-ink">{company.ticker}</p>
              <p className="truncate text-sm text-ink-soft">{company.name}</p>
            </div>
            <ul className="flex shrink-0 gap-1.5" aria-label={`Trimestres de ${company.ticker}`}>
              {company.quarters.map((quarter) => (
                <li
                  key={quarter}
                  className="rounded-full border border-line px-2.5 py-0.5 font-mono text-xs tabular-nums text-ink"
                >
                  {quarter}
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ul>
    </section>
  );
}
