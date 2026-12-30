"""Détection d'écriture pour le volet de confirmation (lot 2, §4bis du plan).

``semble_ecriture(code, langage)`` : heuristique à patterns — biais volontaire
vers le faux positif (un volet de trop) plutôt que le faux négatif (une écriture
silencieuse). Limite honnête documentée : une analyse de patterns n'est pas
infaillible (obfuscation, indirection), le verrou couvre le code exécuté via
``interpreter.chat``, le reste passe par la consigne.
"""

import ast
import json
import os
import re
import warnings
from urllib.parse import urlsplit

from bridge_securite import _RE_MAJ as _MOTIF_MAJ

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


# Lot 14j-2 : l'outil src/fichiers.py. « creer » est une écriture, « lire »
# n'en est pas une ; si la sous-commande n'est pas lisible : écriture.
# Lot 18-1 : mêmes règles pour src/documents.py — « creer », « vierge »,
# « exemple », « reglages-ecrire », « logo » et « importer-theme » écrivent
# (mêmes accords que fichiers.py creer) ; « types », « champs », « apercu »,
# « reglages-lire » et « exporter-theme » lisent. Lot 18-2 : brouillon,
# client, site, suivi (écrire/supprimer/exporter/importer) écrivent ;
# formulaire, liste, produits-chercher, suivi-lire… lisent.
_RE_FICHIERS_PY = re.compile(r"(?<![\w-])fichiers\.py\b", re.IGNORECASE)
_RE_FICHIERS_SHELL = re.compile(r"""(?<![\w-])fichiers\.py["']?\s+["']?(\S*?)["']?(?=\s|$)""", re.IGNORECASE)
_RE_DOCUMENTS_PY = re.compile(r"(?<![\w-])documents\.py\b", re.IGNORECASE)
_RE_DOCUMENTS_SHELL = re.compile(r"""(?<![\w-])documents\.py["']?\s+["']?(\S*?)["']?(?=\s|$)""", re.IGNORECASE)
_DOCUMENTS_LECTURE = {"types", "champs", "apercu", "reglages-lire",
                      "exporter-theme",
                      # Lot 18-2 : lectures du volet, du suivi et des
                      # produits (prix lu par le code, aucun envoi).
                      "formulaire", "apercu-donnees", "liste",
                      "document-ouvrir", "brouillons-lister",
                      "brouillon-lire", "clients-lister", "sites-lire",
                      "produits-chercher", "produit-ligne", "suivi-lire"}


# Lot 18-2 B : src/tableur_service.py — ouvrir et lister lisent, le reste
# (enregistrer, csv-ecrire, exporter-pdf, brouillon…) écrit.
_RE_TABLEUR_PY = re.compile(r"(?<![\w-])tableur_service\.py\b", re.IGNORECASE)
_RE_TABLEUR_SHELL = re.compile(r"""(?<![\w-])tableur_service\.py["']?\s+["']?(\S*?)["']?(?=\s|$)""", re.IGNORECASE)
_TABLEUR_LECTURE = {"liste", "ouvrir", "csv-lire"}


def _shell_outil_lire(texte, re_py, re_shell, lectures):
    appels = re_shell.findall(texte)
    return len(appels) == len(re_py.findall(texte)) and all(
        a in lectures for a in appels)


def _verdict_fichiers(texte):
    return _verdict_outil(texte, _RE_FICHIERS_PY, _RE_FICHIERS_SHELL,
                          {"lire"})


def _verdict_documents(texte):
    return _verdict_outil(texte, _RE_DOCUMENTS_PY, _RE_DOCUMENTS_SHELL,
                          _DOCUMENTS_LECTURE)


def _verdict_tableur(texte):
    return _verdict_outil(texte, _RE_TABLEUR_PY, _RE_TABLEUR_SHELL,
                          _TABLEUR_LECTURE)


# Lot 18-9 : src/prix.py — fournisseurs-lire, chercher, lire, historique
# et calculer lisent (calculer ne fait que calculer) ; noter écrit dans
# l'historique (volet selon le mode, comme suivi-ecrire) ;
# fournisseurs-ecrire et oublier sont réservés à l'appli (motifs
# protégés dans bridge_securite + clé de l'appli exigée par prix.py).
# « chercher »/« lire » existent pour d'autres outils : le verdict est
# lié à prix.py, jamais au seul mot.
_RE_PRIX_PY = re.compile(r"(?<![\w-])prix\.py\b", re.IGNORECASE)
_RE_PRIX_SHELL = re.compile(r"""(?<![\w-])prix\.py["']?\s+["']?(\S*?)["']?(?=\s|$)""", re.IGNORECASE)
_PRIX_LECTURE = {"fournisseurs-lire", "chercher", "lire", "historique",
                 "calculer"}


def _verdict_prix(texte):
    return _verdict_outil(texte, _RE_PRIX_PY, _RE_PRIX_SHELL,
                          _PRIX_LECTURE)


# Lot 19-1 : activation d'un autre PC — aucune lecture légitime pour SAM
# (créer/lire une activation est réservé à l'appli). Le refus dur vient
# des motifs protégés (bridge_securite, Godmode compris) ; le verdict
# écriture ouvre en plus le volet si une forme échappait au motif.
_RE_ACTIVATION = re.compile(
    r"activation\.py\b|activation_creer|premier_lancement|\.marexgen\b"
    r"|creer_activation|lire_activation|import\s+activation\b"
    r"|from\s+activation\b",
    re.IGNORECASE)


def _verdict_activation(texte):
    return True if _RE_ACTIVATION.search(texte) else None


# Lot 19-2 : src/outils.py ne lit que (etat, chemin) ; toute autre
# sous-commande est une écriture aux yeux du volet, et la CLI la refuse
# de toute façon. MarexGen-Tools et l'état partagé : jamais pour SAM
# (refus dur par les motifs protégés de bridge_securite, Godmode
# compris ; ce verdict ouvre en plus le volet si une forme échappait).
_RE_OUTILS_PY = re.compile(r"(?<![\w-])outils\.py\b", re.IGNORECASE)
_RE_OUTILS_SHELL = re.compile(r"""(?<![\w-])outils\.py["']?\s+["']?(\S*?)["']?(?=\s|$)""", re.IGNORECASE)
_OUTILS_LECTURE = {"etat", "chemin"}
_RE_OUTILS_INTERDIT = re.compile(
    r"outils\.json\b|marexgen[-_ ]?tools\b", re.IGNORECASE)


# Lot 19-3 : licence — aucune lecture légitime pour SAM (la clé
# secrète, la licence rangée, la clé publique installée, le dossier
# vendeur et le script sont réservés à l'appli). Le refus dur vient
# des motifs protégés (bridge_securite, Godmode compris) ; le verdict
# écriture ouvre en plus le volet si une forme échappait au motif.
_RE_LICENCE = re.compile(
    r"cle-licence\.enc|licence\.json|cle_publique\.txt"
    r"|marexgen[-_]licences|creer[-_]cle[-_]licence|registre\.enc"
    r"|licence_vendeur|licence\.py\b|creer_licence|ecrire_licence"
    r"|dechiffrer_cle_vendeur|import\s+licence\b|from\s+licence\b"
    r"|mgx1-",
    re.IGNORECASE)


def _verdict_licence(texte):
    return True if _RE_LICENCE.search(texte) else None


# Lot 19-4 : mises à jour — publier, signer, lancer ou fabriquer une
# mise à jour, modifier la version ou l'état : réservé à l'appli et au
# vendeur, aucune lecture légitime pour SAM (il dit la version et si
# une mise à jour est prête avec ce que l'appli lui donne). Le refus
# dur vient des motifs protégés (bridge_securite, Godmode compris) ;
# ce verdict ouvre en plus le volet si une forme échappait au motif.
# Même motif que le refus dur, plus les programmes de publication.
_RE_MAJ = re.compile(
    r"publier\.ps1|signer[-_]mise[-_]a[-_]jour"
    r"|marexgen[-_]mise[-_]a[-_]jour|marexgen[-_]installation"
    r"|maj-saine|marexgen[-_]maj[-_]v1|\.tmp-maj|composants-lourds"
    r"|" + _MOTIF_MAJ.pattern, re.IGNORECASE)


def _verdict_maj(texte):
    return True if _RE_MAJ.search(texte) else None


def _verdict_outils(texte):
    if _RE_OUTILS_INTERDIT.search(texte):
        return True
    return _verdict_outil(texte, _RE_OUTILS_PY, _RE_OUTILS_SHELL,
                          _OUTILS_LECTURE)


# Lot 18-3 A : src/fichiers_office.py — inspecter, lire, proposer et
# office lisent (proposer n'écrit rien) ; modifier et annuler écrivent.
_RE_OFFICE_PY = re.compile(r"(?<![\w-])fichiers_office\.py\b", re.IGNORECASE)
_RE_OFFICE_SHELL = re.compile(r"""(?<![\w-])fichiers_office\.py["']?\s+["']?(\S*?)["']?(?=\s|$)""", re.IGNORECASE)
# Lot 18-3 B : convertir (Filee) crée un nouveau fichier dans
# data/fichiers, original intact : pas de carte, comme une lecture.
# annuler-visible / enregistrer-visible restent des écritures (et le
# backend exige en plus le clic dans l'appli, clé Go).
_OFFICE_LECTURE = {"inspecter", "lire", "proposer", "office", "filee",
                   "convertir"}


def _verdict_office(texte):
    return _verdict_outil(texte, _RE_OFFICE_PY, _RE_OFFICE_SHELL,
                          _OFFICE_LECTURE)


_RE_PROPOSITION_OFFICE = re.compile(
    r"""["']proposition["']\s*:\s*["']([0-9a-f]{16})["']""")
_RE_HASH_OFFICE = re.compile(
    r"""["']hash["']\s*:\s*["']([0-9a-f]{64})["']""")


def proposition_office(code):
    """(proposition, hash) d'un bloc qui ne fait QUE fichiers_office.py
    modifier (forme prescrite par la consigne), sinon ("", ""). La carte
    « Modifier ce fichier ? » déjà acceptée vaut accord : le pont laisse
    passer sans deuxième volet, et le backend exige la preuve."""
    if not code or not _RE_OFFICE_PY.search(code):
        return "", ""
    if _verdict_office(code) is not True:
        return "", ""
    # Rien d'autre dans le bloc : pas d'écriture, pas de suppression,
    # pas d'autre outil.
    if re.search(r"\b(open|os\.|shutil|pathlib|remove|unlink|rename|"
                 r"replace|write|system|popen|eval|exec)\b", code):
        return "", ""
    m = _RE_PROPOSITION_OFFICE.search(code)
    if not m:
        return "", ""
    # Un seul lancement, et seulement les modules de la forme prescrite.
    if len(re.findall(r"\bsubprocess\s*\.", code)) != 1 or re.search(
            r"(?m)^\s*[!%]|__import__|importlib|getattr", code):
        return "", ""
    for ligne in re.findall(r"(?m)(?:^|;)\s*(?:import|from)\s+([^\n;]+)", code):
        if not re.fullmatch(r"(?:json|subprocess|sys)"
                            r"(?:\s*,\s*(?:json|subprocess|sys))*\s*(?:#.*)?",
                            ligne.strip()):
            return "", ""
    # Même bloc, mais « modifier » lu comme « proposer » (lecture seule) :
    # s'il reste quoi que ce soit de sensible, la carte ne suffit pas.
    if analyser_action_sensible(re.sub(
            r"""(["'])modifier\1""", '"proposer"', code), "python")[0]:
        return "", ""
    h = _RE_HASH_OFFICE.search(code)
    return m.group(1), h.group(1) if h else ""


