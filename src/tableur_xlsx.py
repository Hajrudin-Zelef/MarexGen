"""Lot 18-2 : lecture/écriture .xlsx en bibliothèque standard.

Patch A : classeur multi-feuilles, textes (chaînes partagées), nombres,
dates, formules vivantes avec dernière valeur calculée, gras d'en-tête,
formats nombre/montant/date, largeurs de colonnes, première ligne figée
(export Excel du devis et du suivi annuel, import du suivi).

Patch B (volet Tableur) : styles complets, fusions, filtre automatique,
hauteurs de lignes, colonne figée, booléens, erreurs Excel, et lecture
des mêmes éléments avec détection de ce que le tableur ne sait pas
garder (graphiques, macros, tableaux croisés, images, liens externes)
rendue en avertissements en français.

Aucune macro exécutée, aucun lien externe suivi. Protections à la
lecture : taille du fichier et taille décompressée limitées, nombre
d'entrées limité, entités XML externes refusées (archive piégée).

── Format d'échange ────────────────────────────────────────────────────────
Feuille (dict) :
  {"nom": str,
   "lignes": [[cellule, …], …]          OU
   "cellules": {"A1": cellule, …},      (les deux : cellules gagne)
   "largeurs": [n, …] ou {"A": n, …} ou {1: n, …},
   "hauteurs": {ligne: n, …}            (ligne en int ou en str),
   "figer": int,                        (lignes figées, 1 = en-tête)
   "figer_colonne": bool ou int,        (colonnes figées)
   "fusions": ["A1:B2", …],
   "filtre": bool ou "A1:F20"}          (filtre automatique)

Cellule : valeur simple (str/int/float/bool/date/datetime/None) ou dict :
  {"v": valeur,                         (dernière valeur calculée)
   "f": "SUM(A1:A2)",                   (formule Excel, SANS « = »,
                                         séparateur « , », noms anglais ;
                                         la conversion français ⇄ Excel
                                         vit dans tableur_service.py)
   "erreur": "#DIV/0!",                 (cellule en erreur, t="e" ;
                                         aussi déduit si "f" est présent
                                         et "v" est un code d'erreur)
   "fmt": "montant" | "nombre" | "pourcentage" | "date" | "texte"
          | code de format Excel libre (ex. "#,##0.00"),
   "gras": bool, "italique": bool,
   "couleur": "RRGGBB",                 (couleur du texte)
   "fond": "RRGGBB",                    (couleur de fond)
   "bordure": bool,                     (bordure fine des 4 côtés)
   "alignement": "gauche" | "centre" | "droite",
   "retour": bool}                      (retour à la ligne automatique)

ecrire_classeur(feuilles) → octets .xlsx. Éléments XML dans l'ordre du
schéma officiel SpreadsheetML (CT_Worksheet : sheetViews, sheetFormatPr,
cols, sheetData, autoFilter, mergeCells…), content types et relations
complets : le fichier s'ouvre dans Excel sans message d'erreur.

lire_classeur(octets) → [feuille, …] compatible patch A ("nom" +
"lignes" de valeurs : str, int, float, date, datetime, bool ou None ;
formules = dernière valeur calculée), PLUS, quand ils sont présents :
"cellules" {référence: dict cellule complet ci-dessus, "f" incluse},
"largeurs" {"A": n}, "hauteurs" {ligne(int): n}, "figer" (int),
"figer_colonne" (int), "fusions" […], "filtre" (plage "A1:F20").

lire_classeur_complet(octets) → {"feuilles": […même chose…],
"avertissements": [str, …]} : éléments présents dans le fichier mais
non gardés par le tableur (graphiques, macros, tableaux croisés
dynamiques, images, liens externes, tableaux structurés, objets
incorporés). L'original n'est jamais modifié : l'appelant travaille
sur une copie et le dit à l'utilisateur.

Limites connues : couleurs de thème Excel (theme/tint) non résolues à
la lecture (seules les couleurs RVB directes sont rendues) ; formules
partagées (t="shared") : seule la cellule maîtresse rend sa formule,
les autres rendent leur dernière valeur ; bordures lues en tout-ou-rien.
"""

import base64
import datetime
import html
import io
import math
import re
import struct
import zipfile
import xml.etree.ElementTree as ET

NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
TAILLE_MAX = 20 * 1024 * 1024          # fichier .xlsx accepté à la lecture
DECOMPRESSE_MAX = 64 * 1024 * 1024     # somme décompressée (archive piégée)
ENTREES_MAX = 200

# Formats de nombre (codes Excel).
FMT_MONTANT = '#,##0" F CFA"'
FMT_NOMBRE = "#,##0.##"
FMT_POURCENTAGE = "0.00%"
FMT_DATE = "dd/mm/yyyy"
FMT_TEXTE = "@"
FORMATS_NOMMES = {
    "montant": FMT_MONTANT,
    "nombre": FMT_NOMBRE,
    "pourcentage": FMT_POURCENTAGE,
    "date": FMT_DATE,
    "heure": "hh:mm",
    "duree": "[h]:mm",
    "texte": FMT_TEXTE,
}
ERREURS_EXCEL = ("#DIV/0!", "#N/A", "#NAME?", "#NULL!", "#NUM!",
                 "#REF!", "#VALUE!", "#GETTING_DATA")
ALIGNEMENTS = {"gauche": "left", "centre": "center", "droite": "right"}
ALIGNEMENTS_INVERSES = {v: k for k, v in ALIGNEMENTS.items()}

COLONNES_MAX = 200
LIGNES_MAX = 100_000


class ErreurXlsx(Exception):
    pass


def _x(texte):
    propre = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]",
                    "", str(texte))
    return html.escape(propre, quote=True)


def _colonne_lettres(n):
    """1 → A, 27 → AA."""
    lettres = ""
    while n > 0:
        n, reste = divmod(n - 1, 26)
        lettres = chr(65 + reste) + lettres
    return lettres


def _colonne_numero(lettres):
    n = 0
    for c in lettres:
        n = n * 26 + (ord(c.upper()) - 64)
    return n


def _reference(ref):
    """« $B$12 » → (colonne, ligne) ou None."""
    m = re.fullmatch(r"\$?([A-Za-z]{1,3})\$?(\d{1,7})", str(ref or ""))
    if not m:
        return None
    return _colonne_numero(m.group(1)), int(m.group(2))


def _couleur(valeur):
    """« #2E5136 » / « 2e5136 » → « FF2E5136 » (ARGB Excel) ou None."""
    texte = str(valeur or "").strip().lstrip("#").upper()
    if re.fullmatch(r"[0-9A-F]{6}", texte):
        return "FF" + texte
    if re.fullmatch(r"[0-9A-F]{8}", texte):
        return texte
    return None


# ── écriture ────────────────────────────────────────────────────────────────
def _cellule(brute):
    if isinstance(brute, dict):
        return brute
    return {"v": brute}


def _a_un_style(cellule):
    return any(cellule.get(cle) for cle in
               ("fmt", "gras", "italique", "couleur", "fond", "bordure",
                "alignement", "retour", "bordures", "police", "taille",
                "souligne", "barre", "vertical"))


# Lot 18-2 D : bordures par côté, police, page, commentaires.
_COTES = (("g", "left"), ("d", "right"), ("h", "top"), ("b", "bottom"))
_TRAITS = {"fin": "thin", "epais": "medium", "double": "double"}
_VERTICAUX = {"haut": "top", "milieu": "center", "bas": "bottom"}
_MARGES_POUCES = {"etroites": 0.31, "normales": 0.59, "larges": 0.98}


def _bordures(cellule):
    """→ ((trait, couleur) ou None) × 4, ou None sans bordure."""
    cotes = cellule.get("bordures")
    if isinstance(cotes, dict) and cotes:
        resultat = []
        for cle, _ in _COTES:
            cote = cotes.get(cle)
            resultat.append(
                (_TRAITS.get(cote.get("s"), "thin"), _couleur(cote.get("c")))
                if isinstance(cote, dict) else None)
        return tuple(resultat) if any(resultat) else None
    return (("thin", None),) * 4 if cellule.get("bordure") else None


def _police(cellule):
    nom = str(cellule.get("police") or "").strip()[:60] or "Calibri"
    try:
        taille = min(96.0, max(6.0, float(cellule.get("taille") or 11)))
    except (TypeError, ValueError):
        taille = 11.0
    return (bool(cellule.get("gras")), bool(cellule.get("italique")),
            _couleur(cellule.get("couleur")), nom, taille,
            bool(cellule.get("souligne")), bool(cellule.get("barre")))


