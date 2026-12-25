"""Lot 14k : outil src/media.py (chercher, VLC, MPC)."""

import json
import os
import stat
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import media  # noqa: E402


def executer(args, env=None, timeout=30):
    e = dict(os.environ)
    e["PYTHONIOENCODING"] = "utf-8"
    if env:
        e.update(env)
    return subprocess.run(
        [sys.executable, str(RACINE / "src" / "media.py"), *args],
        capture_output=True, timeout=timeout, env=e)


def json_sortie(r):
    lignes = [l for l in r.stdout.decode("utf-8").splitlines() if l.strip()]
    assert len(lignes) == 1, r.stdout + r.stderr
    return json.loads(lignes[0])


def faux_programme(dossier, nom, journal):
    """Script exécutable qui note ses arguments (JSON) puis sort."""
    chemin = dossier / nom
    chemin.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, sys\n"
        f"with open({str(journal)!r}, 'a', encoding='utf-8') as f:\n"
        "    f.write(json.dumps(sys.argv) + '\\n')\n"
        "sys.exit(0)\n",
        encoding="utf-8")
    chemin.chmod(chemin.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return chemin


def lire_journal(journal):
    fin = time.monotonic() + 3.0
    while time.monotonic() < fin:
        if Path(journal).is_file() and Path(journal).stat().st_size > 0:
            break
        time.sleep(0.02)
    return [json.loads(l) for l in Path(journal).read_text(encoding="utf-8").splitlines()]


# ── recherche ───────────────────────────────────────────────────────────────
def preparer_dossiers_accueil(tmp_path):
    home = tmp_path / "home"
    for nom in ("Videos", "Music", "Downloads", "Desktop"):
        (home / nom).mkdir(parents=True)
    return home


def test_recherche_accents_mots_desordre_et_dossier_oneDrive(tmp_path):
    home = preparer_dossiers_accueil(tmp_path)
    video = home / "Videos" / "Été 2026 — Vacances à la plage.mp4"
    video.write_bytes(b"mp4")
    musique = home / "Music" / "Plage été.mp3"
    musique.write_bytes(b"mp3")
    # OneDrive fourni par l'environnement : ses sous-dossiers sont aussi cherchés.
    one = tmp_path / "OneDrive"
    (one / "Videos").mkdir(parents=True)
    autre = one / "Videos" / "clip vacances été.mp4"
    autre.write_bytes(b"mp4")
    r = executer(["chercher", "vacances ete"], env={"HOME": str(home), "OneDrive": str(one)})
    assert r.returncode == 0, r.stderr
    donnees = json_sortie(r)
    chemins = [x["chemin"] for x in donnees["resultats"]]
    assert str(video.resolve()) in chemins
    assert str(autre.resolve()) in chemins
    # "Plage été" ne contient pas "vacances" : exclu.
    assert str(musique.resolve()) not in chemins
    for x in donnees["resultats"]:
        assert set(("chemin", "nom", "taille", "date")) <= set(x)

    # Mots dans le désordre, sans accent, genre audio uniquement.
    r = executer(["chercher", "ete plage", "--genre", "audio"], env={"HOME": str(home)})
    donnees = json_sortie(r)
    assert [x["nom"] for x in donnees["resultats"]] == ["Plage été.mp3"]
    # genre vidéo : exclut le mp3
    r = executer(["chercher", "ete plage", "--genre", "video"], env={"HOME": str(home)})
    assert [x["nom"] for x in json_sortie(r)["resultats"]] == ["Été 2026 — Vacances à la plage.mp4"]


def test_recherche_limite_20_plus_recents_et_profondeur(tmp_path):
    home = preparer_dossiers_accueil(tmp_path)
    for i in range(25):
        f = home / "Videos" / f"clip {i:02d}.mp4"
        f.write_bytes(b"x")
        t = 1_700_000_000 + i * 60
        os.utime(f, (t, t))
    r = executer(["chercher", "clip"], env={"HOME": str(home)})
    donnees = json_sortie(r)
    assert len(donnees["resultats"]) == 20
    assert donnees["tronque"] is True
    # les plus récents d'abord
    noms = [x["nom"] for x in donnees["resultats"]]
    assert noms[:3] == ["clip 24.mp4", "clip 23.mp4", "clip 22.mp4"]
    assert "clip 00.mp4" not in noms

    # 6 niveaux : profondeur 6 trouvée, profondeur 7 non.
    d6 = home / "Videos" / "a" / "b" / "c" / "d" / "e"
    d6.mkdir(parents=True)
    (d6 / "profond.mp4").write_bytes(b"x")  # 6 composants sous Videos (a,b,c,d,e,fichier)
    d7 = d6 / "f"
    d7.mkdir()
    (d7 / "trop.mp4").write_bytes(b"x")
    r = executer(["chercher", "profond"], env={"HOME": str(home)})
    assert [x["nom"] for x in json_sortie(r)["resultats"]] == ["profond.mp4"]
    r = executer(["chercher", "trop"], env={"HOME": str(home)})
    assert json_sortie(r)["resultats"] == []


def test_recherche_liens_et_dossiers_proteges_non_suivis(tmp_path):
    home = preparer_dossiers_accueil(tmp_path)
    dehors = tmp_path / "dehors"
    dehors.mkdir()
    (dehors / "secretclip.mp4").write_bytes(b"x")
    lien_dossier = home / "Videos" / "raccourci"
    try:
        lien_dossier.symlink_to(dehors, target_is_directory=True)
    except OSError:
        pytest.skip("liens symboliques indisponibles")
    lien_fichier = home / "Videos" / "lienclip.mp4"
    lien_fichier.symlink_to(dehors / "secretclip.mp4")
    (home / "Videos" / "secrets").mkdir()
    (home / "Videos" / "secrets" / "cachéclip.mp4").write_bytes(b"x")
    r = executer(["chercher", "clip"], env={"HOME": str(home)})
    noms = [x["nom"] for x in json_sortie(r)["resultats"]]
    assert noms == []


def test_recherche_limite_de_temps(tmp_path, monkeypatch):
    home = preparer_dossiers_accueil(tmp_path)
    for i in range(5):
        (home / "Videos" / f"lent{i}.mp4").write_bytes(b"x")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(media, "DUREE_MAX_RECHERCHE", 0.0)
    resultats, tronque = media.chercher("lent")
    assert tronque is True
    assert resultats == []


def test_recherche_genre_invalide_et_playlist_exclue(tmp_path):
    home = preparer_dossiers_accueil(tmp_path)
    (home / "Videos" / "playlist.m3u").write_text("#EXTM3U", encoding="utf-8")
    (home / "Videos" / "film.mp4").write_bytes(b"x")
    r = executer(["chercher", "playlist"], env={"HOME": str(home)})
    assert json_sortie(r)["resultats"] == []
    r = executer(["chercher", "film", "--genre", "image"], env={"HOME": str(home)})
    assert r.returncode != 0 and "erreur" in json_sortie(r)


# ── VLC / MPC ───────────────────────────────────────────────────────────────
def test_vlc_arguments_exacts_et_nom_en_tiret(tmp_path):
    home = preparer_dossiers_accueil(tmp_path)
    faux = tmp_path / "bin"
    faux.mkdir()
    journal = tmp_path / "vlc-args.jsonl"
    exe = faux / "vlc"
    faux_programme(faux, "vlc", journal)
    media_file = tmp_path / "videos" / "-clip.mp4"
    media_file.parent.mkdir()
    media_file.write_bytes(b"x")
    app = tmp_path / "app"
    r = executer(["vlc", str(media_file)], env={
        "PATH": str(faux) + os.pathsep + os.environ.get("PATH", ""),
        "MAREXGEN_APP": str(app),
    })
    assert r.returncode == 0, r.stderr
    sortie = json_sortie(r)
    assert sortie.get("ok") is True
    args = lire_journal(journal)[0]
    assert args[0] == str(exe)
    assert "--extraintf=http" in args
    assert "--no-one-instance" in args
    assert "--http-host=127.0.0.1" in args
    ports = [a for a in args if a.startswith("--http-port=")]
    mdp = [a for a in args if a.startswith("--http-password=")]
    assert len(ports) == 1 and ports[0].split("=", 1)[1].isdigit()
    assert len(mdp) == 1 and len(mdp[0].split("=", 1)[1]) >= 12
    # Chemin en adresse file:///, jamais en option ; le nom « -clip » sûr.
    assert args[-1] == media_file.resolve().as_uri()
    assert args[-1].startswith("file:///")
    assert not any(a == str(media_file) for a in args)

    etat = json.loads((app / "media" / "vlc.json").read_text(encoding="utf-8"))
    assert etat["port"] == int(ports[0].split("=", 1)[1])
    assert etat["mot_de_passe"] == mdp[0].split("=", 1)[1]
    # Le mot de passe n'apparaît jamais dans la sortie.
    assert etat["mot_de_passe"] not in r.stdout.decode() + r.stderr.decode()
    # Une liste de lecture ou un protégé sont refusés.
    playlist = tmp_path / "liste.m3u"
    playlist.write_text("#EXTM3U", encoding="utf-8")
    r = executer(["vlc", str(playlist)], env={"PATH": str(faux), "MAREXGEN_APP": str(app)})
    assert r.returncode != 0 and "liste de lecture" in json_sortie(r)["erreur"]
    envf = tmp_path / ".env"
    envf.write_text("SECRET=1", encoding="utf-8")
    r = executer(["vlc", str(envf)], env={"PATH": str(faux), "MAREXGEN_APP": str(app)})
    assert r.returncode != 0 and "protégé" in json_sortie(r)["erreur"]


def test_mpc_arguments_exacts_et_si_absent(tmp_path):
    faux = tmp_path / "bin"
    faux.mkdir()
    journal = tmp_path / "mpc-args.jsonl"
    exe = faux / "mpc-hc64"
    faux_programme(faux, "mpc-hc64", journal)
    video = tmp_path / "videos" / "-film.mkv"
    video.parent.mkdir()
    video.write_bytes(b"x")
    r = executer(["mpc", str(video)], env={
        "PATH": str(faux) + os.pathsep + os.environ.get("PATH", ""),
        "MAREXGEN_APP": str(tmp_path / "app"),
    })
    assert r.returncode == 0, r.stderr
    assert json_sortie(r).get("ok") is True
    args = lire_journal(journal)[0]
    assert args == [str(exe), str(video.resolve())]
    assert not args[1].startswith("-")

    # Ni VLC ni MPC : erreur claire, propose « Ouvrir avec ».
    vide = tmp_path / "vide"
    vide.mkdir()
    env = {"PATH": str(vide), "MAREXGEN_APP": str(tmp_path / "app2")}
    env.pop("ProgramFiles", None)
    env.pop("ProgramFiles(x86)", None)
    r = executer(["mpc", str(video)], env=env)
    assert r.returncode != 0
    assert "Ouvrir avec" in json_sortie(r)["erreur"]


class VlcFactice:
    """Serveur HTTP VLC minimal qui note chaque requête."""

    def __init__(self, mot_de_passe):
        self.mot_de_passe = mot_de_passe
        self.requetes = []
        self.etat_xml = (
            "<root><state>playing</state><time>12</time><length>120</length>"
            "<volume>205</volume><fullscreen>0</fullscreen></root>")
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                import base64
                attendu = "Basic " + base64.b64encode(f":{parent.mot_de_passe}".encode()).decode()
                if self.headers.get("Authorization") != attendu:
                    self.send_response(401)
                    self.end_headers()
                    return
                u = urlsplit(self.path)
                parent.requetes.append((u.path, parse_qs(u.query), dict(self.headers)))
                corps = parent.etat_xml.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/xml")
                self.send_header("Content-Length", str(len(corps)))
                self.end_headers()
                self.wfile.write(corps)

        self.serveur = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.serveur.server_address[1]
        self.fil = threading.Thread(target=self.serveur.serve_forever, daemon=True)
        self.fil.start()

    def fermer(self):
        self.serveur.shutdown()
        self.serveur.server_close()


def preparer_vlc_json(app, port, mot_de_passe, pid):
    dossier = app / "media"
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / "vlc.json").write_text(json.dumps({
        "pid": pid, "port": port, "mot_de_passe": mot_de_passe,
    }), encoding="utf-8")


