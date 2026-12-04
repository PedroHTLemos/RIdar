// Trecho da fonte com o valor citado em destaque. Espelha a lógica do backend (rag/excerpt.py):
// a frase do marcador [n] fornece os números; o que aparece no trecho é realçado.

export function sentenceForMarker(answer: string, n: number): string {
  const marker = `[${n}]`;
  const sentences = answer.split(/(?<=[.!?])\s+/);
  const found = sentences.find((sentence) => sentence.includes(marker)) ?? answer;
  return clean(found);
}

function clean(text: string): string {
  return text
    .replace(/\[\d+\]/g, "")
    .replace(/\s+([.,;:!?])/g, "$1")
    .trim();
}

// Números da frase, em ordem de aparição e sem repetição (ex.: "10.860.809", "24,3").
export function numbersIn(text: string): string[] {
  const matches = text.match(/(?<![\w.,])\d[\d.,]*\d(?!\w)|(?<![\w.,])\d(?![\w.,])/g) ?? [];
  return [...new Set(matches)];
}

export interface Segment {
  text: string;
  hit: boolean;
}

// Quebra o trecho em segmentos; os que batem com um número citado vêm marcados como hit.
export function highlightSegments(excerpt: string, numbers: string[]): Segment[] {
  if (numbers.length === 0) return [{ text: excerpt, hit: false }];
  const escaped = [...numbers]
    .sort((a, b) => b.length - a.length)
    .map((n) => n.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const pattern = new RegExp(`(?<![\\w.,])(${escaped.join("|")})(?!\\w)`, "g");
  const segments: Segment[] = [];
  let last = 0;
  for (const match of excerpt.matchAll(pattern)) {
    const index = match.index ?? 0;
    if (index > last) segments.push({ text: excerpt.slice(last, index), hit: false });
    segments.push({ text: match[0], hit: true });
    last = index + match[0].length;
  }
  if (last < excerpt.length) segments.push({ text: excerpt.slice(last), hit: false });
  return segments;
}
