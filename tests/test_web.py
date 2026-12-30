import json
import os
import subprocess
import sys
import threading
import time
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
        stdout = b'bruit\n{"A": "https://a.com/i.jpg", "B": "http://b.com/i.jpg"}\n'
    # Lot 19-4 : browse lancé par browse_appel (fichier provisoire).
    monkeypatch.setattr(images.browse_appel, "lancer",
                        lambda *a, **k: appels.append(a) or R)
    images.main([json.dumps([{"nom": n, "url_fiche": ""} for n in "ABC"])])
    assert len(appels) == 1
    assert capsys.readouterr().out == "A → https://a.com/i.jpg\nB → (aucune)\nC → (aucune)\n"
    monkeypatch.setattr(images.browse_appel, "lancer", lambda *a, **k: 1 / 0)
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


# ── lot 14b : chaîne de moteurs ──────────────────────────────────────────────
NEUF = ["nws", "tavily", "exa", "brave", "you", "parallel", "oxylabs",
        "searxng", "jina"]
HOSTS = {"nws": "nws.test", "tavily": "api.tavily.com", "exa": "api.exa.ai",
         "brave": "api.search.brave.com", "you": "ydc-index.io",
         "parallel": "api.parallel.ai", "oxylabs": "webapi.oxylabs.io",
         "searxng": "searx.test", "jina": "s.jina.ai"}
REPONSES = {  # forme documentée par moteur (champ natif) → 1 résultat
    "nws": {"sources": [source("https://a.fr/1", "T1", "s1")]},
    "tavily": {"results": [source("https://a.fr/1", "T1", "s1")]},
    "exa": {"results": [{"url": "https://a.fr/1", "title": "T1", "text": "s1"}]},
    "brave": {"web": {"results": [
        {"url": "https://a.fr/1", "title": "T1", "description": "s1"}]}},
    "you": {"results": {"web": [
        {"url": "https://a.fr/1", "title": "T1", "description": "s1"}]}},
    "parallel": {"results": [
        {"url": "https://a.fr/1", "title": "T1", "excerpts": ["s1"]}]},
    "oxylabs": {"results": [
        {"url": "https://a.fr/1", "title": "T1", "outline": ["s1"]}]},
    "searxng": {"results": [source("https://a.fr/1", "T1", "s1")]},
    "jina": {"data": [{"url": "https://a.fr/1", "title": "T1", "content": "s1"}]},
}


def liste_moteurs(*actifs, urls=None):
    urls = urls or {}
    return [{"nom": n, "actif": n in actifs, "url": urls.get(n, "")}
            for n in NEUF]


def env_moteurs(monkeypatch, liste, cles=None, etat=None, cache=None):
    monkeypatch.setenv("MAREXGEN_MOTEURS", json.dumps(liste))
    for nom, cle in (cles or {"nws": "k-nws-1234" if any(
            m["nom"] == "nws" and m["actif"] for m in liste) else ""}).items():
        if cle:
            nom_var = "MAREXGEN_NWS_CLE" if nom == "nws" else \
                f"MAREXGEN_CLE_{nom.upper()}"
            monkeypatch.setenv(nom_var, cle)
    if etat is not None:
        monkeypatch.setenv("MAREXGEN_MOTEURS_ETAT", str(etat))
    if cache is not None:
        monkeypatch.setenv("MAREXGEN_CACHE", str(cache))
    else:
        monkeypatch.delenv("MAREXGEN_CACHE", raising=False)


def cap_appeler(monkeypatch, comportement):
    """comportement(nom) → réponse | Exception ; renvoie la liste des noms."""
    appels = []

    def faux(nom, entree, question, n, fraicheur, relance, delai, essais):
        appels.append(nom)
        suite = comportement(nom)
        if isinstance(suite, Exception):
            raise suite
        return suite
    monkeypatch.setattr("web._appeler", faux)
    return appels


