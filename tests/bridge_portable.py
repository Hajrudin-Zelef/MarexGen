"""Task 2 portable : redirection AppData via env, backend inchangé.

Sans env : défauts CWD historiques. Avec MAREXGEN_DATA : sessions/mémoires/
paramètres/mémoire globale sous la base + agent_chat.COFFRE/FICHIER_MEMOIRE
patchés à l'exécution. MAREXGEN_COFFRE explicite prioritaire sur base.
"""

import os
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "src"))

import agent_chat
from bridge import Pont as PontReel


def _construire(injection=None):
    emis = []
    return PontReel(lambda: None, emis.append, dict(injection or {})), emis


def test_sans_env_defauts_cwd(monkeypatch, tmp_path):
    """Sans env : défauts relatifs historiques, backend non patché."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("MAREXGEN_DATA", raising=False)
    monkeypatch.delenv("MAREXGEN_COFFRE", raising=False)
    coffre_avant = agent_chat.COFFRE
    memoire_avant = agent_chat.FICHIER_MEMOIRE
    try:
        p, _ = _construire()
        assert p.sessions.dossier == os.path.join("data", "sessions")
        assert p.memoires.dossier == os.path.join("data", "memoires")
        assert p.parametres_store.chemin == os.path.join("data", "parametres.json")
        assert p.memoire_globale == memoire_avant
        assert agent_chat.COFFRE == coffre_avant
    finally:
        agent_chat.COFFRE = coffre_avant
        agent_chat.FICHIER_MEMOIRE = memoire_avant


def test_env_vide_ignore(monkeypatch, tmp_path):
    """Chaîne vide = variable absente (pas de dossier '' créé)."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MAREXGEN_DATA", "")
    monkeypatch.setenv("MAREXGEN_COFFRE", "")
    coffre_avant = agent_chat.COFFRE
    memoire_avant = agent_chat.FICHIER_MEMOIRE
    try:
        p, _ = _construire()
        assert p.sessions.dossier == os.path.join("data", "sessions")
        assert agent_chat.COFFRE == coffre_avant
        assert agent_chat.FICHIER_MEMOIRE == memoire_avant
    finally:
        agent_chat.COFFRE = coffre_avant
        agent_chat.FICHIER_MEMOIRE = memoire_avant


def test_env_data_redirige_stores_et_coffre(monkeypatch, tmp_path):
    """Avec MAREXGEN_DATA : tout sous la base, backend patché à l'exécution."""
    base = str(tmp_path / "appdata")
    monkeypatch.setenv("MAREXGEN_DATA", base)
    monkeypatch.delenv("MAREXGEN_COFFRE", raising=False)
    coffre_avant = agent_chat.COFFRE
    memoire_avant = agent_chat.FICHIER_MEMOIRE
    try:
        p, _ = _construire()
        assert p.sessions.dossier == os.path.join(base, "sessions")
        assert p.memoires.dossier == os.path.join(base, "memoires")
        assert p.parametres_store.chemin == os.path.join(base, "parametres.json")
        assert p.memoire_globale == os.path.join(base, "memoire.txt")
        assert agent_chat.COFFRE == os.path.join(base, "coffre.enc")
        assert agent_chat.FICHIER_MEMOIRE == os.path.join(base, "memoire.txt")
        assert os.path.isdir(os.path.join(base, "sessions"))
    finally:
        agent_chat.COFFRE = coffre_avant
        agent_chat.FICHIER_MEMOIRE = memoire_avant


def test_env_coffre_explicite_prioritaire(monkeypatch, tmp_path):
    """MAREXGEN_COFFRE explicite gagne sur la base (stores toujours sous base)."""
    base = str(tmp_path / "appdata")
    coffre = str(tmp_path / "ailleurs" / "mon-coffre.enc")
    monkeypatch.setenv("MAREXGEN_DATA", base)
    monkeypatch.setenv("MAREXGEN_COFFRE", coffre)
    coffre_avant = agent_chat.COFFRE
    memoire_avant = agent_chat.FICHIER_MEMOIRE
    try:
        p, _ = _construire()
        assert p.sessions.dossier == os.path.join(base, "sessions")
        assert agent_chat.COFFRE == coffre
    finally:
        agent_chat.COFFRE = coffre_avant
        agent_chat.FICHIER_MEMOIRE = memoire_avant


def test_injection_prioritaire_sur_env(monkeypatch, tmp_path):
    """Injection explicite (harnais de tests) gagne sur l'env."""
    from bridge_memoires import Memoires
    from bridge_sessions import Sessions
    base = str(tmp_path / "appdata")
    monkeypatch.setenv("MAREXGEN_DATA", base)
    coffre_avant = agent_chat.COFFRE
    memoire_avant = agent_chat.FICHIER_MEMOIRE
    try:
        perso_sessions = Sessions(str(tmp_path / "mes-sessions"))
        perso_memoires = Memoires(str(tmp_path / "mes-memoires"))
        p, _ = _construire({"sessions": perso_sessions, "memoires": perso_memoires})
        assert p.sessions is perso_sessions
        assert p.memoires is perso_memoires
    finally:
        agent_chat.COFFRE = coffre_avant
        agent_chat.FICHIER_MEMOIRE = memoire_avant
