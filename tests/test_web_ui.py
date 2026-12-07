import importlib
from pathlib import Path
import sys
from types import SimpleNamespace
import zipfile

import pytest

from pdf_to_md.web_ui import _import_gradio, build_ui, convert_uploaded_files, main


def test_convert_uploaded_files_empty_inputs():
    for empty_input in (None, []):
        preview, download_path, status = convert_uploaded_files(empty_input)
        assert preview == ""
        assert download_path is None
        assert isinstance(status, str)
        assert status.strip() != ""


def test_convert_uploaded_files_single_pdf_with_and_without_metadata(structured_pdf):
    preview, download_path, status = convert_uploaded_files([str(structured_pdf)], include_metadata=True)
    assert preview.startswith("---\n")
    assert "\n---\n\n" in preview
    assert "Main Title" in preview
    assert download_path is not None
    out_file = Path(download_path)
    assert out_file.exists()
    assert out_file.suffix == ".md"
    assert out_file.read_text(encoding="utf-8") == preview
    assert "structured" in status.lower() or "1" in status

    preview_no_meta, download_no_meta, status_no_meta = convert_uploaded_files(
        [str(structured_pdf)],
        include_metadata=False,
    )
    assert not preview_no_meta.startswith("---\n")
    assert "Main Title" in preview_no_meta
    assert download_no_meta is not None
    out_no_meta = Path(download_no_meta)
    assert out_no_meta.exists()
    assert out_no_meta.suffix == ".md"
    assert out_no_meta.read_text(encoding="utf-8") == preview_no_meta
    assert status_no_meta.strip() != ""


def test_convert_uploaded_files_accepts_file_objects(structured_pdf):
    preview, download_path, status = convert_uploaded_files([SimpleNamespace(name=str(structured_pdf))])
    assert "Main Title" in preview
    assert download_path is not None
    assert Path(download_path).exists()
    assert Path(download_path).suffix == ".md"
    assert status.strip() != ""


def test_convert_uploaded_files_batch_returns_zip_and_first_preview(structured_pdf, table_pdf):
    preview, download_path, status = convert_uploaded_files([str(structured_pdf), str(table_pdf)])
    assert "Main Title" in preview
    assert download_path is not None
    zip_path = Path(download_path)
    assert zip_path.exists()
    assert zip_path.suffix == ".zip"

    with zipfile.ZipFile(zip_path, "r") as archive:
        names = set(archive.namelist())
        assert names == {"structured.md", "table.md"}
        table_md = archive.read("table.md").decode("utf-8")
        assert "SRV-01" in table_md

    assert "2" in status


def test_convert_uploaded_files_corrupt_and_non_pdf_inputs(tmp_path, corrupt_pdf):
    non_pdf = tmp_path / "notes.txt"
    non_pdf.write_text("plain text content", encoding="utf-8")
    missing_pdf = tmp_path / "missing.pdf"

    for bad_path in (corrupt_pdf, non_pdf, missing_pdf):
        preview, download_path, status = convert_uploaded_files([str(bad_path)])
        assert preview == ""
        assert download_path is None
        assert isinstance(status, str)
        assert status.strip() != ""


def test_imports_work_without_gradio(monkeypatch):
    monkeypatch.setitem(sys.modules, "gradio", None)
    sys.modules.pop("pdf_to_md.web_ui", None)
    sys.modules.pop("pdf_to_md", None)

    pkg = importlib.import_module("pdf_to_md")
    web_ui = importlib.import_module("pdf_to_md.web_ui")

    assert hasattr(pkg, "__version__")
    assert callable(web_ui.convert_uploaded_files)


def test_import_gradio_missing_raises_helpful_error(monkeypatch):
    monkeypatch.setitem(sys.modules, "gradio", None)
    with pytest.raises(ImportError, match=r'pip install -e "\.\[ui\]"'):
        _import_gradio()


def test_build_ui():
    gr = pytest.importorskip("gradio")
    demo = build_ui()
    assert isinstance(demo, gr.Blocks)


def test_main_parses_cli_args(monkeypatch):
    web_ui = importlib.import_module("pdf_to_md.web_ui")
    calls: list[tuple[bool, int | None]] = []

    def fake_launch_ui(share: bool = False, server_port: int | None = None) -> None:
        calls.append((share, server_port))

    monkeypatch.setattr(web_ui, "launch_ui", fake_launch_ui)

    web_ui.main([])
    web_ui.main(["--share", "--port", "7860"])

    assert calls == [(False, None), (True, 7860)]


def test_main_help_exits_zero():
    with pytest.raises(SystemExit) as exc_info:
        main(["--help"])
    assert exc_info.value.code == 0
