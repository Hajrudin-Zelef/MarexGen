"""Lot 18-3 A : fichiers_office — Word, Excel, PowerPoint, PDF, textes.

Tests du brief 1 à 9 : texte coupé en morceaux, classeur avec graphique
et feuille cachée (autres parties octet pour octet), diapositives sans
orphelin, PDF, encodages, refus clairs, nom piégé, remplacement sans
carte refusé même en Godmode, faux moteur COM. Aucun nom réel.
"""

import io
import json
import os
import sys
import zipfile
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import fichiers_office as fo  # noqa: E402

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
X = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def zip_bytes(parties):
    sortie = io.BytesIO()
    with zipfile.ZipFile(sortie, "w", zipfile.ZIP_DEFLATED) as z:
        for nom, contenu in parties.items():
            z.writestr(nom, contenu)
    return sortie.getvalue()


def parties(octets):
    with zipfile.ZipFile(io.BytesIO(octets)) as z:
        return {i.filename: z.read(i.filename) for i in z.infolist()}


def docx_bytes():
    document = f"""<?xml version="1.0" encoding="UTF-8"?>
<w:document xmlns:w="{W}" xmlns:r="{R}"><w:body>
<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Contrat 2026</w:t></w:r></w:p>
<w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Signé en 20</w:t></w:r><w:r><w:t>26</w:t></w:r><w:r><w:t> par les deux parties.</w:t></w:r></w:p>
<w:p><w:r><w:t>Texte gardé.</w:t></w:r><w:ins w:id="1" w:author="x"><w:r><w:t>Ajout suivi</w:t></w:r></w:ins><w:del w:id="2" w:author="x"><w:r><w:delText>2026 supprimé</w:delText></w:r></w:del></w:p>
<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Article</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>Prix</w:t></w:r></w:p></w:tc></w:tr>
<w:tr><w:tc><w:p><w:r><w:t>Prestation</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>100</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
<w:sectPr/></w:body></w:document>"""
    return zip_bytes({
        "[Content_Types].xml": f'<Types xmlns="{CT}">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            '<Override PartName="/word/comments.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"/>'
            '</Types>',
        "_rels/.rels": f'<Relationships xmlns="{REL}">'
            f'<Relationship Id="rId1" Type="{R}/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/document.xml": document,
        "word/comments.xml": f'<w:comments xmlns:w="{W}">'
            '<w:comment w:id="0"><w:p><w:r><w:t>À relire</w:t></w:r></w:p></w:comment></w:comments>',
        "word/styles.xml": f'<w:styles xmlns:w="{W}">'
            '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/></w:style></w:styles>',
        "word/media/image1.png": b"\x89PNG-fausse-image",
    })


def xlsx_bytes():
    return zip_bytes({
        "[Content_Types].xml": f'<Types xmlns="{CT}">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '<Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
            '</Types>',
        "_rels/.rels": f'<Relationships xmlns="{REL}">'
            f'<Relationship Id="rId1" Type="{R}/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'<workbook xmlns="{X}" xmlns:r="{R}"><sheets>'
            '<sheet name="Ventes" sheetId="1" r:id="rId1"/>'
            '<sheet name="Cachee" sheetId="2" state="hidden" r:id="rId2"/>'
            '</sheets></workbook>',
        "xl/_rels/workbook.xml.rels": f'<Relationships xmlns="{REL}">'
            f'<Relationship Id="rId1" Type="{R}/worksheet" Target="worksheets/sheet1.xml"/>'
            f'<Relationship Id="rId2" Type="{R}/worksheet" Target="worksheets/sheet2.xml"/>'
            f'<Relationship Id="rId3" Type="{R}/styles" Target="styles.xml"/></Relationships>',
        "xl/worksheets/sheet1.xml": f'<worksheet xmlns="{X}"><sheetData>'
            '<row r="1"><c r="A1" t="inlineStr"><is><t>Article</t></is></c>'
            '<c r="B1" t="inlineStr"><is><t>Montant</t></is></c></row>'
            '<row r="2"><c r="A2" t="inlineStr"><is><t>Prestation</t></is></c>'
            '<c r="B2"><v>100</v></c></row>'
            '<row r="3"><c r="A3" t="inlineStr"><is><t>Total</t></is></c>'
            '<c r="B3"><f>SUM(B2:B2)</f><v>100</v></c></row>'
            '</sheetData></worksheet>',
        "xl/worksheets/sheet2.xml": f'<worksheet xmlns="{X}"><sheetData>'
            '<row r="1"><c r="A1"><v>42</v></c></row></sheetData></worksheet>',
        "xl/styles.xml": f'<styleSheet xmlns="{X}">'
            '<fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>'
            '<fills count="2"><fill><patternFill patternType="none"/></fill>'
            '<fill><patternFill patternType="gray125"/></fill></fills>'
            '<borders count="1"><border/></borders>'
            '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
            '<cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs>'
            '</styleSheet>',
        "xl/charts/chart1.xml": "<chart/>",
        "xl/media/image1.png": b"\x89PNG-fausse-image",
    })


