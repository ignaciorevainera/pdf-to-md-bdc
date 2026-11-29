from pdf_to_md.cleaner import clean_markdown


def test_joins_orphan_line_wraps_and_hyphenated_words():
    raw = "Este es un parrafo\ncortado con pala-\nbra partida.\n\nOtro parrafo\nnormal."
    cleaned = clean_markdown(raw)
    assert cleaned == "Este es un parrafo cortado con palabra partida.\n\nOtro parrafo normal.\n"


def test_preserves_markdown_blocks():
    raw = "\n".join(
        [
            "# Titulo Principal",
            "",
            "- Item uno",
            "- Item dos",
            "1. Paso uno",
            "> Cita importante",
            "| Col A | Col B |",
            "| --- | --- |",
            "| 1 | 2 |",
            "```python",
            "def f():",
            "    return 1",
            "```",
            "---",
        ]
    )
    cleaned = clean_markdown(raw)
    assert cleaned == raw + "\n"


def test_removes_isolated_page_numbers():
    raw = "\n".join(
        [
            "Texto previo.",
            "3",
            "- 3 -",
            "Página 3 de 14",
            "Page 3 / 14",
            "Hay 3 equipos activos en el rack.",
        ]
    )
    cleaned = clean_markdown(raw)
    assert cleaned == "Texto previo.\nHay 3 equipos activos en el rack.\n"


def test_normalizes_unicode_whitespace_and_blank_lines():
    raw = "Hola\u00a0mundo   \t \n\n\n\n\nSegunda\t\tlinea  "
    cleaned = clean_markdown(raw)
    assert cleaned == "Hola mundo\n\nSegunda linea\n"
