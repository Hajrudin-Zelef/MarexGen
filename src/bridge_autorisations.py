"""Détection d'écriture pour le volet de confirmation (lot 2, §4bis du plan).

``semble_ecriture(code, langage)`` : heuristique à patterns — biais volontaire
vers le faux positif (un volet de trop) plutôt que le faux négatif (une écriture
silencieuse). Limite honnête documentée : une analyse de patterns n'est pas
infaillible (obfuscation, indirection), le verrou couvre le code exécuté via
``interpreter.chat``, le reste passe par la consigne.
"""

import re

# open('f', <mode>) avec un mode d'écriture — le mode est le 2e argument :
# une chaîne courte contenant w/a/x/+. Sans virgule (open('f') = lecture),
# pas de match — le « x » de « .txt » ne doit jamais déclencher.
_OUVERTURE_ECRITURE = re.compile(
    r"""\bopen\s*\([^,]+,\s*['"](?=[^'"]*[wa+x])[^'"]*['"]""", re.IGNORECASE)
_OUVERTURE_MODE_MOTCLE = re.compile(
    r"""\bopen\s*\([^)]*\bmode\s*=\s*['"](?=[^'"]*[wa+x])[^'"]*['"]""", re.IGNORECASE)
# os.open(path, flags) avec un flag d'écriture/création.
_OS_OPEN_ECRITURE = re.compile(
    r"""\bos\s*\.\s*open\s*\([^)]*\bO_(WRONLY|RDWR|APPEND|CREAT)\b""")
# os.write(fd, …) écrit toujours (descripteur déjà ouvert).
_OS_WRITE = re.compile(r"""\bos\s*\.\s*write\s*\(""")
# Appels subprocess/os.system : le volet ne doit frapper que les exécutions à
# risque (M3 : subprocess.run(['git','status']) ou os.system('ls') = lecture).
_BLOCS_SUBPROCESS = re.compile(
    r"""\b(os|subprocess|_os|_subprocess)\s*\.\s*(system|popen|run|call|check_call|check_output)\s*\(""")
_BLOCS_RISQUE = re.compile(
    r"(shell\s*=\s*True|rm|rmdir|mkdir|mv|cp|del|erase|rd|ren|mklink|pip[\'\"\s,\]]{1,8}install|"
    r"npm\s+(install|i\b)|apt(\-get)?\s+install|choco\s+install|touch|\bln\b|tee|"
    r"chmod|chown|sed\s+-i|git\s+clean|git\s+reset)", re.IGNORECASE)
# Appels subprocess/os.system : le volet ne frappe que les exécutions à risque
# (M3) : shell=True ou binaire à risque dans l'appel. Lecture (git status, ls)
# → pas de volet.
def _subprocess_a_risque(texte):
    if not _BLOCS_SUBPROCESS.search(texte):
        return False
    return bool(_BLOCS_RISQUE.search(texte))

# PowerShell : verbes-noms à mutation (Remove-Item & co, alias courts inclus),
# utilitaires Windows à effet de bord et exécution de code. Get-* (lecture) et
# Write-Host (affichage) n'y sont PAS — cf. test_lecture_powershell_pas_une_ecriture.
_COMMANDES_POWERSHELL = re.compile(
    r"(?<![\w/.-])(Remove-Item|\bri\b|Set-Content|\bsc\b|Add-Content|\bac\b|"
    r"Clear-Content|Out-File|New-Item|\bcopy\b|Move-Item|\bmove\b|"
    r"robocopy|xcopy|Stop-\w+|Start-Process|Invoke-Expression|\biex\b|Install-\w+|"
    r"Enable-\w+|Disable-\w+|reg\s+(add|delete|copy|save|restore|load|unload|import)|"
    r"schtasks)\b", re.IGNORECASE)

_PATTERNS_SQL = re.compile(
    r"(?<![\w])(insert|update|delete|drop|create|alter|truncate|grant|revoke)\b", re.IGNORECASE)


