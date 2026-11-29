import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import logging
from pathlib import Path
from typing import Literal, Sequence

from pdf_to_md.cleaner import clean_markdown
from pdf_to_md.config import PipelineConfig
from pdf_to_md.extractor import PDFExtractionError, PDFExtractor, PdfPlumberExtractor
from pdf_to_md.metadata import (
    DocumentMetadata,
    compute_sha256,
    infer_title,
    read_front_matter_sha256,
    render_front_matter,
)
from pdf_to_md.state import ManifestEntry, StateStore, configure_logger


@dataclass(frozen=True)
class ProcessResult:
    """Outcome of processing a single PDF file."""

    status: Literal["converted", "skipped_idempotent", "skipped_no_text", "error"]
    source_path: Path
    output_path: Path | None
    sha256: str
    message: str


@dataclass(frozen=True)
class BatchSummary:
    """Aggregated outcome for a directory batch run."""

    total: int
    converted: int
    skipped_idempotent: int
    skipped_no_text: int
    errors: int
    results: list[ProcessResult]


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _close_logger_handlers(logger: logging.Logger) -> None:
    for handler in list(logger.handlers):
        handler.flush()
        handler.close()
        logger.removeHandler(handler)


def _resolve_output_path(
    output_dir: Path,
    target_subdir: Path,
    stem: str,
    sha256: str,
    ingest_mode: str,
    resolved_relative_path: str,
    state_store: StateStore,
) -> Path:
    dest_dir = output_dir / target_subdir
    dest_dir.mkdir(parents=True, exist_ok=True)
    candidate = dest_dir / f"{stem}.md"
    if not candidate.exists():
        return candidate

    existing_sha = read_front_matter_sha256(candidate)
    if existing_sha == sha256:
        return candidate

    existing_entry = (
        state_store.get(existing_sha)
        if existing_sha
        else state_store.find_by_output_path(candidate)
    )
    if (
        ingest_mode == "batch"
        and existing_entry is not None
        and existing_entry.relative_path == resolved_relative_path
    ):
        return candidate

    return dest_dir / f"{stem}_{sha256[:6]}.md"


def process_single_pdf(
    pdf_path: Path,
    output_dir: Path,
    state_dir: Path,
    *,
    category: str = "general",
    tags: Sequence[str] = (),
    ingest_mode: Literal["batch", "drag_and_drop"] = "drag_and_drop",
    relative_path: str | None = None,
    output_subdir: Path | None = None,
    force: bool = False,
    extractor: PDFExtractor | None = None,
    config: PipelineConfig | None = None,
    state_store: StateStore | None = None,
    logger: logging.Logger | None = None,
) -> ProcessResult:
    """Process one PDF into Markdown with YAML front matter and manifest tracking."""
    pdf_path = Path(pdf_path)
    output_dir = Path(output_dir)
    state_dir = Path(state_dir)
    cfg = config or PipelineConfig()
    active_extractor = extractor or PdfPlumberExtractor(cfg.extraction)
    store = state_store or StateStore(state_dir)
    owns_logger = logger is None
    active_logger = logger or configure_logger(state_dir)

    clean_category = category.strip() or cfg.default_category
    clean_tags = [tag.strip() for tag in tags if tag.strip()]
    resolved_rel = relative_path or f"{clean_category}/{pdf_path.name}"
    target_subdir = output_subdir if output_subdir is not None else Path(clean_category)

    try:
        sha256 = compute_sha256(pdf_path)
        skip, existing = store.should_skip(sha256, force=force)
        if skip and existing is not None:
            existing_out = Path(existing.output_path) if existing.output_path else None
            msg = f"Skipped (idempotent, status={existing.status}): {resolved_rel}"
            active_logger.info(msg)
            return ProcessResult(
                status="skipped_idempotent",
                source_path=pdf_path,
                output_path=existing_out,
                sha256=sha256,
                message=msg,
            )

        now_iso = _utc_now_iso()
        try:
            extraction = active_extractor.extract(pdf_path)
        except Exception as exc:
            err_msg = str(exc) if isinstance(exc, PDFExtractionError) else f"Unexpected error processing {pdf_path.name}: {exc}"
            store.upsert(
                ManifestEntry(
                    sha256=sha256,
                    status="error",
                    source_file=pdf_path.name,
                    relative_path=resolved_rel,
                    output_path=None,
                    category=clean_category,
                    tags=clean_tags,
                    ingest_mode=ingest_mode,
                    processed_at=now_iso,
                    error=err_msg,
                )
            )
            active_logger.error("Failed %s: %s", resolved_rel, err_msg)
            return ProcessResult(
                status="error",
                source_path=pdf_path,
                output_path=None,
                sha256=sha256,
                message=err_msg,
            )

        if not extraction.has_text_layer:
            warn_msg = f"Skipped (no selectable text layer): {resolved_rel}"
            store.upsert(
                ManifestEntry(
                    sha256=sha256,
                    status="no_text_layer",
                    source_file=pdf_path.name,
                    relative_path=resolved_rel,
                    output_path=None,
                    category=clean_category,
                    tags=clean_tags,
                    ingest_mode=ingest_mode,
                    processed_at=now_iso,
                    error=None,
                )
            )
            active_logger.warning(warn_msg)
            return ProcessResult(
                status="skipped_no_text",
                source_path=pdf_path,
                output_path=None,
                sha256=sha256,
                message=warn_msg,
            )

        cleaned_body = clean_markdown(extraction.markdown_body)
        title = infer_title(extraction.inferred_title, pdf_path.name)
        meta = DocumentMetadata(
            title=title,
            source_file=pdf_path.name,
            relative_path=resolved_rel,
            category=clean_category,
            tags=clean_tags,
            ingest_mode=ingest_mode,
            sha256=sha256,
            page_count=extraction.page_count,
            has_text_layer=True,
            processed_at=now_iso,
        )
        out_path = _resolve_output_path(
            output_dir=output_dir,
            target_subdir=target_subdir,
            stem=pdf_path.stem,
            sha256=sha256,
            ingest_mode=ingest_mode,
            resolved_relative_path=resolved_rel,
            state_store=store,
        )
        out_path.write_text(render_front_matter(meta) + cleaned_body, encoding="utf-8")

        store.upsert(
            ManifestEntry(
                sha256=sha256,
                status="success",
                source_file=pdf_path.name,
                relative_path=resolved_rel,
                output_path=str(out_path),
                category=clean_category,
                tags=clean_tags,
                ingest_mode=ingest_mode,
                processed_at=now_iso,
                error=None,
            )
        )
        ok_msg = f"Converted {resolved_rel} -> {out_path}"
        active_logger.info(ok_msg)
        return ProcessResult(
            status="converted",
            source_path=pdf_path,
            output_path=out_path,
            sha256=sha256,
            message=ok_msg,
        )
    finally:
        if owns_logger:
            _close_logger_handlers(active_logger)


