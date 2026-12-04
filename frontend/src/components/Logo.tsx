interface Props {
  variant?: "full" | "mark";
  className?: string;
}

// Símbolo de radar (arcos, feixe de varredura e ponto detectado) e, opcionalmente, o nome.
// O símbolo usa currentColor nos arcos, então funciona em fundo claro e escuro.
export function Logo({ variant = "full", className = "" }: Props) {
  return (
    <span className={`inline-flex items-center gap-2 text-ink ${className}`}>
      <svg viewBox="0 0 48 48" className="size-8 shrink-0" aria-hidden="true" focusable="false">
        <circle cx="24" cy="24" r="21" fill="none" stroke="currentColor" strokeOpacity=".28" strokeWidth="1.6" />
        <circle cx="24" cy="24" r="14" fill="none" stroke="currentColor" strokeOpacity=".5" strokeWidth="1.6" />
        <circle cx="24" cy="24" r="7" fill="none" stroke="currentColor" strokeOpacity=".72" strokeWidth="1.6" />
        <path d="M24 24 L24 3 A21 21 0 0 1 38.85 9.15 Z" fill="var(--c-primary)" fillOpacity=".5" />
        <line x1="24" y1="24" x2="24" y2="3" stroke="var(--c-primary)" strokeWidth="2.2" strokeLinecap="round" />
        <circle cx="33" cy="15" r="6.5" fill="var(--c-accent)" fillOpacity=".22" />
        <circle cx="33" cy="15" r="3.2" fill="var(--c-accent)" />
      </svg>
      {variant === "full" && (
        <span className="font-display text-xl leading-none tracking-tight">
          <span className="font-bold">RI</span>
          <span className="font-medium">dar</span>
        </span>
      )}
    </span>
  );
}
