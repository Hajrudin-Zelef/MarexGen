"""Lot 19-6 : modules au choix, côté pont.

Une seule liste : ``modules.json`` à la racine de l'appli, lue aussi par
l'installateur, le Go et l'écran (via le binding Go). Les choix de la
personne vivent dans ``%LOCALAPPDATA%\\MarexGen\\choix-installation.json``
(écrits par l'installateur puis par Paramètres > Modules, côté Go ; le
pont ne fait que lire).

Règles :
- fichier de choix absent ou illisible (PC déjà installé) : tout allumé,
  rien ne disparaît après une mise à jour ;
- lancé depuis un dossier de développement (pas de ``MAREXGEN_DATA``,
  que seul le bundle posé par l'installateur définit) : tout allumé ;
- un module absent du fichier de choix est allumé (module ajouté plus
  tard par une mise à jour) ; seul ``false`` éteint ;
- éteindre un module n'efface aucune donnée : ce module-ci ne touche à
  aucun fichier de données.
"""

import json
import os

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_cache = {"chemin": None, "mtime": None, "liste": None}


def chemin_liste():
    """``modules.json`` à la racine de l'appli (à côté de l'exe installé,
    racine du dépôt en développement)."""
    return os.path.join(RACINE, "modules.json")


def liste():
    """La liste unique des modules, relue si le fichier a changé.
    Illisible : liste vide (tout reste allumé, rien ne casse)."""
    chemin = chemin_liste()
    try:
        mtime = os.path.getmtime(chemin)
    except OSError:
        return []
    if _cache["chemin"] == chemin and _cache["mtime"] == mtime:
        return _cache["liste"]
    try:
        with open(chemin, encoding="utf-8") as f:
            brut = json.load(f)
        modules = [m for m in brut.get("modules", [])
                   if isinstance(m, dict) and isinstance(m.get("id"), str)]
    except (OSError, ValueError, AttributeError):
        return []
    _cache.update(chemin=chemin, mtime=mtime, liste=modules)
    return modules


def ids():
    return [m["id"] for m in liste()]


def en_dev():
    """Vrai hors bundle installé : le Go ne pose ``MAREXGEN_DATA`` que
    dans le dossier portable de l'installateur."""
    return not os.environ.get("MAREXGEN_DATA", "").strip()


def chemin_choix():
    """``%LOCALAPPDATA%\\MarexGen\\choix-installation.json`` ou None si
    l'emplacement est inconnu (hors Windows sans variable posée)."""
    base = os.environ.get("LOCALAPPDATA", "").strip()
    if not base:
        return None
    return os.path.join(base, "MarexGen", "choix-installation.json")


def choix():
    """Le fichier de choix tel quel, ou None (absent, illisible, dev)."""
    if en_dev():
        return None
    chemin = chemin_choix()
    if not chemin:
        return None
    try:
        with open(chemin, encoding="utf-8") as f:
            brut = json.load(f)
    except (OSError, ValueError):
        return None
    return brut if isinstance(brut, dict) else None


def etat():
    """``{id: allumé}`` pour chaque module de la liste unique."""
    brut = choix()
    reglages = brut.get("modules") if brut else None
    if not isinstance(reglages, dict):
        reglages = {}
    return {m["id"]: reglages.get(m["id"]) is not False for m in liste()}


def allume(identifiant):
    """Un module inconnu de la liste est allumé : les protections et le
    cœur de SAM ne dépendent d'aucun module."""
    return etat().get(identifiant, True)


def dossier_chromium():
    """Dossier ``ms-playwright`` : celui que le Go désigne au pont
    (``PLAYWRIGHT_BROWSERS_PATH``), sinon à côté de l'appli."""
    designe = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "").strip()
    if designe:
        return designe
    return os.path.join(RACINE, "ms-playwright")


def chromium_present():
    """Chromium réellement téléchargé sur ce PC. En développement, vrai :
    tout est allumé et aucun fichier n'est touché."""
    if en_dev():
        return True
    try:
        noms = os.listdir(dossier_chromium())
    except OSError:
        return False
    # Playwright pose ce fichier en dernier : sans lui, téléchargement coupé.
    return any(nom.startswith("chromium-") and os.path.isfile(os.path.join(
        dossier_chromium(), nom, "INSTALLATION_COMPLETE")) for nom in noms)


def chromium_utilisable():
    """SAM peut citer ``navigateur.py`` seulement si le module est allumé
    ET Chromium est là. Sinon : Browse, ou Playwright avec Edge/Chrome."""
    return allume("chromium") and chromium_present()
