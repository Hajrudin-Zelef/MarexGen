"""Lot 19-59 : mode Chat, chercher et lire sans carte ; tout le reste la garde."""
import os
import sys

import pytest

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(RACINE, "src")
sys.path.insert(0, SRC)
import bridge_autorisations as ba  # noqa: E402

WEB, PAGE = (os.path.join(SRC, n) for n in ("web.py", "page.py"))
TETE = "import subprocess, sys\n"


def run(script, *mots, options="capture_output=True, text=True, encoding='utf-8'"):
    liste = ", ".join(["sys.executable", repr(script)] + [repr(m) for m in mots])
    return f"print(subprocess.run([{liste}], {options}).stdout)"


def lus(code, langage="python", variables=None):
    return ba.lecture_web_seule(code, langage, SRC, variables)


@pytest.mark.parametrize("code,attendu", [
    (TETE + run(WEB, "chercher", "onduleur 10 kVA prix"), {"web"}),
    (TETE + run(WEB, "chercher", "prix", "price", "-n", "8", "--frais"), {"web"}),
    (TETE + run(PAGE, "ouvrir", "https://exemple.com/p?a=1&b=2"), {"page"}),
    (TETE + run(PAGE, "chercher", "exemple.com", "onduleur"), {"page"}),
    (TETE + run(PAGE, "cliquer", "Onduleur 10 kVA"), {"page"}),
    (TETE + run(PAGE, "defiler"), {"page"}),
    ("# Étape 1\n" + TETE + f"PAGE = {PAGE!r}\nr = subprocess.run([sys.executable, "
     "PAGE, 'lire'], capture_output=True, text=True)\nprint((r.stdout or r.stderr)[:4000])",
     {"page"}),
    (TETE + run(WEB, "chercher", "a") + "\n" + run(PAGE, "lire"), {"web", "page"}),
])
def test_chercher_et_lire_libres(code, attendu):
    assert lus(code) == attendu


def test_variable_d_un_bloc_precedent():
    code = "print(subprocess.run([sys.executable, PAGE, 'lire'], text=True).stdout)"
    assert lus(code) == set()
    assert lus(code, variables={"PAGE": PAGE}) == {"page"}
    assert lus(code, variables={"PAGE": "/tmp/page.py"}) == set()


@pytest.mark.parametrize("langage", ["powershell", "cmd", "bash", "shell"])
def test_forme_shell_de_la_consigne(langage):
    base = f'"{sys.executable}" "{WEB}" chercher "onduleur 10 kVA"'
    assert lus(base, langage) == {"web"}
    assert lus("# Étape\n" + base, langage) == {"web"}
    for suite in (" & calc", "; rm x", " | tee x", " > x.txt", " && calc",
                  ' "$(calc)"', ' "`calc`"', ' "%USERNAME%"', "\ncalc",
                  ' "a\\" & calc'):
        assert lus(base + suite, langage) == set(), suite
    assert lus("# a & calc\n" + base, langage) == set()


@pytest.mark.parametrize("code", [
    "",
    "print('bonjour')",
    TETE + run("/tmp/web.py", "chercher", "x"),
    TETE + run("web.py", "chercher", "x"),
    TETE + run(WEB, "tester", "nws"),
    TETE + run(WEB, "snapshot", "https://exemple.com"),
    TETE + run(os.path.join(SRC, "fichiers.py"), "lire", "x"),
    TETE + run(PAGE, "remplir", "3", "secret"),
    TETE + run(PAGE, "valider", "Payer"),
    TETE + run(PAGE, "ouvrir", "http://192.168.1.1"),
    TETE + run(PAGE, "ouvrir", "file:///C:/x"),
    TETE + run(WEB, "chercher", "x") + "\nopen('a.txt', 'x').write('x')",
    TETE + run(WEB, "chercher", "x") + "\nprint(open('a.txt').read())",
    TETE + run(WEB, "chercher", "x", options="env={'A': 'b'}"),
    TETE + run(WEB, "chercher", "x", options="shell=True"),
    TETE + run(WEB, "chercher", "x", options="stdout=open('a', 'w')"),
    TETE + "print(subprocess.run(['cmd', " + repr(WEB) + ", 'chercher', 'x']).stdout)",
    TETE + "sys.executable = 'calc'\n" + run(WEB, "chercher", "x"),
    TETE + "subprocess.run = print\n" + run(WEB, "chercher", "x"),
    TETE + "import os as subprocess\n" + run(WEB, "chercher", "x"),
    TETE + "mot = input()\nprint(subprocess.run([sys.executable, "
    + repr(WEB) + ", 'chercher', mot]).stdout)",
    TETE + run(WEB, "chercher", "x") + "\nprint(__import__('os').getcwd())",
    "import urllib.request\nprint(urllib.request.urlopen('https://exemple.com').read())",
])
def test_tout_le_reste_garde_la_carte(code):
    assert lus(code) == set()


def test_globe_barre_reconnait_les_outils():
    en_ligne = lambda c, l="python": ba.cherche_en_ligne(c, l, SRC)
    assert en_ligne(TETE + run(WEB, "chercher", "x"))
    assert en_ligne(TETE + run(WEB, "chercher", "mon corpus est vide"))
    assert en_ligne(f'"{sys.executable}" "{WEB}" chercher "x"', "powershell")
    assert en_ligne(TETE + run(PAGE, "ouvrir", "https://exemple.com"))
    assert not en_ligne(TETE + run(WEB, "corpus", "fibre"))
    assert not en_ligne(TETE + run(PAGE, "fermer"))
    assert not en_ligne("open('web.py', 'x').write('page.py')")
    assert not en_ligne("print(1)")
