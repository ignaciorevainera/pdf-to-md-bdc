import hashlib
import yaml

from pdf_to_md.metadata import (
    DocumentMetadata,
    compute_sha256,
    infer_title,
    read_front_matter_sha256,
    render_front_matter,
)


def test_compute_sha256_matches_hashlib(tmp_path):
    sample = tmp_path / "sample.bin"
    payload = b"pdf-content-check-" * 5000
    sample.write_bytes(payload)

    assert compute_sha256(sample) == hashlib.sha256(payload).hexdigest()


def test_infer_title_prefers_heading_and_humanizes_filename():
    assert infer_title("Arquitectura CMDB", "apuntes_redes-unidad3.pdf") == "Arquitectura CMDB"
    assert infer_title("   ", "apuntes_redes-unidad3.pdf") == "apuntes redes unidad3"
    assert infer_title(None, "apuntes_redes-unidad3.pdf") == "apuntes redes unidad3"


def test_render_front_matter_yaml_safe_load_with_special_chars():
    meta = DocumentMetadata(
        title='Guía: "Redes" #1',
        source_file="guía_redes.pdf",
        relative_path="estudio/guía_redes.pdf",
        category="estudio",
        tags=["redes:lan", "guía #1"],
        ingest_mode="batch",
        sha256="a" * 64,
        page_count=14,
        has_text_layer=True,
        processed_at="2026-11-29T12:00:00Z",
    )
    rendered = render_front_matter(meta)
    assert rendered.startswith("---\n")
    assert rendered.endswith("---\n\n")

    yaml_block = rendered.split("---\n", 2)[1]
    parsed = yaml.safe_load(yaml_block)
    assert list(parsed.keys()) == [
        "title",
        "source_file",
        "relative_path",
        "category",
        "tags",
        "ingest_mode",
        "sha256",
        "page_count",
        "has_text_layer",
        "processed_at",
    ]
    assert parsed["title"] == 'Guía: "Redes" #1'
    assert parsed["tags"] == ["redes:lan", "guía #1"]
    assert parsed["processed_at"].endswith("Z")
    assert parsed["has_text_layer"] is True


def test_read_front_matter_sha256_parses_existing_and_returns_none_on_invalid(tmp_path):
    valid_md = tmp_path / "valid.md"
    valid_md.write_text("---\nsha256: abc123\n---\n\nBody\n", encoding="utf-8")
    assert read_front_matter_sha256(valid_md) == "abc123"

    no_fm = tmp_path / "plain.md"
    no_fm.write_text("# Heading\nBody\n", encoding="utf-8")
    assert read_front_matter_sha256(no_fm) is None

    broken_fm = tmp_path / "broken.md"
    broken_fm.write_text("---\n: [broken\n---\n", encoding="utf-8")
    assert read_front_matter_sha256(broken_fm) is None
