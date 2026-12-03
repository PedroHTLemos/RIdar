"""Compara a extração de tabelas de três caminhos, em 3 páginas com tabelas do PDF:

- pdfplumber, estratégia por linhas (extrator anterior, descartado)
- pdfplumber, estratégia por texto (alternativa testada)
- docling (extrator adotado pelo pipeline)

Script histórico, usado para escolher o extrator. Não altera o pipeline.
Gera um relatório markdown em backend/scripts/out/ (ignorado pelo git).

Uso:
    uv sync --group ingest
    uv run --group ingest python scripts/compare_extractors.py data/pdfs/WEGE3_3T26.pdf
"""

import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import pdfplumber

OUT_DIR = Path(__file__).resolve().parent / "out"
NUMBER_RE = re.compile(r"\d{1,3}(?:\.\d{3})*,\d+")
TEXT_STRATEGY = {"vertical_strategy": "text", "horizontal_strategy": "text"}
PREVIEW_ROWS = 8

Grid = list[list[str]]


def clean_grid(raw: list[list[str | None]]) -> Grid:
    rows = [[" ".join((c or "").split()) for c in row] for row in raw if row]
    return [row for row in rows if any(row)]


def pick_pages(pdf: Any, count: int = 3) -> list[int]:
    """Páginas (base 1) com mais números brasileiros, usadas como amostra de tabelas."""
    scored: list[tuple[int, int]] = []
    for index, page in enumerate(pdf.pages, start=1):
        numbers = len(NUMBER_RE.findall(page.extract_text() or ""))
        scored.append((numbers, index))
    top = sorted(scored, reverse=True)[:count]
    return sorted(index for _, index in top)


def plumber_grids(page: Any, settings: dict[str, str] | None = None) -> list[Grid]:
    tables = page.find_tables(settings) if settings else page.find_tables()
    return [clean_grid(t.extract() or []) for t in tables]


def docling_grids(pdf_path: Path, pages: list[int]) -> dict[int, list[Grid]]:
    from docling.document_converter import DocumentConverter

    result = DocumentConverter().convert(str(pdf_path))
    grids: dict[int, list[Grid]] = defaultdict(list)
    for table in result.document.tables:
        if not table.prov:
            continue
        page_no = table.prov[0].page_no
        if page_no not in pages:
            continue
        grid = [[cell.text for cell in row] for row in table.data.grid]
        grids[page_no].append(clean_grid(grid))  # type: ignore[arg-type]
    return grids


def metrics(grids: list[Grid]) -> dict[str, int]:
    cells = [cell for grid in grids for row in grid for cell in row]
    return {
        "tabelas": len(grids),
        "linhas": sum(len(grid) for grid in grids),
        "colunas_max": max((len(row) for grid in grids for row in grid), default=0),
        "numeros_br": sum(len(NUMBER_RE.findall(cell)) for cell in cells),
    }


def preview(grid: Grid) -> str:
    lines = [" / ".join(cell.replace("|", "/") for cell in row) for row in grid[:PREVIEW_ROWS]]
    return "<br>".join(lines) if lines else "(sem tabela)"


def render_page(
    page_no: int,
    raw_text_numbers: int,
    results: dict[str, list[Grid]],
) -> list[str]:
    lines = [f"## Página {page_no}", ""]
    lines.append(f"Números brasileiros no texto bruto da página: **{raw_text_numbers}**.")
    lines.append("")
    lines.append("| extrator | tabelas | linhas | colunas (máx.) | números detectados |")
    lines.append("|---|---:|---:|---:|---:|")
    for name, grids in results.items():
        m = metrics(grids)
        lines.append(
            f"| {name} | {m['tabelas']} | {m['linhas']} | {m['colunas_max']} | {m['numeros_br']} |"
        )
    lines.append("")
    lines.append("Amostra lado a lado (primeiras linhas da maior tabela de cada extrator):")
    lines.append("")
    names = list(results)
    lines.append("| " + " | ".join(names) + " |")
    lines.append("|" + "---|" * len(names))
    samples = []
    for name in names:
        grids = results[name]
        largest = max(grids, key=lambda g: len(g) * max(len(r) for r in g), default=[])
        samples.append(preview(largest))
    lines.append("| " + " | ".join(samples) + " |")
    lines.append("")
    return lines


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("uso: python scripts/compare_extractors.py <pdf>", file=sys.stderr)
        return 2
    pdf_path = Path(argv[1])
    with pdfplumber.open(pdf_path) as pdf:
        pages = pick_pages(pdf)
        default: dict[int, list[Grid]] = {}
        text_strategy: dict[int, list[Grid]] = {}
        raw_numbers: dict[int, int] = {}
        for page_no in pages:
            page = pdf.pages[page_no - 1]
            default[page_no] = plumber_grids(page)
            text_strategy[page_no] = plumber_grids(page, TEXT_STRATEGY)
            raw_numbers[page_no] = len(NUMBER_RE.findall(page.extract_text() or ""))

    try:
        docling = docling_grids(pdf_path, pages)
        docling_available = True
    except ImportError:
        docling = {}
        docling_available = False
        print("docling não instalado: rode `uv sync --group ingest`.", file=sys.stderr)

    out = [
        f"# Comparação de extratores de tabela: {pdf_path.name}",
        "",
        "Páginas escolhidas pela quantidade de números no formato brasileiro (ex.: 10.143,6).",
        "O docling é o extrator adotado pelo pipeline.",
        "",
    ]
    for page_no in pages:
        results = {
            "pdfplumber (linhas)": default[page_no],
            "pdfplumber (texto)": text_strategy[page_no],
        }
        if docling_available:
            results["docling"] = docling.get(page_no, [])
        out.extend(render_page(page_no, raw_numbers[page_no], results))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    target = OUT_DIR / f"compare_{pdf_path.stem}.md"
    target.write_text("\n".join(out), encoding="utf-8")
    print(f"Relatório gravado em {target}")
    print("\n".join(out[:2]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