def _verdict_outil(texte, re_py, re_shell, lectures):
    """None : outil absent ; True : écriture ou incertain ; False : que des lectures."""
    if not re_py.search(texte):
        return None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")       # 'C:\\M' : échappement inconnu
            arbre = ast.parse(texte)
    except (SyntaxError, ValueError):
        return not _shell_outil_lire(texte, re_py, re_shell, lectures)

    def cite(noeud):
        return isinstance(noeud, ast.Constant) and isinstance(noeud.value, str) \
            and bool(re_py.search(noeud.value))

    def est_script(noeud):
        # chemin direct, os.path.join(…, "fichiers.py"), str(Path(…) / "fichiers.py")
        return (isinstance(noeud, ast.Name) and noeud.id in noms) or (
            not isinstance(noeud, (ast.List, ast.Tuple)) and any(cite(n) for n in ast.walk(noeud)))

    noms = set()                      # variables qui tiennent le chemin du script
    scripts_nommes = set()
    for n in ast.walk(arbre):
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) \
                and not isinstance(n.value, (ast.List, ast.Tuple)) \
                and any(cite(x) and re_py.search(x.value).end() == len(x.value.rstrip())
                        for x in ast.walk(n.value)) \
                and not any(isinstance(x, (ast.List, ast.Tuple)) for x in ast.walk(n.value)):
            noms.add(n.targets[0].id)
            scripts_nommes.update(id(x) for x in ast.walk(n.value) if cite(x))
    vus, appels = set(scripts_nommes), 0
    for n in ast.walk(arbre):
        if not isinstance(n, (ast.List, ast.Tuple)):
            continue
        for i, element in enumerate(n.elts):
            if not est_script(element):
                continue
            suivant = n.elts[i + 1] if i + 1 < len(n.elts) else None
            if not (isinstance(suivant, ast.Constant) and suivant.value in lectures):
                return True
            appels += 1
            vus.update(id(x) for x in ast.walk(element) if cite(x))
    # Reste : le script cité ailleurs (os.system("… fichiers.py lire …")).
    for n in ast.walk(arbre):
        if cite(n) and id(n) not in vus:
            if not _shell_outil_lire(n.value, re_py, re_shell, lectures):
                return True
            appels += 1
    # Variable du script utilisée hors d'une liste (f-string, concaténation).
    usages = sum(isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id in noms
                 for n in ast.walk(arbre))
    en_liste = sum(isinstance(e, ast.Name) and e.id in noms for n in ast.walk(arbre)
                   if isinstance(n, (ast.List, ast.Tuple)) for e in n.elts)
    return appels == 0 or usages != en_liste


# Lot 14k : l'outil src/media.py. Toutes les commandes connues (chercher,
# VLC, MPC, disponible) sont des lectures/actions sans écriture ; une
# sous-commande absente ou variable reste incertaine (volet).
_MEDIA_COMMANDES = {
    "chercher", "vlc", "mpc", "vlc-pause", "vlc-lecture", "vlc-stop",
    "vlc-plein-ecran", "vlc-avance", "vlc-volume", "vlc-etat", "disponible",
    "youtube", "ouvrir",            # src/sites.py
}
_RE_MEDIA_PY = re.compile(r"(?<![\w-])(?:m[ée]dia|sites)\.py\b", re.IGNORECASE)
_RE_MEDIA_SHELL = re.compile(r"""(?<![\w-])(?:m[ée]dia|sites)\.py["']?\s+["']?(\S*?)["']?(?=\s|$)""", re.IGNORECASE)


def _shell_media_ok(texte):
    appels = _RE_MEDIA_SHELL.findall(texte)
    return len(appels) == len(_RE_MEDIA_PY.findall(texte)) and all(a in _MEDIA_COMMANDES for a in appels)


def _verdict_media(texte):
    """None : media.py absent ; True : écriture/incertain ; False : commandes connues."""
    if not _RE_MEDIA_PY.search(texte):
        return None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            arbre = ast.parse(texte)
    except (SyntaxError, ValueError):
        return not _shell_media_ok(texte)

    def cite(noeud):
        return isinstance(noeud, ast.Constant) and isinstance(noeud.value, str) \
            and bool(_RE_MEDIA_PY.search(noeud.value)) and not _RE_MEDIA_SHELL.search(noeud.value)

    def est_script(noeud):
        return (isinstance(noeud, ast.Name) and noeud.id in noms) or (
            not isinstance(noeud, (ast.List, ast.Tuple)) and any(cite(n) for n in ast.walk(noeud)))

    noms = set()
    scripts_nommes = set()
    for n in ast.walk(arbre):
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) \
                and not isinstance(n.value, (ast.List, ast.Tuple)) \
                and any(cite(x) and _RE_MEDIA_PY.search(x.value).end() == len(x.value.rstrip())
                        for x in ast.walk(n.value)) \
                and not any(isinstance(x, (ast.List, ast.Tuple)) for x in ast.walk(n.value)):
            noms.add(n.targets[0].id)
            scripts_nommes.update(id(x) for x in ast.walk(n.value) if cite(x))
    vus, appels = set(scripts_nommes), 0
    for n in ast.walk(arbre):
        if not isinstance(n, (ast.List, ast.Tuple)):
            continue
        for i, element in enumerate(n.elts):
            if not est_script(element):
                continue
            suivant = n.elts[i + 1] if i + 1 < len(n.elts) else None
            if not (isinstance(suivant, ast.Constant) and suivant.value in _MEDIA_COMMANDES):
                return True
            appels += 1
            vus.update(id(x) for x in ast.walk(element) if cite(x))
    # Reste : script cité dans une chaîne shell complète (« … media.py chercher … »).
    for n in ast.walk(arbre):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and _RE_MEDIA_SHELL.search(n.value):
            if not _shell_media_ok(n.value):
                return True
            appels += 1
            vus.update(id(x) for x in ast.walk(n) if cite(x))
        elif cite(n) and id(n) not in vus:
            if not _shell_media_ok(n.value):
                return True
            appels += 1
    usages = sum(isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id in noms
                 for n in ast.walk(arbre))
    en_liste = sum(isinstance(e, ast.Name) and e.id in noms for n in ast.walk(arbre)
                   if isinstance(n, (ast.List, ast.Tuple)) for e in n.elts)
    return appels == 0 or usages != en_liste




# Lot 16d : outil src/pc.py. Commande B exacte = pas de question ; C =
# question ; commande inconnue, arguments invalides ou autre code mélangé =
# question. Lecture/écriture du dossier <données>/pc/ hors pc.py = question.
_RE_PC_PY = re.compile(r"pc\.py\b", re.IGNORECASE)
_OUTIL_PC_REEL = os.path.normcase(os.path.abspath(os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "pc.py"))))


def _normaliser_chemin_pc(valeur):
    v = str(valeur or "").strip().strip("\"'")
    if not v:
        return ""
    return os.path.normcase(os.path.abspath(os.path.normpath(v)))


def _est_outil_pc(valeur):
    return bool(valeur) and _normaliser_chemin_pc(valeur) == _OUTIL_PC_REEL
_RAISON_PC = "action sur le PC"
_RAISON_PC_DOSSIER = "écriture dans le dossier pc"


_RE_PC_SHELL = re.compile(
    r"""^\s*(?:&\s*)?(?:"([^"]+?\.exe)"|'([^']+?\.exe)'|(\S*?(?:python3?w?|py)(?:\.exe)?))\s+"""
    r"""(?:"([^"]*?pc\.py)"|'([^']*?pc\.py)'|(\S*?pc\.py))\s+(.+?)\s*$""", re.I)
_RE_SHELL_PC_INTERDIT = re.compile(r"[`$;&|<>()%^\r\n]")
_NOMS_PYTHON = {"python", "pythonw", "python3", "python3w", "py",
                "python.exe", "pythonw.exe", "python3.exe", "python3w.exe", "py.exe"}
_FONCTIONS_PC = {"run", "call", "check_call", "check_output", "Popen"}
_KWARGS_PC = {"capture_output", "text", "encoding", "errors", "check", "timeout"}


def _exe_python(jeton):
    j = (jeton or "").strip().strip("\"'")
    return j.replace("\\", "/").rsplit("/", 1)[-1].lower() in _NOMS_PYTHON


def _chemin_pc_valide(noeud):
    if isinstance(noeud, ast.Constant) and isinstance(noeud.value, str):
        return _est_outil_pc(noeud.value)
    if isinstance(noeud, ast.Call) and isinstance(noeud.func, ast.Attribute) \
            and noeud.func.attr == "join" and isinstance(noeud.func.value, ast.Attribute) \
            and noeud.func.value.attr == "path" and isinstance(noeud.func.value.value, ast.Name) \
            and noeud.func.value.value.id == "os" and noeud.args and not noeud.keywords \
            and all(isinstance(a, ast.Constant) and isinstance(a.value, str) for a in noeud.args):
        return _est_outil_pc(os.path.join(*[a.value for a in noeud.args]))
    return False


def _verdict_pc_python(code):
    """Forme Python stricte acceptée ? False = forme non reconnue (question)."""
    commandes = _commandes_pc(code)
    if not commandes:
        return False
    import pc as outil_pc
    # Plusieurs gestes de souris à la suite : une seule prise, déjà accordée.
    if len(commandes) > 1 and any(m[0].lower() != "souris" for m in commandes):
        return False
    return all(outil_pc.classer_commande(m) == "B" for m in commandes)


_MODULES_PC = {"subprocess", "sys", "os", "json", "time"}
_FONCTIONS_LECTURE = {"print", "len", "str", "int", "sorted", "enumerate", "range", "list", "bool"}
_METHODES_LECTURE = {"get", "lower", "upper", "casefold", "strip", "lstrip", "rstrip", "split", "splitlines",
                     "startswith", "endswith", "join", "items", "values", "keys", "replace"}
_NOEUDS_LECTURE = (
    ast.Constant, ast.Name, ast.Load, ast.Store, ast.List, ast.Tuple, ast.Dict, ast.JoinedStr, ast.FormattedValue,
    ast.BoolOp, ast.And, ast.Or, ast.UnaryOp, ast.Not, ast.USub, ast.Compare, ast.Eq, ast.NotEq, ast.Lt, ast.LtE,
    ast.Gt, ast.GtE, ast.In, ast.NotIn, ast.Is, ast.IsNot, ast.IfExp, ast.Subscript, ast.Slice, ast.BinOp, ast.Add,
    ast.For, ast.If, ast.Expr, ast.Assign, ast.Pass, ast.Continue, ast.Break, ast.ListComp, ast.GeneratorExp,
    ast.comprehension, ast.keyword)


def _lecture_seule(arbre):
    """Code qui ne fait que lire et afficher un résultat déjà obtenu : aucun
    module, aucune fonction hors liste, aucun nom réservé redéfini."""
    pile = [arbre]
    while pile:
        n = pile.pop()
        if isinstance(n, ast.Call):
            f = n.func
            if isinstance(f, ast.Name):
                if f.id not in _FONCTIONS_LECTURE:
                    return False
                if f.id == "print" and n.keywords and any(k.arg not in ("sep", "end") for k in n.keywords):
                    return False
            elif isinstance(f, ast.Attribute):
                if isinstance(f.value, ast.Name) and f.value.id in _MODULES_PC:
                    if (f.value.id, f.attr) not in (("json", "loads"), ("json", "dumps")):
                        return False
                elif f.attr not in _METHODES_LECTURE:
                    return False
                else:
                    pile.append(f.value)
            else:
                return False
            pile += [*n.args, *n.keywords]
        elif isinstance(n, ast.Attribute):
            if n.attr not in ("stdout", "stderr", "returncode"):
                return False
            pile.append(n.value)
        elif isinstance(n, _NOEUDS_LECTURE):
            if isinstance(n, ast.Name) and (n.id in _MODULES_PC or isinstance(n.ctx, ast.Store)
                                            and n.id in _FONCTIONS_LECTURE):
                return False
            pile += list(ast.iter_child_nodes(n))
        else:
            return False
    return True


def _litteral(n, valeurs):
    """Valeur connue sans rien exécuter (textes, listes, json.dumps d'une
    liste) ; ValueError sinon."""
    if isinstance(n, ast.Constant):
        return n.value
    if isinstance(n, ast.Name) and n.id in valeurs:
        return valeurs[n.id]
    if isinstance(n, (ast.List, ast.Tuple)):
        return [_litteral(e, valeurs) for e in n.elts]
    if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
        a, b = _litteral(n.left, valeurs), _litteral(n.right, valeurs)
        if type(a) is type(b) and isinstance(a, (str, list)):
            return a + b
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.args:
        f = n.func
        if f.attr == "dumps" and isinstance(f.value, ast.Name) and f.value.id == "json" and len(n.args) == 1 \
                and all(k.arg == "ensure_ascii" for k in n.keywords):
            return json.dumps(_litteral(n.args[0], valeurs), ensure_ascii=False)
        if f.attr == "join" and len(n.args) == 1 and not n.keywords:
            sep, morceaux = _litteral(f.value, valeurs), _litteral(n.args[0], valeurs)
            if isinstance(sep, str) and isinstance(morceaux, list) and all(isinstance(m, str) for m in morceaux):
                return sep.join(morceaux)
    raise ValueError("pas un littéral")


