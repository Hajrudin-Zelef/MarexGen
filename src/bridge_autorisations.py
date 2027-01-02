"""Garde d'autorisation du pont (lot 19-5 : SAM autonome).

``analyser_bloc(code, langage, contexte)`` rend les effets qui demandent
la carte d'accord : supprimer même un seul élément, modifier/écraser/
déplacer un fichier existant non créé, envoyer ou engager, changer le
PC, commande masquée. Tout le reste passe sans question : lire,
naviguer, cliquer, remplir, créer du nouveau, retravailler un fichier
créé dans ce travail, écrire dans ses propres dossiers, ouvrir une
appli, bouger la souris. Une forme de code inhabituelle n'est jamais
une raison ; inconnu sans signe passe, avec signe demande.

``semble_ecriture`` garde le verdict d'écriture pour les modes Plan et
Build. Limite honnête : analyse heuristique, une commande fabriquée à
l'exécution peut échapper ; le contrôle le plus sûr se fait à l'action
(page_service, souris, preuves d'accord), protections inchangées.
"""

import ast
import json
import ntpath
import os
import re
import sys
import tempfile
import warnings
from datetime import datetime
from urllib.parse import urlsplit

from bridge_securite import _RE_MAJ as _MOTIF_MAJ
from page_securite import bouton_sensible as _bouton_sensible
from souris import nom_raccourci, raccourci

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
    r"|mgx1-"
    # Lot 19-6 : choix d'installation et modules, même protection
    # que la licence (ni lecture ni écriture pour SAM, Godmode compris).
    r"|choix[-_]installation|applis_a_installer",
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




# Lot 16d/19-5 : outil src/pc.py. B = sans question quelle que soit la
# forme, C = carte d'accord (voir _effet_outil), inconnue = pc.py refuse
# lui-même. Toucher le dossier <données>/pc/ hors pc.py reste protégé.
_RE_PC_PY = re.compile(r"pc\.py\b", re.IGNORECASE)
_RAISON_PC = "action sur le PC"
_NOMS_PYTHON = {"python", "pythonw", "python3", "python3w", "py",
                "python.exe", "pythonw.exe", "python3.exe", "python3w.exe",
                "py.exe"}


def _exe_python(jeton):
    j = (jeton or "").strip().strip("\"'")
    return j.replace("\\", "/").rsplit("/", 1)[-1].lower() in _NOMS_PYTHON


def phrase_souris(code):
    """Demande de souris en clair (« Je clique sur… »), « » si le bloc fait
    autre chose : l'écran montre alors le code lui-même. Lot 19-5 :
    demarrer est libre, la phrase sert à montrer le geste ; valider
    garde sa question."""
    commandes = [(outil, mots) for outil, mots, _, _
                 in _commandes_outils(code, "python") if outil == "pc"]
    if len(commandes) != 1 or not commandes[0][1] \
            or commandes[0][1][0] != "souris":
        return ""
    if any(e["genre"] not in ("souris",)
           for e in analyser_bloc(code, "python")):
        return ""
    mots = [m for m in commandes[0][1][1:] if m != "--nouvelle"]
    if "--suite" in mots:
        i = mots.index("--suite")
        mots = mots[:i] + mots[i + 2:]
    if len(mots) == 3 and mots[0] == "demarrer" \
            and all(isinstance(m, str) for m in mots):
        return f"Je prends ta souris dans « {mots[1]} » pour : {mots[2]}"
    if mots == ["valider", "Entrée"]:
        return "J'appuie sur Entrée ?"
    if mots[:1] == ["valider"] and len(mots) == 2 + ("--double" in mots) \
            and all(isinstance(m, str) for m in mots):
        if raccourci(mots[1]):
            return f"J'appuie sur {nom_raccourci(raccourci(mots[1]))} ?"
        return f"Je clique sur « {next(m for m in mots[1:] if m != '--double')} » ?"
    return ""


def geste_souris(code):
    """Bloc fait seulement de gestes de souris libres (demarrer compris,
    lot 19-5), sans autre effet."""
    commandes = _commandes_outils(code, "python")
    return bool(commandes) and all(
        outil == "pc" and mots and mots[0] == "souris"
        and len(mots) > 1 and mots[1] in (
            "demarrer", "voir", "cliquer", "ecrire", "glisser",
            "defiler", "touche", "raccourci", "suite", "finir")
        for outil, mots, _, _ in commandes) \
        and not analyser_bloc(code, "python")


def commande_pc(code):
    """Bloc fait seulement de commandes pc.py (sans autre effet)."""
    commandes = _commandes_outils(code, "python")
    return bool(commandes) and all(
        outil == "pc" for outil, _, _, _ in commandes) and all(
        e["genre"] in ("pc", "souris")
        for e in analyser_bloc(code, "python"))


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


def _verdict_pc(texte):
    """None : pc.py absent ; True : une commande C (carte) ; False :
    commandes B, demarrer ou inconnue (pc.py refuse lui-même), quelle
    que soit la forme du code (lot 19-5)."""
    if not re.search(r"pc\.py\b", texte):
        return None
    return any(e["genre"] in ("pc", "souris")
               for e in analyser_bloc(texte))


# Lot 14d/19-5 : outil src/page.py. Lire, naviguer, cliquer, remplir
# passent la garde quelle que soit la forme ; valider et cliquer un
# bouton qui engage demandent la carte (voir _effet_outil), et le
# service contrôle le vrai bouton à l'action.
_RE_PAGE_PY = re.compile(r"(?<![\w-])page\.py\b", re.IGNORECASE)
_RE_PAGE_IMPORT = re.compile(
    r"(?m)^\s*(?:import|from)\s+page(?:\s|\.|$)|__import__\(\s*['\"]page['\"]")
_RAISON_PAGE = "envoi ou engagement sur une page"
_PAGE_SANS_ARGUMENT = {"lire", "liens", "defiler", "retour", "fermer"}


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
    if commande in ("cliquer", "valider"):
        return len(args) == 1 and bool(args[0].strip())
    if commande == "remplir":
        return len(args) == 2 and args[0].isdigit()
    return False


def _verdict_page(texte):
    """None : page.py absent ; True : valider ou cliquer un bouton qui
    engage (carte) ; False : lire, naviguer, cliquer, remplir, quelle
    que soit la forme du code (lot 19-5). Le service contrôle le vrai
    bouton à l'action."""
    if not _RE_PAGE_PY.search(texte) and not _RE_PAGE_IMPORT.search(texte):
        return None
    return any(e["genre"] == "page" for e in analyser_bloc(texte))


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
            if isinstance(f, ast.Name) and f.id == "__import__" and n.args \
                    and isinstance(n.args[0], ast.Constant) \
                    and str(n.args[0].value).split(".")[0] in (
                        "pc", "souris", "importlib", "runpy", "psutil"):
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
    """Vrai si le code contourne pc.py (import direct) ou touche ses
    fichiers/processus. Lot 19-5 : une forme shell ou Python inhabituelle
    de pc.py n'est plus un contournement ; le verbe décide."""
    if _contournement_pc_ast(code):
        return True
    return bool(_RE_FICHIERS_PC.search(code)
                and _RE_PC_ISOLE.search(code))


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


