import { splitAnswer } from "../lib/answer-parts";
import type { CitationOut } from "../types";

interface Props {
  answer: string;
  citations: CitationOut[];
  activeN: number | null;
  onSelect: (n: number) => void;
}

// Texto da resposta com cada [n] clicável. Marcador sem fonte correspondente fica como texto.
export function AnswerText({ answer, citations, activeN, onSelect }: Props) {
  const known = new Set(citations.map((c) => c.n));
  return (
    <p className="text-base leading-relaxed text-slate-800">
      {splitAnswer(answer).map((part, index) => {
        if (part.kind === "text") return <span key={index}>{part.text}</span>;
        if (!known.has(part.n)) return <span key={index}>[{part.n}]</span>;
        const isActive = activeN === part.n;
        return (
          <button
            key={index}
            type="button"
            onClick={() => onSelect(part.n)}
            aria-label={`Ver fonte ${part.n}`}
            aria-pressed={isActive}
            className={`mx-0.5 rounded px-1 text-sm font-semibold focus:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 ${
              isActive ? "bg-sky-600 text-white" : "bg-sky-100 text-sky-800 hover:bg-sky-200"
            }`}
          >
            [{part.n}]
          </button>
        );
      })}
    </p>
  );
}