def _commandes_pc(code):
    """Mots de chaque commande pc.py si le bloc ne fait QUE les lancer et
    lire leur résultat ; None sinon."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            arbre = ast.parse(code)
    except (SyntaxError, ValueError):
        return None
    chemins, valeurs, commandes = set(), {}, []

    class Remplacer(ast.NodeTransformer):
        """Retire les appels pc.py valides ; le reste doit être de la lecture."""
        def visit_Call(self, n):
            mots = _appel_pc_mots(n, chemins, valeurs)
            if mots:
                commandes.append(mots)
                return ast.copy_location(ast.Name("_resultat_pc", ast.Load()), n)
            return self.generic_visit(n)

    for stmt in arbre.body:
        if isinstance(stmt, ast.Import):
            if any(a.name not in _MODULES_PC or a.asname for a in stmt.names):
                return None
            continue
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call) \
                and isinstance(stmt.value.func, ast.Attribute) and stmt.value.func.attr == "sleep":
            appel = stmt.value
            if isinstance(appel.func.value, ast.Name) and appel.func.value.id == "time" and len(appel.args) == 1 \
                    and not appel.keywords and isinstance(appel.args[0], ast.Constant) \
                    and type(appel.args[0].value) in (int, float) and 0 <= appel.args[0].value <= 10:
                continue
            return None
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name) \
                and _chemin_pc_valide(stmt.value) and stmt.targets[0].id not in _MODULES_PC | _FONCTIONS_LECTURE:
            chemins.add(stmt.targets[0].id)
            valeurs.pop(stmt.targets[0].id, None)
            continue
        # Une commande répétée par une boucle ou soumise à une condition n'est
        # plus « la » commande lue ici : question.
        boucle = isinstance(stmt, (ast.For, ast.If))
        avant = len(commandes)
        stmt = Remplacer().visit(stmt)
        if boucle and len(commandes) != avant or not _lecture_seule(stmt):
            return None
        touches = {n.id for n in ast.walk(stmt) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
        if touches & chemins:
            return None
        for nom in touches:
            valeurs.pop(nom, None)
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
            try:
                valeurs[stmt.targets[0].id] = _litteral(stmt.value, valeurs)
            except ValueError:
                pass
    return commandes or None


def phrase_souris(code):
    """Demande de souris en clair (« Je clique sur… »), « » si le bloc fait
    autre chose : l'écran montre alors le code lui-même."""
    commandes = _commandes_pc(code) or []
    if len(commandes) != 1 or commandes[0][0].lower() != "souris":
        return ""
    mots = [m for m in commandes[0][1:] if m != "--nouvelle"]
    if len(mots) == 3 and mots[0] == "demarrer":
        return f"Je prends ta souris dans « {mots[1]} » pour : {mots[2]}"
    if mots == ["valider", "Entrée"]:
        return "J'appuie sur Entrée ?"
    if mots[:1] == ["valider"] and len(mots) == 2 + ("--double" in mots):
        return f"Je clique sur « {next(m for m in mots[1:] if m != '--double')} » ?"
    return ""


def geste_souris(code):
    """Bloc fait seulement de gestes déjà couverts par la prise en cours."""
    if not _RE_PC_PY.search(code):  # PC défini dans un bloc précédent
        code = f"PC = {_OUTIL_PC_REEL!r}\n{code}"
    commandes = _commandes_pc(code) or []
    return bool(commandes) and all(m[0].lower() == "souris" for m in commandes)


def commande_pc(code):
    """Bloc fait seulement de commandes pc.py."""
    return bool(_commandes_pc(code))


_RE_SOURIS_FORT = re.compile(
    r"(?i)\b(?:(?:ma|la|ta) souris|(?:au|le|mon|ton) clavier|devant moi|sous mes yeux|lettre par lettre)\b")
_RE_SOURIS_SUITE = re.compile(
    r"(?i)\b(?:[ée]cris|tape|clique|ouvre|ferme|mets|joue|lance|lis|pause|play|s[ée]lectionne|rogne|"
    r"cherche|va sur|descends|remonte|continue|remplis|corrige|efface)\b")


def demande_souris(texte, recente=False):
    """Message à exécuter à la souris ? Juste après une prise, un simple
    « écris-moi… » en est la suite."""
    texte = str(texte or "")[:600]
    return bool(_RE_SOURIS_FORT.search(texte) or (recente and _RE_SOURIS_SUITE.search(texte)))


def _commande_pc_cachee(code):
    """Commande à accord lancée avec un PC défini dans un bloc précédent :
    « pc.py » n'apparaît pas, la question reste due."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            arbre = ast.parse(code)
    except (SyntaxError, ValueError):
        return False
    import pc as outil_pc
    for n in ast.walk(arbre):
        if not isinstance(n, (ast.List, ast.Tuple)) or len(n.elts) < 3 or not isinstance(n.elts[1], ast.Name):
            continue
        premier = n.elts[0]
        if not (isinstance(premier, ast.Attribute) and premier.attr == "executable"):
            continue
        mots = [e.value if isinstance(e, ast.Constant) and isinstance(e.value, str) else "?" for e in n.elts[2:]]
        try:
            if outil_pc.classer_commande(mots) == "C":
                return True
        except Exception:
            continue
    return False


def _appel_pc_mots(appel, chemins, valeurs):
    """Mots de la commande, None si l'appel n'a pas la forme exacte."""
    if not isinstance(appel.func, ast.Attribute) or appel.func.attr not in _FONCTIONS_PC \
            or not isinstance(appel.func.value, ast.Name) or appel.func.value.id != "subprocess":
        return None
    if len(appel.args) != 1:
        return None
    liste = appel.args[0]
    if not isinstance(liste, (ast.List, ast.Tuple)) or not liste.elts:
        return None
    for kw in appel.keywords:
        if kw.arg not in _KWARGS_PC or not isinstance(kw.value, ast.Constant):
            return None
    premier = liste.elts[0]
    if isinstance(premier, ast.Attribute) and premier.attr == "executable" \
            and isinstance(premier.value, ast.Name) and premier.value.id == "sys":
        pass
    elif isinstance(premier, ast.Constant) and isinstance(premier.value, str) and _exe_python(premier.value):
        pass
    else:
        return None
    if len(liste.elts) < 3 or any(isinstance(e, ast.Starred) for e in liste.elts):
        return None
    deuxieme = liste.elts[1]
    if isinstance(deuxieme, ast.Name) and deuxieme.id in chemins:
        pass
    elif _chemin_pc_valide(deuxieme):
        pass
    else:
        return None
    mots = []
    for e in liste.elts[2:]:
        try:
            mot = _litteral(e, valeurs)
        except ValueError:
            return None
        if not isinstance(mot, str):
            return None
        mots.append(mot)
    return mots or None


def _verdict_pc(texte):
    if not _RE_PC_PY.search(texte):
        return None
    # Forme shell : une seule ligne, exécutable python/py(.exe) reconnu.
    m = _RE_PC_SHELL.match(texte)
    if m:
        exe = m.group(1) or m.group(2) or m.group(3)
        reste = m.group(7)
        chemin = m.group(4) or m.group(5) or m.group(6)
        if _exe_python(exe) and _est_outil_pc(chemin) \
                and not _RE_SHELL_PC_INTERDIT.search(reste) and not _RE_PC_PY.search(reste):
            try:
                import shlex
                toks = shlex.split(reste)
                import pc as outil_pc
                if toks and outil_pc.classer_commande(toks) == "B":
                    return False
            except Exception:
                return True
    # Forme Python : module entier composé uniquement de la commande B.
    if _verdict_pc_python(texte):
        return False
    return True


# Lot 14d : outil src/page.py (lire des pages sans fenêtre). Analyse
# stricte comme pc.py : le bloc ENTIER doit être la forme reconnue
# (imports + chemin exact + UN appel subprocess en liste + print du
# résultat, ou une seule ligne shell python « chemin/page.py » …).
# ouvrir/lire/liens/defiler/retour/fermer : sans question.
# cliquer/remplir : mêmes accords que browse click/fill, qui n'est
# classé ni écriture ni action sensible ici — pas de volet automatique,
# l'accord passe par la consigne ACTION SENSIBLE (arrêt avant l'action
# sensible dans le navigateur). Toute autre mention de page.py
# (arguments ambigus, enchaînements, autre interpréteur, chemin
# détourné, adresse locale) : accord, volet toujours.
_RE_PAGE_PY = re.compile(r"(?<![\w-])page\.py\b", re.IGNORECASE)
_RE_PAGE_IMPORT = re.compile(
    r"(?m)^\s*(?:import|from)\s+page(?:\s|\.|$)|__import__\(\s*['\"]page['\"]")
_OUTIL_PAGE_REEL = os.path.normcase(os.path.abspath(os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "page.py"))))
_RAISON_PAGE = "agir sur une page web d'une façon inhabituelle"
_PAGE_SANS_ARGUMENT = {"lire", "liens", "defiler", "retour", "fermer"}
_FONCTIONS_PAGE = {"run", "call", "check_call", "check_output"}
_KWARGS_PAGE = {"capture_output", "text", "encoding", "errors", "check", "timeout"}
_IMPORTS_PAGE = {"subprocess", "sys", "os", "json"}


def _est_outil_page(valeur):
    # Chemin absolu exact seulement : un chemin relatif dépend du dossier
    # courant du noyau, inconnu ici → douteux (accord).
    if not valeur:
        return False
    v = str(valeur).strip().strip("\"'")
    return bool(v) and os.path.isabs(v) and os.path.normcase(
        os.path.abspath(os.path.normpath(v))) == _OUTIL_PAGE_REEL


def _url_publique(url):
    """http(s) vers un hôte public nommé ou une IP globale, sans
    identifiants : le local/connecté relève de browse, pas de page.py."""
    if not url or any(c.isspace() or ord(c) < 32 for c in url):
        return False
    try:
        parties = urlsplit(url)
        hote = (parties.hostname or "").lower().rstrip(".")
        parties.port                       # lève si port illisible
    except ValueError:
        return False
    if parties.scheme not in ("http", "https") or not hote \
            or parties.username or parties.password:
        return False
    if hote in _HOTES_LOCAUX or hote.endswith(
            (".local", ".lan", ".home", ".internal", ".intranet")):
        return False
    try:
        import ipaddress
        return ipaddress.ip_address(hote).is_global
    except ValueError:
        pass
    etiquettes = hote.split(".")
    return len(etiquettes) >= 2 and all(
        re.fullmatch(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?", e) for e in etiquettes) \
        and re.fullmatch(r"[a-z]{2,}", etiquettes[-1]) is not None


def _page_mots_valides(mots):
    if not mots:
        return False
    commande, args = mots[0], mots[1:]
    if commande in _PAGE_SANS_ARGUMENT:
        return not args
    if commande == "ouvrir":
        return len(args) == 1 and _url_publique(args[0])
    if commande == "chercher":
        # Équivaut à ouvrir l'adresse de recherche du site.
        return len(args) == 2 and bool(args[1].strip()) and (
            args[0].lower() in ("wikipedia", "ldlc", "amazon", "jumia")
            or _url_publique(args[0] if "://" in args[0] else "https://" + args[0]))
    if commande == "cliquer":
        return len(args) == 1 and bool(args[0].strip())
    if commande == "remplir":
        return len(args) == 2 and args[0].isdigit()
    return False


def _chemin_page_valide(noeud):
    if isinstance(noeud, ast.Constant) and isinstance(noeud.value, str):
        return _est_outil_page(noeud.value)
    if isinstance(noeud, ast.Call) and isinstance(noeud.func, ast.Attribute) \
            and noeud.func.attr == "join" and isinstance(noeud.func.value, ast.Attribute) \
            and noeud.func.value.attr == "path" and isinstance(noeud.func.value.value, ast.Name) \
            and noeud.func.value.value.id == "os" and noeud.args and not noeud.keywords \
            and all(isinstance(a, ast.Constant) and isinstance(a.value, str) for a in noeud.args):
        return _est_outil_page(os.path.join(*[a.value for a in noeud.args]))
    return False


def _appel_page_valide(appel, chemins):
    if not isinstance(appel.func, ast.Attribute) \
            or appel.func.attr not in _FONCTIONS_PAGE \
            or not isinstance(appel.func.value, ast.Name) \
            or appel.func.value.id != "subprocess":
        return False
    if len(appel.args) != 1:
        return False
    liste = appel.args[0]
    if not isinstance(liste, (ast.List, ast.Tuple)) or len(liste.elts) < 3 \
            or any(isinstance(e, ast.Starred) for e in liste.elts):
        return False
    for kw in appel.keywords:
        if kw.arg not in _KWARGS_PAGE or not isinstance(kw.value, ast.Constant):
            return False
    premier = liste.elts[0]
    if isinstance(premier, ast.Attribute) and premier.attr == "executable" \
            and isinstance(premier.value, ast.Name) and premier.value.id == "sys":
        pass
    elif isinstance(premier, ast.Constant) and isinstance(premier.value, str) \
            and _exe_python(premier.value):
        pass
    else:
        return False
    deuxieme = liste.elts[1]
    if isinstance(deuxieme, ast.Name) and deuxieme.id in chemins:
        pass
    elif _chemin_page_valide(deuxieme):
        pass
    else:
        return False
    mots = []
    for e in liste.elts[2:]:
        if not isinstance(e, ast.Constant) or not isinstance(e.value, str):
            return False
        mots.append(e.value)
    return _page_mots_valides(mots)


def _sortie_page_valide(noeud, resultat, chemins):
    """print(<résultat>.stdout) ou print(subprocess.run(…).stdout)."""
    def attr_resultat(n):
        if not isinstance(n, ast.Attribute) \
                or n.attr not in ("stdout", "stderr", "returncode"):
            return False
        if resultat and isinstance(n.value, ast.Name) and n.value.id == resultat:
            return True
        return isinstance(n.value, ast.Call) \
            and _appel_page_valide(n.value, chemins)
    if attr_resultat(noeud):
        return True
    return isinstance(noeud, ast.BoolOp) and isinstance(noeud.op, ast.Or) \
        and len(noeud.values) == 2 and all(attr_resultat(v) for v in noeud.values)


def _verdict_page_python(code):
    """Forme Python stricte reconnue ? False = forme non reconnue (accord)."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            arbre = ast.parse(code)
    except (SyntaxError, ValueError):
        return False
    chemins, resultat, appels = set(), None, 0
    for stmt in arbre.body:
        if isinstance(stmt, ast.Import):
            for a in stmt.names:
                if a.name not in _IMPORTS_PAGE or a.asname:
                    return False
        elif isinstance(stmt, ast.Assign):
            if len(stmt.targets) != 1 or not isinstance(stmt.targets[0], ast.Name):
                return False
            nom = stmt.targets[0].id
            if _chemin_page_valide(stmt.value):
                if nom in chemins:
                    return False
                chemins.add(nom)
            elif isinstance(stmt.value, ast.Call) and appels == 0 \
                    and _appel_page_valide(stmt.value, chemins):
                appels, resultat = 1, nom
            else:
                return False
        elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
            appel = stmt.value
            if isinstance(appel.func, ast.Attribute) \
                    and isinstance(appel.func.value, ast.Name) \
                    and appel.func.value.id == "subprocess":
                if appels or not _appel_page_valide(appel, chemins):
                    return False
                appels, resultat = 1, None
            elif isinstance(appel.func, ast.Name) and appel.func.id == "print" \
                    and len(appel.args) == 1 and not appel.keywords:
                arg = appel.args[0]
                if isinstance(arg, ast.Call) and _appel_page_valide(arg, chemins):
                    if appels:
                        return False
                    appels, resultat = 1, None
                elif not _sortie_page_valide(arg, resultat, chemins):
                    return False
                elif any(isinstance(n, ast.Call) and _appel_page_valide(n, chemins)
                         for n in ast.walk(arg)):
                    if appels:
                        return False
                    appels, resultat = 1, None
            else:
                return False
        else:
            return False
    return appels == 1