@pytest.mark.parametrize("args,commande,val", [
    (["vlc-pause"], "pl_forcepause", None),
    (["vlc-lecture"], "pl_forceresume", None),
    (["vlc-stop"], "pl_stop", None),
    (["vlc-plein-ecran"], "fullscreen", None),
    (["vlc-avance", "15"], "seek", "+15"),
    (["vlc-avance", "-10"], "seek", "-10"),
    (["vlc-volume", "42"], "volume", "108"),
])
def test_vlc_commandes_http(tmp_path, args, commande, val):
    mdp = "motdepasse-tres-secret-123"
    serveur = VlcFactice(mdp)
    try:
        app = tmp_path / "app"
        preparer_vlc_json(app, serveur.port, mdp, os.getpid())
        r = executer(args, env={"MAREXGEN_APP": str(app)})
        assert r.returncode == 0, r.stdout + r.stderr
        sortie = json_sortie(r)
        assert sortie.get("ok") is True
        assert mdp not in r.stdout.decode() + r.stderr.decode()
        assert "motdepasse" not in r.stdout.decode() + r.stderr.decode()
        assert len(serveur.requetes) == 1
        chemin, query, _ = serveur.requetes[0]
        assert chemin == "/requests/status.xml"
        assert query.get("command") == [commande]
        if val is not None:
            assert query.get("val") == [val]
    finally:
        serveur.fermer()


