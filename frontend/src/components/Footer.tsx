import { GITHUB_URL } from "../lib/links";

export function Footer() {
  return (
    <footer className="fixed inset-x-0 bottom-0 z-10 border-t border-line bg-surface/95 px-4 py-2.5 text-xs text-ink-soft backdrop-blur sm:py-3">
      <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-1 sm:flex-row">
        <p>Informação extraída dos releases oficiais. Não é recomendação de investimento.</p>
        <p>
          Feito por Pedro Lemos ·{" "}
          <a
            href={GITHUB_URL}
            target="_blank"
            rel="noopener noreferrer"
            className="relative font-medium text-link underline underline-offset-2 after:absolute after:-inset-4 after:content-[''] focus-visible:outline-2 focus-visible:outline-primary"
          >
            GitHub
          </a>
        </p>
      </div>
    </footer>
  );
}
