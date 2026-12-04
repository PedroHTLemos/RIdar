import type { CompanyOut } from "../types";
import { cn } from "../lib/cn";

interface Props {
  companies: CompanyOut[];
  ticker: string;
  quarter: string;
  onPick: (ticker: string, quarter: string | null) => void;
}

// Coluna de cobertura no desktop; no celular, a mesma lista vira uma fila de chips.
export function CoveragePanel({ companies, ticker, quarter, onPick }: Props) {
  const releases = companies.reduce((sum, company) => sum + company.quarters.length, 0);
  return (
    <aside
      id="cobertura"
      aria-label="Cobertura"
      className="min-w-0 border-b border-line max-[820px]:p-0 min-[821px]:min-h-0 min-[821px]:overflow-y-auto min-[821px]:border-r min-[821px]:border-b-0"
    >
      <header className="flex h-[34px] items-center justify-between border-b border-line bg-panel px-3.5 font-mono text-[11px] text-fg-3 max-[820px]:hidden min-[821px]:sticky min-[821px]:top-0 min-[821px]:z-10">
        <b className="font-medium text-fg-2">COBERTURA</b>
        <span>{releases} releases</span>
      </header>
      {companies.length === 0 ? (
        <p className="px-3.5 py-3 font-mono text-xs text-fg-3">Sem empresas na base.</p>
      ) : (
        <ul className="font-mono text-[12.5px] max-[820px]:flex max-[820px]:flex-wrap max-[820px]:gap-2 max-[820px]:p-3">
          {companies.map((company) => {
            const selected = company.ticker === ticker;
            return (
              <li
                key={company.ticker}
                className={cn(
                  "flex items-center justify-between gap-2 border-b border-line px-3.5 py-2 min-[821px]:border-l-2 max-[820px]:border max-[820px]:px-2.5 max-[820px]:py-1.5",
                  selected
                    ? "bg-panel-2 border-l-green max-[820px]:border-green"
                    : "border-l-transparent max-[820px]:border-line",
                )}
              >
                <button
                  type="button"
                  onClick={() => onPick(company.ticker, null)}
                  aria-pressed={selected}
                  className="relative min-w-0 min-h-11 text-left after:absolute after:-inset-2 after:content-['']"
                >
                  <span className="block font-semibold text-fg">{company.ticker}</span>
                  <span className="block truncate font-sans text-[11.5px] text-fg-3 max-[820px]:hidden">
                    {company.name}
                  </span>
                </button>
                <span className="flex shrink-0 gap-1">
                  {company.quarters.map((label) => {
                    const pressed = selected && quarter === label;
                    return (
                      <button
                        key={label}
                        type="button"
                        onClick={() => onPick(company.ticker, label)}
                        aria-pressed={pressed}
                        className={cn(
                          "relative border px-1.5 py-px text-[11px] after:absolute after:-inset-3 after:content-['']",
                          pressed
                            ? "border-green bg-green-dim text-green"
                            : "border-line-2 text-fg-2",
                        )}
                      >
                        {label}
                      </button>
                    );
                  })}
                </span>
              </li>
            );
          })}
        </ul>
      )}
      <p className="px-3.5 py-3.5 text-xs leading-[1.55] text-fg-3 max-[820px]:hidden">
        Clique num ticker ou trimestre para filtrar.{" "}
        <b className="font-medium text-fg-2">Fonte:</b> releases de resultados publicados no RI de
        cada empresa. Base atual: {releases} releases.
      </p>
    </aside>
  );
}
