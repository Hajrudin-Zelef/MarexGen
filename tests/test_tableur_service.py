"""Lot 18-2 B : tableur_xlsx étendu + tableur_service (CLI JSON).

Aller-retour .xlsx (valeurs, formules, formats, feuilles, fusions,
volets figés), schéma SpreadsheetML (ordre des éléments, content
types), archive piégée, fichier abîmé, avertissements (graphique,
macro, image fabriqués en zip de test), CSV (accents, séparateurs,
texte « =… »), brouillons (reprise, abîmé mis de côté), écrasement
refusé sans accord, formules français ⇄ Excel. Aucun nom réel.
"""

import datetime
import io
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import tableur_service as service  # noqa: E402
import tableur_xlsx  # noqa: E402

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


@pytest.fixture()
def donnees(tmp_path, monkeypatch):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path / "data"))
    monkeypatch.delenv("MAREXGEN_DATA", raising=False)
    return tmp_path / "data"


def classeur_exemple():
    return {"feuilles": [{
        "nom": "Budget",
        "cellules": {
            "A1": {"v": "Budget de test",
                   "style": {"gras": True, "fond": "2E5136",
                             "couleur": "FFFFFF", "alignement": "centre"}},
            "A2": {"v": "Poste", "style": {"gras": True, "bordure": True}},
            "B2": {"v": "Montant", "style": {"gras": True,
                                             "bordure": True}},
            "A3": {"v": "Loyer"},
            "B3": {"v": 150000, "style": {"fmt": "montant"}},
            "A4": {"v": "Charges"},
            "B4": {"v": 25000, "style": {"fmt": "montant"}},
            "A5": {"v": "Total", "style": {"gras": True}},
            "B5": {"v": 175000, "f": "SOMME(B3:B4)",
                   "style": {"fmt": "montant", "gras": True}},
            "C3": {"v": 0.18, "style": {"fmt": "pourcentage"}},
            "D3": {"v": "2027-01-05", "style": {"fmt": "date"}},
            "E3": {"v": True},
            "F3": {"v": "#DIV/0!", "f": "1/0", "erreur": "#DIV/0!"},
            "A7": {"v": "Note longue", "style": {"italique": True,
                                                 "retour": True}},
        },
        "largeurs": {"A": 24, "B": 16},
        "hauteurs": {"1": 30},
        "figerLigne": True, "figerColonne": True,
        "fusions": ["A1:B1"], "filtre": True,
    }, {
        "nom": "Deuxième",
        "cellules": {"A1": {"v": "Autre feuille"},
                     "B1": {"v": 42, "style": {"fmt": "nombre"}}},
        "largeurs": {}, "hauteurs": {}, "figerLigne": False,
        "figerColonne": False, "fusions": [], "filtre": False,
    }], "feuilleActive": 0}


# ── xlsx : aller-retour complet ─────────────────────────────────────────────
def test_xlsx_aller_retour_complet():
    octets = tableur_xlsx.ecrire_classeur(
        service.classeur_json_vers_feuilles(classeur_exemple()))
    lu = tableur_xlsx.lire_classeur_complet(octets)
    assert lu["avertissements"] == []
    assert [f["nom"] for f in lu["feuilles"]] == ["Budget", "Deuxième"]
    feuille = lu["feuilles"][0]
    assert feuille["figer"] == 1 and feuille["figer_colonne"] == 1
    assert feuille["fusions"] == ["A1:B1"]
    assert feuille["filtre"].startswith("A1:")
    assert feuille["largeurs"] == {"A": 24.0, "B": 16.0}
    assert feuille["hauteurs"] == {1: 30.0}
    cellules = feuille["cellules"]
    assert cellules["A1"]["gras"] and cellules["A1"]["fond"] == "2E5136"
    assert cellules["A1"]["couleur"] == "FFFFFF"
    assert cellules["A1"]["alignement"] == "centre"
    assert cellules["A2"]["bordure"] is True
    assert cellules["B3"] == {"v": 150000, "fmt": "montant"}
    assert cellules["B5"]["f"] == "SUM(B3:B4)"
    assert cellules["B5"]["v"] == 175000
    assert cellules["C3"] == {"v": 0.18, "fmt": "pourcentage"}
    assert cellules["D3"]["v"] == datetime.date(2027, 1, 5)
    assert cellules["D3"]["fmt"] == "date"
    assert cellules["E3"]["v"] is True
    assert cellules["F3"]["erreur"] == "#DIV/0!"
    assert cellules["F3"]["f"] == "1/0"
    assert cellules["A7"]["italique"] and cellules["A7"]["retour"]
    # Compatibilité patch A : lignes de valeurs.
    assert feuille["lignes"][2][0] == "Loyer"
    assert feuille["lignes"][4][1] == 175000
    assert lu["feuilles"][1]["cellules"]["B1"] == {"v": 42, "fmt": "nombre"}


