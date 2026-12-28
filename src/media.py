"""Lot 14k : outil média de SAM (chercher, VLC, MPC).

    python media.py chercher "<bout de nom>" [--genre video|audio]
    python media.py vlc "<chemin>"
    python media.py mpc "<chemin>"
    python media.py vlc-pause | vlc-lecture | vlc-stop | vlc-plein-ecran
    python media.py vlc-avance <secondes>   (négatif = recul)
    python media.py vlc-volume <0 à 100>
    python media.py vlc-etat
    python media.py disponible              (VLC/MPC présents ?)

Une seule ligne JSON sur stdout (UTF-8, newline=""), erreurs courtes, jamais
de mot de passe VLC dans la sortie. Réutilise les règles de chemins et le
dossier de données de fichiers.py.
"""

import argparse
import base64
import json
import os
import secrets
import shutil
import socket
import stat
import subprocess
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

import contenu_interdit
import fichiers
import outils
from fichiers import Erreur

EXT_VIDEO = {"mp4", "m4v", "webm", "mov", "mkv", "avi", "wmv"}
EXT_AUDIO = {"mp3", "m4a", "aac", "wav", "ogg", "opus", "flac", "wma"}
EXT_PLAYLIST = fichiers.EXT_LISTES_LECTURE
EXT_MEDIA = EXT_VIDEO | EXT_AUDIO

DUREE_MAX_RECHERCHE = 10.0
MAX_RESULTATS = 20
PROFONDEUR_MAX = 6
VOLUME_VLC_100 = 256            # l'interface HTTP de VLC compte 256 pour 100 %
CREATE_NO_WINDOW = 0x08000000

_COMMANDES_NON_ECRITURE = {
    "chercher", "vlc", "mpc", "vlc-pause", "vlc-lecture", "vlc-stop",
    "vlc-plein-ecran", "vlc-avance", "vlc-volume", "vlc-etat", "disponible",
}


def _extension(chemin):
    base = os.path.basename(str(chemin).replace("\\", "/")).lower().rstrip(". ")
    return os.path.splitext(base)[1].lstrip(".")


def genre_media(chemin):
    ext = _extension(chemin)
    if ext in EXT_VIDEO:
        return "video"
    if ext in EXT_AUDIO:
        return "audio"
    return ""


def valider_media(chemin):
    """Refus de fichiers.py (réseau, protégé, flux…) + média seulement, sans
    liste de lecture, fichier régulier existant. Retourne le chemin réel."""
    fichiers.verifier_chemin_brut(chemin)
    reel = fichiers._resoudre_et_verifier(str(chemin))
    fichiers.verifier_chemin_brut(reel)
    if _extension(reel) in EXT_PLAYLIST:
        raise Erreur("liste de lecture refusée")
    if _extension(reel) not in EXT_MEDIA:
        raise Erreur("format média non pris en charge")
    if contenu_interdit.media_interdit(reel):
        raise Erreur("contenu interdit : lecture refusée")
    try:
        st = os.stat(reel)
    except FileNotFoundError:
        raise Erreur("fichier introuvable")
    except OSError:
        raise Erreur("fichier illisible")
    if not stat.S_ISREG(st.st_mode):
        raise Erreur("fichier refusé")
    return os.path.abspath(reel)


# ── dossiers de l'utilisateur ───────────────────────────────────────────────
_GUID_DOSS = {
    "Videos": "18989B1D-99B5-455B-841C-AB7C74E4DDFC",
    "Music": "4BD8D571-6D19-48D3-BE97-422220080E43",
    "Downloads": "374DE290-123F-4565-9164-39C4925E467B",
    "Desktop": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641",
}
_NOMS_DOSS = ("Videos", "Music", "Downloads", "Desktop",
              "Vidéos", "Musique", "Téléchargements", "Bureau")


def _dossier_connu_windows(guid):
    if os.name != "nt":
        return None
    try:
        import ctypes
        import uuid
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [
                ("Data1", wintypes.DWORD),
                ("Data2", wintypes.WORD),
                ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8),
            ]

        buf = (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(guid).bytes_le)
        g = GUID.from_buffer(buf)
        p = ctypes.c_wchar_p()
        res = ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(p))
        if res == 0 and p.value:
            chemin = p.value
            ctypes.windll.ole32.CoTaskMemFree(p)
            return chemin
    except Exception:
        return None
    return None