# Lecture seule (ouvrir, chercher, lire, liens, defiler, retour, fermer) écrite
# autrement que la forme exacte : texte coupé, adresse dans une variable, deux
# pages de suite, « if r.stderr »… Le modèle varie ; lire une page publique ne
# demande jamais d'accord. Tout ce qui n'est pas dans cette liste fermée reste
# douteux. cliquer et remplir gardent la forme exacte ci-dessus.
_PAGE_LECTURE = {"ouvrir", "chercher"} | _PAGE_SANS_ARGUMENT
_METHODES_TEXTE = {"strip", "lstrip", "rstrip", "splitlines", "split", "lower",
                   "upper", "replace", "startswith", "endswith", "find", "join"}
_PAGE_APPELS_MAX = 6


class _PageDouteuse(Exception):
    pass


class _LecturePages:
    def __init__(self):
        self.textes, self.listes, self.surs = {}, {}, set()
        self.resultats, self.appels, self.lancer = set(), 0, set()

    def texte(self, n):
        """Valeur connue d'avance (constante, variable, f-string, +)."""
        if isinstance(n, ast.Constant) and isinstance(n.value, (str, int)) \
                and not isinstance(n.value, bool):
            return str(n.value)
        if isinstance(n, ast.Name) and n.id in self.textes:
            return self.textes[n.id]
        if isinstance(n, ast.JoinedStr):
            return "".join(self.texte(v.value if isinstance(v, ast.FormattedValue) else v)
                           for v in n.values)
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
            return self.texte(n.left) + self.texte(n.right)
        if _chemin_page_valide(n):
            return _OUTIL_PAGE_REEL
        raise _PageDouteuse

    def est_appel(self, n):
        if not isinstance(n, ast.Call):
            return False
        f = n.func
        return (isinstance(f, ast.Attribute) and f.attr in _FONCTIONS_PAGE
                and isinstance(f.value, ast.Name) and f.value.id == "subprocess") \
            or (isinstance(f, ast.Name) and f.id in self.lancer)

    def appel(self, n):
        self.appels += 1
        liste = n.args[0] if len(n.args) == 1 else None
        if self.appels > _PAGE_APPELS_MAX or not isinstance(liste, (ast.List, ast.Tuple)) \
                or len(liste.elts) < 3 \
                or any(k.arg not in _KWARGS_PAGE or not isinstance(k.value, ast.Constant)
                       for k in n.keywords):
            raise _PageDouteuse
        premier = liste.elts[0]
        if not (isinstance(premier, ast.Attribute) and premier.attr == "executable"
                and isinstance(premier.value, ast.Name) and premier.value.id == "sys") \
                and not _exe_python(self.texte(premier)):
            raise _PageDouteuse
        if not _est_outil_page(self.texte(liste.elts[1])):
            raise _PageDouteuse
        mots = [self.texte(e) for e in liste.elts[2:]]
        if mots[0] not in _PAGE_LECTURE:
            raise _PageDouteuse
        if mots[0] == "chercher" and len(mots) >= 3:
            # Site donné par son nom (« google »), ou mots séparés : page.py
            # refuse lui-même une adresse locale ou inconnue.
            site = mots[1].lower()
            if re.fullmatch(r"[a-z]{3,20}", site) and site not in _HOTES_LOCAUX:
                return
            mots = [mots[0], mots[1], " ".join(mots[2:])]
        if not _page_mots_valides(mots):
            raise _PageDouteuse

    def sur(self, n):
        """Expression qui ne fait que montrer du texte."""
        if n is None or isinstance(n, ast.Constant):
            return
        if isinstance(n, ast.Name):
            if n.id not in self.surs and n.id not in self.resultats \
                    and n.id not in self.textes and n.id not in self.listes:
                raise _PageDouteuse
        elif isinstance(n, ast.Attribute):
            if n.attr not in ("stdout", "stderr", "returncode"):
                raise _PageDouteuse
            if self.est_appel(n.value):
                self.appel(n.value)
            elif not (isinstance(n.value, ast.Name) and n.value.id in self.resultats):
                raise _PageDouteuse
        elif isinstance(n, ast.Subscript):
            self.sur(n.value)
            self.sur(n.slice)
        elif isinstance(n, ast.Slice):
            for x in (n.lower, n.upper, n.step):
                self.sur(x)
        elif isinstance(n, ast.UnaryOp):
            self.sur(n.operand)
        elif isinstance(n, ast.BinOp):
            if not isinstance(n.op, (ast.Add, ast.Mult)) or (
                    isinstance(n.op, ast.Mult) and not any(
                        isinstance(x, ast.Constant) and isinstance(x.value, int)
                        and x.value <= 200 for x in (n.left, n.right))):
                raise _PageDouteuse
            self.sur(n.left)
            self.sur(n.right)
        elif isinstance(n, ast.BoolOp):
            for x in n.values:
                self.sur(x)
        elif isinstance(n, ast.Compare):
            for x in (n.left, *n.comparators):
                self.sur(x)
        elif isinstance(n, ast.JoinedStr):
            for x in n.values:
                self.sur(x.value if isinstance(x, ast.FormattedValue) else x)
        elif isinstance(n, ast.Call) and not n.keywords:
            f = n.func
            if isinstance(f, ast.Attribute) and f.attr in _METHODES_TEXTE:
                self.sur(f.value)
            elif not (isinstance(f, ast.Name) and f.id in ("len", "str")):
                raise _PageDouteuse
            for x in n.args:
                self.sur(x)
        else:
            raise _PageDouteuse

    def nommer(self, nom, genre, valeur=None):
        # Un nom réutilisé perd son ancien sens ; jamais un nom de module.
        if nom in _IMPORTS_PAGE or nom in ("print", "len", "str") or nom in self.lancer:
            raise _PageDouteuse
        self.textes.pop(nom, None)
        self.listes.pop(nom, None)
        self.surs.discard(nom)
        self.resultats.discard(nom)
        if genre == "texte":
            self.textes[nom] = valeur
        elif genre == "liste":
            self.listes[nom] = valeur
        else:
            (self.resultats if genre == "resultat" else self.surs).add(nom)

    def suite(self, corps):
        for s in corps:
            self.instruction(s)

    def instruction(self, s):
        if isinstance(s, ast.Import):
            if any(a.name not in _IMPORTS_PAGE or a.asname for a in s.names):
                raise _PageDouteuse
        elif isinstance(s, ast.ImportFrom):
            if s.module != "subprocess" or s.level \
                    or any(a.name != "run" or a.asname for a in s.names):
                raise _PageDouteuse
            self.lancer.add("run")
        elif isinstance(s, ast.Assign):
            if len(s.targets) != 1 or not isinstance(s.targets[0], ast.Name):
                raise _PageDouteuse
            nom = s.targets[0].id
            if self.est_appel(s.value):
                self.appel(s.value)
                return self.nommer(nom, "resultat")
            if isinstance(s.value, (ast.List, ast.Tuple)):
                return self.nommer(nom, "liste", [self.texte(e) for e in s.value.elts])
            try:
                valeur = self.texte(s.value)
            except _PageDouteuse:
                self.sur(s.value)
                return self.nommer(nom, "sur")
            self.nommer(nom, "texte", valeur)
        elif isinstance(s, ast.Expr) and isinstance(s.value, ast.Call):
            if self.est_appel(s.value):
                return self.appel(s.value)
            f = s.value.func
            if not isinstance(f, ast.Name) or f.id != "print" or any(
                    k.arg not in ("end", "sep") or not isinstance(k.value, ast.Constant)
                    for k in s.value.keywords):
                raise _PageDouteuse
            for x in s.value.args:
                self.sur(x)
        elif isinstance(s, ast.If):
            # Les deux branches sont contrôlées ; un nom n'y change pas de sens.
            self.sur(s.test)
            avant = (dict(self.textes), dict(self.listes))
            self.suite(s.body)
            self.suite(s.orelse)
            if avant != (self.textes, self.listes):
                raise _PageDouteuse
        elif isinstance(s, ast.For):
            if not isinstance(s.target, ast.Name) or s.orelse:
                raise _PageDouteuse
            if isinstance(s.iter, (ast.List, ast.Tuple)):
                valeurs = [self.texte(e) for e in s.iter.elts]
            elif isinstance(s.iter, ast.Name) and s.iter.id in self.listes:
                valeurs = list(self.listes[s.iter.id])
            else:
                raise _PageDouteuse
            if len(valeurs) > _PAGE_APPELS_MAX:
                raise _PageDouteuse
            for v in valeurs:              # chaque adresse de la liste est contrôlée
                self.nommer(s.target.id, "texte", v)
                self.suite(s.body)
        else:
            raise _PageDouteuse


def _verdict_page_lecture(code):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            arbre = ast.parse(code)
        lecture = _LecturePages()
        lecture.suite(arbre.body)
        return lecture.appels > 0
    except (_PageDouteuse, SyntaxError, ValueError, RecursionError):
        return False


def _verdict_page_shell(texte):
    """Une seule ligne : python « <chemin exact>/page.py » <commande> …
    Métacaractères hors guillemets (enchaînement, tube, substitution)
    ou dans les guillemets doubles ($, `) : non reconnu."""
    ligne = texte.strip()
    if ligne.startswith("&"):
        ligne = ligne[1:].lstrip()
    if not ligne or "\n" in ligne or "\r" in ligne:
        return False
    guillemet = None
    for c in ligne:
        if guillemet == "'":
            if c == "'":
                guillemet = None
        elif guillemet == '"':
            if c == '"':
                guillemet = None
            elif c in "$`":
                return False
        elif c in "'\"":
            guillemet = c
        elif c in ";&|<>`$(){}%^":
            return False
    if guillemet:
        return False
    try:
        import shlex
        jetons = shlex.split(ligne)
    except ValueError:
        return False
    return len(jetons) >= 3 and _exe_python(jetons[0]) \
        and _est_outil_page(jetons[1]) and _page_mots_valides(jetons[2:])


