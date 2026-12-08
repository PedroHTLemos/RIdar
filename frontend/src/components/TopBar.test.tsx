import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TopBar } from "./TopBar";

function renderTopBar() {
  return render(<TopBar onConsult={vi.fn()} onCoverage={vi.fn()} onMethodology={vi.fn()} />);
}

describe("TopBar: link do repositório", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("sem VITE_REPO_URL o link do GitHub some", () => {
    vi.stubEnv("VITE_REPO_URL", "");
    renderTopBar();
    expect(screen.queryByRole("link", { name: /github/i })).toBeNull();
  });

  it("com VITE_REPO_URL o link aponta para o repositório configurado", () => {
    vi.stubEnv("VITE_REPO_URL", "https://github.com/PedroHTLemos/RIdar");
    renderTopBar();
    const link = screen.getByRole("link", { name: /github/i });
    expect(link).toHaveAttribute("href", "https://github.com/PedroHTLemos/RIdar");
    expect(screen.getByText("github.com/PedroHTLemos/RIdar")).toBeInTheDocument();
  });
});