def test_vlc_etat_et_ferme_ou_absent(tmp_path):
    mdp = "secret-etat-abcdef"
    serveur = VlcFactice(mdp)
    try:
        app = tmp_path / "app"
        preparer_vlc_json(app, serveur.port, mdp, os.getpid())
        r = executer(["vlc-etat"], env={"MAREXGEN_APP": str(app)})
        assert r.returncode == 0, r.stderr
        sortie = json_sortie(r)
        assert sortie["ouvert"] is True and sortie["etat"] == "playing"
        assert sortie["temps"] == 12 and sortie["duree"] == 120
        assert mdp not in r.stdout.decode() + r.stderr.decode()
    finally:
        serveur.fermer()

    # VLC fermé (pid mort) : on le dit, sans tenter n'importe quel port.
    app2 = tmp_path / "app2"
    preparer_vlc_json(app2, serveur.port, mdp, 999999)
    for args in (["vlc-etat"], ["vlc-pause"], ["vlc-volume", "40"], ["vlc-avance", "5"]):
        r = executer(args, env={"MAREXGEN_APP": str(app2)})
        assert r.returncode != 0
        sortie = json_sortie(r)
        assert "fermé" in sortie["erreur"].lower() or "ouvert" in sortie["erreur"].lower()
        assert mdp not in r.stdout.decode() + r.stderr.decode()

    # Aucun vlc.json : pas ouvert.
    r = executer(["vlc-pause"], env={"MAREXGEN_APP": str(tmp_path / "vide-app")})
    assert r.returncode != 0 and "erreur" in json_sortie(r)

    # VLC introuvable pour « vlc ».
    vide = tmp_path / "bin-vide"
    vide.mkdir()
    video = tmp_path / "a.mp4"
    video.write_bytes(b"x")
    r = executer(["vlc", str(video)], env={"PATH": str(vide), "MAREXGEN_APP": str(tmp_path / "app3")})
    assert r.returncode != 0 and "VLC" in json_sortie(r)["erreur"]