def _sans_commandes_page_pc(texte):
    """Vide les commandes page.py/pc.py libres : leurs arguments sont des
    données (« remplir 1 rm -rf »), le reste du bloc garde l'analyse."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            arbre = ast.parse(texte)
    except (SyntaxError, ValueError):
        segments = re.split(r"([;|&\n])", texte)
        return "".join(
            "" if re.search(r"(?<![\w-])(page|pc)\.py\b", segment)
            else segment for segment in segments)
    lignes = texte.encode("utf-8").splitlines(keepends=True)
    debuts = [0]
    for ligne in lignes:
        debuts.append(debuts[-1] + len(ligne))
    zones = set()
    for n in ast.walk(arbre):
        if isinstance(n, ast.Call) and any(
                isinstance(e, ast.Constant) and isinstance(e.value, str)
                and re.search(r"(?<![\w-])(page|pc)\.py\b", e.value)
                for e in ast.walk(n)):
            zones.add((debuts[n.lineno - 1] + n.col_offset,
                       debuts[n.end_lineno - 1] + n.end_col_offset))
        elif isinstance(n, (ast.List, ast.Tuple)) and any(
                isinstance(e, ast.Constant) and isinstance(e.value, str)
                and re.search(r"(?<![\w-])(page|pc)\.py$", e.value.strip())
                for e in n.elts):
            zones.add((debuts[n.lineno - 1] + n.col_offset,
                       debuts[n.end_lineno - 1] + n.end_col_offset))
        elif isinstance(n, ast.Constant) and isinstance(n.value, str) \
                and re.search(r"(?<![\w-])(page|pc)\.py\b", n.value):
            zones.add((debuts[n.lineno - 1] + n.col_offset,
                       debuts[n.end_lineno - 1] + n.end_col_offset))
    octets = b"".join(lignes)
    for debut, fin in sorted(zones, reverse=True):
        octets = octets[:debut] + b"[]" + octets[fin:]
    return octets.decode("utf-8", errors="replace")


def semble_ecriture(code: str, langage: str = "") -> bool:
    """True si le bloc ressemble à une écriture (fichier, suppression,
    installation, mutation SQL) : volet selon le mode. Un effet
    d'analyser_bloc (carte toujours) est aussi une écriture. Créer un
    fichier nouveau reste une écriture ici (Plan/Build), même sans
    effet en Auto. Vide/blanc → False."""
    if not code or not code.strip():
        return False
    texte = code.strip()
    lang = (langage or "").strip().lower()
    if analyser_bloc(texte, lang):
        return True
    # Commande page/pc libre : ses arguments sont des données, ils ne
    # déclenchent ni un autre outil ni les patterns génériques.
    texte = _sans_commandes_page_pc(texte)
    verdicts = [v for v in (_verdict_fichiers(texte), _verdict_documents(texte), _verdict_tableur(texte), _verdict_media(texte), _verdict_office(texte), _verdict_prix(texte), _verdict_activation(texte), _verdict_outils(texte), _verdict_licence(texte), _verdict_maj(texte)) if v is not None]
    if any(verdicts):
        return True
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
#  Lot 14g/19-5 : actions sensibles — une consigne seule ne suffit pas.
#  Le pont ouvre la carte d'accord pour chaque effet d'analyser_bloc
#  (même Auto, Godmode, session active), une seule fois par portée sauf
#  a_chaque_fois. Browse ne passe pas par cette garde : consigne seule.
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


# ── Lot 19-5 : contexte, existence, dossiers propres ─────────────────────
# Un seul endroit décide (la garde du pont) : analyser_bloc rend les
# effets qui demandent la carte d'accord. Créer du nouveau, retravailler
# un fichier créé dans ce travail, écrire dans ses propres dossiers,
# lire, naviguer, cliquer, ouvrir une appli : aucun effet. Supprimer
# même un seul élément, écraser/modifier/déplacer un existant non créé,
# envoyer/engager, changer le PC, commande masquée : un effet.
RAISON_SUPPRESSION_SIMPLE = "suppression"
RAISON_INSTALLATION = "installation ou désinstallation"
RAISON_PROGRAMME = "programme ou script à lancer"
RAISON_PROTEGE = "action protégée"

_DOSSIERS_PROTEGES_PROPRES = {"gardien", "pc", "page"}
_DOSSIERS_UTILISATEUR = {"documents", "suivi", "rag", "agenda", "notes", "tableur", "sessions",
                         "fichiers", "photos", "memoires", "corpus", "actualites", "modeles",
                         "classeur", "corpus-nws"}


def _existe(texte):
    """Présent, ou impossible à savoir (motif, autre dossier courant)."""
    if any(c in texte for c in "*?[") or not _est_absolu(texte):
        return True
    try:
        return os.path.lexists(os.path.expanduser(texte))
    except (OSError, ValueError):
        return True


def _norm_chemin(valeur):
    texte = str(valeur or "").strip().strip("\"'")
    texte = texte.replace("\\", "/")
    parties = []
    for morceau in texte.split("/"):
        if morceau in ("", "."):
            if not parties and texte.startswith("/"):
                parties.append("")
            continue
        if morceau == ".." and parties and parties[-1] not in ("", ".."):
            parties.pop()
        else:
            parties.append(morceau)
    return "/".join(parties) or ("/" if texte.startswith("/") else ".")


def _est_absolu(chemin):
    texte = str(chemin or "")
    return texte.startswith(("/", "~", "\\\\")) or bool(
        re.match(r"^[A-Za-z]:[\\/]", texte))


def _contexte(contexte):
    contexte = contexte or {}
    crees = {_norm_chemin(c).casefold()
             for c in (contexte.get("fichiers_crees") or set()) if c}
    dossier = contexte.get("dossier_app") or ""
    creations = contexte.get("creations")
    return {"fichiers_crees": crees,
            "dossier_app": _norm_chemin(dossier) if dossier else "",
            # Dossier courant du noyau, "" s'il a pu changer (chdir, cd).
            "cwd": str(contexte.get("cwd") or ""),
            "variables": dict(contexte.get("variables") or {}),
            "creations": creations if isinstance(creations, set) else set()}


_RE_CHANGE_DOSSIER = re.compile(
    r"(?im)\bchdir\s*\(|%cd\b|(?:^|[;&|'\"]\s*)(?:cd|chdir|pushd|popd|sl|set-location|push-location)\s+\S")


def _etendre_variables(texte, contexte):
    """$env:NOM, %NOM%, $HOME et $x = « texte » du même bloc : valeurs
    connues. Tout le reste garde son signe, donc reste inconnu."""
    for _ in range(3):
        avant = texte
        texte = re.sub(
            r"\$\{?env:(\w+)\}?|%(\w+)%",
            lambda m: os.environ.get(m.group(1) or m.group(2)) or m.group(0),
            texte, flags=re.IGNORECASE)
        texte = re.sub(
            r"\$\{?(\w+)\}?(?![\w:(.\[])",
            lambda m: os.path.expanduser("~") if m.group(1).lower() == "home"
            else contexte.get("shell", {}).get(m.group(1).lower(), m.group(0)),
            texte)
        if texte == avant:
            break
    return texte


def _variables_shell(code):
    """$x = « texte » posé une seule fois ; deux valeurs = inconnu."""
    trouvees, doubles = {}, set()
    for m in re.finditer(r"\$(\w+)\s*[-+*/]?=(?!=)\s*(?:\"([^\"\n]*)\"|'([^'\n]*)')?", code):
        nom, valeur = m.group(1).lower(), m.group(2) or m.group(3)
        suite = code[m.end():m.end() + 40].split("\n")[0].strip()
        if nom in trouvees or valeur is None or (suite and suite[0] not in ";}#)"):
            doubles.add(nom)
        trouvees[nom] = valeur
    for m in re.finditer(r"(?i)foreach\s*\(\s*\$(\w+)|\bparam\s*\([^)]*\$(\w+)", code):
        doubles.add((m.group(1) or m.group(2)).lower())
    return {n: v for n, v in trouvees.items() if n not in doubles}


def _statut_cible(cible, contexte):
    """« libre » (créé, dossier propre, absolu inexistant), « existant »
    (absolu présent, ou relatif inconnu : traité comme existant pour un
    écrasement ou une suppression), « protege », « inconnu » (valeur non
    connue, motif). La création (open « x », mkdir) ne passe pas ici :
    elle est libre par construction."""
    if cible is None:
        return "inconnu"
    texte = str(cible).strip().strip("\"'")
    if not texte or _VAR in texte:
        return "inconnu"
    texte = _etendre_variables(texte, contexte)
    if re.search(r"\$[A-Za-z_{(]|%[A-Za-z_]+%", texte):
        return "inconnu"
    if contexte.get("cwd") and not _est_absolu(texte):
        texte = os.path.join(contexte["cwd"], texte)
    norm = _norm_chemin(texte)
    bas = norm.casefold()
    composants = [c for c in bas.split("/") if c]
    # Noms protégés de l'application, où qu'ils soient visés.
    from bridge_securite import FICHIERS_PROTEGES
    for nom in FICHIERS_PROTEGES:
        motif = nom.replace("\\", "/").casefold()
        if ("/" in motif or "." in motif or "-" in motif or "_" in motif) \
                and motif in bas:
            return "protege"
    if "gardien" in composants:
        return "protege"
    if bas.casefold() in contexte["fichiers_crees"]:
        return "libre"
    # Dossiers propres : data/ en relatif, dossier_app en absolu ou en
    # préfixe littéral. Les sous-dossiers protégés (gardien, pc, page)
    # n'en font pas partie : preuves, jetons et plans y vivent.
    propre = None
    if composants[:1] == ["data"]:
        propre = composants[1:]
    elif contexte["dossier_app"]:
        dossier = contexte["dossier_app"].casefold().rstrip("/")
        if bas == dossier or bas.startswith(dossier + "/"):
            propre = composants[len([c for c in dossier.split("/") if c]):]
    if propre is not None:
        if propre and propre[0] in _DOSSIERS_PROTEGES_PROPRES:
            return "protege"
        # Le dossier de données entier, ou tout ce qu'il contient : jamais
        # libre, il porte les documents, l'agenda et les réglages.
        if not propre or any(c in propre[0] for c in "*?["):
            return "existant"
        # Devis, rendez-vous, notes, discussions : rangés chez MarexGen,
        # mais à l'utilisateur. Les effacer ou les écraser se demande.
        if propre and propre[0] in _DOSSIERS_UTILISATEUR and _existe(texte):
            return "existant"
        return "libre"
    if "*" in texte or "?" in texte:
        return "inconnu"
    if _est_absolu(texte):
        if re.match(r"^[A-Za-z]:", texte) and os.name != "nt":
            return "existant"      # chemin Windows lu d'ailleurs : inconnu
        try:
            if os.path.lexists(os.path.expanduser(texte)):
                return "existant"
        except (OSError, ValueError):
            return "inconnu"
        contexte["creations"].add(norm)     # SAM pourra le retravailler
        return "libre"
    return "existant"


def _cibles_a_risque(cibles, contexte):
    """Cibles connues qui demandent la carte, et s'il y a un risque.
    Une cible inconnue (variable, motif) est un risque sans nom."""
    connues, risque = [], False
    for cible in cibles:
        statut = _statut_cible(cible, contexte)
        if statut != "libre":
            risque = True
            if cible is not None and _VAR not in str(cible) \
                    and str(cible) not in connues:
                connues.append(str(cible))
    return risque, connues


def _parent(chemin):
    norm = _norm_chemin(chemin)
    return norm.rsplit("/", 1)[0] if "/" in norm else "."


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
    "disable-pnpdevice", "remove-printjob", "systemctl",
    # Lot 19-5 : installation, écriture, déplacement, masquage.
    "winget", "msiexec", "pip", "pip3", "npm", "yarn", "pnpm", "apt",
    "apt-get", "dnf", "brew", "choco", "scoop", "certutil", "mv", "cp",
    "move-item", "copy-item", "rename-item", "set-content", "add-content",
    "out-file", "clear-content", "iex", "invoke-expression", "python",
    "python3", "py", "npx", "schtasks", "bcdedit"}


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


def _cibles_args(args, options_valeur=()):
    """Arguments qui sont des cibles (pas des options ni leurs valeurs)."""
    cibles, i = [], 0
    while i < len(args):
        a = args[i]
        bas = a.lower()
        if bas in options_valeur and i + 1 < len(args):
            cibles.append(args[i + 1])
            i += 2
            continue
        if any(bas.startswith(o + ":") or bas.startswith(o + "=")
               for o in options_valeur):
            cibles.append(a.split(":", 1)[-1].split("=", 1)[-1])
        elif a == "--":
            cibles += args[i + 1:]
            break
        elif a in ("<", ">", ">>"):
            i += 2
            continue
        elif a.startswith(("<", ">")):
            pass
        elif a.startswith("-") and a != "-" and not re.match(r"^-\d", a):
            pass
        elif re.match(r"^/[a-z?]{1,3}$", bas):
            pass                        # option cmd : /s /q /f…
        else:
            cibles.append(a)
        i += 1
    return cibles


_INSTALLATEURS = {
    "winget": ({"install", "uninstall", "upgrade", "remove"},),
    "choco": ({"install", "uninstall", "upgrade"},),
    "scoop": ({"install", "uninstall", "update"},),
    "brew": ({"install", "uninstall", "upgrade", "remove"},),
    "apt": ({"install", "remove", "purge", "upgrade", "dist-upgrade"},),
    "apt-get": ({"install", "remove", "purge", "upgrade", "dist-upgrade"},),
    "dnf": ({"install", "remove", "upgrade", "erase"},),
    "yum": ({"install", "remove", "upgrade", "erase"},),
    "apk": ({"add", "del", "upgrade"},),
    "pip": ({"install", "uninstall"},),
    "pip3": ({"install", "uninstall"},),
    "pipx": ({"install", "uninstall", "upgrade"},),
    "npm": ({"install", "i", "add", "uninstall", "remove", "rm", "update"},),
    "yarn": ({"add", "remove", "global"},),
    "pnpm": ({"add", "remove", "install", "update"},),
    "gem": ({"install", "uninstall", "update"},),
    "cargo": ({"install", "uninstall"},),
    "uv": ({"tool"},),
    "dotnet": ({"tool"},),
    "go": ({"install"},),
}


# ── lancer un programme ──
# Une appli installée s'ouvre sans question. Un programme ou un script posé
# ailleurs (Téléchargements, Bureau, clé USB…) peut installer ou tout changer.
_LANCABLE = re.compile(
    r"\.(?:exe|com|bat|cmd|ps1|vbs|vbe|js|jse|wsf|hta|msi|msix|msixbundle|appx|appxbundle|"
    r"appinstaller|application|reg|scr|pif|cpl|jar|lnk|url)$", re.IGNORECASE)
_LANCABLE_CITE = re.compile(
    r"(?i)\.(?:exe|bat|cmd|ps1|vbs|hta|msi|msix|appx|reg|scr|jar)\b")
_DOSSIERS_APPLIS = re.compile(
    r"(?i)^(?:[a-z]:/(?:windows|program files(?: \(x86\))?)/"
    r"|[a-z]:/programdata/microsoft/windows/start menu/"
    r"|(?:[a-z]:/users/[^/]+|~|%userprofile%|\$env:userprofile)/appdata/(?:local|roaming)/(?!temp/)"
    r"|(?:%|\$env:|\$\{env:)(?:windir|systemroot|programfiles(?:\(x86\))?|localappdata|appdata)[%}]?/(?!temp/))")
_OUVREURS = {"start", "start-process", "saps", "explorer", "invoke-item", "ii",
             "wscript", "cscript", "mshta", "rundll32", "regsvr32", "call"}


_CHEMIN_SEUL = re.compile(r"^(?:[A-Za-z]:[\\/]|~|\\\\|%\w+%)[^\"<>|&]*\.\w{2,12}$")
# Filet : un appel qui peut lancer, et un programme cité quelque part dans
# le bloc. Le détail de la commande (listes, cwd, f-strings) ne compte plus.
_PEUT_LANCER = re.compile(
    r"\bsubprocess\b|\bPopen\b|\bos\s*\.\s*(?:system|popen|startfile|exec\w+|spawn\w+|posix_spawn\w*)"
    r"|\bcreate_subprocess_\w+|ShellExecute|WinExec|CreateProcess|WScript\.Shell|Shell\.Application"
    r"|\bpywinauto\b|\bget_ipython\b|^\s*!", re.IGNORECASE | re.MULTILINE)
_LANCABLE_SUR = r"(?:exe|bat|cmd|ps1|vbs|vbe|wsf|hta|msi|msix(?:bundle)?|appx(?:bundle)?|reg|scr|pif|cpl)"
_SCRIPT_NU = re.compile(r"(?i)\.(?:bat|cmd|ps1|vbs|vbe|wsf|hta|msi|msix|appx|reg|scr|pif)$")
_CITES = re.compile(r"""(?:"([^"\n]*)"|'([^'\n]*)')""")


def _lancement_cache(code, contexte):
    """Programme cité dans un bloc qui peut lancer, None sinon."""
    if not _PEUT_LANCER.search(code):
        return None
    textes = [a or b for a, b in _CITES.findall(code)]
    textes += [v for n, v in (contexte.get("variables") or {}).items()
               if isinstance(v, str) and re.search(rf"\b{re.escape(str(n))}\b", code)]
    for texte in textes:
        if "/select," in texte.lower() or not re.search(rf"(?i)\.{_LANCABLE_SUR}\b", texte):
            continue
        propre = texte.replace("\\\\", "\\")
        chemins = re.findall(
            rf"(?i)(?:(?<![a-z])[a-z]:[\\/]|~|\.{{1,2}}[\\/]|%\w+%|\\\\)[^\"'<>|*?\n]*?\.{_LANCABLE_SUR}(?![\w.])", propre)
        for chemin in chemins:
            if _programme_a_part(chemin, contexte):
                return chemin
        if not chemins and (_SCRIPT_NU.search(propre) or "*" in propre):
            return propre               # « test.bat » avec cwd=…, « *.exe »
    return None


def _outil_de_marexgen(norm):
    """Browse, VLC, ffmpeg… installés avec MarexGen : les siens, à leur place."""
    import outils
    dossier, _, programme = norm.casefold().rpartition("/")
    for nom, infos in outils.OUTILS.items():
        if programme != infos["programme"].casefold() and not (
                nom == "filee" and programme == "filee-cli.exe"):
            continue
        attendu = f"{outils.BASE_OUTILS}/{infos['dossier']}" if infos["dossier"] else ""
        trouve = outils.chemin(nom)
        connus = {_norm_chemin(d).casefold() for d in (
            attendu, attendu and attendu + "/bin", trouve and ntpath.dirname(trouve)) if d}
        if dossier in connus:
            return True
    return False


def _programme_a_part(chemin, contexte):
    """Le lancer demande la carte ? Un nom seul (« excel », « calc.exe »)
    est cherché par Windows parmi les applis installées : libre."""
    texte = str(chemin or "").strip().strip("\"'")
    if texte.lower().startswith("file:"):
        texte = re.sub(r"(?i)^file:/*", "", texte).replace("%20", " ")
    elif re.match(r"(?i)^[a-z][a-z0-9+.-]+:", texte):
        return False                    # https:, mailto:, ms-settings:…
    if _VAR in texte:
        return bool(_LANCABLE.search(texte)) and not _exe_python(texte)
    if not _LANCABLE.search(texte) or _exe_python(texte):
        return False
    norm = _norm_chemin(texte)
    if re.match(r"\.{1,2}[\\/]", texte):
        return True                     # .\\x.bat : dans le dossier courant
    if "/" not in norm:
        cwd = contexte.get("cwd") or ""
        return bool(cwd) and os.path.lexists(os.path.join(cwd, norm))
    if norm.lower().endswith((".lnk", ".url")) and re.search(
            r"(?i)/(?:desktop|bureau)/[^/]+$", norm):
        return False                    # raccourci d'une appli, sur le Bureau
    return not (_DOSSIERS_APPLIS.match(norm) or _outil_de_marexgen(norm))


def _lancements(prog, args):
    """Ce que cette commande ouvre, quand elle sert à ouvrir."""
    if prog not in _OUVREURS:
        return []
    nomme = _valeur_option(args, "-filepath") or _valeur_option(args, "-path")
    if nomme:
        return [nomme]
    return [a for a in args if a.strip("\"' ") and not re.match(r"^(?:-\w|/\w+(?:[,:]|$))", a)][:1]


def _installation(prog, args, bas):
    """Cible (paquet) si la commande installe/désinstalle, sinon None."""
    verbes = [a for a in bas if not a.startswith("-")]
    if prog in _INSTALLATEURS:
        if prog in ("uv", "dotnet"):
            if verbes[:2] in (["tool", "install"], ["tool", "uninstall"],
                              ["tool", "update"]):
                return verbes[2] if len(verbes) > 2 else ""
            return None
        if verbes and verbes[0] in _INSTALLATEURS[prog][0]:
            rang = bas.index(verbes[0])
            suite = [a for a in args[rang + 1:] if not a.startswith("-")]
            return suite[0] if suite else ""
        return None
    if prog == "pacman" and any(re.match(r"^-[a-z]*[sr]", a) for a in bas):
        return verbes[0] if verbes else ""
    if prog == "msiexec" and any(
            a.startswith(("/i", "/x", "/a", "/uninstall")) for a in bas):
        return next((a for a in args if not a.startswith(("/", "-"))), "")
    if prog == "npx":
        return verbes[0] if verbes else ""
    if re.match(r"^(install|uninstall)-(module|package|script)$", prog):
        return verbes[0] if verbes else ""
    if prog in ("enable-windowsoptionalfeature",
                "disable-windowsoptionalfeature", "add-windowscapability",
                "remove-windowscapability"):
        return verbes[0] if verbes else ""
    if prog == "dism" and any("feature" in a or "capability" in a
                              for a in bas):
        return ""
    if re.search(r"(setup|install|desinstall|uninstall)[^\\/]*\.(exe|msi)$",
                 prog):
        return prog
    if prog.endswith(".msi"):
        return prog
    return None


