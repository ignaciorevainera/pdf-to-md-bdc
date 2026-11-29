from pdf_to_md.state import ManifestEntry, StateStore, configure_logger


def test_upsert_and_reload_persists_manifest_atomically(tmp_path):
    store = StateStore(tmp_path)
    entry = ManifestEntry(
        sha256="sha123",
        status="success",
        source_file="doc.pdf",
        relative_path="estudio/doc.pdf",
        output_path=str(tmp_path / "doc.md"),
        category="estudio",
        tags=["redes"],
        ingest_mode="batch",
        processed_at="2026-11-29T12:00:00Z",
    )
    store.upsert(entry)

    reloaded = StateStore(tmp_path)
    loaded = reloaded.get("sha123")
    assert loaded == entry
    assert list(tmp_path.glob("*.tmp")) == []


def test_should_skip_success_only_when_output_exists(tmp_path):
    md_file = tmp_path / "doc.md"
    md_file.write_text("content", encoding="utf-8")

    store = StateStore(tmp_path)
    entry = ManifestEntry(
        sha256="sha_ok",
        status="success",
        source_file="doc.pdf",
        relative_path="general/doc.pdf",
        output_path=str(md_file),
        category="general",
        tags=[],
        ingest_mode="batch",
        processed_at="2026-11-29T12:00:00Z",
    )
    store.upsert(entry)

    skip, found = store.should_skip("sha_ok")
    assert skip is True
    assert found == entry

    md_file.unlink()
    skip_after_delete, found_after_delete = store.should_skip("sha_ok")
    assert skip_after_delete is False
    assert found_after_delete == entry


def test_should_skip_no_text_layer_and_retry_error(tmp_path):
    store = StateStore(tmp_path)
    store.upsert(
        ManifestEntry(
            sha256="sha_scan",
            status="no_text_layer",
            source_file="scan.pdf",
            relative_path="general/scan.pdf",
            output_path=None,
            category="general",
            tags=[],
            ingest_mode="batch",
            processed_at="2026-11-29T12:00:00Z",
        )
    )
    store.upsert(
        ManifestEntry(
            sha256="sha_err",
            status="error",
            source_file="bad.pdf",
            relative_path="general/bad.pdf",
            output_path=None,
            category="general",
            tags=[],
            ingest_mode="batch",
            processed_at="2026-11-29T12:00:00Z",
            error="corrupt",
        )
    )

    assert store.should_skip("sha_scan")[0] is True
    assert store.should_skip("sha_scan", force=True)[0] is False
    assert store.should_skip("sha_err")[0] is False
    assert store.should_skip("sha_err", force=True)[0] is False


def test_configure_logger_writes_to_execution_log(tmp_path):
    logger = configure_logger(tmp_path)
    logger = configure_logger(tmp_path)
    logger.info("Primera corrida")
    logger.warning("Advertencia de prueba")
    for handler in list(logger.handlers):
        handler.flush()
        handler.close()
        logger.removeHandler(handler)

    log_text = (tmp_path / "execution.log").read_text(encoding="utf-8")
    assert log_text.count("Primera corrida") == 1
    assert log_text.count("Advertencia de prueba") == 1
