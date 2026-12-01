"""Server per la prova: serve il sito del repository; i file di dati che mancano li prende dal sito pubblicato."""
import http.server, os, urllib.request
LIVE = "https://zannabianca19.github.io/mtg-Price-tracker"
class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        path = self.path.split("?")[0]
        local = os.path.join(os.getcwd(), path.lstrip("/"))
        if path.startswith("/data/") and not os.path.exists(local):
            try:
                with urllib.request.urlopen(LIVE + path, timeout=60) as r:
                    data = r.read()
                os.makedirs(os.path.dirname(local), exist_ok=True)
                open(local, "wb").write(data)
            except Exception:
                pass
        return super().do_GET()
http.server.ThreadingHTTPServer(("127.0.0.1", 8765), H).serve_forever()
