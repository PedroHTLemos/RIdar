import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, askQuestion, fetchCatalog, fetchHealth } from "./api";
import { AnswerView } from "./components/AnswerView";
import { CommandLine, MAX_QUESTION, MIN_QUESTION } from "./components/CommandLine";
import { CoveragePanel } from "./components/CoveragePanel";
import { EmptyState, Methodology } from "./components/EmptyState";
import { MatrixPanel } from "./components/MatrixPanel";
import { Panel, PanelHeader } from "./components/Panel";
import { SourcesPanel, VISIBLE_SOURCES } from "./components/SourcesPanel";
import { StatusBar } from "./components/StatusBar";
import {
  ErrorAnswer,
  LoadingAnswer,
  LoadingSources,
  NoSourcesRefused,
  RefusalAnswer,
} from "./components/States";
import { TopBar } from "./components/TopBar";
import { cn } from "./lib/cn";
import { ordemDeFontes } from "./lib/comparacao";
import { watchHealth } from "./lib/health";
import type { ExampleQuestion } from "./lib/examples";
import type { AskResponse, CompanyOut } from "./types";

type Status = "idle" | "loading" | "done" | "error";

interface Asked {
  question: string;
  ticker: string | null;
  quarter: string | null;
}

// No celular as colunas viram itens diretos da grade (display: contents), sem altura própria.
const COLUMN = "min-w-0 max-[820px]:contents min-[821px]:min-h-0 min-[821px]:overflow-y-auto";