def process_directory(
    input_dir: Path,
    output_dir: Path,
    state_dir: Path,
    *,
    force: bool = False,
    extractor: PDFExtractor | None = None,
    config: PipelineConfig | None = None,
) -> BatchSummary:
    """Recursively process all PDFs in input_dir into output_dir."""
    input_dir = Path(input_dir)
    output_dir = Path(output_dir)
    state_dir = Path(state_dir)
    cfg = config or PipelineConfig()
    active_extractor = extractor or PdfPlumberExtractor(cfg.extraction)
    store = StateStore(state_dir)
    logger = configure_logger(state_dir)

    try:
        pdf_files = sorted(
            (p for p in input_dir.rglob("*") if p.is_file() and p.suffix.lower() == ".pdf"),
            key=lambda p: p.relative_to(input_dir).as_posix(),
        )

        results: list[ProcessResult] = []
        for pdf_file in pdf_files:
            rel = pdf_file.relative_to(input_dir)
            if len(rel.parts) > 1:
                category = rel.parts[0]
                output_subdir = rel.parent
            else:
                category = cfg.default_category
                output_subdir = Path(cfg.default_category)

            res = process_single_pdf(
                pdf_file,
                output_dir,
                state_dir,
                category=category,
                ingest_mode="batch",
                relative_path=rel.as_posix(),
                output_subdir=output_subdir,
                force=force,
                extractor=active_extractor,
                config=cfg,
                state_store=store,
                logger=logger,
            )
            results.append(res)

        converted = sum(1 for r in results if r.status == "converted")
        skipped_idempotent = sum(1 for r in results if r.status == "skipped_idempotent")
        skipped_no_text = sum(1 for r in results if r.status == "skipped_no_text")
        errors = sum(1 for r in results if r.status == "error")
        logger.info(
            "Batch summary: total=%d converted=%d skipped=%d no_text=%d errors=%d",
            len(results),
            converted,
            skipped_idempotent,
            skipped_no_text,
            errors,
        )
        return BatchSummary(
            total=len(results),
            converted=converted,
            skipped_idempotent=skipped_idempotent,
            skipped_no_text=skipped_no_text,
            errors=errors,
            results=results,
        )
    finally:
        _close_logger_handlers(logger)


def build_arg_parser() -> argparse.ArgumentParser:
    """Build CLI argument parser for batch and single-file pipeline modes."""
    parser = argparse.ArgumentParser(
        prog="pdf_to_md.pipeline",
        description="Convert PDF documents into Markdown with YAML front matter.",
    )
    source_group = parser.add_mutually_exclusive_group(required=True)
    source_group.add_argument("--input-dir", type=Path, help="Input directory for batch mode")
    source_group.add_argument("--input-file", type=Path, help="Single PDF path for individual mode")

    parser.add_argument("--output-dir", type=Path, required=True, help="Output directory for .md files")
    parser.add_argument("--state-dir", type=Path, required=True, help="Control directory for manifest and logs")
    parser.add_argument("--category", type=str, default="general", help="Category for single-file mode")
    parser.add_argument("--tags", type=str, default="", help="Comma-separated tags for single-file mode")
    parser.add_argument("--force", action="store_true", help="Reprocess files even if recorded in manifest")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for pdf_to_md.pipeline."""
    args = build_arg_parser().parse_args(list(argv) if argv is not None else None)
    if args.input_dir is not None:
        summary = process_directory(
            args.input_dir,
            args.output_dir,
            args.state_dir,
            force=args.force,
        )
        print(
            f"Batch finished: total={summary.total}, converted={summary.converted}, "
            f"skipped={summary.skipped_idempotent}, no_text={summary.skipped_no_text}, "
            f"errors={summary.errors}"
        )
        return 0

    tags = [t.strip() for t in args.tags.split(",") if t.strip()]
    result = process_single_pdf(
        args.input_file,
        args.output_dir,
        args.state_dir,
        category=args.category,
        tags=tags,
        ingest_mode="drag_and_drop",
        force=args.force,
    )
    print(result.message)
    return 1 if result.status == "error" else 0


if __name__ == "__main__":
    raise SystemExit(main())
