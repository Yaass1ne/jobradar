"""Check the gold posts by hand: `uv run --group extractor python -m evals.review DRAFT [SECOND]`.

Opens a small local page. Each post is pre-filled with the first draft. Fields where the two
drafts disagree must be confirmed one by one, so that errors of one model do not slip through.
"""

import argparse
import json
import webbrowser
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from pydantic import ValidationError

from evals.metrics import FIELDS, field_items
from evals.run import GOLD_LABELS, read_requirements
from evals.split import POSTS_FILE
from extractor.schema import JobRequirements

PAGE = Path(__file__).with_name("review.html")


def disagreements(first: dict, second: dict | None) -> list[str]:
    if second is None:
        return []
    return [field for field in FIELDS if field_items(first, field) != field_items(second, field)]


def build_items(posts: list[dict], first: dict, second: dict, labels: dict) -> list[dict]:
    return [
        {
            "post": post,
            "draft": first[key],
            "second": second.get(key),
            "disagreements": disagreements(first[key], second.get(key)),
            "label": labels.get(key),
        }
        for post in posts
        if (key := post["posting_key"]) in first
    ]


def save_label(path: Path, key: str, requirements: dict) -> None:
    """Validate, then rewrite the file so that each post appears once, in its latest version."""
    checked = JobRequirements.model_validate(requirements).model_dump()
    records = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            records[record["posting_key"]] = record
    reviewed_at = datetime.now(UTC).isoformat(timespec="seconds")
    records[key] = {"posting_key": key, "requirements": checked, "reviewed_at": reviewed_at}
    partial = path.with_suffix(".partial")
    with partial.open("w", encoding="utf-8", newline="\n") as file:
        file.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in records.values())
    partial.replace(path)


def make_handler(first: dict, second: dict, posts: list[dict], labels_file: Path):
    known = {post["posting_key"] for post in posts}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/":
                self.reply(200, "text/html; charset=utf-8", PAGE.read_bytes())
            elif self.path == "/items":
                labels = read_requirements(labels_file) if labels_file.exists() else {}
                items = build_items(posts, first, second, labels)
                self.reply(200, "application/json", json.dumps(items).encode())
            else:
                self.reply(404, "text/plain", b"not found")

        def do_POST(self):
            # Requiring JSON stops other websites open in the browser from posting here.
            if self.path != "/save" or self.headers.get("Content-Type") != "application/json":
                return self.reply(404, "text/plain", b"not found")
            try:
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if body["posting_key"] not in known:
                    raise ValueError("unknown post")
                save_label(labels_file, body["posting_key"], body["requirements"])
            except ValidationError as error:
                details = "; ".join(f"{e['loc'][0]}: {e['msg']}" for e in error.errors())
                return self.reply(400, "text/plain", details.encode())
            except (ValueError, KeyError, TypeError) as error:
                return self.reply(400, "text/plain", str(error).encode())
            self.reply(200, "text/plain", b"saved")

        def reply(self, status, content_type, body):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(prog="evals.review")
    parser.add_argument("draft", type=Path, help="extraction file used to pre-fill the form")
    parser.add_argument("second", type=Path, nargs="?", help="another model's extraction file")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    posts = [json.loads(line) for line in POSTS_FILE.read_text(encoding="utf-8").splitlines()]
    first = read_requirements(args.draft)
    second = read_requirements(args.second) if args.second else {}
    server = HTTPServer(("127.0.0.1", args.port), make_handler(first, second, posts, GOLD_LABELS))
    url = f"http://127.0.0.1:{args.port}/"
    print(f"review page: {url} (Ctrl+C to stop, answers are saved in {GOLD_LABELS})", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
