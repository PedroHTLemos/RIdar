interface Props {
  message: string;
  onRetry: () => void;
}

export function ErrorBanner({ message, onRetry }: Props) {
  return (
    <div role="alert" className="flex flex-col gap-3 rounded-2xl border border-danger/40 bg-danger-bg p-5 text-danger-ink sm:flex-row sm:items-center sm:justify-between">
      <p className="text-sm font-medium">{message}</p>
      <button
        type="button"
        onClick={onRetry}
        className="inline-flex min-h-11 shrink-0 items-center rounded-lg border border-danger/50 px-4 text-sm font-semibold hover:bg-danger/10 focus-visible:outline-2 focus-visible:outline-primary"
      >
        Tentar de novo
      </button>
    </div>
  );
}
