"""Gera PDFs sintéticos para os testes. Nunca usa release real.

Suporta texto por linha e uma tabela com grade (linhas desenhadas), que o pdfplumber
detecta pela estratégia de linhas. Texto somente ASCII, para evitar problemas de codificação.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class PageSpec:
    lines: tuple[str, ...] = ()
    table: tuple[tuple[str, ...], ...] | None = None
    table_top: float = 500.0


def make_pdf(pages: list[PageSpec]) -> bytes:
    count = len(pages)
    objects: dict[int, bytes] = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    }
    kids: list[str] = []
    for index, spec in enumerate(pages):
        page_no, content_no = 4 + 2 * index, 5 + 2 * index
        kids.append(f"{page_no} 0 R")
        stream = _content_stream(spec)
        objects[page_no] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_no} 0 R >>"
        ).encode("ascii")
        objects[content_no] = (
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream"
        )
    objects[2] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {count} >>".encode("ascii")

    out = bytearray(b"%PDF-1.4\n")
    offsets: dict[int, int] = {}
    for number in sorted(objects):
        offsets[number] = len(out)
        out += f"{number} 0 obj\n".encode("ascii") + objects[number] + b"\nendobj\n"
    xref_at = len(out)
    size = max(objects) + 1
    out += f"xref\n0 {size}\n".encode("ascii")
    out += b"0000000000 65535 f \n"
    for number in range(1, size):
        out += f"{offsets[number]:010d} 00000 n \n".encode("ascii")
    out += f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{xref_at}\n%%EOF\n".encode("ascii")
    return bytes(out)


def _content_stream(spec: PageSpec) -> bytes:
    ops: list[str] = []
    y = 740.0
    for line in spec.lines:
        ops.append(f"BT /F1 11 Tf 50 {y} Td ({_escape(line)}) Tj ET")
        y -= 16
    if spec.table:
        rows = spec.table
        columns = max(len(row) for row in rows)
        col_w, row_h, top = 120.0, 20.0, spec.table_top
        ops.append("0.5 w")
        for r in range(len(rows) + 1):
            yy = top - r * row_h
            ops.append(f"50 {yy} m {50 + columns * col_w} {yy} l S")
        for c in range(columns + 1):
            xx = 50 + c * col_w
            ops.append(f"{xx} {top} m {xx} {top - len(rows) * row_h} l S")
        for r, row in enumerate(rows):
            for c, cell in enumerate(row):
                x = 52 + c * col_w
                ytext = top - r * row_h - 14
                ops.append(f"BT /F1 9 Tf {x} {ytext} Td ({_escape(cell)}) Tj ET")
    return "\n".join(ops).encode("ascii")


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
