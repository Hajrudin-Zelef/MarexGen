#!/usr/bin/env python3
"""Signe mise-a-jour.json avec la cle de licence du vendeur (lot 19-4).

Lance par scripts/publier.ps1 sur le PC du vendeur. Le mot de passe est
demande sans echo (getpass), jamais en argument, jamais affiche. La cle
secrete ne sort pas de ce programme.

Message signe : b"MarexGen-MAJ-v1\\x00" + octets exacts du JSON, pour
qu'une licence ne puisse jamais servir de signature de mise a jour, et
inversement. Signature Ed25519 ecrite en base64 dans le fichier .sig.
Apres signature, tout est reverifie avec la cle publique de l'appli.

Usage :
  python scripts/signer-mise-a-jour.py <mise-a-jour.json> <mise-a-jour.sig>
  python scripts/signer-mise-a-jour.py --verifier <json> <sig>
"""

import base64
import getpass
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import licence  # noqa: E402

PREFIXE = b"MarexGen-MAJ-v1\x00"


def _message(octets_json):
    return PREFIXE + octets_json


def verifier(octets_json, signature_b64, cle_publique=None):
    """Vrai si la signature est celle de la cle publique de l'appli."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PublicKey,
    )

    if cle_publique is None:
        cle_publique = licence.lire_cle_publique()
    try:
        signature = base64.b64decode(signature_b64.strip(), validate=True)
    except Exception:
        return False
    try:
        Ed25519PublicKey.from_public_bytes(cle_publique).verify(
            signature, _message(octets_json))
    except InvalidSignature:
        return False
    return True


def signer(chemin_json, chemin_sig):
    octets = Path(chemin_json).read_bytes()
    mot_de_passe = getpass.getpass("Mot de passe de la cle de licence : ")
    if not mot_de_passe:
        print("Mot de passe vide : rien n'est signe.", file=sys.stderr)
        return 1
    try:
        graine = licence.dechiffrer_cle_vendeur(mot_de_passe)
    except Exception:
        print("Cle de licence illisible ou mot de passe faux : "
              "rien n'est signe.", file=sys.stderr)
        return 1
    cle_publique = licence.lire_cle_publique()
    try:
        licence.verifier_cle_vendeur(graine, cle_publique)
    except licence.ErreurLicence:
        print("Cette cle ne correspond pas a la cle publique de l'appli : "
              "rien n'est signe.", file=sys.stderr)
        return 1
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
    )

    signature = Ed25519PrivateKey.from_private_bytes(graine).sign(
        _message(octets))
    texte = base64.b64encode(signature).decode("ascii")
    if not verifier(octets, texte, cle_publique):
        print("Reverification echouee : signature refusee, rien n'est ecrit.",
              file=sys.stderr)
        return 1
    Path(chemin_sig).write_text(texte + "\n", encoding="ascii")
    print("mise-a-jour.json signe et reverifie avec la cle publique.")
    return 0


def main(argv):
    if len(argv) == 4 and argv[1] == "--verifier":
        octets = Path(argv[2]).read_bytes()
        texte = Path(argv[3]).read_text(encoding="ascii")
        if verifier(octets, texte):
            print("Signature valable.")
            return 0
        print("Signature NON valable.", file=sys.stderr)
        return 1
    if len(argv) == 3:
        return signer(argv[1], argv[2])
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