def test_xlsx_compat_documents():
    """Les appels existants de documents.py (lignes, figer, largeurs
    liste) continuent de marcher à l'identique."""
    octets = tableur_xlsx.ecrire_classeur([{
        "nom": "Devis", "largeurs": [44, 34], "figer": 6,
        "lignes": [[{"v": "Titre", "gras": True}, "Valeur"],
                   ["Nombre", {"v": 1234, "fmt": "montant"}],
                   ["Formule", {"v": 2468, "f": "B2*2"}],
                   ["Date", datetime.date(2027, 1, 5)]]}])
    feuilles = tableur_xlsx.lire_classeur(octets)
    assert feuilles[0]["lignes"][0] == ["Titre", "Valeur"]
    assert feuilles[0]["lignes"][1][1] == 1234
    assert feuilles[0]["lignes"][2][1] == 2468
    assert feuilles[0]["lignes"][3][1] == datetime.date(2027, 1, 5)
    assert feuilles[0]["figer"] == 6


def test_xlsx_schema_ordre_et_content_types():
    octets = tableur_xlsx.ecrire_classeur(
        service.classeur_json_vers_feuilles(classeur_exemple()))
    archive = zipfile.ZipFile(io.BytesIO(octets))
    noms = archive.namelist()
    assert noms[0] == "[Content_Types].xml"
    types = archive.read("[Content_Types].xml").decode()
    for part in ("/xl/workbook.xml", "/xl/worksheets/sheet1.xml",
                 "/xl/worksheets/sheet2.xml", "/xl/styles.xml",
                 "/xl/sharedStrings.xml"):
        assert f'PartName="{part}"' in types
    rels = archive.read("xl/_rels/workbook.xml.rels").decode()
    assert 'Target="worksheets/sheet1.xml"' in rels
    assert 'Target="styles.xml"' in rels
    assert 'Target="sharedStrings.xml"' in rels
    # Ordre officiel CT_Worksheet : dimension, sheetViews,
    # sheetFormatPr, cols, sheetData, autoFilter, mergeCells.
    import xml.etree.ElementTree as ET
    racine = ET.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    ordre = [e.tag.replace(NS, "") for e in racine]
    assert ordre == ["dimension", "sheetViews", "sheetFormatPr", "cols",
                     "sheetData", "autoFilter", "mergeCells"]
    styles = ET.fromstring(archive.read("xl/styles.xml"))
    assert [e.tag.replace(NS, "") for e in styles] == [
        "numFmts", "fonts", "fills", "borders", "cellStyleXfs",
        "cellXfs", "cellStyles"]
    classeur = ET.fromstring(archive.read("xl/workbook.xml"))
    assert [e.tag.replace(NS, "") for e in classeur] == ["sheets",
                                                         "calcPr"]


def test_xlsx_archive_piegee_et_abime():
    # Entité externe refusée.
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as z:
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e "x">]>'
                   "<workbook/>")
    with pytest.raises(tableur_xlsx.ErreurXlsx):
        tableur_xlsx.lire_classeur(tampon.getvalue())
    # Zip bomb petit : décompressé énorme annoncé, refusé sans lire.
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/workbook.xml", "<workbook/>")
        z.writestr("xl/worksheets/sheet1.xml",
                   b"0" * (tableur_xlsx.DECOMPRESSE_MAX + 1))
    with pytest.raises(tableur_xlsx.ErreurXlsx):
        tableur_xlsx.lire_classeur(tampon.getvalue())
    # Trop d'entrées.
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as z:
        for i in range(tableur_xlsx.ENTREES_MAX + 1):
            z.writestr(f"xl/part{i}.xml", "<x/>")
    with pytest.raises(tableur_xlsx.ErreurXlsx):
        tableur_xlsx.lire_classeur(tampon.getvalue())
    # Fichier abîmé / pas un zip.
    with pytest.raises(tableur_xlsx.ErreurXlsx):
        tableur_xlsx.lire_classeur(b"pas un zip")
    with pytest.raises(tableur_xlsx.ErreurXlsx):
        tableur_xlsx.lire_classeur(b"PK\x03\x04tronque")


