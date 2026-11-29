import pytest

from pdf_to_md.extractor import (
    PDFExtractionError,
    PdfPlumberExtractor,
    format_markdown_table,
)


def test_extracts_headings_by_font_size_and_body_text(structured_pdf):
    result = PdfPlumberExtractor().extract(structured_pdf)

    assert result.page_count == 1
    assert result.has_text_layer is True
    assert result.inferred_title == "Main Title"
    lines = [line for line in result.markdown_body.splitlines() if line.strip()]
    assert lines[0] == "# Main Title"
    assert lines[1] == "## Section One"
    assert "### Subsection" in lines
    assert lines.index("# Main Title") < lines.index("## Section One") < lines.index("### Subsection")


def test_extracts_table_without_duplicating_text_and_escapes_special_cells(table_pdf):
    result = PdfPlumberExtractor().extract(table_pdf)

    assert result.has_text_layer is True
    body = result.markdown_body
    assert "Intro paragraph above table." in body
    assert "Closing paragraph below table." in body
    assert "| Asset | Status | Notes |" in body
    assert "| --- | --- | --- |" in body
    assert "| SRV-01 | OK \\| Verified | Line1 Line2 |" in body
    assert "| SRV-02 |  | Pending |" in body

    intro_idx = body.index("Intro paragraph above table.")
    table_idx = body.index("| Asset | Status | Notes |")
    closing_idx = body.index("Closing paragraph below table.")
    assert intro_idx < table_idx < closing_idx

    assert body.count("SRV-01") == 1
    assert body.count("SRV-02") == 1
    assert body.count("Pending") == 1
    assert body.count("Verified") == 1


def test_strips_repeating_headers_and_footers_with_digits_on_3plus_pages(multipage_header_footer_pdf):
    result = PdfPlumberExtractor().extract(multipage_header_footer_pdf)

    assert result.page_count == 3
    assert "Manual ITSM - Guia" not in result.markdown_body
    assert "Pagina 1 de 3" not in result.markdown_body
    assert "Pagina 2 de 3" not in result.markdown_body
    assert "Pagina 3 de 3" not in result.markdown_body
    assert "Contenido unico pagina uno sobre inventario." in result.markdown_body
    assert "Contenido unico pagina dos sobre activos." in result.markdown_body
    assert "Contenido unico pagina tres sobre procesos." in result.markdown_body


def test_preserves_top_and_bottom_lines_on_short_two_page_pdf(short_two_page_pdf):
    result = PdfPlumberExtractor().extract(short_two_page_pdf)

    assert result.page_count == 2
    assert "Encabezado Corto" in result.markdown_body
    assert "Pie Corto 1" in result.markdown_body
    assert "Pie Corto 2" in result.markdown_body


def test_empty_scanned_pdf_sets_has_text_layer_false(empty_scanned_pdf):
    result = PdfPlumberExtractor().extract(empty_scanned_pdf)

    assert result.page_count == 1
    assert result.has_text_layer is False
    assert result.markdown_body == ""
    assert result.warnings


def test_corrupt_pdf_raises_extraction_error(corrupt_pdf):
    with pytest.raises(PDFExtractionError):
        PdfPlumberExtractor().extract(corrupt_pdf)


def test_format_markdown_table_handles_none_and_multiline_cells():
    rows = [
        ["Col A", None, "Col | C"],
        ["val\nwrapped", "x"],
    ]
    md = format_markdown_table(rows)
    assert md == "\n".join(
        [
            "| Col A |  | Col \\| C |",
            "| --- | --- | --- |",
            "| val wrapped | x |  |",
        ]
    )
