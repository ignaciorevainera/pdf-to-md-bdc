from dataclasses import asdict, dataclass
import json
import logging
import os
from pathlib import Path
import tempfile
from typing import Literal


@dataclass
class ManifestEntry:
    """Persistent execution record for a processed PDF indexed by SHA-256."""

    sha256: str
    status: Literal["success", "no_text_layer", "error"]
    source_file: str
    relative_path: str
    output_path: str | None
    category: str
    tags: list[str]
    ingest_mode: str
    processed_at: str
    error: str | None = None


class StateStore:
    """Atomic JSON manifest store tracking processed PDFs in state_dir."""

    def __init__(self, state_dir: Path) -> None:
        self.state_dir = Path(state_dir)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.manifest_path = self.state_dir / "manifest.json"
        self._entries: dict[str, ManifestEntry] = {}
        self._load()

    def _load(self) -> None:
        if not self.manifest_path.exists():
            return
        raw = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        entries = raw.get("entries", {})
        for sha256, payload in entries.items():
            self._entries[sha256] = ManifestEntry(**payload)

    def _save(self) -> None:
        payload = {
            "version": 1,
            "entries": {sha: asdict(entry) for sha, entry in self._entries.items()},
        }
        fd, tmp_name = tempfile.mkstemp(
            prefix=".manifest_",
            suffix=".tmp",
            dir=str(self.state_dir),
        )
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, self.manifest_path)
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink()
            raise

    def get(self, sha256: str) -> ManifestEntry | None:
        return self._entries.get(sha256)

    def find_by_output_path(self, output_path: Path) -> ManifestEntry | None:
        target = str(output_path)
        for entry in self._entries.values():
            if entry.output_path == target:
                return entry
        return None

    def upsert(self, entry: ManifestEntry) -> None:
        self._entries[entry.sha256] = entry
        self._save()

    def should_skip(self, sha256: str, *, force: bool = False) -> tuple[bool, ManifestEntry | None]:
        entry = self._entries.get(sha256)
        if entry is None or force:
            return False, entry
        if entry.status == "success":
            if entry.output_path and Path(entry.output_path).exists():
                return True, entry
            return False, entry
        if entry.status == "no_text_layer":
            return True, entry
        return False, entry


def configure_logger(state_dir: Path, name: str = "pdf_to_md") -> logging.Logger:
    """Configure a UTF-8 file logger writing to state_dir/execution.log."""
    state_path = Path(state_dir)
    state_path.mkdir(parents=True, exist_ok=True)
    log_file = state_path / "execution.log"

    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    for handler in list(logger.handlers):
        handler.close()
        logger.removeHandler(handler)

    file_handler = logging.FileHandler(log_file, mode="a", encoding="utf-8")
    file_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(file_handler)
    return logger
