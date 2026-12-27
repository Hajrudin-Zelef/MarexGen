"""Liste de tâches de l'utilisateur (lot 9) : ``<données>/taches.json``.

Seul l'utilisateur ajoute, coche ou supprime (clics dans l'app) : l'agent peut
seulement PROPOSER une tâche (ligne « TÂCHE PROPOSÉE : … » dans sa réponse),
que l'app n'ajoute qu'au clic sur « Ajouter ».

Écriture atomique (``.tmp`` puis ``os.replace``, retries WinError 5 comme
les sessions). Un fichier illisible n'est jamais écrasé en silence : il est
mis de côté (``taches.json.illisible-<horodatage>``) et l'erreur remonte.
"""

import json
import os
import secrets
import threading
import time
from datetime import date, datetime

TEXTE_MAX = 300
TACHES_MAX = 200
RETRY_REPLACE = 4
RETRY_PAUSE = 0.1


def _maintenant():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def nettoyer_date(valeur):
    """Date facultative d'une tâche (lot 18-4 A) : « AAAA-MM-JJ » ou ISO
    avec décalage ; "" = pas de date. ValueError si illisible."""
    if valeur is None or valeur == "":
        return ""
    if not isinstance(valeur, str):
        raise ValueError("date de tâche invalide")
    valeur = valeur.strip()
    try:
        if len(valeur) == 10:
            return date.fromisoformat(valeur).isoformat()
        quand = datetime.fromisoformat(valeur.replace(" ", "T", 1))
    except ValueError as e:
        raise ValueError(f"date de tâche invalide : {valeur}") from e
    if quand.tzinfo is None:
        quand = quand.astimezone()
    return quand.isoformat(timespec="seconds")


def nettoyer_texte(texte):
    """Une ligne, espaces normalisés, 300 caractères max ; ValueError si vide."""
    if not isinstance(texte, str):
        raise ValueError("texte de tâche invalide")
    texte = " ".join(texte.split())[:TEXTE_MAX]
    if not texte:
        raise ValueError("texte de tâche vide")
    return texte


class Taches:
    def __init__(self, chemin):
        self.chemin = chemin
        self.verrou = threading.Lock()

    # ── lecture ──
    def _lire(self):
        try:
            with open(self.chemin, encoding="utf-8") as f:
                brut = json.load(f)
        except FileNotFoundError:
            return []
        except (OSError, ValueError) as e:
            self._mettre_de_cote()
            raise ValueError(f"taches.json illisible, mis de côté : {e}") from e
        if not isinstance(brut, list):
            self._mettre_de_cote()
            raise ValueError("taches.json illisible (pas une liste), mis de côté")
        taches = []
        for t in brut:
            if not isinstance(t, dict) or not isinstance(t.get("id"), str):
                continue
            try:
                texte = nettoyer_texte(t.get("texte"))
            except ValueError:
                continue
            try:
                date_tache = nettoyer_date(t.get("date"))
            except ValueError:
                date_tache = ""
            taches.append({
                "id": t["id"][:32],
                "texte": texte,
                "fait": bool(t.get("fait", False)),
                "cree": str(t.get("cree") or ""),
                "fait_le": str(t.get("fait_le") or ""),
                "date": date_tache,
            })
        return taches

    def _mettre_de_cote(self):
        try:
            os.replace(self.chemin, f"{self.chemin}.illisible-{int(time.time())}")
        except OSError:
            pass

    def _ecrire(self, taches):
        dossier = os.path.dirname(self.chemin)
        if dossier:
            os.makedirs(dossier, exist_ok=True)
        tmp = f"{self.chemin}.{secrets.token_hex(4)}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(taches, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        for essai in range(RETRY_REPLACE):
            try:
                os.replace(tmp, self.chemin)
                return
            except PermissionError:
                if essai == RETRY_REPLACE - 1:
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
                    raise
                time.sleep(RETRY_PAUSE)

    # ── API ──
    def lister(self):
        """Tâches à faire d'abord (ordre d'ajout), puis les faites."""
        with self.verrou:
            taches = self._lire()
        return [t for t in taches if not t["fait"]] + [t for t in taches if t["fait"]]

    def a_faire(self):
        return [t for t in self.lister() if not t["fait"]]

    def ajouter(self, texte, date_tache=""):
        texte = nettoyer_texte(texte)
        with self.verrou:
            taches = self._lire()
            if any(t["texte"].casefold() == texte.casefold() and not t["fait"] for t in taches):
                return self._trier(taches)  # doublon d'une tâche ouverte : rien
            if len(taches) >= TACHES_MAX:
                # On retire d'abord les plus anciennes tâches faites.
                faites = [t for t in taches if t["fait"]]
                if not faites:
                    raise ValueError(f"trop de tâches ouvertes ({TACHES_MAX} max)")
                taches.remove(faites[0])
            taches.append({"id": secrets.token_hex(4), "texte": texte, "fait": False,
                           "cree": _maintenant(), "fait_le": "",
                           "date": nettoyer_date(date_tache)})
            self._ecrire(taches)
            return self._trier(taches)

    def basculer(self, tid):
        with self.verrou:
            taches = self._lire()
            for t in taches:
                if t["id"] == tid:
                    t["fait"] = not t["fait"]
                    t["fait_le"] = _maintenant() if t["fait"] else ""
                    self._ecrire(taches)
                    return self._trier(taches)
        raise ValueError("tâche inconnue")

    def definir_date(self, tid, date_tache):
        """Pose ou retire (date vide) la date facultative d'une tâche."""
        date_tache = nettoyer_date(date_tache)
        with self.verrou:
            taches = self._lire()
            for t in taches:
                if t["id"] == tid:
                    t["date"] = date_tache
                    self._ecrire(taches)
                    return self._trier(taches)
        raise ValueError("tâche inconnue")

    def supprimer(self, tid):
        with self.verrou:
            taches = self._lire()
            restantes = [t for t in taches if t["id"] != tid]
            if len(restantes) == len(taches):
                raise ValueError("tâche inconnue")
            self._ecrire(restantes)
            return self._trier(restantes)

    @staticmethod
    def _trier(taches):
        return [t for t in taches if not t["fait"]] + [t for t in taches if t["fait"]]
