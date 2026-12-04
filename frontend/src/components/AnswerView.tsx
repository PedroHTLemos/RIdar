import { splitAnswer, splitEmphasis } from "../lib/answer-parts";
import { formatDecimal, formatSeconds } from "../lib/format";
import { buildKpi, type Kpi as KpiData } from "../lib/kpi";
import { cn } from "../lib/cn";
import type { AskResponse } from "../types";
import { Panel, PanelHeader } from "./Panel";

interface Props {
  question: string;
  response: AskResponse;
  activeN: number | null;
  onSelect: (n: number) => void;
  onHover: (n: number) => void;
}

export function AnswerView({ question, response, activeN, onSelect, onHover }: Props) {
  const citations = response.citations;
  const first = citations[0];
  const pages = [...new Set(citations.map((c) => c.page))].sort((a, b) => a - b);
  const kpi = buildKpi(response.answer, citations);
  const retrieval = response.retrieval ?? null;
  const latency = response.usage.latency_ms;

  return (
    <Panel label="Resposta" live>
      <PanelHeader title="RESPOSTA" />
      <div className="p-5 pb-10 sm:px-[26px] sm:pt-[22px]">
        <div className="mb-4 flex items-baseline gap-2.5">
          <span className="font-mono text-xs text-fg-3">Q›</span>
          <h1 className="text-[19px] leading-snug font-medium">{question}</h1>
        </div>
        <div className="mb-5 flex flex-wrap gap-1.5 font-mono text-[11.5px]">
          {first ? <Tag>{first.ticker}</Tag> : null}
          {first ? <Tag>{first.quarter}</Tag> : null}
          <Tag tone="ok">
            ● {citations.length} {citations.length === 1 ? "citação" : "citações"}
          </Tag>
          {pages.length > 0 ? <Tag>p. {pages.join(", ")}</Tag> : null}
        </div>
        {kpi ? <Kpi data={kpi} /> : null}
        <p className="max-w-[68ch] text-[16px] leading-[1.7] text-fg sm:text-[16.5px]">
          <AnswerText
            answer={response.answer ?? ""}
            activeN={activeN}
            onSelect={onSelect}
            onHover={onHover}
            validN={citations.map((c) => c.n)}
          />
        </p>
        <div className="mt-6 flex flex-wrap gap-x-4 gap-y-1 border-t border-line pt-2.5 font-mono text-[11.5px] text-fg-3">
          <Meta label="LATÊNCIA" value={formatSeconds(latency.total)} />
          <Meta label="BUSCA" value={formatSeconds(latency.search)} />
          {retrieval ? <Meta label="TRECHOS" value={String(retrieval.retrieved)} /> : null}
          {retrieval && retrieval.top_similarity !== null ? (
            <Meta label="SIMILARIDADE" value={formatDecimal(retrieval.top_similarity)} />
          ) : null}
        </div>
        <p className="mt-4 border-l-2 border-line-2 pl-2.5 text-xs text-fg-3">
          Resposta gerada só a partir dos trechos citados. Confira no PDF. Não é recomendação de
          investimento.
        </p>
      </div>
    </Panel>
  );
}

function Tag({ children, tone }: { children: React.ReactNode; tone?: "ok" }) {
  return (
    <span
      className={cn(
        "border px-2 py-0.5 text-fg-2",
        tone === "ok" ? "border-green-dim text-green" : "border-line-2",
      )}
    >
      {children}
    </span>
  );
}

function Meta({ label, value }: { label: string; value: string }) {
  return (
    <span>
      {label} <b className="font-medium text-fg-2">{value}</b>
    </span>
  );
}

// Marcadores [n] viram botões: passar o mouse ou clicar ativa a fonte de mesmo número.
function AnswerText({
  answer,
  activeN,
  onSelect,
  onHover,
  validN,
}: {
  answer: string;
  activeN: number | null;
  onSelect: (n: number) => void;
  onHover: (n: number) => void;
  validN: number[];
}) {
  return (
    <>
      {splitAnswer(answer).map((part, index) => {
        if (part.kind === "marker") {
          if (!validN.includes(part.n)) return null;
          const active = activeN === part.n;
          return (
            <button
              key={`m${index}`}
              type="button"
              aria-label={`Ver fonte ${part.n}`}
              aria-pressed={active}
              onMouseEnter={() => onHover(part.n)}
              onFocus={() => onHover(part.n)}
              onClick={() => onSelect(part.n)}
              className={cn(
                "relative mx-0.5 inline-flex items-center px-1.5 align-[2px] font-mono text-[11px] font-semibold after:absolute after:-inset-3.5 after:content-['']",
                active ? "bg-amber text-on-amber" : "bg-green-dim text-green",
              )}
            >
              [{part.n}]
            </button>
          );
        }
        return splitEmphasis(part.text).map((piece, pieceIndex) =>
          piece.strong ? (
            <b key={`t${index}-${pieceIndex}`} className="font-mono font-medium text-white text-[15.5px]">
              {piece.text}
            </b>
          ) : (
            <span key={`t${index}-${pieceIndex}`}>{piece.text}</span>
          ),
        );
      })}
    </>
  );
}

function Kpi({ data }: { data: KpiData }) {
  const deltas = data.deltas.slice(0, 2);
  const columns = deltas.length === 0 ? "grid-cols-1" : deltas.length === 1 ? "grid-cols-2" : "grid-cols-3";
  return (
    <div className={cn("mb-[22px] grid border border-line bg-panel", columns)}>
      <div className="border-r border-line px-4 py-3">
        <small className="mb-1 block font-mono text-[10.5px] tracking-[0.06em] text-fg-3 uppercase">
          {data.label} · {data.col}
        </small>
        <b className="font-mono text-[22px] font-medium tracking-[-0.02em] tabular-nums">{data.value}</b>
        {data.unit ? (
          <span className="mt-1 block font-mono text-xs whitespace-nowrap text-green min-[821px]:ml-2 min-[821px]:inline">
            {data.unit}
          </span>
        ) : null}
      </div>
      {deltas.map((delta) => (
        <div key={delta.right} className="border-r border-line px-4 py-3 last:border-r-0">
          <small className="mb-1 block font-mono text-[10.5px] tracking-[0.06em] text-fg-3 uppercase">
            vs {delta.right}
          </small>
          <b
            className={cn(
              "font-mono text-[22px] font-medium tracking-[-0.02em] tabular-nums",
              delta.negative ? "text-red" : "text-green",
            )}
          >
            {delta.text}
          </b>
        </div>
      ))}
    </div>
  );
}