class _Styles:
    """Registre dynamique : polices, fonds, bordures, formats, xf.

    Les deux premiers fonds (none, gray125) sont imposés par le schéma.
    """

    def __init__(self):
        self.polices = [_police({})]                   # voir _police
        self.fonds = [None, "gray125"]                 # None = aucun fond
        self.bordures = [None]                         # voir _bordures
        self.formats = {}                              # code → numFmtId (≥164)
        self.xfs = [(0, 0, 0, 0, None, False, None)]   # fmt, police, fond,
        #                                    bordure, align., retour, vertical
        self._index_xf = {self.xfs[0]: 0}

    def _format_id(self, code):
        if code is None:
            return 0
        if code == FMT_TEXTE:
            return 49                              # format intégré « @ »
        if code not in self.formats:
            self.formats[code] = 164 + len(self.formats)
        return self.formats[code]

    def style_id(self, cellule):
        fmt = cellule.get("fmt")
        if fmt is None and isinstance(
                cellule.get("v"), (datetime.date, datetime.datetime)):
            fmt = "date"
        # Format exact du fichier Excel ouvert, rendu tel quel.
        code = cellule.get("codeExcel") if fmt in FORMATS_NOMMES else None
        code = str(code)[:250] if code else (
            FORMATS_NOMMES.get(fmt, fmt) if fmt else None)
        police = _police(cellule)
        if police not in self.polices:
            self.polices.append(police)
        fond = _couleur(cellule.get("fond"))
        if fond not in self.fonds:
            self.fonds.append(fond)
        bordure = _bordures(cellule)
        if bordure not in self.bordures:
            self.bordures.append(bordure)
        alignement = ALIGNEMENTS.get(cellule.get("alignement"))
        cle = (self._format_id(code), self.polices.index(police),
               self.fonds.index(fond), self.bordures.index(bordure),
               alignement, bool(cellule.get("retour")),
               _VERTICAUX.get(cellule.get("vertical")))
        if cle not in self._index_xf:
            self._index_xf[cle] = len(self.xfs)
            self.xfs.append(cle)
        return self._index_xf[cle]

    def xml(self):
        morceaux = [f'<?xml version="1.0" encoding="UTF-8" '
                    f'standalone="yes"?>\n<styleSheet xmlns="{NS}">']
        if self.formats:
            morceaux.append(f'<numFmts count="{len(self.formats)}">')
            for code, fmt_id in self.formats.items():
                morceaux.append(
                    f'<numFmt numFmtId="{fmt_id}" formatCode="{_x(code)}"/>')
            morceaux.append("</numFmts>")
        morceaux.append(f'<fonts count="{len(self.polices)}">')
        for gras, italique, couleur, nom, taille, souligne, barre \
                in self.polices:
            morceaux.append("<font>")
            if gras:
                morceaux.append("<b/>")
            if italique:
                morceaux.append("<i/>")
            if barre:
                morceaux.append("<strike/>")
            if souligne:
                morceaux.append("<u/>")
            morceaux.append(f'<sz val="{taille:g}"/>')
            if couleur:
                morceaux.append(f'<color rgb="{couleur}"/>')
            morceaux.append(f'<name val="{_x(nom)}"/></font>')
        morceaux.append(f'</fonts><fills count="{len(self.fonds)}">')
        for fond in self.fonds:
            if fond is None:
                morceaux.append('<fill><patternFill patternType="none"/>'
                                "</fill>")
            elif fond == "gray125":
                morceaux.append('<fill><patternFill patternType="gray125"/>'
                                "</fill>")
            else:
                morceaux.append(
                    '<fill><patternFill patternType="solid">'
                    f'<fgColor rgb="{fond}"/><bgColor rgb="{fond}"/>'
                    "</patternFill></fill>")
        morceaux.append(f'</fills><borders count="{len(self.bordures)}">')
        for bordure in self.bordures:
            if not bordure:
                morceaux.append("<border/>")
            else:
                morceaux.append("<border>")
                for trait, (_, nom) in zip(bordure, _COTES):
                    if trait is None:
                        morceaux.append(f"<{nom}/>")
                        continue
                    teinte = f'rgb="{trait[1]}"' if trait[1] else 'auto="1"'
                    morceaux.append(f'<{nom} style="{trait[0]}">'
                                    f"<color {teinte}/></{nom}>")
                morceaux.append("<diagonal/></border>")
        morceaux.append(
            '</borders><cellStyleXfs count="1">'
            '<xf numFmtId="0" fontId="0" fillId="0" borderId="0"/>'
            f'</cellStyleXfs><cellXfs count="{len(self.xfs)}">')
        for fmt_id, police, fond, bordure, alignement, retour, vertical \
                in self.xfs:
            attrs = (f'numFmtId="{fmt_id}" fontId="{police}" '
                     f'fillId="{fond}" borderId="{bordure}" xfId="0"')
            if fmt_id:
                attrs += ' applyNumberFormat="1"'
            if police:
                attrs += ' applyFont="1"'
            if fond >= 2:
                attrs += ' applyFill="1"'
            if bordure:
                attrs += ' applyBorder="1"'
            if alignement or retour or vertical:
                attrs += ' applyAlignment="1"'
                horiz = f' horizontal="{alignement}"' if alignement else ""
                wrap = ' wrapText="1"' if retour else ""
                morceaux.append(
                    f'<xf {attrs}><alignment{horiz} vertical="{vertical or "center"}"'
                    f"{wrap}/></xf>")
            else:
                morceaux.append(f"<xf {attrs}/>")
        morceaux.append(
            '</cellXfs><cellStyles count="1">'
            '<cellStyle name="Normal" xfId="0" builtinId="0"/>'
            "</cellStyles></styleSheet>")
        return "".join(morceaux)


def _cellules_feuille(feuille):
    """→ {(colonne, ligne): cellule dict}, depuis lignes et/ou cellules."""
    resultat = {}
    for r, ligne in enumerate(feuille.get("lignes") or [], 1):
        for c, brute in enumerate(ligne or [], 1):
            resultat[(c, r)] = _cellule(brute)
    for ref, brute in (feuille.get("cellules") or {}).items():
        position = _reference(ref)
        if position is None:
            raise ErreurXlsx(f"référence de cellule illisible : {ref}")
        resultat[position] = _cellule(brute)
    return resultat


def _largeurs(feuille):
    """→ {colonne(int): largeur} depuis liste ou dict."""
    brut = feuille.get("largeurs") or []
    resultat = {}
    if isinstance(brut, dict):
        for cle, valeur in brut.items():
            if str(cle).isdigit():
                colonne = int(cle)
            else:
                colonne = _colonne_numero(str(cle).strip().upper())
            if colonne >= 1 and valeur:
                resultat[colonne] = float(valeur)
    else:
        for i, valeur in enumerate(brut, 1):
            if valeur:
                resultat[i] = float(valeur)
    return resultat


def _plage(texte):
    """« B2:A1 » → « A1:B2 » normalisée, ou None si illisible."""
    morceaux = str(texte or "").split(":")
    if len(morceaux) != 2:
        return None
    debut, fin = _reference(morceaux[0]), _reference(morceaux[1])
    if debut is None or fin is None:
        return None
    c1, c2 = sorted((debut[0], fin[0]))
    r1, r2 = sorted((debut[1], fin[1]))
    return (f"{_colonne_lettres(c1)}{r1}:{_colonne_lettres(c2)}{r2}",
            c2, r2)


# ── lot 18-2 E : échelle, sauts, numéros, images et formes ─────────────────
NS_XDR = ("http://schemas.openxmlformats.org/drawingml/2006/"
          "spreadsheetDrawing")
NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
EMU_PAR_PX = 9525
TAILLE_IMAGE_MAX = 5 * 1024 * 1024
_FORMES_PRESET = {
    "rectangle": "rect", "rectangle-arrondi": "roundRect",
    "ellipse": "ellipse", "triangle": "triangle", "losange": "diamond",
    "fleche-droite": "rightArrow", "fleche-gauche": "leftArrow",
    "fleche-haut": "upArrow", "fleche-bas": "downArrow",
    "zone-texte": "rect", "bulle": "wedgeRoundRectCallout",
}
_PRESET_FORMES = {v: k for k, v in _FORMES_PRESET.items()
                  if k != "zone-texte"}
_PRESET_FORMES["wedgeRectCallout"] = "bulle"
# Formes de la galerie (win/frontend/src/tableurFormes.ts), nommées comme
# dans Excel : un test vérifie que les deux listes sont identiques.
_FORMES_EXCEL = frozenset("""
accentCallout1 arc bentArrow bentUpArrow bevel blockArc borderCallout1
bracePair bracketPair can chevron chord circularArrow cloud
cloudCallout corner cube curvedDownArrow curvedLeftArrow
curvedRightArrow curvedUpArrow decagon diagStripe diamond dodecagon
donut doubleWave downArrow downArrowCallout ellipse ellipseRibbon
ellipseRibbon2 flowChartAlternateProcess flowChartCollate
flowChartConnector flowChartDecision flowChartDelay flowChartDisplay
flowChartDocument flowChartExtract flowChartInputOutput
flowChartInternalStorage flowChartMagneticDisk flowChartMagneticDrum
flowChartMagneticTape flowChartManualInput flowChartManualOperation
flowChartMerge flowChartMultidocument flowChartOffpageConnector
flowChartOnlineStorage flowChartOr flowChartPredefinedProcess
flowChartPreparation flowChartProcess flowChartPunchedCard
flowChartPunchedTape flowChartSort flowChartSummingJunction
flowChartTerminator foldedCorner frame halfFrame heart heptagon
hexagon homePlate horizontalScroll irregularSeal1 irregularSeal2
leftArrow leftArrowCallout leftBrace leftBracket leftRightArrow
leftRightArrowCallout leftRightUpArrow leftUpArrow lightningBolt
mathDivide mathEqual mathMinus mathMultiply mathNotEqual mathPlus moon
noSmoking notchedRightArrow octagon parallelogram pentagon pie plaque
plus quadArrow quadArrowCallout rect ribbon ribbon2 rightArrow
rightArrowCallout rightBrace rightBracket round1Rect round2DiagRect
round2SameRect roundRect rtTriangle smileyFace snip1Rect snip2DiagRect
snip2SameRect snipRoundRect star10 star12 star16 star24 star32 star4
star5 star6 star7 star8 stripedRightArrow sun teardrop trapezoid
triangle upArrow upArrowCallout upDownArrow uturnArrow verticalScroll
wave wedgeEllipseCallout wedgeRectCallout wedgeRoundRectCallout
""".split())
_TRAITS_DESSIN = {"ligne": "line", "fleche": "line", "fleche-double": "line",
                  **{f"{forme}{bout}": prst for forme, prst in (
               ("coude", "bentConnector3"), ("courbe", "curvedConnector3"))
              for bout in ("", "-fleche", "-double")}}
# Couleurs de thème Office approchées (lecture de formes Excel).
_COULEURS_THEME = ["FFFFFF", "000000", "EEECE1", "1F497D", "4F81BD",
                   "C0504D", "9BBB59", "8064A2", "4BACC6", "F79646"]


def _page_normalisee(page):
    """Réglages de page, anciens (ajuster) et nouveaux (lot 18-2 E)."""
    page = page if isinstance(page, dict) else {}
    ancien = not any(cle in page for cle in
                     ("largeurPages", "hauteurPages", "echelle"))

    def pages(cle, defaut):
        try:
            return min(20, max(0, int(page.get(cle, defaut))))
        except (TypeError, ValueError):
            return defaut

    def sauts(cle):
        valeurs = page.get(cle) or []
        return sorted({int(n) for n in valeurs
                       if str(n).lstrip("-").isdigit() and int(n) >= 2}) \
            if isinstance(valeurs, list) else []

    try:
        echelle = min(200, max(10, int(round(float(page.get("echelle")
                                                     or 100)))))
    except (TypeError, ValueError):
        echelle = 100
    return {
        "orientation": "paysage" if page.get("orientation") == "paysage"
                       else "portrait",
        "format": "A3" if page.get("format") == "A3" else "A4",
        "marges": page.get("marges") if page.get("marges") in _MARGES_POUCES
                  else "normales",
        "largeurPages": pages("largeurPages",
                              1 if ancien and page.get("ajuster") != "aucun"
                              else 0),
        "hauteurPages": pages("hauteurPages",
                              1 if ancien and page.get("ajuster") == "page"
                              else 0),
        "echelle": echelle,
        "sautsLignes": sauts("sautsLignes"),
        "sautsColonnes": sauts("sautsColonnes"),
        "numero": page.get("numero") if page.get("numero") in
                  ("simple", "complet") else "aucun",
        "numeroPosition": page.get("numeroPosition")
                          if page.get("numeroPosition") in
                          ("gauche", "droite") else "centre",
        "piedRiche": page.get("piedRiche")
                     if isinstance(page.get("piedRiche"), dict) else None,
        "centrer": bool(page.get("centrer")),
        "quadrillage": bool(page.get("quadrillage")),
    }


def _entete_pied_xml(page):
    """headerFooter : numéro simple, ou en-tête/pied riche conservé tel quel."""
    riche = page.get("piedRiche")
    if riche:
        morceaux, attrs = [], ""
        if riche.get("firstHeader") or riche.get("firstFooter"):
            attrs += ' differentFirst="1"'
        if riche.get("evenHeader") or riche.get("evenFooter"):
            attrs += ' differentOddEven="1"'
        for cle in ("oddHeader", "oddFooter", "evenHeader", "evenFooter",
                    "firstHeader", "firstFooter"):
            if riche.get(cle):
                morceaux.append(f"<{cle}>{_x(riche[cle])}</{cle}>")
        return (f"<headerFooter{attrs}>{''.join(morceaux)}</headerFooter>"
                if morceaux else "")
    if page["numero"] == "aucun":
        return ""
    position = {"gauche": "&L", "centre": "&C", "droite": "&R"}[
        page["numeroPosition"]]
    texte = "&P" if page["numero"] == "simple" else "Page &P / &N"
    return (f"<headerFooter><oddFooter>{_x(position + texte)}"
            "</oddFooter></headerFooter>")


