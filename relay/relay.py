#!/usr/bin/env python3
"""RetroStore relay: plain-HTTP front for the RetroArchive catalogue.

Old Symbian phones cannot do today's HTTPS, so this serves, over http://:
  /catalog.txt        the catalogue, fetched from the RetroArchive site
  /get?u=<https url>  a download, but only from allowed hosts/prefixes
Not an open proxy: anything outside ALLOW is refused with 403.
Run:  python3 relay.py [--port 8080] [--site URL]
Needs only the Python 3 standard library.
"""
import argparse
import shutil
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SITE = "https://manojanasuri16.github.io/RetroArchive/"
ALLOW = [
    "https://github.com/manojanasuri16/",
    "https://manojanasuri16.github.io/RetroArchive/media/",   # app icons
]
UA = {"User-Agent": "RetroStore-relay/0.1"}


class H(BaseHTTPRequestHandler):
    server_version = "RetroStoreRelay/0.1"
    protocol_version = "HTTP/1.0"

    def _send(self, code, body=b"", ctype="text/plain"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == "/catalog.txt":
            try:
                with urllib.request.urlopen(urllib.request.Request(self.server.site + "catalog.txt", headers=UA), timeout=20) as r:
                    self._send(200, r.read(), "text/plain; charset=utf-8")
            except Exception as e:
                self._send(502, ("cannot fetch catalogue: %s" % e).encode())
        elif u.path == "/get":
            q = urllib.parse.parse_qs(u.query).get("u", [""])[0]
            if not any(q.startswith(a) for a in ALLOW):
                self._send(403, b"not allowed")
                return
            try:
                with urllib.request.urlopen(urllib.request.Request(q, headers=UA), timeout=30) as r:
                    n = r.headers.get("Content-Length")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/octet-stream")
                    if n:
                        self.send_header("Content-Length", n)
                    self.end_headers()
                    shutil.copyfileobj(r, self.wfile)
            except Exception as e:
                self._send(502, ("download failed: %s" % e).encode())
        elif u.path == "/":
            self._send(200, b"RetroStore relay\n")
        else:
            self._send(404, b"not found")

    def log_message(self, fmt, *a):
        print("%s %s" % (self.address_string(), fmt % a))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--site", default=SITE)
    ap.add_argument("--allow", action="append", help="extra allowed URL prefix (tests)")
    a = ap.parse_args()
    if a.allow:
        ALLOW.extend(a.allow)
    srv = ThreadingHTTPServer(("0.0.0.0", a.port), H)
    srv.site = a.site if a.site.endswith("/") else a.site + "/"
    print("relay on port %d, site %s" % (a.port, srv.site))
    srv.serve_forever()


if __name__ == "__main__":
    main()
