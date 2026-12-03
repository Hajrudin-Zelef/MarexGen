"""Tests de la détection d'écriture du volet (``src/bridge_autorisations.py``).

``semble_ecriture`` décide si un bloc de code proposé par SAM va probablement
écrire (fichier, suppression, installation…) et doit donc passer par le volet
de confirmation. Biais volontaire : plutôt un faux positif (un volet de trop)
qu'un faux négatif (une écriture silencieuse).
"""

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "src"))

from bridge_autorisations import semble_ecriture  # noqa: E402


def test_vide_ou_blanc_jamais_une_ecriture():
    assert semble_ecriture("") is False
    assert semble_ecriture("   \n  ") is False


def test_lecture_python_pas_une_ecriture():
    assert semble_ecriture("with open('notes.txt') as f:\n    print(f.read())") is False
    assert semble_ecriture("import os\nprint(os.listdir('.'))") is False
    assert semble_ecriture("data = open('f.txt', 'r').read()") is False
    assert semble_ecriture("data = open('f.txt', mode='r').read()") is False
    assert semble_ecriture("import subprocess\nsubprocess.run(['git', 'status'])") is False
    assert semble_ecriture("import os\nos.system('ls /tmp')") is False


def test_ecriture_python_detectee():
    assert semble_ecriture("open('sortie.txt', 'w').write('x')") is True
    assert semble_ecriture('with open("f", "a") as f:\n    f.write("x")') is True
    assert semble_ecriture("open('f', mode='w').write('x')") is True
    assert semble_ecriture("os.remove('vieux.txt')") is True
    assert semble_ecriture("os.write(fd, b'donnees')") is True
    assert semble_ecriture("fd = os.open('f', os.O_WRONLY | os.O_CREAT)") is True
    assert semble_ecriture("import shutil\nshutil.rmtree('dossier')") is True
    assert semble_ecriture("import shutil\nshutil.copy('a', 'b')") is True
    assert semble_ecriture("from pathlib import Path\nPath('f').write_text('x')") is True
    assert semble_ecriture("Path('d').mkdir(exist_ok=True)") is True
    assert semble_ecriture("os.makedirs('a/b', exist_ok=True)") is True
    assert semble_ecriture("subprocess.run(['pip', 'install', 'x'])") is True
    assert semble_ecriture("subprocess.run('ls', shell=True)") is True
    assert semble_ecriture("os.system('rm -rf /tmp/x')") is True


def test_commandes_shell_detectees():
    assert semble_ecriture("rm ancien.txt", langage="bash") is True
    assert semble_ecriture("echo bonjour > sortie.txt", langage="bash") is True
    assert semble_ecriture("cat a.txt >> journal.txt", langage="bash") is True
    assert semble_ecriture("mkdir nouveau", langage="bash") is True
    assert semble_ecriture("mv a.txt b.txt", langage="bash") is True
    assert semble_ecriture("cp a.txt b.txt", langage="bash") is True
    assert semble_ecriture("touch nouveau.txt", langage="bash") is True
    assert semble_ecriture("ln -s cible lien", langage="bash") is True
    assert semble_ecriture("chmod +x script.sh", langage="bash") is True
    assert semble_ecriture("sed -i 's/a/b/' f.txt", langage="bash") is True
    assert semble_ecriture("git clean -fd", langage="bash") is True
    assert semble_ecriture("pip install requests", langage="bash") is True
    assert semble_ecriture("del vieux.txt", langage="powershell") is True


def test_lecture_shell_pas_une_ecriture():
    assert semble_ecriture("ls -la", langage="bash") is False
    assert semble_ecriture("cat notes.txt", langage="bash") is False
    assert semble_ecriture("a > b", langage="bash") is False  # comparaison, pas redirection
    assert semble_ecriture("if [ $x -gt 3 ]; then echo ok; fi", langage="bash") is False
    assert semble_ecriture("git status", langage="bash") is False


def test_autres_langages_ecriture_detectee():
    assert semble_ecriture("fs.writeFileSync('f', 'x')", langage="javascript") is True
    assert semble_ecriture("os.WriteFile('f', data, 0644)", langage="go") is True
    assert semble_ecriture('std::ofstream f("sortie.txt");', langage="cpp") is True
    assert semble_ecriture("console.log('bonjour')", langage="javascript") is False


def test_sql_ecriture_detectee_lecture_non():
    assert semble_ecriture("SELECT * FROM mémos", langage="sql") is False
    assert semble_ecriture("INSERT INTO mémos VALUES (1)", langage="sql") is True
    assert semble_ecriture("DROP TABLE vieux", langage="sql") is True
    assert semble_ecriture("UPDATE mémos SET x = 1", langage="sql") is True


def test_langage_inconnu_analyse_large():
    # Prudence : sans langage connu, les patterns python ET shell s'appliquent.
    assert semble_ecriture("open('f', 'w')") is True
    assert semble_ecriture("rm f") is True
    assert semble_ecriture("print('bonjour')") is False


def test_cmdlets_powershell_detectes():
    """Noms longs PowerShell + alias courts + utilitaires Windows : une écriture
    ou une exécution, jamais une simple lecture (audit : Remove-Item & co)."""
    for code in [
        "Remove-Item vieux.txt -Recurse",
        "ri vieux.txt",
        "Set-Content sortie.txt 'x'",
        "sc sortie.txt 'x'",
        "Add-Content journal.txt 'x'",
        "ac journal.txt 'x'",
        "Clear-Content journal.txt",
        "Out-File sortie.txt",
        "New-Item dossier -ItemType Directory",
        "Copy-Item a.txt b.txt",
        "copy a.txt b.txt",
        "Move-Item a.txt b.txt",
        "move a.txt b.txt",
        "robocopy src dst",
        "xcopy a.txt b.txt",
        "Stop-Process -Name notepad",
        "Start-Process notepad.exe",
        "Invoke-Expression $cmd",
        "iex $cmd",
        "Install-Module Az",
        "Enable-WindowsOptionalFeature -FeatureName X",
        "Disable-ComputerRestore C:",
        "reg add HKCU\\Test /v X",
        "reg delete HKCU\\Test",
        "schtasks /create /tn T",
    ]:
        assert semble_ecriture(code, langage="powershell") is True, code


def test_lecture_powershell_pas_une_ecriture():
    assert semble_ecriture("Get-Content notes.txt", langage="powershell") is False
    assert semble_ecriture("Get-ChildItem .", langage="powershell") is False
    assert semble_ecriture("Write-Host 'bonjour'", langage="powershell") is False
    # Le mot français « ni » ne doit pas déclencher (alias ni sacrifié) :
    assert semble_ecriture("# ne touche ni à X ni à Y", langage="powershell") is False
