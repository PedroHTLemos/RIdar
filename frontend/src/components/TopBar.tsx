import { repoLabel, repoUrl } from "../lib/links";
import { cn } from "../lib/cn";
import { Mark, Wordmark } from "./Logo";

interface Props {
  onConsult: () => void;
  onCoverage: () => void;
  onMethodology: () => void;
}

export function TopBar({ onConsult, onCoverage, onMethodology }: Props) {
  const repo = repoUrl();
  return (
    <header className="flex h-[45px] shrink-0 items-center gap-4 border-b border-line bg-panel px-3.5">
      <a href="#" className="flex min-h-11 items-center gap-2.5" aria-label="RIdar, início">
        <Mark />
        <Wordmark />
      </a>
      <nav aria-label="Principal" className="flex h-full items-center max-[820px]:hidden">
        <Tab active onClick={onConsult}>
          Consulta <kbd className="border border-line-2 px-1 text-[10px] text-fg-3">/</kbd>
        </Tab>
        <Tab onClick={onCoverage}>Cobertura</Tab>
        <Tab onClick={onMethodology}>Metodologia</Tab>
      </nav>
      {repo && (
        <a
          href={repo}
          target="_blank"
          rel="noopener noreferrer"
          className="ml-auto flex min-h-11 min-w-11 items-center justify-end gap-2 font-mono text-xs text-fg-3 hover:text-fg"
        >
          <span className="hidden sm:inline">{repoLabel(repo)}</span>
          <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
            <path d="M12 .5a11.5 11.5 0 0 0-3.6 22.4c.6.1.8-.3.8-.6v-2c-3.2.7-3.9-1.5-3.9-1.5-.5-1.3-1.3-1.7-1.3-1.7-1-.7.1-.7.1-.7 1.2.1 1.8 1.2 1.8 1.2 1 1.8 2.8 1.3 3.5 1 .1-.8.4-1.3.7-1.6-2.6-.3-5.3-1.3-5.3-5.7 0-1.3.5-2.3 1.2-3.1-.1-.3-.5-1.5.1-3.1 0 0 1-.3 3.2 1.2a11 11 0 0 1 5.8 0c2.2-1.5 3.2-1.2 3.2-1.2.6 1.6.2 2.8.1 3.1.8.8 1.2 1.8 1.2 3.1 0 4.4-2.7 5.4-5.3 5.7.4.4.8 1.1.8 2.2v3.2c0 .3.2.7.8.6A11.5 11.5 0 0 0 12 .5Z" />
          </svg>
          <span className="sr-only">GitHub (abre em nova aba)</span>
        </a>
      )}
    </header>
  );
}

function Tab({
  active = false,
  onClick,
  children,
}: {
  active?: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-current={active ? "page" : undefined}
      className={cn(
        "relative flex h-full items-center gap-1.5 border-l border-line px-3.5 font-mono text-xs last:border-r",
        active ? "bg-panel-2 text-fg" : "text-fg-3 hover:text-fg",
        active &&
          "after:absolute after:inset-x-0 after:bottom-0 after:h-0.5 after:bg-green after:content-['']",
      )}
    >
      {children}
    </button>
  );
}
