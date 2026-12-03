"""Coffre v2 (lot D) : KDF scrypt + sel + enveloppe versionnée.

Le format historique (v1 : Fernet(sha256(mot de passe)) direct) reste lisible
— auto-détection au contenu, sans toucher à ``agent_chat.py``.
"""

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "src"))

import json

import pytest
from cryptography.fernet import Fernet, InvalidToken

import agent_chat
import bridge_coffre as coffre


SECRETS = {"deepseek_api_key": "sk-test", "app_password": "op"}


def test_v2_aller_retour():
    brut = coffre.chiffrer_coffre(SECRETS, "mot-de-passe")
    assert coffre.dechiffrer_coffre(brut, "mot-de-passe") == SECRETS


def test_v2_sel_aleatoire():
    a = coffre.chiffrer_coffre(SECRETS, "mot-de-passe")
    b = coffre.chiffrer_coffre(SECRETS, "mot-de-passe")
    assert a != b  # même secret, même mot de passe : chiffrés différents
    assert coffre.dechiffrer_coffre(a, "mot-de-passe") == SECRETS
    assert coffre.dechiffrer_coffre(b, "mot-de-passe") == SECRETS


def test_v2_mauvais_mot_de_passe_leve_invalidtoken():
    brut = coffre.chiffrer_coffre(SECRETS, "mot-de-passe")
    with pytest.raises(InvalidToken):
        coffre.dechiffrer_coffre(brut, "mauvais mot de passe")


def test_v1_historique_toujours_lisible():
    """Compat : un coffre v1 (sha256 direct, sans enveloppe) se déchiffre."""
    brut = Fernet(agent_chat.gen_key("mot-de-passe")).encrypt(
        json.dumps(SECRETS).encode("utf-8"))
    assert coffre.dechiffrer_coffre(brut, "mot-de-passe") == SECRETS
    with pytest.raises(InvalidToken):
        coffre.dechiffrer_coffre(brut, "mauvais mot de passe")


def test_corrompu_leve_une_erreur_claire():
    # Ni JSON ni token : chemin v1 historique → InvalidToken (refus, comme
    # avant ; jamais de déchiffrement partiel).
    with pytest.raises(InvalidToken):
        coffre.dechiffrer_coffre(b"ni json ni token", "mot-de-passe")
    # JSON valide mais version inconnue : refus explicite (pas de devinette).
    with pytest.raises(ValueError, match="version"):
        coffre.dechiffrer_coffre(
            json.dumps({"v": 99, "salt": "eA==", "token": "eA=="}).encode("utf-8"),
            "mot-de-passe")
