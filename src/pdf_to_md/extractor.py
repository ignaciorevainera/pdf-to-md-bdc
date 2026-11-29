from collections import Counter
from dataclasses import dataclass, field
import math
from pathlib import Path
import re
import statistics
from typing import Any, Protocol, Sequence

import pdfplumber

from pdf_to_md.config import ExtractionConfig


class PDFExtractionError(Exception):
    """Raised when a PDF file cannot be opened or parsed."""


@dataclass(frozen=True)
class ExtractionResult:
    """Structured result produced by a PDFExtractor."""

    markdown_body: str
    page_count: int
    has_text_layer: bool
    inferred_title: str | None
    warnings: list[str] = field(default_factory=list)


class PDFExtractor(Protocol):
    """Adapter interface for extracting Markdown content from a PDF file."""

    def extract(self, pdf_path: Path) -> ExtractionResult: ...


@dataclass(frozen=True)
class _TextLine:
    top: float
    text: str
    size: float


@dataclass(frozen=True)
class _PageData:
    lines: list[_TextLine]
    tables: list[tuple[float, str]]
    table_char_count: int


def _normalize_cell(cell: str | None) -> str:
    if cell is None:
        return ""
    cleaned = re.sub(r"\s*\n\s*", " ", str(cell)).strip()
    return cleaned.replace("|", "\\|")


def format_markdown_table(rows: Sequence[Sequence[str | None]]) -> str:
    """Format extracted table rows as a GitHub-Flavored Markdown table."""
    if not rows:
        return ""
    col_count = max(len(row) for row in rows)
    if col_count == 0:
        return ""

    normalized_rows: list[list[str]] = []
    for row in rows:
        padded = [_normalize_cell(row[idx] if idx < len(row) else None) for idx in range(col_count)]
        normalized_rows.append(padded)

    header = "| " + " | ".join(normalized_rows[0]) + " |"
    separator = "| " + " | ".join("---" for _ in range(col_count)) + " |"
    body = ["| " + " | ".join(row) + " |" for row in normalized_rows[1:]]
    return "\n".join([header, separator, *body])


def _point_in_any_bbox(
    x: float,
    y: float,
    bboxes: Sequence[tuple[float, float, float, float]],
    tolerance: float = 1.0,
) -> bool:
    for x0, top, x1, bottom in bboxes:
        if (x0 - tolerance) <= x <= (x1 + tolerance) and (top - tolerance) <= y <= (bottom + tolerance):
            return True
    return False


def _group_words_into_lines(words: Sequence[dict[str, Any]], y_tolerance: float = 3.0) -> list[_TextLine]:
    if not words:
        return []
    sorted_words = sorted(words, key=lambda w: (float(w["top"]), float(w["x0"])))
    groups: list[list[dict[str, Any]]] = []
    for word in sorted_words:
        w_top = float(word["top"])
        if not groups or abs(w_top - float(groups[-1][0]["top"])) > y_tolerance:
            groups.append([word])
        else:
            groups[-1].append(word)

    lines: list[_TextLine] = []
    for group in groups:
        group_sorted = sorted(group, key=lambda w: float(w["x0"]))
        text = " ".join(str(w["text"]).strip() for w in group_sorted if str(w["text"]).strip())
        if not text:
            continue
        top = min(float(w["top"]) for w in group_sorted)
        sizes = [float(w["size"]) for w in group_sorted if "size" in w and w["size"] is not None]
        line_size = statistics.median(sizes) if sizes else 0.0
        lines.append(_TextLine(top=top, text=text, size=line_size))
    return lines


def _normalize_edge_signature(text: str) -> str:
    return re.sub(r"\d+", "#", text.strip().lower())


def _find_repeating_edge_signatures(
    pages: Sequence[_PageData],
    config: ExtractionConfig,
) -> set[str]:
    page_count = len(pages)
    if page_count < config.header_footer_min_pages:
        return set()

    threshold = math.ceil(page_count * config.header_footer_min_ratio)
    counts: Counter[str] = Counter()
    edge_n = config.header_footer_edge_lines

    for page in pages:
        if not page.lines:
            continue
        edge_lines = page.lines[:edge_n] + page.lines[-edge_n:]
        page_sigs = {_normalize_edge_signature(line.text) for line in edge_lines if line.text.strip()}
        for sig in page_sigs:
            counts[sig] += 1

    return {sig for sig, count in counts.items() if count >= threshold}


def _filter_edge_lines(
    lines: Sequence[_TextLine],
    repeating_sigs: set[str],
    edge_n: int,
) -> list[_TextLine]:
    if not repeating_sigs or not lines:
        return list(lines)
    total = len(lines)
    kept: list[_TextLine] = []
    for idx, line in enumerate(lines):
        is_edge = idx < edge_n or idx >= max(0, total - edge_n)
        if is_edge and _normalize_edge_signature(line.text) in repeating_sigs:
            continue
        kept.append(line)
    return kept