def test_volume_et_avance_invalides(tmp_path):
    for args in (["vlc-volume", "101"], ["vlc-volume", "-1"], ["vlc-avance", "abc"]):
        r = executer(args, env={"MAREXGEN_APP": str(tmp_path / "app")})
        assert r.returncode != 0
        assert "erreur" in json_sortie(r)


def test_volume_vlc_en_pourcentage():
    """VLC compte 256 pour 100 % : 100 ne doit pas donner 39 %."""
    envoyes = []
    ancien = media._cmd_vlc_commande
    media._cmd_vlc_commande = lambda commande, params=None: envoyes.append(params["val"]) or "{}"
    try:
        for v in ("0", "50", "100"):
            media._cmd_vlc_volume(v)
    finally:
        media._cmd_vlc_commande = ancien
    assert envoyes == ["0", "128", "256"]


def test_sortie_recherche_tient_dans_un_morceau():
    r = [{"chemin": "C:\\Users\\" + "x" * 200 + str(i), "nom": "n" * 150, "taille": 1, "date": "d"} for i in range(20)]
    ligne = media._sortie_recherche(r, False)
    lu = json.loads(ligne)
    assert len(ligne) <= 5500 and lu["tronque"] is True
    assert lu["resultats"][0]["chemin"] == r[0]["chemin"]


def test_chercher_nom_commencant_par_un_tiret(tmp_path):
    dossier = tmp_path / "Videos"
    dossier.mkdir()
    (dossier / "-clip.mp4").write_bytes(b"x")
    r = executer(["chercher", "-clip"], env={"HOME": str(tmp_path)})
    assert b"-clip.mp4" in r.stdout


def test_fichier_onedrive_n_est_pas_un_lien(monkeypatch):
    class Entree:
        def __init__(self, tag): self.tag = tag
        def is_symlink(self): return False
        def is_junction(self): return False
        def stat(self, follow_symlinks=False):
            import types
            return types.SimpleNamespace(st_file_attributes=0x400, st_reparse_tag=self.tag)
    monkeypatch.setattr(media, "os", type("os", (), {"name": "nt"}))
    assert media._est_lien(Entree(0x9000601A)) is False      # OneDrive
    assert media._est_lien(Entree(0xA0000003)) is True       # jonction


def test_contenu_interdit_memes_cas_que_go():
    from contenu_interdit import media_interdit
    cas = json.loads((RACINE / "tests" / "contenu_interdit.json").read_text(encoding="utf-8"))
    for nom in cas["refuses"]:
        assert media_interdit(nom), nom
    for nom in cas["acceptes"]:
        assert not media_interdit(nom), nom


def test_contenu_interdit_ni_cherche_ni_ouvert(tmp_path):
    dossier = tmp_path / "Videos"
    dossier.mkdir()
    (dossier / "clip porno.mp4").write_bytes(b"x")
    (dossier / "clip mariage.mp4").write_bytes(b"x")
    env = {"HOME": str(tmp_path), "MAREXGEN_APP": str(tmp_path / "app")}
    assert "interdit" in json_sortie(executer(["chercher", "porno"], env=env))["erreur"]
    noms = [r["nom"] for r in json_sortie(executer(["chercher", "clip"], env=env))["resultats"]]
    assert noms == ["clip mariage.mp4"]
    for outil in ("vlc", "mpc"):
        assert "interdit" in json_sortie(executer([outil, str(dossier / "clip porno.mp4")], env=env))["erreur"]
