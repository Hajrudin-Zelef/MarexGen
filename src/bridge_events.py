"""Sortie évènementielle du pont MarexGen : remplace l'écriture terminal de agent_chat.Sortie.

Chaque méthode surchargée émet exactement un événement via `emettre` — un dict plat
portant son nom d'événement IPC (forme symétrique aux commandes `{"name": ...}` du
protocole). Jamais de print, jamais d'écriture stdout, jamais de code ANSI.
"""

from agent_chat import Sortie


class SortieEvenements(Sortie):
    """Capture la sortie de agent_chat sous forme d'événements pour l'app Go."""

    def __init__(self, emettre):
        super().__init__()
        self.emettre = emettre

    def ecrire(self, texte):
        if not texte:
            return
        self.emettre({"name": "texte_delta", "texte": texte})

    def ligne(self, texte=""):
        self.emettre({"name": "ligne", "texte": texte})

    def ligne_propre(self, texte):
        self.emettre({"name": "ligne_propre", "texte": texte})

    def prefixe(self, texte, prefixe, couleur):
        self.emettre({"name": "prefixe", "texte": texte, "prefixe": prefixe})

    def statut(self, texte):
        self.emettre({"name": "statut", "texte": texte})

    def effacer_statut(self):
        self.emettre({"name": "statut_efface"})
