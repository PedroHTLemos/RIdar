// Link do repositório no cabeçalho. Vem de VITE_REPO_URL (lida no build). Vazia ou ausente:
// o link some e as mensagens não citam o GitHub.
export function repoUrl(raw: string | undefined = import.meta.env.VITE_REPO_URL): string | null {
  const url = (raw ?? "").trim().replace(/\/+$/, "");
  return url === "" ? null : url;
}

// Texto exibido ao lado do ícone: a URL sem o protocolo.
export function repoLabel(url: string): string {
  return url.replace(/^https?:\/\//, "");
}