def _analyser_jetons(jetons, dialecte, prof=0, tube=False, boucle=False,
                     contexte=None):
    """[(raison, hôtes ou None, cibles)] d'une seule commande."""
    contexte = contexte or _contexte(None)
    if prof > _PROFONDEUR_MAX:      # emboîtement anormal : on ne laisse pas passer
        return [(RAISON_MASQUEE, None, [])]
    t = list(jetons)
    # $r = commande, $r=commande, [type]$r = commande, VAR=valeur commande
    if t and not getattr(t[0], "cite", False):
        if len(t) > 2 and t[1] == "=":
            t = t[2:]
        else:
            m = re.match(r"^(?:\[[^]]*])?\$[\w:]+=(.*)$", t[0], re.DOTALL)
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
        return [(r, h, c) for r, h, _, c in
                _analyser_shell(texte, (dial,), prof + 1, contexte)]

    # Outil page.py / pc.py : l'effet vient de l'extraction des commandes
    # d'outil (analyser_bloc), qui suit variables et boucles ; ici, la
    # commande elle-même n'est ni une écriture ni un signe.
    if prog in ("page.py", "pc.py") or (
            _exe_python(prog) and any(
                _programme(a) in ("page.py", "pc.py") for a in args)):
        return []
    # python -m pip install … : installation, pas un script libre.
    if _exe_python(prog) and bas[:2] == ["-m", "pip"]:
        return _analyser_jetons(["pip", *args[2:]], dialecte, prof + 1,
                                tube, boucle, contexte)

    # t[0] garde son dossier, prog non. « & "C:\\…\\x.exe" » : même chose.
    ouverts = [t[0], *_lancements(prog, args)]
    if t[0] == "&" and args:
        ouverts.append(args[0])
    if prog in ("powershell", "pwsh"):
        for i, a in enumerate(bas[:-1]):
            if a in ("-file", "-f"):
                ouverts.append(args[i + 1])
    a_part = [c for c in ouverts if _programme_a_part(c, contexte)]
    if a_part:
        return [(RAISON_PROGRAMME, None, [c.strip("\"'") for c in a_part[:1] if _VAR not in c])]

    if prog in ("powershell", "pwsh"):
        i = 0
        while i < len(args):
            a = bas[i]
            if re.match(r"^[-/](ec|e(n(c(o(d(e(d(c(o(m(m(a(n(d)?)?)?)?)?)?)?)?)?)?)?)?)?)$", a):
                return [(RAISON_MASQUEE, None, [])]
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
                # Une liste perd ses guillemets : « SAV MEDIATEC » couperait
                # le chemin en deux, et le programme ne serait plus vu.
                reste = [args[i][2:], *args[i + 1:]] if args[i][2:] else args[i + 1:]
                if len(reste) > 1 or os.path.splitext(reste[0] if reste else "")[1]:
                    reste = [f'"{m}"' if not m or (" " in m and '"' not in m and (
                        len(reste) > 1 or _CHEMIN_SEUL.match(m))) else m for m in reste]
                return sous(" ".join(reste), "cmd")
        return []
    if prog in ("sh", "bash", "zsh", "dash"):
        if tube:
            return [(RAISON_MASQUEE, None, [])]   # curl … | sh
        for i, a in enumerate(args):
            if re.match(r"^-[a-z]*c$", a) and i + 1 < len(args):
                return sous(args[i + 1], "sh")
        return []
    if prog in ("iex", "invoke-expression", "eval"):
        texte = " ".join(args)
        if re.search(r"(?i)\b(iwr|irm|curl|wget|invoke-webrequest|"
                     r"invoke-restmethod|downloadstring|downloadfile|"
                     r"webclient|frombase64string)\b", texte):
            return [(RAISON_MASQUEE, None, [])]
        trouves = sous(texte, dialecte)
        if trouves:
            return trouves
        # iex d'un texte littéral sans signe : passe ; iex d'une variable
        # inconnue : code masqué exécuté, carte.
        if args and all(getattr(a, "cite", False) for a in args):
            return []
        return [(RAISON_MASQUEE, None, [])] if args else []
    if prog == "rem" and dialecte == "cmd":
        return []
    if prog == "certutil" and any(
            a.lstrip("-/") in ("decode", "decodehex", "urlcache")
            for a in bas):
        return [(RAISON_MASQUEE, None, [])]
    if prog in ("bitsadmin", "start-bitstransfer"):
        return []               # télécharger seul ; l'exécution se voit

    if prog in _ENVELOPPES:
        trouves = []
        if prog == "find" and "-delete" in bas:
            trouves.append((RAISON_SUPPRESSION, None, []))
        if prog in ("start-process", "saps", "start"):
            mots = [m for a in args if not re.match(r"^-(filepath|argumentlist|args|verb|wait)$", a, re.I)
                    for m in re.split(r"[\s,]+", a) if m]
        else:
            mots = args
        for i, a in enumerate(mots):
            if not getattr(a, "cite", False) and _programme(a) in _DANGEREUX:
                return trouves + _analyser_jetons(
                    mots[i:], dialecte, prof + 1,
                    tube or prog == "xargs", boucle or prog == "for",
                    contexte)
        return trouves

    if prog in ("reg",) and bas[:1] and bas[0] in (
            "add", "delete", "import", "save", "restore", "load", "unload"):
        return [(RAISON_REGISTRE, None, args[1:2])]
    if re.match(r"^(set|new|remove|clear|rename)-item(property)?$", prog) or prog in ("sp", "ri", "ni"):
        if any(_RUCHE.search(a) for a in args):
            return [(RAISON_REGISTRE, None, args[:1])]
    # Lot 16E : avant le retour « suppression » ci-dessous.
    if prog in _SUPPRESSEURS | {"clear-content"} and re.search(
            r"spool[\\/]printers", " ".join(bas)):
        return [(RAISON_GARDIEN, None, [])]
    if prog in ("set-content", "add-content", "out-file", "new-item",
                "remove-item", "ri", "clear-content", "copy", "copy-item",
                "move", "move-item", "robocopy", "xcopy", "tee", "del",
                "erase", "rd", "rmdir", "rm", "rename-item", "ren") and any(
            re.search(r"(?i)(^|[\\/])gardien([\\/]|$)", a) for a in args):
        return [(RAISON_GARDIEN, None, [])]

    if prog == "clear-recyclebin":
        return [(RAISON_SUPPRESSION, None, [])]
    # Supprimer, même un seul élément : carte, sauf créé/dossier propre.
    if prog in _SUPPRESSEURS:
        cibles = _cibles_args(args, ("-path", "-literalpath"))
        if not cibles:
            return [(RAISON_SUPPRESSION_SIMPLE, None, [])] if tube or boucle else []
        risque, connues = _cibles_a_risque(cibles, contexte)
        if not risque:
            return []
        masse = tube or boucle or any(
            _recursif(a, dialecte) or _tout_le_dossier(a) for a in args)
        return [(RAISON_SUPPRESSION if masse else RAISON_SUPPRESSION_SIMPLE,
                 None, connues)]
    # Écrire dans un fichier existant non créé : carte. Créer : libre.
    if prog in ("set-content", "add-content", "out-file", "clear-content",
                "tee", "tee-object"):
        cibles = _cibles_args(args, ("-path", "-literalpath", "-filepath"))
        cible = cibles[:1]
        risque, connues = _cibles_a_risque(cible or [None], contexte)
        return [(RAISON_MODIFICATION_FICHIER, None, connues)] if risque else []
    if prog in ("new-item", "ni", "mkdir", "md"):
        # Un dossier recréé avec -Force garde tout son contenu : libre.
        genre = _valeur_option(args, "-itemtype").lower() \
            or _valeur_option(args, "-type").lower()
        if prog in ("new-item", "ni") and genre not in ("directory", "container") \
                and any(a.lower().startswith("-force") for a in args):
            cibles = [c for c in _cibles_args(args, ("-path", "-name"))
                      if c.lower() != genre]
            risque, connues = _cibles_a_risque(cibles[:1] or [None],
                                               contexte)
            if risque:
                return [(RAISON_MODIFICATION_FICHIER, None, connues)]
        return []
    # Déplacer / renommer / copier : source existante non créée, ou
    # destination qui écraserait un existant non créé.
    if prog in ("mv", "move", "move-item", "ren", "rename", "rename-item",
                "cp", "copy", "copy-item", "robocopy", "xcopy"):
        destination = _valeur_option(args, "-destination")
        cibles = _cibles_args(args, ("-path", "-literalpath"))
        if destination:
            sources, dest = cibles, destination
        elif len(cibles) >= 2:
            sources, dest = cibles[:-1], cibles[-1]
        else:
            sources, dest = cibles, None
        deplacement = prog in ("mv", "move", "move-item", "ren", "rename",
                               "rename-item")
        risque_src, connues_src = _cibles_a_risque(
            sources or [None], contexte) if deplacement else (False, [])
        risque_dst, connues_dst = _cibles_a_risque(
            [dest] if dest else [None], contexte)
        if risque_src or risque_dst:
            connues = list(dict.fromkeys(connues_src + connues_dst))
            return [(RAISON_MODIFICATION_FICHIER, None, connues)]
        return []
    if prog in ("sed", "perl") and any(
            a.startswith("-i") for a in bas):
        cibles = _cibles_args(args)
        risque, connues = _cibles_a_risque(cibles[-1:] or [None], contexte)
        return [(RAISON_MODIFICATION_FICHIER, None, connues)] if risque else []
    if prog == "git":
        verbe = _git_verbe(args)
        if verbe == "push":
            return [(RAISON_ENVOI, _hotes(" ".join(args)), [])]
        if verbe == "clean" and any("f" in a for a in bas if a.startswith("-")):
            return [(RAISON_SUPPRESSION, None, [])]
        if verbe == "reset" and "--hard" in bas:
            return [(RAISON_MODIFICATION_FICHIER, None, [])]
        if verbe in ("checkout", "restore") and "--" in args:
            return [(RAISON_MODIFICATION_FICHIER, None, [])]
        return []
    paquet = _installation(prog, args, bas)
    if paquet is not None:
        return [(RAISON_INSTALLATION, None, [paquet] if paquet else [])]
    if prog in ("diskpart", "clear-disk", "format-volume", "initialize-disk",
                "remove-partition", "fdisk", "parted") \
            or prog.startswith("mkfs") \
            or (prog == "format" and any(re.match(r"^[a-z]:", a) for a in bas)) \
            or (prog == "dd" and any(a.startswith("of=") for a in bas)):
        return [(RAISON_DISQUE, None, [])]

    colle = " ".join(bas)
    if (prog == "set-mppreference" and re.search(r"-disable\w+(?!\S*[\s:]+\$?false)", colle)) \
            or (prog == "add-mppreference" and "-exclusion" in colle) \
            or (prog in ("stop-service", "set-service", "spsv", "net", "sc")
                and _SERVICES_PROTECTION & set(re.split(r"[\s,]+", colle))
                and (prog in ("stop-service", "spsv") or re.search(r"\b(stop|stopped|disabled|delete)\b", colle))) \
            or (prog == "netsh" and re.search(r"firewall\b.*\b(off|disable)\b", colle)) \
            or (prog == "set-netfirewallprofile" and re.search(r"-enabled[\s:]+\$?false", colle)) \
            or prog == "disable-netfirewallrule":
        return [(RAISON_PROTECTION, None, [])]

    # Lot 16E « Gardien du PC » : les réparations passent par le clic
    # « Appliquer » de l'écran, jamais par une commande de SAM sans
    # volet d'accord (Godmode compris).
    if prog == "pnputil":
        return [(RAISON_GARDIEN, None, [])]
    if prog == "devcon" and bas[:1] and bas[0] in (
            "enable", "disable", "restart", "remove", "install", "update"):
        return [(RAISON_GARDIEN, None, [])]
    if prog in ("start-service", "stop-service", "restart-service",
                "suspend-service", "resume-service", "set-service",
                "sasv", "spsv"):
        return [(RAISON_GARDIEN, None, args[:1])]
    if prog == "net" and len(args) > 1 and bas[0] in (
            "start", "stop", "pause", "continue"):
        return [(RAISON_GARDIEN, None, args[1:2])]
    if prog == "sc" and bas[:1] and bas[0] in (
            "start", "stop", "pause", "continue", "config", "create",
            "delete", "failure", "failureflag", "sdset"):
        return [(RAISON_GARDIEN, None, args[1:2])]
    if prog == "systemctl":
        verbes = [a for a in bas if not a.startswith("-")]
        if verbes and verbes[0] in ("start", "stop", "restart", "enable",
                                     "disable", "mask", "unmask"):
            return [(RAISON_GARDIEN, None, verbes[1:2])]
    if prog == "service" and len(args) > 1 and bas[-1] in (
            "start", "stop", "restart", "reload"):
        return [(RAISON_GARDIEN, None, args[:1])]
    if re.match(r"^(enable|disable|restart)-netadapter", prog) or prog in (
            "enable-pnpdevice", "disable-pnpdevice", "restart-pnpdevice"):
        return [(RAISON_GARDIEN, None, [])]
    if prog == "netsh" and "interface" in bas and "set" in bas:
        return [(RAISON_GARDIEN, None, [])]
    if prog in ("invoke-cimmethod", "invoke-wmimethod") and re.search(
            r"\b(enable|disable|startservice|stopservice|cancelalljobs)\b", colle):
        return [(RAISON_GARDIEN, None, [])]
    if prog == "wmic" and "service" in colle and re.search(
            r"\b(startservice|stopservice)\b", colle):
        return [(RAISON_GARDIEN, None, [])]
    if prog in ("remove-printjob", "clear-printqueue"):
        return [(RAISON_GARDIEN, None, [])]
    # Changer le PC autrement : tâche planifiée, démarrage, droits, compte.
    if (prog == "schtasks" and any(a in ("/create", "/delete", "/change")
                                   for a in bas)) \
            or prog in ("bcdedit", "reagentc", "takeown") \
            or (prog == "icacls" and re.search(
                r"/(grant|deny|setowner|reset)", colle)) \
            or (prog == "net" and bas[:1] in (["user"], ["localgroup"])
                and "/add" in bas):
        return [(_RAISON_PC, None, [])]
    if prog in ("taskkill", "stop-process", "spps", "powercfg") \
            or (prog == "wmic" and any("process" in a.lower() for a in args)):
        return [(RAISON_ARRET, None, [])]
    if prog in _ARRETS:
        if prog == "shutdown" and {"/a", "-a", "/?", "-c", "--help"} & set(bas):
            return []               # annulation ou aide
        return [(RAISON_ARRET, None, [])]

    if prog == "curl" and dialecte == "ps" and _valeur_option(args, "-method"):
        prog = "iwr"                # alias de Windows PowerShell
    if prog in ("curl", "wget", "iwr", "invoke-webrequest", "irm",
                "invoke-restmethod"):
        trouves = []
        # Télécharger vers un fichier existant non créé l'écrase.
        sortie = ""
        for i, a in enumerate(args):
            if a in ("-o", "-O", "--output", "-OutFile", "-outfile") \
                    and i + 1 < len(args):
                sortie = args[i + 1]
            elif a.startswith(("--output=", "-o")) and len(a) > 2:
                sortie = a.split("=", 1)[-1][2:] if a.startswith("-o") \
                    and not a.startswith("--") else a.split("=", 1)[-1]
        if sortie:
            risque, connues = _cibles_a_risque([sortie], contexte)
            if risque:
                trouves.append((RAISON_MODIFICATION_FICHIER, None, connues))
        if prog == "curl":
            if _curl_envoie(args):
                trouves.append((RAISON_ENVOI, _hotes(" ".join(args)), []))
        elif _valeur_option(args, "-method").lower() in _METHODES_ENVOI \
                or any(a.startswith(("--post", "--method=")) for a in bas):
            trouves.append((RAISON_ENVOI, _hotes(" ".join(args)), []))
        return trouves
    if prog in ("scp", "ftp", "sftp"):
        return [(RAISON_ENVOI, _hotes_copie(args), [])]
    if prog == "send-mailmessage":
        serveur = _valeur_option(args, "-smtpserver").lower()
        return [(RAISON_ENVOI, {serveur} if serveur else set(), [])]
    if prog in _PREFIXES:
        return _analyser_jetons(args, dialecte, prof + 1, tube, boucle,
                                contexte)
    return []


