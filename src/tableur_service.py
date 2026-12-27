"""Lot 18-2 B : service du volet Tableur (CLI JSON stdin/stdout).

Même convention que documents.py : une commande en argument, un objet
JSON sur l'entrée standard, un objet JSON sur la sortie standard ;
en cas d'échec {"erreur": "message en français"} et code de retour 1.
Dossier de données : MAREXGEN_APP, sinon MAREXGEN_DATA, sinon ./data
(comme documents.py). Classeurs dans documents/tableurs/<année>/,
brouillons dans documents/tableurs/brouillons/. Écriture atomique
(temporaire du même dossier, fsync, remplacement). Aucune dépendance
nouvelle : tableur_xlsx.py pour le .xlsx, pdf.py pour le PDF.

── Contrat JSON du classeur ────────────────────────────────────────────────
{"feuilles": [
   {"nom": "Feuille 1",
    "cellules": {"A1": {"v": valeur,
                        "f": "SOMME(A2:A9)",        (voir formules)
                        "f_excel": "SUM(A2:A9)",    (voir formules)
                        "erreur": "#DIV/0!",        (cellule en erreur)
                        "style": {"fmt": "montant" | "nombre" |
                                         "pourcentage" | "date" | "texte",
                                  "format": idem (alias accepté et rendu),
                                  "gras": true, "italique": true,
                                  "couleur": "RRGGBB", "fond": "RRGGBB",
                                  "bordure": true,
                                  "alignement": "gauche" | "centre" |
                                                "droite",
                                  "retour": true,
                                  "retourLigne": true (alias)}},
    "largeurs": {"A": 24, "1": 173},
    "hauteurs": {"1": 30},
    "figerLigne": true, "figerColonne": false,
    "fusions": ["A1:B1"],
    "filtre": true}],
 "feuilleActive": 0}

Valeurs "v" : nombre, texte, booléen ou null. Une date porte
style.fmt = "date" et "v" en numéro de série Excel (46392 =
2027-01-05, comme le moteur du frontend) ; en entrée, un texte ISO
("2027-01-05") est aussi accepté et converti. Une cellule en erreur
porte "v" = le code ("#DIV/0!") ET "erreur" = le même code. Une
cellule vide mais stylée porte "v": null + "style".
Largeurs : en sortie, les deux écritures sont rendues — lettre =
unités Excel ("A": 24), numéro de colonne = pixels écran ("1": 173,
conversion Calibri 11 : px ≈ unités × 7 + 5). En entrée, si des clés
numériques (pixels) sont présentes elles gagnent, sinon les lettres
(unités Excel) sont prises telles quelles. Hauteurs en points Excel.

── Formules : français à l'écran, Excel dans le fichier ───────────────────
Choix du lot : la conversion vit ICI, côté Python. En entrée
(enregistrer, exporter-pdf, csv-ecrire, brouillon-ecrire) :
  - "f"       : formule française SANS « = », séparateur « ; »,
                noms français (SOMME, SI, RECHERCHEV…), décimales à
                virgule — c'est ce que le frontend affiche et calcule ;
  - "f_excel" : formule Excel sans « = », séparateur « , », noms
                anglais. Si les deux sont présents, "f_excel" gagne
                (repris tel quel, pour un aller-retour sans perte).
En sortie (ouvrir, csv-lire, brouillon-lire), chaque cellule à formule
porte LES DEUX : "f" (français, pour l'écran) et "f_excel" (anglais,
tel que lu dans le fichier). Fonctions traduites : la liste du brief
18-2 B (SOMME… NB.JOURS.OUVRES) plus quelques usuelles ; un nom inconnu
passe tel quel. Constantes VRAI/FAUX ⇄ TRUE/FALSE, erreurs
#VALEUR! ⇄ #VALUE!, #NOM? ⇄ #NAME?, #NOMBRE! ⇄ #NUM!, #NUL! ⇄ #NULL!
(#DIV/0!, #N/A, #REF! inchangées). Les textes entre guillemets et les
noms de feuilles entre apostrophes ne sont jamais touchés. Dans le
fichier, les fonctions récentes portent le préfixe _xlfn. imposé par
Excel (SI.CONDITIONS → _xlfn.IFS, RECHERCHEX → _xlfn.XLOOKUP,
CONCAT → _xlfn.CONCAT…) ; il est retiré à la lecture. Limite connue :
les constantes matricielles {1;2} ne sont pas converties.

── Commandes ───────────────────────────────────────────────────────────────
liste            {} ou {"annee": 2027}
                 → {"fichiers": [{"nom", "chemin" (relatif aux données),
                     "annee", "taille", "modifie"}], "brouillons":
                     [{"id", "nom", "modifie", "taille"}]}
ouvrir           {"chemin": "documents/tableurs/2027/Budget.xlsx"}
                 ou chemin absolu (fichier du PC : travaillé sur une
                 copie, l'original n'est jamais modifié)
                 → {"classeur", "avertissements": […éléments non
                     gardés…], "copie": bool, "nom", "chemin"}
                 .xlsx et .csv acceptés. Un chemin relatif doit rester
                 sous le dossier de données.
enregistrer      {"classeur", "nom": "Budget" ou "Budget.xlsx",
                  "annee" (défaut : année en cours), "ecraser": bool}
                 → {"nom", "chemin" (relatif), "chemin_absolu"}
                 Fichier existant sans "ecraser": true →
                 {"erreur": "… existe déjà …", "existe": true}.
exporter-pdf     {"classeur", "nom", "annee", "ecraser"} → idem, .pdf
                 (pdf.py, même moteur que les documents).
brouillon-ecrire {"classeur", "id" (optionnel), "nom" (optionnel)}
                 → {"id", "modifie"}
brouillon-lire   {"id"} → {"id", "nom", "modifie", "classeur",
                 "avertissements"} ; brouillon abîmé : mis de côté en
                 <id>.abime-<horodatage>.json (jamais effacé),
                 "classeur": null et avertissement explicite.
brouillon-supprimer {"id"} → {"supprime": bool}
csv-lire         {"chemin": …} (mêmes règles qu'ouvrir)
                 → {"classeur", "avertissements", "copie", "nom",
                    "separateur", "encodage"}
                 Séparateur (; , tabulation |) et accents (utf-8-sig,
                 utf-8, cp1252) détectés. Un texte commençant par
                 = + - @ reste du texte, jamais une formule.
csv-ecrire       {"classeur", "nom", "annee", "ecraser",
                  "separateur": ";" (défaut), "feuille": 0}
                 → {"nom", "chemin", "chemin_absolu"}
                 utf-8 avec BOM (accents corrects dans Excel) ; un
                 texte commençant par = + - @ est protégé par une
                 apostrophe, retirée à la relecture.
"""

