import type { CompanyOut } from "../types";
import { Panel, PanelHeader } from "./Panel";

// Ordem cronológica de rótulos como "3T26": ano antes de trimestre.
function sortKey(label: string): number {
  const match = /^(\d)T(\d{2})$/.exec(label);
  return match ? Number(match[2]) * 10 + Number(match[1]) : 0;
}

// Matriz de cobertura com o que /catalog entrega: ticker x trimestre. Não há coluna de páginas,
// porque a API não informa páginas por documento.
export function MatrixPanel({ companies }: { companies: CompanyOut[] }) {
  const quarters = [...new Set(companies.flatMap((c) => c.quarters))].sort(
    (a, b) => sortKey(a) - sortKey(b),
  );
  return (
    <Panel label="Matriz de cobertura">
      <PanelHeader title="MATRIZ DE COBERTURA" />
      <div className="p-6">
        {companies.length === 0 ? (
          <p className="font-mono text-xs text-fg-3">Nenhum documento embedado na base.</p>
        ) : (
          <table className="w-full border-collapse font-mono text-xs">
            <thead>
              <tr>
                <th scope="col" className="border-b border-line-2 py-2 text-left font-medium text-fg-3">
                  TICKER
                </th>
                {quarters.map((label) => (
                  <th
                    key={label}
                    scope="col"
                    className="border-b border-line-2 px-2.5 py-2 text-center font-medium text-fg-3"
                  >
                    {label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {companies.map((company) => (
                <tr key={company.ticker}>
                  <th scope="row" className="border-b border-line py-2.5 text-left font-medium text-fg">
                    {company.ticker}
                  </th>
                  {quarters.map((label) => {
                    const has = company.quarters.includes(label);
                    return (
                      <td
                        key={label}
                        className={`border-b border-line px-2.5 py-2.5 text-center ${has ? "text-green" : "text-line-2"}`}
                      >
                        <span aria-label={has ? "indexado" : "fora da base"}>{has ? "■" : "—"}</span>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <p className="mt-3.5 text-xs text-fg-3">
          ■ indexado · — fora da base. Perguntas sobre trimestres fora da matriz são recusadas com o
          motivo <span className="font-mono">quarter_not_in_base</span>.
        </p>
      </div>
    </Panel>
  );
}
