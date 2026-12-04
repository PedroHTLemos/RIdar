import { cn } from "../lib/cn";

// Símbolo C aprovado (monograma R, perna verde, ponto âmbar): o mesmo <symbol id="mark"> do protótipo.
export function Mark({ size = 26, className }: { size?: number; className?: string }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 40 40"
      className={className}
      aria-hidden="true"
      focusable="false"
    >
      <rect width="40" height="40" rx="9" fill="#0D1624" stroke="#273140" />
      <path
        d="M13 30V10h7.5a6 6 0 0 1 0 12H13"
        stroke="#E9EDF3"
        strokeWidth="3"
        fill="none"
        strokeLinejoin="round"
      />
      <path d="M20 22l7 8" stroke="#3FB990" strokeWidth="3" strokeLinecap="round" />
      <circle cx="29.5" cy="12" r="5" fill="#FCE38A" opacity=".2" />
      <circle cx="29.5" cy="12" r="2.6" fill="#FCE38A" />
    </svg>
  );
}

export function Wordmark({ className }: { className?: string }) {
  return (
    <span className={cn("font-sans text-[16px] font-semibold tracking-[-0.01em]", className)}>
      <span className="text-green">RI</span>dar
    </span>
  );
}
