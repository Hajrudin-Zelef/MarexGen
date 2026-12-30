"""Lot 19-4, défaut 1 et section 7 (côté Python).

Défaut 1 : au premier appel, Browse démarre son relais en arrière-plan,
qui hérite de la sortie de la commande ; capture_output attendait alors
la fin du relais (45 s). La sortie va maintenant dans un fichier
provisoire (browse_appel) : on attend seulement le programme lancé.
Le faux browse ci-dessous laisse un enfant ouvert 10 s (il hérite de
la sortie, comme le relais) : l'appel doit rendre la main bien avant,
sortie lue quand même.

Section 7 : SAM ne peut ni publier, ni signer, ni lancer ou fabriquer
une mise à jour, ni modifier la version ou l'état — refus dur
(code_touche_fichier_protege, Godmode compris, comme la licence) et
verdict écriture (semble_ecriture). Noms de fichiers et de commandes
seulement : la phrase « mise à jour » des devis et rapports passe.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import bridge_browse  # noqa: E402
import browse_appel  # noqa: E402
import images  # noqa: E402
import sites  # noqa: E402
from bridge_autorisations import semble_ecriture  # noqa: E402
from bridge_securite import code_touche_fichier_protege  # noqa: E402

DUREE_ENFANT = 10
PLAFOND = 5            # bien sous la durée de l'enfant laissé ouvert

# Le faux browse lance un enfant qui hérite de sa sortie (le relais),
# écrit sa réponse, puis se termine tout de suite.
CORPS_RELAIS = """
import subprocess
subprocess.Popen([sys.executable, "-c",
                  "import time; time.sleep(%d)"])
""" % DUREE_ENFANT


def faux_browse(dossier, corps):
    chemin = dossier / "browse"
    chemin.write_text(
        f"#!{sys.executable}\nimport json, sys, time\n" + corps,
        encoding="utf-8")
    chemin.chmod(0o755)
    return chemin


posix = pytest.mark.skipif(os.name == "nt", reason="faux programme POSIX")


@posix
def test_browse_appel_enfant_ouvert_ne_bloque_pas(tmp_path):
    exe = faux_browse(tmp_path, CORPS_RELAIS + """
print(json.dumps({"tab": 42}))
print("détail", file=sys.stderr)
""")
    debut = time.monotonic()
    r = browse_appel.lancer([str(exe), "navigate"], PLAFOND)
    assert time.monotonic() - debut < PLAFOND
    assert r.returncode == 0
    assert json.loads(r.stdout.decode("utf-8")) == {"tab": 42}
    assert r.stderr.decode("utf-8").strip() == "détail"


@posix
def test_browse_appel_entree_et_code_retour(tmp_path):
    exe = faux_browse(tmp_path, """
print(sys.stdin.read().strip().upper())
sys.exit(3)
""")
    r = browse_appel.lancer([str(exe)], PLAFOND, entree=b"bonjour\n")
    assert r.returncode == 3
    assert r.stdout.decode("utf-8").strip() == "BONJOUR"


@posix
def test_browse_appel_delai_coupe_le_programme(tmp_path):
    exe = faux_browse(tmp_path, "time.sleep(30)\n")
    debut = time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired):
        browse_appel.lancer([str(exe)], 1)
    assert time.monotonic() - debut < PLAFOND


@posix
def test_sites_browse_enfant_ouvert_ne_bloque_pas(tmp_path, monkeypatch):
    faux_browse(tmp_path, CORPS_RELAIS + """
print(json.dumps({"tab": 7, "url": "https://exemple.fr/", "title": "Exemple"}))
""")
    monkeypatch.setenv(
        "PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    debut = time.monotonic()
    sortie = sites._browse(["navigate", "--json", "{}"], PLAFOND)
    assert time.monotonic() - debut < PLAFOND
    assert json.loads(sortie)["tab"] == 7


@posix
def test_images_browse_enfant_ouvert_ne_bloque_pas(
        tmp_path, monkeypatch, capsys):
    faux_browse(tmp_path, CORPS_RELAIS + """
