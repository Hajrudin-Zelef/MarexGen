"""Coffre v2 côté CLI (lot D, exception documentée : GO propriétaire 2026-12-04).

`agent_chat.load_coffre` lit v1 (chemin historique, inchangé à l'octet près) ET
v2 (scrypt + sel) — le CLI reste utilisable tel quel. Les tests croisés avec
``src/bridge_coffre`` verrouillent le format partagé dans les deux sens.
"""

import base64
import hashlib
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "src"))

import pytest
from cryptography.fernet import Fernet

import agent_chat


SECRETS = {"app_password": "op", "deepseek_api_key": "sk-test"}


def _coffre(tmp_path, brut: bytes):
    chemin = tmp_path / "coffre.enc"
    chemin.write_bytes(brut)
    return str(chemin)


def fabriquer_v1(secrets: dict, mot_de_passe: str) -> bytes:
    """Formule historique recopiée à l'identique (pas via un helper) : tout
    changement du chemin v1 casserait les coffres existants."""
    return Fernet(
        base64.urlsafe_b64encode(hashlib.sha256(mot_de_passe.encode()).digest())
    ).encrypt(json.dumps(secrets).encode("utf-8"))


def test_gen_key_v1_fige_octet_pour_octet():
    """La formule v1 ne doit jamais dériver (coffres existants)."""
    assert agent_chat.gen_key("abc") == base64.urlsafe_b64encode(
        hashlib.sha256(b"abc").digest())


def test_load_coffre_lit_le_v1_inchange(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(agent_chat, "COFFRE",
                        _coffre(tmp_path, fabriquer_v1(SECRETS, "mot-de-passe")))
    monkeypatch.setattr("getpass.getpass", lambda *a, **k: "mot-de-passe")
    assert agent_chat.load_coffre() == SECRETS
    assert capsys.readouterr().out == ""


def test_load_coffre_lit_le_v2_du_pont(monkeypatch, tmp_path, capsys):
    """v2 écrit par src/bridge_coffre.py → lisible par le CLI (miroir)."""
    import bridge_coffre
    monkeypatch.setattr(agent_chat, "COFFRE", _coffre(
        tmp_path, bridge_coffre.chiffrer_coffre(SECRETS, "mot-de-passe")))
    monkeypatch.setattr("getpass.getpass", lambda *a, **k: "mot-de-passe")
    assert agent_chat.load_coffre() == SECRETS
    assert capsys.readouterr().out == ""


def test_load_coffre_ecrit_v2_lisible_par_le_pont(monkeypatch, tmp_path):
    """Miroir inverse : ce que le CLI écrit, le pont le lit."""
    import bridge_coffre
    brut = agent_chat.chiffrer_coffre_v2(SECRETS, "mot-de-passe")
    assert bridge_coffre.dechiffrer_coffre(brut, "mot-de-passe") == SECRETS


def test_load_coffre_v2_mauvais_mot_de_passe_sort_1(monkeypatch, tmp_path, capsys):
    import bridge_coffre
    monkeypatch.setattr(agent_chat, "COFFRE", _coffre(
        tmp_path, bridge_coffre.chiffrer_coffre(SECRETS, "mot-de-passe")))
    monkeypatch.setattr("getpass.getpass", lambda *a, **k: "mauvais")
    with pytest.raises(SystemExit) as e:
        agent_chat.load_coffre()
    assert e.value.code == 1
    assert "incorrect" in capsys.readouterr().out.lower()


def test_load_coffre_version_inconnue_sort_1_sans_traceback(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(agent_chat, "COFFRE", _coffre(
        tmp_path, json.dumps({"v": 99, "salt": "eA==", "token": "eA=="}).encode("utf-8")))
    monkeypatch.setattr("getpass.getpass", lambda *a, **k: "mot-de-passe")
    with pytest.raises(SystemExit) as e:
        agent_chat.load_coffre()
    assert e.value.code == 1
    sortie = capsys.readouterr()
    assert "illisible" in (sortie.out + sortie.err).lower()
    assert "Traceback" not in (sortie.out + sortie.err)
