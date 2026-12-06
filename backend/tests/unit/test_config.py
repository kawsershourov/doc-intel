from app.config import Settings


def test_settings_defaults():
    s = Settings(_env_file=None)
    assert s.max_upload_mb == 200
    assert s.max_pdf_pages == 2000
    assert s.ocr_min_chars == 30
    assert s.ocr_dpi == 300
    assert s.low_confidence == 0.7
    assert s.llm_provider == "anthropic"


def test_settings_env_override(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "heuristic")
    monkeypatch.setenv("CORS_ORIGINS", '["http://a.test"]')
    s = Settings(_env_file=None)
    assert s.llm_provider == "heuristic"
    assert s.cors_origins == ["http://a.test"]
