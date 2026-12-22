"""Sortie évènementielle du pont MarexGen : remplace l'écriture terminal de agent_chat.Sortie.

Chaque méthode surchargée émet exactement un événement via `emettre` — un dict plat
portant son nom d'événement IPC (forme symétrique aux commandes `{"name": ...}` du
protocole). Jamais de print, jamais d'écriture stdout, jamais de code ANSI.
"""

import time

from agent_chat import Sortie
from bridge_protocol import tronquer_texte_evenement


class SortieEvenements(Sortie):
    """Capture la sortie de agent_chat sous forme d'événements pour l'app Go."""

    # Lot rapidité : au plus un événement statut par seconde.
    PERIODE_STATUT = 1.0

    def __init__(self, emettre):
        super().__init__()
        self.emettre = emettre
        self._dernier_statut_texte = None
        self._dernier_statut_temps = 0.0

    def ecrire(self, texte):
        if not texte:
            return
        # Le Voyant (agent_chat) se tait si une écriture a eu lieu il y a
        # moins de 0,6 s : sans cette mise à jour, il émettait un statut
        # toutes les 0,12 s pendant tout le tour, streaming compris.
        self.derniere_ecriture = time.time()
        self.emettre({"name": "texte_delta",
                      "texte": tronquer_texte_evenement(texte)})

    def ligne(self, texte=""):
        self.emettre({"name": "ligne", "texte": texte})

    def ligne_propre(self, texte):
        self.emettre({"name": "ligne_propre", "texte": texte})

    def prefixe(self, texte, prefixe, couleur):
        self.emettre({"name": "prefixe", "texte": texte, "prefixe": prefixe})

    def statut(self, texte):
        # Au plus 1 événement/s, et jamais deux fois le même texte de suite
        # (le spinner n'a pas besoin de plus pour vivre côté UI).
        maintenant = time.monotonic()
        if texte == self._dernier_statut_texte:
            return
        if maintenant - self._dernier_statut_temps < self.PERIODE_STATUT:
            return
        self._dernier_statut_texte = texte
        self._dernier_statut_temps = maintenant
        self.emettre({"name": "statut", "texte": texte})

    def effacer_statut(self):
        # Jamais filtré ; réarme aussi le filtre pour le prochain statut.
        self._dernier_statut_texte = None
        self._dernier_statut_temps = 0.0
        self.emettre({"name": "statut_efface"})
