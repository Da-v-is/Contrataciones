import http.server
import socketserver
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PORT = 8000

class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(BASE_DIR), **kwargs)


if __name__ == "__main__":
    with socketserver.TCPServer(("127.0.0.1", PORT), Handler) as httpd:
        print(f"Dashboard disponible en http://127.0.0.1:{PORT}/dashboard/")
        httpd.serve_forever()
