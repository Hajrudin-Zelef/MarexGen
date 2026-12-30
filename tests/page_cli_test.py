"""CLI page.py : usage, sans service, flux complet sur service factice
pré-démarré, et lancement réel du service (sans navigateur : l'adresse
locale est refusée avant tout lancement de navigateur)."""
import json
import os
import subprocess
import sys

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "src"))
sys.path.insert(0, os.path.join(RACINE, "tests"))

from page_service_test import ServiceEnThread, JETON  # noqa: E402


def lancer(tmp_path, *args):
    env = dict(os.environ, MAREXGEN_APP=str(tmp_path))
    env.pop("MAREXGEN_DATA", None)
    return subprocess.run(
        [sys.executable, os.path.join(RACINE, "src", "page.py"), *args],
        capture_output=True, text=True, env=env, timeout=30)


def test_usage_et_sans_service(tmp_path):
    r = lancer(tmp_path)
    assert r.returncode == 2 and "Usage" in r.stdout
    r = lancer(tmp_path, "nimporte")
    assert r.returncode == 2
    r = lancer(tmp_path, "fermer")
    assert r.returncode == 0 and "déjà fermée" in r.stdout
    r = lancer(tmp_path, "lire")
    assert r.returncode == 1 and "Aucune page ouverte" in r.stdout


def test_flux_complet(tmp_path):
    with ServiceEnThread(tmp_path) as s:
        r = lancer(tmp_path, "ouvrir", "https://exemple.com/")
        assert r.returncode == 0, r.stdout + r.stderr
        assert "[1] lien : Articles" in r.stdout
        assert JETON not in r.stdout + r.stderr
        r = lancer(tmp_path, "remplir", "3", "secret")
        assert r.returncode == 1 and "refusé" in r.stdout
        r = lancer(tmp_path, "remplir", "2", "bonjour le monde")
        assert r.returncode == 0
        assert s.navigateur.remplis == [(2, "bonjour le monde")]
        r = lancer(tmp_path, "liens")
        assert r.returncode == 0 and "Articles" in r.stdout
        # Lot 19-5 : « Envoyer » est arrêté à l'action, valider sans
        # preuve d'accord aussi.
        r = lancer(tmp_path, "cliquer", "5")
        assert r.returncode == 1 and "valider" in r.stdout
        r = lancer(tmp_path, "valider", "Envoyer")
        assert r.returncode == 1
        r = lancer(tmp_path, "fermer")
        assert r.returncode == 0


def test_lancement_reel_service_puis_fermer(tmp_path):
    # Adresse locale : le service démarre (processus réel), refuse,
    # puis « fermer » l'arrête et efface l'état. Aucun navigateur lancé.
    r = lancer(tmp_path, "ouvrir", "http://127.0.0.1:9/")
    assert r.returncode == 1 and "privée" in r.stdout
    etat = tmp_path / "page" / "service.json"
    assert etat.exists()
    donnees = json.loads(etat.read_text(encoding="utf-8"))
    assert donnees["jeton"] not in r.stdout + r.stderr
    r = lancer(tmp_path, "fermer")
    assert r.returncode == 0
    limite = 50
    while etat.exists() and limite:
        limite -= 1
        import time
        time.sleep(0.1)
    assert not etat.exists()
