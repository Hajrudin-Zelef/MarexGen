"""Lot 18-2 G : suppression partagée (corbeille Windows + accord).

Une seule implémentation pour les documents créés, les brouillons, le
suivi, les clients et les classeurs : `vers_corbeille` (déplacée depuis
tableur_service.py, qui la ré-exporte sous son ancien nom
`_vers_corbeille`) et la preuve d'accord.

Qui peut supprimer ?
- l'écran de MarexGen : l'app Go passe une clé tirée au démarrage
  (MAREXGEN_CLE_APPLI), dont seule l'empreinte est sur le disque
  (documents/signature-cachet/appli.sha256, posée au lot 18-2 F) ;
- SAM, seulement après la carte d'accord : le pont écrit alors un
  fichier « accord-suppression » consommé ici, une seule fois, dans
  les dix minutes. Sans carte — Godmode compris — rien n'est supprimé,
  quelle que soit la façon dont le code est écrit.
"""

import hashlib
import hmac
import os
import time


class ErreurSuppression(Exception):
    """Message en français, à montrer tel quel à l'écran."""


def vers_corbeille(chemin):
    """Corbeille de Windows ; ailleurs, suppression simple."""
    if os.name != "nt":
        try:
            os.unlink(chemin)
        except OSError:
            raise ErreurSuppression(
                "Suppression impossible : ferme ce fichier s'il est "
                "ouvert ailleurs, puis réessaie.")
        return
    import ctypes
    from ctypes import wintypes

    class Operation(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT),
                    ("pFrom", wintypes.LPCWSTR), ("pTo", wintypes.LPCWSTR),
                    ("fFlags", wintypes.WORD),
                    ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", wintypes.LPVOID),
                    ("lpszProgressTitle", wintypes.LPCWSTR)]
    liste = ctypes.create_unicode_buffer(chemin + "\0")  # double zéro final
    # Supprimer (3) ; annulable, sans question ni fenêtre ni erreur affichée.
    op = Operation(None, 3, ctypes.cast(liste, wintypes.LPCWSTR), None,
                   0x40 | 0x10 | 0x4 | 0x400, False, None, None)
    if ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) \
            or os.path.exists(chemin):
        raise ErreurSuppression(
            "Suppression impossible : ferme ce fichier s'il est "
            "ouvert ailleurs, puis réessaie.")


def _preuve_appli(dossier_donnees):
    """Vrai si l'appel vient de l'écran de MarexGen (clé de l'app Go)."""
    cle = os.environ.get("MAREXGEN_CLE_APPLI") or ""
    try:
        chemin = os.path.join(dossier_donnees, "documents",
                              "signature-cachet", "appli.sha256")
        with open(chemin, encoding="ascii") as f:
            attendue = f.read(64)
    except (OSError, UnicodeError):
        return False
    return bool(cle) and hmac.compare_digest(
        hashlib.sha256(cle.encode()).hexdigest(), attendue)


def _accord_carte(dossier_donnees):
    """Accord donné sur la carte (écrit par le pont) : une seule fois,
    pour une seule suppression, dans les dix minutes."""
    chemin = os.path.join(dossier_donnees, "documents",
                          "accord-suppression")
    try:
        age = time.time() - os.stat(chemin).st_mtime
        os.unlink(chemin)
    except OSError:
        return False
    return -5 <= age <= 600


def suppression_autorisee(dossier_donnees):
    """Écran de l'appli, ou carte d'accord de SAM. Sinon : refus."""
    return _preuve_appli(dossier_donnees) or _accord_carte(dossier_donnees)
