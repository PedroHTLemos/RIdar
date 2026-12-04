import { EXAMPLE_QUESTIONS } from "../lib/examples";

interface Props {
  onPick: (question: string) => void;
  disabled: boolean;
}

export function Examples({ onPick, disabled }: Props) {
  return (
    <div className="flex flex-col gap-2">
      <p className="text-sm text-ink-soft">Experimente uma destas:</p>
      <ul className="flex flex-wrap gap-2" aria-label="Perguntas de exemplo">
        {EXAMPLE_QUESTIONS.map((question) => (
          <li key={question}>
            <button
              type="button"
              disabled={disabled}
              onClick={() => onPick(question)}
              className="inline-flex min-h-11 items-center rounded-full border border-line bg-surface px-4 text-left text-sm text-ink transition hover:border-primary hover:text-primary focus-visible:outline-2 focus-visible:outline-primary disabled:cursor-not-allowed disabled:opacity-60"
            >
              {question}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