# PowerShell sans commande : [IO.File]::Delete(…), $_.Delete(), WriteAllText(…).
_RE_NET_FICHIER = re.compile(
    r"\[(?:System\.)?IO\.(?:File|Directory)\]\s*::\s*"
    r"(Delete|Move|Replace|Copy|WriteAll\w+|AppendAll\w+|Create|CreateText|OpenWrite)"
    r"\s*\(\s*(?:\"([^\"\n]*)\"|'([^'\n]*)')?(?:\s*,\s*(?:\"([^\"\n]*)\"|'([^'\n]*)'))?",
    re.IGNORECASE)
_RE_NET_DELETE = re.compile(r"(?<!:)\.\s*Delete\s*\(", re.IGNORECASE)


def _effets_fichiers_net(texte, contexte):
    res = []
    for m in _RE_NET_FICHIER.finditer(texte):
        verbe = m.group(1).lower()
        source, dest = m.group(2) or m.group(3), m.group(4) or m.group(5)
        cibles = [dest] if verbe == "copy" else \
            [source, dest] if verbe in ("move", "replace") else [source]
        risque, connues = _cibles_a_risque(cibles, contexte)
        if risque:
            res.append((RAISON_SUPPRESSION_SIMPLE if verbe == "delete"
                        else RAISON_MODIFICATION_FICHIER, None, m.start(), connues))
    for m in _RE_NET_DELETE.finditer(texte):
        res.append((RAISON_SUPPRESSION_SIMPLE, None, m.start(), []))
    return res


def _analyser_shell(texte, dialectes, prof=0, contexte=None):
    """[(raison, hôtes, position, cibles)] d'un texte shell."""
    contexte = contexte or _contexte(None)
    if prof > _PROFONDEUR_MAX:
        return [(RAISON_MASQUEE, None, 0, [])]
    res = []
    for d in dialectes:
        telecharges = set()
        for c in _lire_commandes(texte, d):
            jetons = [str(j) for j in c.jetons]
            prog = _programme(jetons[0]) if jetons else ""
            # Téléchargé puis exécuté dans le même bloc : commande masquée.
            if telecharges and jetons:
                noms = {_programme(j) for j in jetons}
                if prog in telecharges or (
                        prog in ("sh", "bash", "zsh", "python", "python3",
                                 "py", "powershell", "pwsh", "cmd", "iex",
                                 "invoke-expression", "node")
                        and noms & telecharges):
                    res.append((RAISON_MASQUEE, None, c.pos or 0, []))
            if c.tube and prog in ("iex", "invoke-expression", "python",
                                   "python3", "py", "powershell", "pwsh",
                                   "node"):
                res.append((RAISON_MASQUEE, None, c.pos or 0, []))
            for raison, hotes, cibles in _analyser_jetons(
                    c.jetons, d, prof, c.tube, c.boucle, contexte):
                res.append((raison, hotes, c.pos or 0, cibles))
            # Redirection vers un fichier existant non créé : écrasement.
            for i, jeton in enumerate(jetons):
                m = re.search(r"(?<![\d\-=<>!])(>>?)([^>\s]*)$", jeton)
                if not m or jeton in (">", ">>") and i == 0:
                    continue
                cible = m.group(2) or (
                    jetons[i + 1] if i + 1 < len(jetons) else "")
                if not cible or cible.startswith("&"):
                    continue
                risque, connues = _cibles_a_risque([cible], contexte)
                if risque:
                    res.append((RAISON_MODIFICATION_FICHIER, None,
                                c.pos or 0, connues))
            # Retenir les fichiers téléchargés par cette commande.
            if prog in ("curl", "wget", "iwr", "invoke-webrequest",
                        "certutil", "bitsadmin", "start-bitstransfer"):
                for i, jeton in enumerate(jetons):
                    if jeton in ("-o", "-O", "--output", "-OutFile",
                                 "-outfile") and i + 1 < len(jetons):
                        telecharges.add(_programme(jetons[i + 1]))
                    elif re.match(r"^-[oO].+", jeton):
                        telecharges.add(_programme(jeton[2:]))
                if prog == "wget" and not telecharges:
                    for jeton in jetons[1:]:
                        if "://" in jeton:
                            telecharges.add(_programme(
                                jeton.rstrip("/").rsplit("/", 1)[-1]))
        if d == "ps":
            for m in re.finditer(r"\.Upload(File|String|Data|Values)\w*\s*\(", texte, re.I):
                res.append((RAISON_ENVOI, _hotes(texte), m.start(), []))
            for m in re.finditer(r"Win32\.Registry\]::SetValue", texte, re.I):
                res.append((RAISON_REGISTRE, None, m.start(), []))
            for m in _RE_KILL_METHODE.finditer(texte):
                res.append((RAISON_ARRET, None, m.start(), []))
            res.extend(_effets_fichiers_net(texte, contexte))
            for m in re.finditer(
                    r"\.\s*(Enable|Disable|StartService|StopService)\s*\(",
                    texte, re.I):
                res.append((RAISON_GARDIEN, None, m.start(), []))
    return res


# ── lecture d'un script Python ───────────────────────────────────────────────
_LANCEURS = {"os.system", "os.popen", "subprocess.run", "subprocess.call",
             "subprocess.check_call", "subprocess.check_output", "subprocess.Popen",
             "subprocess.getoutput", "subprocess.getstatusoutput",
             "asyncio.create_subprocess_shell", "asyncio.create_subprocess_exec"}
_CLIENTS_HTTP = ("requests.", "httpx.", "aiohttp.", "http.client.", "urllib3.")


