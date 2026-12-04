import { cn } from "../lib/cn";
import { cellKey, deltaLabel, type TableBlock } from "../lib/table";

interface Props {
  block: TableBlock;
  // Chaves das colunas visíveis; null mostra todas (após "+ linhas do trecho").
  visibleKeys: string[] | null;
  numbers: string[];
  unit: string | null;
  active: boolean;
}

// Um bloco de tabela do trecho. A coluna do rótulo fica fixa quando a tabela rola na horizontal.
// Célula com o valor citado: âmbar. Δ% positivo em verde, negativo em vermelho.
export function SourceTable({ block, visibleKeys, numbers, unit, active }: Props) {
  const columns = visibleKeys
    ? block.columns.filter((column) => visibleKeys.includes(column.key))
    : block.columns;
  const stickyBg = active ? "bg-panel-2" : "bg-panel";

  return (
    <div className="overflow-x-auto px-3.5 pb-2">
      <table className="w-full border-collapse font-mono text-[11.5px]">
        <thead>
          <tr>
            <th
              scope="col"
              className={cn(
                "sticky left-0 border-b border-line-2 py-1.5 pr-1 text-left text-[10.5px] font-medium text-fg-3",
                stickyBg,
              )}
            >
              {unit ?? ""}
            </th>
            {columns.map((column) => (
              <th
                key={column.key}
                scope="col"
                className="border-b border-line-2 px-1 py-1.5 text-right text-[10.5px] font-medium whitespace-nowrap text-fg-3"
              >
                {column.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {block.rows.map((row, rowIndex) => {
            const byKey = new Map(row.cells.map((cell) => [cellKey(cell), cell]));
            return (
              <tr key={rowIndex}>
                <td
                  className={cn(
                    "sticky left-0 min-w-[96px] py-1.5 pr-1 font-sans leading-snug text-fg",
                    stickyBg,
                  )}
                >
                  {row.label}
                </td>
                {columns.map((column) => {
                  const cell = byKey.get(column.key);
                  if (!cell) return <td key={column.key} className="border-b border-line" />;
                  if (cell.kind === "delta") {
                    return (
                      <td
                        key={column.key}
                        className={cn(
                          "border-b border-line px-1 py-1.5 text-right whitespace-nowrap tabular-nums",
                          cell.negative ? "text-red" : "text-green",
                        )}
                      >
                        {deltaLabel(cell)}
                      </td>
                    );
                  }
                  const cited = numbers.includes(cell.raw);
                  return (
                    <td
                      key={column.key}
                      className={cn(
                        "border-b border-line px-1 py-1.5 text-right whitespace-nowrap tabular-nums",
                        cited ? "bg-amber font-semibold text-on-amber" : "text-fg-2",
                      )}
                    >
                      {cell.raw}
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
