"""campaign-rpg-studio FastAPI application.

Routes live in domain routers under ``backend/api``. ``create_app`` stays thin:
build the app, configure CORS, register routers, mount the frontend, and serve
the index page.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from backend.api import register_routers
from backend.frontend_assets import render_index_html
from backend.http_middleware import (
    FrontendCacheHeadersMiddleware,
    PublishApiMutationsMiddleware,
)
from backend.plugin_upload import load_all_plugins
from backend.version import studio_version

_STUDIO_DIR = Path(__file__).resolve().parent.parent
_FRONTEND_DIR = _STUDIO_DIR / "frontend"
_PLAY_GENERIC_DIR = _STUDIO_DIR / "play" / "generic"
# Sibling engine checkout (co-dev); watched only when --reload is passed.
_ENGINE_ROOT = _STUDIO_DIR.parent / "CampAIgn-RPG-Engine"


def _ensure_reference_handlers() -> None:
    from reference_handlers import register_reference_handlers

    register_reference_handlers()


@asynccontextmanager
async def _app_lifespan(_app: FastAPI):
    from backend.concurrency_bridge import register_concurrency_limit_bridge

    _ensure_reference_handlers()
    load_all_plugins()
    register_concurrency_limit_bridge()
    yield


def create_app() -> FastAPI:
    from backend.concurrency_bridge import register_concurrency_limit_bridge

    _ensure_reference_handlers()
    load_all_plugins()
    register_concurrency_limit_bridge()
    app = FastAPI(title="campaign-rpg-studio", version=studio_version(), lifespan=_app_lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://127.0.0.1:8765",
            "http://localhost:8765",
            "http://127.0.0.1:5173",
            "http://localhost:5173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    # Pure ASGI — BaseHTTPMiddleware breaks StreamingResponse / SSE on Ctrl+C.
    app.add_middleware(PublishApiMutationsMiddleware)
    app.add_middleware(FrontendCacheHeadersMiddleware)

    register_routers(app)

    _NO_STORE = {
        "Cache-Control": "no-store, no-cache, must-revalidate",
        "Pragma": "no-cache",
    }

    @app.get("/")
    def index() -> HTMLResponse:
        return HTMLResponse(render_index_html(), headers=dict(_NO_STORE))

    @app.get("/play/generic")
    @app.get("/play/generic/")
    def play_generic_index() -> FileResponse:
        return FileResponse(
            _PLAY_GENERIC_DIR / "index.html",
            headers=dict(_NO_STORE),
        )

    if _FRONTEND_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=_FRONTEND_DIR), name="static")
    if _PLAY_GENERIC_DIR.is_dir():
        app.mount(
            "/play/generic/assets",
            StaticFiles(directory=_PLAY_GENERIC_DIR),
            name="play_generic",
        )

    return app


app = create_app()


def main() -> None:
    import argparse
    import threading
    import webbrowser

    import uvicorn

    from backend.hosting import listen_host, listen_port

    parser = argparse.ArgumentParser(prog="campaign-rpg-studio")
    parser.add_argument(
        "--host",
        default=None,
        help="Bind address (default: CAMPAIGN_STUDIO_HOST or 127.0.0.1). "
        "Use 0.0.0.0 to accept remote player clients.",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="Bind port (default: CAMPAIGN_STUDIO_PORT or 8765).",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not open the default browser on startup",
    )
    parser.add_argument(
        "--reload",
        action="store_true",
        help="Auto-restart when Studio (or a sibling engine checkout) files change",
    )
    args = parser.parse_args()

    host = (args.host or "").strip() or listen_host()
    port = args.port if args.port is not None else listen_port()
    if args.port is not None:
        if port < 1 or port > 65535:
            raise SystemExit(f"Invalid --port {port} (expected 1–65535).")
        # So Settings / health reflect the live bind for this process.
        import os

        os.environ["CAMPAIGN_STUDIO_PORT"] = str(port)
    if args.host is not None and args.host.strip():
        import os

        os.environ["CAMPAIGN_STUDIO_HOST"] = host

    open_url = f"http://127.0.0.1:{port}" if host in {"0.0.0.0", "::"} else f"http://{host}:{port}"

    if not args.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(open_url)).start()

    run_kwargs: dict = {
        "app": "backend.app:app",
        "host": host,
        "port": port,
        # Wake SSE on SIGINT first (see handle_exit below). A short grace period
        # lets streams close cleanly so uvicorn does not force-cancel them.
        "timeout_graceful_shutdown": 2,
    }
    if args.reload:
        reload_dirs = [str(_STUDIO_DIR)]
        if _ENGINE_ROOT.is_dir():
            reload_dirs.append(str(_ENGINE_ROOT))
        run_kwargs.update(
            reload=True,
            reload_dirs=reload_dirs,
            reload_excludes=[".custom_plugins/*"],
        )
        uvicorn.run(**run_kwargs)
        return

    config = uvicorn.Config(**run_kwargs)
    server = uvicorn.Server(config)
    previous_handle_exit = server.handle_exit

    def handle_exit(sig: int | None, frame: object | None) -> None:
        from backend.session_events import begin_sse_shutdown

        begin_sse_shutdown()
        previous_handle_exit(sig, frame)

    server.handle_exit = handle_exit  # type: ignore[method-assign]
    try:
        server.run()
    except KeyboardInterrupt:
        # Windows asyncio re-raises KeyboardInterrupt after a clean SIGINT shutdown.
        pass


if __name__ == "__main__":
    main()
