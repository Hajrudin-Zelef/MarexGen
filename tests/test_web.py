import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "src"))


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


def lancer(srv, *args, **extra):
    env = dict(os.environ, **extra, MAREXGEN_NWS_CLE="cle-secrete-1234",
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


def source(url, titre="T", extrait="s"):
    return {"url": url, "title": titre, "snippet": extrait}


UNE = {"sources": [source("https://exemple.com/a?utm_source=x")]}


def test_cache_deuxieme_appel_sans_reseau_et_frais(tmp_path):
    srv, vus = serveur({"/search": (200, UNE)})
    cache = {"MAREXGEN_CACHE": str(tmp_path)}
    try:
        lancer(srv, "chercher", "question stable", **cache)
        r = lancer(srv, "chercher", "Question  STABLE", **cache)
        assert len(vus) == 1 and r.stdout.startswith("(réponse gardée du ")
        assert r.stdout.splitlines()[-2:] == ["Durée : en cache", "1 résultat(s)"]
        lancer(srv, "chercher", "question stable", "--frais", **cache)
        assert len(vus) == 2
        fichiers = list(tmp_path.glob("web-*.json"))
        assert len(fichiers) == 1 and "cle-secrete" not in fichiers[0].read_text("utf-8")
        lancer(srv, "chercher", "question stable")          # sans MAREXGEN_CACHE
        assert len(vus) == 3
    finally:
        srv.shutdown()


def vieillir(dossier, secondes):
    for f in dossier.glob("web-*.json"):
        entree = json.loads(f.read_text("utf-8"))
        entree["quand"] -= secondes
        f.write_text(json.dumps(entree), "utf-8")


def test_cache_validite_selon_le_sujet(tmp_path):
    srv, vus = serveur({"/search": (200, UNE)})
    cache = {"MAREXGEN_CACHE": str(tmp_path)}
    try:
        for question, limite in (("panne fuser canon", 7 * 86400),
                                 ("Dernières nouvelles d’aujourd’hui", 1800)):
            lancer(srv, "chercher", question, **cache)
            vieillir(tmp_path, limite - 60)
            avant = len(vus)
            lancer(srv, "chercher", question, **cache)
            assert len(vus) == avant
            vieillir(tmp_path, 120)
            lancer(srv, "chercher", question, **cache)
            assert len(vus) == avant + 1
            for f in tmp_path.glob("web-*.json"):
                f.unlink()
    finally:
        srv.shutdown()


def test_cache_ne_garde_ni_vide_ni_warning_ni_erreur(tmp_path):
    for code, corps in ((200, {"sources": []}), (200, dict(UNE, warning="x")), (401, {})):
        srv, _vus = serveur({"/search": (code, corps)})
        try:
            lancer(srv, "chercher", "canon", MAREXGEN_CACHE=str(tmp_path))
            assert not list(tmp_path.glob("web-*"))
        finally:
            srv.shutdown()


def test_cache_abime_ou_inaccessible_ignore(tmp_path):
    srv, vus = serveur({"/search": (200, UNE)})
    try:
        cache = {"MAREXGEN_CACHE": str(tmp_path / "c")}
        lancer(srv, "chercher", "q", **cache)
        for contenu in ("{", '{"quand": 9e9, "sources": [1]}', '{"quand": 1, "sources": 3}'):
            for f in (tmp_path / "c").glob("web-*.json"):
                f.write_text(contenu, "utf-8")
            avant = len(vus)
            r = lancer(srv, "chercher", "q", **cache)
            assert r.returncode == 0 and len(vus) == avant + 1
        (tmp_path / "fichier").write_text("x")
        r = lancer(srv, "chercher", "q", MAREXGEN_CACHE=str(tmp_path / "fichier"))
        assert r.returncode == 0 and "1 résultat(s)" in r.stdout and not r.stderr
    finally:
        srv.shutdown()


def test_secours_date_si_service_en_panne(tmp_path):
    reponses = {"/search": (200, UNE)}
    srv, vus = serveur(reponses)
    cache = {"MAREXGEN_CACHE": str(tmp_path)}
    try:
        lancer(srv, "chercher", "prix canon", **cache)
        vieillir(tmp_path, 3600)
        reponses["/search"] = (503, {})
        r = lancer(srv, "chercher", "prix canon", **cache)
        assert r.returncode == 0 and len(vus) == 3          # 1 + essai + nouvel essai
        assert "service indisponible : réponse gardée du" in r.stdout
        r = lancer(srv, "chercher", "autre", **cache)
        assert r.returncode == 2 and "503" in r.stdout
        reponses["/search"] = (429, {})
        avant = len(vus)
        r = lancer(srv, "chercher", "prix canon", **cache)
        assert r.returncode == 2 and len(vus) == avant + 1  # jamais de nouvel essai
    finally:
        srv.shutdown()


def test_deux_questions_une_seule_liste_et_echec_partiel(monkeypatch, capsys):
    import web
    monkeypatch.setenv("MAREXGEN_NWS_CLE", "k")
    monkeypatch.delenv("MAREXGEN_CACHE", raising=False)
    appels = []

    def faux(chemin, *a, **k):
        appels.append(chemin)
        if "panne" in chemin:
            raise OSError("coupure")
        lettre = "fr" if "q=fr" in chemin else "en"
        return {"sources": [source("https://commun.com/x")]
                + [source(f"https://site.com/{lettre}{i}") for i in range(3)]}
    monkeypatch.setattr(web, "_requete", faux)
    assert web.main(["chercher", "fr", "en"]) == 0
    sortie = capsys.readouterr().out
    assert len(appels) == 2 and sortie.count("https://commun.com/x") == 1
    assert sortie.count("https://site.com/") == 2           # 2 par site, sur la liste finale
    assert sortie.count("résultat(s)") == 1 and sortie.endswith("3 résultat(s)\n")
    assert web.main(["chercher", "fr", "panne"]) == 0
    sortie = capsys.readouterr().out
    assert "(une des deux recherches a échoué)" in sortie and "en cache" not in sortie
    assert web.main(["chercher", "panne", "panne2"]) == 2
    appels.clear()
    web.main(["chercher", "trois", "mots", "libres"])       # guillemets oubliés
    assert len(appels) == 1 and "trois+mots+libres" in appels[0]


def test_limite_par_site_levee_si_un_seul_site():
    import web
    un = web._normaliser_sources([source(f"https://a.com/{i}") for i in range(4)])
    assert len(web._limiter_par_site(un)) == 4
    deux = web._normaliser_sources([source(f"https://www.a.com/{i}") for i in range(4)]
                                   + [source("https://b.com/")])
    assert len(web._limiter_par_site(deux)) == 3


def test_url_propre_ne_casse_pas_les_liens():
    import web
    for avant, apres in (
            ("https://a.com/x?utm_source=g&id=3&gclid=z#p", "https://a.com/x?id=3#p"),
            ("https://a.com/x?utm_source=g", "https://a.com/x"),
            ("https://a.com/x?vide=&q=a%20b&drapeau", "https://a.com/x?vide=&q=a%20b&drapeau")):
        assert web._url_propre(avant) == apres
    assert web._normaliser_sources([source("https://[abime")])[0]["domaine"] == ""


def test_zero_resultat_relance_une_fois_avec_les_mots_importants(monkeypatch, capsys):
    import web
    monkeypatch.setenv("MAREXGEN_NWS_CLE", "k")
    monkeypatch.delenv("MAREXGEN_CACHE", raising=False)
    appels = []
    monkeypatch.setattr(web, "_requete",
                        lambda chemin, *a, **k: appels.append(chemin) or {"sources": []})
    assert web.main(["chercher", "Dernières nouvelles sur l'imprimante Canon C3525"]) == 0
    assert len(appels) == 2 and "q=imprimante+Canon+C3525&" in appels[1]
    assert capsys.readouterr().out.endswith("0 résultat(s)\n")


def test_gzip_et_plafond(tmp_path, monkeypatch):
    import gzip
    import io
    import web

    class Reponse(io.BytesIO):
        headers = {"Content-Encoding": "gzip"}
    monkeypatch.setattr(web.urllib.request, "urlopen",
                        lambda *a, **k: Reponse(gzip.compress(b'{"sources": []}')))
    assert web._requete("/search", "k", "http://x", 1) == {"sources": []}
    for i in range(3):
        f = tmp_path / f"web-{str(i) * 64}.json"
        f.write_bytes(b"x" * 10)
        os.utime(f, (1000 + i, 1000 + i))
    (tmp_path / "a_moi.txt").write_text("garder")
    monkeypatch.setattr(web, "PLAFOND_CACHE", 20)
    web._menage(str(tmp_path))
    assert sorted(f.name[4] for f in tmp_path.glob("web-*")) == ["1", "2"]
    assert (tmp_path / "a_moi.txt").exists()


def test_images_une_execution_et_echec(monkeypatch, capsys):
    import images
    appels = []

    class R:
        stdout = 'bruit\n{"A": "https://a.com/i.jpg", "B": "http://b.com/i.jpg"}\n'
    monkeypatch.setattr(images.subprocess, "run", lambda *a, **k: appels.append(a) or R)
    images.main([json.dumps([{"nom": n, "url_fiche": ""} for n in "ABC"])])
    assert len(appels) == 1
    assert capsys.readouterr().out == "A → https://a.com/i.jpg\nB → (aucune)\nC → (aucune)\n"
    monkeypatch.setattr(images.subprocess, "run", lambda *a, **k: 1 / 0)
    images.main([json.dumps([{"nom": "A"}])])
    assert capsys.readouterr().out == "A → (aucune)\n"
    assert images.main(["[]"]) == 0 and images.main([]) == 0


def test_actualite_limitee_au_dernier_mois(monkeypatch, capsys):
    import web
    monkeypatch.setenv("MAREXGEN_NWS_CLE", "k")
    monkeypatch.delenv("MAREXGEN_CACHE", raising=False)
    appels = []
    monkeypatch.setattr(web, "_requete",
                        lambda chemin, *a, **k: appels.append(chemin) or {"sources": []})
    web.main(["chercher", "Windows 11 actualité"])
    assert "time_range=month" in appels[0]
    assert "time_range" not in appels[1]                    # relance élargie si rien
    appels.clear()
    web.main(["chercher", "panne fuser canon"])
    assert "time_range" not in appels[0]