def http(code):
    import urllib.error as _ue
    return _ue.HTTPError("https://x.test/", code, "err", None, None)


def test_chaine_ordre_arret_premier_resultat(monkeypatch):
    import web
    env_moteurs(monkeypatch, liste_moteurs("nws", "tavily", "exa"),
                cles={"nws": "k1", "tavily": "k2", "exa": "k3"})
    appels = cap_appeler(monkeypatch,
                         lambda nom: REPONSES[nom] if nom == "tavily" else [])
    assert web.main(["chercher", "question"]) == 0
    # ordre respecté, arrêt au premier résultat : exa jamais appelé.
    assert appels == ["nws", "tavily"]


def test_un_seul_appel_paye_par_question_deux(monkeypatch, capsys):
    import web
    env_moteurs(monkeypatch, liste_moteurs("nws", "tavily", "exa"),
                cles={"nws": "k1", "tavily": "k2", "exa": "k3"})
    appels = cap_appeler(monkeypatch, lambda nom: REPONSES["nws"])
    assert web.main(["chercher", "fr", "en"]) == 0
    # 2 questions = 2 recherches payées au plus (ici 1 chacune, au 1er moteur).
    assert appels == ["nws", "nws"]
    assert capsys.readouterr().out.count("résultat(s)") == 1


def test_passage_au_suivant_chaque_cas(monkeypatch):
    import web
    cas = [OSError("coupure"), http(401), http(402), http(403), http(429),
           http(503), http(500)]
    for cas_unique in cas:
        monkeypatch.delenv("MAREXGEN_MOTEURS_ETAT", raising=False)
        env_moteurs(monkeypatch, liste_moteurs("nws", "tavily"),
                    cles={"nws": "k1", "tavily": "k2"})
        appels = cap_appeler(
            monkeypatch,
            lambda nom, c=cas_unique: (_ for _ in ()).throw(c)
            if nom == "nws" else REPONSES["tavily"])
        assert web.main(["chercher", "q"]) == 0, cas_unique
        assert appels == ["nws", "tavily"], cas_unique


def test_zero_resultat_passe_au_suivant(monkeypatch):
    import web
    env_moteurs(monkeypatch, liste_moteurs("nws", "tavily"),
                cles={"nws": "k1", "tavily": "k2"})
    appels = cap_appeler(monkeypatch,
                         lambda nom: REPONSES["nws"] if nom == "tavily" else [])
    assert web.main(["chercher", "q"]) == 0
    assert appels == ["nws", "tavily"]


def test_mise_de_cote_401_et_429(tmp_path, monkeypatch):
    import web
    etat = tmp_path / "moteurs-etat.json"
    env_moteurs(monkeypatch, liste_moteurs("nws", "tavily"),
                cles={"nws": "k1", "tavily": "k2"}, etat=etat)
    appels = cap_appeler(monkeypatch, lambda nom: http(401) if nom == "nws"
                         else REPONSES["tavily"])
    assert web.main(["chercher", "q"]) == 0
    assert json.loads(etat.read_text("utf-8"))["nws"]["cause"] == "refus"
    # relance du processus : nws reste mis de côté, seul tavily tourne.
    appels.clear()
    assert web.main(["chercher", "q"]) == 0
    assert appels == ["tavily"]
    # 429 : 10 minutes puis repassé.
    env_moteurs(monkeypatch, liste_moteurs("nws", "tavily"),
                cles={"nws": "k1", "tavily": "k2"}, etat=etat)
    etat.write_text(json.dumps({"nws": {"cause": "limite",
                                        "fin": time.time() + 600}}), "utf-8")
    appels = cap_appeler(monkeypatch, lambda nom: http(429) if nom == "nws"
                         else REPONSES["tavily"])
    assert web.main(["chercher", "q"]) == 0
    assert appels == ["tavily"]
    entree = json.loads(etat.read_text("utf-8"))["nws"]
    assert entree["cause"] == "limite" and entree["fin"] > time.time() + 500
    etat.write_text(json.dumps({"nws": {"cause": "limite",
                                        "fin": time.time() - 1}}), "utf-8")
    appels = cap_appeler(monkeypatch, lambda nom: REPONSES["nws"])
    assert web.main(["chercher", "q"]) == 0
    assert appels == ["nws"]


