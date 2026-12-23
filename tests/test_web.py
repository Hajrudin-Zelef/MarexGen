import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def serveur(reponses):
    vus = []

    class H(BaseHTTPRequestHandler):
        def _repondre(self):
            vus.append((self.path, self.headers.get("Authorization")))
            code, corps = reponses.get(self.path.split("?")[0], (404, {}))
            brut = json.dumps(corps).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(brut)
        do_GET = _repondre
        do_POST = _repondre
        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, vus


def lancer(srv, *args):
    env = dict(os.environ, MAREXGEN_NWS_CLE="cle-secrete-1234",
               MAREXGEN_NWS_URL=f"http://127.0.0.1:{srv.server_port}")
    return subprocess.run([sys.executable, os.path.join(RACINE, "src", "web.py"), *args],
                          capture_output=True, text=True, env=env, timeout=30)


def test_chercher_et_rag_deux_formes_et_profond():
    srv, vus = serveur({
        "/search": (200, {"sources": [{"url": "https://exemple.com/a", "title": "Titre A",
                                        "snippet": "Extrait A"}], "count": 1}),
        "/rag/search": (200, {"results": [{"source": "doc.md", "text": "Morceau"}]}),
        "/deepsearch": (200, {"answer": "Synthèse.", "sources": [
            {"url": "https://exemple.com/b", "title": "Titre B", "content": "Contenu"}]}),
    })
    try:
        r = lancer(srv, "chercher", "question")
        assert r.returncode == 0 and "[1] Titre A — exemple.com" in r.stdout
        assert "cle-secrete-1234" not in r.stdout + r.stderr
        assert vus[0][1] == "Bearer cle-secrete-1234"
        r = lancer(srv, "corpus", "question")
        assert "doc.md" in r.stdout
        r = lancer(srv, "profond", "question")
        assert "Synthèse." in r.stdout and "Titre B" in r.stdout
    finally:
        srv.shutdown()


def test_erreurs_sans_cle_ni_trace():
    srv, _vus = serveur({"/search": (401, {})})
    try:
        r = lancer(srv, "chercher", "q")
        assert r.returncode == 2 and "401" in r.stdout
        assert "cle-secrete" not in r.stdout + r.stderr
        assert "Traceback" not in r.stderr
    finally:
        srv.shutdown()
