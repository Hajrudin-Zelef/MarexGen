"""Lot 18-2 (patch A) : lecture/écriture .xlsx en bibliothèque standard.

Écriture : classeur multi-feuilles, textes (chaînes partagées), nombres,
dates, formules vivantes avec dernière valeur calculée, gras d'en-tête,
formats nombre/montant/date, largeurs de colonnes, première ligne figée.
Lecture : mêmes éléments (valeurs calculées des formules), protections
contre les archives piégées (taille décompressée limitée, entités XML
externes refusées). Aucune macro, aucun lien externe suivi.

Sert à l'export Excel du devis et du suivi annuel, et à l'import du suivi.
Le volet Tableur (patch B) réutilisera ce module.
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

# Formats de nombre intégrés Excel (numFmtId standards).
FMT_MONTANT = '#,##0" F CFA"'
FMT_NOMBRE = "#,##0.##"
FMT_DATE = "dd/mm/yyyy"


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


# ── écriture ────────────────────────────────────────────────────────────────
# Une cellule est un dict : {"v": valeur, "f": formule sans =, "fmt":
# "montant"|"nombre"|"date"|"texte", "gras": bool}. Une valeur simple
# (str/int/float/date/None) est acceptée telle quelle.
def _cellule(brute):
    if isinstance(brute, dict):
        return brute
    return {"v": brute}


def ecrire_classeur(feuilles):
    """feuilles : [{"nom": str, "lignes": [[cellule, …], …],
    "largeurs": [n, …], "figer": 1}] → octets .xlsx."""
    if not feuilles:
        raise ErreurXlsx("classeur sans feuille")
    chaines, index_chaines = [], {}

    def chaine_id(texte):
        if texte not in index_chaines:
            index_chaines[texte] = len(chaines)
            chaines.append(texte)
        return index_chaines[texte]

    # Styles : 0 normal, 1 gras, 2 montant, 3 montant gras, 4 nombre,
    # 5 date, 6 texte gras (en-tête). numFmt personnalisés dès 164.
    def style_id(cellule):
        fmt = cellule.get("fmt")
        if fmt is None and isinstance(
                cellule.get("v"), (datetime.date, datetime.datetime)):
            fmt = "date"
        gras = bool(cellule.get("gras"))
        if fmt == "montant":
            return 3 if gras else 2
        if fmt == "nombre":
            return 4
        if fmt == "date":
            return 5
        return 1 if gras else 0

    feuilles_xml = []
    for feuille in feuilles:
        lignes_xml = []
        for r, ligne in enumerate(feuille.get("lignes") or [], 1):
            cellules = []
            for c, brute in enumerate(ligne, 1):
                cellule = _cellule(brute)
                valeur = cellule.get("v")
                formule = cellule.get("f")
                if valeur in (None, "") and not formule:
                    continue
                ref = f"{_colonne_lettres(c)}{r}"
                style = style_id(cellule)
                attrs = f' r="{ref}"' + (f' s="{style}"' if style else "")
                if isinstance(valeur, (datetime.date, datetime.datetime)) \
                        and not formule:
                    jour = valeur.date() if isinstance(
                        valeur, datetime.datetime) else valeur
                    serie = (jour - datetime.date(1899, 12, 30)).days
                    cellules.append(f"<c{attrs}><v>{serie}</v></c>")
                elif isinstance(valeur, bool):
                    cellules.append(
                        f'<c{attrs} t="b"><v>{1 if valeur else 0}</v></c>')
                elif isinstance(valeur, (int, float)) or formule:
                    nombre = valeur if isinstance(valeur, (int, float)) \
                        and not isinstance(valeur, bool) else 0
                    f_xml = f"<f>{_x(formule)}</f>" if formule else ""
                    cellules.append(f"<c{attrs}>{f_xml}<v>{nombre}</v></c>")
                else:
                    cellules.append(
                        f'<c{attrs} t="s"><v>{chaine_id(str(valeur))}</v></c>')
            if cellules:
                lignes_xml.append(f'<row r="{r}">{"".join(cellules)}</row>')
        cols = ""
        largeurs = feuille.get("largeurs") or []
        if largeurs:
            cols = "<cols>" + "".join(
                f'<col min="{i}" max="{i}" width="{float(w)}" '
                f'customWidth="1"/>' for i, w in enumerate(largeurs, 1)) \
                + "</cols>"
        vues = '<sheetViews><sheetView workbookViewId="0">'
        if feuille.get("figer"):
            vues += (f'<pane ySplit="{int(feuille["figer"])}" '
                     f'topLeftCell="A{int(feuille["figer"]) + 1}" '
                     f'activePane="bottomLeft" state="frozen"/>')
        vues += "</sheetView></sheetViews>"
        feuilles_xml.append(
            f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            f'<worksheet xmlns="{NS}" xmlns:r="{NS_R}">'
            f"{vues}<sheetFormatPr defaultRowHeight=\"15\"/>{cols}"
            f'<sheetData>{"".join(lignes_xml)}</sheetData></worksheet>')

    noms = []
    for feuille in feuilles:
        nom = re.sub(r"[\[\]:*?/\\]", "-", str(feuille.get("nom") or "Feuille"))
        noms.append(nom[:31] or "Feuille")
    workbook = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        f'<workbook xmlns="{NS}" xmlns:r="{NS_R}"><sheets>'
        + "".join(f'<sheet name="{_x(nom)}" sheetId="{i}" r:id="rId{i}"/>'
                  for i, nom in enumerate(noms, 1))
        + "</sheets></workbook>")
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
    styles = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="{NS}">
<numFmts count="3">
<numFmt numFmtId="164" formatCode="{_x(FMT_MONTANT)}"/>
<numFmt numFmtId="165" formatCode="{_x(FMT_NOMBRE)}"/>
<numFmt numFmtId="166" formatCode="{_x(FMT_DATE)}"/>
</numFmts>
<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>
<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>
<fills count="2"><fill><patternFill patternType="none"/></fill>
<fill><patternFill patternType="gray125"/></fill></fills>
<borders count="1"><border/></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="6">
<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>
<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
<xf numFmtId="164" fontId="1" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyFont="1"/>
<xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
<xf numFmtId="166" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>
</cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>"""
    shared = ""
    if chaines:
        shared = (
            f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            f'<sst xmlns="{NS}" count="{len(chaines)}" '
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
        z.writestr("xl/styles.xml", styles)
        if chaines:
            z.writestr("xl/sharedStrings.xml", shared)
        for i, xml in enumerate(feuilles_xml, 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", xml)
    return tampon.getvalue()


# ── lecture ─────────────────────────────────────────────────────────────────
def _xml_protege(octets, nom):
    if b"<!DOCTYPE" in octets or b"<!ENTITY" in octets:
        raise ErreurXlsx(f"{nom} : entité XML refusée")
    try:
        return ET.fromstring(octets)
    except ET.ParseError:
        raise ErreurXlsx(f"{nom} illisible")


def lire_classeur(octets):
    """→ [{"nom": str, "lignes": [[valeur, …], …]}]. Valeurs : str, int,
    float, date, bool ou None. Formules : dernière valeur calculée."""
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
    # Formats de date : styles → numFmtId, formats personnalisés.
    formats_date = set()
    brut = lire("xl/styles.xml")
    if brut is not None:
        racine = _xml_protege(brut, "styles")
        personnalises = {}
        for fmt in racine.iter(f"{{{NS}}}numFmt"):
            personnalises[fmt.get("numFmtId")] = fmt.get("formatCode") or ""
        xfs = racine.find(f"{{{NS}}}cellXfs")
        if xfs is not None:
            for i, xf in enumerate(xfs.findall(f"{{{NS}}}xf")):
                fmt_id = xf.get("numFmtId") or "0"
                code = personnalises.get(fmt_id, "")
                if fmt_id in {str(n) for n in range(14, 23)} | {"45", "46", "47"} \
                        or re.search(r"(^|[^a-z])(dd|mm|yyyy|yy)([^a-z]|$)",
                                     code.lower()):
                    formats_date.add(i)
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
        lignes = []
        for row in racine.iter(f"{{{NS}}}row"):
            valeurs = {}
            maxi = 0
            for c in row.findall(f"{{{NS}}}c"):
                ref = c.get("r") or ""
                m = re.match(r"([A-Z]+)(\d+)", ref)
                colonne = _colonne_numero(m.group(1)) if m else maxi + 1
                if colonne > COLONNES_MAX:
                    continue            # une case perdue en XFD : pas 16 000
                maxi = max(maxi, colonne)
                genre = c.get("t")
                v = c.find(f"{{{NS}}}v")
                texte_v = v.text if v is not None else None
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
                elif texte_v in (None, ""):
                    valeur = None
                else:
                    try:
                        nombre = float(texte_v)
                    except ValueError:
                        valeur = texte_v
                    else:
                        style = c.get("s")
                        if style is not None and int(style) in formats_date \
                                and nombre >= 1:
                            valeur = datetime.date(1899, 12, 30) + \
                                datetime.timedelta(days=int(nombre))
                        else:
                            valeur = int(nombre) if nombre == int(nombre) \
                                else nombre
                valeurs[colonne] = valeur
            lignes.append([valeurs.get(i) for i in range(1, maxi + 1)])
            if len(lignes) > LIGNES_MAX:
                raise ErreurXlsx("fichier Excel trop long "
                                 f"({LIGNES_MAX} lignes au plus)")
        while lignes and all(v in (None, "") for v in lignes[-1]):
            lignes.pop()
        feuilles.append({"nom": nom, "lignes": lignes})
    return feuilles
