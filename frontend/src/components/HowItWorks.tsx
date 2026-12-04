import { IconNoAnswer, IconQuote, IconSearch } from "./icons";

const STEPS = [
  {
    icon: IconSearch,
    title: "Busca nos releases oficiais",
    text: "A pergunta é comparada com os trechos dos releases de resultado já ingeridos.",
  },
  {
    icon: IconQuote,
    title: "Resposta com a página de origem",
    text: "Cada número vem com o marcador da fonte, a página e o trecho onde aparece.",
  },
  {
    icon: IconNoAnswer,
    title: "Recusa quando não está no documento",
    text: "Se a informação não está nos releases, o app diz o motivo em vez de chutar.",
  },
];

export function HowItWorks() {
  return (
    <section id="como-funciona" aria-labelledby="como-funciona-titulo" className="space-y-4">
      <h2 id="como-funciona-titulo" className="font-display text-lg font-semibold text-ink">
        Como funciona
      </h2>
      <ol className="grid gap-3 md:grid-cols-3">
        {STEPS.map(({ icon: Icon, title, text }, index) => (
          <li key={title} className="rounded-2xl border border-line bg-surface p-5">
            <span className="flex size-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
              <Icon />
            </span>
            <p className="mt-4 font-mono text-xs text-ink-soft">0{index + 1}</p>
            <h3 className="mt-1 font-semibold text-ink">{title}</h3>
            <p className="mt-1 text-sm leading-relaxed text-ink-soft">{text}</p>
          </li>
        ))}
      </ol>
    </section>
  );
}
