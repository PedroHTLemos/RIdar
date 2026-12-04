import type { RefusalReason } from "../types";
import { refusalMessage } from "../lib/refusal";
import { IconNoAnswer } from "./icons";

interface Props {
  reason: RefusalReason | null;
  onAction: (target: "cobertura" | "quarter" | "question") => void;
}

const ACTIONS: Record<RefusalReason | "default", { label: string; target: "cobertura" | "quarter" | "question" }> = {
  company_not_in_base: { label: "Veja as empresas cobertas", target: "cobertura" },
  quarter_not_in_base: { label: "Escolha outro trimestre", target: "quarter" },
  no_relevant_context: { label: "Reformule a pergunta", target: "question" },
  out_of_scope: { label: "Pergunte sobre números divulgados", target: "question" },
  default: { label: "Reformule a pergunta", target: "question" },
};

export function Refusal({ reason, onAction }: Props) {
  const action = ACTIONS[reason ?? "default"];
  return (
    <div
      role="status"
      className="flex gap-4 rounded-2xl border border-refusal-line bg-refusal-bg p-5 text-refusal-ink"
    >
      <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-refusal-line/25">
        <IconNoAnswer />
      </span>
      <div className="min-w-0 space-y-2">
        <p className="font-semibold">Não consigo responder com os releases da base.</p>
        <p className="text-sm leading-relaxed">{refusalMessage(reason)}</p>
        <button
          type="button"
          onClick={() => onAction(action.target)}
          className="inline-flex min-h-11 items-center rounded-lg border border-refusal-line px-4 text-sm font-semibold hover:bg-refusal-line/20 focus-visible:outline-2 focus-visible:outline-primary"
        >
          {action.label}
        </button>
      </div>
    </div>
  );
}