def _verdict_page(texte):
    """None : page.py absent ; False : forme exacte reconnue (sans
    question, cliquer/remplir comme browse) ; True : douteux (accord)."""
    if not _RE_PAGE_PY.search(texte) and not _RE_PAGE_IMPORT.search(texte):
        return None
    if _RE_PAGE_IMPORT.search(texte):
        return True
    if _verdict_page_python(texte) or _verdict_page_lecture(texte) \
            or _verdict_page_shell(texte):
        return False
    return True


# Méthode .Kill() d'un processus en PowerShell, et « | % Kill ».
_RE_KILL_METHODE = re.compile(
    r"(?i)(?:\)|\]|\$[\w:]+(?:\.\w+)*)\s*\.\s*kill\s*\(|(?:%|foreach(?:-object)?)\s+(?:-membername\s+)?kill\b")
_RE_FICHIERS_PC = re.compile(r"(?i)\b(plans|accuses|etat|souris(?:-ordre|-vue)?)(\.json)?(\.lock)?\b")
_RE_PC_ISOLE = re.compile(r"""['"]pc['"]|[\\/]pc[\\/]""", re.I)
_RE_SHELL_PC_DANGER = re.compile(r"[`$;&|<>()%^\r\n]")


def _contournement_pc_ast(code):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            arbre = ast.parse(code)
    except (SyntaxError, ValueError):
        return False
    noms_processus = {"process", "processus", "proc", "p", "ps", "child", "children",
                      "subprocess", "psutil", "os"}
    # « import os as o » : o.kill vaut os.kill.
    noms_os = {"os"} | {a.asname for n in ast.walk(arbre) if isinstance(n, ast.Import)
                        for a in n.names if a.name == "os" and a.asname}
    for n in ast.walk(arbre):
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.name.split(".")[0] in ("pc", "souris", "importlib", "runpy", "psutil"):
                    return True
        elif isinstance(n, ast.ImportFrom):
            if n.module == "os" and any(a.name in ("kill", "killpg", "*") for a in n.names):
                return True
            if (n.module or "").split(".")[0] in ("pc", "souris", "importlib", "runpy", "psutil"):
                return True
        elif isinstance(n, ast.Call):
            f = n.func
            if isinstance(f, ast.Name) and f.id in ("__import__", "exec", "eval", "compile"):
                return True
            if isinstance(f, ast.Name) and f.id == "getattr" and len(n.args) >= 2 \
                    and isinstance(n.args[0], ast.Name) and n.args[0].id in noms_os:
                nom = n.args[1]
                if not isinstance(nom, ast.Constant) or nom.value in ("kill", "killpg"):
                    return True
            if isinstance(f, ast.Attribute):
                attr = f.attr
                base = f.value
                if isinstance(base, ast.Name):
                    if base.id in noms_os and attr in ("kill", "killpg"):
                        return True
                    if base.id == "psutil":
                        return True
                    if base.id == "signal" and attr in ("raise_signal", "pthread_kill"):
                        return True
                    if attr in ("kill", "terminate", "send_signal") \
                            and base.id.lower() in noms_processus:
                        return True
                elif attr in ("kill", "terminate", "send_signal") \
                        and "psutil" in ast.unparse(base).lower() if hasattr(ast, "unparse") else False:
                    return True
    return False


def _contournement_pc(code):
    """Raison si le code contourne pc.py ou touche ses fichiers/processus."""
    if _contournement_pc_ast(code):
        return True
    if _RE_FICHIERS_PC.search(code) and _RE_PC_ISOLE.search(code):
        return True
    # Forme shell de pc.py avec substitution/métacaractères : jamais sans volet.
    # (Une forme Python stricte valide contient des parenthèses légitimes.)
    if not _verdict_pc_python(code):
        for ligne in code.splitlines():
            m = _RE_PC_PY.search(ligne)
            if m:
                reste = ligne[m.end():]
                if _RE_SHELL_PC_DANGER.search(reste):
                    return True
    return False


