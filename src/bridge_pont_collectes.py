# Classe mère de Pont : les collectes de l'utilisateur sur ce PC (lot 19-50).
# Le travail (git pull, index) se fait dans un Python à part, en priorité
# basse : SAM et l'écran n'en sentent rien.

import os
import subprocess
import sys
import threading
import time

import collectes
from bridge_pont_commun import RACINE


class PontCollectes:
    INTERVALLE_COLLECTES = 24 * 3600        # une mise à jour par jour
    REPRISE_COLLECTES = 2 * 3600            # après un échec (pas d'internet…)
    collectes_pretes = False                # index utilisable (noter_collectes)

    def collectes_dossier(self):
        return os.path.join(self.dossier_app, "corpus-nws")

    def collectes_base(self):
        return os.path.join(self.dossier_app, "collectes.db")

    def collectes_presentes(self):
        return os.path.isfile(os.path.join(self.collectes_dossier(), collectes.LISTE))

    def noter_collectes(self):
        """Relit si l'index peut servir ; gardé en mémoire, car demandé à
        chaque question."""
        self.collectes_pretes = (self.collectes_presentes()
                                 and collectes.statut(self.collectes_base())["prete"])

    def collectes_actives(self):
        """SAM peut chercher dans les collectes de ce PC."""
        return (self.parametres.get("collectes_actives", True) is not False
                and self.collectes_pretes)

    def corpus_externe_actif(self):
        """Collectes cherchables, sur ce PC ou sur le serveur."""
        return self.collectes_actives() or (self.web_rapide_actif() and self.nws_actif())

    def statut_collectes(self):
        if not self.collectes_presentes():
            return {"presentes": False}
        etat = collectes.statut(self.collectes_base())
        return {"presentes": True, "en_cours": self.collectes_en_cours,
                **{c: etat[c] for c in ("fiches", "total", "reste", "prete",
                                        "mise_a_jour", "erreur")}}

    def verifier_collectes(self):
        """Planificateur : au démarrage si besoin, puis une fois par jour."""
        if (self.collectes_en_cours or self.auth_en_cours
                or self.parametres.get("collectes_actives", True) is False
                or not self.collectes_presentes() or self.refus_licence("lecture")):
            return False
        if self.collectes_essai is not None \
                and time.monotonic() - self.collectes_essai < 600:
            return False
        etat = collectes.statut(self.collectes_base())
        depuis = time.time() - etat["essai"]
        if etat["prete"] and not etat["reste"] and depuis < (
                self.REPRISE_COLLECTES if etat["erreur"] else self.INTERVALLE_COLLECTES):
            return False
        self.collectes_essai = time.monotonic()
        self.collectes_en_cours = True
        threading.Thread(target=self._actualiser_collectes, daemon=True,
                         name="pont-collectes").start()
        return True

    def _actualiser_collectes(self):
        # Aucune clé de recherche ou d'IA n'a à passer à Git.
        env = {c: v for c, v in os.environ.items() if not c.startswith("MAREXGEN_")}
        env["PYTHONIOENCODING"] = "utf-8"
        drapeaux = (getattr(subprocess, "CREATE_NO_WINDOW", 0)
                    | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
        try:
            travail = subprocess.Popen(
                [sys.executable, os.path.join(RACINE, "src", "collectes.py"), "actualiser",
                 "--dossier", self.collectes_dossier(), "--base", self.collectes_base()],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                env=env, creationflags=drapeaux)
            self._annoncer_collectes()
            while travail.poll() is None:
                if self.arret_planificateur.wait(1):
                    travail.kill()          # reprise au prochain démarrage
                    return
        except OSError as e:
            print(f"collectes : {type(e).__name__}", file=sys.stderr)
        finally:
            self.collectes_en_cours = False
        self.noter_collectes()
        self._annoncer_collectes()

    def _annoncer_collectes(self):
        try:
            self.emettre({"name": "corpus_indexe", "corpus": self.statut_corpus()})
        except Exception:           # noqa : pont en cours d'arrêt
            pass
