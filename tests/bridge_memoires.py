"""Tests du store de mémoires par session (``src/bridge_memoires.py``).

Un fichier texte par session : ``<dossier>/<id>.txt``. Isolation stricte :
la session B ne voit jamais les souvenirs de la session A.
"""

import os
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "src"))

from bridge_memoires import Memoires  # noqa: E402


def store(tmp_path):
    return Memoires(str(tmp_path / "memoires"))


def test_creer_fichier_vierge_et_lire_vide(tmp_path):
    m = store(tmp_path)
    m.creer("sess_a")

    assert (tmp_path / "memoires" / "sess_a.txt").is_file()
    assert m.lire("sess_a") == []


def test_lire_fichier_absent_rend_vide(tmp_path):
    assert store(tmp_path).lire("sess_x") == []


def test_supprimer_efface_le_fichier_et_tolerer_inexistant(tmp_path):
    m = store(tmp_path)
    m.creer("sess_a")
    m.supprimer("sess_a")

    assert not (tmp_path / "memoires" / "sess_a.txt").exists()
    m.supprimer("sess_a")  # pas d'exception


def test_chemin_hostile_jamais_un_chemin(tmp_path):
    m = store(tmp_path)

    for hostile in ["../evil", "sub/dir", ".", "..", "a\\b", ""]:
        try:
            chemin = m.chemin(hostile)
        except ValueError:
            continue
        assert os.path.dirname(os.path.abspath(chemin)) == os.path.abspath(
            str(tmp_path / "memoires")), chemin


def test_compter_souvenirs(tmp_path):
    m = store(tmp_path)
    m.creer("sess_a")
    assert m.compter("sess_a") == 0

    (tmp_path / "memoires" / "sess_a.txt").write_text(
        "aimer les chats\n\n  \nparler français\n", encoding="utf-8")
    assert m.compter("sess_a") == 2
    assert m.compter("sess_absente") == 0


def test_supprimer_reessaie_sur_verrou_transitoire(tmp_path, monkeypatch):
    """Verrou Windows transitoire (PermissionError) : 3e tentative réussit."""
    import bridge_memoires
    import os as _os

    m = store(tmp_path)
    m.creer("sess_a")
    appels = []
    vrai_supprimer = _os.remove

    def verrouille(chemin):
        appels.append(chemin)
        if len(appels) < 3:
            raise PermissionError("verrou transitoire")
        return vrai_supprimer(chemin)

    monkeypatch.setattr(bridge_memoires.os, "remove", verrouille)
    monkeypatch.setattr(bridge_memoires.time, "sleep", lambda s: None)
    m.supprimer("sess_a")

    assert len(appels) == 3
    assert not (tmp_path / "memoires" / "sess_a.txt").exists()
