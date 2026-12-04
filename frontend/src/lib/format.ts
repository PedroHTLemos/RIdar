const seconds = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const decimal = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export function formatSeconds(ms: number): string {
  return `${seconds.format(ms / 1000)} s`;
}

export function formatDecimal(value: number): string {
  return decimal.format(value);
}
