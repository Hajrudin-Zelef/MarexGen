"""Tests du store de sessions persistées du pont MarexGen."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import pytest

from bridge_sessions import RETRY_PAUSE, RETRY_REPLACE, Sessions


@pytest.fixture
def sessions(tmp_path):
    return Sessions(dossier=str(tmp_path / "sessions"))


# Retours test Win11 : os.replace échoue avec WinError 5 (Accès refusé) quand
# un lecteur tient le fichier final pendant l'écriture — sauver() retente.
def test_sauver_retenant_les_lecteurs(sessions, tmp_path, monkeypatch):
    appels = []
    vrai_replace = __import__("os").replace

    def replace_fuyant(src, dst):
        appels.append(dst)
        if len(appels) < 3:  # 2 verrous transitoires puis succès
            raise PermissionError(5, "Accès refusé")
        vrai_replace(src, dst)

    monkeypatch.setattr("bridge_sessions.os.replace", replace_fuyant)
    monkeypatch.setattr("bridge_sessions.time.sleep", lambda s: None)  # pas d'attente en test

    session = sessions.creer()
    sessions.sauver(session)

    assert len(appels) == 3
    assert sessions.lire(session["id"]) is not None  # le fichier final existe


def test_sauver_echec_persistant_remonte(sessions, tmp_path, monkeypatch):
    appels = []
    monkeypatch.setattr("bridge_sessions.os.replace", lambda s, d: appels.append(d) or (_ for _ in ()).throw(PermissionError(5, "Accès refusé")))
    monkeypatch.setattr("bridge_sessions.time.sleep", lambda s: None)

    session = sessions.creer()
    with pytest.raises(PermissionError):
        sessions.sauver(session)

    assert len(appels) == RETRY_REPLACE  # toutes les tentatives épuisées
    assert sessions.lire(session["id"]) is None  # rien de corrompu sur disque
    assert appels[0].endswith(".json.tmp") is False  # la cible est bien le fichier final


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
    s1["titre"], s2["titre"] = "Un", "Résumé du matin — 31/12/2026"
    s2["historique"] = [{"user": "résumé"}, {"user": "ma question"}]
    s2["modifié"] = "2999-01-01T00:00:00"
    sessions.sauver(s1)
    sessions.sauver(s2)
    liste = sessions.lister()
    assert [e["id"] for e in liste] == [s2["id"], s1["id"]]
    assert set(liste[0].keys()) == {"id", "titre", "modifié", "resume", "discute"}
    assert [(e["resume"], e["discute"]) for e in liste] == [(True, True), (False, False)]
    sessions.sauver(sessions.creer())           # vide : jamais dans la liste
    assert len(sessions.lister()) == 2


def test_lister_ignore_fichiers_non_session(sessions):
    s = sessions.creer()
    s["titre"] = "Une"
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


def test_renommer_et_sauver_en_parallele_json_final_valide(sessions):
    """Lot stabilité : renommer() (thread lecteur) et sauver() (checkpoint,
    thread principal) sur la même session en parallèle — tmp unique par
    écriture, le fichier final reste un JSON valide, aucun tmp résiduel."""
    import json
    import threading

    s = sessions.creer()
    s["messages"] = [{"role": "user", "content": "x" * 5000}]
    sessions.sauver(s)
    erreurs = []

    def renommer_en_boucle():
        try:
            for i in range(20):
                sessions.renommer(s["id"], f"titre {i}")
        except Exception as e:  # noqa : remontée au thread principal du test
            erreurs.append(e)

    def sauver_en_boucle():
        try:
            for _ in range(20):
                sessions.sauver(dict(s))
        except Exception as e:  # noqa
            erreurs.append(e)

    fils = [threading.Thread(target=renommer_en_boucle),
            threading.Thread(target=sauver_en_boucle)]
    for fil in fils:
        fil.start()
    for fil in fils:
        fil.join(timeout=10.0)
    assert not any(fil.is_alive() for fil in fils)
    assert erreurs == []

    chemin = Path(sessions.dossier) / f"{s['id']}.json"
    final = json.loads(chemin.read_text(encoding="utf-8"))  # JSON valide
    assert final["id"] == s["id"]
    assert [p.name for p in Path(sessions.dossier).glob("*.tmp")] == []


def test_sauver_fsync_avant_replace(sessions, monkeypatch):
    """Lot stabilité : sauver() flush + fsync le tmp avant os.replace
    (durabilité crash/coupure), dans cet ordre."""
    import os as _os

    ordre = []
    vrai_fsync, vrai_replace = _os.fsync, _os.replace
    monkeypatch.setattr("bridge_sessions.os.fsync",
                        lambda fd: ordre.append("fsync") or vrai_fsync(fd))
    monkeypatch.setattr("bridge_sessions.os.replace",
                        lambda src, dst: ordre.append("replace") or vrai_replace(src, dst))

    session = sessions.creer()
    sessions.sauver(session)

    assert ordre == ["fsync", "replace"]
    assert sessions.lire(session["id"]) is not None


def test_sauver_json_compact_et_lecture_ancien_indente(sessions):
    """Lot rapidité : sauver() écrit du JSON compact ; un ancien fichier
    indenté reste lisible (lire + lister)."""
    import json

    s = sessions.creer()
    s["titre"] = "Compacté"
    sessions.sauver(s)
    brut = (Path(sessions.dossier) / f"{s['id']}.json").read_text(encoding="utf-8")
    assert "\n" not in brut
    assert '", "' not in brut and '": ' not in brut  # separators compacts
    assert sessions.lire(s["id"])["titre"] == "Compacté"

    # Ancien format indenté : toujours lu.
    ancien = sessions.creer()
    ancien["titre"] = "Ancien indenté"
    chemin = Path(sessions.dossier) / f"{ancien['id']}.json"
    chemin.write_text(json.dumps(ancien, ensure_ascii=False, indent=2),
                      encoding="utf-8")
    assert sessions.lire(ancien["id"])["titre"] == "Ancien indenté"
    assert {e["titre"] for e in sessions.lister()} == {"Compacté", "Ancien indenté"}


def test_lister_cache_sans_relecture(sessions, monkeypatch):
    """Lot rapidité : deuxième lister() sans modification = aucun json.load ;
    un fichier modifié (mtime/taille) est relu, lui seul."""
    import json
    import os

    s1, s2 = sessions.creer(), sessions.creer()
    s1["titre"], s2["titre"] = "Un", "Deux"
    sessions.sauver(s1)
    sessions.sauver(s2)
    assert {e["titre"] for e in sessions.lister()} == {"Un", "Deux"}

    appels = []
    vrai_load = json.load
    monkeypatch.setattr("bridge_sessions.json.load",
                        lambda f: appels.append(1) or vrai_load(f))
    assert {e["titre"] for e in sessions.lister()} == {"Un", "Deux"}
    assert appels == []  # tout vient du cache

    # Modification externe d'un fichier : relu (un seul json.load).
    chemin = Path(sessions.dossier) / f"{s1['id']}.json"
    donnees = json.loads(chemin.read_text(encoding="utf-8"))
    donnees["titre"] = "Un modifié plus long"
    chemin.write_text(json.dumps(donnees, ensure_ascii=False), encoding="utf-8")
    st = chemin.stat()
    os.utime(chemin, (st.st_atime, st.st_mtime + 10))
    titres = {e["titre"] for e in sessions.lister()}
    assert titres == {"Un modifié plus long", "Deux"}
    assert len(appels) == 1