def pptx_bytes():
    def diapo(titre, texte):
        return (f'<p:sld xmlns:p="{P}" xmlns:a="{A}" xmlns:r="{R}"><p:cSld><p:spTree>'
                '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>'
                '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Titre"/><p:cNvSpPr/><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>'
                f'<p:spPr/><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:t>{titre}</a:t></a:r></a:p></p:txBody></p:sp>'
                '<p:sp><p:nvSpPr><p:cNvPr id="3" name="Texte"/><p:cNvSpPr/><p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr>'
                f'<p:spPr/><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:t>{texte}</a:t></a:r></a:p></p:txBody></p:sp>'
                '</p:spTree></p:cSld></p:sld>')
    note = (f'<p:notes xmlns:p="{P}" xmlns:a="{A}" xmlns:r="{R}"><p:cSld><p:spTree>'
            '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>'
            '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Notes"/><p:cNvSpPr/><p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr>'
            '<p:spPr/><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:t>Note initiale</a:t></a:r></a:p></p:txBody></p:sp>'
            '</p:spTree></p:cSld></p:notes>')
    parties_ = {
        "[Content_Types].xml": f'<Types xmlns="{CT}">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            + "".join(
                f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
                for i in (1, 2, 3))
            + '<Override PartName="/ppt/notesSlides/notesSlide1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.notesSlide+xml"/>'
            '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>'
            '</Types>',
        "_rels/.rels": f'<Relationships xmlns="{REL}">'
            f'<Relationship Id="rId1" Type="{R}/officeDocument" Target="ppt/presentation.xml"/></Relationships>',
        "ppt/presentation.xml": f'<p:presentation xmlns:p="{P}" xmlns:r="{R}"><p:sldIdLst>'
            '<p:sldId id="256" r:id="rId1"/><p:sldId id="257" r:id="rId2"/>'
            '<p:sldId id="258" r:id="rId3"/></p:sldIdLst></p:presentation>',
        "ppt/_rels/presentation.xml.rels": f'<Relationships xmlns="{REL}">'
            + "".join(f'<Relationship Id="rId{i}" Type="{R}/slide" Target="slides/slide{i}.xml"/>'
                      for i in (1, 2, 3))
            + f'<Relationship Id="rId9" Type="{R}/notesMaster" Target="notesMasters/notesMaster1.xml"/></Relationships>',
        "ppt/notesMasters/notesMaster1.xml": "<notesMaster/>",
        "ppt/slides/slide1.xml": diapo("Un", "Première"),
        "ppt/slides/slide2.xml": diapo("Deux", "Deuxième"),
        "ppt/slides/slide3.xml": diapo("Trois", "Troisième"),
        "ppt/slides/_rels/slide1.xml.rels": f'<Relationships xmlns="{REL}">'
            f'<Relationship Id="rId1" Type="{R}/notesSlide" Target="../notesSlides/notesSlide1.xml"/></Relationships>',
        "ppt/notesSlides/notesSlide1.xml": note,
        "ppt/notesSlides/_rels/notesSlide1.xml.rels": f'<Relationships xmlns="{REL}">'
            f'<Relationship Id="rId1" Type="{R}/notesMaster" Target="../notesMasters/notesMaster1.xml"/>'
            f'<Relationship Id="rId2" Type="{R}/slide" Target="../slides/slide1.xml"/></Relationships>',
        "ppt/media/image1.png": b"\x89PNG-fausse-image",
    }
    return zip_bytes(parties_)


