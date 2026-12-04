import { splitAnswer } from "../lib/answer-parts";
import type { CitationOut } from "../types";

interface Props {
  answer: string;
  citations: CitationOut[];
  activeN: number | null;
  onSelect: (n: number) => void;
  onHover: (n: number) => void;
}

// Texto da resposta com cada [n] como pílula. Passar o mouse ou clicar destaca a fonte.
export function AnswerText({ answer, citations, activeN, onSelect, onHover }: Props) {
  const known = new Set(citations.map((c) => c.n));
  return (
    <p className="text-lg leading-relaxed text-ink">
      {splitAnswer(answer).map((part, index) => {
        if (part.kind === "text") return <span key={index}>{part.text}</span>;
        if (!known.has(part.n)) return <span key={index}>[{part.n}]</span>;
        const isActive = activeN === part.n;
        return (
          <button
            key={index}
            type="button"
            onClick={() => onSelect(part.n)}
            onMouseEnter={() => onHover(part.n)}
            onFocus={() => onHover(part.n)}
            aria-label={`Ver fonte ${part.n}`}
            aria-pressed={isActive}
            className={`relative mx-0.5 inline-flex items-center rounded-md px-1.5 align-middle font-mono text-sm font-semibold transition after:absolute after:-inset-3 after:content-[''] focus-visible:outline-2 focus-visible:outline-primary ${
              isActive
                ? "bg-accent text-on-accent"
                : "bg-primary/12 text-link ring-1 ring-primary/35 hover:bg-primary/20"
            }`}
          >
            [{part.n}]
          </button>
        );
      })}
    </p>
  );
}
