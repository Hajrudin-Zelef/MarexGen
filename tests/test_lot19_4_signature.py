"""Lot 19-4 : le programme de signature signe vraiment, et refuse le reste."""
import importlib.util
import sys
from pathlib import Path

import pytest

pytest.importorskip("cryptography")
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

RACINE = Path(__file__).parent.parent
sys.path.insert(0, str(RACINE / "src"))

import licence  # noqa: E402

CHEMIN = RACINE / "scripts" / "signer-mise-a-jour.py"


def _paire():
    cle = Ed25519PrivateKey.generate()
    brut = serialization.Encoding.Raw
    return (cle.private_bytes(brut, serialization.PrivateFormat.Raw,
                              serialization.NoEncryption()),
            cle.public_key().public_bytes(brut, serialization.PublicFormat.Raw))


@pytest.fixture
def signeur(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("signeur_maj", CHEMIN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    graine, publique = _paire()
    monkeypatch.setattr(module.getpass, "getpass", lambda _: "x")
    monkeypatch.setattr(licence, "dechiffrer_cle_vendeur", lambda _: graine)
    monkeypatch.setattr(licence, "lire_cle_publique", lambda: publique)
    (tmp_path / "m.json").write_bytes(b'{"version": "1.0.1"}')
    return module, tmp_path / "m.json", tmp_path / "m.sig"


def test_signe_puis_verifie_et_refuse_un_json_modifie(signeur):
    module, manifeste, signature = signeur
    assert module.signer(manifeste, signature) == 0
    assert module.main(["", "--verifier", manifeste, signature]) == 0
    manifeste.write_bytes(b'{"version": "9.9.9"}')
    assert module.main(["", "--verifier", manifeste, signature]) == 1


def test_autre_cle_refusee(signeur, monkeypatch):
    module, manifeste, signature = signeur
    monkeypatch.setattr(licence, "lire_cle_publique", lambda: _paire()[1])
    assert module.signer(manifeste, signature) == 1
    assert not signature.exists()