import argparse
import csv
import datetime
import hashlib
import html
import io
import json
import os
import re
import sys
import tempfile
import time
import uuid

RACINE = os.path.dirname(os.path.abspath(__file__))
if RACINE not in sys.path:
    sys.path.insert(0, RACINE)
import tableur_xlsx  # noqa: E402

STDIN_MAX = 32 * 1024 * 1024       # un classeur JSON peut être gros
FEUILLES_MAX = 50
CELLULES_MAX = 500_000


class Erreur(Exception):
    """Erreur courte en français (jamais de traceback vers l'écran).
    `extra` : champs ajoutés à l'objet d'erreur (ex. existe: true)."""

    def __init__(self, message, extra=None):
        super().__init__(message)
        self.extra = extra or {}


# ── dossiers de données (même convention que documents.py) ─────────────────
def dossier_donnees():
    base = os.environ.get("MAREXGEN_APP", "").strip() \
        or os.environ.get("MAREXGEN_DATA", "").strip() or "data"
    return os.path.abspath(base)


def dossier_tableurs():
    return os.path.join(dossier_donnees(), "documents", "tableurs")


def _remplacer(source, cible):
    """os.replace avec reprise (Windows : cible lue par un autre)."""
    for essai in range(20):
        try:
            os.replace(source, cible)
            return
        except PermissionError:
            if essai == 19:
                raise
            time.sleep(0.05)


def _ecrire_atomique(chemin, donnees):
    dossier = os.path.dirname(chemin) or "."
    os.makedirs(dossier, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".marexgen-tableur-", dir=dossier)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(donnees)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        _remplacer(tmp, chemin)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


# ── formules français ⇄ Excel ───────────────────────────────────────────────
# Liste du brief 18-2 B + usuelles. Valeur : (nom Excel, préfixe _xlfn.
# imposé par Excel dans le fichier pour les fonctions récentes).
FONCTIONS_FR = {
    "SOMME": ("SUM", False), "MOYENNE": ("AVERAGE", False),
    "MIN": ("MIN", False), "MAX": ("MAX", False),
    "NB": ("COUNT", False), "NBVAL": ("COUNTA", False),
    "ARRONDI": ("ROUND", False), "ARRONDI.SUP": ("ROUNDUP", False),
    "ARRONDI.INF": ("ROUNDDOWN", False), "ENT": ("INT", False),
    "ABS": ("ABS", False), "MOD": ("MOD", False),
    "SI": ("IF", False), "SI.CONDITIONS": ("IFS", True),
    "ET": ("AND", False), "OU": ("OR", False), "NON": ("NOT", False),
    "SIERREUR": ("IFERROR", False), "ESTVIDE": ("ISBLANK", False),
    "SOMME.SI": ("SUMIF", False), "SOMME.SI.ENS": ("SUMIFS", False),
    "NB.SI": ("COUNTIF", False), "NB.SI.ENS": ("COUNTIFS", False),
    "SOMMEPROD": ("SUMPRODUCT", False),
    "RECHERCHEV": ("VLOOKUP", False), "RECHERCHEX": ("XLOOKUP", True),
    "INDEX": ("INDEX", False), "EQUIV": ("MATCH", False),
    "CONCAT": ("CONCAT", True), "GAUCHE": ("LEFT", False),
    "DROITE": ("RIGHT", False), "STXT": ("MID", False),
    "NBCAR": ("LEN", False), "MAJUSCULE": ("UPPER", False),
    "MINUSCULE": ("LOWER", False), "SUPPRESPACE": ("TRIM", False),
    "TEXTE": ("TEXT", False), "AUJOURDHUI": ("TODAY", False),
    "DATE": ("DATE", False), "ANNEE": ("YEAR", False),
    "MOIS": ("MONTH", False), "JOUR": ("DAY", False),
    "JOURS": ("DAYS", False), "NB.JOURS.OUVRES": ("NETWORKDAYS", False),
    # Usuelles hors brief (traduction sans risque).
    "NB.VIDE": ("COUNTBLANK", False), "ESTERREUR": ("ISERROR", False),
    "ESTNA": ("ISNA", False), "SI.NON.DISP": ("IFNA", True),
    "RECHERCHEH": ("HLOOKUP", False), "PUISSANCE": ("POWER", False),
    "RACINE": ("SQRT", False), "MAINTENANT": ("NOW", False),
    "HEURE": ("HOUR", False), "MINUTE": ("MINUTE", False),
    "SECONDE": ("SECOND", False),
    "CONCATENER": ("CONCATENATE", False), "CHERCHE": ("SEARCH", False),
    "TROUVE": ("FIND", False), "REMPLACER": ("REPLACE", False),
    "SUBSTITUE": ("SUBSTITUTE", False),
    "MOYENNE.SI": ("AVERAGEIF", False),
    "MAX.SI.ENS": ("MAXIFS", True), "MIN.SI.ENS": ("MINIFS", True),
    "TEXTEJOIN": ("TEXTJOIN", True), "TRANSPOSE": ("TRANSPOSE", False),
    "PI": ("PI", False), "VRAI": ("TRUE", False), "FAUX": ("FALSE", False),
}
FONCTIONS_EN = {en: (fr, xlfn) for fr, (en, xlfn) in FONCTIONS_FR.items()}
ERREURS_FR_EN = {"#VALEUR!": "#VALUE!", "#NOM?": "#NAME?",
                 "#NOMBRE!": "#NUM!", "#NUL!": "#NULL!"}
ERREURS_EN_FR = {v: k for k, v in ERREURS_FR_EN.items()}
ERREURS_EXCEL = {"#DIV/0!", "#N/A", "#REF!", *ERREURS_EN_FR}

# Jetons d'une formule : texte entre guillemets, feuille entre
# apostrophes, erreur, nombre, nom (fonction/référence), le reste.
_RE_JETON = re.compile(r"""
    "(?:[^"]|"")*"                      # texte littéral
  | '(?:[^']|'')*'                      # nom de feuille cité
  | \#[A-ZÀ-Þ/?.]+!?                    # code d'erreur
  | \d+(?:[.,]\d+)?(?:[eE][+-]?\d+)?    # nombre
  | [A-Za-zÀ-ÿ_][A-Za-zÀ-ÿ0-9_.]*       # nom / référence
  | .                                   # un caractère
""", re.VERBOSE)