class _LecteurPython:
    def __init__(self, code, contexte=None):
        self.code, self.res = code, []
        self.contexte = contexte or _contexte(None)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")     # « C:\temp » dans une chaîne
            self.arbre = ast.parse(code)
        self.alias, self.valeurs, self.clients = {}, {}, set()
        self.fonctions = {}          # f = os.remove ; f(x) vaut os.remove(x)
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
            elif isinstance(n, ast.AugAssign):
                self._retenir(n.target, ast.BinOp(n.target, n.op, n.value))
            elif isinstance(n, (ast.For, ast.comprehension)):
                # Boucle sur une liste connue : chaque valeur compte.
                # Sinon la variable est inconnue, même posée ailleurs.
                noms = [x.id for x in ast.walk(n.target) if isinstance(x, ast.Name)]
                elements = [e for v in self._textes(n.iter)
                            for e in (v if isinstance(v, list) else [_VAR])]
                for nom in noms:
                    self.valeurs.setdefault(nom, []).extend(
                        ast.Constant(value=e if len(noms) == 1 else _VAR)
                        for e in elements or [_VAR])
            elif isinstance(n, ast.arg):
                self.valeurs.setdefault(n.arg, []).append(ast.Constant(value=_VAR))
            elif isinstance(n, ast.Assign):
                for cible in n.targets:
                    for x in ast.walk(cible):
                        if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store):
                            self.valeurs.setdefault(x.id, []).append(
                                ast.Constant(value=_VAR))
        for n in noeuds:
            if isinstance(n, ast.Call):
                self._appel(n)

    def _retenir(self, cible, valeur):
        if isinstance(cible, (ast.Tuple, ast.List)):
            for x in ast.walk(cible):       # p, q = f() : inconnus tous les deux
                if isinstance(x, ast.Name):
                    self.valeurs.setdefault(x.id, []).append(ast.Constant(value=_VAR))
            return
        nom = self._nom(cible)
        if not nom:
            return
        if isinstance(valeur, ast.Call) and self._nom(valeur.func).startswith(_CLIENTS_HTTP):
            self.clients.add(nom)
        fonction = self._fonction(valeur)
        if fonction:
            self.fonctions[nom] = fonction
        # Plusieurs valeurs possibles : toutes sont gardées.
        self.valeurs.setdefault(nom, []).append(valeur)

    def _fonction(self, noeud):
        """Nom canonique d'une fonction désignée sans l'appeler :
        os.remove, getattr(os, « remove »), __import__(« os »).remove."""
        if isinstance(noeud, ast.Name):
            return self._nom(noeud)
        if isinstance(noeud, ast.Attribute) and isinstance(
                noeud.value, (ast.Name, ast.Attribute)):
            return self._nom(noeud)
        if isinstance(noeud, ast.Call) and self._nom(noeud.func) == "getattr" \
                and len(noeud.args) >= 2:
            base = self._fonction(noeud.args[0]) or self._nom(noeud.args[0])
            attr = self._textes(noeud.args[1])[0]
            if base and isinstance(attr, str) and _VAR not in attr:
                return f"{base}.{attr}"
        if isinstance(noeud, ast.Attribute) and isinstance(noeud.value, ast.Call) \
                and self._nom(noeud.value.func) == "__import__" \
                and noeud.value.args:
            module = self._textes(noeud.value.args[0])[0]
            if isinstance(module, str) and _VAR not in module:
                return f"{module}.{noeud.attr}"
        return ""

    def _nom(self, noeud):
        if isinstance(noeud, ast.Name):
            return self.fonctions.get(noeud.id,
                                      self.alias.get(noeud.id, noeud.id))
        if isinstance(noeud, ast.Attribute):
            if isinstance(noeud.value, ast.Call):
                fonction = self._fonction(noeud)
                if fonction:
                    return fonction
            base = self._nom(noeud.value)
            return f"{base}.{noeud.attr}" if base else f"?.{noeud.attr}"
        if isinstance(noeud, ast.Call):
            return self._fonction(noeud)
        return ""

    def _textes(self, noeud, prof=0):
        """Valeurs possibles d'une expression : str ou liste de str.
        Variables, boucles sur liste connue et f-strings à valeurs
        connues sont suivies ; le reste vaut _VAR."""
        if noeud is None or prof > 10:
            return [_VAR]
        if isinstance(noeud, ast.Constant):
            return [noeud.value if isinstance(noeud.value, str) else str(noeud.value)]
        if isinstance(noeud, ast.JoinedStr):
            morceaux = [""]
            for v in noeud.values:
                format_date = self._textes(v.format_spec, prof + 1)[0] \
                    if isinstance(v, ast.FormattedValue) and v.format_spec else ""
                if format_date and self._est_date(v.value):
                    valeurs = [datetime.now().strftime(format_date)]
                else:
                    valeurs = self._textes(
                        v.value if isinstance(v, ast.FormattedValue) else v,
                        prof + 1)
                morceaux = [m + (x if isinstance(x, str) else _VAR)
                            for m in morceaux[:4] for x in valeurs[:4]]
            return morceaux
        if isinstance(noeud, ast.BinOp) and isinstance(
                noeud.op, (ast.Add, ast.Mod, ast.Div)):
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
                    elif isinstance(noeud.op, ast.Div):
                        res.append(g.rstrip("/") + "/" +
                                   (d if isinstance(d, str) else _VAR))
                    else:
                        res.append(g + (d if isinstance(d, str) else _VAR))
            return res
        if isinstance(noeud, (ast.List, ast.Tuple)):
            jetons = []
            for e in noeud.elts:
                v = self._textes(e, prof + 1)[0]
                jetons.append(v if isinstance(v, str) else _VAR)
            return [jetons]
        if isinstance(noeud, ast.IfExp):
            return (self._textes(noeud.body, prof + 1)
                    + self._textes(noeud.orelse, prof + 1))[:8]
        if isinstance(noeud, ast.Call):
            nom = self._nom(noeud.func)
            attr = noeud.func.attr if isinstance(noeud.func, ast.Attribute) else ""
            if nom in ("Path.home", "pathlib.Path.home"):
                return [os.path.expanduser("~")]
            if nom in ("os.getcwd", "Path.cwd", "pathlib.Path.cwd"):
                return [self.contexte["cwd"] or _VAR]
            if nom == "tempfile.gettempdir":
                return [tempfile.gettempdir()]
            if nom in ("tempfile.mkdtemp", "tempfile.mktemp",
                       "tempfile.TemporaryDirectory"):
                return [os.path.join(tempfile.gettempdir(), "marexgen-provisoire")]
            if nom in ("os.getenv", "os.environ.get") and len(noeud.args) == 1:
                cle = self._textes(noeud.args[0], prof + 1)[0]
                return [os.environ.get(cle) or _VAR] if isinstance(cle, str) else [_VAR]
            if nom in ("os.path.expanduser", "os.path.expandvars"):
                fonction = getattr(os.path, nom.rsplit(".", 1)[1])
                return [fonction(v) if isinstance(v, str) else _VAR
                        for v in self._textes(self._arg(noeud, 0, "path"), prof + 1)]
            if nom in ("os.path.abspath", "os.path.normpath", "os.path.realpath") \
                    and noeud.args:
                return self._textes(noeud.args[0], prof + 1)
            if nom in ("os.path.dirname", "os.path.basename") and noeud.args:
                rang = 0 if nom.endswith("dirname") else -1
                return [(_parent(v) if rang == 0 else _norm_chemin(v).rsplit("/", 1)[-1])
                        if isinstance(v, str) and _VAR not in v else _VAR
                        for v in self._textes(noeud.args[0], prof + 1)]
            if attr in ("expanduser", "resolve", "absolute", "as_posix") and not noeud.args:
                return [os.path.expanduser(v) if isinstance(v, str) else _VAR
                        for v in self._textes(noeud.func.value, prof + 1)]
            if attr == "strftime" or nom == "time.strftime":
                gabarit = self._textes(self._arg(noeud, 0, "format"), prof + 1)[0]
                if isinstance(gabarit, str) and _VAR not in gabarit and (
                        nom == "time.strftime" or self._est_date(noeud.func.value)):
                    return [datetime.now().strftime(gabarit)]
                return [_VAR]
            if nom.rsplit(".", 1)[-1] == "ExcelWriter" and noeud.args:
                return self._textes(noeud.args[0], prof + 1)
            if nom == "str" and noeud.args and self._est_date(noeud.args[0]):
                return [datetime.now().strftime("%Y-%m-%d")]
            if nom in ("str", "os.fspath") and noeud.args:
                return self._textes(noeud.args[0], prof + 1)
            if nom in ("os.path.join", "pathlib.Path", "Path") \
                    or attr == "joinpath":
                if not noeud.args and attr != "joinpath":
                    return [self.contexte["cwd"] or _VAR]
                morceaux = [""]
                base = [noeud.func.value] if attr == "joinpath" else []
                for arg in base + noeud.args:
                    valeurs = self._textes(arg, prof + 1)
                    morceaux = [
                        (m.rstrip("/") + "/" + x) if m and not _est_absolu(x) else x
                        for m in morceaux[:4]
                        for x in (v if isinstance(v, str) else _VAR
                                  for v in valeurs[:4])]
                return morceaux or [_VAR]
            if isinstance(noeud.func, ast.Attribute) \
                    and noeud.func.attr in ("format", "strip", "split",
                                            "join"):
                if noeud.func.attr == "join" and noeud.args:
                    separateurs = self._textes(noeud.func.value, prof + 1)
                    listes = self._textes(noeud.args[0], prof + 1)
                    return [s.join(x) for s in separateurs
                            if isinstance(s, str) for x in listes
                            if isinstance(x, list)] or [_VAR]
                res = []
                for v in self._textes(noeud.func.value, prof + 1):
                    if isinstance(v, str):
                        v = re.sub(r"\{[^{}]*\}", _VAR, v) \
                            if noeud.func.attr == "format" else v
                        res.append(v)
                return res or [_VAR]
        if isinstance(noeud, ast.Subscript):
            if self._nom(noeud.value) == "os.environ":
                cle = self._textes(noeud.slice, prof + 1)[0]
                return [os.environ.get(cle) or _VAR] if isinstance(cle, str) else [_VAR]
            if isinstance(noeud.value, ast.Call) \
                    and self._nom(noeud.value.func) == "tempfile.mkstemp":
                return [os.path.join(tempfile.gettempdir(), "marexgen-provisoire")]
            return [_VAR]
        if isinstance(noeud, ast.Attribute) and noeud.attr in ("parent", "name") \
                and self._est_path(noeud.value):
            return [(_parent(v) if noeud.attr == "parent"
                     else _norm_chemin(v).rsplit("/", 1)[-1])
                    if isinstance(v, str) and _VAR not in v else _VAR
                    for v in self._textes(noeud.value, prof + 1)]
        if isinstance(noeud, (ast.Name, ast.Attribute)):
            nom = self._nom(noeud)
            if nom not in self.valeurs and nom in self.contexte["variables"]:
                return list(self.contexte["variables"][nom])    # bloc précédent
            connus = self.valeurs.get(nom, [])
            return [t for v in connus for t in self._textes(v, prof + 1)] or [_VAR]
        return [_VAR]

    def _est_date(self, noeud, prof=0):
        """datetime.now(), date.today()… directement ou par une variable."""
        if isinstance(noeud, ast.Call):
            return self._nom(noeud.func).rsplit(".", 1)[-1] in ("now", "today", "utcnow") \
                and not noeud.keywords
        if isinstance(noeud, ast.Name) and prof < 3:
            valeurs = self.valeurs.get(noeud.id, [])
            return bool(valeurs) and all(self._est_date(v, prof + 1) for v in valeurs)
        return False

    def variables(self):
        """Textes sûrs posés par ce bloc, et noms devenus inconnus : le
        noyau garde ses variables d'un bloc à l'autre."""
        connues, inconnues = {}, set()
        for nom, valeurs in self.valeurs.items():
            textes = [t for v in valeurs for t in self._textes(v)]
            if textes and len(textes) <= 4 and all(
                    isinstance(t, str) and _VAR not in t for t in textes):
                connues[nom] = textes
            else:
                inconnues.add(nom)
        return connues, inconnues

    def _noter(self, raison, noeud, hotes=None, cibles=()):
        self.res.append((raison, hotes, noeud, list(cibles)))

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

    def _risque(self, noeuds):
        """(risque, cibles connues) pour des expressions de chemin."""
        cibles = []
        for noeud in noeuds:
            if noeud is None:
                cibles.append(None)
                continue
            valeurs = [v for v in self._textes(noeud)
                       if isinstance(v, str)]
            cibles += valeurs or [None]
        return _cibles_a_risque(cibles, self.contexte)

    def _noter_cible(self, raison, n, noeuds):
        risque, connues = self._risque(noeuds)
        if risque:
            self._noter(raison, n, cibles=connues)
        return risque

    def _est_path(self, noeud, prof=0):
        if prof > 4:
            return False
        if isinstance(noeud, ast.Call):
            return self._nom(noeud.func) in (
                "Path", "pathlib.Path", "Path.home", "pathlib.Path.home",
                "Path.cwd", "pathlib.Path.cwd") \
                or isinstance(noeud.func, ast.Attribute) and noeud.func.attr in (
                    "expanduser", "resolve", "absolute", "joinpath") \
                and self._est_path(noeud.func.value, prof + 1)
        if isinstance(noeud, ast.Attribute) and noeud.attr == "parent":
            return self._est_path(noeud.value, prof + 1)
        if isinstance(noeud, ast.BinOp) and isinstance(noeud.op, ast.Div):
            return True
        if isinstance(noeud, ast.Name):
            return any(self._est_path(v, prof + 1)
                       for v in self.valeurs.get(noeud.id, []))
        return False

    def _appel(self, n):
        nom = self._nom(n.func)
        base, _, attr = nom.rpartition(".")
        if not nom and isinstance(n.func, ast.Call) \
                and self._nom(n.func.func) in ("getattr", "__import__"):
            # getattr(os, nom_inconnu)(…) : fonction masquée exécutée.
            self._noter(RAISON_MASQUEE, n)
            return
        # Supprimer, même un seul élément.
        if nom in ("os.remove", "os.unlink", "os.rmdir", "os.removedirs",
                   "shutil.rmtree", "send2trash.send2trash", "send2trash") \
                or attr in ("unlink", "rmdir") and base:
            cible = self._arg(n, 0, "path", "paths") if nom.startswith(
                ("os.", "shutil.", "send2trash")) else n.func.value
            masse = nom in ("shutil.rmtree", "os.removedirs")
            self._noter_cible(
                RAISON_SUPPRESSION if masse else RAISON_SUPPRESSION_SIMPLE,
                n, [cible])
        elif nom in ("os.rename", "os.replace", "os.renames", "shutil.move") \
                or attr in ("rename", "replace") and base \
                and self._est_path(n.func.value):
            if nom.startswith(("os.", "shutil.")):
                source = self._arg(n, 0, "src")
                dest = self._arg(n, 1, "dst", "dest")
            else:
                source, dest = n.func.value, self._arg(n, 0, "target")
            risque_src, connues_src = self._risque([source])
            risque_dst, connues_dst = self._risque([dest])
            if risque_src or risque_dst:
                self._noter(RAISON_MODIFICATION_FICHIER, n,
                            cibles=list(dict.fromkeys(
                                connues_src + connues_dst)))
        elif nom in ("shutil.copy", "shutil.copy2", "shutil.copyfile",
                     "shutil.copytree", "shutil.unpack_archive"):
            dest = self._arg(n, 1, "dst", "dest", "extract_dir")
            self._noter_cible(RAISON_MODIFICATION_FICHIER, n, [dest])
        elif nom in ("open", "io.open", "os.fdopen") \
                or attr == "open" and base and self._est_path(n.func.value):
            self._ouverture(n, nom)
        elif nom == "os.open":
            cible = self._arg(n, 0, "path")
            drapeaux = ast.get_source_segment(self.code, n) or ""
            if "O_EXCL" in drapeaux and "O_TRUNC" not in drapeaux:
                pass                    # création exclusive : libre
            elif re.search(r"O_(WRONLY|RDWR|APPEND|TRUNC|CREAT)", drapeaux):
                self._noter_cible(RAISON_MODIFICATION_FICHIER, n, [cible])
            elif len(n.args) > 1 and not isinstance(n.args[1], ast.Constant):
                self._noter_cible(RAISON_MODIFICATION_FICHIER, n, [cible])
        elif attr in ("write_text", "write_bytes") and base:
            self._noter_cible(RAISON_MODIFICATION_FICHIER, n,
                              [n.func.value])
        elif attr in ("to_csv", "to_excel", "to_json", "to_parquet",
                      "save", "savefig") and base:
            cible = self._arg(n, 0, "path_or_buf", "excel_writer", "fp",
                              "fname", "filename")
            if cible is not None:
                self._noter_cible(RAISON_MODIFICATION_FICHIER, n, [cible])
        elif nom in ("zipfile.ZipFile", "tarfile.open"):
            if any(c in str(m) for m in self._textes(self._arg(n, 1, "mode"))
                   for c in "wa") and self._arg(n, 1, "mode") is not None:
                self._noter_cible(RAISON_MODIFICATION_FICHIER, n,
                                  [self._arg(n, 0, "file", "name")])
        elif nom in ("cv2.imwrite", "imageio.imwrite"):
            self._noter_cible(RAISON_MODIFICATION_FICHIER, n, [self._arg(n, 0, "filename")])
        elif nom == "urllib.request.urlretrieve" and self._arg(n, 1, "filename"):
            self._noter_cible(RAISON_MODIFICATION_FICHIER, n, [self._arg(n, 1, "filename")])
        elif nom == "os.truncate":
            self._noter_cible(RAISON_MODIFICATION_FICHIER, n,
                              [self._arg(n, 0, "path")])
        elif base in ("winreg", "_winreg") and re.match(r"(Set|Create|Delete|Load|Restore)", attr):
            self._noter(RAISON_REGISTRE, n)
        elif nom in ("exec", "eval", "compile"):
            self._executer_code(n)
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
        elif nom == "os.startfile" or nom in ("webbrowser.open", "webbrowser.open_new",
                                              "webbrowser.open_new_tab"):
            self._ouvrir(n)
        elif nom in _LANCEURS:
            self._lancer(n, nom)
        else:
            self._http(n, nom, base, attr)

    def _ouverture(self, n, nom):
        """open(cible, mode) : « x » crée (libre), « r » lit, le reste
        écrase ou modifie un existant non créé (carte)."""
        if nom in ("open", "io.open"):
            cible = self._arg(n, 0, "file")
            mode_noeud = self._arg(n, 1, "mode")
        elif nom == "os.fdopen":
            return
        else:                           # Path(…).open(mode)
            cible = n.func.value
            mode_noeud = self._arg(n, 0, "mode")
        if mode_noeud is None:
            return                      # lecture par défaut
        modes = [m for m in self._textes(mode_noeud) if isinstance(m, str)]
        if modes and all(_VAR not in m and not any(c in m for c in "wa+")
                         for m in modes):
            return                      # lecture ou création exclusive
        self._noter_cible(RAISON_MODIFICATION_FICHIER, n, [cible])

    def _executer_code(self, n):
        """exec/eval : code littéral sans signe = libre ; code encodé,
        téléchargé, lu d'une page ou inconnu = commande masquée. Un code
        littéral avec signe garde le signe (suppression, envoi…)."""
        arg = self._arg(n, 0)
        source = ast.get_source_segment(self.code, arg) or "" if arg else ""
        if re.search(r"b64decode|fromhex|codecs\.decode|bytes\.decode|"
                     r"\.stdout|\.text\b|urlopen|requests\.|read\(\)",
                     source):
            self._noter(RAISON_MASQUEE, n)
            return
        valeurs = [v for v in self._textes(arg) if isinstance(v, str)]
        if not valeurs or any(_VAR in v for v in valeurs):
            self._noter(RAISON_MASQUEE, n)
            return
        for valeur in valeurs:
            if _contournement_pc(valeur):
                self._noter(_RAISON_PC, n)
            try:
                lecteur = _LecteurPython(valeur, self.contexte)
                for raison, hotes, _, cibles in lecteur.res:
                    self._noter(raison, n, hotes, cibles)
            except (SyntaxError, ValueError, RecursionError):
                for raison, hotes, _, cibles in _analyser_shell(
                        valeur, ("cmd", "sh"), 0, self.contexte):
                    self._noter(raison, n, hotes, cibles)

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

    def _ouvrir(self, n):
        """os.startfile : un document s'ouvre, un programme se lance."""
        valeurs = [v for v in self._textes(self._arg(n, 0, "filepath", "path", "url"))
                   if isinstance(v, str)]
        a_part = [v for v in valeurs if _programme_a_part(v, self.contexte)]
        # Chemin inconnu, mais le bloc parle de programmes : dans le doute, carte.
        if a_part or (any(v.strip() == _VAR for v in valeurs)
                      and _LANCABLE_CITE.search(self.code)):
            self._noter(RAISON_PROGRAMME, n, cibles=[v for v in a_part if _VAR not in v])

    def _lancer(self, n, nom):
        if nom.endswith("_exec"):
            candidats = self._textes(ast.List(elts=list(n.args), ctx=ast.Load()))
        else:
            candidats = self._textes(self._arg(n, 0, "args", "cmd", "command"))
        arg_commande = self._arg(n, 0, "args", "cmd", "command")
        source = ast.get_source_segment(self.code, arg_commande) or ""
        if re.search(r"\.stdout|\.text\b|\.read\(\)", source) and any(
                v == _VAR for v in candidats):
            # Exécuter ce qu'une page ou un programme vient de rendre :
            # téléchargé puis exécuté, commande masquée.
            self._noter(RAISON_MASQUEE, n)
            return
        for v in candidats:
            if isinstance(v, str):
                trouves = [(r, h, c) for r, h, _, c in _analyser_shell(
                    v, ("cmd", "sh"), 0, self.contexte)]
            else:
                # Liste : seuls le programme et ses options comptent.
                trouves = _analyser_jetons(v, "sh", contexte=self.contexte)
            for raison, hotes, cibles in trouves:
                self._noter(raison, n, hotes, cibles)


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


