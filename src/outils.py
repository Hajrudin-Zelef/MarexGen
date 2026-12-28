"""Lot 19-2 : où sont les outils externes (Hex, Browse, VLC…).

    python outils.py etat              (les 9 outils : Prêt ou Manque)
    python outils.py chemin <id>       (chemin trouvé, ou vide)

Lecture seule, toujours : ce module ne crée, ne modifie et ne lance
rien. L'état partagé ``%LOCALAPPDATA%\\MarexGen\\outils.json`` est écrit
par MarexGen-Tools (jamais ici, jamais par SAM) et lu comme une donnée
non sûre : chemin absolu, fichier existant, nom de programme attendu
pour cet outil — sinon l'entrée est ignorée, comme un fichier abîmé.

Ordre de recherche, pour chaque outil :
1. la façon actuelle de le trouver (registre/Program Files/PATH pour
   VLC et MPC via media.py, PATH pour les autres) — le PC actuel donne
   exactement les mêmes chemins qu'avant ;
2. ``outils.json`` validé ;
3. ``C:\\Outils\\<Dossier>\\<programme>`` ;
4. ``%LOCALAPPDATA%\\Programs\\Outils\\<Dossier>\\<programme>``.
Hex et Browse ont un emplacement normal, choisi par leur éditeur et où ils
se mettent à jour seuls : il passe avant les dossiers Outils.
"""

import json
import ntpath
import os
import shutil
import sys

# id → nom affiché, usage en une phrase simple, programme attendu,
# dossier sous Outils (None = emplacement normal seulement).
OUTILS = {
    "hex": {"nom": "Hex", "usage": "écrire ce que tu dis au micro",
            "programme": "hex.com", "dossier": None,
            "normal": ("APPDATA", "hex", "bin", "hex.com")},
    "browse": {"nom": "Browse", "usage": "agir dans ton navigateur",
               "programme": "browse.exe", "dossier": "Browse",
               "normal": ("USERPROFILE", ".local", "bin", "browse.exe")},
    "vlc": {"nom": "VLC", "usage": "lire les vidéos et la musique",
            "programme": "vlc.exe", "dossier": "vlc"},
    "filee": {"nom": "Filee", "usage": "convertir les fichiers",
              "programme": "Filee.exe", "dossier": "Filee"},
    "ffmpeg": {"nom": "ffmpeg", "usage": "convertir les vidéos et le son",
               "programme": "ffmpeg.exe", "dossier": "ffmpeg"},
    "mpc-hc": {"nom": "MPC-HC", "usage": "lire les vidéos",
               "programme": "mpc-hc64.exe", "dossier": "MPC-HC"},
    "wordcraft": {"nom": "Wordcraft", "usage": "écrire des documents",
                  "programme": "wordcraft.exe", "dossier": "Wordcraft"},
    "gridcraft": {"nom": "Gridcraft", "usage": "faire des tableaux",
                  "programme": "gridcraft.exe", "dossier": "Gridcraft"},
    "pdfcraft": {"nom": "Pdfcraft", "usage": "travailler les PDF",
                 "programme": "pdfcraft.exe", "dossier": "Pdfcraft"},
}

BASE_OUTILS = "C:\\Outils"          # remplacé par les tests
_TAILLE_MAX_ETAT = 65536


def _local_appdata():
    base = os.environ.get("LOCALAPPDATA", "").strip()
    if base:
        return base
    if os.name == "nt":
        return os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return os.path.join(os.path.expanduser("~"), ".local", "share")


def _fichier_etat():
    return os.path.join(_local_appdata(), "MarexGen", "outils.json")


def _actuel(nom):
    """La façon actuelle de trouver l'outil, inchangée (prioritaire)."""
    if nom in ("vlc", "mpc-hc"):
        # Import tardif : media.py importe outils.py, pas l'inverse au
        # chargement. _vlc_actuel/_mpc_actuel = l'ancien corps exact.
        import media
        return media._vlc_actuel() if nom == "vlc" else media._mpc_actuel()
    if nom == "filee":
        # La commande Filee d'abord (jamais seulement la fenêtre quand
        # la commande est là) : même ordre que fichiers_office.
        noms = ("filee-cli.exe", "filee.exe") if os.name == "nt" \
            else ("filee-cli", "filee")
    else:
        noms = (nom,)
    for candidat in noms:
        trouve = shutil.which(candidat)
        if trouve:
            return trouve
    return None


