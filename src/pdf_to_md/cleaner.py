import re


_PAGE_NUMBER_RE = re.compile(
    r"^(?:\d+|[-–—]\s*\d+\s*[-–—]|(?:p[aá]gina|page|p[aá]g\.?|p\.?)\s*\d+(?:\s*(?:de|of|/)\s*\d+)?)$",
    re.IGNORECASE,
)
_BLOCK_START_RE = re.compile(r"^(?:#{1,6}\s|[-*+]\s|\d+[.)]\s|>\s|\||```|~~~|---+$|\*\*\*+$|___+$)")
_HYPHEN_END_RE = re.compile(r"[A-Za-zÀ-ÿ]-$")
_LOWER_START_RE = re.compile(r"^[a-zà-ÿ]")


def _is_prose_line(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return False
    return _BLOCK_START_RE.match(stripped) is None


def clean_markdown(text: str) -> str:
    """Deterministically normalize extracted Markdown text."""
    if not text:
        return ""

    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    raw_lines = normalized.split("\n")

    filtered_lines: list[str] = []
    in_code_block = False

    for line in raw_lines:
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_code_block = not in_code_block
            filtered_lines.append(line.rstrip())
            continue

        if in_code_block:
            filtered_lines.append(line.rstrip())
            continue

        clean_line = re.sub(r"[\u00a0\t ]+", " ", line).strip()
        if clean_line and _PAGE_NUMBER_RE.match(clean_line):
            continue
        filtered_lines.append(clean_line)

    merged_lines: list[str] = []
    in_code_block = False

    for line in filtered_lines:
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_code_block = not in_code_block
            merged_lines.append(line)
            continue

        if in_code_block or not merged_lines:
            merged_lines.append(line)
            continue

        prev = merged_lines[-1]
        if (
            _is_prose_line(prev)
            and _is_prose_line(line)
            and not prev.endswith((".", "!", "?", ":"))
        ):
            if _HYPHEN_END_RE.search(prev) and _LOWER_START_RE.match(line):
                merged_lines[-1] = prev[:-1] + line
            else:
                merged_lines[-1] = f"{prev} {line}"
        else:
            merged_lines.append(line)

    collapsed = re.sub(r"\n{3,}", "\n\n", "\n".join(merged_lines)).strip()
    if not collapsed:
        return ""
    return collapsed + "\n"
