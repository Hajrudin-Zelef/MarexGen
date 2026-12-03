"""Coffre chiffré MarexGen : dérivation scrypt + enveloppe versionnée (lot D).

- **v1 (historique)** : ``Fernet(base64(sha256(mot de passe)))`` appliqué au
  fichier brut — encore lu tel quel, jamais réécrit par le pont.
- **v2** : sel aléatoire 16 octets + scrypt (n=2**15, r=8, p=1 — paramètres
  interactifs OWASP, ~0,1 s au login ; stdlib ``hashlib`` uniquement) +
  enveloppe JSON ``{"v": 2, ...}``. Auto-détection au contenu (``{`` initial).

``agent_chat.py`` / ``navigateur.py`` ne sont jamais modifiés : le pont lit les
deux formats via ``dechiffrer_coffre`` ; le CLI historique ne lit que v1.
"""

import base64
import hashlib
import json
import os

from cryptography.fernet import Fernet

VERSION = 2
SCRYPT_N = 2 ** 15
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_MAXMEM = 64 * 1024 * 1024  # OpenSSL plafonne sinon (32 Mio par défaut)
SEL_OCTETS = 16


def cle_v2(mot_de_passe: str, sel: bytes) -> bytes:
    """Clé Fernet (base64) dérivée par scrypt — déterministe à sel fixé."""
    derivee = hashlib.scrypt(mot_de_passe.encode("utf-8"), salt=sel,
                             n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32,
                             maxmem=SCRYPT_MAXMEM)
    return base64.urlsafe_b64encode(derivee)


def chiffrer_coffre(secrets: dict, mot_de_passe: str, sel: bytes | None = None) -> bytes:
    """Chiffre en v2. ``sel`` injectable pour les tests (aléatoire sinon)."""
    if sel is None:
        sel = os.urandom(SEL_OCTETS)
    enveloppe = {
        "v": VERSION,
        "kdf": "scrypt",
        "n": SCRYPT_N,
        "r": SCRYPT_R,
        "p": SCRYPT_P,
        "salt": base64.b64encode(sel).decode("ascii"),
        "token": Fernet(cle_v2(mot_de_passe, sel)).encrypt(
            json.dumps(secrets).encode("utf-8")).decode("ascii"),
    }
    return json.dumps(enveloppe).encode("utf-8")


def dechiffrer_coffre(brut: bytes, mot_de_passe: str) -> dict:
    """Déchiffre v1 ou v2 (auto-détection). Mauvais mot de passe → InvalidToken
    (même contrat que ``load_coffre`` : ``auth_erreur``) ; contenu illisible ou
    version inconnue → ValueError."""
    from cryptography.fernet import InvalidToken  # noqa: F401 (réexport sémantique)

    texte = bytes(brut).strip()
    if not texte.startswith(b"{"):
        # v1 : token Fernet brut, clé = sha256 direct (agent_chat.gen_key).
        import agent_chat
        return json.loads(
            Fernet(agent_chat.gen_key(mot_de_passe)).decrypt(texte).decode("utf-8"))
    try:
        enveloppe = json.loads(texte.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise ValueError(f"coffre illisible (ni v1 ni JSON) : {e}") from e
    if not isinstance(enveloppe, dict) or enveloppe.get("v") != VERSION:
        raise ValueError(
            f"version de coffre non prise en charge : {enveloppe.get('v')!r}")
    try:
        sel = base64.b64decode(enveloppe["salt"])
        token = enveloppe["token"].encode("ascii")
    except (KeyError, ValueError, TypeError) as e:
        raise ValueError(f"enveloppe v2 incomplète : {e}") from e
    return json.loads(
        Fernet(cle_v2(mot_de_passe, sel)).decrypt(token).decode("utf-8"))
