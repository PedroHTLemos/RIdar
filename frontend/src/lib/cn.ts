// Junta classes Tailwind, ignorando condições falsas.
export function cn(...classes: (string | false | null | undefined)[]): string {
  return classes.filter(Boolean).join(" ");
}
