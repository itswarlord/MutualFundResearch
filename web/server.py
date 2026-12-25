"""
server.py - Lightweight zero-dependency HTTP server for Indian Mutual Fund Research platform.
Serves static frontend assets from web/ and provides direct file downloads from data/.
"""

import argparse
import http.server
import socketserver
import os
import re
import urllib.parse
import mimetypes

HOST = "127.0.0.1"
PORT = 8000
WEB_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.realpath(os.path.join(os.path.dirname(WEB_DIR), "data"))
SAFE_SLUG_RE = re.compile(r"^[a-z0-9_]+$")

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("application/json", ".json")
mimetypes.add_type("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx")


def resolve_safe_data_file(filename: str) -> str:
    """Resolves a filename strictly inside DATA_DIR, raising ValueError on path traversal."""
    if not filename or "/" in filename or "\\" in filename or ".." in filename:
        raise ValueError("Invalid filename")
    candidate = os.path.realpath(os.path.join(DATA_DIR, filename))
    if os.path.commonpath([DATA_DIR, candidate]) != DATA_DIR:
        raise ValueError("Path escapes data directory")
    return candidate


class MutualFundAppHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=WEB_DIR, **kwargs)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        # 1. Download Master Excel (.xlsx)
        if path == "/download/excel":
            excel_path = resolve_safe_data_file("Indian_Equity_Mutual_Funds_Master.xlsx")
            if os.path.isfile(excel_path):
                self.send_file(
                    excel_path,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    "Indian_Equity_Mutual_Funds_Master.xlsx"
                )
            else:
                self.send_error(404, "Master Excel workbook not found.")
            return

        # 2. Download Master CSV
        if path == "/download/csv/master":
            csv_path = resolve_safe_data_file("all_equity_summary.csv")
            if os.path.isfile(csv_path):
                self.send_file(csv_path, "text/csv", "all_equity_summary.csv")
            else:
                self.send_error(404, "Master CSV not found.")
            return

        # 3. Download Category CSV (e.g. /download/csv/flexi_cap)
        if path.startswith("/download/csv/"):
            raw_slug = urllib.parse.unquote(path[len("/download/csv/"):]).strip("/")
            if not SAFE_SLUG_RE.fullmatch(raw_slug):
                self.send_error(400, "Invalid category slug.")
                return
            filename = f"{raw_slug}_summary.csv"
            try:
                csv_path = resolve_safe_data_file(filename)
            except ValueError:
                self.send_error(400, "Invalid category path.")
                return
            if os.path.isfile(csv_path):
                self.send_file(csv_path, "text/csv", filename)
            else:
                self.send_error(404, f"Category CSV '{filename}' not found.")
            return

        # 4. Standard Static File Serving
        return super().do_GET()

    def do_HEAD(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if path == "/download/excel" or path == "/download/csv/master" or path.startswith("/download/csv/"):
            return self.do_GET()
        return super().do_HEAD()

    def send_file(self, filepath: str, content_type: str, download_filename: str):
        try:
            safe_name = os.path.basename(download_filename).replace('"', "").replace("\r", "").replace("\n", "")
            with open(filepath, "rb") as f:
                content = f.read()

            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Content-Disposition", f'attachment; filename="{safe_name}"')
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(content)
        except Exception as e:
            self.send_error(500, f"Error streaming file: {e}")

    def end_headers(self):
        # Disable aggressive caching in local development
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        super().end_headers()


class ReusableTCPServer(socketserver.TCPServer):
    allow_reuse_address = True


def start_server(port=PORT, host=HOST):
    with ReusableTCPServer((host, port), MutualFundAppHandler) as httpd:
        print(f"🚀 MF Research Web Server running at: http://{host}:{port}")
        print(f"📁 Serving static files from: {WEB_DIR}")
        print(f"📊 Serving downloads from   : {DATA_DIR}")
        print("Press Ctrl+C to terminate.")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nShutting down server.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Local HTTP server for Indian Mutual Fund Research")
    parser.add_argument("--host", default=HOST, help=f"Bind host (default: {HOST})")
    parser.add_argument("--port", type=int, default=PORT, help=f"Bind port (default: {PORT})")
    cli_args = parser.parse_args()
    start_server(port=cli_args.port, host=cli_args.host)