def test_xlsx_avertissements_non_gardes():
    octets = tableur_xlsx.ecrire_classeur(
        [{"nom": "F", "lignes": [["A", 1]]}])
    tampon = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(octets)) as source, \
            zipfile.ZipFile(tampon, "w") as z:
        for nom in source.namelist():
            z.writestr(nom, source.read(nom))
        z.writestr("xl/charts/chart1.xml", "<chart/>")
        z.writestr("xl/media/image1.png", b"\x89PNG")
        z.writestr("xl/vbaProject.bin", b"macro")
        z.writestr("xl/pivotTables/pivotTable1.xml", "<pivot/>")
        z.writestr("xl/externalLinks/externalLink1.xml", "<link/>")
    lu = tableur_xlsx.lire_classeur_complet(tampon.getvalue())
    texte = " ".join(lu["avertissements"])
    for attendu in ("Graphiques", "Images", "Macros",
                    "Tableaux croisés", "Liens"):
        assert attendu in texte
    assert lu["feuilles"][0]["lignes"] == [["A", 1]]


# ── formules français ⇄ Excel ───────────────────────────────────────────────
@pytest.mark.parametrize("fr,excel", [
    ("SOMME(A1:A9)", "SUM(A1:A9)"),
    ("MOYENNE(B2;B4;10)", "AVERAGE(B2,B4,10)"),
    ("SI(A1>0;\"oui;non\";\"non\")", 'IF(A1>0,"oui;non","non")'),
    ("ARRONDI(A1*1,18;0)", "ROUND(A1*1.18,0)"),
    ("RECHERCHEV(A1;Feuille2!A:B;2;FAUX)",
     "VLOOKUP(A1,Feuille2!A:B,2,FALSE)"),
    ("SI.CONDITIONS(A1>10;\"grand\";VRAI;\"petit\")",
     '_xlfn.IFS(A1>10,"grand",TRUE,"petit")'),
    ("RECHERCHEX(A1;B:B;C:C)", "_xlfn.XLOOKUP(A1,B:B,C:C)"),
    ("CONCAT(A1;\" \";B1)", '_xlfn.CONCAT(A1," ",B1)'),
    ("NB.JOURS.OUVRES(A1;A2)", "NETWORKDAYS(A1,A2)"),
    ("SOMME.SI.ENS(C:C;A:A;\"x\";B:B;\">0\")",
     'SUMIFS(C:C,A:A,"x",B:B,">0")'),
    ("SIERREUR(A1/B1;#VALEUR!)", "IFERROR(A1/B1,#VALUE!)"),
    ("'Ma feuille'!A1+SOMME(B1:B2)", "'Ma feuille'!A1+SUM(B1:B2)"),
    ("AUJOURDHUI()+7", "TODAY()+7"),
    ("TEXTE(A1;\"0,00\")", 'TEXT(A1,"0,00")'),
])
def test_formules_aller_retour(fr, excel):
    assert service.formule_fr_vers_excel(fr) == excel
    assert service.formule_excel_vers_fr(excel) == fr


