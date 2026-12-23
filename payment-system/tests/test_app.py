"""Cross-cutting behaviour: unexpected errors and log format."""
from __future__ import annotations

import json
import logging
import logging.config

from uvicorn.config import LOGGING_CONFIG

from app.logging_config import configure_logging
from app.services import product_service


def test_unexpected_error_is_generic_traceable_and_readable_by_browsers(
    public_client, monkeypatch
):
    def _boom(*_, **__):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(product_service, "list_products", _boom)
    resp = public_client.get("/products", headers={"Origin": "http://localhost:5173"})

    assert resp.status_code == 500
    assert "secret detail" not in resp.text
    assert resp.json()["request_id"] == resp.headers["x-request-id"]
    # Without this header a browser hides the response from the frontend.
    assert resp.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_uvicorn_access_log_is_json(capsys):
    root = logging.getLogger()
    before = (root.handlers[:], root.level)
    try:
        logging.config.dictConfig(LOGGING_CONFIG)  # what uvicorn does at startup
        configure_logging("INFO")
        logging.getLogger("uvicorn.access").info("GET %s %d", "/health", 200)
        line = json.loads(capsys.readouterr().out)
    finally:
        root.handlers[:], root.level = before
    assert (line["logger"], line["message"]) == ("uvicorn.access", "GET /health 200")
