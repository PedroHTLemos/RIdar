// Quebra o texto da resposta em trechos de texto e marcadores [n], para que cada marcador
// vire um botão ligado à fonte de mesmo número.

export type AnswerPart = { kind: "text"; text: string } | { kind: "marker"; n: number };

const MARKER = /\[(\d+)\]/g;

export function splitAnswer(answer: string): AnswerPart[] {
  const parts: AnswerPart[] = [];
  let last = 0;
  for (const match of answer.matchAll(MARKER)) {
    const index = match.index ?? 0;
    if (index > last) parts.push({ kind: "text", text: answer.slice(last, index) });
    parts.push({ kind: "marker", n: Number(match[1]) });
    last = index + match[0].length;
  }
  if (last < answer.length) parts.push({ kind: "text", text: answer.slice(last) });
  return parts;
}

export interface Emphasis {
  text: string;
  strong: boolean;
}

// Valores com moeda ou percentual ficam em destaque no texto da resposta (mono, branco).
const MONEY = /(R\$\s?[\d.,]+(?:\s(?:milhões|milhão|bilhões|bilhão|mil)(?!\w))?|US\$\s?[\d.,]+(?:\s(?:milhões|bilhões|mil)(?!\w))?|[+-]?\d[\d.,]*\s?%)/g;

export function splitEmphasis(text: string): Emphasis[] {
  const parts: Emphasis[] = [];
  let last = 0;
  for (const match of text.matchAll(MONEY)) {
    const index = match.index ?? 0;
    if (index > last) parts.push({ text: text.slice(last, index), strong: false });
    parts.push({ text: match[0], strong: true });
    last = index + match[0].length;
  }
  if (last < text.length) parts.push({ text: text.slice(last), strong: false });
  return parts;
}