def test_budget_total_40_secondes(monkeypatch):
    import web
    env_moteurs(monkeypatch, liste_moteurs("nws", "tavily", "exa"),
                cles={"nws": "k1", "tavily": "k2", "exa": "k3"})
    ancien = web.BUDGET
    web.BUDGET = 0.2
    try:
        appels = []

        def lent(nom, *a, **k):
            appels.append(nom)
            time.sleep(0.25)
            return []
        monkeypatch.setattr("web._appeler", lent)
        assert web.main(["chercher", "q"]) == 2
        # le délai total coupe la chaîne : exa jamais appelé.
        assert appels == ["nws"]
    finally:
        web.BUDGET = ancien


def test_redirection_autre_domaine_refusee():
    srv_b, vus_b = serveur({"/search": (200, UNE)})
    class R(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location",
                             f"http://localhost:{srv_b.server_port}/search")
            self.end_headers()
        def log_message(self, *a):
            pass
    srv_a = HTTPServer(("127.0.0.1", 0), R)
    threading.Thread(target=srv_a.serve_forever, daemon=True).start()
    try:
        env = dict(os.environ, MAREXGEN_NWS_CLE="cle-secrete-1234",
                   MAREXGEN_NWS_URL=f"http://127.0.0.1:{srv_a.server_port}",
                   MAREXGEN_MOTEURS=json.dumps(liste_moteurs("nws")),
                   MAREXGEN_MOTEURS_ETAT="")
        env.pop("MAREXGEN_CACHE", None)
        r = subprocess.run([sys.executable, os.path.join(RACINE, "src", "web.py"),
                            "chercher", "q"], capture_output=True, text=True,
                           env=env, timeout=30)
        assert r.returncode == 2 and "redirection" in r.stdout
        assert "cle-secrete" not in r.stdout + r.stderr
        assert vus_b == []          # jamais suivie vers l'autre domaine
    finally:
        srv_a.shutdown()
        srv_b.shutdown()


def test_format_identique_neuf_moteurs(monkeypatch, capsys):
    import web
    for nom in NEUF:
        env_moteurs(monkeypatch, liste_moteurs(nom, urls={"searxng": "http://searx.test"}),
                    cles={nom: "k-secret-9999"})
        reponses = {nom: REPONSES[nom]}
        if nom == "nws":
            monkeypatch.setattr("web._requete",
                                lambda *a, **k: reponses["nws"])
        else:
            monkeypatch.setattr("web._effectuer",
                                lambda *a, n=nom, **k: reponses[n])
        assert web.main(["chercher", "question"]) == 0, nom
        sortie = capsys.readouterr().out
        assert "[1] T1 — a.fr" in sortie, nom
        assert "    s1" in sortie, nom
        assert "    https://a.fr/1" in sortie, nom
        assert sortie.splitlines()[-1] == "1 résultat(s)", nom
        assert "k-secret-9999" not in sortie, nom
        assert nom not in sortie.lower().replace("nws", ""), nom


