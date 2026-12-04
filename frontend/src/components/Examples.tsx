import { EXAMPLE_QUESTIONS } from "../lib/examples";

interface Props {
  onPick: (question: string) => void;
  disabled: boolean;
}

export function Examples({ onPick, disabled }: Props) {
  return (
    <section aria-label="Perguntas de exemplo" className="flex flex-wrap gap-2">
      {EXAMPLE_QUESTIONS.map((question) => (
        <button
          key={question}
          type="button"
          disabled={disabled}
          onClick={() => onPick(question)}
          className="rounded-full border border-slate-300 bg-white px-3 py-1 text-left text-sm text-slate-700 hover:border-sky-600 hover:text-sky-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {question}
        </button>
      ))}
    </section>
  );
}