# ── service : enregistrer / ouvrir / liste ──────────────────────────────────
def test_service_enregistrer_ouvrir_liste(donnees):
    r = service.commande_enregistrer(
        {"classeur": classeur_exemple(), "nom": "Budget test",
         "annee": 2027})
    assert r["nom"] == "Budget test.xlsx"
    assert r["chemin"] == "documents/tableurs/2027/Budget test.xlsx"
    assert Path(r["chemin_absolu"]).is_file()
    ouvert = service.commande_ouvrir({"chemin": r["chemin"]})
    assert ouvert["copie"] is False
    assert ouvert["avertissements"] == []
    feuille = ouvert["classeur"]["feuilles"][0]
    assert feuille["cellules"]["B5"]["f"] == "SOMME(B3:B4)"
    assert feuille["cellules"]["B5"]["f_excel"] == "SUM(B3:B4)"
    assert feuille["cellules"]["B5"]["v"] == 175000
    assert feuille["cellules"]["A1"]["style"]["fond"] == "2E5136"
    assert feuille["figerLigne"] is True
    assert feuille["figerColonne"] is True
    assert feuille["fusions"] == ["A1:B1"]
    assert feuille["filtre"] is True
    # Largeurs rendues en unités Excel (lettres) ET pixels (numéros).
    assert feuille["largeurs"] == {"A": 24.0, "1": 173,
                                   "B": 16.0, "2": 117}
    # Date rendue en numéro de série Excel (2027-01-05).
    assert feuille["cellules"]["D3"]["v"] == 46392
    assert feuille["cellules"]["D3"]["style"]["format"] == "date"
    liste = service.commande_liste({})
    assert [f["nom"] for f in liste["fichiers"]] == ["Budget test.xlsx"]
    assert liste["fichiers"][0]["annee"] == 2027


def test_service_ecrasement_refuse_sans_accord(donnees):
    service.commande_enregistrer(
        {"classeur": classeur_exemple(), "nom": "Budget", "annee": 2027})
    with pytest.raises(service.Erreur) as info:
        service.commande_enregistrer(
            {"classeur": classeur_exemple(), "nom": "Budget",
             "annee": 2027})
    assert info.value.extra.get("existe") is True
    assert "existe déjà" in str(info.value)
    r = service.commande_enregistrer(
        {"classeur": classeur_exemple(), "nom": "Budget", "annee": 2027,
         "ecraser": True})
    assert Path(r["chemin_absolu"]).is_file()


def test_service_ouvrir_copie_et_chemins(donnees, tmp_path):
    externe = tmp_path / "ailleurs.xlsx"
    externe.write_bytes(tableur_xlsx.ecrire_classeur(
        [{"nom": "F", "lignes": [["A", 1]]}]))
    ouvert = service.commande_ouvrir({"chemin": str(externe)})
    assert ouvert["copie"] is True
    assert ouvert["classeur"]["feuilles"][0]["cellules"]["B1"]["v"] == 1
    with pytest.raises(service.Erreur):
        service.commande_ouvrir({"chemin": "../ailleurs.xlsx"})
    with pytest.raises(service.Erreur):
        service.commande_ouvrir({"chemin": "documents/tableurs/x.docx"})
    with pytest.raises(service.Erreur):
        service.commande_enregistrer(
            {"classeur": classeur_exemple(), "nom": "../Budget",
             "annee": 2027})


def test_service_exporter_pdf(donnees, monkeypatch):
    appels = {}

    class FauxPdf:
        class ErreurPDF(Exception):
            pass

        @staticmethod
        def generer_pdf_html(page_html, sortie, marges_mm=16, pied=None):
            appels["html"] = page_html
            Path(sortie).write_bytes(b"%PDF-1.4 test")

    monkeypatch.setitem(sys.modules, "pdf", FauxPdf)
    r = service.commande_exporter_pdf(
        {"classeur": classeur_exemple(), "nom": "Budget", "annee": 2027})
    assert r["nom"] == "Budget.pdf"
    assert Path(r["chemin_absolu"]).read_bytes().startswith(b"%PDF")
    assert "175 000 F CFA" in appels["html"]
    assert 'colspan="2"' in appels["html"]
    with pytest.raises(service.Erreur):
        service.commande_exporter_pdf(
            {"classeur": classeur_exemple(), "nom": "Budget",
             "annee": 2027})


