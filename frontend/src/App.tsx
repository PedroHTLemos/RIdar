import { useEffect, useMemo, useState } from "react";
import { ApiError, askQuestion, fetchCatalog } from "./api";
import { AnswerText } from "./components/AnswerText";
import { Coverage } from "./components/Coverage";
import { ErrorBanner } from "./components/ErrorBanner";
import { Examples } from "./components/Examples";
import { Footer } from "./components/Footer";
import { Header } from "./components/Header";
import { HowItWorks } from "./components/HowItWorks";
import { LoadingState } from "./components/LoadingState";
import { QuestionForm, MAX_QUESTION, MIN_QUESTION } from "./components/QuestionForm";
import { Refusal } from "./components/Refusal";
import { Sources } from "./components/Sources";
import { formatSeconds } from "./lib/format";
import type { AskResponse, CompanyOut } from "./types";

type Status = "idle" | "loading" | "done" | "error";
type RefusalAction = "cobertura" | "quarter" | "question";

export default function App() {
  const [companies, setCompanies] = useState<CompanyOut[]>([]);
  const [catalogError, setCatalogError] = useState(false);
  const [question, setQuestion] = useState("");
  const [lastQuestion, setLastQuestion] = useState("");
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
    setLastQuestion(trimmed);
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
      setErrorMessage(error instanceof ApiError ? error.message : "Algo deu errado. Tente novamente.");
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

  function handleRefusalAction(target: RefusalAction) {
    if (target === "cobertura") {
      document.getElementById("cobertura")?.scrollIntoView?.({ behavior: "smooth", block: "start" });
      return;
    }
    document.getElementById(target === "quarter" ? "quarter" : "question")?.focus();
  }

  const loading = status === "loading";
  const answered = response !== null && !response.refused && response.answer !== null;

  return (
    <div id="topo" className="flex min-h-dvh flex-col">
      <Header />

      <main className="mx-auto w-full max-w-6xl flex-1 space-y-12 px-4 pt-10 pb-36 sm:px-6 sm:pt-14">
        <section aria-labelledby="titulo" className="space-y-6">
          <div className="max-w-3xl space-y-3">
            <h1 id="titulo" className="font-display text-4xl font-bold tracking-tight text-ink sm:text-5xl">
              Pergunte aos releases. Receba a página.
            </h1>
            <p className="text-lg text-ink-soft">
              Respostas curtas, com cada número ligado à página do release de onde ele veio.
            </p>
          </div>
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
          <Examples onPick={pickExample} disabled={loading} />
        </section>

        {catalogError && (
          <p role="status" className="text-sm text-ink-soft">
            Não foi possível carregar as empresas. A pergunta funciona mesmo assim, sem filtros.
          </p>
        )}

        <section aria-label="Resposta" aria-live="polite" aria-busy={loading} className="min-h-12">
          {loading && <LoadingState />}

          {status === "error" && errorMessage && (
            <ErrorBanner message={errorMessage} onRetry={() => void submit(lastQuestion)} />
          )}

          {status === "done" && response && (response.refused || !response.answer) && (
            <Refusal reason={response.refusal_reason} onAction={handleRefusalAction} />
          )}

          {status === "done" && response && answered && response.answer && (
            <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_24rem]">
              <article className="space-y-4 rounded-2xl border border-line bg-surface p-6 sm:p-8 lg:self-start">
                <div className="flex items-center justify-between gap-4">
                  <p className="text-xs font-semibold uppercase tracking-[0.14em] text-ink-soft">Resposta</p>
                  <p className="font-mono text-xs tabular-nums text-ink-soft" title="Tempo total da resposta">
                    {formatSeconds(response.usage.latency_ms.total)}
                  </p>
                </div>
                <AnswerText
                  answer={response.answer}
                  citations={response.citations}
                  activeN={activeN}
                  onSelect={selectSource}
                  onHover={setActiveN}
                />
              </article>
              <div className="lg:sticky lg:top-6 lg:max-h-[calc(100dvh-3rem)] lg:self-start lg:overflow-y-auto">
                <Sources
                  answer={response.answer}
                  citations={response.citations}
                  companies={companies}
                  activeN={activeN}
                />
              </div>
            </div>
          )}
        </section>

        <HowItWorks />
        <Coverage companies={companies} />
      </main>

      <Footer />
    </div>
  );
}