def _convertir_formule(formule, vers_excel):
    """Traduit noms de fonctions, séparateur et décimales. Les textes
    littéraux et noms de feuilles cités ne sont jamais touchés."""
    jetons = _RE_JETON.findall(str(formule or ""))
    sortie = []
    for i, jeton in enumerate(jetons):
        suivant = jetons[i + 1] if i + 1 < len(jetons) else ""
        if jeton.startswith(('"', "'")):
            sortie.append(jeton)
        elif jeton.startswith("#"):
            table = ERREURS_FR_EN if vers_excel else ERREURS_EN_FR
            sortie.append(table.get(jeton.upper(), jeton))
        elif re.fullmatch(r"\d+(?:[.,]\d+)?(?:[eE][+-]?\d+)?", jeton):
            if vers_excel:
                sortie.append(jeton.replace(",", "."))
            else:
                sortie.append(jeton.replace(".", ","))
        elif re.fullmatch(r"[A-Za-zÀ-ÿ_][A-Za-zÀ-ÿ0-9_.]*", jeton):
            nom = jeton.upper()
            if vers_excel:
                # _xlfn. déjà présent : repris tel quel.
                if nom.startswith(("_XLFN.", "_XLWS.")):
                    sortie.append(jeton)
                elif nom in FONCTIONS_FR and (suivant == "("
                                              or nom in ("VRAI", "FAUX")):
                    en, xlfn = FONCTIONS_FR[nom]
                    sortie.append(("_xlfn." if xlfn else "") + en)
                else:
                    sortie.append(jeton)
            else:
                # Préfixes Excel retirés (_xlfn., _xlfn._xlws.).
                for prefixe in ("_XLFN._XLWS.", "_XLFN.", "_XLWS."):
                    if nom.startswith(prefixe):
                        nom = nom[len(prefixe):]
                        jeton = jeton[len(prefixe):]
                        break
                if nom in FONCTIONS_EN and (suivant == "("
                                            or nom in ("TRUE", "FALSE")):
                    sortie.append(FONCTIONS_EN[nom][0])
                else:
                    sortie.append(jeton)
        elif vers_excel and jeton == ";":
            sortie.append(",")
        elif not vers_excel and jeton == ",":
            sortie.append(";")
        else:
            sortie.append(jeton)
    return "".join(sortie)


def formule_fr_vers_excel(formule):
    return _convertir_formule(formule, vers_excel=True)


def formule_excel_vers_fr(formule):
    return _convertir_formule(formule, vers_excel=False)


# ── classeur JSON ⇄ feuilles tableur_xlsx ───────────────────────────────────
def _valider_classeur(brut):
    if not isinstance(brut, dict) \
            or not isinstance(brut.get("feuilles"), list) \
            or not brut["feuilles"]:
        raise Erreur("classeur : au moins une feuille attendue")
    if len(brut["feuilles"]) > FEUILLES_MAX:
        raise Erreur(f"classeur : {FEUILLES_MAX} feuilles au plus")
    total = sum(len(f.get("cellules") or {}) for f in brut["feuilles"]
                if isinstance(f, dict))
    if total > CELLULES_MAX:
        raise Erreur("classeur trop grand")
    return brut


def _cellule_json_vers_xlsx(cellule):
    if not isinstance(cellule, dict):
        return {"v": cellule}
    resultat = {}
    style = cellule.get("style") or {}
    if not isinstance(style, dict):
        raise Erreur("cellule : style illisible")
    for cle in ("gras", "italique", "couleur", "fond", "bordure",
                "alignement", "bordures", "police", "taille", "souligne",
                "barre", "vertical", "codeExcel"):
        if style.get(cle) not in (None, False, ""):
            resultat[cle] = style[cle]
    # Alias du frontend : format / retourLigne.
    fmt = style.get("fmt") or style.get("format")
    if fmt and fmt != "general":
        resultat["fmt"] = fmt
    if style.get("retour") or style.get("retourLigne"):
        resultat["retour"] = True
    if cellule.get("note"):
        resultat["note"] = str(cellule["note"])[:2000]
    valeur = cellule.get("v")
    if resultat.get("fmt") == "date" and isinstance(valeur, str) \
            and valeur:
        try:
            valeur = datetime.datetime.fromisoformat(valeur)
            if valeur.time() == datetime.time(0, 0):
                valeur = valeur.date()
        except ValueError:
            pass                        # texte libre : gardé tel quel
    resultat["v"] = valeur
    if cellule.get("erreur"):
        # Excel n'accepte que ses codes anglais dans le fichier.
        code = str(cellule["erreur"])
        resultat["erreur"] = ERREURS_FR_EN.get(code, code)
        if resultat["erreur"] not in ERREURS_EXCEL:
            resultat["erreur"] = "#VALUE!"
        resultat["v"] = resultat["erreur"]
    if cellule.get("f_excel"):
        resultat["f"] = str(cellule["f_excel"]).lstrip("=")
    elif cellule.get("f"):
        resultat["f"] = formule_fr_vers_excel(
            str(cellule["f"]).lstrip("="))
    return resultat


def _largeurs_json_vers_xlsx(largeurs):
    """Clés numériques = pixels écran (frontend) → unités Excel.
    Clés lettres = unités Excel telles quelles. Numériques gagnent."""
    largeurs = largeurs or {}
    numeriques = {k: v for k, v in largeurs.items()
                  if str(k).isdigit() and v}
    if numeriques:
        return {tableur_xlsx._colonne_lettres(int(k)):
                max(1.0, (float(v) - 5) / 7)
                for k, v in numeriques.items()}
    return {k: v for k, v in largeurs.items() if v}


def _largeurs_xlsx_vers_json(largeurs):
    """Unités Excel → les deux écritures : lettre (unités) et numéro
    de colonne (pixels écran)."""
    resultat = {}
    for lettre, unites in (largeurs or {}).items():
        resultat[lettre] = unites
        numero = tableur_xlsx._colonne_numero(lettre)
        resultat[str(numero)] = round(unites * 7 + 5)
    return resultat


# Lot 18-2 D : réglages de feuille repris tels quels dans les deux sens.
_REGLAGES_FEUILLE = ("page", "listes", "protegee", "quadrillage", "dessins")


