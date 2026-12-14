from __future__ import annotations

import argparse
import threading
import webbrowser

import uvicorn


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="sceneditor",
        description="Local, free, scene-by-scene AI video editor.",
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--reload", action="store_true", help="auto-reload for development")
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser")
    parser.add_argument(
        "--check",
        action="store_true",
        help="check Python packages, GPU and model access, then exit",
    )
    parser.add_argument(
        "--reset-models",
        action="store_true",
        help="delete the downloaded weights so the next render fetches them again",
    )
    args = parser.parse_args(argv)

    if args.reset_models:
        from .model_cache import cached_size_gb, reset

        size = cached_size_gb()
        path, removed = reset()
        if removed:
            print(f"Removed {size} GB of downloaded weights from {path}")
        else:
            print(f"No downloaded weights to remove (looked in {path})")
        if not args.check:
            raise SystemExit(0)

    if args.check:
        from .diagnostics import report

        raise SystemExit(report())

    host = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    url = f"http://{host}:{args.port}"
    print(f"Scene Editor running at {url}")
    print(f"Bind address: {args.host}:{args.port}")
    if args.host in ("0.0.0.0", "::"):
        print("This instance is reachable from other machines; there is no login.")
    if not args.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    uvicorn.run("sceneditor.main:app", host=args.host, port=args.port, reload=args.reload)


if __name__ == "__main__":
    main()