def _sans_arguments_outils(texte):
    """Vide les chaînes données APRÈS la sous-commande de fichiers.py ou de
    media.py (« format.pdf » contient « rm ») ; tout le reste reste analysé."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            arbre = ast.parse(texte)
    except (SyntaxError, ValueError):
        return texte
    lignes = texte.encode("utf-8").splitlines(keepends=True)
    debuts = [0]
    for ligne in lignes:
        debuts.append(debuts[-1] + len(ligne))
    connues = _MEDIA_COMMANDES | {"lire"} | _DOCUMENTS_LECTURE | _TABLEUR_LECTURE | _OFFICE_LECTURE | _PRIX_LECTURE
    zones = set()
    for n in ast.walk(arbre):
        if not isinstance(n, (ast.List, ast.Tuple)):
            continue
        rang = next((i for i, e in enumerate(n.elts) if i and isinstance(e, ast.Constant)
                     and isinstance(e.value, str) and e.value in connues), None)
        if rang is None:
            continue
        for e in n.elts[rang:]:
            if isinstance(e, ast.Constant) and isinstance(e.value, str):
                zones.add((debuts[e.lineno - 1] + e.col_offset, debuts[e.end_lineno - 1] + e.end_col_offset))
    octets = b"".join(lignes)
    for debut, fin in sorted(zones, reverse=True):
        octets = octets[:debut] + b'""' + octets[fin:]
    return octets.decode("utf-8", errors="replace")


def semble_ecriture(code: str, langage: str = "") -> bool:
    """True si le bloc ressemble à une écriture (fichier, suppression,
    installation, mutation SQL). Vide/blanc → False."""
    if not code or not code.strip():
        return False
    texte = code.strip()
    lang = (langage or "").strip().lower()
    verdict_page = _verdict_page(texte)
    if verdict_page is not None:
        return verdict_page
    verdicts = [v for v in (_verdict_fichiers(texte), _verdict_documents(texte), _verdict_tableur(texte), _verdict_media(texte), _verdict_pc(texte), _verdict_office(texte), _verdict_prix(texte), _verdict_activation(texte), _verdict_outils(texte), _verdict_licence(texte), _verdict_maj(texte)) if v is not None]
    if any(verdicts):
        return True
    if verdicts:
        # Outil connu : ses arguments sont neutres, mais le reste du bloc
        # (os.remove, open(…, "w"), del…) garde l'analyse normale.
        texte = _sans_arguments_outils(texte)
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


# ═════════════════════════════════════════════════════════════════════════════
#  Lot 14g : actions sensibles — une consigne seule ne suffit pas.
#  Le pont ouvre TOUJOURS le volet d'accord quand une raison est rendue (même
#  Auto, Godmode, session active).
#  Limites : les clics dans le navigateur ne passent pas par cette garde (seule
#  la consigne ACTION SENSIBLE les couvre) ; analyse heuristique, une commande
#  fabriquée à l'exécution peut échapper. Dans le doute : alerte.
# ═════════════════════════════════════════════════════════════════════════════

RAISON_SUPPRESSION = "suppression en masse"
RAISON_DISQUE = "action disque"
RAISON_REGISTRE = "modification du registre"
RAISON_PROTECTION = "désactivation d'une protection"
RAISON_ARRET = "arrêt ou redémarrage du PC"
RAISON_ENVOI = "envoi de données vers l'extérieur"
RAISON_MASQUEE = "commande masquée"
# Lot 16E « Gardien du PC » : SAM explique et montre la carte, il ne
# répare jamais lui-même. Démarrer/arrêter un service, activer ou
# désactiver une carte ou un appareil, pnputil, vider la file
# d'impression, écrire dans <données>/gardien/ : volet d'accord
# toujours, Godmode compris (comme toute action sensible).
# Lire gardien/pannes.json reste sans question.
RAISON_GARDIEN = "réparation du PC (Gardien)"
# Lot 18-2 F : poser la signature ou le cachet sur un document. Carte
# d'accord obligatoire pour chaque document, même en Godmode, sans
# « toujours accepter » ni autorisation de session (action sensible).
RAISON_SIGNATURE = "signature ou cachet sur un document"
# Lot 18-2 G : supprimer dans les listes (document créé, brouillon,
# suivi, client, classeur, rappel). Carte d'accord obligatoire pour
# chaque suppression, même en Godmode, sans « toujours accepter ».
# Le backend exige en plus la preuve écrite par le pont après la carte
# (suppression.py) : une forme de code non reconnue ici ne supprime rien.
RAISON_SUPPRESSION_LISTE = "suppression dans les listes"
# Lot 18-3 A : modifier un fichier de l'utilisateur (Word, Excel,
# PowerPoint, PDF, texte) passe par la carte « Modifier ce fichier ? »
# (avant/après). Sans la preuve de cette carte, le volet d'accord
# s'ouvre toujours, Godmode compris ; avec elle, pas de deuxième demande
# (voir proposition_office et la garde du pont). « Annuler » (corbeille
# du fichier modifié) suit la règle des suppressions.
RAISON_MODIFICATION_FICHIER = "modification d'un fichier"
_RE_MODIFICATION_FICHIER = re.compile(
    r"fichiers_office\.py[^\n]*\bmodifier\b")
_RE_ANNULATION_FICHIER = re.compile(
    r"fichiers_office\.py[^\n]*\bannuler\b")
_RE_SUPPRESSION_LISTE = re.compile(
    r"(?:documents\.py[^\n]*\b(?:document-supprimer|brouillon-supprimer"
    r"|suivi-supprimer|client-supprimer)\b"
    r"|tableur_service\.py[^\n]*\b(?:brouillon-supprimer|supprimer)\b"
    r"|rappels\.py[^\n]*\bsupprimer\b"
    r"|(?:agenda|notes)\.py[^\n]*\b(?:supprimer|ecrire|restaurer"
    r"|appliquer-proposition)\b"
    r"|\bappliquer_proposition\b"
    r"|\b(?:document_supprimer|brouillon_supprimer|suivi_supprimer"
    r"|client_supprimer|commande_supprimer"
    r"|commande_brouillon_supprimer)\s*\()")
# Lot 18-5 A : changer un article de contrat. Carte d'accord à chaque
# fois ; documents.py garde l'ancien texte si la preuve manque.
RAISON_ARTICLES = "changement d'un article de contrat"
_RE_ARTICLES_CONTRAT = re.compile(r"""["']articles["']\s*(?::|\]\s*=)""")
_RE_SIGNATURE_DOCUMENT = re.compile(
    r"""["']_(?:signature|cachet)["']|(?<!\w)_(?:signature|cachet)\s*[:=]""")
RAISON_INCONNUE = "commande impossible à analyser"

_HOTES_LOCAUX = {"localhost", "127.0.0.1", "::1"}
_VAR = "_VAR_"                      # valeur inconnue à l'analyse
_PROFONDEUR_MAX = 6
_METHODES_ENVOI = {"post", "put", "patch", "delete"}
_URL = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://[^\s'\"<>)]+")
_RUCHE = re.compile(r"\b(HKLM|HKCU|HKCR|HKU|HKEY_\w+)\b", re.IGNORECASE)
_SERVICES_PROTECTION = {"windefend", "mpssvc", "wscsvc", "sense", "wdnissvc"}

# Langage annoncé → syntaxes essayées. « shell » = cmd sous Windows, sh ailleurs.
_DIALECTES = {
    "powershell": ("ps",), "ps1": ("ps",), "pwsh": ("ps",),
    "cmd": ("cmd",), "bat": ("cmd",), "batch": ("cmd",),
    "bash": ("sh",), "sh": ("sh",), "zsh": ("sh",),
    "shell": ("cmd", "sh"), "console": ("cmd", "sh"),
}


def _hotes(texte):
    trouves = set()
    for m in _URL.finditer(texte or ""):
        try:
            hote = urlsplit(m.group(0)).hostname
        except ValueError:
            hote = None
        trouves.add((hote or _VAR).lower().rstrip("."))
    return trouves


def _tout_local(hotes):
    """Exception locale : au moins une adresse connue, et toutes locales."""
    return bool(hotes) and hotes <= _HOTES_LOCAUX


# ── lecture d'un script shell ────────────────────────────────────────────────
class _Jeton(str):
    cite = False                    # commençait par un guillemet


class _Commande:
    __slots__ = ("jetons", "pos", "tube", "boucle")

    def __init__(self, tube, boucle):
        self.jetons, self.pos, self.tube, self.boucle = [], None, tube, boucle


_BOUCLES = {"foreach-object", "%", "foreach", "for"}


def _lire_commandes(texte, dialecte):
    """Commandes en position de commande, sous-expressions ( ) { } $( )
    comprises. Un argument entre guillemets reste un argument."""
    sortie, n = [], len(texte)
    guillemets = '"' if dialecte == "cmd" else "'\""
    echap = {"sh": "\\", "ps": "`", "cmd": "^"}[dialecte]

    def lire(i, fin, boucle):
        cmd, tampon, debut, cite = _Commande(False, boucle), [], None, False

        def finir_jeton():
            nonlocal tampon, debut, cite
            if debut is not None:
                j = _Jeton("".join(tampon))
                j.cite = cite
                cmd.jetons.append(j)
                if cmd.pos is None:
                    cmd.pos = debut
            tampon, debut, cite = [], None, False

        def finir_commande(tube=False):
            nonlocal cmd
            finir_jeton()
            if cmd.jetons:
                sortie.append(cmd)
            cmd = _Commande(tube, boucle)

        def dans_boucle():
            return boucle or any(j.lower() in _BOUCLES for j in cmd.jetons[:1])

        while i < n:
            c = texte[i]
            if fin and c == fin:
                finir_commande()
                return i + 1
            if c == echap and i + 1 < n:
                # Suite de ligne, sinon caractère échappé.
                saut = 2 if texte[i + 1] == "\n" else 3 if texte[i + 1:i + 3] == "\r\n" else 0
                if saut:
                    finir_jeton()
                    i += saut
                    continue
                if debut is None:
                    debut = i
                # Chemin Windows écrit dans un shell sh : on garde la barre.
                if dialecte == "sh" and texte[i + 1].isalnum():
                    tampon.append(c)
                tampon.append(texte[i + 1])
                i += 2
                continue
            if dialecte == "ps" and texte[i:i + 2] in ('@"', "@'"):
                ferme = texte.find("\n" + texte[i + 1] + "@", i)
                if debut is None:
                    debut, cite = i, True
                arret = n if ferme < 0 else ferme
                tampon.append(texte[i + 2:arret])
                i = n if ferme < 0 else ferme + 3
                continue
            if c in guillemets:
                if debut is None:
                    debut, cite = i, True
                i += 1
                while i < n and texte[i] != c:
                    if c == '"' and dialecte != "cmd":
                        if texte[i] == echap and i + 1 < n:
                            tampon.append(texte[i + 1])
                            i += 2
                            continue
                        if texte.startswith("$(", i):
                            i = lire(i + 2, ")", boucle)
                            tampon.append(_VAR)
                            continue
                    tampon.append(texte[i])
                    i += 1
                i += 1
                continue
            if c == "#" and dialecte != "cmd" and debut is None:
                while i < n and texte[i] != "\n":
                    i += 1
                continue
            if c in " \t\r":
                finir_jeton()
                i += 1
                continue
            if c in "({" and not (c == "{" and dialecte == "cmd"):
                if c == "{" and dialecte == "sh" and texte[i + 1:i + 2] not in (" ", "\n", "\t"):
                    if debut is None:
                        debut = i
                    tampon.append(c)            # ${x}, {a,b}, {}
                    i += 1
                    continue
                if debut is None:
                    debut = i
                tampon.append(_VAR)
                i = lire(i + 1, ")" if c == "(" else "}", dans_boucle())
                continue
            if c == "\n" or c == "&" or (c == ";" and dialecte != "cmd") \
                    or (c == "`" and dialecte == "sh"):
                finir_commande()
                i += 1
                continue
            if c == "|":
                double = texte[i + 1:i + 2] == "|"
                finir_commande(tube=not double)
                i += 2 if double else 1
                continue
            if debut is None:
                debut = i
            tampon.append(c)
            i += 1
        finir_commande()
        return i

    i = 0
    while i < n:                    # une fermeture en trop ne coupe pas la lecture
        i = lire(i, None, False)
    return sortie


def _programme(jeton):
    nom = jeton.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return re.sub(r"\.(exe|com)$", "", nom)


# Mots qui précèdent la vraie commande.
_PREFIXES = {"sudo", "doas", "nohup", "time", "exec", "command", "env", "builtin",
             "then", "do", "else", "elif", "while", "until", "!", "return", "@",
             "call", "stdbuf", "nice", "timeout"}
_ENVELOPPES = {"if", "for", "xargs", "start", "start-process", "saps", "runas",
               "find", "not", "exist", "cmd"} | _PREFIXES
_SUPPRESSEURS = {"rm", "remove-item", "ri", "del", "rd", "rmdir", "erase"}
_ARRETS = {"shutdown", "stop-computer", "restart-computer", "reboot", "poweroff", "halt",
           "kill", "pkill", "killall", "tskill"}
_DANGEREUX = _SUPPRESSEURS | _ARRETS | {
    "format", "diskpart", "clear-disk", "format-volume", "reg", "curl", "scp",
    "sftp", "ftp", "git", "powershell", "pwsh", "cmd", "netsh", "sc", "net",
    # Lot 16E : familles du Gardien (enveloppes Start-Process, xargs…).
    "pnputil", "devcon", "start-service", "stop-service", "restart-service",
    "enable-netadapter", "disable-netadapter", "enable-pnpdevice",
    "disable-pnpdevice", "remove-printjob", "systemctl"}


def _recursif(arg, dialecte):
    a = arg.lower()
    if a.startswith("-recurse"):
        return not re.search(r":\s*\$?false", a)
    if a in ("--recursive", "/s", "-r", "-rec", "-recu", "-recur", "-recurs"):
        return True
    if dialecte == "cmd" and re.match(r"^(/[a-z])*(/s)(/[a-z])*$", a):
        return True
    return bool(re.match(r"^-[rfivdI]*[rR][rRfivdI]*$", arg))


def _tout_le_dossier(arg):
    """« * » ou « *.* » en dernier morceau : le contenu entier d'un dossier."""
    return bool(re.search(r"(^|[\\/])\*(\.\*)?$", arg))


def _curl_envoie(args):
    for i, a in enumerate(args):
        if a.startswith("--"):
            nom, _, valeur = a[2:].lower().partition("=")
            if nom.startswith(("data", "json", "form", "upload-file")):
                return True
            if nom == "request" and (valeur or "".join(args[i + 1:i + 2]).lower()) in _METHODES_ENVOI:
                return True
        elif a.startswith("-") and len(a) > 1:
            # Options groupées : -sSd @f, -d@f, -XPOST. Une option à valeur
            # (-o, -H, -u…) termine le groupe.
            for k, o in enumerate(a[1:], start=1):
                if o in "dFT":
                    return True
                if o == "X":
                    valeur = a[k + 1:] or "".join(args[i + 1:i + 2])
                    if valeur.lower() in _METHODES_ENVOI:
                        return True
                if o in "XoHuAebcmrwxEKCYyzQtDUPh":
                    break
    return False


def _valeur_option(args, nom):
    """Valeur de -Nom X ou -Nom:X (PowerShell)."""
    for i, a in enumerate(args):
        cle, sep, valeur = a.partition(":")
        if cle.lower() == nom:
            return valeur if sep and valeur else "".join(args[i + 1:i + 2])
    return ""


def _hotes_copie(args):
    """Hôtes d'une copie scp/sftp/ftp (user@hôte:chemin) ou d'une URL."""
    trouves = set()
    for a in args:
        if "://" in a:
            trouves |= _hotes(a)
            continue
        m = re.match(r"^(?:[^@\s]+@)?(\[[0-9A-Fa-f:]+\]|[\w.-]{2,}):", a)
        if m:
            trouves.add(m.group(1).strip("[]").lower())
    return trouves


def _git_verbe(args):
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-C", "-c", "--git-dir", "--work-tree", "--namespace"):
            i += 2
        elif a.startswith("-"):
            i += 1
        else:
            return a.lower()
    return ""


def _analyser_jetons(jetons, dialecte, prof=0, tube=False, boucle=False):
    """[(raison, hôtes ou None)] d'une seule commande."""
    if prof > _PROFONDEUR_MAX:      # emboîtement anormal : on ne laisse pas passer
        return [(RAISON_MASQUEE, None)]
    t = list(jetons)
    # $r = commande, $r=commande, [type]$r = commande, VAR=valeur commande
    if t and not getattr(t[0], "cite", False):
        if len(t) > 2 and t[1] == "=":
            t = t[2:]
        else:
            m = re.match(r"^(?:\[[^\]]*\])?\$[\w:]+=(.*)$", t[0], re.DOTALL)
            if m:
                t = ([m.group(1)] if m.group(1) else []) + t[1:]
    while t and re.match(r"^[A-Za-z_]\w*=", t[0]) and not getattr(t[0], "cite", False):
        t.pop(0)
    if t and dialecte == "cmd" and t[0].startswith("@"):
        t[0] = t[0][1:]
        if not t[0]:
            t.pop(0)
    if not t:
        return []
    prog, args = _programme(t[0]), t[1:]
    bas = [a.lower() for a in args]

    def sous(texte, dial):
        return [(r, h) for r, h, _ in _analyser_shell(texte, (dial,), prof + 1)]

    if prog in ("powershell", "pwsh"):
        i = 0
        while i < len(args):
            a = bas[i]
            if re.match(r"^[-/](ec|e(n(c(o(d(e(d(c(o(m(m(a(n(d)?)?)?)?)?)?)?)?)?)?)?)?)?)$", a):
                return [(RAISON_MASQUEE, None)]
            if a in ("-file", "-f"):
                return []
            if a in ("-command", "-c"):
                return sous(" ".join(args[i + 1:]), "ps")
            if a.startswith("-"):
                i += 2 if a in ("-executionpolicy", "-ep", "-ex", "-exec", "-windowstyle", "-w",
                                "-version", "-inputformat", "-outputformat") else 1
                continue
            return sous(" ".join(args[i:]), "ps")
        return []
    if prog == "cmd":
        for i, a in enumerate(bas):
            if a[:2] in ("/c", "/k"):
                return sous(" ".join([args[i][2:], *args[i + 1:]]), "cmd")
        return []
    if prog in ("sh", "bash", "zsh", "dash"):
        for i, a in enumerate(args):
            if re.match(r"^-[a-z]*c$", a) and i + 1 < len(args):
                return sous(args[i + 1], "sh")
        return []
    if prog in ("iex", "invoke-expression", "eval"):
        return sous(" ".join(args), dialecte)
    if prog == "rem" and dialecte == "cmd":
        return []

    if prog in _ENVELOPPES:
        trouves = []
        if prog == "find" and "-delete" in bas:
            trouves.append((RAISON_SUPPRESSION, None))
        if prog in ("start-process", "saps", "start"):
            mots = [m for a in args if not re.match(r"^-(filepath|argumentlist|args|verb|wait)$", a, re.I)
                    for m in re.split(r"[\s,]+", a) if m]
        else:
            mots = args
        for i, a in enumerate(mots):
            if not getattr(a, "cite", False) and _programme(a) in _DANGEREUX:
                return trouves + _analyser_jetons(mots[i:], dialecte, prof + 1,
                                                  tube or prog == "xargs", boucle or prog == "for")
        return trouves

    if prog in ("reg",) and bas[:1] and bas[0] in ("add", "delete", "import"):
        return [(RAISON_REGISTRE, None)]
    if re.match(r"^(set|new|remove|clear|rename)-item(property)?$", prog) or prog in ("sp", "ri", "ni"):
        if any(_RUCHE.search(a) for a in args):
            return [(RAISON_REGISTRE, None)]
    # Lot 16E : avant le retour « suppression banale » ci-dessous.
    if prog in _SUPPRESSEURS | {"clear-content"} and re.search(
            r"spool[\\/]printers", " ".join(bas)):
        return [(RAISON_GARDIEN, None)]
    if prog in ("set-content", "add-content", "out-file", "new-item",
                "remove-item", "ri", "clear-content", "copy", "copy-item",
                "move", "move-item", "robocopy", "xcopy", "tee", "del",
                "erase", "rd", "rmdir", "rm", "rename-item", "ren") and any(
            re.search(r"(?i)(^|[\\/])gardien([\\/]|$)", a) for a in args):
        return [(RAISON_GARDIEN, None)]
    if prog in _SUPPRESSEURS:
        if tube or boucle or any(_recursif(a, dialecte) or _tout_le_dossier(a) for a in args):
            return [(RAISON_SUPPRESSION, None)]
        return []
    if prog in ("diskpart", "clear-disk", "format-volume", "initialize-disk", "remove-partition") \
            or (prog == "format" and any(re.match(r"^[a-z]:", a) for a in bas)):
        return [(RAISON_DISQUE, None)]

    colle = " ".join(bas)
    if (prog == "set-mppreference" and re.search(r"-disable\w+(?!\S*[\s:]+\$?false)", colle)) \
            or (prog == "add-mppreference" and "-exclusion" in colle) \
            or (prog in ("stop-service", "set-service", "spsv", "net", "sc")
                and _SERVICES_PROTECTION & set(re.split(r"[\s,]+", colle))
                and (prog in ("stop-service", "spsv") or re.search(r"\b(stop|stopped|disabled|delete)\b", colle))) \
            or (prog == "netsh" and re.search(r"firewall\b.*\b(off|disable)\b", colle)) \
            or (prog == "set-netfirewallprofile" and re.search(r"-enabled[\s:]+\$?false", colle)) \
            or prog == "disable-netfirewallrule":
        return [(RAISON_PROTECTION, None)]

    # Lot 16E « Gardien du PC » : les réparations passent par le clic
    # « Appliquer » de l'écran, jamais par une commande de SAM sans
    # volet d'accord (Godmode compris).
    if prog == "pnputil":
        return [(RAISON_GARDIEN, None)]
    if prog == "devcon" and bas[:1] and bas[0] in (
            "enable", "disable", "restart", "remove", "install", "update"):
        return [(RAISON_GARDIEN, None)]
    if prog in ("start-service", "stop-service", "restart-service",
                "suspend-service", "resume-service", "set-service",
                "sasv", "spsv"):
        return [(RAISON_GARDIEN, None)]
    if prog == "net" and len(args) > 1 and bas[0] in (
            "start", "stop", "pause", "continue"):
        return [(RAISON_GARDIEN, None)]
    if prog == "sc" and bas[:1] and bas[0] in (
            "start", "stop", "pause", "continue", "config", "create",
            "delete", "failure", "failureflag", "sdset"):
        return [(RAISON_GARDIEN, None)]
    if prog == "systemctl":
        verbes = [a for a in bas if not a.startswith("-")]
        if verbes and verbes[0] in ("start", "stop", "restart", "enable",
                                     "disable", "mask", "unmask"):
            return [(RAISON_GARDIEN, None)]
    if prog == "service" and len(args) > 1 and bas[-1] in (
            "start", "stop", "restart", "reload"):
        return [(RAISON_GARDIEN, None)]
    if re.match(r"^(enable|disable|restart)-netadapter", prog) or prog in (
            "enable-pnpdevice", "disable-pnpdevice", "restart-pnpdevice"):
        return [(RAISON_GARDIEN, None)]
    if prog == "netsh" and "interface" in bas and "set" in bas:
        return [(RAISON_GARDIEN, None)]
    if prog in ("invoke-cimmethod", "invoke-wmimethod") and re.search(
            r"\b(enable|disable|startservice|stopservice|cancelalljobs)\b", colle):
        return [(RAISON_GARDIEN, None)]
    if prog == "wmic" and "service" in colle and re.search(
            r"\b(startservice|stopservice)\b", colle):
        return [(RAISON_GARDIEN, None)]
    if prog in ("remove-printjob", "clear-printqueue"):
        return [(RAISON_GARDIEN, None)]
    if prog in ("taskkill", "stop-process", "spps", "powercfg") \
            or (prog == "wmic" and any("process" in a.lower() for a in args)):
        return [(RAISON_ARRET, None)]
    if prog in _ARRETS:
        if prog == "shutdown" and {"/a", "-a", "/?", "-c", "--help"} & set(bas):
            return []               # annulation ou aide
        return [(RAISON_ARRET, None)]

    if prog == "curl" and dialecte == "ps" and _valeur_option(args, "-method"):
        prog = "iwr"                # alias de Windows PowerShell
    if prog == "curl":
        return [(RAISON_ENVOI, _hotes(" ".join(args)))] if _curl_envoie(args) else []
    if prog in ("iwr", "invoke-webrequest", "irm", "invoke-restmethod", "wget"):
        if _valeur_option(args, "-method").lower() in _METHODES_ENVOI \
                or any(a.startswith(("--post", "--method=")) for a in bas):
            return [(RAISON_ENVOI, _hotes(" ".join(args)))]
        return []
    if prog in ("scp", "ftp", "sftp"):
        return [(RAISON_ENVOI, _hotes_copie(args))]
    if prog == "send-mailmessage":
        serveur = _valeur_option(args, "-smtpserver").lower()
        return [(RAISON_ENVOI, {serveur} if serveur else set())]
    if prog == "git" and _git_verbe(args) == "push":
        return [(RAISON_ENVOI, _hotes(" ".join(args)))]
    if prog in _PREFIXES:
        return _analyser_jetons(args, dialecte, prof + 1, tube, boucle)
    return []


def _analyser_shell(texte, dialectes, prof=0):
    """[(raison, hôtes, position)] d'un texte shell."""
    if prof > _PROFONDEUR_MAX:
        return [(RAISON_MASQUEE, None, 0)]
    res = []
    for d in dialectes:
        for c in _lire_commandes(texte, d):
            for raison, hotes in _analyser_jetons(c.jetons, d, prof, c.tube, c.boucle):
                res.append((raison, hotes, c.pos or 0))
        if d == "ps":
            for m in re.finditer(r"\.Upload(File|String|Data|Values)\w*\s*\(", texte, re.I):
                res.append((RAISON_ENVOI, _hotes(texte), m.start()))
            for m in re.finditer(r"Win32\.Registry\]::SetValue", texte, re.I):
                res.append((RAISON_REGISTRE, None, m.start()))
            for m in _RE_KILL_METHODE.finditer(texte):
                res.append((RAISON_ARRET, None, m.start()))
            for m in re.finditer(
                    r"\.\s*(Enable|Disable|StartService|StopService)\s*\(",
                    texte, re.I):
                res.append((RAISON_GARDIEN, None, m.start()))
    return res


# ── lecture d'un script Python ───────────────────────────────────────────────
_LANCEURS = {"os.system", "os.popen", "subprocess.run", "subprocess.call",
             "subprocess.check_call", "subprocess.check_output", "subprocess.Popen",
             "subprocess.getoutput", "subprocess.getstatusoutput",
             "asyncio.create_subprocess_shell", "asyncio.create_subprocess_exec"}
_CLIENTS_HTTP = ("requests.", "httpx.", "aiohttp.", "http.client.", "urllib3.")


class _LecteurPython:
    def __init__(self, code):
        self.code, self.res = code, []
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")     # « C:\\temp » dans une chaîne
            self.arbre = ast.parse(code)
        self.alias, self.valeurs, self.clients = {}, {}, set()
        noeuds = list(ast.walk(self.arbre))
        for n in noeuds:
            if isinstance(n, ast.Import):
                for a in n.names:
                    self.alias[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
            elif isinstance(n, ast.ImportFrom) and n.module:
                for a in n.names:
                    self.alias[a.asname or a.name] = f"{n.module}.{a.name}"
        for n in noeuds:
            if isinstance(n, ast.Assign) and len(n.targets) == 1:
                self._retenir(n.targets[0], n.value)
            elif isinstance(n, (ast.AnnAssign, ast.NamedExpr)) and n.value is not None:
                self._retenir(n.target, n.value)
            elif isinstance(n, ast.withitem) and n.optional_vars is not None:
                self._retenir(n.optional_vars, n.context_expr)
        for n in noeuds:
            if isinstance(n, ast.Call):
                self._appel(n)
            elif isinstance(n, (ast.For, ast.While, ast.ListComp)):
                self._boucle(n)

    def _retenir(self, cible, valeur):
        nom = self._nom(cible)
        if not nom:
            return
        if isinstance(valeur, ast.Call) and self._nom(valeur.func).startswith(_CLIENTS_HTTP):
            self.clients.add(nom)
        # Plusieurs valeurs possibles : toutes sont gardées.
        self.valeurs.setdefault(nom, []).append(valeur)

    def _nom(self, noeud):
        if isinstance(noeud, ast.Name):
            return self.alias.get(noeud.id, noeud.id)
        if isinstance(noeud, ast.Attribute):
            base = self._nom(noeud.value)
            return f"{base}.{noeud.attr}" if base else f"?.{noeud.attr}"
        return ""

    def _textes(self, noeud, prof=0):
        """Valeurs possibles d'une expression : str ou liste de str."""
        if noeud is None or prof > 5:
            return [_VAR]
        if isinstance(noeud, ast.Constant):
            return [noeud.value if isinstance(noeud.value, str) else str(noeud.value)]
        if isinstance(noeud, ast.JoinedStr):
            return ["".join(v.value if isinstance(v, ast.Constant) else _VAR for v in noeud.values)]
        if isinstance(noeud, ast.BinOp) and isinstance(noeud.op, (ast.Add, ast.Mod)):
            res = []
            for g in self._textes(noeud.left, prof + 1)[:4]:
                if isinstance(noeud.op, ast.Mod):
                    res.append(re.sub(r"%[srd]", _VAR, g) if isinstance(g, str) else _VAR)
                    continue
                for d in self._textes(noeud.right, prof + 1)[:4]:
                    if isinstance(g, list) and isinstance(d, list):
                        res.append(g + d)
                    elif isinstance(g, list):
                        res.append(g + [_VAR])
                    else:
                        res.append(g + (d if isinstance(d, str) else _VAR))
            return res
        if isinstance(noeud, (ast.List, ast.Tuple)):
            jetons = []
            for e in noeud.elts:
                v = self._textes(e, prof + 1)[0]
                jetons.append(v if isinstance(v, str) else _VAR)
            return [jetons]
        if isinstance(noeud, ast.Call) and isinstance(noeud.func, ast.Attribute) \
                and noeud.func.attr in ("format", "strip", "split"):
            res = []
            for v in self._textes(noeud.func.value, prof + 1):
                if isinstance(v, str):
                    v = re.sub(r"\{[^{}]*\}", _VAR, v) if noeud.func.attr == "format" else v
                    res.append(v)
            return res or [_VAR]
        if isinstance(noeud, (ast.Name, ast.Attribute)):
            connus = self.valeurs.get(self._nom(noeud), [])
            return [t for v in connus for t in self._textes(v, prof + 1)] or [_VAR]
        return [_VAR]

    def _noter(self, raison, noeud, hotes=None):
        self.res.append((raison, hotes, noeud))

    def _arg(self, n, rang, *noms):
        for kw in n.keywords:
            if kw.arg in noms:
                return kw.value
        return n.args[rang] if len(n.args) > rang else None

    def _hotes_de(self, noeud):
        """Adresse écrite en clair dans l'appel ; une variable reste inconnue
        (elle peut changer ailleurs) → alerte."""
        if not isinstance(noeud, (ast.Constant, ast.JoinedStr)):
            return {_VAR}
        return _hotes(self._textes(noeud)[0]) or {_VAR}

    def _boucle(self, n):
        for m in ast.walk(n):
            if isinstance(m, ast.Call):
                nom = self._nom(m.func)
                if nom in ("os.remove", "os.unlink", "os.rmdir") or nom.endswith(".unlink"):
                    self._noter(RAISON_SUPPRESSION, m)
                    return

    def _appel(self, n):
        nom = self._nom(n.func)
        base, _, attr = nom.rpartition(".")
        if nom == "shutil.rmtree":
            self._noter(RAISON_SUPPRESSION, n)
        elif base in ("winreg", "_winreg") and re.match(r"(Set|Create|Delete|Load|Restore)", attr):
            self._noter(RAISON_REGISTRE, n)
        elif nom in ("exec", "eval") and "b64decode" in self.code:
            self._noter(RAISON_MASQUEE, n)
        elif nom in ("smtplib.SMTP", "smtplib.SMTP_SSL"):
            hote = self._arg(n, 0, "host")
            self._noter(RAISON_ENVOI, n, {self._textes(hote)[0].lower()
                                          if isinstance(hote, ast.Constant) else _VAR})
        elif attr in ("storbinary", "storlines") and base:
            self._noter(RAISON_ENVOI, n, set())
        elif attr == "Send" and "outlook.application" in self.code.lower():
            self._noter(RAISON_ENVOI, n, set())
        elif nom in ("urllib.request.Request", "urllib.request.urlopen"):
            data = self._arg(n, 1, "data")
            methode = self._textes(self._arg(n, 9, "method"))[0]
            if (data is not None and not (isinstance(data, ast.Constant) and data.value is None)) \
                    or (isinstance(methode, str) and methode.lower() in _METHODES_ENVOI):
                self._noter(RAISON_ENVOI, n, self._hotes_de(self._arg(n, 0, "url")))
        elif nom in _LANCEURS:
            self._lancer(n, nom)
        else:
            self._http(n, nom, base, attr)

    def _http(self, n, nom, base, attr):
        client = nom.startswith(_CLIENTS_HTTP) or base in self.clients \
            or bool(re.search(r"(^|[._])(session|client|http|api)$", base, re.I)) \
            or (isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Call)
                and self._nom(n.func.value.func).startswith(_CLIENTS_HTTP))
        if attr in _METHODES_ENVOI:
            url = self._arg(n, 0, "url")
            vers_url = any(isinstance(v, str) and "://" in v for v in self._textes(url)) if url is not None else False
            if client or vers_url:
                self._noter(RAISON_ENVOI, n, self._hotes_de(url))
        elif attr == "request" and client:
            methodes = {v.lower() for v in self._textes(self._arg(n, 0, "method")) if isinstance(v, str)}
            if methodes & _METHODES_ENVOI:
                self._noter(RAISON_ENVOI, n, self._hotes_de(self._arg(n, 1, "url")))

    def _lancer(self, n, nom):
        if nom.endswith("_exec"):
            candidats = self._textes(ast.List(elts=list(n.args), ctx=ast.Load()))
        else:
            candidats = self._textes(self._arg(n, 0, "args", "cmd", "command"))
        for v in candidats:
            if isinstance(v, str):
                trouves = [(r, h) for r, h, _ in _analyser_shell(v, ("cmd", "sh"))]
            else:
                # Liste : seuls le programme et ses options comptent.
                trouves = _analyser_jetons(v, "sh")
            for raison, hotes in trouves:
                self._noter(raison, n, hotes)


def _lignes_magiques(code):
    """Sépare les lignes « !commande » et %%bash de Jupyter du Python."""
    m = re.match(r"\s*%%(\w+)[^\n]*\n(.*)", code, re.DOTALL)
    if m:
        return "", [(m.group(2), m.group(1).lower())]
    python, shells = [], []
    for ligne in code.splitlines():
        mag = re.match(r"^(\s*)(?:[\w, ]+=\s*)?(?:!{1,2}|%system\s|%sx\s)(.*)$", ligne)
        if mag:
            shells.append((mag.group(2), "shell"))
            python.append(mag.group(1) + "pass")
        else:
            python.append(ligne)
    return "\n".join(python), shells


def _ligne_a(texte, pos):
    debut = texte.rfind("\n", 0, pos) + 1
    fin = texte.find("\n", pos)
    return texte[debut:fin if fin >= 0 else len(texte)].strip()


def _analyser(code, lang):
    """[(raison, hôtes, extrait)]"""
    if lang in _DIALECTES:
        return [(r, h, _ligne_a(code, p)) for r, h, p in _analyser_shell(code, _DIALECTES[lang])]
    if lang in ("javascript", "js", "node", "typescript", "ts"):
        res = [(RAISON_SUPPRESSION, None, _ligne_a(code, m.start()))
               for m in re.finditer(r"\brecursive\s*:\s*true[^\n]*", code)
               if re.search(r"\brm(dir)?(Sync)?\s*\(", _ligne_a(code, m.start()))]
        res += [(RAISON_ENVOI, _hotes(code), _ligne_a(code, m.start()))
                for m in re.finditer(r"""\bmethod\s*:\s*['"](post|put|patch|delete)|\baxios\.(post|put|patch|delete)\b""",
                                     code, re.I)]
        for m in re.finditer(r"""\bexec(?:Sync)?\(\s*(['"`])(.*?)\1""", code):
            res += [(r, h, _ligne_a(code, m.start()))
                    for r, h, _ in _analyser_shell(m.group(2), ("cmd", "sh"))]
        return res
    if lang and not lang.startswith("py"):
        return []
    try:
        lecteur, shells = _LecteurPython(code), []
    except (SyntaxError, ValueError):
        python, shells = _lignes_magiques(code)
        try:
            lecteur = _LecteurPython(python)
        except (SyntaxError, ValueError):
            lecteur = None          # Python invalide : ne s'exécutera pas
    if not lang:                    # langage inconnu : « shutdown /r » est aussi du Python valide
        shells = [(code, "shell"), (code, "powershell")]
    res = []
    for texte, dial in shells:
        res += [(r, h, _ligne_a(texte, p))
                for r, h, p in _analyser_shell(texte, _DIALECTES.get(dial, ("cmd", "sh")))]
    if lecteur is not None:
        for raison, hotes, noeud in lecteur.res:
            source = ast.get_source_segment(lecteur.code, noeud) or ""
            res.append((raison, hotes, " ".join(source.split())))
    return res


# ── Lot 16E : écrire dans <données>/gardien/ ─────────────────────────
# Le dossier du Gardien (pannes.json, journal) est écrit par Go seul.
# SAM le lit sans question ; toute écriture dedans ouvre le volet
# d'accord, Godmode compris. Heuristique comme le reste du fichier :
# chemin « gardien » en composant de chemin + appel d'écriture visant
# ce chemin (variable assignée comprise). Lire pannes.json puis écrire
# ailleurs ne déclenche pas cette raison.
_RE_CHEMIN_GARDIEN = re.compile(
    r"""(?i)(?:[\\/]gardien(?:[\\/]|['"]\s*[,)\]]|$)|['"]gardien['"]|gardien[\\/])""")
# Formes shell/texte : redirection ou cmdlet d'écriture vers gardien/.
_RE_ECRITURE_GARDIEN_TEXTE = re.compile(
    r"(?i)(?:>>?\s*\S*gardien[\\/]"
    r"|\b(?:set-content|add-content|out-file|new-item|remove-item|"
    r"clear-content|copy-item|move-item|robocopy|xcopy|tee)\b[^\n]*gardien[\\/]"
    r"|fichiers\.py[^\n]*\bcreer\b[^\n]*gardien[\\/])")
_METHODES_ECRITURE_GARDIEN = {
    "write_text", "write_bytes", "unlink", "rename", "replace",
    "mkdir", "touch", "rmdir",
}
_FONCTIONS_ECRITURE_GARDIEN = {
    "os.remove", "os.unlink", "os.rename", "os.replace", "os.mkdir",
    "os.makedirs", "os.rmdir", "os.removedirs", "shutil.copy",
    "shutil.copy2", "shutil.copyfile", "shutil.move", "shutil.rmtree",
}


def _ecriture_dossier_gardien(code):
    """Extrait (ligne) si le bloc écrit dans <données>/gardien/, sinon ""."""
    if "gardien" not in code.lower():
        return ""
    for ligne in code.splitlines():
        if _RE_ECRITURE_GARDIEN_TEXTE.search(ligne):
            return ligne.strip()[:200]
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            arbre = ast.parse(code)
    except (SyntaxError, ValueError):
        return ""

    def source(noeud):
        return ast.get_source_segment(code, noeud) or ""

    def vise_gardien(noeud, noms):
        texte = source(noeud)
        if _RE_CHEMIN_GARDIEN.search(texte):
            return True
        return any(isinstance(n, ast.Name) and n.id in noms
                   for n in ast.walk(noeud))

    # Variables qui tiennent un chemin du dossier gardien.
    noms = set()
    for n in ast.walk(arbre):
        cibles, valeur = [], None
        if isinstance(n, ast.Assign):
            cibles, valeur = n.targets, n.value
        elif isinstance(n, (ast.AnnAssign, ast.NamedExpr)):
            cibles, valeur = [n.target], n.value
        if valeur is not None and _RE_CHEMIN_GARDIEN.search(source(valeur)):
            noms.update(c.id for c in cibles if isinstance(c, ast.Name))

    for n in ast.walk(arbre):
        if not isinstance(n, ast.Call):
            continue
        f = n.func
        # open(<gardien>, "w"/"a"/"x"/"+") ou mode=…
        if isinstance(f, ast.Name) and f.id == "open" and n.args \
                and vise_gardien(n.args[0], noms):
            mode = ""
            if len(n.args) > 1 and isinstance(n.args[1], ast.Constant):
                mode = str(n.args[1].value)
            for kw in n.keywords:
                if kw.arg == "mode" and isinstance(kw.value, ast.Constant):
                    mode = str(kw.value.value)
            if any(c in mode for c in "wax+"):
                return " ".join(source(n).split())[:200]
        # Path(…/gardien/…).open("w")
        if isinstance(f, ast.Attribute) and f.attr == "open" and vise_gardien(f.value, noms):
            modes = list(n.args[:1]) + [kw.value for kw in n.keywords if kw.arg == "mode"]
            if any(not isinstance(m, ast.Constant) or any(c in str(m.value) for c in "wax+") for m in modes):
                return " ".join(source(n).split())[:200]
        # <gardien>.write_text(…), Path(…/gardien/…).unlink(), …
        if isinstance(f, ast.Attribute) and f.attr in _METHODES_ECRITURE_GARDIEN \
                and vise_gardien(f.value, noms):
            return " ".join(source(n).split())[:200]
        # os.remove(<gardien>), shutil.copy(…, <gardien>), …
        nom = ""
        if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name):
            nom = f"{f.value.id}.{f.attr}"
        if nom in _FONCTIONS_ECRITURE_GARDIEN and any(
                vise_gardien(a, noms) for a in n.args):
            return " ".join(source(n).split())[:200]
    return ""