def classeur_json_vers_feuilles(classeur):
    _valider_classeur(classeur)
    feuilles = []
    for feuille in classeur["feuilles"]:
        if not isinstance(feuille, dict):
            raise Erreur("classeur : feuille illisible")
        cellules = {}
        for ref, cellule in (feuille.get("cellules") or {}).items():
            cellules[ref] = _cellule_json_vers_xlsx(cellule)
        feuilles.append({
            "nom": feuille.get("nom") or "Feuille",
            "cellules": cellules,
            "largeurs": _largeurs_json_vers_xlsx(feuille.get("largeurs")),
            "hauteurs": feuille.get("hauteurs") or {},
            "figer": 1 if feuille.get("figerLigne") else 0,
            "figer_colonne": bool(feuille.get("figerColonne")),
            "fusions": feuille.get("fusions") or [],
            "filtre": bool(feuille.get("filtre")),
            **{cle: feuille[cle] for cle in _REGLAGES_FEUILLE
               if feuille.get(cle) is not None},
            **({"dessins_inconnus": feuille["dessinsInconnus"]}
               if feuille.get("dessinsInconnus") else {}),
        })
    return feuilles


def _cellule_xlsx_vers_json(cellule):
    valeur = cellule.get("v")
    if isinstance(valeur, (datetime.date, datetime.datetime)):
        # Numéro de série Excel, comme le moteur du frontend.
        valeur = tableur_xlsx._serie_date(valeur)
        if valeur == int(valeur):
            valeur = int(valeur)
    resultat = {"v": valeur}
    if cellule.get("f"):
        resultat["f"] = formule_excel_vers_fr(cellule["f"])
        resultat["f_excel"] = cellule["f"]
    if cellule.get("erreur"):
        code = str(cellule["erreur"])
        resultat["erreur"] = ERREURS_EN_FR.get(code, code)
        resultat["v"] = resultat["erreur"]
    style = {cle: cellule[cle] for cle in
             ("fmt", "gras", "italique", "couleur", "fond", "bordure",
              "alignement", "retour", "bordures", "police", "taille",
              "souligne", "barre", "vertical", "codeExcel")
             if cellule.get(cle)}
    if style.get("fmt"):
        style["format"] = style["fmt"]          # alias frontend
    if style.get("retour"):
        style["retourLigne"] = True             # alias frontend
    if style:
        resultat["style"] = style
    if cellule.get("note"):
        resultat["note"] = cellule["note"]
    return resultat


def feuilles_vers_classeur_json(feuilles):
    resultat = []
    for feuille in feuilles:
        cellules = {}
        if feuille.get("cellules"):
            for ref, cellule in feuille["cellules"].items():
                cellules[ref] = _cellule_xlsx_vers_json(cellule)
        else:
            for r, ligne in enumerate(feuille.get("lignes") or [], 1):
                for c, valeur in enumerate(ligne, 1):
                    if valeur not in (None, ""):
                        ref = f"{tableur_xlsx._colonne_lettres(c)}{r}"
                        cellules[ref] = _cellule_xlsx_vers_json({"v": valeur})
        resultat.append({
            "nom": feuille.get("nom") or "Feuille",
            "cellules": cellules,
            "largeurs": _largeurs_xlsx_vers_json(feuille.get("largeurs")),
            "hauteurs": {str(k): v for k, v in
                         (feuille.get("hauteurs") or {}).items()},
            "figerLigne": bool(feuille.get("figer")),
            "figerColonne": bool(feuille.get("figer_colonne")),
            "fusions": feuille.get("fusions") or [],
            "filtre": bool(feuille.get("filtre")),
            **{cle: feuille[cle] for cle in _REGLAGES_FEUILLE
               if feuille.get(cle) is not None},
            **({"dessinsInconnus": feuille["dessins_inconnus"]}
               if feuille.get("dessins_inconnus") else {}),
        })
    return {"feuilles": resultat, "feuilleActive": 0}


# ── chemins sûrs et noms de fichiers ────────────────────────────────────────
def _sous_donnees(absolu):
    """Vrai si le chemin est dans le dossier de données. Autre disque
    Windows (D:, clé USB) : commonpath lève ValueError, donc dehors."""
    donnees = dossier_donnees()
    try:
        return os.path.commonpath([absolu, donnees]) == donnees
    except ValueError:
        return False


def _chemin_lecture(brut):
    """→ (chemin absolu, copie). Relatif : sous les données, sinon
    refusé. Absolu hors données : copie de travail, original intact."""
    chemin = str(brut or "").strip()
    if not chemin:
        raise Erreur("chemin du fichier manquant")
    donnees = dossier_donnees()
    if os.path.isabs(chemin):
        absolu = os.path.abspath(chemin)
    else:
        absolu = os.path.abspath(os.path.join(donnees, chemin))
        if not _sous_donnees(absolu):
            raise Erreur("chemin refusé (hors du dossier de données)")
    copie = not _sous_donnees(absolu)
    return absolu, copie


def _nom_fichier_sur(nom, extension):
    """Nom de fichier sûr : pas de dossier, pas de caractère interdit,
    extension imposée. « Budget » → « Budget.xlsx »."""
    texte = str(nom or "").strip()
    if not texte or texte != os.path.basename(texte.replace("\\", "/")) \
            or texte in (".", ".."):
        raise Erreur("nom de fichier illisible")
    base, ext = os.path.splitext(texte)
    if ext.lower() not in ("", extension):
        raise Erreur(f"nom de fichier : extension {extension} attendue")
    base = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", base).strip(" .")
    if not base:
        raise Erreur("nom de fichier illisible")
    return base[:100] + extension


def _annee(brut):
    annee = (brut or {}).get("annee") or datetime.date.today().year
    try:
        annee = int(annee)
    except (TypeError, ValueError):
        raise Erreur("année illisible")
    if not 2000 <= annee <= 2100:
        raise Erreur("année illisible")
    return annee


def _cible_enregistrement(brut, extension):
    nom = _nom_fichier_sur((brut or {}).get("nom"), extension)
    dossier = os.path.join(dossier_tableurs(), str(_annee(brut)))
    chemin = os.path.join(dossier, nom)
    if os.path.exists(chemin) and not (brut or {}).get("ecraser"):
        raise Erreur(
            f"« {nom} » existe déjà : confirme pour l'écraser, "
            "ou choisis un autre nom.", extra={"existe": True, "nom": nom})
    relatif = os.path.relpath(chemin, dossier_donnees()).replace(os.sep, "/")
    return nom, chemin, relatif


def _horodatage(moment=None):
    moment = moment or datetime.datetime.now()
    return moment.isoformat(timespec="seconds")


