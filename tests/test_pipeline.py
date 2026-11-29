import shutil
import yaml

from pdf_to_md.metadata import compute_sha256
from pdf_to_md.pipeline import main, process_directory, process_single_pdf
from pdf_to_md.state import StateStore
from tests.pdf_factory import PageSpec, TextLine, build_pdf


def _load_front_matter(md_path):
    text = md_path.read_text(encoding="utf-8")
    assert text.startswith("---\n")
    yaml_part = text.split("\n---\n", 1)[0][4:]
    return yaml.safe_load(yaml_part)


def test_batch_nested_and_root_category_inference_and_case_insensitive_pdf(
    tmp_path, structured_pdf, table_pdf
):
    in_dir = tmp_path / "01_input_pdfs"
    out_dir = tmp_path / "02_output_md"
    state_dir = tmp_path / "03_control"

    nested = in_dir / "estudio" / "redes" / "u3.pdf"
    nested.parent.mkdir(parents=True)
    shutil.copyfile(structured_pdf, nested)

    root_upper = in_dir / "MANUAL.PDF"
    shutil.copyfile(table_pdf, root_upper)

    summary = process_directory(in_dir, out_dir, state_dir)

    assert summary.total == 2
    assert summary.converted == 2
    assert summary.errors == 0

    nested_md = out_dir / "estudio" / "redes" / "u3.md"
    root_md = out_dir / "general" / "MANUAL.md"
    assert nested_md.exists()
    assert root_md.exists()

    nested_fm = _load_front_matter(nested_md)
    assert nested_fm["category"] == "estudio"
    assert nested_fm["relative_path"] == "estudio/redes/u3.pdf"
    assert nested_fm["ingest_mode"] == "batch"

    root_fm = _load_front_matter(root_md)
    assert root_fm["category"] == "general"
    assert root_fm["relative_path"] == "MANUAL.PDF"
    assert root_fm["ingest_mode"] == "batch"


def test_batch_idempotency_second_run_processes_zero_and_logs_omissions(tmp_path, structured_pdf):
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    state_dir = tmp_path / "state"
    (in_dir / "estudio").mkdir(parents=True)
    shutil.copyfile(structured_pdf, in_dir / "estudio" / "apuntes.pdf")

    first = process_directory(in_dir, out_dir, state_dir)
    assert first.converted == 1

    second = process_directory(in_dir, out_dir, state_dir)
    assert second.converted == 0
    assert second.skipped_idempotent == 1

    log_text = (state_dir / "execution.log").read_text(encoding="utf-8")
    assert "skipped" in log_text.lower() or "omit" in log_text.lower()


def test_batch_regenerates_manually_deleted_md(tmp_path, structured_pdf):
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    state_dir = tmp_path / "state"
    (in_dir / "estudio").mkdir(parents=True)
    shutil.copyfile(structured_pdf, in_dir / "estudio" / "apuntes.pdf")

    process_directory(in_dir, out_dir, state_dir)
    generated = out_dir / "estudio" / "apuntes.md"
    assert generated.exists()
    generated.unlink()

    rerun = process_directory(in_dir, out_dir, state_dir)
    assert rerun.converted == 1
    assert generated.exists()


def test_batch_in_place_update_overwrites_same_path(tmp_path, structured_pdf, table_pdf):
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    state_dir = tmp_path / "state"
    pdf_path = in_dir / "estudio" / "doc.pdf"
    pdf_path.parent.mkdir(parents=True)
    shutil.copyfile(structured_pdf, pdf_path)

    process_directory(in_dir, out_dir, state_dir)
    target_md = out_dir / "estudio" / "doc.md"
    assert "Main Title" in target_md.read_text(encoding="utf-8")

    shutil.copyfile(table_pdf, pdf_path)
    updated = process_directory(in_dir, out_dir, state_dir)
    assert updated.converted == 1
    assert list((out_dir / "estudio").glob("*.md")) == [target_md]
    assert "SRV-01" in target_md.read_text(encoding="utf-8")


