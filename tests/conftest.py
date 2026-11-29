from pathlib import Path

import pytest

from tests.pdf_factory import PageSpec, TableSpec, TextLine, build_pdf


@pytest.fixture
def structured_pdf(tmp_path: Path) -> Path:
    page = PageSpec(
        lines=[
            TextLine("Main Title", 72, 720, size=20.0),
            TextLine("Section One", 72, 680, size=15.0),
            TextLine("This is the first body line with enough words.", 72, 650, size=11.0),
            TextLine("This is the second body line in the paragraph.", 72, 634, size=11.0),
            TextLine("Subsection", 72, 600, size=13.0),
            TextLine("Details under subsection with regular font size.", 72, 575, size=11.0),
            TextLine("Another regular line to anchor median font size.", 72, 559, size=11.0),
            TextLine("Final regular line on this structured document.", 72, 543, size=11.0),
        ]
    )
    path = tmp_path / "structured.pdf"
    path.write_bytes(build_pdf([page]))
    return path


@pytest.fixture
def table_pdf(tmp_path: Path) -> Path:
    page = PageSpec(
        lines=[
            TextLine("Intro paragraph above table.", 72, 720, size=11.0),
            TextLine("Closing paragraph below table.", 72, 520, size=11.0),
        ],
        tables=[
            TableSpec(
                x=72,
                y_top=680,
                col_widths=[140, 140, 160],
                row_height=34,
                rows=[
                    ["Asset", "Status", "Notes"],
                    ["SRV-01", "OK | Verified", "Line1\nLine2"],
                    ["SRV-02", "", "Pending"],
                ],
            )
        ],
    )
    path = tmp_path / "table.pdf"
    path.write_bytes(build_pdf([page]))
    return path


@pytest.fixture
def multipage_header_footer_pdf(tmp_path: Path) -> Path:
    pages = [
        PageSpec(
            lines=[
                TextLine("Manual ITSM - Guia", 72, 760, size=10.0),
                TextLine("Capitulo Uno", 72, 690, size=16.0),
                TextLine("Contenido unico pagina uno sobre inventario.", 72, 650, size=11.0),
                TextLine("Segundo parrafo de pagina uno para mediana.", 72, 634, size=11.0),
                TextLine("Pagina 1 de 3", 72, 40, size=10.0),
            ]
        ),
        PageSpec(
            lines=[
                TextLine("Manual ITSM - Guia", 72, 760, size=10.0),
                TextLine("Contenido unico pagina dos sobre activos.", 72, 680, size=11.0),
                TextLine("Segundo parrafo de pagina dos para mediana.", 72, 664, size=11.0),
                TextLine("Pagina 2 de 3", 72, 40, size=10.0),
            ]
        ),
        PageSpec(
            lines=[
                TextLine("Manual ITSM - Guia", 72, 760, size=10.0),
                TextLine("Contenido unico pagina tres sobre procesos.", 72, 680, size=11.0),
                TextLine("Segundo parrafo de pagina tres para mediana.", 72, 664, size=11.0),
                TextLine("Pagina 3 de 3", 72, 40, size=10.0),
            ]
        ),
    ]
    path = tmp_path / "multipage.pdf"
    path.write_bytes(build_pdf(pages))
    return path


@pytest.fixture
def short_two_page_pdf(tmp_path: Path) -> Path:
    pages = [
        PageSpec(
            lines=[
                TextLine("Encabezado Corto", 72, 760, size=11.0),
                TextLine("Cuerpo pagina uno con texto suficiente.", 72, 680, size=11.0),
                TextLine("Pie Corto 1", 72, 40, size=11.0),
            ]
        ),
        PageSpec(
            lines=[
                TextLine("Encabezado Corto", 72, 760, size=11.0),
                TextLine("Cuerpo pagina dos con texto suficiente.", 72, 680, size=11.0),
                TextLine("Pie Corto 2", 72, 40, size=11.0),
            ]
        ),
    ]
    path = tmp_path / "short_two_page.pdf"
    path.write_bytes(build_pdf(pages))
    return path


@pytest.fixture
def empty_scanned_pdf(tmp_path: Path) -> Path:
    path = tmp_path / "scanned_empty.pdf"
    path.write_bytes(build_pdf([PageSpec()]))
    return path


@pytest.fixture
def corrupt_pdf(tmp_path: Path) -> Path:
    path = tmp_path / "corrupt.pdf"
    path.write_bytes(b"not a valid pdf file %%% corrupted")
    return path
