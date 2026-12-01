"""Tests du store de sessions persistées du pont MarexGen."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import pytest

from bridge_sessions import Sessions


@pytest.fixture
def sessions(tmp_path):
    return Sessions(dossier=str(tmp_path / "sessions"))


def test_creer_session_complete(sessions):
    s = sessions.creer()
    assert isinstance(s["id"], str) and len(s["id"]) == 32
    int(s["id"], 16)  # hex
    assert s["titre"] == ""
    assert s["messages"] == []
    assert s["historique"] == []
    assert isinstance(s["session_opencode"], str) and len(s["session_opencode"]) == 32
    int(s["session_opencode"], 16)
    assert "créé" in s and "modifié" in s


def test_sauver_lire_round_trip_identique(sessions):
    s = sessions.creer()
    s["messages"] = [{"role": "user", "content": "salut"}]
    sessions.sauver(s)
    lu = sessions.lire(s["id"])
    assert lu == s


def test_lire_id_inconnu_retourne_none(sessions):
    assert sessions.lire("inconnu") is None


def test_lister_trie_modifie_desc(sessions):
    s1 = sessions.creer()
    s2 = sessions.creer()
    s2["modifié"] = "2999-01-01T00:00:00"
    sessions.sauver(s1)
    sessions.sauver(s2)
    liste = sessions.lister()
    assert [e["id"] for e in liste] == [s2["id"], s1["id"]]
    assert set(liste[0].keys()) == {"id", "titre", "modifié"}


def test_lister_ignore_fichiers_non_session(sessions):
    s = sessions.creer()
    sessions.sauver(s)
    dossier = Path(sessions.dossier)
    (dossier / "pas-une-session.json").write_text("[1, 2]", encoding="utf-8")
    (dossier / "dict-sans-id.json").write_text('{"titre": "orphan"}', encoding="utf-8")
    liste = sessions.lister()
    assert [e["id"] for e in liste] == [s["id"]]


def test_renommer(sessions):
    s = sessions.creer()
    sessions.sauver(s)
    sessions.renommer(s["id"], "Nouveau titre")
    assert sessions.lire(s["id"])["titre"] == "Nouveau titre"


def test_supprimer(sessions):
    s = sessions.creer()
    sessions.sauver(s)
    sessions.supprimer(s["id"])
    assert sessions.lire(s["id"]) is None
    assert sessions.lister() == []


def test_titrer_automatiquement_tronque_a_60(sessions):
    s = sessions.creer()
    titre = sessions.titrer_automatiquement(s, "x" * 100)
    assert titre == "x" * 60
    assert s["titre"] == "x" * 60


def test_ecriture_atomique_pas_de_tmp_residual(sessions):
    s = sessions.creer()
    sessions.sauver(s)
    residus = [p.name for p in Path(sessions.dossier).glob("*.tmp")]
    assert residus == []
    assert (Path(sessions.dossier) / f"{s['id']}.json").exists()


def test_session_opencode_conserve_round_trip(sessions):
    s = sessions.creer()
    sessions.sauver(s)
    lu = sessions.lire(s["id"])
    lu["messages"] = [{"role": "user", "content": "re"}]
    sessions.sauver(lu)
    relue = sessions.lire(s["id"])
    assert relue["session_opencode"] == s["session_opencode"]
