import type { CitationOut } from "../types";

interface Props {
  citation: CitationOut;
  companyName: string;
  active: boolean;
}

export function SourceCard({ citation, companyName, active }: Props) {
  // O #page=N é lido pelos leitores de PDF do navegador; o link abre em nova aba.
  const href = `${citation.source_url}#page=${citation.page}`;
  return (
    <article
      id={`source-${citation.n}`}
      data-active={active}
      className={`rounded-lg border bg-white p-4 shadow-sm transition ${
        active ? "border-sky-600 ring-2 ring-sky-600" : "border-slate-200"
      }`}
    >
      <header className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-sm font-semibold text-slate-900">
          <span className="mr-1 text-sky-700">[{citation.n}]</span>
          {companyName} · {citation.quarter} · página {citation.page}
        </h3>
        <a
          href={href}
          target="_blank"
          rel="noopener noreferrer"
          className="text-sm font-medium text-sky-700 underline underline-offset-2 hover:text-sky-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-sky-600"
        >
          Abrir PDF
        </a>
      </header>
      <p className="mt-2 text-sm text-slate-600">{citation.excerpt}</p>
    </article>
  );
}
