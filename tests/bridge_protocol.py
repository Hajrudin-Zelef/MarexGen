"""Tests du protocole IPC JSON Lines du pont MarexGen."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from bridge_protocol import VERSION_PROTOCOLE, decoder_ligne, encoder_ligne


def test_encoder_ligne_produit_ligne_valide_redecodable():
    objet = {"name": "send", "id": 3, "text": "salut"}
    ligne = encoder_ligne(objet)
    assert isinstance(ligne, bytes)
    assert ligne.endswith(b"\n")
    assert decoder_ligne(ligne) == objet


def test_decoder_ligne_leve_valueerror_sur_garbage():
    import pytest

    with pytest.raises(ValueError):
        decoder_ligne(b"garbage\n")


def test_decoder_ligne_accepte_absence_de_id():
    assert decoder_ligne(b'{"name":"stop"}') == {"name": "stop"}


def test_decoder_ligne_leve_valueerror_sans_name():
    import pytest

    with pytest.raises(ValueError):
        decoder_ligne(b'{"id": 3}')


def test_version_protocole():
    assert VERSION_PROTOCOLE == 1


def test_accents_traversent_intacts_sans_echappement():
    """Régression mojibake (vocal : 'Allô' devenu 'AllÃ´') : le JSON sort en
    UTF-8 brut (ensure_ascii=False), jamais en \\uXXXX, et le round-trip est
    byte-identique."""
    objet = {"name": "texte_delta", "texte": "Allô, crème brûlée — ô"}
    ligne = encoder_ligne(objet)
    assert "Allô".encode("utf-8") in ligne
    assert b"\\u" not in ligne
    assert decoder_ligne(ligne) == objet
