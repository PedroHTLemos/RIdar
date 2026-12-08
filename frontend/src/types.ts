// Espelha os contratos do backend (ridar/api/schemas.py).

export type RefusalReason =
  | "no_relevant_context"
  | "quarter_not_in_base"
  | "company_not_in_base"
  | "out_of_scope"
  | "daily_limit"
  | "budget_exhausted";

export interface AskRequest {
  question: string;
  ticker?: string | null;
  quarter?: string | null;
}

export interface CitationOut {
  n: number;
  ticker: string;
  quarter: string;
  page: number;
  excerpt: string;
  source_url: string;
  unit?: string | null;
}

export interface LatencyOut {
  embed: number;
  search: number;
  llm: number;
  total: number;
}

export interface UsageOut {
  input_tokens: number;
  output_tokens: number;
  cache_hit_tokens: number;
  latency_ms: LatencyOut;
}

export interface RetrievalOut {
  top_k: number;
  retrieved: number;
  top_similarity: number | null;
  min_similarity: number;
}

// Um lado da comparação (empresa x trimestre). presente false: sem trecho na base.
export interface LadoOut {
  ticker: string;
  trimestre: string | null;
  presente: boolean;
}

export interface AskResponse {
  answer: string | null;
  refused: boolean;
  refusal_reason: RefusalReason | null;
  citations: CitationOut[];
  usage: UsageOut;
  retrieval?: RetrievalOut | null;
  cached?: boolean;
  // Só em comparação (dois ou mais lados). Ausente ou null em pergunta simples.
  lados?: LadoOut[] | null;
}

export interface CompanyOut {
  ticker: string;
  name: string;
  quarters: string[];
}
