"""Adaptador do docling: converte o PDF em blocos (ver ridar/ingest/blocks.py).

O docling roda sem OCR (os releases têm camada de texto) e com reconhecimento de estrutura
de tabela. Os imports do docling são preguiçosos: o pacote só existe no grupo "ingest",
então o módulo carrega sem ele (é o caso do CI).
"""

from pathlib import Path
from typing import Any

from ridar.ingest.blocks import Block, ExtractedDocument, TableBlock, TextBlock, find_unit
from ridar.ingest.tables import resolve_unit, shape_table

EXTRACTOR_NAME = "docling-2.156.0"


class ExtractionError(Exception):
    """PDF ilegível, corrompido, ou docling não instalado."""


def extract_document(pdf_path: Path) -> ExtractedDocument:
    converter = _build_converter()
    try:
        result = converter.convert(pdf_path)
    except Exception as exc:  # o docling lança exceções variadas para PDFs ruins
        raise ExtractionError(
            f"docling não conseguiu ler {pdf_path.name}: {type(exc).__name__}"
        ) from exc
    return blocks_from_docling(result.document)


def page_one_text_with_pdfplumber(pdf_path: Path) -> str:
    """Texto da página 1 pela camada de texto do PDF (pdfplumber), sem OCR.

    Usado só na checagem de trimestre, quando o docling não lê a capa.
    """
    try:
        import pdfplumber
    except ImportError as exc:
        raise ExtractionError("pdfplumber não instalado: rode com --group ingest") from exc
    try:
        with pdfplumber.open(pdf_path) as pdf:
            if not pdf.pages:
                return ""
            return pdf.pages[0].extract_text() or ""
    except Exception as exc:  # pdfplumber lança exceções variadas para PDFs ruins
        raise ExtractionError(f"pdfplumber não conseguiu ler {pdf_path.name}") from exc


def _build_converter() -> Any:
    try:
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption
    except ImportError as exc:
        raise ExtractionError("docling não instalado: rode com --group ingest") from exc
    options = PdfPipelineOptions(do_ocr=False, do_table_structure=True)
    return DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
    )


def blocks_from_docling(document: Any) -> ExtractedDocument:
    """Percorre o DoclingDocument em ordem de leitura e gera os blocos.

    - Títulos e cabeçalhos de seção viram TextBlock e definem a seção dos blocos seguintes.
    - Legendas de tabela não viram texto: entram no título da tabela, sem duplicar.
    - Tabelas viram TableBlock, com cabeçalhos, linhas e unidade.
    """
    from docling_core.types.doc.items.table.table import TableItem
    from docling_core.types.doc.items.text import SectionHeaderItem, TextItem, TitleItem
    from docling_core.types.doc.labels import DocItemLabel

    items = [item for item, _level in document.iterate_items()]
    table_captions = {
        caption
        for item in items
        if isinstance(item, TableItem)
        for caption in [_caption(item, document)]
        if caption
    }

    # Declarações de unidade no texto, em ordem de leitura: alimentam os fallbacks por página
    # e por documento. Quem declara a unidade pode estar depois da tabela.
    declared: list[tuple[int, str]] = []
    for item in items:
        if isinstance(item, TextItem):
            text = _clean(item.text)
            if not text or text in table_captions:
                continue
            unit = find_unit(text)
            if unit:
                declared.append((_page(item), unit))
    page_units: dict[int, str] = {}
    for page, unit in declared:
        page_units.setdefault(page, unit)
    document_unit = (declared[0][1], declared[0][0]) if declared else None

    blocks: list[Block] = []
    section: str | None = None
    table_counts: dict[int, int] = {}
    last_text: dict[int, str] = {}
    for item in items:
        page = _page(item)
        if isinstance(item, TableItem):
            table_counts[page] = table_counts.get(page, 0) + 1
            blocks.append(
                _table_block(
                    item,
                    document,
                    page=page,
                    section=section,
                    index=table_counts[page],
                    preceding=last_text.get(page),
                    page_unit=page_units.get(page),
                    document_unit=document_unit,
                )
            )
        elif isinstance(item, TextItem):
            text = _clean(item.text)
            if not text:
                continue
            if item.label == DocItemLabel.CAPTION and text in table_captions:
                continue
            if isinstance(item, SectionHeaderItem | TitleItem):
                section = text
            blocks.append(TextBlock(page=page, section=section, text=text))
            last_text[page] = text
    return ExtractedDocument(page_count=len(document.pages), blocks=blocks)


def _table_block(
    item: Any,
    document: Any,
    *,
    page: int,
    section: str | None,
    index: int,
    preceding: str | None,
    page_unit: str | None,
    document_unit: tuple[str, int] | None,
) -> TableBlock:
    grid: list[list[Any]] = item.data.grid
    width = max((len(row) for row in grid), default=0)
    texts: list[list[str]] = []
    for row in grid:
        seen: set[int] = set()
        cells: list[str] = []
        for cell in row:
            # Célula mesclada aparece repetida na grade: o texto fica só na primeira posição.
            cells.append("" if id(cell) in seen else _clean(cell.text))
            seen.add(id(cell))
        texts.append(cells + [""] * (width - len(cells)))

    header_rows = [
        i for i, row in enumerate(grid) if any(getattr(c, "column_header", False) for c in row)
    ]
    if not header_rows and grid:
        header_rows = [0]
    full_header = []
    for column in range(width):
        parts = list(dict.fromkeys(texts[i][column] for i in header_rows if texts[i][column]))
        full_header.append(" ".join(parts))
    rows = [texts[i] for i in range(len(texts)) if i not in header_rows and any(texts[i])]
    headers, rows = shape_table(full_header, rows)

    caption = _caption(item, document)
    resolved = resolve_unit(
        page=page,
        caption=caption or None,
        header_text=" ".join(full_header),
        preceding=preceding,
        page_unit=page_unit,
        document_unit=document_unit,
    )
    unit, source, unit_page = resolved if resolved else (None, None, None)
    return TableBlock(
        page=page,
        section=section,
        index=index,
        title=caption or None,
        unit=unit,
        headers=headers,
        rows=rows,
        unit_source=source,
        unit_page=unit_page,
    )


def _caption(item: Any, document: Any) -> str:
    return _clean(item.caption_text(document))


def _page(item: Any) -> int:
    return int(item.prov[0].page_no) if item.prov else 1


def _clean(text: str | None) -> str:
    return " ".join((text or "").split())