def test_fraicheur_par_moteur(monkeypatch):
    import web
    captures = {}
    for nom in NEUF:
        env_moteurs(monkeypatch, liste_moteurs(nom, urls={"searxng": "http://searx.test"}),
                    cles={nom: "k1"})
        if nom == "nws":
            def cap_nws(chemin, *a, **k):
                captures[nom] = chemin
                return REPONSES["nws"]
            monkeypatch.setattr("web._requete", cap_nws)
        else:
            def cap(url, entetes, corps, delai, essais, n=nom):
                captures[n] = (url, corps)
                return REPONSES[n]
            monkeypatch.setattr("web._effectuer", cap)
        assert web.main(["chercher", "dernières nouvelles"]) == 0, nom
    assert "time_range=month" in captures["nws"]
    assert captures["tavily"][1]["time_range"] == "month"
    assert "startPublishedDate" in captures["exa"][1]
    assert "freshness=pm" in captures["brave"][0]
    assert captures["you"][1]["freshness"] == "month"
    assert "time_range=month" in captures["searxng"][0]
    for sans in ("parallel", "oxylabs", "jina"):
        url, corps = captures[sans]
        texte = url + json.dumps(corps or {})
        assert "month" not in texte and "freshness" not in texte and \
            "PublishedDate" not in texte, sans


def test_relance_unique_premier_moteur(monkeypatch):
    import web
    env_moteurs(monkeypatch, liste_moteurs("nws", "tavily"),
                cles={"nws": "k1", "tavily": "k2"})
    appels = cap_appeler(monkeypatch, lambda nom: [])
    assert web.main(["chercher", "Dernières nouvelles sur l'imprimante"]) == 0
    # nws, tavily (0 partout), puis UNE relance sur le premier moteur.
    assert appels == ["nws", "tavily", "nws"]


def test_secours_uniquement_si_tous_echouent(monkeypatch, capsys):
    import web
    env_moteurs(monkeypatch, liste_moteurs("nws", "tavily"),
                cles={"nws": "k1", "tavily": "k2"})
    appels = cap_appeler(monkeypatch, lambda nom: http(503) if nom == "nws"
                         else REPONSES["tavily"])
    assert web.main(["chercher", "prix canon"]) == 0
    # tavily a répondu : pas de secours « réponse gardée ».
    assert "réponse gardée" not in capsys.readouterr().out
    assert appels == ["nws", "tavily"]


def test_tester_une_seule_implémentation_ignore_cache(tmp_path, monkeypatch,
                                                      capsys):
    import web
    cache = tmp_path / "cache"
    env_moteurs(monkeypatch, liste_moteurs(), cles={"tavily": "k-tvly-1"},
                cache=cache)
    # moteur DÉSACTIVÉ : le tester fonctionne quand même.
    captures = []
    monkeypatch.setattr("web._effectuer",
                        lambda *a, **k: captures.append(a) or
                        REPONSES["tavily"])
    assert web.main(["tester", "tavily"]) == 0
    assert len(captures) == 1
    statut = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert statut == {"statut": "ok", "message": "1 résultat(s)"}
    assert not list(cache.glob("web-*"))          # ignore le cache
    # clé refusée / injoignable : classification documentée.
    monkeypatch.setattr("web._effectuer",
                        lambda *a, **k: (_ for _ in ()).throw(http(401)))
    assert web.main(["tester", "tavily"]) == 0
    assert json.loads(capsys.readouterr().out.strip().splitlines()[-1])[
        "statut"] == "cle-refusee"
    monkeypatch.setattr("web._effectuer",
                        lambda *a, **k: (_ for _ in ()).throw(http(402)))
    assert web.main(["tester", "tavily"]) == 0
    assert json.loads(capsys.readouterr().out.strip().splitlines()[-1])[
        "statut"] == "credits"
    monkeypatch.setattr("web._effectuer",
                        lambda *a, **k: (_ for _ in ()).throw(OSError("x")))
    assert web.main(["tester", "tavily"]) == 0
    assert json.loads(capsys.readouterr().out.strip().splitlines()[-1])[
        "statut"] == "injoignable"


def test_trop_de_resultats_coupes_a_n(monkeypatch, capsys):
    import web
    env_moteurs(monkeypatch, liste_moteurs("searxng", urls={"searxng": "http://searx.test"}))
    monkeypatch.setattr("web._effectuer", lambda *a, **k: {"results": [
        {"url": f"https://s{i}.fr/", "title": f"T{i}"} for i in range(30)]})
    assert web.main(["chercher", "canon"]) == 0
    assert capsys.readouterr().out.endswith("5 résultat(s)\n")


