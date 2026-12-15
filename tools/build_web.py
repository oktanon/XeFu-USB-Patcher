#!/usr/bin/env python3
"""Assemble the static web version (web/ + the shared Python patcher + the launcher) into build/web.

Usage:
    python tools/build_web.py            # writes build/web
    python tools/build_web.py --serve    # also serves it on http://127.0.0.1:8000
"""

from __future__ import annotations

import argparse
import functools
import http.server
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY_MODULES = ("xex_lib.py", "patch_xefu.py", "compat_db.py")


def build(out_dir: Path) -> Path:
    if out_dir.exists():
        shutil.rmtree(out_dir)
    shutil.copytree(ROOT / "web", out_dir, ignore=shutil.ignore_patterns("web_bridge.py", "__pycache__"))
    py_dir = out_dir / "py"
    py_dir.mkdir()
    for name in PY_MODULES:
        shutil.copy2(ROOT / "tools" / name, py_dir / name)
    shutil.copy2(ROOT / "web" / "web_bridge.py", py_dir / "web_bridge.py")
    (out_dir / "assets").mkdir()
    shutil.copy2(ROOT / "assets" / "default.xex", out_dir / "assets" / "default.xex")
    (out_dir / ".nojekyll").write_text("")
    return out_dir


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "web")
    parser.add_argument("--serve", action="store_true", help="Serve the result on 127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-build", action="store_true", help="Serve --out as it is, without rebuilding it")
    args = parser.parse_args()

    out = args.out
    if not args.no_build:
        build(out)
        print(f"Web build written to {out}")
    if args.serve:
        class Handler(http.server.SimpleHTTPRequestHandler):
            # Windows can map .js to text/plain through the registry, which breaks module scripts.
            extensions_map = {
                **http.server.SimpleHTTPRequestHandler.extensions_map,
                ".js": "text/javascript",
                ".py": "text/plain",
            }

        handler = functools.partial(Handler, directory=str(out))
        with http.server.ThreadingHTTPServer(("127.0.0.1", args.port), handler) as httpd:
            print(f"Serving on http://127.0.0.1:{args.port}/ (Ctrl+C to stop)")
            httpd.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