def _sauts_xml(page):
    """rowBreaks puis colBreaks (ordre du schéma). L'id Excel est la
    ligne/colonne AVANT le saut : saut avant la ligne 10 → id 9."""
    morceaux = []
    for balise, valeurs, maxi in (("rowBreaks", page["sautsLignes"], 16383),
                                  ("colBreaks", page["sautsColonnes"],
                                   1048575)):
        if valeurs:
            brks = "".join(f'<brk id="{n - 1}" max="{maxi}" man="1"/>'
                           for n in valeurs)
            morceaux.append(f'<{balise} count="{len(valeurs)}" '
                            f'manualBreakCount="{len(valeurs)}">'
                            f"{brks}</{balise}>")
    return "".join(morceaux)


def _analyser_image(octets):
    """(extension, largeur, hauteur) ou None — contenu réel, comme
    analyser_logo de documents.py. PNG/JPEG seulement."""
    if len(octets) > TAILLE_IMAGE_MAX:
        return None
    if octets.startswith(b"\x89PNG\r\n\x1a\n") and len(octets) >= 24 \
            and octets[12:16] == b"IHDR":
        largeur, hauteur = struct.unpack(">II", octets[16:24])
        ext = "png"
    elif octets.startswith(b"\xff\xd8"):
        largeur = hauteur = None
        i = 2
        while i + 9 < len(octets):
            if octets[i] != 0xFF:
                break
            if octets[i + 1] in (0xC0, 0xC1, 0xC2):
                hauteur, largeur = struct.unpack(">HH", octets[i + 5:i + 9])
                break
            longueur = struct.unpack(">H", octets[i + 2:i + 4])[0]
            if longueur < 2:
                break
            i += 2 + longueur
        if not largeur:
            return None
        ext = "jpg"
    else:
        return None
    if not (1 <= largeur <= 20000 and 1 <= hauteur <= 20000):
        return None
    return ext, largeur, hauteur


def _remplissage_xml(couleur):
    argb = _couleur(couleur)
    if not argb:
        return "<a:noFill/>"
    return (f'<a:solidFill><a:srgbClr val="{argb[2:]}"/></a:solidFill>')


def _trait_xml(dessin, pointes=False):
    argb = _couleur(dessin.get("trait")) or "FF46648C"
    try:
        epaisseur = min(8.0, max(0.5, float(dessin.get("epaisseur") or 1.5)))
    except (TypeError, ValueError):
        epaisseur = 1.5
    pointes_xml = ""
    if pointes:
        forme = dessin.get("forme")
        # Ordre imposé par le format : headEnd avant tailEnd.
        if str(forme).endswith("-double"):
            pointes_xml += '<a:headEnd type="triangle"/>'
        if str(forme).endswith(("fleche", "-double")):
            pointes_xml += '<a:tailEnd type="triangle"/>'
    return (f'<a:ln w="{int(epaisseur * EMU_PAR_PX)}"><a:solidFill>'
            f'<a:srgbClr val="{argb[2:]}"/></a:solidFill>'
            f"{pointes_xml}</a:ln>")


def _texte_forme_xml(texte):
    paragraphes = "".join(
        '<a:p><a:pPr algn="ctr"/><a:r><a:rPr lang="fr-FR"/>'
        f"<a:t>{_x(ligne)}</a:t></a:r></a:p>"
        for ligne in str(texte).split("\n")[:12])
    return ('<xdr:txBody><a:bodyPr wrap="square" anchor="ctr">'
            "<a:normAutofit/></a:bodyPr><a:lstStyle/>"
            f"{paragraphes}</xdr:txBody>")


def _ranger(index, decalage, taille):
    """Décalage ramené dans une case existante (jamais négatif)."""
    while decalage < 0 and index > 1:
        index -= 1
        decalage += taille(index)
    return index, max(0.0, decalage)


def _couche(rotation):
    """Entre 45 et 135 degrés, Excel place une forme par son cadre couché :
    largeur et hauteur échangées autour du même centre."""
    return 45 <= rotation % 180 < 135


def _avlst_xml(reglages):
    valeurs = "".join(
        f'<a:gd name="{nom}" fmla="{formule}"/>'
        for nom, formule in (reglages.items()
                             if isinstance(reglages, dict) else ())
        if re.fullmatch(r"adj\d?", str(nom))
        and re.fullmatch(r"val -?\d{1,9}", str(formule)))
    return f"<a:avLst>{valeurs}</a:avLst>" if valeurs else "<a:avLst/>"


def _dessin_xml(dessin, numero, medias, relations_dessin, tailles=None):
    """Un ancrage DrawingML. medias/relations_dessin sont complétés
    pour les images (fichier média + relation du dessin)."""
    try:
        colonne = max(1, int(dessin.get("colonne") or 1))
        ligne = max(1, int(dessin.get("ligne") or 1))
        dx = float(dessin.get("dx") or 0)
        rotation = float(dessin.get("rotation") or 0) % 360
        dy = float(dessin.get("dy") or 0)
        largeur = min(4000.0, max(8.0, float(dessin.get("largeur") or 100)))
        hauteur = min(4000.0, max(1.0, float(dessin.get("hauteur") or 60)))
    except (TypeError, ValueError):
        raise ErreurXlsx("dessin illisible (position ou taille)")
    if dessin.get("forme") in ("ligne", "fleche", "fleche-double"):
        # Trait horizontal au milieu de son cadre : avec une hauteur, Excel
        # le dessinerait en diagonale.
        dy, hauteur = dy + hauteur / 2, 0
    cx, cy = int(largeur * EMU_PAR_PX), int(hauteur * EMU_PAR_PX)
    ax, ay = cx, cy
    if _couche(rotation):
        dx, dy = dx + (largeur - hauteur) / 2, dy + (hauteur - largeur) / 2
        ax, ay = cy, cx
    taille_col, taille_ligne = tailles or (lambda c: 112, lambda l: 24)
    colonne, dx = _ranger(colonne, dx, taille_col)
    ligne, dy = _ranger(ligne, dy, taille_ligne)
    ancre = (f"<xdr:from><xdr:col>{colonne - 1}</xdr:col>"
             f"<xdr:colOff>{int(dx * EMU_PAR_PX)}</xdr:colOff>"
             f"<xdr:row>{ligne - 1}</xdr:row>"
             f"<xdr:rowOff>{int(dy * EMU_PAR_PX)}</xdr:rowOff></xdr:from>"
             f'<xdr:ext cx="{ax}" cy="{ay}"/>')
    orientation = (f' rot="{round(rotation * 60000)}"' if rotation else "") \
        + (' flipH="1"' if dessin.get("miroirH") else "") \
        + (' flipV="1"' if dessin.get("miroirV") else "")
    xfrm = (f'<a:xfrm{orientation}><a:off x="0" y="0"/>'
            f'<a:ext cx="{cx}" cy="{cy}"/></a:xfrm>')
    identifiant = numero + 1
    if dessin.get("type") == "image":
        image = str(dessin.get("image") or "")
        m = re.fullmatch(r"data:image/(png|jpeg);base64,([A-Za-z0-9+/=]+)",
                         image)
        if not m:
            raise ErreurXlsx("image illisible : PNG ou JPEG seulement")
        try:
            octets = base64.b64decode(m.group(2), validate=True)
        except Exception:
            raise ErreurXlsx("image illisible (données abîmées)")
        info = _analyser_image(octets)
        if info is None:
            raise ErreurXlsx("image refusée : vrai PNG ou JPEG, 5 Mo au plus")
        ext = info[0]
        nom_media = f"xl/media/image{len(medias) + 1}.{ext}"
        medias[nom_media] = octets
        rid = f"rId{len(relations_dessin) + 1}"
        relations_dessin.append(
            (rid, f"{NS_R}/image", f"../media/{nom_media.rsplit('/', 1)[1]}"))
        corps = (
            f"<xdr:pic><xdr:nvPicPr>"
            f'<xdr:cNvPr id="{identifiant}" name="Image {numero}"/>'
            '<xdr:cNvPicPr><a:picLocks noChangeAspect="1"/></xdr:cNvPicPr>'
            "</xdr:nvPicPr>"
            f'<xdr:blipFill><a:blip r:embed="{rid}"/>'
            "<a:stretch><a:fillRect/></a:stretch></xdr:blipFill>"
            f"<xdr:spPr>{xfrm}"
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
            "</xdr:spPr></xdr:pic>")
    elif dessin.get("type") == "forme" and (
            dessin.get("forme") in _FORMES_PRESET
            or dessin.get("forme") in _TRAITS_DESSIN
            or dessin.get("forme") in _FORMES_EXCEL):
        forme = dessin["forme"]
        reglages = _avlst_xml(dessin.get("reglages"))
        if forme in _TRAITS_DESSIN:
            corps = (
                f"<xdr:cxnSp><xdr:nvCxnSpPr>"
                f'<xdr:cNvPr id="{identifiant}" name="Trait {numero}"/>'
                "<xdr:cNvCxnSpPr/></xdr:nvCxnSpPr>"
                f"<xdr:spPr>{xfrm}"
                f'<a:prstGeom prst="{_TRAITS_DESSIN[forme]}">{reglages}'
                "</a:prstGeom>"
                f"{_trait_xml(dessin, pointes=True)}</xdr:spPr></xdr:cxnSp>")
        else:
            txbox = ' txBox="1"' if forme == "zone-texte" else ""
            texte = _texte_forme_xml(dessin["texte"]) \
                if str(dessin.get("texte") or "").strip() else ""
            corps = (
                f"<xdr:sp><xdr:nvSpPr>"
                f'<xdr:cNvPr id="{identifiant}" name="Forme {numero}"/>'
                f"<xdr:cNvSpPr{txbox}/></xdr:nvSpPr>"
                f"<xdr:spPr>{xfrm}"
                f'<a:prstGeom prst="{_FORMES_PRESET.get(forme, forme)}">'
                f"{reglages}</a:prstGeom>"
                f"{_remplissage_xml(dessin.get('fond'))}"
                f"{_trait_xml(dessin)}</xdr:spPr>{texte}</xdr:sp>")
    else:
        raise ErreurXlsx("dessin inconnu : image ou forme de la liste")
    return (f'<xdr:oneCellAnchor>{ancre}{corps}'
            "<xdr:clientData/></xdr:oneCellAnchor>")


def _tailles(feuille):
    """(largeur d'une colonne, hauteur d'une ligne), en pixels."""
    largeurs = feuille.get("largeurs") or {}
    hauteurs = feuille.get("hauteurs") or {}

    def colonne(c):
        unites = largeurs.get(_colonne_lettres(c))
        return unites * 7 + 5 if unites else 112

    def ligne(l):
        points = hauteurs.get(l)
        return points * 4 / 3 if points else 24
    return colonne, ligne


def _dessins_xml(feuille, medias):
    """→ (xml du dessin ou "", relations du dessin)."""
    dessins = feuille.get("dessins") or []
    if not isinstance(dessins, list):
        raise ErreurXlsx("dessins illisibles")
    if len(dessins) > 500:
        raise ErreurXlsx("trop de dessins sur une feuille (500 au plus)")
    if not dessins:
        return "", []
    relations = []
    ancrages = "".join(
        _dessin_xml(d, i + 1, medias, relations, _tailles(feuille))
        for i, d in enumerate(sorted(
            dessins, key=lambda d: (d.get("plan") or 0)
            if isinstance(d, dict) else 0)))
    xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
           f'<xdr:wsDr xmlns:xdr="{NS_XDR}" xmlns:a="{NS_A}" '
           f'xmlns:r="{NS_R}">{ancrages}</xdr:wsDr>')
    return xml, relations

