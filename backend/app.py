import os
from pathlib import Path

from flask import Flask, request, send_from_directory

from .api import api, error_response
from .db import close_db, initialize
from .issuance import new_serial

ROOT = Path(__file__).resolve().parent.parent


def create_app(config=None):
    frontend = ROOT / "frontend" / "dist"
    app = Flask(__name__, static_folder=frontend / "assets", static_url_path="/assets")
    app.config.from_mapping(
        DATABASE=os.environ.get("CERT_DATABASE", ROOT / "data" / "demo.sqlite3"),
        CERTIFICATE_SERIAL_FACTORY=new_serial,
    )
    if config is not None:
        app.config.update(config)

    initialize(app.config["DATABASE"])
    app.teardown_appcontext(close_db)
    app.register_blueprint(api)

    @app.get("/")
    def index():
        return send_from_directory(frontend, "index.html")

    @app.errorhandler(404)
    def not_found(error):
        if request.path.startswith("/api/"):
            return error_response("not_found", "Resource not found.", 404)
        return error

    @app.errorhandler(500)
    def internal_error(error):
        if request.path.startswith("/api/"):
            return error_response("internal_error", "The request could not be completed.", 500)
        return error

    return app
