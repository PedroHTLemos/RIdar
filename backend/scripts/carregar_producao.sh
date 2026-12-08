#!/usr/bin/env bash
# Recarrega a base de produção (Neon) com a cópia do banco local.
#
# Copia só companies, documents e chunks (ask_logs não vai). O conteúdo atual dessas
# tabelas no destino é APAGADO e substituído, em uma única transação: se qualquer passo
# falhar, o destino fica como estava.
#
# Uso (a URL direta do Neon vem só por variável de ambiente, nunca por argumento):
#   NEON_DATABASE_URL="..." backend/scripts/carregar_producao.sh
#
# Requisitos: docker compose com o serviço db rodando (docker compose up -d db) e psql
# instalado na máquina. A URL nunca é impressa: erros do psql também não a exibem.
set -euo pipefail

TABELAS=(companies documents chunks)

if [[ -z "${NEON_DATABASE_URL:-}" ]]; then
  echo "NEON_DATABASE_URL não está definida. Exporte a URL direta do Neon e rode de novo." >&2
  exit 1
fi

for comando in docker psql; do
  if ! command -v "$comando" >/dev/null 2>&1; then
    echo "falta o programa '$comando' no PATH" >&2
    exit 1
  fi
done

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$REPO_DIR"

echo "Destino: banco de produção (URL oculta)."
echo "Vai APAGAR o conteúdo de: ${TABELAS[*]} no destino e gravar a cópia do banco local."
read -r -p "Digite 'sim' para continuar: " resposta
if [[ "$resposta" != "sim" ]]; then
  echo "Cancelado. Nada foi alterado."
  exit 1
fi

DUMP_DIR="$(mktemp -d)"
trap 'rm -rf "$DUMP_DIR"' EXIT
DUMP="$DUMP_DIR/ridar-dados.sql"

ARGS_TABELAS=()
for tabela in "${TABELAS[@]}"; do
  ARGS_TABELAS+=("--table=$tabela")
done

echo "1/3 Gerando dump dos dados locais (pg_dump 18 do container)..."
docker compose exec -T db sh -c \
  'pg_dump --data-only --no-owner --no-privileges -U "$POSTGRES_USER" -d "$POSTGRES_DB" "$@"' \
  _ "${ARGS_TABELAS[@]}" >"$DUMP"

echo "2/3 Esvaziando as tabelas no destino e restaurando (uma transação)..."
LISTA_TABELAS="$(printf '%s, ' "${TABELAS[@]}")"
TRUNCATE="TRUNCATE ${LISTA_TABELAS%, };"
psql "$NEON_DATABASE_URL" --set=ON_ERROR_STOP=1 --single-transaction --quiet \
  --command="$TRUNCATE" --file="$DUMP" >/dev/null

echo "3/3 Conferindo contagens no destino:"
for tabela in "${TABELAS[@]}"; do
  total="$(psql "$NEON_DATABASE_URL" --set=ON_ERROR_STOP=1 --tuples-only --no-align \
    --command="SELECT count(*) FROM $tabela;")"
  echo "  $tabela: $total"
done

echo "Carga concluída."