def ecrire_classeur(feuilles):
    """feuilles : [feuille, …] (format en tête du module) → octets .xlsx."""
    if not feuilles:
        raise ErreurXlsx("classeur sans feuille")
    chaines, index_chaines = [], {}
    references_chaines = [0]

    def chaine_id(texte):
        references_chaines[0] += 1
        if texte not in index_chaines:
            index_chaines[texte] = len(chaines)
            chaines.append(texte)
        return index_chaines[texte]

    styles = _Styles()
    feuilles_xml, notes_feuilles = [], []
    dessins_feuilles, relations_feuilles, medias = [], [], {}
    for feuille in feuilles:
        cellules = _cellules_feuille(feuille)
        hauteurs = {}
        for cle, valeur in (feuille.get("hauteurs") or {}).items():
            if str(cle).isdigit() and valeur:
                hauteurs[int(cle)] = float(valeur)
        lignes = {}
        max_colonne = max_ligne = 0
        for (c, r), cellule in sorted(cellules.items(),
                                      key=lambda p: (p[0][1], p[0][0])):
            valeur = cellule.get("v")
            formule = cellule.get("f")
            erreur = cellule.get("erreur")
            if erreur is None and formule and valeur in ERREURS_EXCEL:
                erreur = valeur
            if valeur in (None, "") and not formule and not erreur \
                    and not _a_un_style(cellule):
                continue
            max_colonne = max(max_colonne, c)
            max_ligne = max(max_ligne, r)
            ref = f"{_colonne_lettres(c)}{r}"
            style = styles.style_id(cellule)
            attrs = f' r="{ref}"' + (f' s="{style}"' if style else "")
            f_xml = f"<f>{_x(formule)}</f>" if formule else ""
            if erreur:
                xml = f'<c{attrs} t="e">{f_xml}<v>{_x(erreur)}</v></c>'
            elif isinstance(valeur, bool):
                xml = (f'<c{attrs} t="b">{f_xml}'
                       f"<v>{1 if valeur else 0}</v></c>")
            elif isinstance(valeur, (datetime.date, datetime.datetime)) \
                    and not formule:
                serie = _serie_date(valeur)
                xml = f"<c{attrs}><v>{serie}</v></c>"
            elif isinstance(valeur, (int, float)):
                xml = f"<c{attrs}>{f_xml}<v>{valeur!r}</v></c>"
            elif formule:
                if valeur in (None, ""):
                    # Pas de dernière valeur : Excel calculera à
                    # l'ouverture (fullCalcOnLoad dans le classeur).
                    xml = f"<c{attrs}>{f_xml}</c>"
                else:
                    xml = (f'<c{attrs} t="str">{f_xml}'
                           f"<v>{_x(valeur)}</v></c>")
            elif valeur in (None, ""):
                xml = f"<c{attrs}/>"          # cellule vide mais stylée
            else:
                xml = (f'<c{attrs} t="s">'
                       f"<v>{chaine_id(str(valeur))}</v></c>")
            lignes.setdefault(r, []).append(xml)
        lignes_xml = []
        for r in sorted(set(lignes) | set(hauteurs)):
            attrs = f' r="{r}"'
            if r in hauteurs:
                attrs += f' ht="{hauteurs[r]}" customHeight="1"'
            lignes_xml.append(
                f"<row{attrs}>{''.join(lignes.get(r, []))}</row>")
        largeurs = _largeurs(feuille)
        cols = ""
        if largeurs:
            cols = "<cols>" + "".join(
                f'<col min="{c}" max="{c}" width="{largeurs[c]}" '
                f'customWidth="1"/>' for c in sorted(largeurs)) + "</cols>"
        # Vues + volet figé (lignes et/ou colonnes).
        figer = int(feuille.get("figer") or 0)
        figer_col = feuille.get("figer_colonne") or 0
        figer_col = 1 if figer_col is True else int(figer_col)
        vues = "<sheetViews><sheetView"
        if feuille.get("quadrillage") is False:
            vues += ' showGridLines="0"'
        vues += ' workbookViewId="0">'
        if figer or figer_col:
            if figer and figer_col:
                actif = "bottomRight"
            elif figer:
                actif = "bottomLeft"
            else:
                actif = "topRight"
            splits = ""
            if figer_col:
                splits += f' xSplit="{figer_col}"'
            if figer:
                splits += f' ySplit="{figer}"'
            coin = f"{_colonne_lettres(figer_col + 1)}{figer + 1}"
            vues += (f"<pane{splits} topLeftCell=\"{coin}\" "
                     f'activePane="{actif}" state="frozen"/>')
            if figer_col:
                vues += '<selection pane="topRight" activeCell="'
                vues += f'{_colonne_lettres(figer_col + 1)}1" sqref="'
                vues += f'{_colonne_lettres(figer_col + 1)}1"/>'
            if figer:
                vues += (f'<selection pane="bottomLeft" '
                         f'activeCell="A{figer + 1}" sqref="A{figer + 1}"/>')
            if figer and figer_col:
                vues += (f'<selection pane="bottomRight" '
                         f'activeCell="{coin}" sqref="{coin}"/>')
        vues += "</sheetView></sheetViews>"
        # Filtre automatique puis fusions : ordre CT_Worksheet officiel
        # (autoFilter AVANT mergeCells).
        filtre_xml = ""
        filtre = feuille.get("filtre")
        if filtre:
            if isinstance(filtre, str) and _plage(filtre):
                plage = _plage(filtre)[0]
            elif max_colonne and max_ligne:
                plage = f"A1:{_colonne_lettres(max_colonne)}{max_ligne}"
            else:
                plage = None
            if plage:
                filtre_xml = f'<autoFilter ref="{plage}"/>'
        fusions = []
        for fusion in feuille.get("fusions") or []:
            normale = _plage(fusion)
            if normale is None:
                raise ErreurXlsx(f"fusion illisible : {fusion}")
            fusions.append(normale[0])
        fusions_xml = ""
        if fusions:
            fusions_xml = (f'<mergeCells count="{len(fusions)}">'
                           + "".join(f'<mergeCell ref="{f}"/>'
                                     for f in fusions)
                           + "</mergeCells>")
        dimension = ""
        if max_colonne and max_ligne:
            dimension = (f'<dimension ref="A1:'
                         f'{_colonne_lettres(max_colonne)}{max_ligne}"/>')
        page = feuille.get("page") if isinstance(feuille.get("page"), dict) \
            else {}
        page_norm = _page_normalisee(page) if page else None
        ajuste_pages = bool(page_norm and (page_norm["largeurPages"]
                                           or page_norm["hauteurPages"]))
        proprietes = ('<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>'
                      if ajuste_pages else "")
        protection = '<sheetProtection sheet="1"/>' \
            if feuille.get("protegee") else ""
        listes = []
        for liste in feuille.get("listes") or []:
            plage_l = str((liste or {}).get("plage") or "")
            normale = _plage(plage_l) or _plage(f"{plage_l}:{plage_l}")
            choix = ",".join(str(v) for v in (liste or {}).get("valeurs") or [])
            if normale is None or not choix or len(choix) > 255:
                raise ErreurXlsx("liste de choix illisible ou trop longue "
                                 "(255 caractères au plus)")
            guillemets = choix.replace('"', '""')
            listes.append(
                '<dataValidation type="list" allowBlank="1" '
                f'showErrorMessage="1" sqref="{normale[0]}"><formula1>'
                f'"{_x(guillemets)}"</formula1></dataValidation>')
        validations = (f'<dataValidations count="{len(listes)}">'
                       f"{''.join(listes)}</dataValidations>"
                       if listes else "")
        impression = ""
        if page_norm:
            options = (' horizontalCentered="1"'
                       if page_norm["centrer"] else "") \
                + (' gridLines="1"' if page_norm["quadrillage"] else "")
            if options:
                impression += f"<printOptions{options}/>"
            m = _MARGES_POUCES[page_norm["marges"]]
            impression += (f'<pageMargins left="{m}" right="{m}" top="{m}" '
                           f'bottom="{m}" header="0.3" footer="0.3"/>')
            # Ordre du schéma : printOptions, pageMargins, pageSetup,
            # headerFooter, rowBreaks, colBreaks, puis drawing.
            if ajuste_pages:
                taille = (f' fitToWidth="{page_norm["largeurPages"]}"'
                          f' fitToHeight="{page_norm["hauteurPages"]}"')
            elif page_norm["echelle"] != 100:
                taille = f' scale="{page_norm["echelle"]}"'
            else:
                taille = ""
            impression += (
                f'<pageSetup paperSize="'
                f'{8 if page_norm["format"] == "A3" else 9}"{taille}'
                ' orientation="' + ("landscape"
                                    if page_norm["orientation"] == "paysage"
                                    else "portrait") + '"/>')
            impression += _entete_pied_xml(page_norm)
            impression += _sauts_xml(page_norm)
        notes = {position: str(cellule["note"]) for position, cellule
                 in sorted(cellules.items(), key=lambda x: (x[0][1], x[0][0]))
                 if cellule.get("note")}
        notes_feuilles.append(notes)
        dessin_xml, relations_dessin = _dessins_xml(feuille, medias)
        dessins_feuilles.append((dessin_xml, relations_dessin))
        relations = []
        if notes:
            relations += [("rId1", f"{NS_R}/vmlDrawing",
                           f"../drawings/vmlDrawing{len(feuilles_xml) + 1}.vml"),
                          ("rId2", f"{NS_R}/comments",
                           f"../comments{len(feuilles_xml) + 1}.xml")]
        dessin = ""
        if dessin_xml:
            rid = f"rId{len(relations) + 1}"
            relations.append((rid, f"{NS_R}/drawing",
                              f"../drawings/drawing{len(feuilles_xml) + 1}.xml"))
            dessin = f'<drawing r:id="{rid}"/>'
        if notes:
            dessin += '<legacyDrawing r:id="rId1"/>'
        relations_feuilles.append(relations)
        feuilles_xml.append(
            f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            f'<worksheet xmlns="{NS}" xmlns:r="{NS_R}">'
            f"{proprietes}{dimension}{vues}"
            f'<sheetFormatPr defaultRowHeight="15"/>{cols}'
            f'<sheetData>{"".join(lignes_xml)}</sheetData>'
            f"{protection}{filtre_xml}{fusions_xml}{validations}"
            f"{impression}{dessin}</worksheet>")

    noms, vus = [], set()
    for feuille in feuilles:
        nom = re.sub(r"[\[\]:*?/\\]", "-",
                     str(feuille.get("nom") or "Feuille")).strip()[:31] \
            or "Feuille"
        base, suffixe = nom, 2
        while nom.lower() in vus:
            marque = f" ({suffixe})"
            nom = base[:31 - len(marque)] + marque
            suffixe += 1
        vus.add(nom.lower())
        noms.append(nom)
    definis = []
    for i, (feuille, nom) in enumerate(zip(feuilles, noms)):
        page = feuille.get("page")
        if not isinstance(page, dict):
            continue
        cite = _x("'" + nom.replace("'", "''") + "'")
        zone = _plage(page.get("zone")) if page.get("zone") else None
        if zone:
            absolue = re.sub(r"([A-Z]+)(\d+)", r"$\1$\2", zone[0])
            definis.append(f'<definedName name="_xlnm.Print_Area" '
                           f'localSheetId="{i}">{cite}!{absolue}</definedName>')
        if page.get("titres"):
            definis.append(f'<definedName name="_xlnm.Print_Titles" '
                           f'localSheetId="{i}">{cite}!$1:$1</definedName>')
    workbook = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        f'<workbook xmlns="{NS}" xmlns:r="{NS_R}"><sheets>'
        + "".join(f'<sheet name="{_x(nom)}" sheetId="{i}" r:id="rId{i}"/>'
                  for i, nom in enumerate(noms, 1))
        + "</sheets>"
        + (f"<definedNames>{''.join(definis)}</definedNames>"
           if definis else "")
        + '<calcPr fullCalcOnLoad="1"/></workbook>')
    rels_wb = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/'
        '2006/relationships">'
        + "".join(
            f'<Relationship Id="rId{i}" Type="{NS_R}/worksheet" '
            f'Target="worksheets/sheet{i}.xml"/>'
            for i in range(1, len(noms) + 1))
        + f'<Relationship Id="rId{len(noms) + 1}" Type="{NS_R}/styles" '
          'Target="styles.xml"/>'
        + (f'<Relationship Id="rId{len(noms) + 2}" '
           f'Type="{NS_R}/sharedStrings" Target="sharedStrings.xml"/>'
           if chaines else "")
        + "</Relationships>")
    shared = ""
    if chaines:
        shared = (
            f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            f'<sst xmlns="{NS}" count="{references_chaines[0]}" '
            f'uniqueCount="{len(chaines)}">'
            + "".join(f'<si><t xml:space="preserve">{_x(c)}</t></si>'
                      for c in chaines)
            + "</sst>")
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/'
        'content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats'
        '-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        + ('<Default Extension="vml" ContentType="application/vnd.'
           'openxmlformats-officedocument.vmlDrawing"/>'
           if any(notes_feuilles) else "")
        + ('<Default Extension="png" ContentType="image/png"/>'
           if any(n.endswith(".png") for n in medias) else "")
        + ('<Default Extension="jpg" ContentType="image/jpeg"/>'
           if any(n.endswith(".jpg") for n in medias) else "")
        + "".join(
            f'<Override PartName="/xl/drawings/drawing{i}.xml" ContentType='
            '"application/vnd.openxmlformats-officedocument.drawing+xml"/>'
            for i, (xml_d, _r) in enumerate(dessins_feuilles, 1) if xml_d)
        + "".join(
            f'<Override PartName="/xl/comments{i}.xml" ContentType='
            '"application/vnd.openxmlformats-officedocument.spreadsheetml.'
            'comments+xml"/>'
            for i, n in enumerate(notes_feuilles, 1) if n)
        +
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.'
        'openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        + "".join(
            f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.'
            'spreadsheetml.worksheet+xml"/>'
            for i in range(1, len(noms) + 1))
        + '<Override PartName="/xl/styles.xml" ContentType="application/vnd.'
          'openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        + ('<Override PartName="/xl/sharedStrings.xml" ContentType='
           '"application/vnd.openxmlformats-officedocument.spreadsheetml.'
           'sharedStrings+xml"/>' if chaines else "")
        + "</Types>")
    racine_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/'
        '2006/relationships">'
        f'<Relationship Id="rId1" Type="{NS_R}/officeDocument" '
        'Target="xl/workbook.xml"/></Relationships>')
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", racine_rels)
        z.writestr("xl/workbook.xml", workbook)
        z.writestr("xl/_rels/workbook.xml.rels", rels_wb)
        z.writestr("xl/styles.xml", styles.xml())
        if chaines:
            z.writestr("xl/sharedStrings.xml", shared)
        for nom_media, octets in medias.items():
            z.writestr(nom_media, octets)
        for i, xml in enumerate(feuilles_xml, 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", xml)
            if relations_feuilles[i - 1]:
                paquet = ("http://schemas.openxmlformats.org/package/2006/"
                          "relationships")
                z.writestr(
                    f"xl/worksheets/_rels/sheet{i}.xml.rels",
                    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                    f'<Relationships xmlns="{paquet}">'
                    + "".join(f'<Relationship Id="{rid}" Type="{genre}" '
                              f'Target="{cible}"/>'
                              for rid, genre, cible
                              in relations_feuilles[i - 1])
                    + "</Relationships>")
            dessin_xml, relations_dessin = dessins_feuilles[i - 1]
            if dessin_xml:
                z.writestr(f"xl/drawings/drawing{i}.xml", dessin_xml)
                if relations_dessin:
                    paquet = ("http://schemas.openxmlformats.org/package/"
                              "2006/relationships")
                    z.writestr(
                        f"xl/drawings/_rels/drawing{i}.xml.rels",
                        '<?xml version="1.0" encoding="UTF-8" '
                        'standalone="yes"?>\n'
                        f'<Relationships xmlns="{paquet}">'
                        + "".join(f'<Relationship Id="{rid}" Type="{genre}" '
                                  f'Target="{cible}"/>'
                                  for rid, genre, cible in relations_dessin)
                        + "</Relationships>")
            if notes_feuilles[i - 1]:
                _ecrire_notes(z, i, notes_feuilles[i - 1])
    return tampon.getvalue()


def _ecrire_notes(z, i, notes):
    """Commentaires Excel : le texte et sa petite fenêtre (VML, imposée
    par le format). Les relations de la feuille sont écrites par
    ecrire_classeur (commentaires + dessin partagent le même fichier)."""
    z.writestr(
        f"xl/comments{i}.xml",
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        f'<comments xmlns="{NS}"><authors><author>MarexGen</author></authors>'
        "<commentList>" + "".join(
            f'<comment ref="{_colonne_lettres(c)}{r}" authorId="0"><text><r>'
            f'<t xml:space="preserve">{_x(texte)}</t></r></text></comment>'
            for (c, r), texte in notes.items())
        + "</commentList></comments>")
    formes = "".join(
        f'<v:shape id="_x0000_s{1024 * i + n}" type="#_x0000_t202" '
        'style="position:absolute;width:160pt;height:70pt;visibility:hidden" '
        'fillcolor="#ffffe1" o:insetmode="auto"><v:fill color2="#ffffe1"/>'
        '<v:textbox/><x:ClientData ObjectType="Note"><x:MoveWithCells/>'
        f"<x:SizeWithCells/><x:Anchor>{c}, 12, {r - 1}, 4, {c + 2}, 60, "
        f"{r + 3}, 8</x:Anchor><x:AutoFill>False</x:AutoFill>"
        f"<x:Row>{r - 1}</x:Row><x:Column>{c - 1}</x:Column></x:ClientData>"
        "</v:shape>" for n, (c, r) in enumerate(notes, 1))
    z.writestr(
        f"xl/drawings/vmlDrawing{i}.vml",
        '<xml xmlns:v="urn:schemas-microsoft-com:vml" '
        'xmlns:o="urn:schemas-microsoft-com:office:office" '
        'xmlns:x="urn:schemas-microsoft-com:office:excel">'
        '<o:shapelayout v:ext="edit"><o:idmap v:ext="edit" '
        f'data="{i}"/></o:shapelayout><v:shapetype id="_x0000_t202" '
        'coordsize="21600,21600" o:spt="202" '
        'path="m,l,21600r21600,l21600,xe"><v:stroke joinstyle="miter"/>'
        '<v:path gradientshapeok="t" o:connecttype="rect"/></v:shapetype>'
        f"{formes}</xml>")


def _serie_date(valeur):
    """date/datetime → numéro de série Excel (base 1899-12-30)."""
    origine = datetime.datetime(1899, 12, 30)
    if isinstance(valeur, datetime.datetime):
        return (valeur - origine).total_seconds() / 86400
    return (valeur - origine.date()).days


# ── lecture ─────────────────────────────────────────────────────────────────
def _xml_protege(octets, nom):
    if b"<!DOCTYPE" in octets or b"<!ENTITY" in octets:
        raise ErreurXlsx(f"{nom} : entité XML refusée")
    try:
        return ET.fromstring(octets)
    except ET.ParseError:
        raise ErreurXlsx(f"{nom} illisible")


# Éléments présents dans un .xlsx mais non gardés par le tableur :
# (préfixe ou nom d'entrée dans l'archive, avertissement en français).
_NON_GARDES = (
    ("xl/charts/", "Graphiques non gardés : ils ne seront pas dans la copie."),
    ("xl/pivotTables/", "Tableaux croisés dynamiques non gardés : seules "
                        "les valeurs affichées sont reprises."),
    ("xl/pivotCache/", "Tableaux croisés dynamiques non gardés : seules "
                       "les valeurs affichées sont reprises."),
    ("xl/embeddings/", "Objets incorporés non gardés : ils ne seront pas "
                       "dans la copie."),
    ("xl/externalLinks/", "Liens vers d'autres classeurs non gardés : "
                          "seules les dernières valeurs sont reprises."),
    ("xl/tables/", "Tableaux structurés Excel non gardés tels quels : "
                   "les cellules et leurs valeurs sont reprises."),
)


def _avertissements(noms):
    avertissements = []
    # Le dessin VML d'un commentaire n'est pas une image perdue.
    noms = {n for n in noms if not n.endswith(".vml")
            and "/vmlDrawing" not in n}
    for prefixe, message in _NON_GARDES:
        if any(n.startswith(prefixe) for n in noms) \
                and message not in avertissements:
            avertissements.append(message)
    if any(n.endswith("vbaProject.bin") for n in noms):
        avertissements.append(
            "Macros non gardées (et jamais exécutées) : la copie sera un "
            ".xlsx sans macro.")
    return avertissements


# Formats qu'Excel désigne par un simple numéro.
_CODES_INTEGRES = {
    "1": "0", "2": "0.00", "3": "#,##0", "4": "#,##0.00", "9": "0%",
    "10": "0.00%", "18": "h:mm AM/PM", "19": "h:mm:ss AM/PM", "20": "h:mm",
    "21": "h:mm:ss", "22": "dd/mm/yyyy hh:mm", "45": "mm:ss",
    "46": "[h]:mm:ss", "47": "mm:ss.0"}


def _fmt_lu(fmt_id, code):
    """numFmtId + code → nom de format du module, code libre, ou None."""
    if fmt_id in ("0", None, ""):
        return None
    # Heures et durées avant les dates : dans « [h]:mm », mm veut dire minutes.
    nu = re.sub(r'"[^"]*"|\\.|\[\$[^\]]*\]', "",
                code or _CODES_INTEGRES.get(fmt_id, "")).lower()
    if re.search(r"\[(h+|m+|s+)\]", nu):
        return "duree"
    if re.search(r"h|s", nu) and re.search(r"m|h", nu) \
            and not re.search(r"d|y|j|a{2}|[#]|standard|general|rouge|red",
                              nu):
        return "heure"
    if fmt_id == "49" or code == FMT_TEXTE:
        return "texte"
    if code and "F CFA" in code:
        return "montant"
    if fmt_id in ("9", "10") or (code and "%" in code):
        return "pourcentage"
    if fmt_id in {str(n) for n in range(14, 23)} | {"45", "46", "47"} \
            or (code and re.search(r"(^|[^a-z])(dd|mm|yyyy|yy)([^a-z]|$)",
                                   code.lower())):
        return "date"
    if code == FMT_NOMBRE or fmt_id in ("1", "2", "3", "4", "11", "12",
                                        "13", "37", "38", "39", "40"):
        return "nombre"
    if code:
        return code                      # format libre : repris tel quel
    return None


def _lire_styles(brut):
    """→ [dict style par xf] : fmt, gras, italique, couleur, fond,
    bordure, alignement, retour (clés présentes seulement si actives)."""
    if brut is None:
        return []
    racine = _xml_protege(brut, "styles")
    codes = {}
    for fmt in racine.iter(f"{{{NS}}}numFmt"):
        codes[fmt.get("numFmtId")] = fmt.get("formatCode") or ""
    polices = []
    bloc = racine.find(f"{{{NS}}}fonts")
    if bloc is not None:
        for police in bloc.findall(f"{{{NS}}}font"):
            info = {}
            if police.find(f"{{{NS}}}b") is not None:
                info["gras"] = True
            if police.find(f"{{{NS}}}i") is not None:
                info["italique"] = True
            couleur = police.find(f"{{{NS}}}color")
            rgb = couleur.get("rgb") if couleur is not None else None
            if rgb and re.fullmatch(r"[0-9A-Fa-f]{8}", rgb) \
                    and rgb.upper() != "FF000000":
                info["couleur"] = rgb[2:].upper()
            for balise, cle in (("u", "souligne"), ("strike", "barre")):
                trouve = police.find(f"{{{NS}}}{balise}")
                if trouve is not None and trouve.get("val") not in (
                        "0", "false", "none"):
                    info[cle] = True
            nom = police.find(f"{{{NS}}}name")
            if nom is not None and nom.get("val") not in (None, "Calibri",
                                                          "Aptos Narrow"):
                info["police"] = nom.get("val")[:60]
            taille = police.find(f"{{{NS}}}sz")
            try:
                points = float(taille.get("val")) if taille is not None else 11
            except (TypeError, ValueError):
                points = 11
            if points != 11 and 6 <= points <= 96:
                info["taille"] = int(points) if points == int(points) \
                    else points
            polices.append(info)
    fonds = []
    bloc = racine.find(f"{{{NS}}}fills")
    if bloc is not None:
        for fond in bloc.findall(f"{{{NS}}}fill"):
            info = {}
            motif = fond.find(f"{{{NS}}}patternFill")
            if motif is not None and motif.get("patternType") == "solid":
                avant = motif.find(f"{{{NS}}}fgColor")
                rgb = avant.get("rgb") if avant is not None else None
                if rgb and re.fullmatch(r"[0-9A-Fa-f]{8}", rgb):
                    info["fond"] = rgb[2:].upper()
            fonds.append(info)
    bordures = []
    bloc = racine.find(f"{{{NS}}}borders")
    if bloc is not None:
        for bordure in bloc.findall(f"{{{NS}}}border"):
            cotes = {}
            for cle, nom in _COTES:
                cote = bordure.find(f"{{{NS}}}{nom}")
                trait = cote.get("style") if cote is not None else None
                if not trait or trait == "none":
                    continue
                cotes[cle] = {"s": "double" if trait == "double" else "epais"
                              if trait.startswith(("medium", "thick"))
                              else "fin"}
                couleur = cote.find(f"{{{NS}}}color")
                rgb = couleur.get("rgb") if couleur is not None else None
                if rgb and re.fullmatch(r"[0-9A-Fa-f]{8}", rgb) \
                        and rgb.upper() != "FF000000":
                    cotes[cle]["c"] = "#" + rgb[2:].upper()
            if len(cotes) == 4 and all(c == {"s": "fin"}
                                       for c in cotes.values()):
                bordures.append({"bordure": True})
            else:
                bordures.append({"bordures": cotes} if cotes else {})
    styles = []
    bloc = racine.find(f"{{{NS}}}cellXfs")
    if bloc is not None:
        for xf in bloc.findall(f"{{{NS}}}xf"):
            info = {}
            fmt_id = xf.get("numFmtId") or "0"
            fmt = _fmt_lu(fmt_id, codes.get(fmt_id, ""))
            if fmt:
                info["fmt"] = fmt
                exact = codes.get(fmt_id) or _CODES_INTEGRES.get(fmt_id)
                if exact and fmt in FORMATS_NOMMES and fmt != "texte" \
                        and exact != FORMATS_NOMMES[fmt]:
                    info["codeExcel"] = exact
            for attribut, source in (("fontId", polices),
                                     ("fillId", fonds),
                                     ("borderId", bordures)):
                try:
                    info.update(source[int(xf.get(attribut) or 0)])
                except (ValueError, IndexError):
                    pass
            alignement = xf.find(f"{{{NS}}}alignment")
            if alignement is not None:
                horiz = ALIGNEMENTS_INVERSES.get(
                    alignement.get("horizontal"))
                if horiz and horiz != "gauche":
                    info["alignement"] = horiz
                elif horiz == "gauche" and alignement.get("wrapText") \
                        in ("1", "true"):
                    info["alignement"] = horiz
                if alignement.get("wrapText") in ("1", "true"):
                    info["retour"] = True
                if alignement.get("vertical") == "top":
                    info["vertical"] = "haut"
            styles.append(info)
    return styles


def lire_classeur(octets):
    """→ [feuille, …] (format en tête du module, compatible patch A)."""
    return lire_classeur_complet(octets)["feuilles"]


def pertes_possibles(octets):
    """Ce que l'on ne sait pas réécrire et qui n'empêche pas de travailler :
    montré avant d'enregistrer dans le fichier d'origine."""
    motifs = ((b"<conditionalFormatting", "mise en forme conditionnelle"),
              (b"<hyperlink ", "liens cliquables"),
              (b' hidden="1"', "lignes, colonnes ou feuilles masquées"),
              (b'state="hidden"', "lignes, colonnes ou feuilles masquées"),
              (b'ySplit="', "lignes figées après la première"))
    trouves = []
    with zipfile.ZipFile(io.BytesIO(octets)) as archive:
        for nom in archive.namelist():
            if nom == "xl/workbook.xml" or re.fullmatch(
                    r"xl/worksheets/[^/]+\.xml", nom):
                contenu = archive.read(nom)
                trouves += [texte for motif, texte in motifs
                            if motif in contenu and texte not in trouves
                            and not (b"ySplit" in motif
                                     and b'ySplit="1"' in contenu)]
    return trouves


def lire_classeur_complet(octets):
    """→ {"feuilles": […], "avertissements": [str, …]}."""
    if len(octets) > TAILLE_MAX:
        raise ErreurXlsx("fichier Excel trop grand (20 Mo au plus)")
    try:
        archive = zipfile.ZipFile(io.BytesIO(octets))
    except zipfile.BadZipFile:
        raise ErreurXlsx("fichier Excel illisible (pas un .xlsx)")
    infos = archive.infolist()
    if len(infos) > ENTREES_MAX:
        raise ErreurXlsx("archive Excel suspecte (trop de fichiers)")
    if sum(i.file_size for i in infos) > DECOMPRESSE_MAX:
        raise ErreurXlsx("archive Excel suspecte (taille décompressée)")
    noms = set(archive.namelist())
    avertissements = _avertissements(noms)

    def lire(nom):
        if nom not in noms:
            return None
        return archive.read(nom)

    chaines = []
    brut = lire("xl/sharedStrings.xml")
    if brut is not None:
        racine = _xml_protege(brut, "chaînes partagées")
        for si in racine.findall(f"{{{NS}}}si"):
            chaines.append("".join(t.text or "" for t in si.iter(f"{{{NS}}}t")))
    styles = _lire_styles(lire("xl/styles.xml"))
    brut = lire("xl/workbook.xml")
    if brut is None:
        raise ErreurXlsx("classeur illisible (workbook absent)")
    classeur = _xml_protege(brut, "classeur")
    rels = {}
    brut = lire("xl/_rels/workbook.xml.rels")
    if brut is not None:
        racine = _xml_protege(brut, "relations")
        for rel in racine:
            rels[rel.get("Id")] = rel.get("Target") or ""
    feuilles = []
    for feuille in classeur.iter(f"{{{NS}}}sheet"):
        nom = feuille.get("name") or "Feuille"
        cible = rels.get(feuille.get(f"{{{NS_R}}}id"), "")
        if cible.startswith("/"):
            chemin = cible.lstrip("/")
        elif cible.startswith("xl/"):
            chemin = cible
        else:
            chemin = "xl/" + cible
        brut = lire(chemin)
        if brut is None:
            feuilles.append({"nom": nom, "lignes": []})
            continue
        racine = _xml_protege(brut, f"feuille {nom}")
        resultat = {"nom": nom}
        # Volet figé.
        volet = racine.find(f"{{{NS}}}sheetViews/{{{NS}}}sheetView/"
                            f"{{{NS}}}pane")
        if volet is not None and volet.get("state") == "frozen":
            if volet.get("ySplit"):
                resultat["figer"] = int(float(volet.get("ySplit")))
            if volet.get("xSplit"):
                resultat["figer_colonne"] = int(float(volet.get("xSplit")))
        # Largeurs de colonnes.
        largeurs = {}
        bloc = racine.find(f"{{{NS}}}cols")
        if bloc is not None:
            for col in bloc.findall(f"{{{NS}}}col"):
                try:
                    debut = int(col.get("min") or 0)
                    fin = int(col.get("max") or debut)
                    largeur = float(col.get("width"))
                except (TypeError, ValueError):
                    continue
                for c in range(debut, min(fin, COLONNES_MAX) + 1):
                    largeurs[_colonne_lettres(c)] = largeur
        if largeurs:
            resultat["largeurs"] = largeurs
        # Cellules et lignes (les numéros de ligne sont respectés :
        # une ligne vide au milieu reste une ligne vide).
        valeurs_lignes = {}
        cellules = {}
        hauteurs = {}
        max_colonne = 0
        for row in racine.iter(f"{{{NS}}}row"):
            try:
                numero = int(row.get("r") or 0)
            except ValueError:
                numero = 0
            if numero <= 0:
                numero = max(valeurs_lignes, default=0) + 1
            if numero > LIGNES_MAX:
                raise ErreurXlsx("fichier Excel trop long "
                                 f"({LIGNES_MAX} lignes au plus)")
            if row.get("ht") and row.get("customHeight") in ("1", "true"):
                try:
                    hauteurs[numero] = float(row.get("ht"))
                except ValueError:
                    pass
            valeurs = {}
            maxi = 0
            for c in row.findall(f"{{{NS}}}c"):
                ref = c.get("r") or ""
                m = re.match(r"([A-Z]+)(\d+)", ref)
                colonne = _colonne_numero(m.group(1)) if m else maxi + 1
                if colonne > COLONNES_MAX:
                    # une case perdue en XFD : pas 16 000. Une vraie
                    # valeur laissée de côté est toujours signalée.
                    note = (f"colonnes au-delà de la {COLONNES_MAX}e "
                            "non reprises")
                    if len(c) and note not in avertissements:
                        avertissements.append(note)
                    continue
                maxi = max(maxi, colonne)
                max_colonne = max(max_colonne, colonne)
                cellule, valeur = _lire_cellule(c, chaines, styles)
                valeurs[colonne] = valeur
                if cellule is not None:
                    cellules[f"{_colonne_lettres(colonne)}{numero}"] = cellule
            valeurs_lignes[numero] = [valeurs.get(i)
                                      for i in range(1, maxi + 1)]
        lignes = [valeurs_lignes.get(r, [])
                  for r in range(1, max(valeurs_lignes, default=0) + 1)]
        while lignes and all(v in (None, "") for v in lignes[-1]):
            lignes.pop()
        resultat["lignes"] = lignes
        if cellules:
            resultat["cellules"] = cellules
        if hauteurs:
            resultat["hauteurs"] = hauteurs
        fusions = [m.get("ref") for m in
                   racine.iter(f"{{{NS}}}mergeCell") if m.get("ref")]
        if fusions:
            resultat["fusions"] = fusions
        filtre = racine.find(f"{{{NS}}}autoFilter")
        if filtre is not None and filtre.get("ref"):
            resultat["filtre"] = filtre.get("ref")
        _lire_page(racine, resultat)
        _lire_dessins(chemin, lire, resultat)
        for ref, texte in _lire_notes(chemin, lire).items():
            cellules.setdefault(ref, {"v": None})["note"] = texte
        if cellules:
            resultat["cellules"] = cellules
        feuilles.append(resultat)
    _lire_noms(classeur, feuilles)
    return {"feuilles": feuilles, "avertissements": avertissements}


def _relations(chemin, lire):
    """Relations d'une partie : [(id, type, cible résolue)]."""
    dossier, _, fichier = chemin.rpartition("/")
    brut = lire(f"{dossier}/_rels/{fichier}.rels")
    if brut is None:
        return []
    resultat = []
    for rel in _xml_protege(brut, "relations"):
        cible = rel.get("Target") or ""
        if cible.startswith("/"):
            resolue = cible.lstrip("/")
        else:
            parties = []
            for morceau in f"{dossier}/{cible}".split("/"):
                if morceau == "..":
                    if parties:
                        parties.pop()
                elif morceau not in ("", "."):
                    parties.append(morceau)
            resolue = "/".join(parties)
        resultat.append((rel.get("Id"), rel.get("Type") or "", resolue))
    return resultat


def _couleur_lue(element):
    """a:solidFill → « #RRGGBB » ou None (noFill / absent)."""
    if element is None:
        return None
    if element.find(f"{{{NS_A}}}noFill") is not None:
        return None
    remplissage = element.find(f"{{{NS_A}}}solidFill")
    if remplissage is None:
        return None
    srgb = remplissage.find(f"{{{NS_A}}}srgbClr")
    if srgb is not None and re.fullmatch(r"[0-9A-Fa-f]{6}",
                                         srgb.get("val") or ""):
        return "#" + srgb.get("val").upper()
    theme = remplissage.find(f"{{{NS_A}}}schemeClr")
    if theme is not None:
        return _couleur_theme(theme.get("val"))
    return None


def _couleur_theme(nom):
    noms = {"lt1": 0, "bg1": 0, "dk1": 1, "tx1": 1, "lt2": 2, "bg2": 2,
            "dk2": 3, "tx2": 3, **{f"accent{i}": 3 + i for i in range(1, 7)}}
    return "#" + _COULEURS_THEME[noms[nom]] if nom in noms else None


def _couleur_style(corps, reference):
    """Couleur venue du style rapide d'Excel (xdr:style), utilisée quand la
    forme ne porte pas la sienne : c'est le cas d'une forme juste posée."""
    ref = corps.find(f"{{{NS_XDR}}}style/{{{NS_A}}}{reference}")
    if ref is None or ref.get("idx") in (None, "0"):
        return None
    couleur = ref.find(f"{{{NS_A}}}schemeClr")
    return _couleur_theme(couleur.get("val")) if couleur is not None else None


def _lire_dessins(chemin, lire, resultat):
    """Images et formes connues → resultat["dessins"] ; le reste est
    nommé dans resultat["dessins_inconnus"] (signalé avant tout
    enregistrement, jamais perdu en silence)."""
    relations = _relations(chemin, lire)
    cible_dessin = next((c for _i, t, c in relations
                         if t.endswith("/drawing")), None)
    if not cible_dessin:
        return
    brut = lire(cible_dessin)
    if brut is None:
        resultat["dessins_inconnus"] = ["dessin Excel introuvable"]
        return
    racine = _xml_protege(brut, "dessin")
    medias = {rid: cible for rid, _t, cible
              in _relations(cible_dessin, lire)}
    largeur_col, hauteur_ligne = _tailles(resultat)

    def position(ancre):
        depuis = ancre.find(f"{{{NS_XDR}}}from")
        if depuis is None:
            return None
        def nombre(balise):
            el = depuis.find(f"{{{NS_XDR}}}{balise}")
            try:
                return int(el.text)
            except (AttributeError, TypeError, ValueError):
                return 0
        colonne, ligne = nombre("col") + 1, nombre("row") + 1
        dx = round(nombre("colOff") / EMU_PAR_PX)
        dy = round(nombre("rowOff") / EMU_PAR_PX)
        ext = ancre.find(f"{{{NS_XDR}}}ext")
        if ext is not None:
            largeur = round(int(ext.get("cx") or 0) / EMU_PAR_PX)
            hauteur = round(int(ext.get("cy") or 0) / EMU_PAR_PX)
        else:
            vers = ancre.find(f"{{{NS_XDR}}}to")
            if vers is None:
                return None
            def nombre_vers(balise):
                el = vers.find(f"{{{NS_XDR}}}{balise}")
                try:
                    return int(el.text)
                except (AttributeError, TypeError, ValueError):
                    return 0
            col2, ligne2 = nombre_vers("col") + 1, nombre_vers("row") + 1
            largeur = round(sum(largeur_col(c)
                                for c in range(colonne, col2))
                            + nombre_vers("colOff") / EMU_PAR_PX - dx)
            hauteur = round(sum(hauteur_ligne(l)
                                for l in range(ligne, ligne2))
                            + nombre_vers("rowOff") / EMU_PAR_PX - dy)
        return {"colonne": colonne, "ligne": ligne, "dx": dx, "dy": dy,
                "largeur": max(8, largeur), "hauteur": max(8, hauteur)}

    dessins, inconnus = [], []
    for ancre in racine:
        genre_ancre = ancre.tag.rpartition("}")[2]
        if genre_ancre not in ("oneCellAnchor", "twoCellAnchor"):
            inconnus.append("dessin Excel ancré à la page, non affichable")
            continue
        pos = position(ancre)
        xfrm = ancre.find(f".//{{{NS_XDR}}}spPr/{{{NS_A}}}xfrm")
        taille = xfrm.find(f"{{{NS_A}}}ext") if xfrm is not None else None
        # Taille réelle écrite par Excel : nos colonnes par défaut sont plus
        # larges que les siennes, une photo serait étirée.
        try:
            rotation = round(int(xfrm.get("rot") or 0) / 60000, 1) % 360 \
                if xfrm is not None else 0
            cx, cy = (int(taille.get("cx") or 0) / EMU_PAR_PX,
                      int(taille.get("cy") or 0) / EMU_PAR_PX) \
                if taille is not None else (0, 0)
        except ValueError:
            rotation, cx, cy = 0, 0, 0
        if pos and (cx or cy):
            if _couche(rotation):
                pos["dx"] += round((cy - cx) / 2)
                pos["dy"] += round((cx - cy) / 2)
            pos["largeur"], pos["hauteur"] = (max(8, round(cx)),
                                              max(1, round(cy)))
        if pos and rotation:
            pos["rotation"] = rotation
        for cle, attribut in (("miroirH", "flipH"), ("miroirV", "flipV")):
            if pos and xfrm is not None and xfrm.get(attribut) in ("1",
                                                                  "true"):
                pos[cle] = True
        corps = next((e for e in ancre
                      if e.tag.rpartition("}")[2] not in
                      ("from", "to", "ext", "clientData")), None)
        if pos is None or corps is None:
            inconnus.append("dessin Excel illisible")
            continue
        genre = corps.tag.rpartition("}")[2]
        base = {"id": f"dessin-{len(dessins) + len(inconnus) + 1}",
                "plan": len(dessins), **pos}
        if genre == "pic":
            coupe = corps.find(f".//{{{NS_A}}}srcRect")
            if coupe is not None and any(
                    v not in ("0", "") for v in coupe.attrib.values()):
                inconnus.append("image Excel rognée, non affichable")
                continue
            blip = corps.find(f".//{{{NS_A}}}blip")
            rid = blip.get(f"{{{NS_R}}}embed") if blip is not None else None
            octets = lire(medias[rid]) if rid in medias else None
            info = _analyser_image(octets) if octets else None
            if info is None:
                inconnus.append(
                    "image Excel non affichable (PNG ou JPEG, 5 Mo au plus)")
                continue
            dessins.append({**base, "type": "image",
                            "formatImage": "png" if info[0] == "png"
                                           else "jpeg",
                            "image": f"data:image/"
                                     f"{'png' if info[0] == 'png' else 'jpeg'}"
                                     ";base64,"
                                     + base64.b64encode(octets).decode()})
        elif genre in ("sp", "cxnSp"):
            prst_el = corps.find(f".//{{{NS_A}}}prstGeom")
            prst = prst_el.get("prst") if prst_el is not None else None
            reglages = {gd.get("name"): gd.get("fmla")
                        for gd in (prst_el.iter(f"{{{NS_A}}}gd")
                                   if prst_el is not None else ())}
            reglages = {"reglages": reglages} if reglages else {}
            sp_pr = corps.find(f"{{{NS_XDR}}}spPr")
            trait_el = sp_pr.find(f"{{{NS_A}}}ln") if sp_pr is not None \
                else None
            trait = _couleur_lue(trait_el) if trait_el is not None else None
            trait = trait or _couleur_style(corps, "lnRef")
            try:
                epaisseur = round(int(trait_el.get("w")) / EMU_PAR_PX, 1) \
                    if trait_el is not None and trait_el.get("w") else 1.5
            except ValueError:
                epaisseur = 1.5
            commun = {"type": "forme", "trait": trait or "#46648C",
                      "epaisseur": min(8.0, max(0.5, epaisseur))}
            if genre == "cxnSp" or prst == "line":
                def pointe(nom):
                    el = trait_el.find(f"{{{NS_A}}}{nom}") \
                        if trait_el is not None else None
                    return el is not None and el.get("type") not in (
                        None, "none")
                tete, queue = pointe("headEnd"), pointe("tailEnd")
                coude = {"bentConnector3": "coude",
                         "curvedConnector3": "courbe"}.get(prst)
                if not coude and prst not in ("line", "straightConnector1"):
                    inconnus.append(f"trait Excel « {prst} » non affichable")
                    continue
                if tete and not queue:
                    # Pointe au début seulement : même trait, retourné.
                    base["miroirH"] = not base.get("miroirH")
                    base["miroirV"] = not base.get("miroirV")
                bout = "-double" if tete and queue else \
                    "-fleche" if tete or queue else ""
                if coude:
                    dessins.append({**base, **commun, "forme": coude + bout,
                                    **reglages})
                    continue
                # Trait droit : horizontal dans un cadre de 28 px, tourné de
                # l'angle voulu. Une diagonale devient une longueur + un angle.
                sx = -1 if base.pop("miroirH", False) else 1
                sy = -1 if base.pop("miroirV", False) else 1
                longueur = max(8, round(math.hypot(cx, cy)))
                angle = (math.degrees(math.atan2(sy * cy, sx * cx))
                         + rotation) % 360
                base["dx"] = round(pos["dx"] + (cx - longueur) / 2)
                base["dy"] = round(pos["dy"] + cy / 2) - 14
                base.pop("rotation", None)
                if round(angle, 1) % 360:
                    base["rotation"] = round(angle, 1)
                dessins.append({
                    **base, **commun, "largeur": longueur, "hauteur": 28,
                    "forme": {"": "ligne", "-fleche": "fleche",
                              "-double": "fleche-double"}[bout]})
            elif prst in _PRESET_FORMES or prst in _FORMES_EXCEL:
                nv = corps.find(f"{{{NS_XDR}}}nvSpPr/{{{NS_XDR}}}cNvSpPr")
                forme = "zone-texte" if prst == "rect" and nv is not None \
                    and nv.get("txBox") in ("1", "true") \
                    else _PRESET_FORMES.get(prst, prst)
                fond = _couleur_lue(sp_pr)
                if fond is None and sp_pr.find(f"{{{NS_A}}}noFill") is None:
                    fond = _couleur_style(corps, "fillRef")
                texte = "\n".join(
                    "".join(t.text or "" for t in p.iter(f"{{{NS_A}}}t"))
                    for p in corps.iter(f"{{{NS_A}}}p")).strip()
                dessin = {**base, **commun, "forme": forme, **reglages}
                if fond:
                    dessin["fond"] = fond
                if texte:
                    dessin["texte"] = texte[:2000]
                dessins.append(dessin)
            else:
                inconnus.append(
                    f"forme Excel « {prst or 'inconnue'} » non affichable")
        elif genre == "graphicFrame":
            inconnus.append("graphique ou tableau dans un dessin Excel, "
                            "non affichable")
        elif genre == "grpSp":
            inconnus.append("groupe de formes Excel non affichable")
        else:
            inconnus.append(f"dessin Excel « {genre} » non affichable")
    if dessins:
        resultat["dessins"] = dessins
    if inconnus:
        resultat["dessins_inconnus"] = inconnus

def _lire_page(racine, resultat):
    """Mise en page, protection, quadrillage et listes de choix.

    Échelle/nombre de pages, sauts manuels et numéros (lot 18-2 E) ;
    un en-tête/pied plus riche que nos choix est conservé tel quel
    (piedRiche) tant que le réglage n'est pas changé. Les réglages
    simples d'avant ce lot ressortent sous leur ancien nom (ajuster),
    pour qu'un ancien classeur s'ouvre sans changement."""
    vue = racine.find(f"{{{NS}}}sheetViews/{{{NS}}}sheetView")
    if vue is not None and vue.get("showGridLines") in ("0", "false"):
        resultat["quadrillage"] = False
    protection = racine.find(f"{{{NS}}}sheetProtection")
    if protection is not None and protection.get("sheet") in ("1", "true"):
        resultat["protegee"] = True
    reglage = racine.find(f"{{{NS}}}pageSetup")
    if reglage is not None:
        page = {"orientation": "paysage" if reglage.get("orientation")
                == "landscape" else "portrait",
                "format": "A3" if reglage.get("paperSize") == "8" else "A4",
                "marges": "normales", "titres": False}
        ajuste = racine.find(f"{{{NS}}}sheetPr/{{{NS}}}pageSetUpPr")
        fit = ajuste is not None and ajuste.get("fitToPage") in ("1", "true")

        def entier(nom, defaut=0):
            try:
                return int(reglage.get(nom))
            except (TypeError, ValueError):
                return defaut

        # Excel n'écrit pas ces valeurs quand elles valent 1.
        largeur_pages = min(20, entier("fitToWidth", 1)) if fit else 0
        hauteur_pages = min(20, entier("fitToHeight", 1)) if fit else 0
        echelle = entier("scale") if not fit else 100
        if not 10 <= echelle <= 200:
            echelle = 100
        sauts = {}
        for balise, cle in (("rowBreaks", "sautsLignes"),
                            ("colBreaks", "sautsColonnes")):
            bloc = racine.find(f"{{{NS}}}{balise}")
            valeurs = []
            if bloc is not None:
                for brk in bloc.findall(f"{{{NS}}}brk"):
                    if brk.get("man") in ("1", "true"):
                        try:
                            valeurs.append(int(brk.get("id")) + 1)
                        except (TypeError, ValueError):
                            pass
            if valeurs:
                sauts[cle] = sorted(set(valeurs))
        numero, position, pied_riche = "aucun", "centre", None
        entete = racine.find(f"{{{NS}}}headerFooter")
        if entete is not None:
            textes = {}
            for cle in ("oddHeader", "oddFooter", "evenHeader",
                        "evenFooter", "firstHeader", "firstFooter"):
                el = entete.find(f"{{{NS}}}{cle}")
                if el is not None and (el.text or "").strip():
                    textes[cle] = el.text
            simple = re.fullmatch(r"&([LCR])(&P|Page &P / &N)",
                                  textes.get("oddFooter", ""))
            if simple and len(textes) == 1 and not (
                    entete.get("differentFirst") in ("1", "true")
                    or entete.get("differentOddEven") in ("1", "true")):
                numero = "simple" if simple.group(2) == "&P" else "complet"
                position = {"L": "gauche", "C": "centre",
                            "R": "droite"}[simple.group(1)]
            elif textes:
                pied_riche = textes
        marges = racine.find(f"{{{NS}}}pageMargins")
        try:
            gauche = float(marges.get("left")) if marges is not None else 0.7
        except (TypeError, ValueError):
            gauche = 0.7
        page["marges"] = "etroites" if gauche < 0.45 else \
            "larges" if gauche > 0.85 else "normales"
        options = racine.find(f"{{{NS}}}printOptions")
        if options is not None:
            page["centrer"] = options.get("horizontalCentered") in ("1", "true")
            page["quadrillage"] = options.get("gridLines") in ("1", "true")
        ancien = not sauts and numero == "aucun" and not pied_riche and (
            (largeur_pages, hauteur_pages, echelle) in
            ((0, 0, 100), (1, 0, 100), (1, 1, 100)))
        if ancien:
            page["ajuster"] = {(0, 0): "aucun", (1, 0): "largeur",
                               (1, 1): "page"}[(largeur_pages,
                                                 hauteur_pages)]
        else:
            page.update({"largeurPages": largeur_pages,
                         "hauteurPages": hauteur_pages,
                         "echelle": echelle, **sauts})
            if numero != "aucun":
                page["numero"] = numero
                page["numeroPosition"] = position
            if pied_riche:
                page["piedRiche"] = pied_riche
        resultat["page"] = page
    listes = []
    for regle in racine.iter(f"{{{NS}}}dataValidation"):
        source = regle.find(f"{{{NS}}}formula1")
        texte = (source.text or "").strip() if source is not None else ""
        if regle.get("type") != "list" or len(texte) < 3 \
                or texte[0] != '"' or texte[-1] != '"':
            continue
        valeurs = [v.strip() for v in
                   texte[1:-1].replace('""', '"').split(",") if v.strip()]
        listes += [{"plage": plage, "valeurs": valeurs}
                   for plage in (regle.get("sqref") or "").split() if valeurs]
    if listes:
        resultat["listes"] = listes


def _lire_notes(chemin, lire):
    """→ {« B2 »: texte} depuis les commentaires liés à la feuille."""
    dossier, _, fichier = chemin.rpartition("/")
    brut = lire(f"{dossier}/_rels/{fichier}.rels")
    if brut is None:
        return {}
    notes = {}
    for rel in _xml_protege(brut, "relations de feuille"):
        if not (rel.get("Type") or "").endswith("/comments"):
            continue
        cible = rel.get("Target") or ""
        contenu = lire(cible.lstrip("/") if cible.startswith("/")
                       else "xl/" + cible.replace("../", ""))
        if contenu is None:
            continue
        for note in _xml_protege(contenu, "commentaires").iter(
                f"{{{NS}}}comment"):
            texte = "".join(t.text or "" for t in note.iter(f"{{{NS}}}t"))
            if _reference(note.get("ref")) and texte.strip():
                notes[note.get("ref")] = texte.strip()
    return notes


def _lire_noms(classeur, feuilles):
    """Zone d'impression et première ligne répétée (noms définis)."""
    for nom in classeur.iter(f"{{{NS}}}definedName"):
        try:
            feuille = feuilles[int(nom.get("localSheetId"))]
        except (TypeError, ValueError, IndexError):
            continue
        cible = (nom.text or "").rpartition("!")[2].replace("$", "")
        page = feuille.setdefault("page", {"ajuster": "aucun",
                                           "titres": False}) \
            if nom.get("name") in ("_xlnm.Print_Area", "_xlnm.Print_Titles") \
            else None
        if nom.get("name") == "_xlnm.Print_Area" and _plage(cible):
            page["zone"] = _plage(cible)[0]
        elif nom.get("name") == "_xlnm.Print_Titles" \
                and re.fullmatch(r"1:\d+", cible):
            page["titres"] = True


def _lire_cellule(c, chaines, styles):
    """→ (dict cellule ou None si vide sans style, valeur simple)."""
    genre = c.get("t")
    v = c.find(f"{{{NS}}}v")
    texte_v = v.text if v is not None else None
    f = c.find(f"{{{NS}}}f")
    formule = (f.text or "").strip() if f is not None else None
    if formule and f.get("t") == "shared" and not formule:
        formule = None
    style = {}
    if c.get("s") is not None:
        try:
            style = styles[int(c.get("s"))]
        except (ValueError, IndexError):
            style = {}
    erreur = None
    if genre == "s":
        try:
            valeur = chaines[int(texte_v)]
        except (TypeError, ValueError, IndexError):
            valeur = ""
    elif genre == "inlineStr":
        is_ = c.find(f"{{{NS}}}is")
        valeur = "".join(t.text or "" for t in
                         is_.iter(f"{{{NS}}}t")) if is_ is not None else ""
    elif genre == "str":
        valeur = texte_v or ""
    elif genre == "b":
        valeur = texte_v == "1"
    elif genre == "e":
        valeur = texte_v or ""
        erreur = valeur or None
    elif genre == "d":
        try:
            valeur = datetime.datetime.fromisoformat(texte_v).date()
        except (TypeError, ValueError):
            valeur = texte_v or ""
    elif texte_v in (None, ""):
        valeur = None
    else:
        try:
            nombre = float(texte_v)
        except ValueError:
            valeur = texte_v
        else:
            if style.get("fmt") == "date" and nombre >= 1:
                moment = datetime.datetime(1899, 12, 30) + \
                    datetime.timedelta(days=nombre)
                valeur = moment.date() if nombre == int(nombre) else moment
            else:
                valeur = int(nombre) if nombre == int(nombre) else nombre
    if valeur in (None, "") and not formule and not style:
        return None, valeur
    cellule = {"v": valeur}
    if formule:
        cellule["f"] = formule
    if erreur:
        cellule["erreur"] = erreur
    cellule.update(style)
    return cellule, valeur
