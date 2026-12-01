"""Store de sessions persistées du pont MarexGen.

Un fichier JSON par session dans ``data/sessions`` (ou le dossier fourni).
Écriture atomique : ``<id>.json.tmp`` puis ``os.replace``. Le champ
``session_opencode`` fait partie de la session et est conservé tel quel
à chaque sauvegarde/chargement.
"""

import json
import os
import uuid
from datetime import datetime, timezone


def _maintenant_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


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
        """Écrit la session sur disque, atomiquement (.tmp puis os.replace)."""
        session["modifié"] = _maintenant_iso()
        cible = self._chemin(session["id"])
        tmp = cible + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(session, f, ensure_ascii=False, indent=2)
        os.replace(tmp, cible)

    def lister(self) -> list[dict]:
        """Liste {id, titre, modifié}, triée par modifié décroissant."""
        entrees = []
        for nom in os.listdir(self.dossier):
            if not nom.endswith(".json"):
                continue
            try:
                with open(os.path.join(self.dossier, nom), encoding="utf-8") as f:
                    session = json.load(f)
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(session, dict) or "id" not in session:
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
        """Charge une session par id ; None si absente ou illisible."""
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
