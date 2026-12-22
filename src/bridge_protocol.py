"""Protocole IPC JSON Lines entre l'app Go et le pont Python.

Chaque message est une ligne JSON unique terminée par ``\\n`` :
``{"name": str, **args}``. Les commandes Go→pont portent en plus
``"id": int`` (corrélation) ; le pont répond ``{"name": "ok"/"erreur",
"id": int, ...}``. Les événements (sans ``id``) sont acceptés.
"""

import json

VERSION_PROTOCOLE = 1

# Plafond du texte d'un événement de flux (texte_delta / exec_output) : un
# chunk géant (sortie d'exécution massive) ne doit pas produire une ligne IPC
# démesurée. Le transcript de session_chargee n'est PAS concerné (le scanner
# Go accepte 64 Mo, voir win/bridge/ipc.go).
TEXTE_EVENEMENT_MAX = 64 * 1024
SUFFIXE_TRONCATURE = "\n[… sortie tronquée]"


def tronquer_texte_evenement(texte: str) -> str:
    """Coupe un texte d'événement à 64 Ko + suffixe explicite (jamais muet)."""
    if len(texte) <= TEXTE_EVENEMENT_MAX:
        return texte
    return texte[:TEXTE_EVENEMENT_MAX] + SUFFIXE_TRONCATURE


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