def pdf_bytes(pages=2, formulaire=False):
    import pypdf
    writer = pypdf.PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(595, 842)
    if formulaire:
        from pypdf.generic import (DictionaryObject, NameObject,
                                   NumberObject, TextStringObject)
        champ = DictionaryObject()
        champ.update({
            NameObject("/FT"): NameObject("/Tx"),
            NameObject("/T"): TextStringObject("nom"),
            NameObject("/V"): TextStringObject(""),
            NameObject("/Type"): NameObject("/Annot"),
            NameObject("/Subtype"): NameObject("/Widget"),
            NameObject("/Rect"): writer._add_object(
                pypdf.generic.ArrayObject([
                    NumberObject(50), NumberObject(700),
                    NumberObject(250), NumberObject(725)])),
            NameObject("/F"): NumberObject(4),
        })
        ref = writer._add_object(champ)
        writer.pages[0][NameObject("/Annots")] = \
            pypdf.generic.ArrayObject([ref])
        acro = DictionaryObject()
        acro[NameObject("/Fields")] = pypdf.generic.ArrayObject([ref])
        writer._root_object[NameObject("/AcroForm")] = \
            writer._add_object(acro)
    sortie = io.BytesIO()
    writer.write(sortie)
    return sortie.getvalue()


@pytest.fixture()
def donnees(tmp_path, monkeypatch):
    dossier = tmp_path / "data"
    dossier.mkdir()
    monkeypatch.setenv("MAREXGEN_APP", str(dossier))
    monkeypatch.delenv("MAREXGEN_CLE_APPLI", raising=False)
    return dossier


def accorder(donnees, proposition):
    """Simule le clic « Modifier » sur la carte (preuve écrite par l'appli)."""
    dossier = donnees / "documents"
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / f"accord-modification-{proposition['proposition']}.json") \
        .write_text(json.dumps({"hash": proposition["hash"]}),
                    encoding="utf-8")


def appliquer(donnees, demande):
    proposition = fo.proposer(demande)
    accorder(donnees, proposition)
    return fo.modifier({**demande, "proposition": proposition["proposition"],
                        "hash": proposition["hash"],
                        "empreinte": proposition["empreinte"]}), proposition


# ── 1. Word ─────────────────────────────────────────────────────────────────
def test_word_texte_coupe_styles_images_commentaires_suivi(tmp_path, donnees):
    fichier = tmp_path / "contrat.docx"
    fichier.write_bytes(docx_bytes())
    info = fo.inspecter(str(fichier))
    assert info["titres"] == ["Contrat 2026"]
    assert info["tableaux"] == 1 and info["images"] == 1
    assert info["commentaires"] == 1 and info["suivi_modifications"]
    resultat, proposition = appliquer(donnees, {
        "fichier": str(fichier),
        "actions": [{"type": "remplacer_texte", "avant": "2026",
                     "apres": "2027"}]})
    # 2 occurrences (titre + texte coupé en morceaux) ; le texte supprimé
    # du suivi n'est pas touché.
    assert proposition["total"] == 2
    copie = Path(resultat["chemin"])
    assert copie.name == "contrat_modifié.docx"
    texte = fo.lire(str(copie))
    assert "Contrat 2027" in texte and "Signé en 2027" in texte
    assert "2026" not in texte
    apres = parties(copie.read_bytes())
    avant = parties(docx_bytes())
    assert apres["word/comments.xml"] == avant["word/comments.xml"]
    assert apres["word/media/image1.png"] == avant["word/media/image1.png"]
    assert b"Ajout suivi" in apres["word/document.xml"]
    assert b"2026 supprim" in apres["word/document.xml"]
    assert b"<w:b" in apres["word/document.xml"]     # style gardé
    assert fichier.read_bytes() == docx_bytes()        # original intact


def test_word_paragraphe_titre_tableau_entete_pied(tmp_path, donnees):
    fichier = tmp_path / "doc.docx"
    fichier.write_bytes(docx_bytes())
    resultat, _ = appliquer(donnees, {
        "fichier": str(fichier),
        "actions": [
            {"type": "ajouter_titre", "texte": "Annexe", "niveau": 1},
            {"type": "ajouter_paragraphe", "texte": "Détail de l'annexe."},
            {"type": "ajouter_ligne_tableau", "tableau": 1,
             "cellules": ["Autre", "50"]},
            {"type": "modifier_ligne_tableau", "tableau": 1, "ligne": 2,
             "cellules": ["Prestation", "120"]},
            {"type": "entete", "texte": "En-tête du document"},
            {"type": "pied", "texte": "Pied du document"},
        ]})
    copie = Path(resultat["chemin"])
    texte = fo.lire(str(copie))
    assert "Annexe" in texte and "Autre | 50" in texte
    assert "Prestation | 120" in texte
    noms = parties(copie.read_bytes())
    assert any("header" in n for n in noms)
    assert any("footer" in n for n in noms)
    info = fo.inspecter(str(copie))
    assert "Annexe" in info["titres"]


