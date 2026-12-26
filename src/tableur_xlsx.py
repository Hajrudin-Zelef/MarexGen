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

import datetime
import html
import io
import re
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
        code = FORMATS_NOMMES.get(fmt, fmt) if fmt else None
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
        ajuster = page.get("ajuster", "largeur") if page else "aucun"
        proprietes = ('<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>'
                      if ajuster in ("largeur", "page") else "")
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
        if page:
            options = (' horizontalCentered="1"' if page.get("centrer") else "") \
                + (' gridLines="1"' if page.get("quadrillage") else "")
            if options:
                impression += f"<printOptions{options}/>"
            m = _MARGES_POUCES.get(page.get("marges"),
                                   _MARGES_POUCES["normales"])
            impression += (f'<pageMargins left="{m}" right="{m}" top="{m}" '
                           f'bottom="{m}" header="0.3" footer="0.3"/>')
            impression += (
                f'<pageSetup paperSize="{8 if page.get("format") == "A3" else 9}"'
                + (f' fitToWidth="1" fitToHeight="{1 if ajuster == "page" else 0}"'
                   if ajuster in ("largeur", "page") else "")
                + ' orientation="' + ("landscape" if page.get("orientation")
                                      == "paysage" else "portrait") + '"/>')
        notes = {position: str(cellule["note"]) for position, cellule
                 in sorted(cellules.items(), key=lambda x: (x[0][1], x[0][0]))
                 if cellule.get("note")}
        notes_feuilles.append(notes)
        dessin = '<legacyDrawing r:id="rId1"/>' if notes else ""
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
        for i, xml in enumerate(feuilles_xml, 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", xml)
            if notes_feuilles[i - 1]:
                _ecrire_notes(z, i, notes_feuilles[i - 1])
    return tampon.getvalue()


def _ecrire_notes(z, i, notes):
    """Commentaires Excel : le texte, sa petite fenêtre (VML, imposée par
    le format) et les relations de la feuille."""
    paquet = "http://schemas.openxmlformats.org/package/2006/relationships"
    z.writestr(
        f"xl/worksheets/_rels/sheet{i}.xml.rels",
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        f'<Relationships xmlns="{paquet}">'
        f'<Relationship Id="rId1" Type="{NS_R}/vmlDrawing" '
        f'Target="../drawings/vmlDrawing{i}.vml"/>'
        f'<Relationship Id="rId2" Type="{NS_R}/comments" '
        f'Target="../comments{i}.xml"/></Relationships>')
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
    ("xl/media/", "Images non gardées : elles ne seront pas dans la copie."),
    ("xl/drawings/", "Images et formes non gardées : elles ne seront pas "
                     "dans la copie."),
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


def _fmt_lu(fmt_id, code):
    """numFmtId + code → nom de format du module, code libre, ou None."""
    if fmt_id in ("0", None, ""):
        return None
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
        for ref, texte in _lire_notes(chemin, lire).items():
            cellules.setdefault(ref, {"v": None})["note"] = texte
        if cellules:
            resultat["cellules"] = cellules
        feuilles.append(resultat)
    _lire_noms(classeur, feuilles)
    return {"feuilles": feuilles, "avertissements": avertissements}


def _lire_page(racine, resultat):
    """Mise en page, protection, quadrillage et listes de choix."""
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
                "marges": "normales", "ajuster": "aucun", "titres": False}
        ajuste = racine.find(f"{{{NS}}}sheetPr/{{{NS}}}pageSetUpPr")
        if ajuste is not None and ajuste.get("fitToPage") in ("1", "true"):
            page["ajuster"] = "largeur" if reglage.get("fitToHeight") == "0" \
                else "page"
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