# Autres langages : écritures de fichiers explicites (M4).
_PATTERNS_AUTRES_LANGAGES = [
    re.compile(r"""\b(writeFileSync|writeFile)\s*\("""),
    re.compile(r"""\bos\s*\.\s*WriteFile\s*\("""),
    re.compile(r"""\bstd\s*::\s*ofstream\b"""),
    re.compile(r"""\bfopen\s*\([^)]*["'][wa]""", re.IGNORECASE),
]

_PATTERNS_PYTHON = [
    _OUVERTURE_ECRITURE,
    _OUVERTURE_MODE_MOTCLE,
    _OS_OPEN_ECRITURE,
    _OS_WRITE,
    re.compile(r"""\b(os|_os)\s*\.\s*(remove|unlink|rmdir|mkdir|makedirs|removedirs|rename|replace|chmod|chown|symlink|link|truncate)\s*\("""),
    re.compile(r"""\bshutil\s*\.\s*(rmtree|move|copy|copy2|copytree|chown|unpack_archive)\s*\("""),
    re.compile(r"""\bpathlib\b.*?\.\s*(write_text|write_bytes|unlink|mkdir|rmdir|rename|replace|hardlink_to|symlink_to)\s*\(""", re.DOTALL),
    re.compile(r"""\bPath\s*\([^)]*\)\s*\.\s*(write_text|write_bytes|unlink|mkdir|rmdir|rename|replace)\s*\("""),
    re.compile(r"""\.\s*(write_text|write_bytes)\s*\("""),
    re.compile(r"""\bpip\s+install\b""", re.IGNORECASE),
]

# Redirection shell : >> (quasi toujours une écriture) ou > vers une cible
# qui ressemble à un fichier (point ou slash : sortie.txt, ./f, /tmp/x).
# « a > b » (comparaison) et « x > 3 » ne matchent pas ; 2>&1, ->, =>, >= exclus.
_REDIRECTION_SHELL = re.compile(r">>\s*\S+|(?<![\d\-=<>!])>\s*\S*[./]\S*")
_COMMANDES_SHELL = re.compile(
    r"(?<![\w/.-])(rm|rmdir|mkdir|mv|cp|touch|ln|tee|chmod|chown|del|erase|rd|ren|"
    r"rename|mklink|pip\s+install|npm\s+(install|i\b)|apt(\-get)?\s+install|"
    r"choco\s+install|sed\s+-i|git\s+clean|git\s+reset)\b", re.IGNORECASE)

_PATTERNS_SQL = re.compile(
    r"(?<![\w])(insert|update|delete|drop|create|alter|truncate|grant|revoke)\b", re.IGNORECASE)


def semble_ecriture(code: str, langage: str = "") -> bool:
    """True si le bloc ressemble à une écriture (fichier, suppression,
    installation, mutation SQL). Vide/blanc → False."""
    if not code or not code.strip():
        return False
    texte = code.strip()
    lang = (langage or "").strip().lower()
    if lang == "sql":
        return bool(_PATTERNS_SQL.search(texte))
    if lang in ("bash", "sh", "shell", "powershell", "ps1", "cmd", "console"):
        return bool(_REDIRECTION_SHELL.search(texte) or _COMMANDES_SHELL.search(texte)
                    or (lang in ("powershell", "ps1") and _COMMANDES_POWERSHELL.search(texte)))
    if lang.startswith("py") or lang in ("python", ""):
        if any(p.search(texte) for p in _PATTERNS_PYTHON):
            return True
        if _subprocess_a_risque(texte):
            return True
        if not lang:  # langage inconnu : analyse large, patterns shell aussi
            return bool(_REDIRECTION_SHELL.search(texte) or _COMMANDES_SHELL.search(texte))
        return False
    # Autre langage (js, go, C++) : écritures de fichiers explicites.
    return any(p.search(texte) for p in _PATTERNS_AUTRES_LANGAGES)
