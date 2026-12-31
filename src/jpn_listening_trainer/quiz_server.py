"""Local HTTP server for quiz/transcription pages.

* ``POST /api/results?page=<path>`` saves a page's results next to it: results for
  ``<dir>/foo.html`` are written to ``<dir>/foo.results/foo_<timestamp>.json``.
* ``POST /api/align`` aligns a transcription against its segment's reading mora by mora.
* ``POST /api/play_counts`` counts the plays that were needed for each kana of a transcription.
"""

import json
import re
import socket
import sys
import threading
import webbrowser
from datetime import datetime
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

class _QuizHTTPServer(ThreadingHTTPServer):
    # HTTPServer enables SO_REUSEADDR, which on Windows lets a second server bind the
    # same port and silently steal requests. Claim the port exclusively instead, so a
    # busy port fails to bind and we fall back to a free one.
    allow_reuse_address = sys.platform != "win32"

    def server_bind(self):
        if sys.platform == "win32":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


RESULTS_ENDPOINT = "/api/results"
ALIGN_ENDPOINT = "/api/align"
PLAY_COUNTS_ENDPOINT = "/api/play_counts"
MAX_BODY_BYTES = 20_000_000  # transcription results include every edit

_TAG_RE = re.compile(r"\[[^\]]*\]")
_align_lock = threading.Lock()  # the Sudachi tokenizer is shared between request threads


def align_reading(reading: str, transcription: str) -> dict:
    """Mora-level alignment of a romaji-typed (kana) transcription against the segment's reading.

    Both sides are already phonetic kana and keep their own script (the alignment treats
    hiragana and katakana as equal); no dictionary lookup is involved. Tags, punctuation and
    spaces are dropped on both sides.
    """
    ref_kana = _TAG_RE.sub("", reading).strip()
    return _align_kana(ref_kana, transcription)


def align_transcription(reference: str, transcription: str) -> dict:
    """Like ``align_reading``, but derives the reading from the reference text with Sudachi.

    Only used for pages generated from dialogs without ``readings``; Sudachi gives a single,
    context-free reading per word, so it is often wrong (e.g. 七時 → ナナジ).
    """
    # Imported lazily so quiz-only use of the server doesn't load the Sudachi dictionary.
    from jpn_listening_trainer.alignment import get_kana

    with _align_lock:
        ref_kana = get_kana(_TAG_RE.sub("", reference).strip())
    return _align_kana(ref_kana, transcription)


def _align_kana(ref_kana: str, transcription: str) -> dict:
    from jpn_listening_trainer.alignment import _alignfilter, align, get_mora

    hyp_kana = transcription
    ref =_alignfilter(get_mora(ref_kana))
    hyp = _alignfilter(get_mora(hyp_kana))
    blocks, mora_error_rate = align(ref, hyp)

    counts = {"equal": 0, "substitute": 0, "delete": 0, "insert": 0}
    alignment = []
    for r, h in blocks:
        op = "insert" if not r else "delete" if not h else "equal" if r == h else "substitute"
        counts[op] += max(len(r), len(h))
        alignment.append({"op": op, "ref": list(r), "hyp": list(h)})
    return {
        "reference_kana": ref_kana,
        "transcription_kana": hyp_kana,
        "reference_morae": len(ref),
        "transcription_morae": len(hyp),
        "counts": counts,
        "errors": counts["substitute"] + counts["delete"] + counts["insert"],
        "mora_error_rate": round(mora_error_rate, 4),
        "alignment": alignment,
    }


class QuizRequestHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, root: Path, **kwargs):
        self.root = root
        super().__init__(*args, directory=str(root), **kwargs)

    def do_POST(self):
        url = urlparse(self.path)
        if url.path == RESULTS_ENDPOINT:
            self._save_results(url)
        elif url.path == ALIGN_ENDPOINT:
            self._align()
        elif url.path == PLAY_COUNTS_ENDPOINT:
            self._count_plays()
        else:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not found"})

    def _read_json_object(self) -> dict | None:
        """Parse the request body as a JSON object, or send a 400 and return None."""
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY_BYTES:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "missing or oversized body"})
            return None
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as e:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"invalid JSON: {e}"})
            return None
        if not isinstance(body, dict):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "expected a JSON object"})
            return None
        return body

    def _align(self):
        body = self._read_json_object()
        if body is None:
            return
        reading, reference = body.get("reading"), body.get("reference")
        transcription = body.get("transcription")
        if not isinstance(transcription, str) or not (isinstance(reading, str) or isinstance(reference, str)):
            self._send_json(HTTPStatus.BAD_REQUEST,
                            {"error": "expected string fields 'reading' (or 'reference') and 'transcription'"})
            return
        try:
            if isinstance(reading, str):
                result = align_reading(reading, transcription)
            else:  # pages generated before dialogs carried readings
                result = align_transcription(reference, transcription)
        except Exception as e:  # report analysis failures to the page instead of dropping the connection
            self.log_error("alignment failed: %r", e)
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"alignment failed: {e}"})
            return
        self._send_json(HTTPStatus.OK, result)

    def _count_plays(self):
        body = self._read_json_object()
        if body is None:
            return
        # Imported lazily for the same reason as in align_transcription
        from jpn_listening_trainer.play_counts import count_plays

        try:
            result = count_plays(
                body["reading"], body["transcription"], body["log"], body["plays"], body.get("mora_timings"),
            )
        except (KeyError, TypeError, ValueError) as e:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"invalid play log: {e!r}"})
            return
        except Exception as e:
            self.log_error("counting plays failed: %r", e)
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"counting plays failed: {e}"})
            return
        self._send_json(HTTPStatus.OK, result)

    def _save_results(self, url):
        page = parse_qs(url.query).get("page", [""])[0]
        html_path = self._resolve_page(page)
        if html_path is None:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"unknown quiz page: {page!r}"})
            return
        result = self._read_json_object()
        if result is None:
            return

        out_path = self._results_path(html_path, result.get("finished_at"))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

        rel = out_path.relative_to(self.root).as_posix()
        self.log_message("saved results to %s", rel)
        self._send_json(HTTPStatus.CREATED, {"saved_to": rel})

    def _resolve_page(self, page: str) -> Path | None:
        """Map the page's URL path to an existing .html file inside the served root."""
        parts = [p for p in unquote(page).split("/") if p]
        if not parts:
            return None
        candidate = self.root.joinpath(*parts).resolve()
        if not candidate.is_relative_to(self.root) or candidate.suffix.lower() != ".html":
            return None
        return candidate if candidate.is_file() else None

    @staticmethod
    def _results_path(html_path: Path, finished_at) -> Path:
        stamp = None
        if isinstance(finished_at, str):
            try:
                stamp = datetime.fromisoformat(finished_at.replace("Z", "+00:00")).astimezone()
            except ValueError:
                pass
        stamp = (stamp or datetime.now().astimezone()).strftime("%Y%m%dT%H%M%S")

        stem = re.sub(r"[^\w.-]", "_", html_path.stem)
        results_dir = html_path.with_name(f"{html_path.stem}.results")
        path = results_dir / f"{stem}_{stamp}.json"
        n = 2
        while path.exists():
            path = results_dir / f"{stem}_{stamp}_{n}.json"
            n += 1
        return path

    def _send_json(self, status: HTTPStatus, body: dict):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def _page_to_open(root: Path, target: Path | None) -> str:
    """URL path of the page to open: an explicit file, else quiz.html, else the only .html file."""
    if target is None:
        if (root / "quiz.html").is_file():
            target = root / "quiz.html"
        else:
            pages = sorted(root.glob("*.html"))
            target = pages[0] if len(pages) == 1 else None
    if target is None:
        return "/"
    return "/" + quote(target.relative_to(root).as_posix())


def serve_quizzes(path: str = ".", port: int = 8000, host: str = "127.0.0.1", open_browser: bool = True):
    """Serve a quiz folder. `path` may be a folder or a specific quiz .html file inside one."""
    resolved = Path(path).resolve()
    if resolved.is_file():
        root, target = resolved.parent, resolved
    elif resolved.is_dir():
        root, target = resolved, None
    else:
        raise SystemExit(f"No such file or directory: {resolved}")

    handler = partial(QuizRequestHandler, root=root)
    try:
        server = _QuizHTTPServer((host, port), handler)
    except OSError:
        # Port taken (e.g. another quiz is already being served): let the OS pick a free one.
        server = _QuizHTTPServer((host, 0), handler)

    with server:
        url = f"http://{host}:{server.server_port}{_page_to_open(root, target)}"
        print(f"Serving {root}")
        print(f"Open: {url} (Ctrl+C to stop)", flush=True)
        if open_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")
