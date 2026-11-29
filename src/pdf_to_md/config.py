from dataclasses import dataclass, field


@dataclass(frozen=True)
class ExtractionConfig:
    """Thresholds and rules controlling PDF text, heading, and table extraction."""

    min_text_chars: int = 20
    h1_ratio: float = 1.45
    h2_ratio: float = 1.25
    h3_ratio: float = 1.12
    max_heading_chars: int = 120
    header_footer_min_pages: int = 3
    header_footer_min_ratio: float = 0.6
    header_footer_edge_lines: int = 2


@dataclass(frozen=True)
class PipelineConfig:
    """Top-level configuration for PDF to Markdown conversion."""

    default_category: str = "general"
    extraction: ExtractionConfig = field(default_factory=ExtractionConfig)
