"""Store des mémoires par session du pont MarexGen (plan mémoire-sessions).

Un fichier texte par session : ``<dossier>/<id-session>.txt`` (même `id` que
``data/sessions/<id>.json`` — les deux vivent et meurent ensemble). Le pont
redirige ``agent_chat.FICHIER_MEMOIRE`` vers le fichier de la session active ;
les fonctions ``memoire_*`` du backend opèrent alors sur la bonne session sans
modification du fichier backend.
"""

import os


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

    def supprimer(self, sid: str) -> None:
        """Supprime le fichier d'une session ; inexistant → rien (pas d'erreur)."""
        try:
            os.remove(self.chemin(sid))
        except (FileNotFoundError, ValueError):
            pass
        except OSError:
            pass
