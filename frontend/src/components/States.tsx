import type { RefObject } from "react";
import { refusalLog, refusalTitle, refusalMessage } from "../lib/refusal";
import type { AskResponse, RefusalReason } from "../types";
import type { ApiError } from "../api";
import { Panel, PanelHeader } from "./Panel";

export function LoadingAnswer() {
  return (
    <Panel label="Resposta" live className="min-[821px]:overflow-hidden">
      <PanelHeader
        title="RESPOSTA"
        right={<span className="motion-safe:animate-pulse">executando…</span>}
      />
      <div className="space-y-3 p-5 sm:p-[26px]" aria-busy="true">
        <div className="h-4 w-[60%] bg-raise motion-safe:animate-pulse" />
        <div className="h-3 w-[92%] bg-raise motion-safe:animate-pulse" />
        <div className="h-3 w-[84%] bg-raise motion-safe:animate-pulse" />
        <div className="h-3 w-[70%] bg-raise motion-safe:animate-pulse" />
      </div>
    </Panel>
  );
}

export function ErrorAnswer({ error, onRetry }: { error: ApiError; onRetry: () => void }) {
  const code = error.status === null ? "REDE" : `HTTP ${error.status}`;
  return (
    <Panel label="Resposta" live>
      <PanelHeader title="RESPOSTA" />
      <div className="p-5 sm:p-[26px]">
        <div role="alert" className="border border-red/60 bg-red/10 p-4">
          <p className="mb-2 font-mono text-xs text-red">ERRO · {code}</p>
          <p className="text-sm text-fg">{error.message}</p>
          <button
            type="button"
            onClick={onRetry}
            className="mt-3 min-h-11 border border-line-2 px-3 font-mono text-xs text-fg hover:border-fg-2"
          >
            Tentar de novo
          </button>
        </div>
      </div>
    </Panel>
  );
}

export function RefusalAnswer({
  question,
  response,
  inputRef,
  onCoverage,
}: {
  question: string;
  response: AskResponse;
  inputRef: RefObject<HTMLInputElement | null>;
  onCoverage: () => void;
}) {
  const reason: RefusalReason | null = response.refusal_reason;
  const lines = refusalLog(reason, response.retrieval);
  return (
    <Panel label="Resposta" live>
      <PanelHeader title="RESPOSTA" />
      <div className="p-5 sm:p-[26px]">
        <div className="mb-[22px] flex items-baseline gap-2.5">
          <span className="font-mono text-xs text-fg-3">Q›</span>
          <h1 className="text-[19px] leading-snug font-medium">{question}</h1>
        </div>
        <div className="mb-5 border border-amber-dim bg-refuse px-5 py-[18px]">
          <p className="mb-2 font-mono text-[11.5px] text-amber">
            RECUSADA · {reason ?? "sem_motivo"}
          </p>
          <h2 className="mb-1.5 text-[17px] font-medium">{refusalTitle(reason)}</h2>
          <p className="max-w-[62ch] text-sm text-fg-2">{refusalMessage(reason)}</p>
          <div className="mt-3.5 flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => inputRef.current?.focus()}
              className="min-h-11 border border-green bg-green px-3 font-mono text-xs font-semibold text-on-green"
            >
              Reformular
            </button>
            <button
              type="button"
              onClick={onCoverage}
              className="min-h-11 border border-line-2 px-3 font-mono text-xs text-fg"
            >
              Ver cobertura
            </button>
          </div>
        </div>
        <div className="space-y-0.5 font-mono text-xs leading-[1.9] text-fg-3">
          {lines.map((line) => (
            <div key={line.text}>
              <span className={line.ok ? "text-green" : "text-amber"} aria-hidden="true">
                {line.ok ? "✓" : "✕"}
              </span>{" "}
              {line.text}
            </div>
          ))}
        </div>
      </div>
    </Panel>
  );
}

export function NoSourcesRefused() {
  return (
    <Panel label="Fontes">
      <PanelHeader title="FONTES" right="0" />
      <p className="p-3.5 font-mono text-xs text-fg-3">
        Sem fontes: respostas recusadas não citam trechos.
      </p>
    </Panel>
  );
}

export function LoadingSources() {
  return (
    <Panel label="Fontes">
      <PanelHeader title="FONTES" />
      <div className="space-y-3 p-3.5" aria-hidden="true">
        <div className="h-24 bg-raise motion-safe:animate-pulse" />
        <div className="h-16 bg-raise motion-safe:animate-pulse" />
      </div>
    </Panel>
  );
}
