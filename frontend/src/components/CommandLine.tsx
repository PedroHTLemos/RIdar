import type { RefObject } from "react";
import type { CompanyOut } from "../types";

export const MIN_QUESTION = 3;
export const MAX_QUESTION = 500;

interface Props {
  value: string;
  onChange: (value: string) => void;
  companies: CompanyOut[];
  quarters: string[];
  ticker: string;
  quarter: string;
  onTicker: (value: string) => void;
  onQuarter: (value: string) => void;
  onSubmit: (question: string) => void;
  message: string | null;
  inputRef: RefObject<HTMLInputElement | null>;
}

export function CommandLine({
  value,
  onChange,
  companies,
  quarters,
  ticker,
  quarter,
  onTicker,
  onQuarter,
  onSubmit,
  message,
  inputRef,
}: Props) {
  return (
    <form
      role="search"
      aria-label="Perguntar aos releases"
      className="flex shrink-0 flex-col border-b border-line bg-bg min-[821px]:h-[52px] min-[821px]:flex-row min-[821px]:flex-nowrap min-[821px]:items-stretch"
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit(value);
      }}
    >
      <div className="flex min-w-0 items-center min-[821px]:flex-1">
        <span
          className="flex items-center py-3 pr-2.5 pl-4 font-mono text-[15px] font-semibold text-green min-[821px]:py-0"
          aria-hidden="true"
        >
          ›
        </span>
        <input
          ref={inputRef}
          type="text"
          value={value}
          onChange={(event) => onChange(event.target.value)}
          aria-label="Pergunta"
          aria-invalid={message ? true : undefined}
          aria-describedby={message ? "pergunta-erro" : undefined}
          autoComplete="off"
          placeholder="pergunte sobre um release — ex.: receita líquida da WEG no 3T26"
          className="h-[50px] min-w-0 flex-1 bg-transparent pr-4 font-mono text-[14.5px] text-fg outline-none placeholder:text-fg-3 min-[821px]:h-full"
        />
      </div>
      <div className="grid grid-cols-2 border-t border-line min-[821px]:flex min-[821px]:border-t-0">
        <FilterSelect label="EMPRESA" name="Empresa" value={ticker} onChange={onTicker}>
          <option value="">TODAS</option>
          {companies.map((company) => (
            <option key={company.ticker} value={company.ticker}>
              {company.ticker}
            </option>
          ))}
        </FilterSelect>
        <FilterSelect label="TRIM" name="Trimestre" value={quarter} onChange={onQuarter}>
          <option value="">TODOS</option>
          {quarters.map((label) => (
            <option key={label} value={label}>
              {label}
            </option>
          ))}
        </FilterSelect>
      </div>
      <button
        type="submit"
        className="h-11 w-full bg-green px-5 font-mono text-[12.5px] font-semibold tracking-[0.06em] text-on-green min-[821px]:h-full min-[821px]:w-auto"
      >
        EXECUTAR ↵
      </button>
      {message ? (
        <p id="pergunta-erro" role="alert" className="w-full px-4 pb-1 font-mono text-xs text-amber">
          {message}
        </p>
      ) : null}
    </form>
  );
}

function FilterSelect({
  label,
  name,
  value,
  onChange,
  children,
}: {
  label: string;
  name: string;
  value: string;
  onChange: (value: string) => void;
  children: React.ReactNode;
}) {
  return (
    <label className="flex min-w-0 items-center gap-2 border-l border-line px-3 font-mono text-xs text-fg-3 first:border-l-0 min-[821px]:px-3.5 min-[821px]:first:border-l">
      <span>{label}</span>
      <select
        aria-label={name}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="select-field min-h-11 border border-line-2 bg-raise py-0.5 pr-7 pl-2 font-mono text-xs font-medium text-fg"
      >
        {children}
      </select>
    </label>
  );
}
