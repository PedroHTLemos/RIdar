// Quando a API está fria (Vercel), /health leva alguns segundos. Passado este tempo,
// a interface avisa que o servidor está acordando, até a resposta chegar.
export const WAKE_AFTER_MS = 2000;

export function watchHealth(
  check: () => Promise<boolean>,
  onWaking: () => void,
  afterMs: number = WAKE_AFTER_MS,
): Promise<boolean> {
  const timer = setTimeout(onWaking, afterMs);
  return check().finally(() => clearTimeout(timer));
}