def _valide(nom, chemin):
    """Chemin venu d'outils.json (donnée non sûre) : absolu, existant,
    programme attendu. Tout le reste est ignoré."""
    if not isinstance(chemin, str):
        return None
    chemin = chemin.strip()
    if not chemin or '"' in chemin or "\n" in chemin or "\r" in chemin:
        return None
    if chemin.startswith("\\\\") or chemin.startswith("//"):
        return None                       # jamais un partage réseau
    if not (os.path.isabs(chemin) or ntpath.isabs(chemin)):
        return None
    base = chemin.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
    if base.lower() != OUTILS[nom]["programme"].lower():
        return None
    if not os.path.isfile(chemin):
        return None
    return chemin


def _depuis_etat(nom):
    try:
        with open(_fichier_etat(), "rb") as f:
            brut = f.read(_TAILLE_MAX_ETAT + 1)
        if len(brut) > _TAILLE_MAX_ETAT:
            return None
        donnees = json.loads(brut.decode("utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None                       # absent ou abîmé : ignoré
    if not isinstance(donnees, dict):
        return None
    entrees = donnees.get("outils")
    if not isinstance(entrees, dict):
        return None
    entree = entrees.get(nom)
    if not isinstance(entree, dict):
        return None
    return _valide(nom, entree.get("chemin"))


def _depuis_normal(nom):
    normal = OUTILS[nom].get("normal")
    base = os.environ.get(normal[0], "").strip() if normal else ""
    candidat = os.path.join(base, *normal[1:]) if base else ""
    return candidat if candidat and os.path.isfile(candidat) else None


def _depuis_dossiers(nom):
    dossier = OUTILS[nom]["dossier"]
    if not dossier:
        return None                       # Hex : emplacement normal seul
    programme = OUTILS[nom]["programme"]
    for base in (BASE_OUTILS,
                 os.path.join(_local_appdata(), "Programs", "Outils")):
        # bin : ffmpeg range son programme un cran plus bas.
        for sous in ("", "bin"):
            candidat = os.path.join(base, dossier, sous, programme)
            if os.path.isfile(candidat):
                return candidat
    return None


def chemin(nom):
    """Chemin du programme de l'outil ``nom`` (id), ou None s'il manque.

    Ordre : façon actuelle, outils.json validé, C:\\Outils,
    %LOCALAPPDATA%\\Programs\\Outils."""
    if nom not in OUTILS:
        return None
    return (_actuel(nom) or _depuis_etat(nom) or _depuis_normal(nom)
            or _depuis_dossiers(nom))


def completer_path():
    """Ajoute au PATH de CE processus (et de ce qu'il lance), à la fin, les
    dossiers de Browse et de Hex : les commandes « browse … » et « hex … »
    restent les mêmes partout. Le PATH de Windows n'est pas touché."""
    parties = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    connus = {os.path.normcase(p.rstrip("\\/")) for p in parties}
    for nom in ("browse", "hex"):
        trouve = chemin(nom)
        dossier = os.path.dirname(trouve) if trouve else ""
        if dossier and os.path.normcase(dossier) not in connus:
            parties.append(dossier)
            connus.add(os.path.normcase(dossier))
            os.environ["PATH"] = os.pathsep.join(parties)


def etat():
    """Les 9 outils pour la page Paramètres > Outils : Prêt ou Manque,
    avec l'usage en une phrase. Lecture seule."""
    resultat = []
    for nom, info in OUTILS.items():
        trouve = chemin(nom)
        resultat.append({
            "id": nom,
            "nom": info["nom"],
            "usage": info["usage"],
            "pret": trouve is not None,
            "etat": "Prêt" if trouve else "Manque",
            "chemin": trouve or "",
        })
    return resultat


def phrase_manquant(nom):
    """« Il manque <nom>, qui sert à <usage> » pour SAM."""
    info = OUTILS.get(nom)
    if not info:
        return ""
    return f"Il manque {info['nom']}, qui sert à {info['usage']}"


def main(argv=None):
    """CLI lecture seule : etat / chemin <id>. Toute autre commande —
    écrire, installer, lancer — est refusée ici même."""
    argv = sys.argv[1:] if argv is None else argv
    if argv == ["etat"]:
        print(json.dumps({"outils": etat()}, ensure_ascii=False))
        return 0
    if len(argv) == 2 and argv[0] == "chemin" and argv[1] in OUTILS:
        print(json.dumps({"id": argv[1], "chemin": chemin(argv[1]) or ""},
                         ensure_ascii=False))
        return 0
    print(json.dumps(
        {"erreur": "lecture seule : etat, ou chemin <id> "
                   f"({', '.join(OUTILS)})"}, ensure_ascii=False))
    return 2


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    sys.exit(main())