# ── liste ───────────────────────────────────────────────────────────────────
def commande_liste(brut):
    brut = brut or {}
    base = dossier_tableurs()
    annees = [str(_annee(brut))] if brut.get("annee") else (
        sorted(os.listdir(base), reverse=True) if os.path.isdir(base)
        else [])
    fichiers = []
    for annee in annees:
        dossier = os.path.join(base, annee)
        if not annee.isdigit() or not os.path.isdir(dossier):
            continue
        for nom in sorted(os.listdir(dossier)):
            if os.path.splitext(nom)[1].lower() not in (".xlsx", ".csv"):
                continue
            chemin = os.path.join(dossier, nom)
            if not os.path.isfile(chemin):
                continue
            infos = os.stat(chemin)
            fichiers.append({
                "nom": nom,
                "chemin": os.path.relpath(
                    chemin, dossier_donnees()).replace(os.sep, "/"),
                "annee": int(annee), "taille": infos.st_size,
                "modifie": _horodatage(
                    datetime.datetime.fromtimestamp(infos.st_mtime)),
            })
    fichiers.sort(key=lambda f: f["modifie"], reverse=True)
    brouillons = []
    dossier_b = os.path.join(base, "brouillons")
    if os.path.isdir(dossier_b):
        for nom in sorted(os.listdir(dossier_b)):
            if not nom.endswith(".json") or ".abime-" in nom:
                continue
            chemin = os.path.join(dossier_b, nom)
            infos = os.stat(chemin)
            entree = {"id": nom[:-5], "nom": "", "taille": infos.st_size,
                      "modifie": _horodatage(
                          datetime.datetime.fromtimestamp(infos.st_mtime))}
            try:
                with open(chemin, encoding="utf-8") as f:
                    stocke = json.load(f)
                entree["nom"] = stocke.get("nom") or ""
                entree["modifie"] = stocke.get("modifie") or entree["modifie"]
            except Exception:
                entree["abime"] = True
            brouillons.append(entree)
    brouillons.sort(key=lambda b: b["modifie"], reverse=True)
    return {"fichiers": fichiers, "brouillons": brouillons}


# ── ouvrir / csv-lire ───────────────────────────────────────────────────────
def _lire_xlsx(chemin):
    try:
        with open(chemin, "rb") as f:
            octets = f.read(tableur_xlsx.TAILLE_MAX + 1)
    except OSError:
        raise Erreur("fichier introuvable")
    try:
        return tableur_xlsx.lire_classeur_complet(octets)
    except tableur_xlsx.ErreurXlsx as e:
        raise Erreur(str(e))


_RE_PLAGE_ENTIERE = re.compile(
    r"(?<![A-Za-z0-9_$])(?:\$?[A-Za-z]{1,3}:\$?[A-Za-z]{1,3}"
    r"|\$?\d+:\$?\d+)(?![A-Za-z0-9_(])")


def formule_plage_entiere(formule):
    """Référence de colonne ou ligne entière (A:A, $A:$A, 1:1) hors
    textes littéraux : non recalculée par le moteur, conservée telle
    quelle avec sa dernière valeur (lot 18-2B point 8)."""
    sans_textes = re.sub(r'"(?:[^"]|"")*"', '""', str(formule or ""))
    return bool(_RE_PLAGE_ENTIERE.search(sans_textes))


def _avertissements_plages_entieres(feuilles):
    exemples = []
    for feuille in feuilles:
        for ref, cellule in (feuille.get("cellules") or {}).items():
            if isinstance(cellule, dict) and cellule.get("f") \
                    and formule_plage_entiere(cellule["f"]):
                exemples.append(f"{feuille.get('nom')}!{ref}")
    if not exemples:
        return []
    return ["Formule(s) avec référence de colonne ou ligne entière "
            "(A:A) conservée(s) telle(s) quelle(s) avec leur dernière "
            "valeur, sans recalcul : " + ", ".join(exemples[:5])
            + ("…" if len(exemples) > 5 else "") + "."]


def _octets(chemin):
    with open(chemin, "rb") as f:
        return f.read()


def _empreinte(chemin):
    return hashlib.sha256(_octets(chemin)).hexdigest()


def commande_ouvrir(brut):
    chemin, copie = _chemin_lecture((brut or {}).get("chemin"))
    extension = os.path.splitext(chemin)[1].lower()
    if extension == ".csv":
        return _csv_lire_chemin(chemin, copie)
    if extension in (".xls", ".xlsm", ".xlsb", ".ods"):
        raise Erreur(f"Les fichiers {extension} ne s'ouvrent pas encore ici. "
                     "Dans Excel : Enregistrer sous, type « Classeur Excel "
                     "(.xlsx) », puis ouvre ce nouveau fichier.")
    if extension != ".xlsx":
        raise Erreur("fichier .xlsx ou .csv attendu")
    lu = _lire_xlsx(chemin)
    inconnus = [f"{f.get('nom')} : {x} — il sera signalé avant tout "
                "enregistrement, jamais perdu en silence."
                for f in lu["feuilles"]
                for x in f.get("dessins_inconnus") or []]
    return {"classeur": feuilles_vers_classeur_json(lu["feuilles"]),
            "avertissements": lu["avertissements"] + inconnus
            + _avertissements_plages_entieres(lu["feuilles"]),
            # Original réinscriptible seulement si rien d'important n'est perdu.
            "reinscriptible": copie and not lu["avertissements"]
            and not inconnus,
            "empreinte": _empreinte(chemin),
            "pertes": tableur_xlsx.pertes_possibles(_octets(chemin)),
            "copie": copie,
            "nom": os.path.basename(chemin),
            "chemin": (brut or {}).get("chemin")}


def _decoder_csv(octets):
    if octets.startswith(b"\xef\xbb\xbf"):
        return octets.decode("utf-8-sig"), "utf-8-sig"
    try:
        return octets.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return octets.decode("cp1252", errors="replace"), "cp1252"


def _separateur_csv(texte):
    premiere = texte.splitlines()[0] if texte.splitlines() else ""
    comptes = {s: premiere.count(s) for s in (";", ",", "\t", "|")}
    meilleur = max(comptes, key=comptes.get)
    return meilleur if comptes[meilleur] else ";"


def _valeur_csv(texte, separateur):
    """Texte CSV → valeur. = + - @ en tête : texte, jamais formule.
    Nombre seulement si l'écriture est sans ambiguïté (007 reste texte)."""
    if texte == "":
        return None
    if texte.startswith("'") and len(texte) > 1 \
            and texte[1] in "=+-@":
        return texte[1:]                # protection posée à l'écriture
    if texte[0] in "=+@" or (texte[0] == "-" and not re.fullmatch(
            r"-\d+(?:[.,]\d+)?", texte)):
        return texte
    if re.fullmatch(r"[+-]?\d+", texte):
        # Téléphone (+225…) ou identifiant long (IMEI) : garder tel quel.
        if texte[0] == "+" or len(texte.lstrip("-")) > 15:
            return texte
        if len(texte.lstrip("+-")) > 1 and texte.lstrip("+-").startswith("0"):
            return texte
        return int(texte)
    motif = r"[+-]?\d+,\d+" if separateur == ";" else r"[+-]?\d+\.\d+"
    if re.fullmatch(motif, texte):
        return float(texte.replace(",", "."))
    return texte