def test_zero_puis_panne_reste_zero_resultat(monkeypatch, capsys):
    import web
    env_moteurs(monkeypatch, liste_moteurs("nws", "tavily"),
                cles={"nws": "k1", "tavily": "k2"})
    appels = cap_appeler(monkeypatch, lambda nom: [] if nom == "nws" else http(500))
    assert web.main(["chercher", "Dernières nouvelles canon"]) == 0
    assert appels == ["nws", "tavily", "nws"]       # relance sur celui qui répond
    assert capsys.readouterr().out.endswith("0 résultat(s)\n")


def test_secours_malgre_un_moteur_mis_de_cote(tmp_path, monkeypatch, capsys):
    import web
    monkeypatch.setenv("MAREXGEN_CACHE", str(tmp_path))
    monkeypatch.setenv("MAREXGEN_MOTEURS_ETAT", str(tmp_path / "etat.json"))
    env_moteurs(monkeypatch, liste_moteurs("nws", "tavily"),
                cles={"nws": "k1", "tavily": "k2"})
    monkeypatch.setenv("MAREXGEN_CACHE", str(tmp_path))
    monkeypatch.setenv("MAREXGEN_MOTEURS_ETAT", str(tmp_path / "etat.json"))
    web._ecrire_cache("chercher", "prix canon", 5, web._normaliser_sources(
        [source("https://a.fr/1")]))
    vieillir(tmp_path, 3600)
    cap_appeler(monkeypatch, lambda nom: http(401) if nom == "nws" else http(503))
    for _ in range(2):                              # 401, puis déjà mis de côté
        assert web.main(["chercher", "prix canon"]) == 0
        assert "service indisponible : réponse gardée" in capsys.readouterr().out


def test_formes_documentees_et_refus_clairs(monkeypatch, capsys):
    import web
    monkeypatch.setenv("MAREXGEN_CLE_PARALLEL", "k")
    url, entetes, corps = web._construire("parallel", {}, "q", 5, False, False)
    assert url.endswith("/v1/search") and corps["advanced_settings"] == {"max_results": 5}
    assert entetes["User-Agent"].startswith("MarexGen")
    _u, _e, corps = web._construire("exa", {}, "q", 5, False, False)
    assert corps["contents"] == {"text": {"maxCharacters": 300}}
    assert web._classer(http(429))[0] == "limite"
    assert web._classer(http(400))[0] == "injoignable"
    env_moteurs(monkeypatch, liste_moteurs("searxng", urls={"searxng": "http://searx.test"}))
    monkeypatch.setattr("web._effectuer", lambda *a, **k: (_ for _ in ()).throw(http(403)))
    web.main(["tester", "searxng"])
    assert "format JSON désactivé" in capsys.readouterr().out


def test_redirection_vers_http_ou_autre_domaine_refusee():
    import urllib.request
    import pytest
    import web
    garde = web._GardeDomaine()
    req = urllib.request.Request("https://a.fr/x", headers={"Authorization": "Bearer k"})
    for cible in ("http://a.fr/x", "https://b.fr/x"):
        with pytest.raises(web.urllib.error.HTTPError):
            garde.redirect_request(req, None, 302, "", {}, cible)
    assert garde.redirect_request(req, None, 302, "", {}, "https://a.fr/y")


def test_marquage_parallele_ne_perd_rien(tmp_path, monkeypatch):
    import web
    monkeypatch.setenv("MAREXGEN_MOTEURS_ETAT", str(tmp_path / "etat.json"))
    with web.ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda n: web._marquer_etat(n, "refus", 0), web.MOTEURS_ORIGINE))
    assert set(web._lire_etat()) == set(web.MOTEURS_ORIGINE)


