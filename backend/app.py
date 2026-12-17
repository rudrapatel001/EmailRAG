"""Flask application entry point."""

from __future__ import annotations

from config import Settings, load_settings
from flask import Flask, jsonify
from flask_cors import CORS


def create_app(settings: Settings | None = None) -> Flask:
    """Create and configure the Flask application."""
    cfg = settings or load_settings()

    app = Flask(__name__)
    app.config["SETTINGS"] = cfg

    CORS(
        app,
        resources={r"/api/*": {"origins": [cfg.frontend_origin]}},
        supports_credentials=False,
    )

    @app.get("/api/health")
    def health():
        return jsonify(
            {
                "status": "ok",
                "embedding_model": cfg.embedding_model,
                "max_emails": cfg.max_emails,
                "max_query_chunks": cfg.max_query_chunks,
                "nvidia_key_configured": bool(cfg.nvidia_api_key),
            }
        ), 200

    return app


if __name__ == "__main__":
    runtime_settings = load_settings()
    flask_app = create_app(runtime_settings)
    flask_app.run(
        host=runtime_settings.flask_host,
        port=runtime_settings.flask_port,
        debug=False,
        threaded=True,
    )