def dossiers_recherche():
    """Vrais dossiers Vidéos, Musique, Téléchargements, Bureau (Windows :
    SHGetKnownFolderPath, donc OneDrive/redirections comprises ; ailleurs et en
    repli : HOME + OneDrive)."""
    trouves = []
    if os.name == "nt":
        for guid in _GUID_DOSS.values():
            chemin = _dossier_connu_windows(guid)
            if chemin:
                trouves.append(chemin)
    bases = [os.path.expanduser("~")]
    for cle in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        valeur = os.environ.get(cle, "").strip()
        if valeur:
            bases.append(valeur)
    for base in bases:
        for nom in _NOMS_DOSS:
            trouves.append(os.path.join(base, nom))
    vus, uniques = set(), []
    for chemin in trouves:
        try:
            absolu = os.path.abspath(chemin)
            cle = os.path.normcase(absolu)
        except OSError:
            continue
        if cle in vus:
            continue
        vus.add(cle)
        if os.path.isdir(absolu) and not os.path.islink(absolu):
            uniques.append(absolu)
    return uniques


def _normaliser(texte):
    texte = unicodedata.normalize("NFKD", str(texte))
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    return texte.casefold().strip()


def _nom_protege_dossier(nom):
    n = _normaliser(nom)
    return n.startswith(".") or n in {"secrets", "$recycle.bin", "system volume information", "appdata"}


def _est_lien(entry):
    try:
        if entry.is_symlink():
            return True
        if hasattr(entry, "is_junction"):
            try:
                if entry.is_junction():
                    return True
            except OSError:
                return True
    except OSError:
        return True
    if os.name == "nt":
        try:
            st = entry.stat(follow_symlinks=False)
            # Un fichier OneDrive est aussi un « reparse point » : seuls ceux qui
            # renvoient ailleurs (bit « name surrogate ») sont des liens.
            if getattr(st, "st_file_attributes", 0) & 0x400 \
                    and getattr(st, "st_reparse_tag", 0) & 0x20000000:
                return True
        except OSError:
            return True
    return False


def chercher(requete, genre=None, dossiers=None):
    """Recherche insensible aux accents et à la casse, mots dans le désordre.
    Retourne (resultats, tronque) ; 20 plus récents au plus, 6 niveaux max."""
    if genre is not None and genre not in ("video", "audio"):
        raise Erreur("genre inconnu (video ou audio)")
    mots = [m for m in _normaliser(requete).split() if m]
    if not mots:
        raise Erreur("recherche vide")
    if contenu_interdit.media_interdit(requete):
        raise Erreur("contenu interdit : recherche refusée")
    racines = dossiers_recherche() if dossiers is None else list(dossiers)
    fin = time.monotonic() + float(DUREE_MAX_RECHERCHE)
    tronque = False
    candidats = []  # (mtime, chemin, nom, taille)
    for racine in racines:
        if not os.path.isdir(racine):
            continue
        pile = [(racine, 1)]
        while pile:
            if time.monotonic() > fin:
                tronque = True
                pile.clear()
                break
            dossier, profondeur = pile.pop()
            try:
                entrees = list(os.scandir(dossier))
            except OSError:
                continue
            for entry in entrees:
                if time.monotonic() > fin:
                    tronque = True
                    break
                if _est_lien(entry):
                    continue
                nom = entry.name
                if entry.is_dir(follow_symlinks=False):
                    if profondeur < PROFONDEUR_MAX and not _nom_protege_dossier(nom):
                        pile.append((entry.path, profondeur + 1))
                    continue
                if not entry.is_file(follow_symlinks=False):
                    continue
                if fichiers.est_protege(entry.path) or fichiers.est_liste_lecture(nom):
                    continue
                g = genre_media(nom)
                if g is None or g == "":
                    continue
                if genre is not None and g != genre:
                    continue
                nom_norm = _normaliser(nom)
                if not all(m in nom_norm for m in mots):
                    continue
                if contenu_interdit.media_interdit(entry.path):
                    continue
                try:
                    st = entry.stat(follow_symlinks=False)
                except OSError:
                    continue
                if not stat.S_ISREG(st.st_mode):
                    continue
                candidats.append((st.st_mtime, os.path.abspath(entry.path), nom, st.st_size))
    if len(candidats) > MAX_RESULTATS:
        tronque = True
    candidats.sort(key=lambda x: (-x[0], x[1].casefold()))
    resultats = []
    for mtime, chemin, nom, taille in candidats[:MAX_RESULTATS]:
        resultats.append({
            "chemin": chemin,
            "nom": nom,
            "taille": taille,
            "date": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(mtime)),
        })
    return resultats, tronque


