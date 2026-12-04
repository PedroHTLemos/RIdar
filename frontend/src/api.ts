import type { AskRequest, AskResponse, CompanyOut } from "./types";

export const API_URL: string = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  readonly status: number | null;

  constructor(message: string, status: number | null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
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