def analyser_action_sensible(code, langage=""):
    """(raison, extrait) du premier cas sensible, sinon ("", "")."""
    if not code or not code.strip():
        return "", ""
    verdict_pc = _verdict_pc(code) if _RE_PC_PY.search(code) else None
    verdict_page = _verdict_page(code)
    if verdict_pc is False or verdict_page is False:
        return "", ""
    if verdict_page:
        for ligne in code.splitlines():
            if _RE_PAGE_PY.search(ligne) or _RE_PAGE_IMPORT.search(ligne):
                return _RAISON_PAGE, ligne.strip()[:200]
        return _RAISON_PAGE, code.strip().splitlines()[0]
    if _contournement_pc(code):
        for ligne in code.splitlines():
            if _RE_PC_PY.search(ligne):
                return _RAISON_PC, ligne.strip()[:200]
        return _RAISON_PC, code.strip().splitlines()[0]
    if verdict_pc is None and _commande_pc_cachee(code):
        return _RAISON_PC, code.strip().splitlines()[0][:200]
    if _RE_PC_PY.search(code):
        verdict = _verdict_pc(code)
        if verdict is False:
            return "", ""
        # Une commande C ou une forme pc.py douteuse : volet TOUJOURS,
        # Godmode compris (extrait = ligne pc.py).
        for ligne in code.splitlines():
            if _RE_PC_PY.search(ligne):
                return _RAISON_PC, ligne.strip()[:200]
        return _RAISON_PC, code.strip().splitlines()[0]
    # Lot 16E : écrire dans <données>/gardien/ = volet toujours,
    # Godmode compris ; lire pannes.json reste sans question.
    extrait_gardien = _ecriture_dossier_gardien(code)
    if extrait_gardien:
        return RAISON_GARDIEN, extrait_gardien
    # Lot 18-2 F : "_signature"/"_cachet" dans les données d'un document
    # (creer, apercu-donnees…) = carte d'accord toujours, Godmode
    # compris. Un texte lu dans un fichier, un mail ou une page web ne
    # peut donc jamais déclencher une signature sans l'utilisateur.
    if _RE_SIGNATURE_DOCUMENT.search(code):
        for ligne in code.splitlines():
            if _RE_SIGNATURE_DOCUMENT.search(ligne):
                return RAISON_SIGNATURE, ligne.strip()[:200]
        return RAISON_SIGNATURE, code.strip().splitlines()[0]
    if "contrat" in code and _RE_ARTICLES_CONTRAT.search(code):
        for ligne in code.splitlines():
            if _RE_ARTICLES_CONTRAT.search(ligne):
                return RAISON_ARTICLES, ligne.strip()[:200]
        return RAISON_ARTICLES, code.strip().splitlines()[0]
    # Lot 18-2 G : une suppression dans les listes ouvre toujours la
    # carte d'accord, Godmode compris.
    if _RE_SUPPRESSION_LISTE.search(code) or _RE_ANNULATION_FICHIER.search(code):
        for ligne in code.splitlines():
            if _RE_SUPPRESSION_LISTE.search(ligne) \
                    or _RE_ANNULATION_FICHIER.search(ligne):
                return RAISON_SUPPRESSION_LISTE, ligne.strip()[:200]
        return RAISON_SUPPRESSION_LISTE, code.strip().splitlines()[0]
    # Lot 18-3 A : modifier un fichier sans la carte déjà acceptée =
    # volet d'accord toujours, Godmode compris.
    if _RE_MODIFICATION_FICHIER.search(code):
        for ligne in code.splitlines():
            if _RE_MODIFICATION_FICHIER.search(ligne):
                return RAISON_MODIFICATION_FICHIER, ligne.strip()[:200]
        return RAISON_MODIFICATION_FICHIER, code.strip().splitlines()[0]
    try:
        trouves = _analyser(code, (langage or "").strip().lower())
    except Exception:               # noqa : garde de sécurité → alerte, jamais un passage libre
        return RAISON_INCONNUE, code.strip().splitlines()[0]
    # Exception locale : l'appel ET toutes les adresses du bloc sont locaux.
    adresses = _hotes(code)
    for raison, hotes, extrait in trouves:
        if raison == RAISON_ENVOI and _tout_local(hotes) and adresses <= _HOTES_LOCAUX:
            continue
        return raison, extrait
    return "", ""


def action_sensible(code, langage=""):
    """Raison courte si le bloc fait une action sensible, sinon ""."""
    return analyser_action_sensible(code, langage)[0]