def test_collision_between_distinct_sources_uses_hash_suffix_even_with_force(
    tmp_path, structured_pdf, table_pdf
):
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    state_dir = tmp_path / "state"
    in_dir.mkdir()

    root_manual = in_dir / "manual.pdf"
    general_manual = in_dir / "general" / "manual.pdf"
    general_manual.parent.mkdir(parents=True)
    shutil.copyfile(structured_pdf, root_manual)
    shutil.copyfile(table_pdf, general_manual)

    summary = process_directory(in_dir, out_dir, state_dir)
    assert summary.converted == 2
    general_files = sorted((out_dir / "general").glob("*.md"))
    assert len(general_files) == 2

    third_pdf = tmp_path / "manual.pdf"
    third_pdf.write_bytes(
        build_pdf(
            [
                PageSpec(
                    lines=[
                        TextLine("Third completely distinct document for force test.", 72, 700, 11.0),
                        TextLine("Second line ensuring minimum character threshold.", 72, 680, 11.0),
                    ]
                )
            ]
        )
    )
    third_sha = compute_sha256(third_pdf)
    res_force = process_single_pdf(
        third_pdf,
        out_dir,
        state_dir,
        category="general",
        ingest_mode="drag_and_drop",
        force=True,
    )
    assert res_force.status == "converted"
    assert res_force.output_path == out_dir / "general" / f"manual_{third_sha[:6]}.md"
    assert (out_dir / "general" / "manual.md").exists()


def test_scanned_pdf_creates_no_md_and_is_skipped_on_second_run(tmp_path, empty_scanned_pdf):
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    state_dir = tmp_path / "state"
    in_dir.mkdir()
    shutil.copyfile(empty_scanned_pdf, in_dir / "scan.pdf")

    first = process_directory(in_dir, out_dir, state_dir)
    assert first.skipped_no_text == 1
    assert first.converted == 0
    assert list(out_dir.rglob("*.md")) == []

    sha = compute_sha256(in_dir / "scan.pdf")
    entry = StateStore(state_dir).get(sha)
    assert entry is not None
    assert entry.status == "no_text_layer"

    second = process_directory(in_dir, out_dir, state_dir)
    assert second.skipped_idempotent == 1


def test_corrupt_pdf_logged_and_batch_continues(tmp_path, corrupt_pdf, structured_pdf):
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    state_dir = tmp_path / "state"
    in_dir.mkdir()
    shutil.copyfile(corrupt_pdf, in_dir / "a_corrupt.pdf")
    shutil.copyfile(structured_pdf, in_dir / "b_valid.pdf")

    summary = process_directory(in_dir, out_dir, state_dir)
    assert summary.total == 2
    assert summary.errors == 1
    assert summary.converted == 1
    assert (out_dir / "general" / "b_valid.md").exists()

    corrupt_sha = compute_sha256(in_dir / "a_corrupt.pdf")
    entry = StateStore(state_dir).get(corrupt_sha)
    assert entry is not None
    assert entry.status == "error"

    log_text = (state_dir / "execution.log").read_text(encoding="utf-8")
    assert "a_corrupt.pdf" in log_text


def test_cli_batch_and_single_file_modes(tmp_path, structured_pdf, table_pdf):
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    state_dir = tmp_path / "state"
    in_dir.mkdir()
    shutil.copyfile(structured_pdf, in_dir / "doc1.pdf")

    rc_batch = main(
        [
            "--input-dir",
            str(in_dir),
            "--output-dir",
            str(out_dir),
            "--state-dir",
            str(state_dir),
        ]
    )
    assert rc_batch == 0
    assert (out_dir / "general" / "doc1.md").exists()

    rc_single = main(
        [
            "--input-file",
            str(table_pdf),
            "--output-dir",
            str(out_dir),
            "--state-dir",
            str(state_dir),
            "--category",
            "itsm_itam",
            "--tags",
            "cmdb,sop",
        ]
    )
    assert rc_single == 0
    single_md = out_dir / "itsm_itam" / "table.md"
    assert single_md.exists()
    fm = _load_front_matter(single_md)
    assert fm["ingest_mode"] == "drag_and_drop"
    assert fm["category"] == "itsm_itam"
    assert fm["tags"] == ["cmdb", "sop"]
