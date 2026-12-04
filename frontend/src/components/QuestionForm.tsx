import type { CompanyOut } from "../types";
import { IconSearch } from "./icons";

export const MIN_QUESTION = 3;
export const MAX_QUESTION = 500;

const SELECT_CLASS =
  "select-field mt-1 min-h-11 w-full rounded-lg border border-line bg-surface pr-9 pl-3 text-sm text-ink focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary";

interface Props {
  question: string;
  onQuestionChange: (value: string) => void;
  ticker: string;
  onTickerChange: (value: string) => void;
  quarter: string;
  onQuarterChange: (value: string) => void;
  quarters: string[];
  companies: CompanyOut[];
  loading: boolean;
  validationMessage: string | null;
  onSubmit: () => void;
}

export function QuestionForm(props: Props) {
  const {
    question,
    onQuestionChange,
    ticker,
    onTickerChange,
    quarter,
    onQuarterChange,
    quarters,
    companies,
    loading,
    validationMessage,
    onSubmit,
  } = props;

  return (
    <form
      className="space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit();
      }}
    >
      <div>
        <label htmlFor="question" className="sr-only">
          Sua pergunta
        </label>
        <div className="flex flex-col gap-2 rounded-2xl border border-line bg-surface p-2 shadow-sm transition focus-within:border-primary focus-within:ring-2 focus-within:ring-primary sm:flex-row sm:items-center">
          <span className="hidden pl-3 text-ink-soft sm:block" aria-hidden="true">
            <IconSearch />
          </span>
          <input
            id="question"
            type="text"
            value={question}
            onChange={(event) => onQuestionChange(event.target.value)}
            maxLength={MAX_QUESTION}
            placeholder="Ex.: qual foi a receita líquida da Magalu no 2T26?"
            aria-describedby="question-hint"
            aria-invalid={validationMessage !== null}
            className="min-h-12 min-w-0 flex-1 bg-transparent px-3 text-lg text-ink placeholder:text-ink-soft/80 focus:outline-none"
          />
          <button
            type="submit"
            disabled={loading}
            className="min-h-12 rounded-xl bg-primary px-6 text-base font-semibold text-on-primary transition hover:bg-primary-hover focus-visible:outline-2 focus-visible:outline-primary disabled:cursor-not-allowed disabled:opacity-60"
          >
            Perguntar
          </button>
        </div>
        <p id="question-hint" className="mt-2 text-xs text-ink-soft">
          De {MIN_QUESTION} a {MAX_QUESTION} caracteres. Enter envia.
        </p>
        {validationMessage && (
          <p role="alert" className="mt-1 text-sm text-danger-ink">
            {validationMessage}
          </p>
        )}
      </div>

      <fieldset className="grid gap-3 sm:grid-cols-2">
        <legend className="sr-only">Filtros opcionais</legend>
        <div>
          <label htmlFor="ticker" className="block text-sm font-medium text-ink-soft">
            Empresa
          </label>
          <select
            id="ticker"
            value={ticker}
            onChange={(event) => onTickerChange(event.target.value)}
            className={SELECT_CLASS}
          >
            <option value="">Todas as empresas</option>
            {companies.map((company) => (
              <option key={company.ticker} value={company.ticker}>
                {company.name} ({company.ticker})
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="quarter" className="block text-sm font-medium text-ink-soft">
            Trimestre
          </label>
          <select
            id="quarter"
            value={quarter}
            onChange={(event) => onQuarterChange(event.target.value)}
            className={SELECT_CLASS}
          >
            <option value="">Todos os trimestres</option>
            {quarters.map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </select>
        </div>
      </fieldset>
    </form>
  );
}