# ═════════════════════════════════════════════════════════════════
#  Lot 14h : filtre de pertinence (route « chercher » seulement)
# ═════════════════════════════════════════════════════════════════
def _src14h(titre="", extrait="", url="https://exemple.fr/"):
    return {"titre": titre, "domaine": "exemple.fr", "extrait": extrait, "url": url}


def test_l14h_mots_utiles_et_mots_vides():
    import web
    # MOTS_VIDES_RELANCE n'est pas modifié par le nouveau filtre.
    assert "prix" not in web.MOTS_VIDES_RELANCE
    assert "meilleur" in web.MOTS_VIDES_FILTRE and "how" in web.MOTS_VIDES_FILTRE
    mots = web._mots_utiles("Quel est le prix de l'imprimante Canon C3530 en 2026 ?")
    assert "imprimante" in mots and "canon" in mots and "c3530" in mots
    for absent in ("quel", "est", "le", "prix", "de", "en", "2026"):
        assert absent not in mots, absent
    assert web._mots_utiles("how what best price") == []
    # 3 lettres au moins ou contenant un chiffre
    assert web._mots_utiles("4k tv") == ["4k"]
    assert web._mots_utiles("de la") == []
    # Référence sans lettre gardée ; petit nombre écarté (il est partout).
    assert web._mots_utiles("toner C 3530") == ["toner", "3530"]
    assert web._mots_utiles("top 5 imprimantes") == ["imprimantes"]
    # A4 = mot entier, pas un bout de « Canada 45 ».
    assert web._mot_dans_champ("a4", "papier a4 blanc")
    assert not web._mot_dans_champ("a4", "canada 45")


def test_l14h_filtre_pertinence_regles():
    import web
    sources = [
        _src14h(titre="Recette de cuisine"),
        _src14h(titre="iR-ADV C3530i — fiche"),
        _src14h(titre="Imprimantes laser Canon"),
        _src14h(extrait="Un écran 24 pouces"),
        _src14h(titre="Les arts du spectacle"),
        _src14h(url="https://exemple.fr/pages/partir"),
    ]
    # hors-sujet écarté, référence C3530 reconnue (avec espaces/tirets)
    garde = web._filtrer_pertinents(sources[:2], "imprimante canon c3530")
    assert [s["titre"] for s in garde] == ["iR-ADV C3530i — fiche"]
    # C 3530 reconnu aussi
    assert web._filtrer_pertinents(
        [_src14h(titre="Machine C 3530 réseau"), _src14h(titre="Cuisine")],
        "référence c3530")[0]["titre"] == "Machine C 3530 réseau"
    # accents et pluriel : écran/écrans (mot >= 6 → 5 premières lettres)
    garde = web._filtrer_pertinents([sources[3], sources[0]], "écrans")
    assert garde == [sources[3]]
    garde = web._filtrer_pertinents(sources[2:4], "imprimante")
    assert len(garde) == 1 and garde[0]["titre"] == "Imprimantes laser Canon"
    # 3 à 5 lettres : mot entier, s/x final accepté ; « art » ne matche pas « partir »
    garde = web._filtrer_pertinents([sources[4], sources[5]], "art")
    assert len(garde) == 1 and garde[0]["titre"] == "Les arts du spectacle"
    # tout écarté → liste d'origine
    assert web._filtrer_pertinents(sources[:2], "zorglub") == sources[:2]
    # aucun mot utile → liste d'origine
    assert web._filtrer_pertinents(sources[:2], "le prix how what best") == sources[:2]
    # URL contenant le mot utile → gardé
    garde = web._filtrer_pertinents([_src14h(url="https://exemple.fr/canon-c3530")], "c3530")
    assert len(garde) == 1