# ── 2. Excel ────────────────────────────────────────────────────────────────
def test_excel_cellule_autres_parties_octet_pour_octet(tmp_path, donnees):
    fichier = tmp_path / "ventes.xlsx"
    fichier.write_bytes(xlsx_bytes())
    info = fo.inspecter(str(fichier))
    assert info["feuilles"] == [{"nom": "Ventes", "etat": "visible"},
                                {"nom": "Cachee", "etat": "hidden"}]
    assert info["graphiques"] == 1 and info["formules"] == 1
    resultat, _ = appliquer(donnees, {
        "fichier": str(fichier),
        "actions": [{"type": "modifier_cellule", "feuille": "Ventes",
                     "cellule": "B2", "valeur": 150}]})
    copie = Path(resultat["chemin"])
    avant, apres = parties(xlsx_bytes()), parties(copie.read_bytes())
    for nom in avant:
        if nom in ("xl/worksheets/sheet1.xml", "xl/workbook.xml"):
            continue
        assert apres[nom] == avant[nom], nom
    assert b"fullCalcOnLoad" in apres["xl/workbook.xml"]
    assert b"<v>150</v>" in apres["xl/worksheets/sheet1.xml"]
    assert b"SUM(B2:B2)" in apres["xl/worksheets/sheet1.xml"]


def test_excel_lignes_colonnes_feuille_formule_tri_forme(tmp_path, donnees):
    fichier = tmp_path / "ventes.xlsx"
    fichier.write_bytes(xlsx_bytes())
    resultat, _ = appliquer(donnees, {
        "fichier": str(fichier),
        "actions": [
            {"type": "ajouter_lignes", "feuille": "Ventes",
             "lignes": [["Supplément", 20]]},
            {"type": "ajouter_feuille", "nom": "Résumé",
             "lignes": [["Total", "=SOMME(Ventes!B2:B3)"]]},
            {"type": "mise_en_forme", "feuille": "Ventes", "cellule": "A1",
             "gras": True, "fond": "FFE699"},
        ]})
    info = fo.inspecter(resultat["chemin"])
    assert [f["nom"] for f in info["feuilles"]] == ["Ventes", "Cachee",
                                                    "Résumé"]
    assert "Supplément" in fo.lire(resultat["chemin"])
    # Tri d'une plage sans formule.
    fichier2 = tmp_path / "tri.xlsx"
    fichier2.write_bytes(xlsx_bytes())
    resultat2, _ = appliquer(donnees, {
        "fichier": str(fichier2),
        "actions": [{"type": "trier_plage", "feuille": "Ventes",
                     "plage": "A2:B2", "colonne": "A"}]})
    assert Path(resultat2["chemin"]).exists()


# ── 3. PowerPoint ───────────────────────────────────────────────────────────
def test_ppt_retirer_deplacer_dupliquer_sans_orphelin(tmp_path, donnees):
    fichier = tmp_path / "presentation.pptx"
    fichier.write_bytes(pptx_bytes())
    assert fo.inspecter(str(fichier))["diapositives"] == 3
    resultat, _ = appliquer(donnees, {
        "fichier": str(fichier),
        "actions": [{"type": "dupliquer_diapo", "diapo": 1},
                    {"type": "deplacer_diapo", "de": 4, "vers": 1},
                    {"type": "modifier_note", "diapo": 2,
                     "texte": "Note modifiée"},
                    {"type": "retirer_diapo", "diapo": 3}]})
    copie = Path(resultat["chemin"])
    info = fo.inspecter(str(copie))
    assert info["diapositives"] == 3
    # Aucun orphelin : toute relation pointe vers une partie présente,
    # toute diapositive présente est référencée.
    archive = fo.Archive(copie.read_bytes(), "PowerPoint")
    _, diapos = fo._ppt_diapos(archive)
    referencees = {partie for _, partie in diapos}
    presentes = {n for n in archive.noms()
                 if n.startswith("ppt/slides/slide")}
    assert presentes == referencees
    for nom in archive.noms():
        if nom.endswith(".rels"):
            proprietaire = nom.replace("/_rels/", "/")[:-5]
            for _, cible in fo._relations(archive, proprietaire).values() \
                    if proprietaire else []:
                if cible and "://" not in cible:
                    assert archive.a(fo._cible(proprietaire, cible)), \
                        (nom, cible)
    assert any("Note modifiée" in brut.decode("utf-8", errors="ignore")
               for brut in parties(copie.read_bytes()).values())


