import type { CompanyOut } from "../types";

export const MIN_QUESTION = 3;
export const MAX_QUESTION = 500;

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
        <label htmlFor="question" className="block text-sm font-medium text-slate-700">
          Sua pergunta
        </label>
        <div className="mt-1 flex flex-col gap-2 sm:flex-row">
          <input
            id="question"
            type="text"
            value={question}
            onChange={(event) => onQuestionChange(event.target.value)}
            maxLength={MAX_QUESTION}
            placeholder="Ex.: qual foi a receita líquida da Magalu no 2T26?"
            aria-describedby="question-hint"
            aria-invalid={validationMessage !== null}
            className="min-w-0 flex-1 rounded-md border border-slate-300 bg-white px-3 py-2 text-base text-slate-900 placeholder:text-slate-400 focus:border-sky-600 focus:outline-none focus:ring-2 focus:ring-sky-600"
          />
          <button
            type="submit"
            disabled={loading}
            className="rounded-md bg-sky-700 px-5 py-2 text-base font-semibold text-white hover:bg-sky-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-sky-600 disabled:cursor-not-allowed disabled:bg-slate-400"
          >
            Perguntar
          </button>
        </div>
        <p id="question-hint" className="mt-1 text-xs text-slate-500">
          De {MIN_QUESTION} a {MAX_QUESTION} caracteres. Enter envia.
        </p>
        {validationMessage && (
          <p role="alert" className="mt-1 text-sm text-red-700">
            {validationMessage}
          </p>
        )}
      </div>

      <fieldset className="grid gap-3 sm:grid-cols-2">
        <legend className="sr-only">Filtros opcionais</legend>
        <div>
          <label htmlFor="ticker" className="block text-sm font-medium text-slate-700">
            Empresa
          </label>
          <select
            id="ticker"
            value={ticker}
            onChange={(event) => onTickerChange(event.target.value)}
            className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-sky-600 focus:outline-none focus:ring-2 focus:ring-sky-600"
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
          <label htmlFor="quarter" className="block text-sm font-medium text-slate-700">
            Trimestre
          </label>
          <select
            id="quarter"
            value={quarter}
            onChange={(event) => onQuarterChange(event.target.value)}
            className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-sky-600 focus:outline-none focus:ring-2 focus:ring-sky-600"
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
