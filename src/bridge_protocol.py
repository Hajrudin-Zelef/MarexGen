"""Protocole IPC JSON Lines entre l'app Go et le pont Python.

Chaque message est une ligne JSON unique terminée par ``\\n`` :
``{"name": str, **args}``. Les commandes Go→pont portent en plus
``"id": int`` (corrélation) ; le pont répond ``{"name": "ok"/"erreur",
"id": int, ...}``. Les événements (sans ``id``) sont acceptés.
"""

import json

VERSION_PROTOCOLE = 1


def encoder_ligne(objet: dict) -> bytes:
    """Encode un objet en une ligne JSON terminée par ``\\n``."""
    return json.dumps(objet, ensure_ascii=False).encode("utf-8") + b"\n"


def decoder_ligne(brut: bytes) -> dict:
    """Décode une ligne JSON en objet ; lève ``ValueError`` si invalide."""
    try:
        texte = brut.decode("utf-8")
    except UnicodeDecodeError as e:
        raise ValueError(f"ligne non UTF-8 : {e}") from e
    try:
        objet = json.loads(texte)
    except json.JSONDecodeError as e:
        raise ValueError(f"JSON invalide : {e}") from e
    if not isinstance(objet, dict):
        raise ValueError("la ligne doit être un objet JSON")
    if not isinstance(objet.get("name"), str):
        raise ValueError("la ligne doit porter un champ 'name' de type str")
    return objet
