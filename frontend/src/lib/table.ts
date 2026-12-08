// Lê as linhas de tabela que o backend entrega nos trechos (ver rag/excerpt.py e o formato do
// chunk): "Rótulo | 3T26: 10.860.809 | 2T26: 10.143.555 | AH% 3T26 vs 2T26: 7,1% | ...".
// As linhas vêm separadas por quebra de linha ou coladas no mesmo texto; cada linha começa logo
// depois de um Δ% ("...7,1% Lucro..."). O que não tiver esse formato não é tabela: é texto.

export interface ValueCell {
  kind: "value";
  col: string;
  raw: string;
}

export interface DeltaCell {
  kind: "delta";
  left: string;
  right: string;
  raw: string;
  negative: boolean;
}

export type Cell = ValueCell | DeltaCell;

export interface TableRow {
  label: string;
  cells: Cell[];
}

const DELTA = /^AH%\s+(\S+)\s+vs\s+(\S+):\s*(.+)$/;
const VALUE = /^([^:|]+?):\s*(.+)$/;
// Um valor de variação fecha a linha (em % ou em pp); o texto seguinte, até o próximo " | ",
// é o rótulo da linha seguinte.
const ROW_BREAK = /(?<=\d(?:%|\spp)\)?)\s+(?=[^|]+\s\|\s)/;

function parseCell(text: string): Cell | null {
  const delta = DELTA.exec(text);
  if (delta) {
    const raw = delta[3].trim();
    return {
      kind: "delta",
      left: delta[1],
      right: delta[2],
      raw,
      negative: raw.startsWith("-") || raw.startsWith("("),
    };
  }
  const value = VALUE.exec(text);
  if (value) return { kind: "value", col: value[1].trim(), raw: value[2].trim() };
  return null;
}

export function parseRows(excerpt: string): TableRow[] {
  const rows: TableRow[] = [];
  // Quebra de linha separa linhas; dentro de uma linha, o Δ% seguido de texto também separa.
  const chunks = excerpt.split("\n").flatMap((line) => line.split(ROW_BREAK));
  for (const chunk of chunks) {
    const pieces = chunk
      .split(" | ")
      .map((piece) => piece.trim())
      .filter((piece) => piece.length > 0);
    if (pieces.length < 2) continue;
    const first = parseCell(pieces[0]);
    const label = first ? "" : pieces[0];
    const cells = dColumnAsDelta(
      (first ? pieces : pieces.slice(1))
        .map(parseCell)
        .filter((cell): cell is Cell => cell !== null),
    );
    if (cells.length > 0) rows.push({ label, cells });
  }
  return rows;
}

// Coluna "D" (variação publicada como "D: x%"): só a que vem logo depois das duas primeiras colunas
// da linha ("3T26: a | 2T26: b | D: x%") é a variação entre elas. As outras D não têm par definido
// aqui: saem da tabela em vez de virar uma coluna de período chamada "D".
function dColumnAsDelta(cells: Cell[]): Cell[] {
  const isD = (cell: Cell | undefined): cell is ValueCell => cell?.kind === "value" && cell.col === "D";
  const [first, second, third, ...rest] = cells;
  const keepRest = rest.filter((cell) => !isD(cell));
  if (first?.kind === "value" && second?.kind === "value" && isD(third)) {
    const raw = third.raw.trim();
    const delta: DeltaCell = {
      kind: "delta",
      left: first.col,
      right: second.col,
      raw,
      negative: raw.startsWith("-") || raw.startsWith("("),
    };
    return [first, second, delta, ...keepRest];
  }
  return cells.filter((cell) => !isD(cell));
}

export function isTable(excerpt: string): boolean {
  return parseRows(excerpt).length > 0;
}

// Δ% com sinal explícito: "7,1%" vira "+7,1%"; "(0,9%)" vira "-0,9%".
export function deltaLabel(cell: DeltaCell): string {
  const digits = cell.raw.replace(/[()]/g, "").replace(/^[+-]/, "").trim();
  return `${cell.negative ? "-" : "+"}${digits}`;
}

// Identidade de uma célula dentro do bloco: a coluna de um período ou a variação entre dois.
export function cellKey(cell: Cell): string {
  return cell.kind === "value" ? `v:${cell.col}` : `d:${cell.left}:${cell.right}`;
}

export interface TableColumn {
  key: string;
  header: string;
}

export interface TableBlock {
  columns: TableColumn[];
  rows: TableRow[];
}

// Linhas com as mesmas colunas, na mesma ordem, formam um bloco com cabeçalho próprio.
// Quando a estrutura muda, começa outro bloco: nunca se alinha célula a coluna diferente.
export function parseBlocks(excerpt: string): TableBlock[] {
  const blocks: TableBlock[] = [];
  let signature: string | null = null;
  for (const row of parseRows(excerpt)) {
    const keys = row.cells.map(cellKey);
    const current = keys.join("|");
    if (signature === null || current !== signature) {
      blocks.push({
        columns: row.cells.map((cell, index) => ({
          key: keys[index],
          header: cell.kind === "value" ? cell.col : "Δ%",
        })),
        rows: [],
      });
      signature = current;
    }
    blocks[blocks.length - 1].rows.push(row);
  }
  return blocks;
}

export interface FocusedColumns {
  // Chaves das colunas visíveis por padrão: o período citado, o comparável e a Δ% entre eles.
  keys: string[];
  cited: string | null;
  comparable: string | null;
}

// Por padrão a tabela mostra só o que a resposta usa: a coluna do período citado, a do período
// comparável (o da variação na mesma linha) e a Δ% entre os dois. O resto fica em "+ linhas do trecho".
export function focusedColumns(block: TableBlock, numbers: string[]): FocusedColumns {
  const hitRow = block.rows.find((row) =>
    row.cells.some((cell) => cell.kind === "value" && numbers.includes(cell.raw)),
  );
  const hit = hitRow?.cells.find(
    (cell): cell is ValueCell => cell.kind === "value" && numbers.includes(cell.raw),
  );
  if (hitRow && hit) {
    const delta = hitRow.cells.find(
      (cell): cell is DeltaCell => cell.kind === "delta" && cell.left === hit.col,
    );
    const comparable = delta?.right ?? null;
    const keys = [`v:${hit.col}`];
    if (comparable) keys.push(`v:${comparable}`, `d:${hit.col}:${comparable}`);
    return { keys, cited: hit.col, comparable };
  }
  // Sem número citado nesta tabela: os dois primeiros períodos do bloco.
  const values = block.columns.filter((column) => column.key.startsWith("v:"));
  const keys = values.slice(0, 2).map((column) => column.key);
  if (keys.length === 2) {
    const [first, second] = keys.map((key) => key.slice(2));
    keys.push(`d:${first}:${second}`);
  }
  return { keys, cited: null, comparable: null };
}