# ── brouillons ──────────────────────────────────────────────────────────────
def test_brouillon_reprise_et_suppression(donnees):
    r = service.commande_brouillon_ecrire(
        {"classeur": classeur_exemple(), "nom": "Budget test"})
    lu = service.commande_brouillon_lire({"id": r["id"]})
    assert lu["classeur"]["feuilles"][0]["nom"] == "Budget"
    assert lu["nom"] == "Budget test"
    liste = service.commande_liste({})
    assert [b["id"] for b in liste["brouillons"]] == [r["id"]]
    assert service.commande_brouillon_supprimer(
        {"id": r["id"]}) == {"supprime": True}
    with pytest.raises(service.Erreur):
        service.commande_brouillon_lire({"id": r["id"]})


def test_brouillon_abime_mis_de_cote(donnees):
    r = service.commande_brouillon_ecrire(
        {"classeur": classeur_exemple(), "nom": "Budget test"})
    chemin = Path(service._chemin_brouillon(r["id"]))
    chemin.write_text("{json casse", encoding="utf-8")
    lu = service.commande_brouillon_lire({"id": r["id"]})
    assert lu["classeur"] is None
    assert lu["avertissements"] and "mis de côté" in lu["avertissements"][0]
    assert not chemin.exists()
    cote = chemin.parent / lu["mis_de_cote"]
    assert cote.is_file()                       # jamais effacé
    assert cote.read_text(encoding="utf-8") == "{json casse"
    # Le fichier mis de côté n'apparaît pas comme brouillon reprenable.
    assert service.commande_liste({})["brouillons"] == []


# ── CSV ─────────────────────────────────────────────────────────────────────
def test_csv_accents_separateurs_texte_egal(donnees, tmp_path):
    brut = ("Nom;Montant;Note\r\n"
            "Café;1 234,50;=SOMME(A1:A2)\r\n"
            "Thé;25,5;+33600000000\r\n"
            "Code;007;@utilisateur\r\n").encode("cp1252")
    chemin = tmp_path / "export.csv"
    chemin.write_bytes(brut)
    lu = service.commande_csv_lire({"chemin": str(chemin)})
    assert lu["separateur"] == ";" and lu["encodage"] == "cp1252"
    assert lu["copie"] is True
    cellules = lu["classeur"]["feuilles"][0]["cellules"]
    assert cellules["A2"]["v"] == "Café"
    assert cellules["B2"]["v"] == "1 234,50"    # espace : pas un nombre
    assert cellules["C2"]["v"] == "=SOMME(A1:A2)"
    assert "f" not in cellules["C2"]            # reste du texte
    assert cellules["B3"]["v"] == 25.5
    assert cellules["C3"]["v"] == "+33600000000"
    assert cellules["B4"]["v"] == "007"
    assert cellules["C4"]["v"] == "@utilisateur"


def test_csv_aller_retour(donnees):
    classeur = {"feuilles": [{"nom": "F", "cellules": {
        "A1": {"v": "Nom"}, "B1": {"v": "Montant"},
        "A2": {"v": "Café"}, "B2": {"v": 25.5},
        "A3": {"v": "=texte"}, "B3": {"v": -3},
    }}], "feuilleActive": 0}
    r = service.commande_csv_ecrire(
        {"classeur": classeur, "nom": "Export", "annee": 2027})
    assert r["nom"] == "Export.csv"
    octets = Path(r["chemin_absolu"]).read_bytes()
    assert octets.startswith(b"\xef\xbb\xbf")   # accents OK dans Excel
    assert b"'=texte" in octets                 # protégé pour Excel
    lu = service.commande_csv_lire({"chemin": r["chemin"]})
    cellules = lu["classeur"]["feuilles"][0]["cellules"]
    assert cellules["A2"]["v"] == "Café"
    assert cellules["B2"]["v"] == 25.5
    assert cellules["A3"]["v"] == "=texte"      # apostrophe retirée
    assert cellules["B3"]["v"] == -3
    with pytest.raises(service.Erreur):
        service.commande_csv_ecrire(
            {"classeur": classeur, "nom": "Export", "annee": 2027})


