// Varredura de radar enquanto a resposta chega. Com prefers-reduced-motion, a varredura fica parada.
export function LoadingState() {
  return (
    <div role="status" aria-live="polite" className="space-y-6">
      <div className="flex items-center gap-3 text-sm text-ink-soft">
        <svg viewBox="0 0 48 48" className="size-8 text-ink" aria-hidden="true" focusable="false">
          <circle cx="24" cy="24" r="21" fill="none" stroke="currentColor" strokeOpacity=".28" strokeWidth="1.6" />
          <circle cx="24" cy="24" r="14" fill="none" stroke="currentColor" strokeOpacity=".5" strokeWidth="1.6" />
          <g className="motion-safe:animate-[spin_2.4s_linear_infinite]" style={{ transformOrigin: "24px 24px" }}>
            <path d="M24 24 L24 3 A21 21 0 0 1 38.85 9.15 Z" fill="var(--c-primary)" fillOpacity=".55" />
          </g>
        </svg>
        <span>Buscando nos releases e preparando a resposta…</span>
      </div>
      <div className="space-y-3 rounded-2xl border border-line bg-surface p-5" aria-hidden="true">
        <div className="h-4 w-11/12 animate-pulse rounded bg-line motion-reduce:animate-none" />
        <div className="h-4 w-10/12 animate-pulse rounded bg-line motion-reduce:animate-none" />
        <div className="h-4 w-7/12 animate-pulse rounded bg-line motion-reduce:animate-none" />
      </div>
    </div>
  );
}