def _classify_line(line: _TextLine, body_median: float, config: ExtractionConfig) -> str:
    text = line.text.strip()
    if not text or body_median <= 0 or len(text) > config.max_heading_chars:
        return text
    if line.size >= body_median * config.h1_ratio:
        return f"# {text}"
    if line.size >= body_median * config.h2_ratio:
        return f"## {text}"
    if line.size >= body_median * config.h3_ratio:
        return f"### {text}"
    return text


class PdfPlumberExtractor:
    """Page-by-page PDF extractor powered by pdfplumber with table exclusion."""

    def __init__(self, config: ExtractionConfig | None = None) -> None:
        self.config = config or ExtractionConfig()

    def extract(self, pdf_path: Path) -> ExtractionResult:
        pages_data: list[_PageData] = []
        char_sizes: list[float] = []

        try:
            with pdfplumber.open(pdf_path) as pdf:
                page_count = len(pdf.pages)
                for page in pdf.pages:
                    found_tables = page.find_tables()
                    table_bboxes = [tuple(float(v) for v in tbl.bbox) for tbl in found_tables]

                    tables_out: list[tuple[float, str]] = []
                    table_chars = 0
                    for tbl in found_tables:
                        rows = tbl.extract()
                        md_table = format_markdown_table(rows)
                        if md_table:
                            tables_out.append((float(tbl.bbox[1]), md_table))
                            for row in rows:
                                for cell in row:
                                    if cell:
                                        table_chars += sum(1 for ch in str(cell) if not ch.isspace())

                    if table_bboxes:
                        non_table_page = page.filter(
                            lambda obj, bboxes=table_bboxes: obj.get("object_type") != "char"
                            or not _point_in_any_bbox(
                                (float(obj["x0"]) + float(obj["x1"])) / 2.0,
                                (float(obj["top"]) + float(obj["bottom"])) / 2.0,
                                bboxes,
                            )
                        )
                    else:
                        non_table_page = page

                    for ch in non_table_page.chars:
                        if "size" in ch and ch["size"] is not None:
                            char_sizes.append(float(ch["size"]))

                    words = non_table_page.extract_words(extra_attrs=["size"])
                    lines = _group_words_into_lines(words)
                    pages_data.append(
                        _PageData(
                            lines=lines,
                            tables=tables_out,
                            table_char_count=table_chars,
                        )
                    )
        except Exception as exc:
            raise PDFExtractionError(f"Failed to read PDF {pdf_path.name}: {exc}") from exc

        body_median = statistics.median(char_sizes) if char_sizes else 0.0
        repeating_sigs = _find_repeating_edge_signatures(pages_data, self.config)

        page_blocks: list[str] = []
        non_ws_chars = 0
        inferred_title: str | None = None

        for page_data in pages_data:
            kept_lines = _filter_edge_lines(
                page_data.lines,
                repeating_sigs,
                self.config.header_footer_edge_lines,
            )
            items: list[tuple[float, str, float, str]] = []
            for line in kept_lines:
                formatted = _classify_line(line, body_median, self.config)
                non_ws_chars += sum(1 for ch in line.text if not ch.isspace())
                kind = "heading" if formatted.startswith("#") else "body"
                if inferred_title is None and formatted.startswith("# "):
                    inferred_title = formatted[2:].strip()
                items.append((line.top, kind, line.size, formatted))

            for top_y, md_table in page_data.tables:
                items.append((top_y, "table", 0.0, md_table))
            non_ws_chars += page_data.table_char_count

            items.sort(key=lambda item: item[0])
            if items:
                chunks: list[str] = [items[0][3]]
                for prev, curr in zip(items, items[1:]):
                    gap = curr[0] - prev[0]
                    is_same_paragraph = (
                        prev[1] == "body"
                        and curr[1] == "body"
                        and gap <= max(prev[2], 10.0) * 1.8
                    )
                    chunks.append(("\n" if is_same_paragraph else "\n\n") + curr[3])
                page_blocks.append("".join(chunks))

        if non_ws_chars < self.config.min_text_chars:
            return ExtractionResult(
                markdown_body="",
                page_count=page_count,
                has_text_layer=False,
                inferred_title=None,
                warnings=["No selectable text layer detected"],
            )

        return ExtractionResult(
            markdown_body="\n\n".join(page_blocks).strip(),
            page_count=page_count,
            has_text_layer=True,
            inferred_title=inferred_title,
            warnings=[],
        )
