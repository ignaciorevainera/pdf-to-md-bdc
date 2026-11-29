import hashlib
from pathlib import Path
import tempfile
from typing import Callable, Sequence

from pdf_to_md.metadata import compute_sha256
from pdf_to_md.pipeline import ProcessResult, process_single_pdf


def _normalize_tags(tags: Sequence[str] | str) -> list[str]:
    if isinstance(tags, str):
        return [item.strip() for item in tags.split(",") if item.strip()]
    return [str(item).strip() for item in tags if str(item).strip()]


def _save_pdf_backup(backup_dir: Path, category: str, filename: str, payload: bytes, sha256: str) -> Path:
    dest_dir = backup_dir / category
    dest_dir.mkdir(parents=True, exist_ok=True)
    src_path = Path(filename)
    candidate = dest_dir / src_path.name
    if candidate.exists() and compute_sha256(candidate) != sha256:
        candidate = dest_dir / f"{src_path.stem}_{sha256[:6]}{src_path.suffix}"
    if not candidate.exists():
        candidate.write_bytes(payload)
    return candidate


def launch_uploader(
    output_dir: str | Path,
    state_dir: str | Path,
    *,
    category: str = "general",
    tags: Sequence[str] | str = (),
    backup_pdf_dir: str | Path | None = None,
    save_backup: bool = False,
    auto_download: bool = False,
    force: bool = False,
    uploader: Callable[[], dict[str, bytes]] | None = None,
    downloader: Callable[[str], None] | None = None,
) -> list[ProcessResult]:
    """Upload PDFs in Colab, convert them to Markdown, and optionally backup or download."""
    colab_files = None
    if uploader is None or (auto_download and downloader is None):
        from google.colab import files as colab_files

    active_uploader = uploader or colab_files.upload
    active_downloader = downloader or (colab_files.download if colab_files is not None else None)

    uploaded = active_uploader()
    if not uploaded:
        print("No se seleccionaron archivos.")
        return []

    clean_category = category.strip() or "general"
    clean_tags = _normalize_tags(tags)
    out_path = Path(output_dir)
    state_path = Path(state_dir)
    backup_path = Path(backup_pdf_dir) if backup_pdf_dir is not None else None

    results: list[ProcessResult] = []
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_root = Path(tmp_dir)
        for raw_name, payload in uploaded.items():
            safe_name = Path(raw_name).name
            if Path(safe_name).suffix.lower() != ".pdf":
                err = ProcessResult(
                    status="error",
                    source_path=Path(safe_name),
                    output_path=None,
                    sha256=hashlib.sha256(payload).hexdigest(),
                    message=f"Omitido (no es PDF): {safe_name}",
                )
                print(err.message)
                results.append(err)
                continue

            local_pdf = tmp_root / safe_name
            local_pdf.write_bytes(payload)
            res = process_single_pdf(
                local_pdf,
                out_path,
                state_path,
                category=clean_category,
                tags=clean_tags,
                ingest_mode="drag_and_drop",
                force=force,
            )
            results.append(res)

            if save_backup and backup_path is not None:
                _save_pdf_backup(backup_path, clean_category, safe_name, payload, res.sha256)

            if auto_download and active_downloader is not None and res.output_path is not None:
                if res.output_path.exists():
                    active_downloader(str(res.output_path))

            print(f"[{res.status}] {safe_name} -> {res.message}")

    return results
