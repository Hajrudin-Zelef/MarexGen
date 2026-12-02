"""Store des mémoires par session du pont MarexGen (plan mémoire-sessions).

Un fichier texte par session : ``<dossier>/<id-session>.txt`` (même `id` que
``data/sessions/<id>.json`` — les deux vivent et meurent ensemble). Le pont
redirige ``agent_chat.FICHIER_MEMOIRE`` vers le fichier de la session active ;
les fonctions ``memoire_*`` du backend opèrent alors sur la bonne session sans
modification du fichier backend.
"""

import os
import time


# Retries du replace/suppression (retour test Win11) : verrous transitoires
# de lecteurs/sync — 4 tentatives espacées de 100 ms.
RETRY_IO = 4
RETRY_PAUSE = 0.1


class Memoires:
    def __init__(self, dossier: str = "data/memoires"):
        self.dossier = dossier
        os.makedirs(self.dossier, exist_ok=True)

    def chemin(self, sid: str) -> str:
        """Chemin du fichier d'une session ; id hostile → ValueError (jamais
        un chemin, même règle que les ids de session IPC)."""
        if (not isinstance(sid, str) or not sid or sid in (".", "..")
                or os.path.basename(sid) != sid or "/" in sid or "\\" in sid):
            raise ValueError(f"identifiant de mémoire invalide : {sid!r}")
        return os.path.join(self.dossier, f"{sid}.txt")

    def creer(self, sid: str) -> None:
        """Crée le fichier vierge d'une session (idempotent)."""
        chemin = self.chemin(sid)
        if not os.path.exists(chemin):
            with open(chemin, "w", encoding="utf-8") as f:
                f.write("")

    def lire(self, sid: str) -> list:
        """Souvenirs non vides ; fichier absent/illisible → [] (jamais d'erreur)."""
        try:
            with open(self.chemin(sid), encoding="utf-8") as f:
                return [l.strip() for l in f if l.strip()]
        except (OSError, ValueError):
            return []

    def compter(self, sid: str) -> int:
        """Nombre de souvenirs (volet de suppression)."""
        return len(self.lire(sid))

    def existe(self, sid: str) -> bool:
        """Le fichier mémoire existe-t-il ? (MINEUR-5 : fantôme ≠ vide)."""
        try:
            return os.path.isfile(self.chemin(sid))
        except ValueError:
            return False

    def supprimer(self, sid: str) -> None:
        """Supprime le fichier d'une session ; inexistant → rien (pas d'erreur).
        PermissionError transitoire (verrou Windows) : retries comme Sessions."""
        for essai in range(RETRY_IO):
            try:
                os.remove(self.chemin(sid))
                return
            except FileNotFoundError:
                return
            except ValueError:
                return
            except PermissionError:
                if essai == RETRY_IO - 1:
                    return
                time.sleep(RETRY_PAUSE)
            except OSError:
                return
