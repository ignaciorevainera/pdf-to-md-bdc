from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
from typing import Literal

import yaml


@dataclass(frozen=True)
class DocumentMetadata:
    """YAML front matter metadata attached to each converted Markdown file."""

    title: str
    source_file: str
    relative_path: str
    category: str
    tags: list[str]
    ingest_mode: Literal["batch", "drag_and_drop"]
    sha256: str
    page_count: int
    has_text_layer: bool
    processed_at: str


def compute_sha256(path: Path, chunk_size: int = 65536) -> str:
    """Compute the SHA-256 hex digest of a file using streaming reads."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def infer_title(inferred_heading: str | None, source_file: str) -> str:
    """Infer document title from the primary heading or humanized filename."""
    if inferred_heading and inferred_heading.strip():
        return inferred_heading.strip()
    stem = Path(source_file).stem
    humanized = re.sub(r"[_\-]+", " ", stem).strip()
    return re.sub(r"\s+", " ", humanized) or stem


def render_front_matter(meta: DocumentMetadata) -> str:
    """Serialize DocumentMetadata into a valid YAML front matter block."""
    payload = {
        "title": meta.title,
        "source_file": meta.source_file,
        "relative_path": meta.relative_path,
        "category": meta.category,
        "tags": list(meta.tags),
        "ingest_mode": meta.ingest_mode,
        "sha256": meta.sha256,
        "page_count": meta.page_count,
        "has_text_layer": meta.has_text_layer,
        "processed_at": meta.processed_at,
    }
    dumped = yaml.safe_dump(payload, sort_keys=False, allow_unicode=True).strip()
    return f"---\n{dumped}\n---\n\n"


def read_front_matter_sha256(md_path: Path) -> str | None:
    """Read the sha256 field from an existing Markdown file's YAML front matter."""
    try:
        content = md_path.read_text(encoding="utf-8")
    except OSError:
        return None
    if not content.startswith("---\n"):
        return None
    parts = content.split("\n---\n", 1)
    if len(parts) < 2:
        return None
    yaml_text = parts[0][4:]
    try:
        parsed = yaml.safe_load(yaml_text)
    except yaml.YAMLError:
        return None
    if isinstance(parsed, dict) and isinstance(parsed.get("sha256"), str):
        return parsed["sha256"]
    return None