def test_service_alias_frontend(donnees):
    """Le frontend parle format/retourLigne, largeurs en pixels à clés
    numériques, dates en série : le service accepte et rend les deux."""
    classeur = {"feuilles": [{"nom": "F", "cellules": {
        "A1": {"v": 46392, "style": {"format": "date"}},
        "A2": {"v": "x", "style": {"retourLigne": True}},
    }, "largeurs": {"1": 173, "2": 117}}], "feuilleActive": 0}
    r = service.commande_enregistrer(
        {"classeur": classeur, "nom": "Alias", "annee": 2027})
    ouvert = service.commande_ouvrir({"chemin": r["chemin"]})
    feuille = ouvert["classeur"]["feuilles"][0]
    assert feuille["cellules"]["A1"]["v"] == 46392
    assert feuille["cellules"]["A1"]["style"]["fmt"] == "date"
    assert feuille["cellules"]["A2"]["style"]["retour"] is True
    assert feuille["cellules"]["A2"]["style"]["retourLigne"] is True
    assert feuille["largeurs"]["A"] == pytest.approx(24.0)
    assert feuille["largeurs"]["1"] == 173


# ── CLI JSON (comme documents.py) ───────────────────────────────────────────
def test_cli_json(donnees):
    env = dict(os.environ, MAREXGEN_APP=str(donnees))
    proc = subprocess.run(
        [sys.executable, str(RACINE / "src" / "tableur_service.py"),
         "enregistrer"],
        input=json.dumps({"classeur": classeur_exemple(),
                          "nom": "Budget", "annee": 2027}),
        capture_output=True, text=True, env=env, timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)["nom"] == "Budget.xlsx"
    proc = subprocess.run(
        [sys.executable, str(RACINE / "src" / "tableur_service.py"),
         "enregistrer"],
        input=json.dumps({"classeur": classeur_exemple(),
                          "nom": "Budget", "annee": 2027}),
        capture_output=True, text=True, env=env, timeout=60)
    assert proc.returncode == 1
    erreur = json.loads(proc.stdout)
    assert erreur["existe"] is True and "existe déjà" in erreur["erreur"]


# ── lot 18-2B point 8 : références A:A conservées ───────────────────────────
def test_plage_entiere_detection_et_traduction():
    assert service.formule_plage_entiere("SUM(A:A)")
    assert service.formule_plage_entiere("SUM($A:$A)")
    assert service.formule_plage_entiere("SUM(1:1)")
    assert service.formule_plage_entiere("SUM(Prix!B:B)")
    assert not service.formule_plage_entiere("SUM(A1:A9)")
    assert not service.formule_plage_entiere('IF(A1="A:A",1,2)')
    assert service.formule_fr_vers_excel("SOMME(A:A)") == "SUM(A:A)"
    assert service.formule_excel_vers_fr("SUM(A:A)") == "SOMME(A:A)"


def test_ouvrir_a_a_formule_valeur_et_avertissement(donnees, tmp_path):
    # Fichier « Excel » avec SUM(A:A) et sa dernière valeur calculée.
    externe = tmp_path / "total-colonne.xlsx"
    externe.write_bytes(tableur_xlsx.ecrire_classeur([{
        "nom": "Feuille",
        "cellules": {
            "A2": {"v": 100}, "A3": {"v": 200},
            "B1": {"v": 12345, "f": "SUM(A:A)"},
        }}]))
    ouvert = service.commande_ouvrir({"chemin": str(externe)})
    cellule = ouvert["classeur"]["feuilles"][0]["cellules"]["B1"]
    assert cellule["f"] == "SOMME(A:A)"          # formule d'origine gardée
    assert cellule["f_excel"] == "SUM(A:A)"
    assert cellule["v"] == 12345                 # dernière valeur, pas 0
    assert any("A:A" in a and "conservée" in a
               for a in ouvert["avertissements"])
    # Aller-retour : réenregistré tel quel, relu à l'identique.
    r = service.commande_enregistrer(
        {"classeur": ouvert["classeur"], "nom": "Total colonne",
         "annee": 2027})
    relu = service.commande_ouvrir({"chemin": r["chemin"]})
    cellule2 = relu["classeur"]["feuilles"][0]["cellules"]["B1"]
    assert cellule2["f_excel"] == "SUM(A:A)"
    assert cellule2["v"] == 12345
    assert any("A:A" in a for a in relu["avertissements"])