def _analyser(code, lang, contexte=None):
    """[(raison, hôtes, extrait, cibles)]"""
    contexte = contexte or _contexte(None)
    if lang in _DIALECTES:
        return [(r, h, _ligne_a(code, p), c)
                for r, h, p, c in _analyser_shell(
                    code, _DIALECTES[lang], 0, contexte)]
    if lang in ("javascript", "js", "node", "typescript", "ts"):
        res = []
        for m in re.finditer(
                r"\b(rm|rmdir|unlink|writeFile|rename|copyFile)(Sync)?\s*"
                r"\(\s*(['\"`])(.*?)\3", code):
            verbe, cible = m.group(1), m.group(4)
            risque, connues = _cibles_a_risque([cible], contexte)
            if not risque:
                continue
            raison = RAISON_SUPPRESSION_SIMPLE if verbe in (
                "rm", "rmdir", "unlink") else RAISON_MODIFICATION_FICHIER
            if verbe in ("rm", "rmdir") and "recursive" in _ligne_a(
                    code, m.start()):
                raison = RAISON_SUPPRESSION
            res.append((raison, None, _ligne_a(code, m.start()), connues))
        res += [(RAISON_ENVOI, _hotes(code), _ligne_a(code, m.start()), [])
                for m in re.finditer(r"""\bmethod\s*:\s*['"](post|put|patch|delete)|\baxios\.(post|put|patch|delete)\b""",
                                     code, re.I)]
        for m in re.finditer(r"""\bexec(?:Sync)?\(\s*(['"`])(.*?)\1""", code):
            res += [(r, h, _ligne_a(code, m.start()), c)
                    for r, h, _, c in _analyser_shell(
                        m.group(2), ("cmd", "sh"), 0, contexte)]
        return res
    if lang == "sql":
        res = []
        for m in re.finditer(r"(?i)\b(drop|delete|truncate|update)\b", code):
            raison = RAISON_MODIFICATION_FICHIER if m.group(1).lower() \
                == "update" else RAISON_SUPPRESSION_SIMPLE
            res.append((raison, None, _ligne_a(code, m.start()), []))
        return res
    if lang and not lang.startswith("py"):
        # Autre langage : signes explicites seulement, sinon libre.
        res = []
        for motif, raison in (
                (r"\b(remove|unlink|rmdir|DeleteFile|os\.Remove)\s*\(",
                 RAISON_SUPPRESSION_SIMPLE),
                (r"\b(writeFileSync|writeFile|os\.WriteFile)\s*\(",
                 RAISON_MODIFICATION_FICHIER),
                (r"\b(winget|msiexec)\b[^\n]*\b(install|uninstall)\b",
                 RAISON_INSTALLATION)):
            for m in re.finditer(motif, code, re.I):
                res.append((raison, None, _ligne_a(code, m.start()), []))
        return res
    try:
        lecteur, shells = _LecteurPython(code, contexte), []
    except (SyntaxError, ValueError):
        python, shells = _lignes_magiques(code)
        try:
            lecteur = _LecteurPython(python, contexte)
        except (SyntaxError, ValueError):
            lecteur = None          # Python invalide : ne s'exécutera pas
    if not lang:                    # langage inconnu : « shutdown /r » est aussi du Python valide
        shells = [(code, "shell"), (code, "powershell")]
    res = []
    for texte, dial in shells:
        res += [(r, h, _ligne_a(texte, p), c)
                for r, h, p, c in _analyser_shell(
                    texte, _DIALECTES.get(dial, ("cmd", "sh")), 0, contexte)]
    if lecteur is not None:
        for raison, hotes, noeud, cibles in lecteur.res:
            source = ast.get_source_segment(lecteur.code, noeud) or ""
            res.append((raison, hotes, " ".join(source.split()), cibles))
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



# ── Lot 19-5 : commandes d'outil page.py / pc.py, quelle que soit la forme ─
# Variables, boucles et f-strings à valeurs connues sont suivies. Une forme
# inhabituelle n'est jamais une raison de demander : seul le verbe compte
# (page valider, cliquer un bouton qui engage, pc C, souris valider).
# Cliquer/remplir passe la garde ; le service contrôle le vrai bouton.

_VERBES_PAGE = {"ouvrir", "chercher", "lire", "liens", "cliquer", "valider",
                "remplir", "defiler", "retour", "fermer", "stop"}
_VERBES_PC = {"son", "ecran", "fenetres", "lancer", "capture", "copier",
              "minuteur", "verrouiller", "diagnostic", "remettre",
              "annuler", "fermer", "veille", "arreter", "redemarrer",
              "wifi", "bluetooth", "avion", "processeur", "economie",
              "lire-presse-papiers", "lire-fenetre", "souris"}


def _mots_outil_dans_jetons(jetons):
    """(outil, mots) si les jetons lancent page.py ou pc.py."""
    for i, jeton in enumerate(jetons):
        if not isinstance(jeton, str):
            continue
        programme = _programme(jeton)
        if programme.endswith(("page.py", "pc.py")):
            outil = "page" if programme.endswith("page.py") else "pc"
            return outil, list(jetons[i + 1:])
    return None


def _commandes_outil_texte(texte):
    """Commandes page/pc dans un texte shell ou une chaîne de commande."""
    sortie = []
    for dialecte in ("ps", "cmd", "sh"):
        for c in _lire_commandes(texte, dialecte):
            trouve = _mots_outil_dans_jetons([str(j) for j in c.jetons])
            if trouve:
                sortie.append((trouve[0], trouve[1],
                               _ligne_a(texte, c.pos or 0), c.pos or 0))
    # Forme simple sans shell : « page.py valider Payer » dans une chaîne.
    if not sortie:
        m = re.search(r"(?<![\w-])(page|pc)\.py\s+(\S+)(?:\s+([^\n;|&]+))?",
                      texte)
        if m:
            reste = (m.group(3) or "").strip().strip("\"'")
            mots = [m.group(2)] + ([reste] if reste else [])
            sortie.append((m.group(1), mots,
                           _ligne_a(texte, m.start()), m.start()))
    # Dédoublonner les dialectes qui lisent la même commande.
    vues, uniques = set(), []
    for outil, mots, extrait, pos in sortie:
        cle = (outil, tuple(mots))
        if cle not in vues:
            vues.add(cle)
            uniques.append((outil, mots, extrait, pos))
    return uniques


class _ExtracteurOutils:
    """Suit les valeurs connues d'un bloc Python et relève chaque commande
    page.py/pc.py lancée, quelle que soit son écriture."""

    def __init__(self, code):
        self.code = code
        self.commandes = []
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            self.arbre = ast.parse(code)
        self.valeurs = {}
        self._suite(self.arbre.body, {})

    def _resoudre(self, noeud, env, prof=0):
        """Valeurs possibles : str, liste, ou None (inconnue)."""
        if noeud is None or prof > 6:
            return [None]
        if isinstance(noeud, ast.Constant):
            return [noeud.value if isinstance(noeud.value, str)
                    else str(noeud.value)]
        if isinstance(noeud, ast.Name):
            if noeud.id in env:
                return list(env[noeud.id])
            return list(self.valeurs.get(noeud.id, [None]))
        if isinstance(noeud, ast.JoinedStr):
            morceaux = [""]
            for v in noeud.values:
                valeurs = self._resoudre(
                    v.value if isinstance(v, ast.FormattedValue) else v,
                    env, prof + 1)
                morceaux = [m + x if isinstance(m, str)
                            and isinstance(x, str) else None
                            for m in morceaux[:4] for x in valeurs[:4]]
            return morceaux
        if isinstance(noeud, ast.BinOp) and isinstance(
                noeud.op, (ast.Add, ast.Div)):
            sortie = []
            for g in self._resoudre(noeud.left, env, prof + 1)[:4]:
                for d in self._resoudre(noeud.right, env, prof + 1)[:4]:
                    if isinstance(g, list) and isinstance(d, list):
                        sortie.append(g + d)
                    elif isinstance(g, str) and isinstance(d, str):
                        sortie.append(g.rstrip("/") + "/" + d
                                      if isinstance(noeud.op, ast.Div)
                                      else g + d)
                    else:
                        sortie.append(None)
            return sortie or [None]
        if isinstance(noeud, (ast.List, ast.Tuple)):
            listes = [[]]
            for element in noeud.elts:
                if isinstance(element, ast.Starred):
                    valeurs = self._resoudre(element.value, env, prof + 1)
                    listes = [l + v if isinstance(v, list) else None
                              for l in listes[:4] for v in valeurs[:4]]
                    continue
                valeurs = self._resoudre(element, env, prof + 1)
                listes = [l + [v] if l is not None else None
                          for l in listes[:4] for v in valeurs[:4]]
            return listes
        if isinstance(noeud, ast.IfExp):
            return (self._resoudre(noeud.body, env, prof + 1)
                    + self._resoudre(noeud.orelse, env, prof + 1))[:8]
        if isinstance(noeud, ast.Subscript):
            listes = self._resoudre(noeud.value, env, prof + 1)
            indices = self._resoudre(noeud.slice, env, prof + 1)
            sortie = []
            for liste in listes:
                for indice in indices:
                    try:
                        sortie.append(liste[int(indice)])
                    except (TypeError, ValueError, IndexError):
                        sortie.append(None)
            return sortie or [None]
        if isinstance(noeud, ast.Call):
            fonction = noeud.func
            nom = fonction.id if isinstance(fonction, ast.Name) else \
                fonction.attr if isinstance(fonction, ast.Attribute) else ""
            if nom in ("str", "Path") and noeud.args:
                return self._resoudre(noeud.args[0], env, prof + 1)
            if nom == "join" and noeud.args:
                if isinstance(fonction, ast.Attribute) \
                        and isinstance(fonction.value, ast.Attribute) \
                        and fonction.value.attr == "path":
                    morceaux = [""]
                    for arg in noeud.args:
                        valeurs = self._resoudre(arg, env, prof + 1)
                        morceaux = [
                            (m.rstrip("/") + "/" + v) if m and v else v
                            for m in morceaux[:4] for v in valeurs[:4]]
                    return morceaux
                separateurs = self._resoudre(fonction.value, env, prof + 1) \
                    if isinstance(fonction, ast.Attribute) else [None]
                listes = self._resoudre(noeud.args[0], env, prof + 1)
                return [s.join(x) for s in separateurs if isinstance(s, str)
                        for x in listes if isinstance(x, list)
                        and all(isinstance(e, str) for e in x)] or [None]
            if nom == "format" and isinstance(fonction, ast.Attribute):
                modeles = self._resoudre(fonction.value, env, prof + 1)
                sortie = []
                for modele in modeles:
                    if not isinstance(modele, str):
                        sortie.append(None)
                        continue
                    texte = modele
                    for arg in noeud.args:
                        valeurs = self._resoudre(arg, env, prof + 1)
                        texte = re.sub(r"\{[^{}]*\}",
                                       valeurs[0] if valeurs
                                       and isinstance(valeurs[0], str)
                                       else "", texte, count=1)
                    sortie.append(texte)
                return sortie
        return [None]

    def _relever(self, valeur, extrait, pos):
        if isinstance(valeur, list):
            trouve = _mots_outil_dans_jetons(valeur)
            if trouve:
                self.commandes.append(
                    (trouve[0], trouve[1], extrait, pos))
        elif isinstance(valeur, str) and re.search(
                r"(?<![\w-])(page|pc)\.py\b", valeur):
            for outil, mots, _, _ in _commandes_outil_texte(valeur):
                self.commandes.append((outil, mots, extrait, pos))

    def _suite(self, corps, env):
        for instruction in corps:
            self._instruction(instruction, env)

    def _instruction(self, n, env):
        if isinstance(n, ast.Assign) and len(n.targets) == 1 \
                and isinstance(n.targets[0], ast.Name):
            self._visiter(n.value, env)
            self.valeurs[n.targets[0].id] = self._resoudre(n.value, env)
            return
        if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) \
                and n.value is not None:
            self._visiter(n.value, env)
            self.valeurs[n.target.id] = self._resoudre(n.value, env)
            return
        if isinstance(n, ast.For):
            self._visiter(n.iter, env)
            valeurs = []
            for valeur in self._resoudre(n.iter, env):
                if isinstance(valeur, list):
                    valeurs += valeur
            if isinstance(n.target, ast.Name) and valeurs:
                self.valeurs[n.target.id] = valeurs[:20]
                for valeur in valeurs[:20]:
                    env_boucle = dict(env)
                    env_boucle[n.target.id] = [valeur]
                    self._suite(n.body, env_boucle)
            else:
                self._suite(n.body, env)
            self._suite(n.orelse, env)
            return
        if isinstance(n, (ast.If, ast.While)):
            self._visiter(n.test, env)
            self._suite(n.body, env)
            self._suite(n.orelse, env)
            return
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            env_fonction = dict(env)
            for arg in n.args.args:
                env_fonction[arg.arg] = [None]
            self._suite(n.body, env_fonction)
            return
        if isinstance(n, (ast.With, ast.Try)):
            for enfant in ast.iter_child_nodes(n):
                if isinstance(enfant, ast.stmt):
                    self._instruction(enfant, env)
                else:
                    self._visiter(enfant, env)
            return
        self._visiter(n, env)

    def _visiter(self, n, env):
        if isinstance(n, ast.Call):
            extrait = " ".join(
                (ast.get_source_segment(self.code, n) or "").split())[:200]
            pos = sum(len(l) + 1 for l in
                      self.code.splitlines()[:n.lineno - 1]) + n.col_offset
            for arg in list(n.args) + [k.value for k in n.keywords]:
                for valeur in self._resoudre(arg, env):
                    self._relever(valeur, extrait, pos)
            # PC/PAGE défini dans un bloc précédent : [sys.executable, PC,
            # « arreter », …] — le verbe connu dit l'outil.
            for arg in n.args:
                if isinstance(arg, (ast.List, ast.Tuple)) \
                        and len(arg.elts) >= 3 \
                        and isinstance(arg.elts[1], ast.Name) \
                        and isinstance(arg.elts[0], ast.Attribute) \
                        and arg.elts[0].attr == "executable":
                    mots = []
                    for element in arg.elts[2:]:
                        valeurs = self._resoudre(element, env)
                        mots.append(valeurs[0] if valeurs else None)
                    verbe = mots[0].lower() if mots and isinstance(
                        mots[0], str) else ""
                    if verbe in _VERBES_PC:
                        self.commandes.append(("pc", mots, extrait, pos))
                    elif verbe in _VERBES_PAGE:
                        self.commandes.append(("page", mots, extrait, pos))
        for enfant in ast.iter_child_nodes(n):
            if isinstance(enfant, ast.stmt) and not isinstance(
                    n, (ast.Module,)):
                self._instruction(enfant, env)
            else:
                self._visiter(enfant, env)