export default function App() {
  const [companies, setCompanies] = useState<CompanyOut[]>([]);
  const [online, setOnline] = useState<boolean | null>(null);
  const [waking, setWaking] = useState(false);
  const [question, setQuestion] = useState("");
  const [ticker, setTicker] = useState("");
  const [quarter, setQuarter] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [status, setStatus] = useState<Status>("idle");
  const [asked, setAsked] = useState<Asked | null>(null);
  const [response, setResponse] = useState<AskResponse | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [activeN, setActiveN] = useState<number | null>(null);
  const [showAll, setShowAll] = useState(false);
  const [scrollTo, setScrollTo] = useState<number | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    let alive = true;
    fetchCatalog()
      .then((list) => alive && setCompanies(list))
      .catch(() => alive && setCompanies([]));
    watchHealth(fetchHealth, () => alive && setWaking(true)).then((ok) => {
      if (!alive) return;
      setOnline(ok);
      setWaking(false);
    });
    return () => {
      alive = false;
    };
  }, []);

  // "/" foca a pergunta, desde que o foco não esteja já num campo de texto ou filtro.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey) return;
      const target = event.target as HTMLElement | null;
      if (target && ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) return;
      event.preventDefault();
      inputRef.current?.focus();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // Rola até a fonte clicada depois que ela estiver renderizada (ela pode estar atrás de "+ N fontes").
  useEffect(() => {
    if (scrollTo === null) return;
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    document
      .getElementById(`fonte-${scrollTo}`)
      ?.scrollIntoView?.({ block: "nearest", behavior: reduce ? "auto" : "smooth" });
    setScrollTo(null);
  }, [scrollTo, showAll]);

  const run = useCallback(async (body: Asked) => {
    setAsked(body);
    setStatus("loading");
    setError(null);
    setShowAll(false);
    try {
      const result = await askQuestion({
        question: body.question,
        ticker: body.ticker,
        quarter: body.quarter,
      });
      setResponse(result);
      setActiveN(result.citations[0]?.n ?? null);
      setStatus("done");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught : new ApiError("Erro inesperado.", null));
      setStatus("error");
    }
  }, []);

  const submit = (text: string) => {
    const clean = text.trim();
    if (clean.length < MIN_QUESTION) {
      setMessage(`Escreva pelo menos ${MIN_QUESTION} caracteres.`);
      return;
    }
    if (clean.length > MAX_QUESTION) {
      setMessage(`No máximo ${MAX_QUESTION} caracteres.`);
      return;
    }
    setMessage(null);
    // Mostra o início da pergunta no campo, que pode ter rolado para o fim ao digitar.
    if (inputRef.current) inputRef.current.scrollLeft = 0;
    void run({ question: clean, ticker: ticker || null, quarter: quarter || null });
  };

  const pickCoverage = (pickedTicker: string, pickedQuarter: string | null) => {
    setTicker(pickedTicker);
    setQuarter(pickedQuarter ?? "");
  };

  const pickExample = (example: ExampleQuestion) => {
    setQuestion(example.question);
    setTicker(example.ticker);
    setQuarter("");
    setMessage(null);
    void run({ question: example.question, ticker: example.ticker, quarter: null });
  };

  const selectSource = (n: number) => {
    setActiveN(n);
    // Fonte fora das primeiras VISIBLE_SOURCES na ordem de exibição (agrupada por lado, na comparação).
    const visiveis = response ? ordemDeFontes(response.citations, response.lados).slice(0, VISIBLE_SOURCES) : [];
    if (!visiveis.some((citation) => citation.n === n)) setShowAll(true);
    setScrollTo(n);
  };

  const scrollToId = (id: string) => {
    document.getElementById(id)?.scrollIntoView?.({ block: "start" });
  };

  const releases = companies.reduce((sum, company) => sum + company.quarters.length, 0);
  const quarters = [...new Set(companies.flatMap((c) => c.quarters))];
  const answered = status === "done" && response && !response.refused ? response : null;
  const refused = status === "done" && response && response.refused ? response : null;

  return (
    <div className="flex flex-col min-[821px]:h-dvh min-[821px]:overflow-hidden">
      <TopBar
        onConsult={() => inputRef.current?.focus()}
        onCoverage={() => scrollToId("cobertura")}
        onMethodology={() => scrollToId("metodologia")}
      />
      <CommandLine
        value={question}
        onChange={setQuestion}
        companies={companies}
        quarters={quarters}
        ticker={ticker}
        quarter={quarter}
        onTicker={(value) => {
          setTicker(value);
          setQuarter("");
        }}
        onQuarter={setQuarter}
        onSubmit={submit}
        message={message}
        inputRef={inputRef}
      />

      <main className="grid grid-cols-1 min-[821px]:min-h-0 min-[821px]:flex-1 min-[821px]:grid-cols-[232px_minmax(0,1fr)_480px]">
        <CoveragePanel
          companies={companies}
          ticker={ticker}
          quarter={quarter}
          onPick={pickCoverage}
        />

        <div
          className={cn(
            COLUMN,
            "border-b border-line min-[821px]:border-r min-[821px]:border-b-0",
          )}
        >
          {status === "idle" ? <EmptyState onExample={pickExample} /> : null}
          {status === "loading" ? <LoadingAnswer /> : null}
          {status === "error" && error ? (
            <ErrorAnswer error={error} onRetry={() => asked && void run(asked)} />
          ) : null}
          {refused && asked ? (
            <RefusalAnswer
              question={asked.question}
              response={refused}
              inputRef={inputRef}
              onCoverage={() => scrollToId("cobertura")}
            />
          ) : null}
          {answered && asked ? (
            <AnswerView
              question={asked.question}
              response={answered}
              activeN={activeN}
              onSelect={selectSource}
              onHover={setActiveN}
            />
          ) : null}
          <div className="max-[820px]:order-last">
            <Methodology />
          </div>
        </div>

        <div className={COLUMN}>
          {status === "idle" ? <MatrixPanel companies={companies} /> : null}
          {status === "loading" ? <LoadingSources /> : null}
          {status === "error" ? (
            <Panel label="Fontes">
              <PanelHeader title="FONTES" right="—" />
              <p className="p-3.5 font-mono text-xs text-fg-3">Sem fontes nesta tentativa.</p>
            </Panel>
          ) : null}
          {refused ? <NoSourcesRefused /> : null}
          {answered ? (
            <SourcesPanel
              citations={answered.citations}
              lados={answered.lados}
              answer={answered.answer}
              activeN={activeN}
              showAll={showAll}
              onShowAll={() => setShowAll(true)}
              onActivate={setActiveN}
            />
          ) : null}
        </div>
      </main>

      <StatusBar
        online={online}
        companies={companies.length}
        releases={releases}
        cached={answered?.cached === true}
        waking={waking}
      />
    </div>
  );
}
