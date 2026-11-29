import pdfplumber

from pdf_to_md.config import PipelineConfig


def test_default_pipeline_config_values():
    config = PipelineConfig()
    assert config.default_category == "general"
    assert config.extraction.min_text_chars == 20
    assert config.extraction.header_footer_min_pages == 3
    assert config.extraction.header_footer_min_ratio == 0.6


def test_synthetic_pdf_fixtures_readable(
    structured_pdf,
    table_pdf,
    multipage_header_footer_pdf,
    empty_scanned_pdf,
    corrupt_pdf,
):
    with pdfplumber.open(structured_pdf) as pdf:
        assert len(pdf.pages) == 1

    with pdfplumber.open(table_pdf) as pdf:
        assert len(pdf.pages) == 1
        assert len(pdf.pages[0].find_tables()) == 1

    with pdfplumber.open(multipage_header_footer_pdf) as pdf:
        assert len(pdf.pages) == 3

    with pdfplumber.open(empty_scanned_pdf) as pdf:
        assert len(pdf.pages) == 1

    assert corrupt_pdf.exists()
    assert corrupt_pdf.read_bytes().startswith(b"not a valid pdf")