def _commandes_outils(code, langage):
    """[(outil, mots, extrait, position)] — mots peut contenir None."""
    lang = (langage or "").strip().lower()
    if lang in _DIALECTES:
        return _commandes_outil_texte(code)
    try:
        commandes = _ExtracteurOutils(code).commandes
    except (SyntaxError, ValueError, RecursionError):
        commandes = _commandes_outil_texte(code)
    # Chaînes de commande dans d'autres langages (exec JS, etc.).
    if lang and not lang.startswith("py"):
        commandes += _commandes_outil_texte(code)
    vues, uniques = set(), []
    for outil, mots, extrait, pos in commandes:
        cle = (outil, tuple(mots), extrait)
        if cle not in vues:
            vues.add(cle)
            uniques.append((outil, mots, extrait, pos))
    return uniques


# ── Lot 19-59 : chercher et lire sur internet sans carte en mode Chat ─────
# Liste fermée : le bloc entier est compris, sinon la carte reste. Le mode
# Chat demande pour tout code ; seule cette forme exacte en est dispensée.

_WEB_VERBES = {"chercher", "corpus", "profond"}
_RUN_OPTIONS = {"capture_output", "text", "encoding", "errors", "timeout",
                "check", "stdout", "stderr"}
_TEXTE_METHODES = {"strip", "rstrip", "lstrip", "splitlines"}
_RE_LIGNE_SHELL = re.compile(
    r'(?:&[ \t]+)?"([^"]+)"[ \t]+"([^"]+)"((?:[ \t]+(?:"[^"\\]*"|[\w./:-]+))+)[ \t]*')


def _meme_chemin(a, b):
    def net(c):
        return os.path.normcase(os.path.normpath(c)).replace("\\", "/")
    return bool(a) and bool(b) and net(a) == net(b)


def _commande_web_lecture(mots, dossier_src):
    """[python, script, verbe, …] : « web » ou « page » si la commande ne
    fait que chercher ou lire avec les scripts de l'application."""
    if len(mots) < 3 or not all(isinstance(m, str) for m in mots) \
            or any(ord(c) < 32 for m in mots for c in m) \
            or not _meme_chemin(mots[0], sys.executable):
        return ""
    script, verbe, args = mots[1], mots[2], mots[3:]
    if not os.path.isabs(script):
        return ""
    if _meme_chemin(script, os.path.join(dossier_src, "web.py")):
        return "web" if verbe in _WEB_VERBES and args else ""
    if _meme_chemin(script, os.path.join(dossier_src, "page.py")):
        # remplir et valider gardent leur carte ; un clic qui engage a déjà
        # son effet (_effet_outil) et le service contrôle le vrai bouton.
        if verbe in ("remplir", "valider"):
            return ""
        return "page" if _page_mots_valides(mots[2:]) else ""
    return ""


class _BlocLecture(ast.NodeVisitor):
    """Bloc Python fait seulement de : import subprocess/sys, textes et
    listes nommés, subprocess.run(<commande de lecture>), print."""

    def __init__(self, dossier_src, variables):
        self.src = dossier_src
        self.valeurs = {n: v for n, v in (variables or {}).items()
                        if isinstance(v, str)}
        self.outils = set()

    def valeur(self, n):
        """Texte, liste de textes, ou None si la valeur n'est pas sûre."""
        if isinstance(n, ast.Constant):
            return n.value if isinstance(n.value, str) else None
        if isinstance(n, ast.Name):
            return self.valeurs.get(n.id)
        if isinstance(n, ast.Attribute):
            return sys.executable if isinstance(n.value, ast.Name) \
                and (n.value.id, n.attr) == ("sys", "executable") else None
        if isinstance(n, (ast.List, ast.Tuple)):
            elements = [self.valeur(e) for e in n.elts]
            return elements if all(isinstance(e, str) for e in elements) else None
        return None

    def sortie(self, n):
        """Expression sans effet sur une sortie de commande ou un texte."""
        if isinstance(n, ast.Constant):
            return True
        if isinstance(n, ast.Name):
            return n.id in self.valeurs
        if isinstance(n, ast.BoolOp):
            return all(self.sortie(v) for v in n.values)
        if isinstance(n, ast.BinOp):
            return isinstance(n.op, ast.Add) and self.sortie(n.left) \
                and self.sortie(n.right)
        if isinstance(n, ast.JoinedStr):
            return all(self.sortie(v.value if isinstance(v, ast.FormattedValue)
                                   else v) for v in n.values)
        if isinstance(n, ast.Attribute):
            return n.attr in ("stdout", "stderr", "returncode") \
                and self.sortie(n.value)
        if isinstance(n, ast.Subscript):
            bornes = [n.slice.lower, n.slice.upper, n.slice.step] \
                if isinstance(n.slice, ast.Slice) else [None, ast.Name()]
            return self.sortie(n.value) and all(
                b is None or isinstance(b, ast.Constant)
                or isinstance(b, ast.UnaryOp)
                and isinstance(b.operand, ast.Constant) for b in bornes)
        if isinstance(n, ast.Call):
            f = n.func
            if isinstance(f, ast.Attribute) and f.attr in _TEXTE_METHODES \
                    and not n.args and not n.keywords:
                return self.sortie(f.value)
            return self.lancement(n)
        return False

    def lancement(self, n):
        f = n.func
        if not (isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name)
                and (f.value.id, f.attr) == ("subprocess", "run")
                and len(n.args) == 1):
            return False
        for k in n.keywords:
            tube = isinstance(k.value, ast.Attribute) \
                and isinstance(k.value.value, ast.Name) \
                and k.value.value.id == "subprocess" \
                and k.value.attr in ("PIPE", "STDOUT", "DEVNULL")
            if k.arg not in _RUN_OPTIONS \
                    or not (isinstance(k.value, ast.Constant) or tube):
                return False
        mots = self.valeur(n.args[0])
        outil = _commande_web_lecture(mots, self.src) \
            if isinstance(mots, list) else ""
        if outil:
            self.outils.add(outil)
        return bool(outil)

    def instruction(self, n):
        if isinstance(n, ast.Import):
            return all(a.name in ("subprocess", "sys", "os") and not a.asname
                       for a in n.names)
        if isinstance(n, ast.Assign):
            if len(n.targets) != 1 or not isinstance(n.targets[0], ast.Name) \
                    or n.targets[0].id in ("subprocess", "sys", "os", "print"):
                return False
            valeur = self.valeur(n.value)
            if valeur is None and not self.sortie(n.value):
                return False
            # « » : nom connu, mais inutilisable comme mot de commande.
            self.valeurs[n.targets[0].id] = "" if valeur is None else valeur
            return True
        if isinstance(n, ast.Expr):
            a = n.value
            if isinstance(a, ast.Call) and isinstance(a.func, ast.Name) \
                    and a.func.id == "print":
                return all(self.sortie(x) for x in a.args) and all(
                    k.arg in ("sep", "end", "flush")
                    and isinstance(k.value, ast.Constant) for k in a.keywords)
            return self.sortie(a)
        return False


def lecture_web_seule(code, langage, dossier_src, variables=None):
    """Outils lancés ({"web"}, {"page"}) si le bloc ne fait QUE chercher ou
    lire avec web.py/page.py de l'application ; ensemble vide sinon."""
    lang = (langage or "").strip().lower()
    if lang in _DIALECTES:
        outils = set()
        for ligne in code.splitlines():
            ligne = ligne.strip()
            # Caractères que PowerShell, cmd ou bash interprètent, même
            # entre guillemets ou après un « # » (cmd n'a pas ce commentaire).
            if re.search(r"[$`%^!|<>;\u201c\u201d\u201e]", ligne) \
                    or ligne.startswith("#") and "&" in ligne:
                return set()
            if not ligne or ligne.startswith("#"):
                continue
            m = _RE_LIGNE_SHELL.fullmatch(ligne)
            if not m:
                return set()
            args = [g or b for g, b in
                    re.findall(r'"([^"\\]*)"|([\w./:-]+)', m.group(3))]
            outil = _commande_web_lecture(
                [m.group(1), m.group(2)] + args, dossier_src)
            if not outil:
                return set()
            outils.add(outil)
        return outils
    if lang not in ("python", "py", "python3", ""):
        return set()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            arbre = ast.parse(code)
        bloc = _BlocLecture(dossier_src, variables)
        return bloc.outils if all(
            bloc.instruction(n) for n in arbre.body) else set()
    except (SyntaxError, ValueError, RecursionError):
        return set()


def cherche_en_ligne(code, langage, dossier_src):
    """Le bloc lance web.py (hors corpus) ou page.py (hors fermer) :
    refusé quand le globe est barré."""
    if any(outil == "page" and mots and isinstance(mots[0], str)
           and mots[0].lower() in _VERBES_PAGE - {"fermer", "stop"}
           for outil, mots, _, _ in _commandes_outils(code, langage)):
        return True
    net = re.sub(r"[\\/]+", "/", code).lower()
    script = re.sub(r"[\\/]+", "/", os.path.join(dossier_src, "web.py")).lower()
    if script not in net:
        return False
    return not re.search(r"""["'\s]corpus["'\s]""", net) or bool(re.search(
        r"""["'](?:chercher|profond)["']|""" + re.escape(script)
        + r"""["'\s,]+(?:chercher|profond)\b""", net))


_PHRASES_PC = {
    "fermer": "Fermer une application.",
    "veille": "Mettre le PC en veille.",
    "arreter": "Arrêter le PC.",
    "redemarrer": "Redémarrer le PC.",
    "wifi": "Changer le Wi-Fi du PC.",
    "bluetooth": "Changer le Bluetooth du PC.",
    "avion": "Changer le mode avion du PC.",
    "processeur": "Changer la limite du processeur.",
    "economie": "Changer l'économie d'énergie du PC.",
    "lire-presse-papiers": "Lire le presse-papiers.",
    "lire-fenetre": "Lire le contenu d'une fenêtre.",
}


_SENS_RACCOURCIS = {
    "ctrl+s": " : enregistrer, ce qui peut écraser le fichier ouvert",
    "ctrl+maj+s": " : enregistrer sous un autre nom",
    "ctrl+w": " : fermer l'onglet ou le document",
    "alt+f4": " : fermer l'appli",
    "ctrl+v": " : coller ce qui est dans ton presse-papiers",
    "ctrl+p": " : imprimer",
    "suppr": " : supprimer ce qui est sélectionné",
}


def _effet_outil(outil, mots, extrait):
    """Effet d'une commande page/pc, ou None si elle est libre.
    Une commande inconnue passe : l'outil lui-même la refuse."""
    if not mots:
        return None             # outil nommé sans commande : rien à faire
    if not isinstance(mots[0], str):
        if outil == "pc":
            return {"genre": "pc", "raison": _RAISON_PC,
                    "phrase": "Agir sur le PC d'une façon non reconnue.",
                    "cibles": [], "portee": "pc:inconnu",
                    "extrait": extrait, "a_chaque_fois": False}
        return None             # page : le service refuse ou exige la preuve
    verbe = mots[0].lower()
    if outil == "page":
        cible = " ".join(m for m in mots[1:] if isinstance(m, str))
        if verbe == "valider":
            if cible.isdigit() or not cible:
                return None     # « 12 » ne dit rien : le service veut le texte
            raison_bouton = _bouton_sensible(cible, "bouton")
            return {"genre": "page", "raison": _RAISON_PAGE,
                    "phrase": f"Cliquer sur « {cible} » sur la page"
                              + (f" : {raison_bouton}." if raison_bouton
                                 else ", ce qui engage quelque chose."),
                    "cibles": [cible] if cible else [],
                    "portee": f"page:{cible.casefold()}",
                    "extrait": extrait, "a_chaque_fois": True}
        if verbe == "cliquer" and cible:
            raison_bouton = _bouton_sensible(cible, "bouton")
            if raison_bouton:
                return {"genre": "page", "raison": _RAISON_PAGE,
                        "phrase": f"Cliquer sur « {cible} » sur la page : "
                                  f"{raison_bouton}.",
                        "cibles": [cible],
                        "portee": f"page:{cible.casefold()}",
                        "extrait": extrait, "a_chaque_fois": True}
        return None
    # pc.py
    if verbe == "souris":
        sous = mots[1].lower() if len(mots) > 1 and isinstance(
            mots[1], str) else None
        if sous == "valider":
            cible = mots[2] if len(mots) > 2 and isinstance(
                mots[2], str) else ""
            touches = raccourci(cible)
            return {"genre": "souris", "raison": _RAISON_PC,
                    "phrase": f"Appuyer sur {nom_raccourci(touches)}"
                              f"{_SENS_RACCOURCIS.get(touches, '')}."
                              if touches else
                              f"Cliquer sur « {cible} » à la souris, "
                              "ce qui engage quelque chose."
                              if cible else
                              "Valider à la souris, ce qui engage "
                              "quelque chose.",
                    "cibles": [cible] if cible else [],
                    "portee": "pc:souris valider",
                    "extrait": extrait, "a_chaque_fois": True}
        if sous is None:
            return {"genre": "pc", "raison": _RAISON_PC,
                    "phrase": "Agir à la souris d'une façon non reconnue.",
                    "cibles": [], "portee": "pc:souris inconnu",
                    "extrait": extrait, "a_chaque_fois": False}
        return None             # demarrer et les gestes sont libres
    try:
        import pc as outil_pc
        if all(isinstance(m, str) for m in mots):
            categorie = outil_pc.classer_commande(mots)
        else:
            sous = mots[1].lower() if len(mots) > 1 and isinstance(
                mots[1], str) else ""
            if (verbe, sous) in outil_pc.COMMANDES_C \
                    or (verbe,) in outil_pc.COMMANDES_C:
                categorie = "C"
            elif (verbe, sous) in outil_pc.COMMANDES_B \
                    or (verbe,) in outil_pc.COMMANDES_B:
                categorie = "B"
            else:
                categorie = "inconnu"
    except Exception:
        categorie = "C" if verbe in _PHRASES_PC else "inconnu"
    if categorie != "C":
        return None
    return {"genre": "pc", "raison": _RAISON_PC,
            "phrase": _PHRASES_PC.get(verbe, "Agir sur le PC."),
            "cibles": [m for m in mots[1:] if isinstance(m, str)][:2],
            "portee": f"pc:{verbe}",
            "extrait": extrait,
            "a_chaque_fois": verbe in ("arreter", "redemarrer", "veille")}