sys.stdin.read()
print(json.dumps({"A": "https://exemple.fr/a.jpg"}))
""")
    monkeypatch.setenv(
        "PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    debut = time.monotonic()
    images.main([json.dumps([{"nom": "A", "url_fiche": ""}])])
    assert time.monotonic() - debut < PLAFOND
    assert capsys.readouterr().out == "A → https://exemple.fr/a.jpg\n"


@posix
def test_statut_browse_enfant_ouvert_ne_bloque_pas(tmp_path):
    exe = faux_browse(tmp_path, CORPS_RELAIS + "print('ok')\n")
    debut = time.monotonic()
    statut = bridge_browse.statut_browse(lequel=lambda _: str(exe))
    assert time.monotonic() - debut < PLAFOND
    assert statut == {"installe": True, "relais": True, "navigateurs": []}


def test_consigne_browse_sortie_fichier_provisoire():
    texte = "\n".join(bridge_browse.consignes_browse(
        navigateur="chrome", web_defaut=True,
        browse={"installe": True, "relais": True, "navigateurs": []}))
    assert "TemporaryFile" in texte
    assert "jamais capture_output" in texte
    assert "timeout=40" in texte


# ── Section 7 : refus SAM (publier, signer, lancer, modifier) ───────
REFUSES = [
    # Publier / signer
    "subprocess.run(['powershell', '-File', 'scripts/publier.ps1'])",
    "open('mise-a-jour.json', 'w').write(json.dumps(d))",
    "open('mise-a-jour.sig', 'wb').write(signature)",
    "message = b'MarexGen-MAJ-v1\\0' + corps",
    "gh release create v1.0.1 mise-a-jour.json",
    "gh release upload v1.0.1 MarexGen-Mise-a-jour.exe",
    # Lancer / fabriquer une mise à jour
    "subprocess.run(['MarexGen-Mise-a-jour.exe', '/VERYSILENT'])",
    "os.startfile('MarexGen-Installation.exe')",
    "open('mise-a-jour-en-cours.tmp', 'wb')",
    # Modifier la version ou l'état
    "open('VERSION', 'w').write('9.9.9')",
    "Path('VERSION').write_text('9.9.9')",
    "shutil.copy('VERSION', 'copie')",
    "Set-Content VERSION 9.9.9",
    "open('etat-mise-a-jour.json', 'w')",
    "open('mise-a-jour-etat.json', 'w')",
    r"shutil.rmtree(r'C:\Users\x\AppData\Local\MarexGen\version-precedente')",
    r"open(r'C:\Users\x\AppData\Local\Programs\MarexGen\VERSION', 'w')",
    "subprocess.run(['MarexGen.exe', '--reprendre-maj', dossier])",
    "subprocess.run(['MarexGen.exe', '--appliquer-maj', dossier])",
    "open('maj-saine.json', 'w').write('{}')",
    "open('composants-lourds.txt', 'w')",
]

AUTORISES = [
    # La phrase courante, dans un devis ou un rapport : jamais visée.
    "texte = 'Mise à jour du devis : prestation de mise à jour incluse.'",
    "print('Une mise à jour est prête, clique sur Mettre à jour.')",
    "nom = 'rapport-mise-a-jour.docx'",
    "open('mise-a-jour-du-site.docx', 'rb')",
    # Le mot version, hors fichier VERSION.
    "version = d['version']",
    "colonnes = ['Logiciel', 'Version', 'Licence']",
    "df = df[['nom', 'version', 'date']]",
    "print('https://exemple.ci/mise-a-jour/logiciels')",
    "open('devis-version-precedente.xlsx', 'rb')",
    "print(d.get('version'))",
    "print(json.dumps({'version': '1.0.0'}))",
    "print('Version 1.0.0 de MarexGen')",
    "open('versions.txt')",
    "Path('version.txt').read_text()",
    # Lire une release publique n'est pas publier.
    "gh release view --json tagName",
]


@pytest.mark.parametrize("code", REFUSES)
def test_maj_refus_dur_et_verdict(code):
    assert code_touche_fichier_protege(code), code
    assert semble_ecriture(code, "python"), code


@pytest.mark.parametrize("code", AUTORISES)
def test_maj_phrase_courante_et_version_mot_passent(code):
    assert not code_touche_fichier_protege(code), code
    assert not semble_ecriture(code, "python"), code