def _csv_lire_chemin(chemin, copie):
    try:
        with open(chemin, "rb") as f:
            octets = f.read(tableur_xlsx.TAILLE_MAX + 1)
    except OSError:
        raise Erreur("fichier introuvable")
    if len(octets) > tableur_xlsx.TAILLE_MAX:
        raise Erreur("fichier CSV trop grand (20 Mo au plus)")
    texte, encodage = _decoder_csv(octets)
    separateur = _separateur_csv(texte)
    cellules = {}
    lecteur = csv.reader(io.StringIO(texte), delimiter=separateur)
    for r, ligne in enumerate(lecteur, 1):
        if r > tableur_xlsx.LIGNES_MAX:
            raise Erreur("fichier CSV trop long")
        for c, champ in enumerate(ligne, 1):
            if c > tableur_xlsx.COLONNES_MAX:
                break
            valeur = _valeur_csv(champ, separateur)
            if valeur is not None:
                ref = f"{tableur_xlsx._colonne_lettres(c)}{r}"
                cellules[ref] = {"v": valeur}
    nom = os.path.splitext(os.path.basename(chemin))[0] or "Feuille 1"
    classeur = {"feuilles": [{"nom": nom[:31], "cellules": cellules,
                              "largeurs": {}, "hauteurs": {},
                              "figerLigne": False, "figerColonne": False,
                              "fusions": [], "filtre": False}],
                "feuilleActive": 0}
    return {"classeur": classeur, "avertissements": [], "copie": copie,
            "nom": os.path.basename(chemin),
            "separateur": separateur, "encodage": encodage}


def commande_csv_lire(brut):
    chemin, copie = _chemin_lecture((brut or {}).get("chemin"))
    return _csv_lire_chemin(chemin, copie)


# ── enregistrer / exporter-pdf / csv-ecrire ─────────────────────────────────
def commande_enregistrer(brut):
    octets = _octets_classeur(brut or {})
    nom, chemin, relatif = _cible_enregistrement(brut, ".xlsx")
    _ecrire_atomique(chemin, octets)
    return {"nom": nom, "chemin": relatif, "chemin_absolu": chemin,
            "annee": int(os.path.basename(os.path.dirname(chemin)))}


def commande_enregistrer_original(brut):
    """Écrit dans le fichier du PC ouvert par l'utilisateur. Le chemin vient
    de l'app (sélecteur Windows), jamais de l'écran. Une sauvegarde de
    l'original est faite avant la première écriture."""
    brut = brut or {}
    chemin = str(brut.get("chemin") or "")
    if not os.path.isabs(chemin) or not chemin.lower().endswith(".xlsx") \
            or not os.path.isfile(chemin):
        raise Erreur("fichier d'origine introuvable : enregistre une copie")
    if _empreinte(chemin) != brut.get("empreinte"):
        raise Erreur("Ce fichier a été modifié ailleurs depuis son ouverture. "
                     "Rien n'a été écrit : rouvre-le, ou enregistre une "
                     "copie.", extra={"change": True})
    octets = _octets_classeur(brut)
    if brut.get("premiere"):
        base = os.path.splitext(os.path.basename(chemin))[0]
        moment = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        _ecrire_atomique(os.path.join(dossier_tableurs(), "sauvegardes",
                                      f"{base}-{moment}.xlsx"),
                         _octets(chemin))
    try:
        _ecrire_atomique(chemin, octets)
    except OSError:
        raise Erreur("Écriture impossible : ferme ce fichier dans Excel, "
                     "puis réessaie. L'original n'a pas changé.")
    return {"nom": os.path.basename(chemin), "chemin_absolu": chemin,
            "empreinte": hashlib.sha256(octets).hexdigest()}


def _vers_corbeille(chemin):
    """Corbeille de Windows ; ailleurs, suppression simple."""
    if os.name != "nt":
        os.unlink(chemin)
        return
    import ctypes
    from ctypes import wintypes

    class Operation(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT),
                    ("pFrom", wintypes.LPCWSTR), ("pTo", wintypes.LPCWSTR),
                    ("fFlags", wintypes.WORD),
                    ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", wintypes.LPVOID),
                    ("lpszProgressTitle", wintypes.LPCWSTR)]
    liste = ctypes.create_unicode_buffer(chemin + "\0")  # double zéro final
    # Supprimer (3) ; annulable, sans question ni fenêtre ni erreur affichée.
    op = Operation(None, 3, ctypes.cast(liste, wintypes.LPCWSTR), None,
                   0x40 | 0x10 | 0x4 | 0x400, False, None, None)
    if ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) \
            or os.path.exists(chemin):
        raise Erreur("Suppression impossible : ferme ce fichier s'il est "
                     "ouvert ailleurs, puis réessaie.")


def commande_supprimer(brut):
    """Un classeur enregistré par MarexGen, jamais un autre fichier."""
    absolu, _ = _chemin_lecture((brut or {}).get("chemin"))
    absolu = os.path.realpath(absolu)
    relatif = os.path.relpath(absolu, os.path.realpath(dossier_tableurs()))
    if not re.fullmatch(r"\d{4}[\\/][^\\/]+\.(xlsx|csv)", relatif,
                        re.IGNORECASE):
        raise Erreur("suppression refusée : ce n'est pas un classeur "
                     "enregistré dans MarexGen")
    if not os.path.isfile(absolu):
        raise Erreur("fichier introuvable")
    _vers_corbeille(absolu)
    return {"supprime": True, "nom": os.path.basename(absolu)}


def _octets_classeur(brut):
    feuilles = classeur_json_vers_feuilles(brut.get("classeur") or {})
    inconnus = [f"{f.get('nom')} : {x}" for f in feuilles
                for x in f.get("dessins_inconnus") or []]
    if inconnus and not brut.get("confirmerDessinsInconnus"):
        raise Erreur("Dessins non affichables qui ne seraient pas dans "
                     "le fichier : " + " ; ".join(inconnus)
                     + ". Confirme pour enregistrer sans eux.")
    try:
        return tableur_xlsx.ecrire_classeur(feuilles)
    except tableur_xlsx.ErreurXlsx as e:
        raise Erreur(str(e))