def test_l14h_filtre_place_avant_coupe_et_cache_et_sans_moteur_suivant(
        tmp_path, monkeypatch, capsys):
    import web
    cache = tmp_path / "cache"
    env_moteurs(monkeypatch, liste_moteurs("nws", "tavily"),
                cles={"nws": "k1", "tavily": "k2"}, cache=cache)
    reponse = {"sources": [
        {"url": "https://a.fr/c3530", "title": "iR-ADV C3530i", "snippet": "imprimante"},
        {"url": "https://b.fr/recette", "title": "Recette de cuisine", "snippet": "gâteau"},
    ]}
    appels = cap_appeler(monkeypatch, lambda nom: reponse)
    assert web.main(["chercher", "imprimante canon c3530"]) == 0
    assert appels == ["nws"]  # un seul moteur, pas de passage au suivant
    sortie = capsys.readouterr().out
    assert "iR-ADV C3530i" in sortie and "Recette de cuisine" not in sortie
    # le cache contient la liste filtrée
    fichiers = list(cache.glob("web-*.json"))
    assert len(fichiers) == 1
    entree = json.loads(fichiers[0].read_text("utf-8"))
    assert [s["titre"] for s in entree["sources"]] == ["iR-ADV C3530i"]
    # la coupe à n s'applique APRÈS le filtre : n=1 garde le pertinent
    web.main(["chercher", "imprimante canon c3530", "-n", "1"])
    assert "iR-ADV C3530i" in capsys.readouterr().out


def test_l14h_filtre_tout_ecarte_garde_origine_et_ne_passe_pas_au_suivant(monkeypatch, capsys):
    import web
    env_moteurs(monkeypatch, liste_moteurs("nws", "tavily"),
                cles={"nws": "k1", "tavily": "k2"})
    reponse = {"sources": [
        {"url": "https://b.fr/recette", "title": "Recette de cuisine", "snippet": "gâteau"},
    ]}
    appels = cap_appeler(monkeypatch, lambda nom: reponse)
    assert web.main(["chercher", "imprimante canon c3530"]) == 0
    assert appels == ["nws"]  # liste d'origine gardée, pas de moteur suivant
    assert "Recette de cuisine" in capsys.readouterr().out


def test_l14h_filtre_apres_relance_simplifiee(monkeypatch, capsys):
    import web
    env_moteurs(monkeypatch, liste_moteurs("nws", "tavily"),
                cles={"nws": "k1", "tavily": "k2"})
    appels = []

    def faux(nom, entree, question, n, fraicheur, relance, delai, essais):
        appels.append((nom, question, relance))
        if not relance:
            return []
        return {"sources": [
            {"url": "https://a.fr/c3530", "title": "iR-ADV C3530i", "snippet": "imprimante"},
            {"url": "https://b.fr/recette", "title": "Recette de cuisine", "snippet": "gâteau"},
        ]}
    monkeypatch.setattr("web._appeler", faux)
    assert web.main(["chercher", "Dernières nouvelles sur l'imprimante Canon C3530"]) == 0
    # relance simplifiée sur le premier moteur avec la question d'origine pour le filtre
    assert appels[-1][2] is True
    sortie = capsys.readouterr().out
    assert "iR-ADV C3530i" in sortie and "Recette de cuisine" not in sortie


def test_l14h_corpus_et_profond_inchanges(monkeypatch):
    import web
    monkeypatch.setenv("MAREXGEN_NWS_CLE", "k")
    monkeypatch.delenv("MAREXGEN_CACHE", raising=False)
    monkeypatch.setenv("MAREXGEN_MOTEURS", "")
    monkeypatch.delenv("MAREXGEN_MOTEURS_ETAT", raising=False)
    monkeypatch.setattr(web, "_requete", lambda *a, **k: {
        "sources": [{"url": "https://ex.fr/doc", "title": "hors-sujet.md",
                     "content": "recette de cuisine"}],
        "answer": "Synthèse hors sujet.",
    })
    sources, synthese, _, _ = web._chercher_une("corpus", "imprimante canon c3530", 5, False)
    assert sources and sources[0]["titre"] == "hors-sujet.md"
    sources, synthese, _, _ = web._chercher_une("profond", "imprimante canon c3530", 5, False)
    assert sources and sources[0]["titre"] == "hors-sujet.md"
