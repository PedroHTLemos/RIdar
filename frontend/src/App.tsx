import { useEffect, useMemo, useState } from "react";
import { ApiError, askQuestion, fetchCatalog } from "./api";
import { AnswerText } from "./components/AnswerText";
import { Examples } from "./components/Examples";
import { Footer } from "./components/Footer";
import { QuestionForm, MAX_QUESTION, MIN_QUESTION } from "./components/QuestionForm";
import { Refusal } from "./components/Refusal";
import { Sources } from "./components/Sources";
import { formatSeconds } from "./lib/format";
import type { AskResponse, CompanyOut } from "./types";

type Status = "idle" | "loading" | "done" | "error";

export default function App() {
  const [companies, setCompanies] = useState<CompanyOut[]>([]);
  const [catalogError, setCatalogError] = useState(false);
  const [question, setQuestion] = useState("");
  const [ticker, setTicker] = useState("");
  const [quarter, setQuarter] = useState("");
  const [status, setStatus] = useState<Status>("idle");
  const [response, setResponse] = useState<AskResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [validationMessage, setValidationMessage] = useState<string | null>(null);
  const [activeN, setActiveN] = useState<number | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetchCatalog()
      .then((list) => {
        if (!cancelled) setCompanies(list);
      })
      .catch(() => {
        if (!cancelled) setCatalogError(true);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // Trimestres: os da empresa escolhida, ou a união de todas as empresas.
  const quarters = useMemo(() => {
    const source = ticker ? companies.filter((c) => c.ticker === ticker) : companies;
    return [...new Set(source.flatMap((c) => c.quarters))].sort();
  }, [companies, ticker]);

  async function submit(raw: string) {
    const trimmed = raw.trim();
    if (trimmed.length < MIN_QUESTION || trimmed.length > MAX_QUESTION) {
      setValidationMessage(`A pergunta precisa ter de ${MIN_QUESTION} a ${MAX_QUESTION} caracteres.`);
      return;
    }
    setValidationMessage(null);
    setStatus("loading");
    setErrorMessage(null);
    setResponse(null);
    setActiveN(null);
    try {
      const result = await askQuestion({
        question: trimmed,
        ticker: ticker || null,
        quarter: quarter || null,
      });
      setResponse(result);
      setStatus("done");
    } catch (error) {
      setErrorMessage(
        error instanceof ApiError ? error.message : "Algo deu errado. Tente novamente.",
      );
      setStatus("error");
    }
  }

  function selectSource(n: number) {
    setActiveN(n);
    document.getElementById(`source-${n}`)?.scrollIntoView?.({ behavior: "smooth", block: "nearest" });
  }

  function pickExample(text: string) {
    setQuestion(text);
    void submit(text);
  }

  const loading = status === "loading";

  return (
    <div className="flex min-h-dvh flex-col">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto max-w-3xl px-4 py-5">
          <h1 className="text-2xl font-bold text-slate-900">RIdar</h1>
          <p className="mt-1 text-sm text-slate-600">
            Pergunte sobre os releases de resultados trimestrais e veja de onde vem cada número.
          </p>
        </div>
      </header>

      <main className="mx-auto w-full max-w-3xl flex-1 space-y-6 px-4 py-6 pb-24">
        <QuestionForm
          question={question}
          onQuestionChange={setQuestion}
          ticker={ticker}
          onTickerChange={(value) => {
            setTicker(value);
            setQuarter("");
          }}
          quarter={quarter}
          onQuarterChange={setQuarter}
          quarters={quarters}
          companies={companies}
          loading={loading}
          validationMessage={validationMessage}
          onSubmit={() => void submit(question)}
        />

        {catalogError && (
          <p role="status" className="text-sm text-slate-500">
            Não foi possível carregar as empresas. A pergunta funciona mesmo assim, sem filtros.
          </p>
        )}

        <Examples onPick={pickExample} disabled={loading} />

        <section aria-live="polite" aria-busy={loading} className="min-h-12">
          {loading && (
            <p role="status" className="text-sm text-slate-600">
              Buscando nos releases e preparando a resposta…
            </p>
          )}

          {status === "error" && errorMessage && (
            <div
              role="alert"
              className="rounded-lg border border-red-300 bg-red-50 p-4 text-sm text-red-800"
            >
              {errorMessage}
            </div>
          )}

          {status === "done" && response && (response.refused || !response.answer) && (
            <Refusal reason={response.refusal_reason} />
          )}

          {status === "done" && response && !response.refused && response.answer && (
            <article>
              <AnswerText
                answer={response.answer}
                citations={response.citations}
                activeN={activeN}
                onSelect={selectSource}
              />
              <p className="mt-2 text-xs text-slate-500">
                Respondido em {formatSeconds(response.usage.latency_ms.total)}
              </p>
              <Sources citations={response.citations} companies={companies} activeN={activeN} />
            </article>
          )}
        </section>
      </main>

      <Footer />
    </div>
  );
}
