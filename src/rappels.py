"""Rappels de l'utilisateur (lot 12, repris par l'agenda au lot 18-4 A).

Depuis le lot 18-4 A, un rappel est une échéance de l'agenda
(``<données>/agenda/agenda.json``, origine « rappel ») ; les anciens
rappels de ``rappels.json`` y sont repris sans perte, avec sauvegarde
(``agenda/sauvegarde-anciens/``). Cette classe garde l'ancienne API :
panneau Rappels, ligne de commande de l'agent et résumé du matin
marchent comme avant. La surveillance reste ``win/rappels.go`` (un seul
moteur) ; les rappels déjà affichés sont notés dans
``rappels-faits.json`` / ``agenda/agenda-faits.json``.

    python rappels.py ajouter "2026-12-23 15:00" "Appeler le client" [--dossier D]
    python rappels.py lister [--dossier D]
    python rappels.py supprimer <id> [--dossier D]
"""

import argparse
import json
import os
import re
import secrets
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timedelta

TEXTE_MAX = 300
RAPPELS_MAX = 500
GARDE_JOURS = 7          # rappels passés gardés une semaine (liste, résumé)
VERROU_ESSAIS = 100
VERROU_PAUSE = 0.02
VERROU_PERIME = 10.0     # un verrou plus vieux est celui d'un processus mort


class ErreurRappel(ValueError):
    """Erreur destinée à l'utilisateur ou à l'agent (message en français)."""


def maintenant_local():
    return datetime.now().astimezone()


def lire_quand(texte, maintenant=None):
    """« AAAA-MM-JJ HH:MM » (ou avec T, secondes facultatives) ou « HH:MM » /
    « 15h » / « 15h30 » pour aujourd'hui. Heure locale du PC. Refuse une
    heure déjà passée."""
    maintenant = maintenant or maintenant_local()
    if not isinstance(texte, str) or not texte.strip():
        raise ErreurRappel("date et heure du rappel manquantes")
    brut = texte.strip()
    quand = None
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})[ T](\d{1,2})[:h](\d{2})(?::(\d{2}))?", brut)
    if m:
        a, mo, j, h, mi, s = m.groups()
        try:
            quand = datetime(int(a), int(mo), int(j), int(h), int(mi), int(s or 0))
        except ValueError as e:
            raise ErreurRappel(f"date invalide : {brut}") from e
    else:
        m = re.fullmatch(r"(\d{1,2})\s*[:h]\s*(\d{2})?", brut.lower())
        if not m:
            raise ErreurRappel(f"format de date non compris : {brut} "
                               "(attendu « AAAA-MM-JJ HH:MM » ou « HH:MM »)")
        h, mi = int(m.group(1)), int(m.group(2) or 0)
        if h > 23 or mi > 59:
            raise ErreurRappel(f"heure invalide : {brut}")
        quand = maintenant.replace(tzinfo=None, hour=h, minute=mi, second=0, microsecond=0)
    quand = quand.astimezone()   # heure locale du PC (changements d'heure compris)
    if quand <= maintenant:
        raise ErreurRappel(f"l'heure {quand.strftime('%d/%m/%Y %H:%M')} est déjà passée")
    return quand


def nettoyer_texte(texte):
    if not isinstance(texte, str):
        raise ErreurRappel("texte du rappel invalide")
    texte = " ".join(texte.split())[:TEXTE_MAX]
    if not texte:
        raise ErreurRappel("texte du rappel vide")
    return texte


