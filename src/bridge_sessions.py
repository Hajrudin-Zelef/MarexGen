"""Store de sessions persistées du pont MarexGen.

Un fichier JSON par session dans ``data/sessions`` (ou le dossier fourni).
Écriture atomique : tmp unique par écriture (pid + thread), fsync, puis
``os.replace``. Le champ
``session_opencode`` fait partie de la session et est conservé tel quel
à chaque sauvegarde/chargement.
"""

import json
import os
import threading
import time
import uuid
from datetime import datetime, timezone


def identifiant_valide(sid):
    """Id venant de l'IPC (potentiellement hostile) : jamais un chemin."""
    return (isinstance(sid, str) and sid and sid not in (".", "..")
            and os.path.basename(sid) == sid and "/" not in sid and "\\" not in sid)


def _maintenant_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# Retries du replace (retour test Win11) : verrous transitoires de lecteurs/
# sync — 4 tentatives espacées de 100 ms (~300 ms au pire, invisible à l'usage).
RETRY_REPLACE = 4
RETRY_PAUSE = 0.1


class Sessions:
    def __init__(self, dossier: str = "data/sessions"):
        self.dossier = dossier
        os.makedirs(self.dossier, exist_ok=True)

    def creer(self) -> dict:
        """Crée une session vierge (non encore sauvegardée)."""
        now = _maintenant_iso()
        return {
            "id": uuid.uuid4().hex,
            "titre": "",
            "créé": now,
            "modifié": now,
            "messages": [],
            "historique": [],
            "session_opencode": str(uuid.uuid4().hex),
        }

    def _chemin(self, sid: str) -> str:
        return os.path.join(self.dossier, f"{sid}.json")

    def sauver(self, session: dict) -> None:
        """Écrit la session sur disque, atomiquement (.tmp puis os.replace).

        Retour test Win11 (2026-12-02) : ``os.replace`` échoue sur Windows avec
        WinError 5 (Accès refusé) quand un lecteur tient le fichier final —
        rafraîchissement de la liste par l'UI pendant l'écriture — ou qu'un
        sync (OneDrive/antivirus) verrouille un instant. Retries courts sur
        PermissionError absorbent ces verrous transitoires ; l'erreur qui
        persiste remonte (l'événement « checkpoint impossible » reste l'ultime
        filet, jamais un crash muet).
        """
        session["modifié"] = _maintenant_iso()
        cible = self._chemin(session["id"])
        # tmp unique par écriture : renommer() (thread lecteur) et le
        # checkpoint (thread principal) peuvent sauver la même session en
        # parallèle — un tmp partagé se marcherait dessus.
        tmp = f"{cible}.{os.getpid()}.{threading.get_ident()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(session, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())   # durable avant le replace (crash/coupure)
        for essai in range(RETRY_REPLACE):
            try:
                os.replace(tmp, cible)
                return
            except PermissionError:
                if essai == RETRY_REPLACE - 1:
                    raise
                time.sleep(RETRY_PAUSE)

    def lister(self) -> list[dict]:
        """Liste {id, titre, modifié}, triée par modifié décroissant."""
        entrees = []
        for nom in os.listdir(self.dossier):
            if not nom.endswith(".json"):
                continue
            sid = nom[:-5]
            if not identifiant_valide(sid):
                continue
            try:
                with open(os.path.join(self.dossier, nom), encoding="utf-8") as f:
                    session = json.load(f)
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(session, dict) or "id" not in session:
                continue
            if not identifiant_valide(session["id"]):
                continue
            entrees.append(
                {
                    "id": session["id"],
                    "titre": session.get("titre", ""),
                    "modifié": session.get("modifié", ""),
                }
            )
        entrees.sort(key=lambda e: e["modifié"], reverse=True)
        return entrees

    def lire(self, sid: str) -> dict | None:
        """Charge une session par id ; None si absente, illisible ou hostile."""
        if not identifiant_valide(sid):
            return None
        try:
            with open(self._chemin(sid), encoding="utf-8") as f:
                session = json.load(f)
        except (OSError, json.JSONDecodeError):
            return None
        return session if isinstance(session, dict) else None

    def renommer(self, sid: str, titre: str) -> None:
        session = self.lire(sid)
        if session is None:
            raise FileNotFoundError(f"session inconnue : {sid}")
        session["titre"] = titre
        self.sauver(session)

    def supprimer(self, sid: str) -> None:
        try:
            os.remove(self._chemin(sid))
        except FileNotFoundError:
            pass

    def titrer_automatiquement(self, session: dict, premier_message: str) -> str:
        """Titre = 60 premiers caractères du premier message utilisateur."""
        titre = premier_message[:60]
        session["titre"] = titre
        return titre
