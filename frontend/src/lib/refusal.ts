import type { RefusalReason } from "../types";

const MESSAGES: Record<RefusalReason, string> = {
  company_not_in_base:
    "Essa empresa ainda não está na base de releases. Escolha uma das empresas disponíveis.",
  quarter_not_in_base:
    "Esse trimestre ainda não está na base de releases. Tente outro trimestre disponível.",
  out_of_scope:
    "Não dou opinião nem recomendação de investimento. Posso responder perguntas sobre os números divulgados nos releases.",
  no_relevant_context:
    "Não encontrei essa informação nos releases disponíveis. Tente reformular a pergunta.",
};

export function refusalMessage(reason: RefusalReason | null): string {
  if (reason === null) return "Não consegui responder a essa pergunta.";
  return MESSAGES[reason];
}