@contextmanager
def verrou_fichier(chemin):
    """Verrou inter-processus <chemin>.lock (O_EXCL), même protocole côté Go."""
    os.makedirs(os.path.dirname(chemin) or ".", exist_ok=True)
    verrou = chemin + ".lock"
    for _ in range(VERROU_ESSAIS):
        try:
            fd = os.open(verrou, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            break
        except FileExistsError:
            try:
                if time.time() - os.path.getmtime(verrou) > VERROU_PERIME:
                    os.remove(verrou); continue
            except OSError:
                pass
            time.sleep(VERROU_PAUSE)
    else:
        raise ErreurRappel("fichier occupé par une autre écriture, réessaie")
    try:
        yield
    finally:
        try:
            os.remove(verrou)
        except OSError:
            pass


class Rappels:
    def __init__(self, dossier):
        self.dossier = dossier
        self.chemin = os.path.join(dossier, "rappels.json")
        self.chemin_faits = os.path.join(dossier, "rappels-faits.json")

    # ── verrou inter-processus ──
    def _verrouiller(self):
        return verrou_fichier(self.chemin)

    # ── lecture ──
    def _lire(self):
        try:
            with open(self.chemin, encoding="utf-8") as f:
                brut = json.load(f)
        except FileNotFoundError:
            return []
        except (OSError, ValueError) as e:
            # Jamais écrasé en silence : mis de côté, l'erreur remonte une fois.
            try:
                os.replace(self.chemin, f"{self.chemin}.illisible-{int(time.time())}")
            except OSError:
                pass
            raise ErreurRappel(f"rappels.json illisible, mis de côté : {e}") from e
        rappels = []
        for r in brut if isinstance(brut, list) else []:
            if not isinstance(r, dict):
                continue
            try:
                quand = datetime.fromisoformat(str(r.get("quand")))
                if quand.tzinfo is None:
                    quand = quand.astimezone()
                rappels.append({"id": str(r["id"])[:32], "quand": quand.isoformat(timespec="seconds"),
                                "texte": nettoyer_texte(r.get("texte"))})
            except (KeyError, ValueError, TypeError):
                continue
        return rappels

    def _faits(self):
        try:
            with open(self.chemin_faits, encoding="utf-8") as f:
                faits = json.load(f)
            return set(faits) if isinstance(faits, list) else set()
        except (OSError, ValueError):
            return set()

    def _ecrire(self, rappels):
        tmp = f"{self.chemin}.{secrets.token_hex(4)}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(rappels, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        for essai in range(4):
            try:
                os.replace(tmp, self.chemin)
                return
            except PermissionError:
                if essai == 3:
                    os.remove(tmp)
                    raise
                time.sleep(0.1)

    def _modifier(self, changement, maintenant=None):
        maintenant = maintenant or maintenant_local()
        with verrou_fichier(self.chemin):
            rappels = self._lire()
            resultat = changement(rappels)
            limite = maintenant - timedelta(days=GARDE_JOURS)
            rappels[:] = [r for r in rappels if datetime.fromisoformat(r["quand"]) >= limite]
            rappels.sort(key=lambda r: r["quand"])
            self._ecrire(rappels)
            return resultat

    # ── API (lot 18-4 A : adossée à l'agenda) ──
    def _agenda(self):
        import agenda as module_agenda
        magasin = module_agenda.Agenda(self.dossier)
        magasin.reprendre_anciens()
        return magasin

    def _faits_agenda(self):
        chemin = os.path.join(self.dossier, "agenda", "agenda-faits.json")
        try:
            with open(chemin, encoding="utf-8") as f:
                faits = json.load(f)
            return set(faits) if isinstance(faits, list) else set()
        except (OSError, ValueError):
            return set()

    def lister(self):
        """Tous les rappels triés par date, avec ``fait`` (bulle déjà
        affichée par l'app). Anciens rappels pas encore repris inclus."""
        faits = self._faits()
        faits_agenda = self._faits_agenda()
        agenda = self._agenda()
        rappels = []
        vus = agenda.rappels_repris()
        for e in agenda.elements():
            if e.get("origine") not in ("rappel", "ancien-rappel"):
                continue
            if e.get("repetition"):
                continue
            fait = e["statut"] == "fait" or e["id"] in faits or any(
                f.startswith(e["id"] + "|") for f in faits_agenda)
            rappels.append({"id": e["id"], "quand": e["debut"],
                            "texte": e["titre"], "fait": fait})
            vus.add(e["id"].removeprefix("ancien-rappel-"))
        for r in self._lire():  # legacy pas encore repris (ou réapparu)
            if r["id"] not in vus:
                rappels.append(dict(r, fait=r["id"] in faits))
        rappels.sort(key=lambda r: r["quand"])
        return rappels

    def ajouter(self, quand, texte, maintenant=None):
        maintenant = maintenant or maintenant_local()
        if not isinstance(quand, datetime):
            quand = lire_quand(quand, maintenant)
        elif quand <= maintenant:
            raise ErreurRappel(
                f"l'heure {quand.strftime('%d/%m/%Y %H:%M')} est déjà passée")
        texte = nettoyer_texte(texte)
        with verrou_fichier(self.chemin):
            agenda = self._agenda()
            if len(agenda.elements()) >= 5000:
                raise ErreurRappel("trop de rappels (5000 au plus)")
            element = agenda.ecrire({
                "genre": "echeance", "titre": texte,
                "debut": quand.isoformat(timespec="seconds"),
                "duree_minutes": 0, "rappels": [{"minutes": 0}],
                "origine": "rappel",
            })
        return {"id": element["id"], "quand": element["debut"],
                "texte": element["titre"]}

    def supprimer(self, rid):
        with verrou_fichier(self.chemin):
            agenda = self._agenda()
            if any(e["id"] == rid and e.get("origine") in (
                    "rappel", "ancien-rappel") for e in agenda.elements()):
                agenda.supprimer(rid)
                return True
            # Ancien rappel pas encore repris : retrait du fichier legacy
            # (déjà sous le verrou de rappels.json).
            rappels = self._lire()
            restants = [r for r in rappels if r["id"] != rid]
            if len(restants) == len(rappels):
                raise ErreurRappel("rappel inconnu")
            self._ecrire(restants)
            return True

    def du_jour(self, maintenant):
        """« HH:MM texte » des rappels du jour (résumé du matin)."""
        jour = maintenant.date()
        sortie = []
        for r in self.lister():
            quand = datetime.fromisoformat(r["quand"]).astimezone(maintenant.tzinfo)
            if quand.date() == jour:
                sortie.append(f"{quand.strftime('%H:%M')} {r['texte']}")
        return sortie


def dossier_par_defaut():
    dossier = os.environ.get("MAREXGEN_APP", "").strip() \
        or os.environ.get("MAREXGEN_DATA", "").strip() or "data"
    return os.path.abspath(dossier)


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:       # noqa
        pass
    commun = argparse.ArgumentParser(add_help=False)
    commun.add_argument("--dossier", default=None)
    analyseur = argparse.ArgumentParser(description="Rappels MarexGen")
    sous = analyseur.add_subparsers(dest="commande", required=True)
    a = sous.add_parser("ajouter", parents=[commun])
    a.add_argument("quand")
    a.add_argument("texte")
    sous.add_parser("lister", parents=[commun])
    s = sous.add_parser("supprimer", parents=[commun])
    s.add_argument("id")
    args = analyseur.parse_args(argv)
    dossier = args.dossier or dossier_par_defaut()
    store = Rappels(dossier)
    try:
        if args.commande == "ajouter":
            r = store.ajouter(args.quand, args.texte)
            quand = datetime.fromisoformat(r["quand"])
            print(f"Rappel enregistré pour le {quand.strftime('%d/%m/%Y à %H:%M')} : {r['texte']}")
        elif args.commande == "supprimer":
            store.supprimer(args.id)
            print("Rappel supprimé.")
        else:
            rappels = store.lister()
            if not rappels:
                print("Aucun rappel.")
            for r in rappels:
                quand = datetime.fromisoformat(r["quand"])
                etat = "fait" if r["fait"] else "à venir"
                print(f"{r['id']}  {quand.strftime('%d/%m/%Y %H:%M')}  ({etat})  {r['texte']}")
    except ErreurRappel as e:
        print(f"Erreur : {e}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
