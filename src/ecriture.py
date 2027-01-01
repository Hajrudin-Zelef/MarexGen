"""La seule façon d'écrire un fichier de données en Python (lot 19-45).

L'ancien fichier ou le nouveau, jamais un mélange, même si le courant saute :
temporaire unique du même dossier, vidé sur le disque, puis renommé. Windows
refuse le renommage tant qu'un lecteur ou l'antivirus tient le fichier, d'où
quelques essais. Équivalent Go : win/socle (EcrireAtomique).
"""
import json
import os
import tempfile
import time

ESSAIS = 5
PAUSE = 0.1


def ecrire_atomique(chemin, contenu):
    """contenu : octets, ou texte (UTF-8, fins de ligne telles quelles)."""
    if isinstance(contenu, str):
        contenu = contenu.encode("utf-8")
    chemin = os.fspath(chemin)
    dossier = os.path.dirname(chemin) or "."
    os.makedirs(dossier, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".marexgen-", suffix=".tmp", dir=dossier)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(contenu)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:     # dossier réseau sans fsync : on continue
                pass
        for essai in range(1, ESSAIS + 1):
            try:
                os.replace(tmp, chemin)
                return
            except PermissionError:
                if essai == ESSAIS:
                    raise
                time.sleep(PAUSE)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def ecrire_json(chemin, objet, **options):
    """JSON sérialisé AVANT d'ouvrir le fichier : un objet refusé n'y touche pas."""
    options.setdefault("ensure_ascii", False)
    ecrire_atomique(chemin, json.dumps(objet, **options))