def _sortie_recherche(resultats, tronque):
    """Une ligne sous fichiers.MORCEAU : au-delà, SAM ne verrait que la fin."""
    resultats = list(resultats)
    while True:
        ligne = json.dumps({"resultats": resultats, "tronque": tronque}, ensure_ascii=False)
        if len(ligne) <= fichiers.MORCEAU or not resultats:
            return ligne
        resultats.pop()
        tronque = True


# ── VLC / MPC : découverte ──────────────────────────────────────────────────
def _registre_windows(cle, valeur):
    if os.name != "nt":
        return None
    try:
        import winreg
    except ImportError:
        return None
    vues = [winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY]
    for ruche in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for vue in vues:
            try:
                with winreg.OpenKey(ruche, cle, 0, winreg.KEY_READ | vue) as k:
                    val, _ = winreg.QueryValueEx(k, valeur)
                    if isinstance(val, str) and val.strip():
                        return val.strip()
            except OSError:
                continue
    return None


def _program_files(*relatifs):
    for var in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"):
        base = os.environ.get(var, "").strip()
        if not base:
            continue
        for rel in relatifs:
            candidat = os.path.join(base, *rel)
            if os.path.isfile(candidat):
                return candidat
    return None


def _vlc_actuel():
    """Façon actuelle de trouver VLC (registre, Program Files, PATH),
    inchangée et prioritaire : outils.chemin l'essaie en premier."""
    if os.name == "nt":
        install = _registre_windows(r"SOFTWARE\VideoLAN\VLC", "InstallDir")
        if install:
            for nom in ("vlc.exe", "vlc"):
                candidat = os.path.join(install, nom)
                if os.path.isfile(candidat):
                    return candidat
        # Le registre 32 bits passe aussi par WOW6432Node selon la vue.
        for cle in (r"SOFTWARE\VideoLAN\VLC", r"SOFTWARE\WOW6432Node\VideoLAN\VLC"):
            install = _registre_windows(cle, "InstallDir")
            if install:
                candidat = os.path.join(install, "vlc.exe")
                if os.path.isfile(candidat):
                    return candidat
    pf = _program_files(("VideoLAN", "VLC", "vlc.exe"), ("VideoLAN", "VLC", "vlc"))
    if pf:
        return pf
    return shutil.which("vlc")


def _mpc_actuel():
    """Façon actuelle de trouver MPC-HC/BE, inchangée et prioritaire."""
    if os.name == "nt":
        for cle in (r"SOFTWARE\MPC-HC\MPC-HC", r"SOFTWARE\WOW6432Node\MPC-HC\MPC-HC",
                    r"SOFTWARE\MPC-BE\MPC-BE", r"SOFTWARE\WOW6432Node\MPC-BE\MPC-BE"):
            for valeur in ("ExePath", "InstallDir"):
                val = _registre_windows(cle, valeur)
                if not val:
                    continue
                candidat = val if val.lower().endswith(".exe") else os.path.join(val, "mpc-hc64.exe")
                if os.path.isfile(candidat):
                    return candidat
    pf = _program_files(
        ("MPC-HC", "mpc-hc64.exe"), ("MPC-HC", "mpc-hc.exe"),
        ("MPC-BE x64", "mpc-be64.exe"), ("MPC-BE", "mpc-be.exe"),
        ("MPC-HC64", "mpc-hc64.exe"), ("MPC-BE64", "mpc-be64.exe"))
    if pf:
        return pf
    for nom in ("mpc-hc64", "mpc-hc", "mpc-be64", "mpc-be"):
        trouve = shutil.which(nom)
        if trouve:
            return trouve
    return None


def chemin_vlc():
    # Lot 19-2 : façon actuelle d'abord (_vlc_actuel), puis l'état
    # partagé et les dossiers Outils (outils.py, lecture seule).
    return outils.chemin("vlc")


def chemin_mpc():
    return outils.chemin("mpc-hc")


# ── VLC : état, lancement, HTTP ─────────────────────────────────────────────
def dossier_media():
    return os.path.join(fichiers._dossier_donnees(), "media")


def chemin_etat_vlc():
    return os.path.join(dossier_media(), "vlc.json")