def _texte_cellule_pdf(cellule):
    valeur = cellule.get("v")
    if valeur is None:
        return ""
    if isinstance(valeur, bool):
        return "VRAI" if valeur else "FAUX"
    style = cellule.get("style") or {}
    fmt = style.get("fmt") or style.get("format")
    if fmt == "date" and isinstance(valeur, (int, float)) \
            and not isinstance(valeur, bool):
        jour = datetime.date(1899, 12, 30) + \
            datetime.timedelta(days=int(valeur))
        return jour.strftime("%d/%m/%Y")
    if isinstance(valeur, (int, float)):
        if fmt in ("duree", "heure"):
            minutes = round(abs(valeur) * 1440)
            if fmt == "heure":
                minutes %= 1440
            return f"{'-' if valeur < 0 else ''}{minutes // 60:02d}" \
                f":{minutes % 60:02d}"
        if fmt == "montant":
            return f"{valeur:,.0f}".replace(",", " ") + " F CFA"
        if fmt == "pourcentage":
            return f"{valeur * 100:.2f}".replace(".", ",") + " %"
        if fmt == "nombre":
            texte = f"{valeur:,.2f}".replace(",", " ").rstrip("0") \
                .rstrip(".")
            return texte.replace(".", ",")
        return str(valeur).replace(".", ",") \
            if isinstance(valeur, float) else str(valeur)
    if fmt == "date" and isinstance(valeur, str):
        try:
            return datetime.date.fromisoformat(valeur[:10]) \
                .strftime("%d/%m/%Y")
        except ValueError:
            return valeur
    return str(valeur)


def _html_classeur(classeur):
    """HTML A4 sobre pour pdf.py : une table par feuille, valeurs
    formatées, styles de base repris (gras, couleurs, alignement)."""
    morceaux = []
    for feuille in classeur["feuilles"]:
        cellules = feuille.get("cellules") or {}
        positions = {}
        max_c = max_r = 0
        for ref, cellule in cellules.items():
            position = tableur_xlsx._reference(ref)
            if position:
                positions[position] = cellule
                max_c = max(max_c, position[0])
                max_r = max(max_r, position[1])
        couvertes, spans = set(), {}
        for fusion in feuille.get("fusions") or []:
            plage = tableur_xlsx._plage(fusion)
            if not plage:
                continue
            debut, fin = plage[0].split(":")
            c1, r1 = tableur_xlsx._reference(debut)
            c2, r2 = tableur_xlsx._reference(fin)
            spans[(c1, r1)] = (c2 - c1 + 1, r2 - r1 + 1)
            for c in range(c1, c2 + 1):
                for r in range(r1, r2 + 1):
                    if (c, r) != (c1, r1):
                        couvertes.add((c, r))
        morceaux.append(f"<h2>{html.escape(str(feuille.get('nom') or ''))}"
                        "</h2><table>")
        for r in range(1, max_r + 1):
            morceaux.append("<tr>")
            for c in range(1, max_c + 1):
                if (c, r) in couvertes:
                    continue
                cellule = positions.get((c, r)) or {}
                style = cellule.get("style") or {}
                css = []
                if style.get("gras"):
                    css.append("font-weight:bold")
                if style.get("italique"):
                    css.append("font-style:italic")
                for cle, propriete in (("couleur", "color"),
                                       ("fond", "background")):
                    # Le volet envoie « #C0392B », Excel « C0392B ».
                    teinte = str(style.get(cle) or "").lstrip("#")
                    if re.fullmatch(r"[0-9A-Fa-f]{6}", teinte):
                        css.append(f"{propriete}:#{teinte}")
                alignement = {"centre": "center", "droite": "right",
                              "gauche": "left"}.get(style.get("alignement"))
                if alignement:
                    css.append(f"text-align:{alignement}")
                attrs = f' style="{";".join(css)}"' if css else ""
                if (c, r) in spans:
                    colspan, rowspan = spans[(c, r)]
                    if colspan > 1:
                        attrs += f' colspan="{colspan}"'
                    if rowspan > 1:
                        attrs += f' rowspan="{rowspan}"'
                texte = html.escape(_texte_cellule_pdf(cellule))
                morceaux.append(f"<td{attrs}>{texte}</td>")
            morceaux.append("</tr>")
        morceaux.append("</table>")
    css = ("@page{size:A4 landscape;margin:12mm}"
           "body{font-family:'Segoe UI',Arial,sans-serif;font-size:10pt;"
           "color:#1c1c22}h2{font-size:13pt;margin:0 0 6pt}"
           "table{border-collapse:collapse;margin:0 0 14pt;max-width:100%}"
           "td{border:0.6pt solid #b9bcc7;padding:3pt 5pt;"
           "vertical-align:top;white-space:pre-wrap;"
           "overflow-wrap:anywhere}tr{break-inside:avoid}")
    return ("<!doctype html><html lang=\"fr\"><head><meta charset=\"utf-8\">"
            "<meta http-equiv=\"Content-Security-Policy\" "
            "content=\"default-src 'none'; style-src 'unsafe-inline'\">"
            f"<title>Tableur</title><style>{css}</style></head>"
            f"<body>{''.join(morceaux)}</body></html>")


def commande_exporter_pdf(brut):
    brut = brut or {}
    classeur = _valider_classeur(brut.get("classeur") or {})
    nom, chemin, relatif = _cible_enregistrement(brut, ".pdf")
    import pdf as module_pdf            # même moteur que documents.py
    dossier = os.path.dirname(chemin)
    os.makedirs(dossier, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".marexgen-tableur-", suffix=".pdf",
                               dir=dossier)
    os.close(fd)
    try:
        # Le volet envoie la page de son aperçu : PDF et impression sont
        # identiques. Sans elle (SAM), page simple construite ici.
        page = brut.get("html")
        marge = brut.get("marge")
        if isinstance(page, str) and page.startswith("<!doctype html>"):
            module_pdf.generer_pdf_html(
                page, tmp, marge if marge in (8, 15, 25) else 15, False,
                format_papier=brut.get("format")
                if brut.get("format") in ("A4", "A3") else "A4",
                paysage=brut.get("orientation") == "paysage")
        else:
            module_pdf.generer_pdf_html(_html_classeur(classeur), tmp, 12,
                                        False)
        _remplacer(tmp, chemin)
    except module_pdf.ErreurPDF as e:
        raise Erreur(str(e))
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return {"nom": nom, "chemin": relatif, "chemin_absolu": chemin}


