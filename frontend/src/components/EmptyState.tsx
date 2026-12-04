import { EXAMPLE_QUESTIONS, type ExampleQuestion } from "../lib/examples";
import { Panel, PanelHeader } from "./Panel";

// Estado vazio: consultas sugeridas. Cada uma roda a pergunta de verdade na API.
export function EmptyState({ onExample }: { onExample: (example: ExampleQuestion) => void }) {
  return (
    <Panel label="Consultas sugeridas">
      <PanelHeader title="CONSULTAS SUGERIDAS" right="↵ para executar" />
      <ul className="p-6 pt-4">
        {EXAMPLE_QUESTIONS.map((example) => (
          <li key={example.question}>
            <button
              type="button"
              onClick={() => onExample(example)}
              className="grid min-h-11 w-full grid-cols-[62px_1fr] items-center gap-3 border-b border-line py-2.5 text-left text-sm hover:bg-panel-2"
            >
              <span className="font-mono text-xs text-green">{example.ticker}</span>
              <span>{example.question}</span>
            </button>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

const RULES = [
  {
    title: "01 FONTE ÚNICA",
    text: "Responde só com trechos dos releases oficiais indexados.",
  },
  {
    title: "02 CITAÇÃO OBRIGATÓRIA",
    text: "Todo número aponta para o trecho e a página do PDF.",
  },
  {
    title: "03 RECUSA EXPLÍCITA",
    text: "Fora da base ou sem trecho que sustente, recusa e diz o motivo.",
  },
];

export function Methodology() {
  return (
    <section
      id="metodologia"
      aria-label="Metodologia"
      className="border-t border-line p-6 max-[820px]:p-4"
    >
      <div className="grid border border-line max-[820px]:grid-cols-1 min-[821px]:grid-cols-3">
        {RULES.map((rule) => (
          <div
            key={rule.title}
            className="border-b border-line p-4 last:border-b-0 min-[821px]:border-r min-[821px]:border-b-0 min-[821px]:last:border-r-0"
          >
            <b className="mb-1.5 block font-mono text-[11px] font-medium text-green">{rule.title}</b>
            <p className="text-[13px] text-fg-2">{rule.text}</p>
          </div>
        ))}
      </div>
    </section>
  );
}