def _lire_etat_vlc():
    chemin = chemin_etat_vlc()
    try:
        with open(chemin, "r", encoding="utf-8") as f:
            etat = json.load(f)
        port = int(etat["port"])
        pid = int(etat["pid"])
        mdp = str(etat["mot_de_passe"])
        if not (0 < port < 65536) or not mdp:
            raise ValueError
        return {"port": port, "pid": pid, "mot_de_passe": mdp}
    except FileNotFoundError:
        raise Erreur("VLC n'est pas ouvert (lance-le d'abord avec vlc)")
    except Exception:
        raise Erreur("état VLC illisible (relance VLC avec vlc)")


def _ecrire_etat_vlc(etat):
    dossier = dossier_media()
    try:
        os.makedirs(dossier, mode=0o700, exist_ok=True)
    except OSError:
        raise Erreur("dossier des médias inaccessible")
    tmp = os.path.join(dossier, f".vlc-{secrets.token_hex(6)}.tmp")
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(etat, f, ensure_ascii=False)
        os.replace(tmp, chemin_etat_vlc())
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise Erreur("état VLC non enregistrable")


def _pid_vivant(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
            if not handle:
                return False
            try:
                code = ctypes.c_ulong()
                if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                    return False
                return code.value == 259  # STILL_ACTIVE
            finally:
                kernel32.CloseHandle(handle)
        except Exception:
            return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _requete_vlc(etat, commande=None, params=None, timeout=3.0):
    chemin = "/requests/status.xml"
    requete = {"command": commande}
    if params:
        requete.update(params)
    url = f"http://127.0.0.1:{etat['port']}{chemin}"
    if commande:
        url += "?" + urllib.parse.urlencode(requete)
    req = urllib.request.Request(url)
    jeton = base64.b64encode(f":{etat['mot_de_passe']}".encode("utf-8")).decode("ascii")
    req.add_header("Authorization", "Basic " + jeton)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as rep:
            return rep.read(4 * 1024 * 1024)
    except Exception:
        # Message générique : jamais l'URL complète ni le mot de passe.
        raise Erreur("VLC ne répond pas (fermé ?)")


def _etat_pret():
    etat = _lire_etat_vlc()
    if not _pid_vivant(etat["pid"]):
        raise Erreur("VLC est fermé")
    return etat


def _port_libre():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]
    finally:
        s.close()


def _sans_console(kwargs):
    if os.name == "nt":
        kwargs["creationflags"] = CREATE_NO_WINDOW
    return kwargs


def _lancer_vlc(reel):
    exe = chemin_vlc()
    if not exe:
        raise Erreur("VLC introuvable")
    uri = Path(reel).as_uri()
    # VLC de MarexGen déjà ouvert : on lui passe le fichier plutôt que d'en
    # lancer un second. Sinon : nouveau port + mot de passe aléatoire.
    try:
        etat = _etat_pret()
        _requete_vlc(etat, "in_play", {"input": uri})
        return {"ok": True, "chemin": reel, "reutilise": True}
    except Erreur:
        pass
    port = _port_libre()
    mdp = secrets.token_urlsafe(18)
    args = [
        exe,
        "--no-one-instance",    # sinon un VLC déjà ouvert prend le fichier, hors commande
        "--extraintf=http",
        "--http-host=127.0.0.1",
        f"--http-port={port}",
        f"--http-password={mdp}",
        uri,
    ]
    options = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, close_fds=True)
    _sans_console(options)
    try:
        proc = subprocess.Popen(args, **options)
    except OSError:
        raise Erreur("VLC n'a pas pu être lancé")
    _ecrire_etat_vlc({"pid": proc.pid, "port": port, "mot_de_passe": mdp})
    return {"ok": True, "chemin": reel}


def _cmd_vlc(chemin):
    reel = valider_media(chemin)
    return json.dumps(_lancer_vlc(reel), ensure_ascii=False)


def _cmd_mpc(chemin):
    reel = valider_media(chemin)
    exe = chemin_mpc()
    if not exe:
        if chemin_vlc():
            raise Erreur("MPC introuvable — utilise « Ouvrir avec »")
        raise Erreur("ni VLC ni MPC installé — utilise « Ouvrir avec »")
    options = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, close_fds=True)
    _sans_console(options)
    try:
        subprocess.Popen([exe, reel], **options)
    except OSError:
        raise Erreur("MPC n'a pas pu être lancé")
    return json.dumps({"ok": True, "chemin": reel, "programme": "mpc"}, ensure_ascii=False)


def _texte_xml(racine, nom):
    for elem in racine.iter():
        balise = elem.tag.split("}", 1)[-1]
        if balise == nom:
            return (elem.text or "").strip()
    return ""


