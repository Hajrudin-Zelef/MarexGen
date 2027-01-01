"""Python gardé en mémoire (lot 19-44).

Avant, chaque clic dans Documents, Agenda, Notes, Prix ou Tableur lançait un
Python neuf : presque tout le temps passait à le démarrer. Celui-ci charge les
mêmes modules une fois, puis appelle leur ``main()`` à la demande.

Une demande par ligne sur stdin, une réponse par ligne sur stdout (JSON). Une
seule à la fois : c'est l'app (app_python_rapide.go) qui choisit les commandes
courtes et reprend l'ancienne méthode si ce service est occupé ou arrêté.
Il s'arrête avec l'app, même tuée d'un coup : stdin fermé, ou app disparue
(vu sous Windows : stdin peut rester ouvert, tenu par un autre programme).
"""
import importlib
import io
import json
import os
import sys
import threading
import time

MODULES = ("documents", "agenda", "notes", "prix", "tableur_service")
# La clé de l'appli ne reste jamais dans l'environnement du processus : un
# autre programme pourrait l'y lire. Elle arrive avec la demande et n'est
# visible que de Python, le temps de l'appel.
VARIABLES = ("MAREXGEN_CLE_APPLI",)


def _poser(nom, valeur):
    """Change os.environ sans toucher à l'environnement du système."""
    donnees = os.environ._data
    cle = os.environ.encodekey(nom)
    if valeur is None:
        donnees.pop(cle, None)
    else:
        donnees[cle] = os.environ.encodevalue(valeur)


def executer(demande):
    """Appelle main() comme le ferait la ligne de commande."""
    module = demande.get("module")
    if module not in MODULES:
        return {"code": 2, "sortie": ""}
    variables = demande.get("env") or {}
    entree = io.BytesIO((demande.get("entree") or "").encode("utf-8"))
    sortie = io.BytesIO()
    avant = sys.stdin, sys.stdout
    try:
        for nom in VARIABLES:
            _poser(nom, variables.get(nom) or None)
        sys.stdin = io.TextIOWrapper(entree, encoding="utf-8")
        sys.stdout = io.TextIOWrapper(
            sortie, encoding="utf-8", errors="replace", newline="")
        try:
            code = importlib.import_module(module).main(
                [str(a) for a in demande.get("args") or []])
        except SystemExit as e:
            code = e.code
        sys.stdout.flush()
        texte = sortie.getvalue().decode("utf-8", errors="replace")
    finally:
        sys.stdin, sys.stdout = avant
        for nom in VARIABLES:
            _poser(nom, None)
    if code is None:
        code = 0
    return {"code": code if isinstance(code, int) else 1, "sortie": texte}


def _canaux():
    """(lecture, écriture) réservées au service : un module ou un programme
    lancé par lui ne peut ni lire une demande ni abîmer une réponse."""
    lecture = os.fdopen(os.dup(0), "rb")
    ecriture = os.fdopen(os.dup(1), "wb")
    rien = os.open(os.devnull, os.O_RDWR)
    os.dup2(rien, 0)
    os.dup2(rien, 1)
    os.close(rien)
    return lecture, ecriture


def _attendre_fin(pid):
    """Rend la main quand le processus pid n'existe plus."""
    if os.name == "nt":
        import ctypes
        noyau = ctypes.WinDLL("kernel32", use_last_error=True)
        noyau.OpenProcess.restype = ctypes.c_void_p
        noyau.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        synchroniser, sans_fin = 0x00100000, 0xFFFFFFFF
        poignee = noyau.OpenProcess(synchroniser, False, pid)
        if poignee:
            noyau.WaitForSingleObject(poignee, sans_fin)
        return      # introuvable : déjà parti
    while True:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        except OSError:
            pass
        time.sleep(1)


def _suivre_app(travail):
    """Arrêt avec l'app, après la commande en cours (20 s au plus)."""
    try:
        pid = int(os.environ.get("MAREXGEN_PID", ""))
    except ValueError:
        return
    _attendre_fin(pid)
    travail.acquire(timeout=20)
    os._exit(0)


def main():
    lecture, ecriture = _canaux()
    travail = threading.Lock()
    threading.Thread(target=_suivre_app, args=(travail,), daemon=True).start()

    def repondre(objet):
        ecriture.write(json.dumps(objet).encode("ascii") + b"\n")
        ecriture.flush()

    for nom in MODULES:
        try:
            importlib.import_module(nom)
        except Exception:   # un module abîmé ne prive pas des autres
            pass
    repondre({"pret": True})
    while True:
        ligne = lecture.readline()
        if not ligne:
            return 0
        with travail:
            try:
                reponse = executer(json.loads(ligne))
            except Exception as e:   # jamais de trace : le nom de l'erreur suffit
                reponse = {"code": 1, "sortie": "", "panne": type(e).__name__}
        repondre(reponse)


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    sys.exit(main())
