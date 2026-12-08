import { describe, expect, it } from "vitest";
import { repoLabel, repoUrl } from "./links";

describe("repoUrl", () => {
  it("vazia, ausente ou só espaços esconde o link", () => {
    expect(repoUrl("")).toBeNull();
    expect(repoUrl("   ")).toBeNull();
    expect(repoUrl(undefined)).toBeNull();
  });

  it("devolve a URL sem barra final", () => {
    expect(repoUrl("https://github.com/PedroHTLemos/RIdar/")).toBe(
      "https://github.com/PedroHTLemos/RIdar",
    );
  });

  it("o rótulo mostra a URL sem o protocolo", () => {
    expect(repoLabel("https://github.com/PedroHTLemos/RIdar")).toBe("github.com/PedroHTLemos/RIdar");
  });
});
