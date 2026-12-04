import { GITHUB_URL } from "../lib/links";
import { IconCode } from "./icons";
import { Logo } from "./Logo";
import { ThemeToggle } from "./ThemeToggle";

export function Header() {
  return (
    <header className="border-b border-line bg-canvas/90 backdrop-blur">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
        <a href="#topo" aria-label="RIdar, início" className="inline-flex min-h-11 items-center rounded-md focus-visible:outline-2 focus-visible:outline-primary">
          <Logo />
        </a>
        <nav aria-label="Principal" className="flex items-center gap-2 sm:gap-4">
          <a
            href="#como-funciona"
            className="inline-flex min-h-11 items-center whitespace-nowrap rounded-md px-2 text-sm font-medium text-ink-soft hover:text-ink focus-visible:outline-2 focus-visible:outline-primary"
          >
            Como funciona
          </a>
          <a
            href={GITHUB_URL}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex min-h-11 items-center gap-1.5 rounded-md px-2 text-sm font-medium text-ink-soft hover:text-ink focus-visible:outline-2 focus-visible:outline-primary"
          >
            <IconCode />
            <span className="hidden sm:inline">Código no GitHub</span>
            <span className="sm:hidden">Código</span>
          </a>
          <ThemeToggle />
        </nav>
      </div>
    </header>
  );
}
