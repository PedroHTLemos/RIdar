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
