import { cn } from "../lib/cn";

// Seção de conteúdo dentro de uma coluna (a coluna é quem rola e desenha as bordas).
export function Panel({
  label,
  live = false,
  className,
  children,
}: {
  label: string;
  live?: boolean;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <section
      aria-label={label}
      aria-live={live ? "polite" : undefined}
      className={cn("min-w-0", className)}
    >
      {children}
    </section>
  );
}

export function PanelHeader({ title, right }: { title: string; right?: React.ReactNode }) {
  return (
    <header className="flex h-[34px] items-center justify-between border-b border-line bg-panel px-3.5 font-mono text-[11px] text-fg-3 min-[821px]:sticky min-[821px]:top-0 min-[821px]:z-10">
      <b className="font-medium text-fg-2">{title}</b>
      {right ? <span>{right}</span> : null}
    </header>
  );
}
