import { cn } from "../lib/cn";

interface Props {
  online: boolean | null;
  companies: number;
  releases: number;
  cached?: boolean;
  waking?: boolean;
}

export function StatusBar({ online, companies, releases, cached = false, waking = false }: Props) {
  const label =
    online === null
      ? waking
        ? "Acordando o servidor…"
        : "API …"
      : online
        ? "API ONLINE"
        : "API OFFLINE";
  return (
    <footer
      aria-label="Status"
      className="flex shrink-0 flex-wrap items-center gap-x-4 gap-y-1 border-t border-line bg-panel px-3.5 py-1.5 font-mono text-[11px] text-fg-3 min-[821px]:h-7 min-[821px]:flex-nowrap min-[821px]:overflow-hidden min-[821px]:py-0"
    >
      <span role="status" className="flex items-center gap-1.5 whitespace-nowrap">
        <span
          aria-hidden="true"
          className={cn("inline-block size-1.5", online === false ? "bg-red" : "bg-green")}
        />
        {label}
      </span>
      {cached ? <span className="whitespace-nowrap text-fg-2">cache</span> : null}
      <span className="whitespace-nowrap">
        {companies} empresas · {releases} releases
      </span>
      <span className="text-fg-2 min-[821px]:ml-auto min-[821px]:whitespace-nowrap">
        Dados dos releases oficiais. Não é recomendação de investimento.
      </span>
    </footer>
  );
}
