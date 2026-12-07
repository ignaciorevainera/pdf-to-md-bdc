import json
from pathlib import Path
import yaml

from pdf_to_md.colab_ui import launch_uploader
from pdf_to_md.metadata import compute_sha256


def test_launch_uploader_converts_multiple_pdfs_with_tags_and_backup_collision(
    tmp_path, structured_pdf, table_pdf
):
    out_dir = tmp_path / "02_output_md"
    state_dir = tmp_path / "03_control"
    backup_dir = tmp_path / "04_uploads_backup"

    first_batch = {
        "uno.pdf": structured_pdf.read_bytes(),
        "dos.pdf": table_pdf.read_bytes(),
    }
    res1 = launch_uploader(
        out_dir,
        state_dir,
        category="itsm_itam",
        tags="cmdb, activos",
        backup_pdf_dir=backup_dir,
        save_backup=True,
        auto_download=False,
        uploader=lambda: first_batch,
    )
    assert len(res1) == 2
    assert all(r.status == "converted" for r in res1)
    assert (backup_dir / "itsm_itam" / "uno.pdf").exists()
    assert (backup_dir / "itsm_itam" / "dos.pdf").exists()

    fm_text = res1[0].output_path.read_text(encoding="utf-8").split("\n---\n", 1)[0][4:]
    fm = yaml.safe_load(fm_text)
    assert fm["ingest_mode"] == "drag_and_drop"
    assert fm["category"] == "itsm_itam"
    assert fm["tags"] == ["cmdb", "activos"]

    colliding_batch = {"uno.pdf": table_pdf.read_bytes()}
    res2 = launch_uploader(
        out_dir,
        state_dir,
        category="itsm_itam",
        backup_pdf_dir=backup_dir,
        save_backup=True,
        force=True,
        uploader=lambda: colliding_batch,
    )
    assert len(res2) == 1
    assert res2[0].status == "converted"
    table_sha = compute_sha256(table_pdf)
    assert (backup_dir / "itsm_itam" / f"uno_{table_sha[:6]}.pdf").exists()
    assert (backup_dir / "itsm_itam" / "uno.pdf").exists()


def test_launch_uploader_auto_download_triggers_for_converted_and_idempotent_existing(
    tmp_path, structured_pdf
):
    out_dir = tmp_path / "out"
    state_dir = tmp_path / "state"
    downloaded: list[str] = []
    payload = {"doc.pdf": structured_pdf.read_bytes()}

    res1 = launch_uploader(
        out_dir,
        state_dir,
        auto_download=True,
        uploader=lambda: payload,
        downloader=downloaded.append,
    )
    assert res1[0].status == "converted"
    assert len(downloaded) == 1

    res2 = launch_uploader(
        out_dir,
        state_dir,
        auto_download=True,
        uploader=lambda: payload,
        downloader=downloaded.append,
    )
    assert res2[0].status == "skipped_idempotent"
    assert len(downloaded) == 2
    assert downloaded[0] == downloaded[1]


def test_launch_uploader_skips_non_pdf_files_gracefully(tmp_path, structured_pdf):
    out_dir = tmp_path / "out"
    state_dir = tmp_path / "state"
    payload = {
        "notas.txt": b"hola mundo",
        "doc.pdf": structured_pdf.read_bytes(),
    }
    results = launch_uploader(
        out_dir,
        state_dir,
        uploader=lambda: payload,
    )
    assert len(results) == 2
    statuses = {r.source_path.name: r.status for r in results}
    assert statuses["notas.txt"] == "error"
    assert statuses["doc.pdf"] == "converted"


def test_run_colab_notebook_structure_and_decoupling():
    nb_path = Path(__file__).resolve().parents[1] / "notebooks" / "run_colab.ipynb"
    assert nb_path.exists()
    nb = json.loads(nb_path.read_text(encoding="utf-8"))

    assert nb["nbformat"] == 4
    code_cells = [cell for cell in nb["cells"] if cell["cell_type"] == "code"]
    assert len(code_cells) == 6

    full_source = "\n".join("".join(cell["source"]) for cell in code_cells)
    assert "drive.mount" in full_source
    assert "pdf_to_md.pipeline" in full_source
    assert "launch_uploader" in full_source
    assert "runtime.unassign()" in full_source
    assert "pdf_to_md.web_ui" in full_source
    assert "#@param" in full_source

    for forbidden in ("pdfplumber", "yaml.safe_dump", "ipywidgets", "re.sub"):
        assert forbidden not in full_source