def _entier_xml(racine, nom, defaut=0):
    try:
        return int(float(_texte_xml(racine, nom)))
    except (TypeError, ValueError):
        return defaut


def _cmd_vlc_etat():
    etat = _etat_pret()
    corps = _requete_vlc(etat)
    try:
        racine = ET.fromstring(corps)
    except ET.ParseError:
        raise Erreur("réponse VLC illisible")
    sortie = {
        "ok": True,
        "ouvert": True,
        "etat": _texte_xml(racine, "state") or "inconnu",
        "temps": _entier_xml(racine, "time"),
        "duree": _entier_xml(racine, "length"),
        "volume": round(_entier_xml(racine, "volume") * 100 / VOLUME_VLC_100),
        "plein_ecran": _texte_xml(racine, "fullscreen") in ("1", "true"),
    }
    return json.dumps(sortie, ensure_ascii=False)


def _cmd_vlc_commande(commande, params=None):
    etat = _etat_pret()
    _requete_vlc(etat, commande, params)
    return json.dumps({"ok": True, "commande": commande}, ensure_ascii=False)


def _cmd_vlc_avance(valeur):
    try:
        secondes = int(str(valeur).strip())
    except ValueError:
        raise Erreur("secondes invalides")
    val = f"+{secondes}" if secondes >= 0 else str(secondes)
    return _cmd_vlc_commande("seek", {"val": val})


def _cmd_vlc_volume(valeur):
    try:
        volume = int(str(valeur).strip())
    except ValueError:
        raise Erreur("volume invalide (0 à 100)")
    if not 0 <= volume <= 100:
        raise Erreur("volume invalide (0 à 100)")
    return _cmd_vlc_commande("volume", {"val": str(round(volume * VOLUME_VLC_100 / 100))})


def _cmd_disponible():
    return json.dumps({"vlc": chemin_vlc() is not None, "mpc": chemin_mpc() is not None})


# ── CLI ─────────────────────────────────────────────────────────────────────
def main(argv=None):
    parseur = argparse.ArgumentParser(prog="media.py")
    sous = parseur.add_subparsers(dest="commande", required=True)
    p_chercher = sous.add_parser("chercher")
    p_chercher.add_argument("requete")
    p_chercher.add_argument("--genre", default=None)
    for nom in ("vlc", "mpc"):
        p = sous.add_parser(nom)
        p.add_argument("chemin")
    for nom in ("vlc-pause", "vlc-lecture", "vlc-stop", "vlc-plein-ecran",
                "vlc-etat", "disponible"):
        sous.add_parser(nom)
    p_avance = sous.add_parser("vlc-avance")
    p_avance.add_argument("secondes")
    p_volume = sous.add_parser("vlc-volume")
    p_volume.add_argument("volume")
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) > 1 and argv[0] == "chercher" and argv[1].startswith("-") \
            and not argv[1].startswith("--genre"):
        argv[1] = " " + argv[1]     # « -clip » est un nom, pas une option
    try:
        args = parseur.parse_args(argv)
    except SystemExit:
        return 2
    try:
        if args.commande == "chercher":
            resultats, tronque = chercher(args.requete, args.genre)
            print(_sortie_recherche(resultats, tronque))
        elif args.commande == "vlc":
            print(_cmd_vlc(args.chemin))
        elif args.commande == "mpc":
            print(_cmd_mpc(args.chemin))
        elif args.commande == "vlc-etat":
            print(_cmd_vlc_etat())
        elif args.commande == "vlc-avance":
            print(_cmd_vlc_avance(args.secondes))
        elif args.commande == "vlc-volume":
            print(_cmd_vlc_volume(args.volume))
        elif args.commande == "disponible":
            print(_cmd_disponible())
        else:
            commandes = {
                "vlc-pause": ("pl_forcepause", None),
                "vlc-lecture": ("pl_forceresume", None),
                "vlc-stop": ("pl_stop", None),
                "vlc-plein-ecran": ("fullscreen", None),
            }
            commande, params = commandes[args.commande]
            print(_cmd_vlc_commande(commande, params))
        return 0
    except Erreur as e:
        print(json.dumps({"erreur": str(e)}, ensure_ascii=False))
        return 1
    except Exception as e:
        # Jamais de traceback ni de détail sensible vers SAM.
        print(json.dumps({"erreur": f"erreur inattendue ({type(e).__name__})"}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="")
    except Exception:
        pass
    try:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    sys.exit(main())
