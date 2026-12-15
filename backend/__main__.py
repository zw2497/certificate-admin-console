import os

from .app import create_app


if __name__ == "__main__":
    create_app().run(
        host="127.0.0.1",
        port=int(os.environ.get("CERT_PORT", "5000")),
        threaded=True,
        debug=False,
        use_reloader=False,
    )
