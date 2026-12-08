import type { AskRequest, AskResponse, CompanyOut } from "./types";

// VITE_API_URL vazia conta como ausente; a barra final é removida para não duplicar "/".
export const API_URL: string = (
  import.meta.env.VITE_API_URL || "http://localhost:8000"
).replace(/\/$/, "");

export class ApiError extends Error {
  readonly status: number | null;
  // Motivo vindo da API (ex.: "rate_limited") e segundos até liberar, quando houver.
  readonly reason: string | null;
  readonly retryAfter: number | null;

  constructor(
    message: string,
    status: number | null,
    reason: string | null = null,
    retryAfter: number | null = null,
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.reason = reason;
    this.retryAfter = retryAfter;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, init);
  } catch {
    // Falha de rede ou API fora do ar: o fetch nem recebe resposta.
    throw new ApiError("A API não respondeu. Verifique se o servidor está no ar.", null);
  }
  if (!response.ok) {
    if (response.status === 429) {
      const body = (await response.json().catch(() => ({}))) as { retry_after_s?: number };
      const seconds = typeof body.retry_after_s === "number" ? body.retry_after_s : 60;
      throw new ApiError(
        `Muitas perguntas seguidas. Tente de novo em ${seconds} s.`,
        429,
        "rate_limited",
        seconds,
      );
    }
    if (response.status === 502) {
      throw new ApiError(
        "O serviço de resposta está instável agora. Tente de novo em instantes.",
        502,
      );
    }
    throw new ApiError(`A API respondeu com erro (código ${response.status}).`, response.status);
  }
  return (await response.json()) as T;
}

export function fetchCatalog(): Promise<CompanyOut[]> {
  return request<CompanyOut[]>("/catalog");
}

export function askQuestion(body: AskRequest): Promise<AskResponse> {
  return request<AskResponse>("/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

// Estado da API para a barra de status: /health responde 200 quando o banco está no ar.
export async function fetchHealth(): Promise<boolean> {
  try {
    const response = await fetch(`${API_URL}/health`);
    return response.ok;
  } catch {
    return false;
  }
}
