import argparse
from collections.abc import Sequence
from pathlib import Path
import tempfile
from typing import Any
import zipfile

from pdf_to_md.pipeline import process_single_pdf


def _coerce_path(item: object) -> Path:
    raw = getattr(item, "name", item)
    return Path(str(raw))


def _strip_front_matter(content: str) -> str:
    if content.startswith("---\n") and "\n---\n" in content[4:]:
        _, body = content.split("\n---\n", 1)
        return body[1:] if body.startswith("\n") else body
    return content


def convert_uploaded_files(
    file_paths: list[str] | None,
    include_metadata: bool = True,
) -> tuple[str, str | None, str]:
    """Convert one or more uploaded PDFs into Markdown and return preview, download path, and status."""
    if not file_paths:
        return ("", None, "No files selected. Upload one or more PDF files to convert.")

    work_dir = Path(tempfile.mkdtemp(prefix="pdf_to_md_ui_"))
    output_dir = work_dir / "output"
    state_dir = work_dir / "state"

    converted_paths: list[Path] = []
    issues: list[str] = []

    for item in file_paths:
        pdf_path = _coerce_path(item)
        if not pdf_path.exists() or not pdf_path.is_file():
            issues.append(f"{pdf_path.name}: file not found.")
            continue
        if pdf_path.suffix.lower() != ".pdf":
            issues.append(f"{pdf_path.name}: not a PDF file.")
            continue

        result = process_single_pdf(
            pdf_path,
            output_dir,
            state_dir,
            ingest_mode="drag_and_drop",
        )
        if result.status in ("error", "skipped_no_text"):
            issues.append(f"{pdf_path.name}: {result.message}")
            continue

        if result.output_path is not None and result.output_path.exists():
            if not include_metadata and result.status == "converted":
                content = result.output_path.read_text(encoding="utf-8")
                result.output_path.write_text(_strip_front_matter(content), encoding="utf-8")
            if result.output_path not in converted_paths:
                converted_paths.append(result.output_path)

    if not converted_paths:
        detail = "; ".join(issues) if issues else "No PDF files could be converted."
        return ("", None, f"Conversion failed: {detail}")

    first_preview = converted_paths[0].read_text(encoding="utf-8")
    if len(converted_paths) == 1:
        status = f"Converted 1 file: {converted_paths[0].name}"
        if issues:
            status = f"{status}. Issues: {'; '.join(issues)}"
        return (first_preview, str(converted_paths[0]), status)

    zip_path = work_dir / "converted_markdown.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for md_path in converted_paths:
            archive.write(md_path, arcname=md_path.name)

    status = f"Converted {len(converted_paths)} files into {zip_path.name}"
    if issues:
        status = f"{status}. Issues: {'; '.join(issues)}"
    return (first_preview, str(zip_path), status)


def _import_gradio() -> Any:
    try:
        import gradio as gr
    except ImportError as exc:
        raise ImportError(
            'Gradio is required to launch the web UI. Install it with: pip install -e ".[ui]"'
        ) from exc
    return gr


def build_ui() -> Any:
    """Build and return the Gradio Blocks interface for PDF-to-Markdown conversion."""
    gr = _import_gradio()

    with gr.Blocks(title="PDF to Markdown") as demo:
        gr.Markdown("# PDF to Markdown")
        file_input = gr.File(
            file_count="multiple",
            file_types=[".pdf"],
            label="Subir PDF(s)",
        )
        with gr.Accordion("Opciones avanzadas", open=False):
            include_metadata = gr.Checkbox(
                value=True,
                label="Incluir metadata YAML",
            )
        convert_btn = gr.Button("Convertir", variant="primary")
        status_output = gr.Textbox(label="Estado", interactive=False)
        download_output = gr.File(label="Descargar resultado")
        preview_output = gr.Markdown(label="Vista previa")

        convert_btn.click(
            fn=convert_uploaded_files,
            inputs=[file_input, include_metadata],
            outputs=[preview_output, download_output, status_output],
        )

    return demo


def launch_ui(share: bool = False, server_port: int | None = None) -> None:
    """Build and launch the Gradio web interface."""
    demo = build_ui()
    demo.launch(share=share, server_port=server_port)


def main(argv: Sequence[str] | None = None) -> None:
    """Parse CLI arguments and launch the Gradio web interface."""
    parser = argparse.ArgumentParser(description="Launch the PDF to Markdown Gradio web UI.")
    parser.add_argument(
        "--share",
        action="store_true",
        help="Create a public Gradio share link.",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="Server port for the Gradio web UI.",
    )
    args = parser.parse_args(argv)
    launch_ui(share=args.share, server_port=args.port)


if __name__ == "__main__":
    main()
