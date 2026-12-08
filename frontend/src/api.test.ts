import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, askQuestion } from "./api";

const body = { question: "Qual a receita da WEG no 3T26?", ticker: null, quarter: null };

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("askQuestion com 429", () => {
  it("transforma o 429 em ApiError com a mensagem e o tempo de espera da API", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(JSON.stringify({ refusal_reason: "rate_limited", retry_after_s: 42 }), {
          status: 429,
          headers: { "Content-Type": "application/json", "Retry-After": "42" },
        }),
      ),
    );

    const error = await askQuestion(body).catch((caught: unknown) => caught);

    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).message).toBe("Muitas perguntas seguidas. Tente de novo em 42 s.");
    expect((error as ApiError).status).toBe(429);
    expect((error as ApiError).reason).toBe("rate_limited");
    expect((error as ApiError).retryAfter).toBe(42);
  });
});

describe("URL da API", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.resetModules();
  });

  it("usa localhost quando VITE_API_URL não está definida (dev)", async () => {
    vi.stubEnv("VITE_API_URL", "");
    vi.resetModules();
    const mod = await import("./api");
    expect(mod.API_URL).toBe("http://localhost:8000");
  });

  it("usa VITE_API_URL quando definida (build de produção)", async () => {
    vi.stubEnv("VITE_API_URL", "https://ridar-api.example.invalid");
    vi.resetModules();
    const mod = await import("./api");
    expect(mod.API_URL).toBe("https://ridar-api.example.invalid");
  });
});
