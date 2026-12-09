"""Running Quarto and showing rendered HTML in a notebook cell.

The rendered pages load reveal.js from a ``*_files/`` folder next to them, so
they have to be served over HTTP. Jupyter's own ``/files/`` route sandboxes
HTML, which stops those scripts loading. So instead the kernel runs a tiny
static file server in a background thread (it dies with the kernel), and the
iframe reaches it either through jupyter-server-proxy (``/proxy/<port>/``) or
directly on 127.0.0.1.
"""

from __future__ import annotations

import functools
import html
import os
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


@dataclass
class Config:
    # "auto": proxy if jupyter-server-proxy is installed, else direct.
    # "proxy": /proxy/<port>/ via jupyter-server-proxy.
    # "direct": http://127.0.0.1:<port>/ (browser must be on this machine).
    url_mode: str = "auto"
    # Prefix for proxy URLs. JupyterHub users may need e.g. "/user/me/".
    base_url: str = os.environ.get("JUPYTERHUB_SERVICE_PREFIX", "/")
    quarto: str = "quarto"
    preview_height: int = 405  # px; width is 100% of the cell, 16:9 at 720px


config = Config()


class QuartoError(RuntimeError):
    pass


def quarto_render(root: Path, qmd: str, to: str, output: str | None = None, extra: list[str] | None = None) -> float:
    """Render ``root/qmd`` to format ``to``. Returns seconds taken."""
    exe = shutil.which(config.quarto)
    if not exe:
        raise QuartoError("quarto not found on PATH (see https://quarto.org/docs/get-started/)")
    cmd = [exe, "render", qmd, "--to", to]
    if output:
        cmd += ["-o", output]
    cmd += extra or []
    t0 = time.perf_counter()
    proc = subprocess.run(cmd, cwd=root, capture_output=True, text=True)
    if proc.returncode != 0:
        raise QuartoError(f"quarto render failed:\n{proc.stderr.strip() or proc.stdout.strip()}")
    return time.perf_counter() - t0


# --- static file server ----------------------------------------------------------


class _Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *args):  # keep the notebook quiet
        pass


_servers: dict[Path, ThreadingHTTPServer] = {}


def _server_port(root: Path) -> int:
    root = root.resolve()
    srv = _servers.get(root)
    if srv is None:
        handler = functools.partial(_Handler, directory=str(root))
        srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        _servers[root] = srv
    return srv.server_address[1]


def stop_servers() -> None:
    for srv in _servers.values():
        srv.shutdown()
        srv.server_close()
    _servers.clear()


def _has_proxy() -> bool:
    try:
        import jupyter_server_proxy  # noqa: F401
    except ImportError:
        return False
    return True


def url_for(root: Path, rel: str, fragment: str = "") -> str:
    port = _server_port(root)
    mode = config.url_mode
    if mode == "auto":
        mode = "proxy" if _has_proxy() else "direct"
    if mode == "proxy":
        base = config.base_url.rstrip("/") + f"/proxy/{port}/"
    elif mode == "direct":
        base = f"http://127.0.0.1:{port}/"
    else:
        raise ValueError(f"unknown url_mode {config.url_mode!r}")
    url = base + rel + f"?v={time.time_ns()}"  # defeat browser caching
    if fragment:
        url += "#/" + fragment
    return url


# --- notebook display ------------------------------------------------------------------


def iframe_html(url: str, caption: str = "", height: int | None = None) -> str:
    h = height or config.preview_height
    u = html.escape(url, quote=True)
    cap = (
        f'<div style="font:12px sans-serif;color:#666;margin:2px 0 6px">{caption} '
        f'&middot; <a href="{u}" target="_blank">open in new tab</a></div>'
    )
    return (
        f'<div>{cap}<iframe src="{u}" style="width:{h * 16 // 9}px;max-width:100%;'
        f'height:{h}px;border:1px solid #ccc" allowfullscreen></iframe></div>'
    )


class HTMLView:
    """Something Jupyter displays as HTML (returned from show/present)."""

    def __init__(self, html_str: str, text: str):
        self._html = html_str
        self._text = text

    def _repr_html_(self) -> str:
        return self._html

    def __repr__(self) -> str:
        return self._text
