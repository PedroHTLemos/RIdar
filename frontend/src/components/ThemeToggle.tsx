import { useEffect, useState } from "react";
import { currentTheme, readStoredTheme, storeTheme, systemTheme, type Theme } from "../lib/theme";
import { IconMoon, IconSun } from "./icons";

// Segue o sistema por padrão. Ao alternar, a escolha fica salva; sem escolha salva, acompanha o sistema.
export function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>(() => currentTheme());

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  useEffect(() => {
    if (readStoredTheme() !== null) return;
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const follow = () => setTheme(systemTheme());
    media.addEventListener("change", follow);
    return () => media.removeEventListener("change", follow);
  }, []);

  const next: Theme = theme === "dark" ? "light" : "dark";
  const label = theme === "dark" ? "Usar tema claro" : "Usar tema escuro";

  return (
    <button
      type="button"
      onClick={() => {
        storeTheme(next);
        setTheme(next);
      }}
      aria-label={label}
      title={label}
      className="inline-flex size-11 shrink-0 items-center justify-center rounded-full border border-line bg-surface text-ink transition hover:border-primary hover:text-primary focus-visible:outline-2 focus-visible:outline-primary"
    >
      {theme === "dark" ? <IconSun /> : <IconMoon />}
    </button>
  );
}
