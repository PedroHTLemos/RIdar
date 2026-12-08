import type { RefusalReason, RetrievalOut } from "../types";
import { formatDecimal } from "./format";
import { repoUrl } from "./links";

const TITLES: Record<RefusalReason, string> = {
  company_not_in_base: "Empresa fora da base.",
  quarter_not_in_base: "Trimestre fora da base.",
  out_of_scope: "Pergunta fora do escopo.",
  no_relevant_context: "O release não traz esse dado.",
  daily_limit: "Limite diário da demo.",
  budget_exhausted: "Orçamento da demo esgotado.",
};

// budget_exhausted tem texto próprio (ver budgetMessage).
const MESSAGES: Record<Exclude<RefusalReason, "budget_exhausted">, string> = {
  company_not_in_base:
    "Essa empresa ainda não está na base de releases. Escolha uma das empresas disponíveis.",
  quarter_not_in_base:
    "Esse trimestre ainda não está na base de releases. Escolha um trimestre disponível.",
  out_of_scope:
    "Não dou opinião nem recomendação de investimento. Posso responder perguntas sobre os números divulgados nos releases.",
  no_relevant_context:
    "Nenhum trecho do release responde com segurança. O RIdar não completa com estimativa.",
  daily_limit: "A demo atingiu o limite de hoje. Volta amanhã.",
};

// O orçamento tem texto próprio: cita o GitHub só quando o link do repositório está visível.
function budgetMessage(repo: string | null): string {
  return repo
    ? "A demo atingiu o orçamento. Veja o código no GitHub."
    : "A demo atingiu o orçamento de uso.";
}

export function refusalTitle(reason: RefusalReason | null): string {
  return reason ? TITLES[reason] : "Não consegui responder a essa pergunta.";
}

export function refusalMessage(
  reason: RefusalReason | null,
  repo: string | null = repoUrl(),
): string {
  if (reason === null) return "Não consegui responder a essa pergunta.";
  if (reason === "budget_exhausted") return budgetMessage(repo);
  return MESSAGES[reason];
}

export interface LogLine {
  ok: boolean;
  text: string;
}

// Log de verificação da recusa: só o que a API informou.
// - Recusa antecipada (empresa, trimestre, escopo): só o motivo, sem busca.
// - Limiar: a melhor similaridade ficou abaixo do mínimo; nenhum trecho passou.
// - Modelo: a similaridade passou do mínimo, mas o modelo não achou o dado nos trechos.
export function refusalLog(
  reason: RefusalReason | null,
  retrieval: RetrievalOut | null | undefined,
): LogLine[] {
  const lines: LogLine[] = [];
  if (reason === "company_not_in_base") lines.push({ ok: false, text: "empresa fora da base" });
  if (reason === "quarter_not_in_base") lines.push({ ok: false, text: "trimestre fora da base" });
  if (reason === "daily_limit") lines.push({ ok: false, text: "limite diário da demo atingido" });
  if (reason === "budget_exhausted") {
    lines.push({ ok: false, text: "orçamento da demo atingido: nenhuma chamada ao modelo" });
  }
  if (reason === "out_of_scope") {
    lines.push({ ok: false, text: "pede opinião ou recomendação, não um número divulgado" });
  }
  if (retrieval) {
    lines.push({
      ok: true,
      text: `trechos buscados: ${retrieval.retrieved} (top_k ${retrieval.top_k})`,
    });
    if (retrieval.top_similarity !== null) {
      const top = formatDecimal(retrieval.top_similarity);
      const min = formatDecimal(retrieval.min_similarity);
      if (retrieval.top_similarity < retrieval.min_similarity) {
        lines.push({ ok: false, text: `similaridade ${top} < mínimo ${min}` });
      } else {
        lines.push({ ok: true, text: `similaridade ${top} ≥ mínimo ${min}` });
        if (reason === "no_relevant_context") {
          lines.push({
            ok: false,
            text: "o modelo não encontrou o dado nos trechos recuperados",
          });
        }
      }
    }
  }
  return lines;
}