# ── relecture 18-2 B ────────────────────────────────────────────────────────
def test_autre_disque_windows_ouvert_en_copie(tmp_path, monkeypatch):
    import tableur_service as ts

    def autre_disque(chemins):
        raise ValueError("Paths don't have the same drive")

    monkeypatch.setattr(ts.os.path, "commonpath", autre_disque)
    assert ts._chemin_lecture(str(tmp_path / "a.xlsx"))[1] is True


def test_csv_telephone_et_imei_gardes():
    import tableur_service as ts
    for texte in ("+2250748023566", "0748023566", "3512345678901234"):
        assert ts._valeur_csv(texte, ";") == texte
    assert ts._valeur_csv("-12", ";") == -12


def test_erreur_ecrite_au_format_excel():
    import tableur_service as ts
    import tableur_xlsx
    octets = tableur_xlsx.ecrire_classeur(ts.classeur_json_vers_feuilles(
        {"feuilles": [{"nom": "F", "cellules": {
            "A1": {"f": "TOTO(1)", "v": "#NOM?", "erreur": "#NOM?"}}}]}))
    import io
    import zipfile
    xml = zipfile.ZipFile(io.BytesIO(octets)).read(
        "xl/worksheets/sheet1.xml").decode()
    assert "#NAME?" in xml and "#NOM?" not in xml


def test_sam_demande_accord_pour_enregistrer():
    import bridge_autorisations as ba
    code = "import subprocess\nsubprocess.run(['python','src/tableur_service.py','%s'])"
    assert ba.semble_ecriture(code % "enregistrer", "python") is True
    assert ba.semble_ecriture(code % "ouvrir", "python") is False


def test_pdf_garde_les_couleurs_du_volet():
    import tableur_service as ts
    page = ts._html_classeur({"feuilles": [{"nom": "F", "cellules": {"A1": {
        "v": "x", "style": {"couleur": "#C0392B", "fond": "F1C40F"}}}}]})
    assert "color:#C0392B" in page and "background:#F1C40F" in page


# ── lot 18-2 D ──────────────────────────────────────────────────────────────
def test_aller_retour_excel_bordures_police_page_notes():
    import io
    import xml.dom.minidom
    import zipfile

    import tableur_service as ts
    import tableur_xlsx
    style = {"police": "Arial", "taille": 14, "souligne": True, "barre": True,
             "vertical": "haut",
             "bordures": {"b": {"s": "double"}, "h": {"s": "fin",
                                                       "c": "#C00000"}}}
    page = {"orientation": "paysage", "format": "A3", "marges": "etroites",
            "ajuster": "page", "titres": True, "centrer": True,
            "quadrillage": True, "zone": "A1:C9"}
    classeur = {"feuilles": [{
        "nom": "L'été & co", "protegee": True, "quadrillage": False,
        "page": page, "listes": [{"plage": "B2:B9", "valeurs": ["Payé", "Dû"]}],
        "cellules": {"A1": {"v": "x", "style": style, "note": "À <voir>"},
                     "B1": {"v": 1, "style": {"bordure": True}}}}]}
    octets = tableur_xlsx.ecrire_classeur(
        ts.classeur_json_vers_feuilles(classeur))
    with zipfile.ZipFile(io.BytesIO(octets)) as z:
        for nom in z.namelist():
            xml.dom.minidom.parseString(z.read(nom))
        feuille = z.read("xl/worksheets/sheet1.xml").decode()
    ordre = [feuille.index(b) for b in (
        "<sheetPr", "<sheetViews", "<sheetData", "<sheetProtection",
        "<dataValidations", "<printOptions", "<pageMargins", "<pageSetup",
        "<legacyDrawing")]
    assert ordre == sorted(ordre)
    lu = tableur_xlsx.lire_classeur_complet(octets)
    assert lu["avertissements"] == []
    f = ts.feuilles_vers_classeur_json(lu["feuilles"])["feuilles"][0]
    assert f["page"] == page and f["protegee"] is True
    assert f["quadrillage"] is False
    assert f["listes"] == classeur["feuilles"][0]["listes"]
    a1 = f["cellules"]["A1"]
    assert a1["note"] == "À <voir>" and a1["style"] == style
    assert f["cellules"]["B1"]["style"] == {"bordure": True}
