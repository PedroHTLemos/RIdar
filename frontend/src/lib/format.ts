const seconds = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

export function formatSeconds(ms: number): string {
  return `${seconds.format(ms / 1000)} s`;
}