# ── 4. PDF ──────────────────────────────────────────────────────────────────
def test_pdf_fusion_extraction_rotation_formulaire(tmp_path, donnees):
    a = tmp_path / "a.pdf"
    a.write_bytes(pdf_bytes(2, formulaire=True))
    b = tmp_path / "b.pdf"
    b.write_bytes(pdf_bytes(1))
    resultat, _ = appliquer(donnees, {
        "fichier": str(a), "fichiers": [str(b)],
        "actions": [{"type": "fusionner"}]})
    assert fo.inspecter(resultat["chemin"])["pages"] == 3
    resultat, _ = appliquer(donnees, {
        "fichier": str(a),
        "actions": [{"type": "extraire_pages", "pages": [1]},
                    {"type": "tourner_pages", "pages": [1], "degres": 90},
                    {"type": "remplir_formulaire",
                     "champs": {"nom": "Valeur"}},
                    {"type": "numeroter"}]})
    info = fo.inspecter(resultat["chemin"])
    assert info["pages"] == 1 and info["formulaire"] == ["nom"]
    import pypdf
    lecteur = pypdf.PdfReader(resultat["chemin"])
    assert lecteur.pages[0].rotation == 90
    assert (lecteur.get_fields() or {})["nom"].value == "Valeur"
    with pytest.raises(fo.Erreur, match="ne réécrit pas les phrases"):
        fo.proposer({"fichier": str(a), "actions": [
            {"type": "remplacer_texte", "avant": "x", "apres": "y"}]})


# ── 5. Textes ───────────────────────────────────────────────────────────────
def test_textes_encodages_fins_de_ligne(tmp_path, donnees):
    cas = {
        "utf8.txt": ("café 2026\r\nligne\r\n".encode("utf-8"),
                     "café 2027\r\nligne\r\n".encode("utf-8")),
        "bom.txt": (b"\xef\xbb\xbf" + "café 2026\n".encode("utf-8"),
                    b"\xef\xbb\xbf" + "café 2027\n".encode("utf-8")),
        "cp1252.txt": ("café € 2026\r\n".encode("cp1252"),
                       "café € 2027\r\n".encode("cp1252")),
    }
    for nom, (avant, apres) in cas.items():
        fichier = tmp_path / nom
        fichier.write_bytes(avant)
        resultat, _ = appliquer(donnees, {
            "fichier": str(fichier),
            "actions": [{"type": "remplacer_texte", "avant": "2026",
                         "apres": "2027"}]})
        assert Path(resultat["chemin"]).read_bytes() == apres, nom
        assert fichier.read_bytes() == avant


# ── 6. Refus clairs, original intact ────────────────────────────────────────
def test_refus_ouvert_lecture_seule_protege_abime_piege(tmp_path, donnees):
    fichier = tmp_path / "contrat.docx"
    fichier.write_bytes(docx_bytes())
    (tmp_path / "~$ntrat.docx").write_bytes(b"verrou")
    # Lot 18-3 B : ouvert ne refuse plus ; sans Office joignable ici,
    # une copie est proposée avec la raison (mode Visible sinon).
    proposition = fo.proposer({"fichier": str(fichier), "actions": [
        {"type": "remplacer_texte", "avant": "2026", "apres": "2027"}]})
    assert "copie" in proposition["note"]
    (tmp_path / "~$ntrat.docx").unlink()
    fichier.chmod(0o444)
    try:
        with pytest.raises(fo.Erreur, match="lecture seule"):
            fo.proposer({"fichier": str(fichier), "actions": [
                {"type": "remplacer_texte", "avant": "2026",
                 "apres": "2027"}]})
    finally:
        fichier.chmod(0o644)
    abime = tmp_path / "abime.docx"
    abime.write_bytes(b"pas un zip")
    with pytest.raises(fo.Erreur, match="abîmé"):
        fo.inspecter(str(abime))
    piege = tmp_path / "piege.docx"
    piege.write_bytes(zip_bytes({
        "word/document.xml": f'<w:document xmlns:w="{W}"><w:body/></w:document>',
        "../evil.txt": "x"}))
    with pytest.raises(fo.Erreur, match="piégée"):
        fo.inspecter(str(piege))
    entite = tmp_path / "entite.docx"
    entite.write_bytes(zip_bytes({
        "word/document.xml": '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e "x">]>'
        f'<w:document xmlns:w="{W}"><w:body/></w:document>'}))
    with pytest.raises(fo.Erreur, match="piégée"):
        fo.inspecter(str(entite))
    assert fichier.read_bytes() == docx_bytes()


