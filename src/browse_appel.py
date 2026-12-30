"""Lot 19-4 (défaut 1) : lancer `browse` sans attendre son relais.

Au premier appel, Browse démarre son relais en arrière-plan. Sous
Windows, ce relais hérite des tuyaux de sortie de la commande :
``capture_output=True`` attend alors la fin du relais (45 s perdues à
la première ouverture d'un site), pas celle du programme lancé.

Ici, sortie et erreur vont dans des fichiers provisoires : on attend
seulement la fin du programme lancé, puis on relit les fichiers. Le
relais peut garder les fichiers ouverts, l'appel rend la main dès que
`browse` a fini.
"""

import subprocess
import tempfile


def lancer(commande, delai, entree=None, options=None):
    """Comme ``subprocess.run(commande, capture_output=True,
    timeout=delai)`` (entrée en octets ou None), mais sans tuyau de
    sortie : rend un ``CompletedProcess`` aux sorties en octets.
    ``TimeoutExpired`` et ``OSError`` remontent comme avec run()."""
    with tempfile.TemporaryFile() as sortie, \
            tempfile.TemporaryFile() as erreur:
        processus = subprocess.Popen(
            commande,
            stdin=subprocess.PIPE if entree is not None
            else subprocess.DEVNULL,
            stdout=sortie, stderr=erreur, **(options or {}))
        try:
            # Sans tuyau de sortie, communicate() attend seulement la
            # fin du programme lancé, jamais celle de son relais.
            processus.communicate(input=entree, timeout=delai)
        except subprocess.TimeoutExpired:
            processus.kill()
            processus.wait()
            raise
        sortie.seek(0)
        erreur.seek(0)
        return subprocess.CompletedProcess(
            commande, processus.returncode,
            sortie.read(), erreur.read())