def commande_csv_ecrire(brut):
    brut = brut or {}
    classeur = _valider_classeur(brut.get("classeur") or {})
    separateur = brut.get("separateur") or ";"
    if separateur not in (";", ",", "\t", "|"):
        raise Erreur("séparateur CSV illisible (; , tabulation ou |)")
    index = brut.get("feuille") or 0
    if not isinstance(index, int) or not 0 <= index < len(
            classeur["feuilles"]):
        raise Erreur("feuille CSV illisible")
    feuille = classeur["feuilles"][index]
    positions, max_c, max_r = {}, 0, 0
    for ref, cellule in (feuille.get("cellules") or {}).items():
        position = tableur_xlsx._reference(ref)
        if position:
            positions[position] = cellule
            max_c = max(max_c, position[0])
            max_r = max(max_r, position[1])
    tampon = io.StringIO()
    auteur = csv.writer(tampon, delimiter=separateur,
                        lineterminator="\r\n")
    for r in range(1, max_r + 1):
        ligne = []
        for c in range(1, max_c + 1):
            cellule = positions.get((c, r)) or {}
            valeur = cellule.get("v")
            if valeur is None:
                ligne.append("")
            elif isinstance(valeur, bool):
                ligne.append("VRAI" if valeur else "FAUX")
            elif isinstance(valeur, float):
                texte = repr(valeur)
                ligne.append(texte.replace(".", ",")
                             if separateur == ";" else texte)
            elif isinstance(valeur, int):
                ligne.append(str(valeur))
            else:
                texte = str(valeur)
                if texte[:1] in ("=", "+", "-", "@"):
                    texte = "'" + texte     # reste du texte dans Excel
                ligne.append(texte)
        auteur.writerow(ligne)
    nom, chemin, relatif = _cible_enregistrement(brut, ".csv")
    _ecrire_atomique(chemin,
                     tampon.getvalue().encode("utf-8-sig"))
    return {"nom": nom, "chemin": relatif, "chemin_absolu": chemin}


# ── brouillons ──────────────────────────────────────────────────────────────
def _id_brouillon(brut, creer=False):
    identifiant = str((brut or {}).get("id") or "").strip()
    if not identifiant and creer:
        identifiant = datetime.datetime.now().strftime("%Y%m%d-%H%M%S") \
            + "-" + uuid.uuid4().hex[:8]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,80}", identifiant):
        raise Erreur("brouillon illisible")
    return identifiant


def _chemin_brouillon(identifiant):
    return os.path.join(dossier_tableurs(), "brouillons",
                        identifiant + ".json")


def commande_brouillon_ecrire(brut):
    brut = brut or {}
    classeur = _valider_classeur(brut.get("classeur") or {})
    identifiant = _id_brouillon(brut, creer=True)
    modifie = _horodatage()
    stocke = {"id": identifiant, "nom": str(brut.get("nom") or ""),
              "modifie": modifie, "classeur": classeur}
    _ecrire_atomique(
        _chemin_brouillon(identifiant),
        (json.dumps(stocke, ensure_ascii=False, indent=2) + "\n")
        .encode("utf-8"))
    return {"id": identifiant, "modifie": modifie}


def commande_brouillon_lire(brut):
    identifiant = _id_brouillon(brut)
    chemin = _chemin_brouillon(identifiant)
    if not os.path.isfile(chemin):
        raise Erreur("brouillon introuvable")
    try:
        with open(chemin, encoding="utf-8") as f:
            stocke = json.load(f)
        _valider_classeur(stocke.get("classeur") or {})
    except Exception:
        # Abîmé : mis de côté, jamais effacé, et on le dit.
        horodatage = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        cote = os.path.join(os.path.dirname(chemin),
                            f"{identifiant}.abime-{horodatage}.json")
        suffixe = 2
        while os.path.exists(cote):
            cote = os.path.join(
                os.path.dirname(chemin),
                f"{identifiant}.abime-{horodatage}-{suffixe}.json")
            suffixe += 1
        _remplacer(chemin, cote)
        return {"id": identifiant, "nom": "", "classeur": None,
                "mis_de_cote": os.path.basename(cote),
                "avertissements": [
                    "Ce brouillon était abîmé : il a été mis de côté "
                    f"(« {os.path.basename(cote)} »), rien n'a été "
                    "effacé. Repars du dernier fichier enregistré."]}
    return {"id": identifiant, "nom": stocke.get("nom") or "",
            "modifie": stocke.get("modifie") or "",
            "classeur": stocke["classeur"], "avertissements": []}


def commande_brouillon_supprimer(brut):
    identifiant = _id_brouillon(brut)
    chemin = _chemin_brouillon(identifiant)
    if os.path.isfile(chemin):
        os.unlink(chemin)
        return {"supprime": True}
    return {"supprime": False}


# ── CLI ─────────────────────────────────────────────────────────────────────
COMMANDES = {
    "liste": commande_liste,
    "ouvrir": commande_ouvrir,
    "enregistrer": commande_enregistrer,
    "enregistrer-original": commande_enregistrer_original,
    "supprimer": commande_supprimer,
    "exporter-pdf": commande_exporter_pdf,
    "brouillon-ecrire": commande_brouillon_ecrire,
    "brouillon-lire": commande_brouillon_lire,
    "brouillon-supprimer": commande_brouillon_supprimer,
    "csv-lire": commande_csv_lire,
    "csv-ecrire": commande_csv_ecrire,
}


def _lire_stdin_json():
    brut = sys.stdin.buffer.read(STDIN_MAX + 1)
    if len(brut) > STDIN_MAX:
        raise Erreur("données trop grandes (32 Mo au plus)")
    if not brut.strip():
        return {}
    try:
        donnees = json.loads(brut.decode("utf-8"))
    except Exception:
        raise Erreur("données JSON illisibles sur l'entrée standard")
    if not isinstance(donnees, dict):
        raise Erreur("objet JSON attendu sur l'entrée standard")
    return donnees


def main(argv=None):
    parseur = argparse.ArgumentParser(prog="tableur_service.py")
    parseur.add_argument("commande", choices=sorted(COMMANDES))
    try:
        args = parseur.parse_args(argv)
    except SystemExit:
        return 2
    try:
        sortie = COMMANDES[args.commande](_lire_stdin_json())
        print(json.dumps(sortie, ensure_ascii=False))
        return 0
    except Erreur as e:
        print(json.dumps({"erreur": str(e), **e.extra},
                         ensure_ascii=False))
        return 1
    except Exception as e:
        print(json.dumps({"erreur": f"erreur ({type(e).__name__})"},
                         ensure_ascii=False))
        return 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace",
                               newline="")
    except Exception:
        pass
    sys.exit(main())