def test_proposer_ecrit_rien_et_fichier_change_refuse(tmp_path, donnees):
    fichier = tmp_path / "note.txt"
    fichier.write_text("année 2026\n", encoding="utf-8")
    demande = {"fichier": str(fichier), "actions": [
        {"type": "remplacer_texte", "avant": "2026", "apres": "2027"}]}
    proposition = fo.proposer(demande)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["data", "note.txt"]
    accorder(donnees, proposition)
    fichier.write_text("année 2026, modifiée entre-temps\n",
                       encoding="utf-8")
    with pytest.raises(fo.Erreur, match="a changé depuis la proposition"):
        fo.modifier({**demande, "proposition": proposition["proposition"],
                     "hash": proposition["hash"],
                     "empreinte": proposition["empreinte"]})
    assert not list(tmp_path.glob("*_modifié*"))


# ── 7. Nom piégé : rien n'est exécuté ───────────────────────────────────────
def test_nom_accents_espaces_et_dollar(tmp_path, donnees):
    fichier = tmp_path / "rapport été & l'an $(touch pwned).txt"
    fichier.write_text("année 2026\n", encoding="utf-8")
    resultat, _ = appliquer(donnees, {
        "fichier": str(fichier),
        "actions": [{"type": "remplacer_texte", "avant": "2026",
                     "apres": "2027"}]})
    assert Path(resultat["chemin"]).exists()
    assert not (tmp_path / "pwned").exists()
    assert not Path("pwned").exists()


# ── 8. Remplacer l'original : carte obligatoire, sauvegarde ────────────────
def test_remplacer_sans_carte_refuse_avec_carte_sauvegarde(tmp_path, donnees):
    fichier = tmp_path / "note.txt"
    fichier.write_text("année 2026\n", encoding="utf-8")
    demande = {"fichier": str(fichier), "remplacer_original": True,
               "actions": [{"type": "remplacer_texte", "avant": "2026",
                            "apres": "2027"}]}
    proposition = fo.proposer(demande)
    assert "original sera remplacé" in proposition["note"]
    with pytest.raises(fo.Erreur, match="accord manquant"):
        fo.modifier({**demande, "proposition": proposition["proposition"],
                     "hash": proposition["hash"],
                     "empreinte": proposition["empreinte"]})
    assert fichier.read_text(encoding="utf-8") == "année 2026\n"
    accorder(donnees, proposition)
    resultat = fo.modifier({**demande,
                            "proposition": proposition["proposition"],
                            "hash": proposition["hash"],
                            "empreinte": proposition["empreinte"]})
    assert resultat["chemin"] == str(fichier)
    assert fichier.read_text(encoding="utf-8") == "année 2027\n"
    sauvegarde = Path(resultat["sauvegarde"])
    assert sauvegarde.parent == donnees / "sauvegardes"
    assert sauvegarde.read_text(encoding="utf-8") == "année 2026\n"
    # La preuve est consommée : un second essai est refusé.
    proposition2 = fo.proposer({**demande, "actions": [
        {"type": "remplacer_texte", "avant": "2027", "apres": "2028"}]})
    with pytest.raises(fo.Erreur, match="accord manquant"):
        fo.modifier({**demande, "actions": [
            {"type": "remplacer_texte", "avant": "2027", "apres": "2028"}],
            "proposition": proposition2["proposition"],
            "hash": proposition2["hash"],
            "empreinte": proposition2["empreinte"]})


def test_copie_jamais_par_dessus_et_annuler(tmp_path, donnees):
    fichier = tmp_path / "note.txt"
    fichier.write_text("2026\n", encoding="utf-8")
    (donnees / "fichiers").mkdir(parents=True, exist_ok=True)
    (donnees / "fichiers" / "note_modifié.txt").write_text("déjà là\n", encoding="utf-8")
    resultat, _ = appliquer(donnees, {
        "fichier": str(fichier),
        "actions": [{"type": "remplacer_texte", "avant": "2026",
                     "apres": "2027"}]})
    assert Path(resultat["chemin"]).name == "note_modifié_2.txt"
    assert (donnees / "fichiers" / "note_modifié.txt").read_text(
        encoding="utf-8") == "déjà là\n"
    # Annuler : corbeille, accord de suppression obligatoire.
    with pytest.raises(fo.Erreur, match="accord manquant"):
        fo.annuler({"chemin": resultat["chemin"]})
    dossier = donnees / "documents"
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / "accord-suppression").write_text("1", encoding="ascii")
    fo.annuler({"chemin": resultat["chemin"]})
    assert not Path(resultat["chemin"]).exists()
    assert fichier.read_text(encoding="utf-8") == "2026\n"


