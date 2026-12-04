import type { RefusalReason } from "../types";
import { refusalMessage } from "../lib/refusal";

interface Props {
  reason: RefusalReason | null;
}

export function Refusal({ reason }: Props) {
  return (
    <div
      role="status"
      className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900"
    >
      <p className="font-semibold">Não consigo responder com os releases da base.</p>
      <p className="mt-1">{refusalMessage(reason)}</p>
    </div>
  );
}
