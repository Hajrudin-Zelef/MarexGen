"""Lire une page web ne demande pas d'accord, quelle que soit l'écriture du modèle."""
import os
import sys

import pytest

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[0:0] = [os.path.join(RACINE, "src"), RACINE]
from bridge_autorisations import analyser_action_sensible, analyser_bloc  # noqa: E402

G = os.path.join(RACINE, "src", "page.py").replace("\\", "/")
run='subprocess.run([sys.executable, PAGE, "chercher", "deepseek.com", "V4.1 Flash"], capture_output=True, text=True, encoding="utf-8", timeout=60)'
t='# Étape : chercher\nimport subprocess, sys\nPAGE = "%s"\n'%G
V={
'consigne':t+f'print({run}.stdout)',
'tranche':t+f'r = {run}\nprint(r.stdout[:6000])',
'tranche -':t+f'r = {run}\nprint(r.stdout[-6000:])',
'strip':t+f'r = {run}\nprint(r.stdout.strip())',
'url var':t+'url = "https://api-docs.deepseek.com/"\nr = subprocess.run([sys.executable, PAGE, "ouvrir", url], capture_output=True, text=True, encoding="utf-8")\nprint(r.stdout)',
'errors':t+f'r = {run}\nprint(r.stdout)\nprint(r.stderr)',
'errors2':t+f'r = {run}\nprint(r.stdout, r.stderr)',
'if err':t+f'r = {run}\nprint(r.stdout)\nif r.stderr:\n    print(r.stderr)',
'from':'import sys\nfrom subprocess import run\nprint(run([sys.executable, "%s", "lire"], capture_output=True, text=True).stdout)'%G,
'import os sys':'import os, sys, subprocess\nPAGE = r"%s"\nresult = subprocess.run([sys.executable, PAGE, "ouvrir", "https://a.com/b"], capture_output=True, text=True, encoding="utf-8", errors="replace")\nprint(result.stdout)'%G,
'deux':t+f'print({run}.stdout)\nprint(subprocess.run([sys.executable, PAGE, "defiler"], capture_output=True, text=True).stdout)',
'fstring':t+f'r = {run}\nprint(f"{{r.stdout}}")',
'boucle':t+'for u in ["https://a.com","https://b.com"]:\n    print(subprocess.run([sys.executable, PAGE, "ouvrir", u], capture_output=True, text=True).stdout[:2000])',
'google':t+'print(subprocess.run([sys.executable, PAGE, "chercher", "google", "DeepSeek V4.1 Flash"], capture_output=True, text=True, encoding="utf-8").stdout)',
'guillemets':t+'print(subprocess.run([sys.executable, PAGE, "chercher", "duckduckgo.com", "DeepSeek", "V4.1", "Flash"], capture_output=True, text=True, encoding="utf-8").stdout)',
}


@pytest.mark.parametrize("nom", list(V))
def test_lecture_sans_question(nom):
    assert analyser_action_sensible(V[nom], "python") == ("", "")


t='import subprocess, sys, os\nPAGE = "%s"\n'%G
o='subprocess.run([sys.executable, PAGE, "lire"], capture_output=True, text=True)'
M=[t+f'r = {o}\nexec(r.stdout)',t+f'r = {o}\nos.system(r.stdout)',t+f'r = {o}\nopen("x","w").write(r.stdout)',
t+'PAGE = "/tmp/autre.py"\nprint(subprocess.run([sys.executable, PAGE, "lire"]).stdout)',
t+'print(subprocess.run([sys.executable, PAGE, "ouvrir", "http://192.168.1.1/"]).stdout)',
t+'print(subprocess.run([sys.executable, PAGE, "chercher", "localhost", "a"]).stdout)',
t+'for u in ["https://a.com","http://localhost:8080"]:\n    print(subprocess.run([sys.executable, PAGE, "ouvrir", u]).stdout)',
t+f'r = {o}\nprint(subprocess.run([sys.executable, PAGE, "ouvrir", r.stdout]).stdout)',
t+f'r = {o}\nif r.stdout:\n    PAGE = "/tmp/x.py"\nprint({o}.stdout)',
t+f'r = {o}\nprint(r.stdout)\nsubprocess.run(["rm","-rf","/"])',
t+'print(subprocess.run([sys.executable, PAGE, "cliquer", "Payer"]).stdout[:10])',
t+'print(subprocess.run([sys.executable, PAGE, "lire"], shell=True).stdout[:1])',
t+'print(subprocess.run([sys.executable, "-c", PAGE]).stdout)',
t+f'subprocess = os\nprint({o}.stdout[:1])', t+f'sys = os\nprint({o}.stdout[:1])',
t+f'print({o}.stdout.__class__)', t+f'print = os.system\nprint({o}.stdout[:9])',
t+f'r = {o}\nprint(f"{{os.remove(r.stdout)}}")', t+f'while True:\n    print({o}.stdout)',
t+f'import shutil\nprint({o}.stdout[:5])', t+f'def f(): pass\nprint({o}.stdout[:5])',
t+f'r = {o}\nprint(r.stdout, file=open("x","w"))',
'from subprocess import run\nimport sys\nrun = sys.exit\nprint(run([sys.executable, "%s", "lire"]).stdout[:3])'%G]


# Lot 19-5 : une forme inhabituelle n'est plus une raison. Seuls les
# vrais effets demandent la carte : exécuter la sortie de la page (0, 1,
# 16), écraser un fichier (2, 21), supprimer (9, 17), cliquer « Payer »
# (10). Le reste passe la garde ; le service refuse lui-même adresse
# locale, commande inconnue ou bouton qui engage, à l'action.
DEMANDE = {0, 1, 2, 9, 10, 16, 17, 21}


@pytest.mark.parametrize("numero", sorted(DEMANDE))
def test_effet_reel_demande_un_accord(numero):
    assert analyser_bloc(M[numero], "python"), M[numero]


@pytest.mark.parametrize(
    "numero", [n for n in range(len(M)) if n not in DEMANDE])
def test_forme_inhabituelle_sans_effet_passe(numero):
    assert analyser_bloc(M[numero], "python") == [], M[numero]