# ── 9. Faux moteur COM ──────────────────────────────────────────────────────
def test_com_absent_delai_plantage_seule_instance_fermee(
        tmp_path, donnees, monkeypatch):
    ancien = tmp_path / "ancien.doc"
    ancien.write_bytes(b"ancien format binaire")
    demande = {"fichier": str(ancien),
               "actions": [{"type": "convertir"}]}
    monkeypatch.setattr(fo, "_detecteur_office",
                        lambda: {"word": False, "excel": False,
                                  "powerpoint": False})
    with pytest.raises(fo.Erreur, match="n'est pas installé"):
        fo.proposer(demande)
    monkeypatch.setattr(fo, "_detecteur_office",
                        lambda: {"word": True, "excel": False,
                                  "powerpoint": False})
    # Plantage du faux COM : refus clair, original intact.
    def plante(demande_com, delai):
        raise fo.Erreur("Microsoft Office n'a pas pu faire cette "
                        "modification : ton fichier n'a pas bougé")
    monkeypatch.setattr(fo, "_executeur_com", plante)
    # Proposer ne lance pas Office ; le plantage arrive à modifier.
    proposition = fo.proposer(demande)
    accorder(donnees, proposition)
    with pytest.raises(fo.Erreur, match="n'a pas pu"):
        fo.modifier({**demande, "proposition": proposition["proposition"],
                     "hash": proposition["hash"],
                     "empreinte": proposition["empreinte"]})
    assert ancien.read_bytes() == b"ancien format binaire"
    # Délai dépassé : seule notre instance (PID) est fermée.
    tues = []
    monkeypatch.setattr(fo, "_tuer_pid", lambda pid: tues.append(pid))
    monkeypatch.setattr(fo, "_executeur_com", None)
    vrai_run = fo.subprocess.run
    def faux_run(commande, **kwargs):
        # Le script aurait écrit le PID de SON instance Office.
        fichier_json = commande[-1]
        Path(fichier_json + ".pid").write_text("4242", encoding="ascii")
        raise fo.subprocess.TimeoutExpired(commande, kwargs.get("timeout"))
    monkeypatch.setattr(fo.subprocess, "run", faux_run)
    with pytest.raises(fo.Erreur, match="60 secondes"):
        fo._executer_com({"application": "word"})
    assert tues == [4242]
    monkeypatch.setattr(fo.subprocess, "run", vrai_run)
    # Conversion réussie par le faux COM : résultat en .docx, SAM le dit.
    def convertit(demande_com, delai):
        assert demande_com["application"] == "word"
        Path(demande_com["cible"]).write_bytes(docx_bytes())
    monkeypatch.setattr(fo, "_executeur_com", convertit)
    resultat, proposition = appliquer(donnees, demande)
    assert Path(resultat["chemin"]).name == "ancien_modifié.docx"
    assert ".docx" in proposition["note"]


def test_office_cherche_seulement_au_besoin(monkeypatch):
    appels = []
    monkeypatch.setattr(fo, "_detecteur_office",
                        lambda: appels.append(1) or {"word": True,
                                                      "excel": True,
                                                      "powerpoint": False})
    assert fo.office()["phrase"] == \
        "Microsoft Office : trouvé (Word, Excel)"
    assert appels == [1]


# ── fichiers comme les écrit vraiment Office ────────────────────────────────
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
W14 = "http://schemas.microsoft.com/office/word/2010/wordml"
WPS = "http://schemas.microsoft.com/office/word/2010/wordprocessingShape"


def avec(octets, **remplacements):
    contenu = parties(octets)
    contenu.update({k.replace("__", "/"): v
                    for k, v in remplacements.items()})
    return zip_bytes(contenu)


def test_word_declarations_gardees_et_zone_de_texte_une_fois():
    doc = (f'<w:document xmlns:mc="{MC}" xmlns:w14="{W14}" xmlns:w="{W}" '
           'xmlns:w15="urn:w15" mc:Ignorable="w14 w15"><w:body>'
           '<w:p w14:paraId="1"><w:r><mc:AlternateContent>'
           f'<mc:Choice xmlns:wps="{WPS}" Requires="wps"><w:txbxContent>'
           '<w:p><w:r><w:t>SA Exemple</w:t></w:r></w:p></w:txbxContent>'
           '</mc:Choice></mc:AlternateContent></w:r></w:p>'
           '<w:sectPr/></w:body></w:document>')
    octets, changements, _ = fo.modifier_word(
        avec(docx_bytes(), **{"word__document.xml": doc}),
        [{"type": "remplacer_texte", "avant": "SA", "apres": "SARL"}])
    xml = parties(octets)["word/document.xml"].decode()
    assert "SARL Exemple" in xml and len(changements) == 1
    declares = fo._declarations(xml.encode())
    for prefixe in ("w14", "w15", "wps", "mc"):
        assert prefixe in declares
    assert 'mc:Ignorable="w14 w15"' in xml and "ns0:" not in xml


