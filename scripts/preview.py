"""Loopback only. Keep the Supabase bearer separate from Cloud Run IAM."""
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import sys
import threading
import time
from provision import cloud, project_id, require, PROD_NUMBER

LOCAL = "127.0.0.1:8080"
lock = threading.Lock()
token = ""
deadline = 0


def identity():
    global token, deadline
    with lock:
        if time.monotonic() >= deadline:
            token = cloud("auth", "print-identity-token")
            deadline = time.monotonic() + 1800
        return token


class Preview(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def forward(self):
        if (self.headers.get("Host") != LOCAL or self.headers.get("Origin", "http://"+LOCAL) != "http://"+LOCAL
                or self.headers.get("Transfer-Encoding") or not self.path.startswith("/")
                or self.path.startswith("//") or self.path.startswith("/api/internal")):
            return self.send_error(403)
        conn = http.client.HTTPSConnection(self.server.target, timeout=300)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 <= length <= 25*1024*1024:
                return self.send_error(413)
            headers = {key: self.headers[key] for key in ("Content-Type", "Authorization", "X-Humanis-Confirm")
                       if key in self.headers}
            headers["X-Serverless-Authorization"] = "Bearer "+identity()
            conn.request(self.command, self.path, self.rfile.read(length), headers)
            reply = conn.getresponse()
            self.send_response(reply.status)
            for name in ("Content-Type", "Cache-Control", "X-Content-Type-Options", "Referrer-Policy", "X-Frame-Options"):
                if reply.getheader(name):
                    self.send_header(name, reply.getheader(name))
            self.end_headers()
            self.wfile.write(reply.read())
        except Exception:
            self.send_error(502)
        finally:
            conn.close()

    do_GET = do_POST = do_DELETE = forward


if __name__ == "__main__":
    project = project_id(sys.argv[1])
    number = cloud("projects", "describe", project, "--format=value(projectNumber)")
    require(number.isdigit() and number != PROD_NUMBER and
            cloud("projects", "describe", project, "--format=value(labels.humanis)") == "staging", "Isolation")
    server = ThreadingHTTPServer(("127.0.0.1", 8080), Preview)
    server.target = f"humanis-staging-{number}.europe-west1.run.app"
    print("http://"+LOCAL)
    server.serve_forever()