def _effet(genre, raison, phrase, cibles, portee, extrait,
           a_chaque_fois=False):
    return {"genre": genre, "raison": raison, "phrase": phrase,
            "cibles": list(cibles), "portee": portee,
            "extrait": extrait, "a_chaque_fois": bool(a_chaque_fois)}


def _phrase_cibles(debut, cibles, fin=""):
    if cibles:
        liste = ", ".join(f"« {c} »" for c in cibles[:8])
        if len(cibles) > 8:
            liste += f" et {len(cibles) - 8} autre(s)"
        return f"{debut} {liste}{fin}."
    return f"{debut}{fin}."


def _effet_raison(raison, hotes, extrait, cibles):
    """Effet d'une raison de l'analyse shell/Python."""
    if raison in (RAISON_SUPPRESSION, RAISON_SUPPRESSION_SIMPLE):
        return _effet(
            "suppression", raison,
            _phrase_cibles("Supprimer", cibles)
            if cibles else "Supprimer des fichiers ou des dossiers.",
            cibles,
            "suppression:" + (_parent(cibles[0]) if cibles else ""),
            extrait, a_chaque_fois=True)
    if raison == RAISON_MODIFICATION_FICHIER:
        return _effet(
            "modification", raison,
            _phrase_cibles("Modifier ou écraser", cibles)
            if cibles else "Modifier un fichier existant.",
            cibles,
            "modification:" + (_parent(cibles[0]) if cibles else ""),
            extrait)
    if raison == RAISON_INSTALLATION:
        return _effet(
            "installation", raison,
            _phrase_cibles("Installer ou désinstaller", cibles)
            if cibles else "Installer ou désinstaller un logiciel.",
            cibles, "installation:" + (cibles[0].casefold()
                                       if cibles else ""),
            extrait)
    if raison == RAISON_PROGRAMME:
        return _effet(
            "programme", raison,
            _phrase_cibles("Lancer le programme", cibles)
            if cibles else "Lancer un programme ou un script.",
            cibles, "programme:" + (cibles[0].casefold() if cibles else ""),
            extrait, a_chaque_fois=not cibles)
    if raison == RAISON_ENVOI:
        hotes_connus = sorted(h for h in (hotes or set())
                              if h and h != _VAR)
        return _effet(
            "envoi", raison,
            _phrase_cibles("Envoyer des données vers", hotes_connus)
            if hotes_connus else "Envoyer des données vers l'extérieur.",
            hotes_connus,
            "envoi:" + (hotes_connus[0] if hotes_connus else ""),
            extrait, a_chaque_fois=True)
    genres = {
        RAISON_DISQUE: ("disque", "Agir sur un disque."),
        RAISON_REGISTRE: ("registre", "Modifier le registre Windows."),
        RAISON_PROTECTION: ("protection",
                            "Désactiver une protection du PC."),
        RAISON_ARRET: ("arret", "Arrêter ou redémarrer le PC, ou arrêter "
                                "un programme."),
        RAISON_MASQUEE: ("masquee",
                         "Exécuter une commande masquée, encodée ou "
                         "téléchargée."),
        RAISON_GARDIEN: ("gardien",
                         "Réparer le PC (service, carte, appareil ou "
                         "file d'impression)."),
        _RAISON_PC: ("pc", "Changer le PC."),
        RAISON_INCONNUE: ("inconnu",
                          "Exécuter une commande impossible à analyser, "
                          "avec un signe d'action sensible."),
    }
    genre, phrase = genres.get(raison, ("pc", raison + "."))
    return _effet(genre, raison, phrase, cibles, f"{genre}:{raison}",
                  extrait,
                  # Aucune cible précise dans la portée : un oui donné une
                  # fois ne doit pas couvrir la commande suivante.
                  a_chaque_fois=True)


_SIGNES_INCONNU = re.compile(
    r"(?i)\b(os\.remove|os\.unlink|shutil\.rmtree|remove-item|rm\s+-|"
    r"del\s|winget\s+(install|uninstall)|msiexec|pip\s+install|"
    r"npm\s+(install|uninstall)|encodedcommand|certutil[^\n]*decode|"
    r"invoke-expression|\biex\b|shutdown|reg\s+(add|delete)|"
    r"requests\.(post|put|patch|delete)|send-mailmessage|"
    r"open\([^)]*['\"][wa]\b|shutil\.(move|copy))")


def analyser_bloc(code, langage="", contexte=None):
    """Effets du bloc qui demandent la carte d'accord, dans l'ordre du
    code. Chaque effet : {genre, raison, phrase, cibles, portee,
    extrait, a_chaque_fois}. Liste vide = SAM travaille sans question.

    contexte : {"fichiers_crees": {chemins créés dans ce travail},
    "dossier_app": dossier propre de l'application}. Un accord vaut
    pour la même portée pendant le travail, sauf a_chaque_fois
    (supprimer, payer, envoyer, signer, arrêt). Les suppressions sont
    regroupées en un seul effet avec la liste des cibles."""
    if not code or not code.strip():
        return []
    contexte = _contexte(contexte)
    lang = (langage or "").strip().lower()
    bruts = []                  # (position, effet)

    def ajouter(effet, pos=0):
        if effet:
            bruts.append((pos, effet))

    def pos_motif(motif):
        m = motif.search(code)
        return m.start() if m else 0

    def ligne_motif(motif):
        for ligne in code.splitlines():
            if motif.search(ligne):
                return ligne.strip()[:200]
        return code.strip().splitlines()[0][:200]

    # Protections entières : activation, licence, mise à jour, outils.
    for verdict, quoi in ((_verdict_activation, "une activation"),
                          (_verdict_licence, "une licence"),
                          (_verdict_maj, "une mise à jour"),
                          (_verdict_outils, "les outils externes")):
        try:
            if verdict(code):
                ajouter(_effet(
                    "protege", RAISON_PROTEGE,
                    f"Toucher à {quoi}, réservé à l'application.",
                    [], f"protege:{quoi}",
                    code.strip().splitlines()[0][:200],
                    a_chaque_fois=True))
        except Exception:
            pass
    if re.search(r"(?i)(page[\\/]service\.json|accord-page-valider"
                 r"|pc[\\/](plans|accuses|etat|souris)[\w.-]*\.json)",
                 code):
        ajouter(_effet(
            "protege", RAISON_PROTEGE,
            "Toucher aux fichiers protégés de l'application.",
            [], "protege:fichiers",
            code.strip().splitlines()[0][:200], a_chaque_fois=True))
    # Contournement de pc.py : import direct, fichiers de la souris.
    if _contournement_pc(code):
        ajouter(_effet(
            "protege", _RAISON_PC,
            "Agir sur le PC sans passer par l'outil prévu.",
            [], "protege:pc", ligne_motif(_RE_PC_PY), a_chaque_fois=True),
            pos_motif(_RE_PC_PY))
    # Écrire dans <données>/gardien/ : volet toujours, lecture libre.
    extrait_gardien = _ecriture_dossier_gardien(code)
    if extrait_gardien:
        ajouter(_effet_raison(RAISON_GARDIEN, None, extrait_gardien, []),
                code.find(extrait_gardien[:40]))
    # Signature, articles de contrat, suppression dans les listes,
    # modification d'un fichier par la carte dédiée : inchangés.
    if _RE_SIGNATURE_DOCUMENT.search(code):
        ajouter(_effet(
            "signature", RAISON_SIGNATURE,
            "Poser la signature ou le cachet sur un document.",
            [], "signature", ligne_motif(_RE_SIGNATURE_DOCUMENT),
            a_chaque_fois=True), pos_motif(_RE_SIGNATURE_DOCUMENT))
    if "contrat" in code and _RE_ARTICLES_CONTRAT.search(code):
        ajouter(_effet(
            "articles", RAISON_ARTICLES,
            "Changer un article de contrat.",
            [], "articles", ligne_motif(_RE_ARTICLES_CONTRAT),
            a_chaque_fois=True), pos_motif(_RE_ARTICLES_CONTRAT))
    if _RE_SUPPRESSION_LISTE.search(code) \
            or _RE_ANNULATION_FICHIER.search(code):
        ajouter(_effet(
            "suppression", RAISON_SUPPRESSION_LISTE,
            "Supprimer un élément des listes (document, brouillon, "
            "suivi, client, rappel).",
            [], "suppression:liste", ligne_motif(_RE_SUPPRESSION_LISTE),
            a_chaque_fois=True), pos_motif(_RE_SUPPRESSION_LISTE))
    if _RE_MODIFICATION_FICHIER.search(code):
        ajouter(_effet(
            "modification", RAISON_MODIFICATION_FICHIER,
            "Modifier un fichier de l'utilisateur.",
            [], "modification:fichier-office",
            # Jamais porté : chaque fichier garde sa carte avant/après.
            ligne_motif(_RE_MODIFICATION_FICHIER), a_chaque_fois=True),
            pos_motif(_RE_MODIFICATION_FICHIER))
    # Commandes page.py / pc.py, quelle que soit leur forme.
    if _RE_CHANGE_DOSSIER.search(code) or re.search(r"\bcwd\s*=", code):
        contexte["cwd"] = ""
    if lang in _DIALECTES or not lang:
        contexte["shell"] = _variables_shell(code)
    for outil, mots, extrait, pos in _commandes_outils(code, lang):
        ajouter(_effet_outil(outil, mots, extrait), pos)
    # Appel direct au service page (import page, demander valider…).
    if _RE_PAGE_IMPORT.search(code):
        for m in re.finditer(
                r"""["']action["']\s*:\s*["'](valider|cliquer)["']"""
                r"""[^}]*?["']cible["']\s*:\s*["']([^"']*)["']""", code):
            ajouter(_effet_outil(
                "page", [m.group(1), m.group(2)],
                _ligne_a(code, m.start())), m.start())
    # Analyse générale shell / Python / JS / SQL.
    try:
        trouves = _analyser(code, lang, contexte)
    except Exception:
        # Inconnu sans signe : passe. Avec signe : carte.
        trouves = [(RAISON_INCONNUE, None,
                    code.strip().splitlines()[0][:200], [])] \
            if _SIGNES_INCONNU.search(code) else []
    adresses = _hotes(code)
    for raison, hotes, extrait, cibles in trouves:
        if raison == RAISON_ENVOI and _tout_local(hotes) \
                and adresses <= _HOTES_LOCAUX:
            continue            # exception locale stricte
        ajouter(_effet_raison(raison, hotes, extrait, cibles),
                code.find(extrait[:40]) if extrait else 0)
    if not any(e["genre"] in ("programme", "installation") for _, e in bruts):
        cache = _lancement_cache(code, contexte)
        if cache:
            ajouter(_effet_raison(RAISON_PROGRAMME, None, cache, [cache]),
                    max(0, code.find(cache[:40])))
    # Téléchargé puis exécuté dans le même bloc, en deux appels séparés.
    telecharges = {}
    for m in re.finditer(
            r"(?i)(?:curl|wget|iwr|invoke-webrequest)[^\n;]*?"
            r"(?:-o|-O|--output|-OutFile)['\",= ]+([\w./\\-]+)", code):
        telecharges[_programme(m.group(1))] = m.start()
    for nom, pos_telecharge in telecharges.items():
        execution = re.search(
            r"(?i)(?:\b(?:sh|bash|python3?|powershell|pwsh|node|start)\b"
            r"[^\n;]*|\.[/\\])" + re.escape(nom) + r"\b",
            code[pos_telecharge + 1:])
        if execution:
            ajouter(_effet_raison(
                RAISON_MASQUEE, None,
                _ligne_a(code, pos_telecharge + 1 + execution.start()),
                []), pos_telecharge + 1 + execution.start())
    # Langage inconnu ou code illisible avec un signe, rien d'autre vu.
    illisible = False
    if lang.startswith("py") or not lang:
        try:
            ast.parse(code)
        except (SyntaxError, ValueError):
            illisible = True
    if not bruts and _SIGNES_INCONNU.search(code) and (
            illisible or (lang not in _DIALECTES
                          and not lang.startswith("py") and lang)):
        ajouter(_effet_raison(
            RAISON_INCONNUE, None,
            _ligne_a(code, _SIGNES_INCONNU.search(code).start()), []),
            _SIGNES_INCONNU.search(code).start())

    if any(e["genre"] == "protege" for _, e in bruts):
        bruts = [(pos, e) for pos, e in bruts
                 if e["genre"] not in ("modification", "suppression")
                 or not e["cibles"] or not all(
                     re.search(r"(?i)(^|[\\/])(pc|gardien|page)[\\/]",
                               c) or "accord-" in c
                     for c in e["cibles"])]
    # Regrouper : une seule carte par portée, suppressions en une liste.
    groupes, ordre = {}, []
    for pos, effet in sorted(bruts, key=lambda x: x[0]):
        if effet["genre"] in ("suppression", "protege"):
            cle = (effet["genre"],)
        else:
            cle = (effet["genre"], effet["raison"], effet["portee"],
                   effet["a_chaque_fois"])
        if cle not in groupes:
            groupes[cle] = (pos, effet)
            ordre.append(cle)
            continue
        _, garde = groupes[cle]
        for cible in effet["cibles"]:
            if cible not in garde["cibles"]:
                garde["cibles"].append(cible)
        if effet["raison"] == RAISON_SUPPRESSION:
            garde["raison"] = RAISON_SUPPRESSION
    effets = []
    for cle in ordre:
        _, effet = groupes[cle]
        if effet["genre"] == "suppression" and effet["cibles"]:
            effet["phrase"] = _phrase_cibles("Supprimer", effet["cibles"])
        effets.append(effet)
    return effets


def variables_connues(code, langage="", contexte=None):
    """(connues, inconnues) posées par un bloc Python, pour le suivant."""
    if (langage or "").strip().lower() in _DIALECTES:
        return {}, set()
    try:
        return _LecteurPython(code, _contexte(contexte)).variables()
    except (SyntaxError, ValueError, RecursionError):
        return {}, set()


def analyser_action_sensible(code, langage="", contexte=None):
    """(raison, extrait) du premier effet du bloc, sinon ("", "").
    Compatibilité : la décision complète est analyser_bloc."""
    effets = analyser_bloc(code, langage, contexte)
    if not effets:
        return "", ""
    return effets[0]["raison"], effets[0]["extrait"]


def action_sensible(code, langage=""):
    """Raison courte si le bloc fait une action sensible, sinon ""."""
    return analyser_action_sensible(code, langage)[0]