def test_excel_nombre_date_et_calcul():
    feuille = (f'<worksheet xmlns="{X}"><sheetData><row r="1">'
               '<c r="A1"><v>46027</v></c><c r="B1"><v>2026</v></c>'
               '<c r="C1" t="s"><v>0</v></c><c r="D1"><f>B1</f><v>2026</v></c>'
               '</row></sheetData></worksheet>')
    rels = parties(xlsx_bytes())["xl/_rels/workbook.xml.rels"].decode()
    classeur = avec(xlsx_bytes(), **{
        "xl__worksheets__sheet1.xml": feuille,
        "xl__sharedStrings.xml": f'<sst xmlns="{X}"><si><r><rPr><b/></rPr>'
        '<t>An 2026</t></r></si></sst>',
        "xl__calcChain.xml": f'<calcChain xmlns="{X}"><c r="D1"/></calcChain>',
        "xl___rels__workbook.xml.rels": rels.replace(
            "</Relationships>", f'<Relationship Id="rId9" Type="{R}/calcChain"'
            ' Target="calcChain.xml"/></Relationships>')})
    octets, faits, _ = fo.modifier_excel(classeur, [
        {"type": "remplacer_texte", "avant": "2026", "apres": "2027"},
        {"type": "modifier_cellule", "cellule": "D1", "valeur": 5}])
    sortie = parties(octets)
    xml = sortie["xl/worksheets/sheet1.xml"].decode()
    assert "<v>46027</v>" in xml            # date : nombre caché intact
    assert "<v>2027</v>" in xml             # reste un nombre
    assert "<b" in xml and "An 2027" in xml  # gras gardé
    assert len(faits) == 3
    assert "xl/calcChain.xml" not in sortie
    assert b"calcChain" not in sortie["xl/_rels/workbook.xml.rels"]


def test_excel_insertion_au_milieu_refusee_si_autre_feuille_calcule():
    with pytest.raises(fo._BesoinOffice):
        fo.modifier_excel(xlsx_bytes(), [
            {"type": "ajouter_lignes", "feuille": "Ventes", "apres": 1,
             "lignes": [["x", 1]]}])


@pytest.mark.parametrize("verrou", ["~$classeur.xlsx", "~$asseur.xlsx"])
def test_fichier_ouvert_detecte(tmp_path, verrou):
    fichier = tmp_path / "classeur.xlsx"
    fichier.write_bytes(xlsx_bytes())
    (tmp_path / verrou).write_bytes(b"")
    with pytest.raises(fo.Erreur, match="ouvert ailleurs"):
        fo._lire_octets(str(fichier), pour_modifier=True)


def test_modifier_avec_le_seul_numero(donnees, tmp_path):
    fichier = tmp_path / "note.txt"
    fichier.write_text("an 2026", encoding="utf-8")
    proposition = fo.proposer({"fichier": str(fichier), "actions": [
        {"type": "remplacer_texte", "avant": "2026", "apres": "2027"}]})
    accorder(donnees, proposition)
    r = fo.modifier({"proposition": proposition["proposition"]})
    assert Path(r["chemin"]).read_text(encoding="utf-8") == "an 2027"
    # Rien à côté de l'original : tout reste dans le dossier de MarexGen.
    assert Path(r["chemin"]).parent == donnees / "fichiers"
    assert not list(tmp_path.glob("*_modifié*"))
    assert fichier.read_text(encoding="utf-8") == "an 2026"


def test_carte_ne_couvre_que_la_modification():
    from bridge_autorisations import proposition_office
    base = ("import json, subprocess\nsubprocess.run(['python', "
            "'src/fichiers_office.py', 'modifier'], input=json.dumps("
            "{'proposition': '0123456789abcdef'}), text=True)\n")
    assert proposition_office(base)[0] == "0123456789abcdef"
    assert proposition_office(
        base + "subprocess.run(['powershell', 'Remove-Item C:/x'])\n")[0] == ""


def test_carte_intacte_apres_le_masque_des_secrets(donnees, tmp_path):
    from bridge_securite import masquer
    fichier = tmp_path / "note.txt"
    fichier.write_text("an 2026", encoding="utf-8")
    p = fo.proposer({"fichier": str(fichier), "actions": [
        {"type": "remplacer_texte", "avant": "2026", "apres": "2027"}]})
    assert masquer(p["carte"]) == p["carte"]
