from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class TextLine:
    """Positioned single line of text in PDF user-space coordinates."""

    text: str
    x: float
    y: float
    size: float = 11.0


@dataclass(frozen=True)
class TableSpec:
    """Explicitly stroked grid table in PDF user-space coordinates."""

    x: float
    y_top: float
    col_widths: Sequence[float]
    row_height: float
    rows: Sequence[Sequence[str]]
    font_size: float = 9.0


@dataclass(frozen=True)
class PageSpec:
    """Single PDF page specification containing lines and tables."""

    lines: Sequence[TextLine] = ()
    tables: Sequence[TableSpec] = ()
    width: float = 612.0
    height: float = 792.0


def _escape_pdf_text(text: str) -> str:
    encoded = text.encode("latin-1", errors="replace").decode("latin-1")
    return encoded.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _render_page_stream(page: PageSpec) -> bytes:
    commands: list[str] = []
    for line in page.lines:
        escaped = _escape_pdf_text(line.text)
        commands.append(f"BT /F1 {line.size:.2f} Tf {line.x:.2f} {line.y:.2f} Td ({escaped}) Tj ET")

    for table in page.tables:
        total_w = sum(table.col_widths)
        n_rows = len(table.rows)
        total_h = n_rows * table.row_height
        y_bottom = table.y_top - total_h
        commands.append("0.75 w 0 0 0 RG")
        for r in range(n_rows + 1):
            y = table.y_top - r * table.row_height
            commands.append(f"{table.x:.2f} {y:.2f} m {table.x + total_w:.2f} {y:.2f} l S")

        x_cur = table.x
        for c in range(len(table.col_widths) + 1):
            commands.append(f"{x_cur:.2f} {table.y_top:.2f} m {x_cur:.2f} {y_bottom:.2f} l S")
            if c < len(table.col_widths):
                x_cur += table.col_widths[c]

        for r_idx, row in enumerate(table.rows):
            row_top = table.y_top - r_idx * table.row_height
            x_cell = table.x
            for c_idx, cell_text in enumerate(row):
                if cell_text:
                    for sub_idx, sub_line in enumerate(cell_text.split("\n")):
                        escaped = _escape_pdf_text(sub_line)
                        ty = row_top - 13.0 - sub_idx * (table.font_size + 2.0)
                        commands.append(
                            f"BT /F1 {table.font_size:.2f} Tf {x_cell + 6.0:.2f} {ty:.2f} Td ({escaped}) Tj ET"
                        )
                if c_idx < len(table.col_widths):
                    x_cell += table.col_widths[c_idx]

    return ("\n".join(commands) + "\n").encode("latin-1")


def build_pdf(pages: Sequence[PageSpec]) -> bytes:
    """Build a minimal valid PDF 1.4 byte payload from page specs."""
    objects: list[bytes] = []
    page_obj_ids: list[int] = []
    font_obj_id = 3

    objects.append(b"")
    objects.append(b"")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")

    for page in pages:
        stream_data = _render_page_stream(page)
        content_obj_id = len(objects) + 1
        objects.append(
            f"<< /Length {len(stream_data)} >>\nstream\n".encode("ascii")
            + stream_data
            + b"endstream"
        )
        page_obj_id = len(objects) + 1
        page_obj_ids.append(page_obj_id)
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page.width:.0f} {page.height:.0f}] "
            f"/Resources << /Font << /F1 {font_obj_id} 0 R >> >> /Contents {content_obj_id} 0 R >>".encode("ascii")
        )

    kids = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objects[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objects[1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_obj_ids)} >>".encode("ascii")

    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for idx, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode("ascii"))
        out.extend(obj)
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        out.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(out)
