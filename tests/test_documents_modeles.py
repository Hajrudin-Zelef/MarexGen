"""Lot 18-1 B : éditeur de modèles — backend (src/documents.py).

Modèles nommés/dupliqués, candidat + brouillon persistant, valider
seulement applique, essai/aperçu candidat, export/import avec
dupliqués, anciens formats toujours lus, logo taille/place, portée
globale ou seulement ce modèle, écritures réservées à l'appli
(SAM refusé, Godmode compris). Aucun nom réel : données d'exemple.
"""

import base64
import binascii
import copy
import hashlib
import json
import os
import struct
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import documents  # noqa: E402
import documents_suivi  # noqa: E402
import documents_word  # noqa: E402
from bridge_securite import code_touche_fichier_protege  # noqa: E402


@pytest.fixture()
def donnees(tmp_path, monkeypatch):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path / "data"))
    monkeypatch.delenv("MAREXGEN_DATA", raising=False)
    documents.assurer_dossiers(2027)
    # Comme lancé par l'écran : clé de l'app et son empreinte.
    monkeypatch.setenv("MAREXGEN_CLE_APPLI", "cle-de-test")
    Path(documents.dossier_signature_cachet(), "appli.sha256").write_text(
        hashlib.sha256(b"cle-de-test").hexdigest(), encoding="ascii")
    return tmp_path / "data"


@pytest.fixture()
def pdf_factice(monkeypatch):
    """PDF de contrôle factice : les tests de modèle n'ont pas besoin
    de Chromium (l'essai réel est testé à part)."""
    def generer(page_html, sortie, marges_mm, pied):
        Path(sortie).write_bytes(b"%PDF-1.4 factice")
    monkeypatch.setattr(documents, "generer_pdf_document", generer)
    monkeypatch.setattr(documents_word, "generer_pdf_document", generer)
    monkeypatch.setattr(documents_suivi, "generer_pdf_document", generer)


def texte_docx(chemin):
    with zipfile.ZipFile(chemin) as z:
        xml = z.read("word/document.xml").decode("utf-8")
        noms = z.namelist()
    racine = ET.fromstring(xml)
    texte = "\n".join(t.text or "" for t in racine.iter(
        "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"))
    return texte, xml, noms


def devis_donnees(**kw):
    d = {"client": {"nom": "Client Test", "contact": "Mme Test",
                    "adresse": "Rue Test"},
         "objet": "Objet test", "date": "2027-01-05",
         "lignes": [{"designation": "Article", "quantite": 2,
                     "prix_unitaire": 1000}]}
    d.update(kw)
    return d


def candidat():
    return copy.deepcopy(documents.modeles_lire()["candidat"])


def modele_de(cand, type_doc="devis", id_=None):
    entree = cand["types"][type_doc]
    voulu = id_ or entree["utilise"]
    return next(m for m in entree["modeles"] if m["id"] == voulu)


def bloc_de(modele, id_):
    return next(b for b in modele["blocs"] if b["id"] == id_)


def png_logo(largeur=100, hauteur=50):
    ihdr = struct.pack(">IIBBBBB", largeur, hauteur, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + ihdr \
        + b"\x00\x00\x00\x00"


def _morceau(genre, contenu):
    return (struct.pack(">I", len(contenu)) + genre + contenu
            + struct.pack(">I", binascii.crc32(genre + contenu)
                          & 0xFFFFFFFF))


def png_signature(largeur=400, hauteur=120):
    brut = b"".join(b"\x00" + bytes((29, 63, 174, 255)) * largeur
                    for _ in range(hauteur))
    return (b"\x89PNG\r\n\x1a\n"
            + _morceau(b"IHDR", struct.pack(
                ">IIBBBBB", largeur, hauteur, 8, 6, 0, 0, 0))
            + _morceau(b"IDAT", zlib.compress(brut))
            + _morceau(b"IEND", b""))


# ── brief 1 : déplacer, cacher, côte à côte, recolorer ──────────────────────
def test_apercu_et_essai_candidat_sans_valider(donnees):
    cand = candidat()
    modele = modele_de(cand)
    par_id = {b["id"]: b for b in modele["blocs"]}
    par_id["signatures"]["visible"] = False
    par_id["conditions"]["largeur"] = "demi"
    par_id["montant-lettres"]["largeur"] = "demi"
    par_id["titre"]["titre"] = "Devis & cie"
    ordre = ["entete", "titre", "informations", "lignes", "totaux",
             "conditions", "montant-lettres", "signatures", "pied"]
    modele["blocs"] = [par_id[i] for i in ordre]
    cand["theme"]["couleur_principale"] = "#7a1f3d"

    apercu = documents.modeles_apercu(
        {"type": "devis", "id": "principal", "candidat": cand})
    html = apercu["html"]
    assert "#7a1f3d" in html
    assert html.index('data-bloc="conditions"') < \
        html.index('data-bloc="montant-lettres"')
    # Bloc caché : repère data-cache pour l'écran, texte échappé.
    assert 'data-bloc="signatures" data-cache="1"' in html
    assert "Devis &amp; cie" in html
    assert 'data-genre="signature"' not in html
    assert 'data-genre="cachet"' not in html
    caches = {b["id"]: b["cache"] for b in apercu["blocs"]}
    assert caches["signatures"] is True and caches["lignes"] is False

    # Essai Word + PDF d'exemple : même ordre, mêmes textes, aucun
    # numéro réel réservé, rien n'est validé.
    avant = documents.prochain_numero_devis(2027, "DEV")
    essai = documents.modeles_essai(
        {"type": "devis", "id": "principal", "candidat": cand,
         "format": "word"})
    assert essai["numero"] == "DEV2027-001"          # numéro d'exemple
    assert documents.prochain_numero_devis(2027, "DEV") == avant
    texte, xml, _noms = texte_docx(essai["chemin_word"])
    assert "Devis & cie" in texte
    assert "Bon pour accord" not in texte            # bloc caché
    assert texte.index("Conditions") < texte.index("Montant en lettres")
    assert "7A1F3D" in xml                           # recoloré
    if essai["chemin_pdf"]:
        assert Path(essai["chemin_pdf"]).read_bytes().startswith(b"%PDF")
        assert documents.compter_pages_pdf(
            Path(essai["chemin_pdf"]).read_bytes()) >= 1
    else:
        # Machine de dev sans Chromium : Word créé, PDF dit impossible
        # (sur Windows, Playwright produit le PDF d'essai).
        assert "PDF impossible" in essai["note"]
    # L'appliqué n'a pas bougé : titre et couleur d'origine.
    applique = documents.modeles_lire()["applique"]
    assert bloc_de(modele_de(applique), "titre")["titre"] == "Devis"
    assert applique["theme"]["couleur_principale"] != "#7a1f3d"
    assert 'data-cache="1"' not in documents.apercu_html("devis")


def test_essai_word_et_pdf_produits(donnees, pdf_factice):
    essai = documents.modeles_essai(
        {"type": "visite", "candidat": candidat(), "format": "pdf"})
    assert essai["essai"] is True and essai["format"] == "pdf"
    assert Path(essai["chemin_word"]).exists()
    assert Path(essai["chemin_pdf"]).read_bytes().startswith(b"%PDF")
    assert essai["signe"] == {"signature": False, "cachet": False}


def test_totaux_caches_avertissement(donnees, pdf_factice):
    cand = candidat()
    bloc_de(modele_de(cand), "totaux")["visible"] = False
    apercu = documents.modeles_apercu({"type": "devis", "candidat": cand})
    assert any("totaux" in a for a in apercu["avertissements"])
    cand["theme"]["couleur_texte"] = "#eeeeee"
    apercu = documents.modeles_apercu({"type": "devis", "candidat": cand})
    assert any("peu lisible" in a for a in apercu["avertissements"])


# ── brief 2 : devis 1 et 40 lignes, modèle modifié, montants ────────────────
def test_devis_1_et_40_lignes_modele_modifie(donnees, pdf_factice):
    cand = candidat()
    modele = modele_de(cand)
    bloc_de(modele, "titre")["titre"] = "Devis modifié"
    bloc_de(modele, "conditions")["visible"] = False
    documents.modeles_valider({"candidat": cand})
    for nb in (1, 40):
        lignes = [{"designation": f"Article {i}", "quantite": 1,
                   "prix_unitaire": 1000} for i in range(1, nb + 1)]
        r = documents.creer_document(
            "devis", devis_donnees(lignes=lignes), formats=("word",))
        assert r["calcule"]["total_ht"] == nb * 1000
        assert r["calcule"]["montant_tva"] == nb * 180
        assert r["calcule"]["total_ttc"] == nb * 1180
        texte, _xml, _noms = texte_docx(r["chemin_word"])
        assert "Devis modifié" in texte
        assert f"Article {nb}" in texte              # rien de coupé
        assert documents.formater_montant(nb * 1180) in texte


# ── brief 4 : dupliquer, utiliser, anciens documents intacts ────────────────
def test_dupliquer_utiliser_valider(donnees, pdf_factice):
    ancien = documents.creer_document("devis", devis_donnees(),
                                      formats=("word",))
    octets_ancien = Path(ancien["chemin_word"]).read_bytes()

    cand = candidat()
    r = documents.modeles_dupliquer(
        {"type": "devis", "id": "principal", "candidat": cand,
         "nom": "Devis spécial"})
    cand = r["candidat"]
    copie = modele_de(cand, "devis", "principal-copie")
    bloc_de(copie, "titre")["titre"] = "Devis spécial"
    # Pas encore utilisé, pas encore validé : rien ne change.
    assert documents.modeles_lire()["applique"]["types"]["devis"][
        "utilise"] == "principal"
    cand = documents.modeles_utiliser(
        {"type": "devis", "id": "principal-copie",
         "candidat": cand})["candidat"]
    documents.modeles_valider({"candidat": cand})

    # Formulaire, création (SAM), vierge et nouvelle version prennent
    # le modèle utilisé ; l'ancien document ne bouge pas.
    assert documents.formulaire_document("devis")["type"] == "devis"
    nouveau = documents.creer_document("devis", devis_donnees(),
                                       formats=("word",))
    texte, _x, _n = texte_docx(nouveau["chemin_word"])
    assert "Devis spécial" in texte
    assert Path(ancien["chemin_word"]).read_bytes() == octets_ancien
    vierge = documents.creer_document("devis", vierge=True,
                                      avec_json=False, formats=("word",))
    texte, _x, _n = texte_docx(vierge["chemin_word"])
    assert "Devis spécial" in texte
    version = documents.creer_document(
        "devis", {"_base": ancien["chemin_json"]}, formats=("word",))
    texte, _x, _n = texte_docx(version["chemin_word"])
    assert "Devis spécial" in texte
    assert version["numero"].endswith("-V2")


def test_max_renommer_supprimer_retablir(donnees):
    cand = candidat()
    for i in range(9):
        cand = documents.modeles_dupliquer(
            {"type": "devis", "id": "principal", "candidat": cand,
             "nom": f"Variante {i}"})["candidat"]
    assert len(cand["types"]["devis"]["modeles"]) == 10
    with pytest.raises(documents.Erreur, match="10 modèles"):
        documents.modeles_dupliquer(
            {"type": "devis", "id": "principal", "candidat": cand})
    with pytest.raises(documents.Erreur, match="déjà porté"):
        documents.modeles_renommer(
            {"type": "devis", "id": "principal", "nom": "variante 0",
             "candidat": cand})
    cand = documents.modeles_renommer(
        {"type": "devis", "id": "principal", "nom": "Principal renommé",
         "candidat": cand})["candidat"]
    # Le modèle utilisé ne se supprime pas.
    with pytest.raises(documents.Erreur, match="utilisé"):
        documents.modeles_supprimer(
            {"type": "devis", "id": "principal", "candidat": cand})
    autre = cand["types"]["devis"]["modeles"][1]["id"]
    bloc_de(modele_de(cand, "devis", autre), "titre")["titre"] = "Autre"
    cand = documents.modeles_retablir(
        {"type": "devis", "id": autre, "candidat": cand})["candidat"]
    assert bloc_de(modele_de(cand, "devis", autre), "titre")["titre"] \
        == "Devis"
    cand = documents.modeles_supprimer(
        {"type": "devis", "id": autre, "candidat": cand})["candidat"]
    assert len(cand["types"]["devis"]["modeles"]) == 9
    # Rien n'est appliqué avant Valider.
    assert len(documents.modeles_lire()["applique"]["types"]["devis"]
               ["modeles"]) == 1


def test_brouillon_persistant_abandon_valider(donnees):
    cand = candidat()
    bloc_de(modele_de(cand), "titre")["titre"] = "Brouillon titre"
    documents.modeles_brouillon_ecrire({"candidat": cand})
    etat = documents.modeles_lire()
    assert etat["brouillon"]["candidat"]["types"]["devis"]["modeles"][0][
        "blocs"][1]["titre"] == "Brouillon titre"
    assert bloc_de(modele_de(etat["applique"]), "titre")["titre"] == "Devis"
    # Candidat invalide : brouillon précédent et appliqué intacts.
    mauvais = copy.deepcopy(cand)
    mauvais["types"]["devis"]["utilise"] = "inconnu"
    with pytest.raises(documents.Erreur):
        documents.modeles_brouillon_ecrire({"candidat": mauvais})
    with pytest.raises(documents.Erreur):
        documents.modeles_valider({"candidat": mauvais})
    assert documents.modeles_lire()["brouillon"] is not None
    # Abandon, puis nouveau brouillon validé : brouillon effacé.
    assert documents.modeles_brouillon_abandonner({})["brouillon"] is None
    documents.modeles_brouillon_ecrire({"candidat": cand})
    etat = documents.modeles_valider({"candidat": cand})
    assert etat["brouillon"] is None
    assert bloc_de(modele_de(etat["applique"]), "titre")["titre"] \
        == "Brouillon titre"


def test_validation_candidat_champ_par_champ(donnees):
    cand = candidat()
    for mauvais in (
            {**cand, "inconnu": 1},
            {**cand, "theme": {"couleur_principale": "rouge"}},
            {**cand, "logo": {"position": "milieu"}},
            {**cand, "logo": {"fichier": "../secret.png"}},
            {**cand, "types": {"devis": cand["types"]["devis"]}},
    ):
        with pytest.raises(documents.Erreur):
            documents.modeles_valider({"candidat": mauvais})
    assert documents.modeles_lire()["applique"] == candidat()


# ── portée du thème et du logo : global ou seulement ce modèle ──────────────
def test_portee_theme_globale_et_modele(donnees, pdf_factice):
    cand = candidat()
    cand["theme"]["couleur_principale"] = "#112233"
    modele_de(cand)["theme"] = {"couleur_principale": "#445566",
                                "police": "Arial"}   # = global : élagué
    documents.modeles_valider({"candidat": cand})
    applique = documents.modeles_lire()["applique"]
    assert modele_de(applique)["theme"] == {
        "couleur_principale": "#445566"}
    assert "#445566" in documents.apercu_html("devis")
    assert "#112233" in documents.apercu_html("intervention")
    assert "#445566" not in documents.apercu_html("intervention")


def test_logo_taille_place_global_et_modele(donnees, tmp_path,
                                           pdf_factice):
    source = tmp_path / "logo.png"
    source.write_bytes(png_logo())
    choisi = documents.modeles_logo_choisir(str(source))["logo"]
    assert choisi["fichier"].endswith(".png")
    # Choisi mais pas validé : le logo appliqué ne change pas.
    assert documents.modeles_lire()["applique"]["logo"]["fichier"] == ""
    cand = candidat()
    cand["logo"] = {"fichier": choisi["fichier"], "taille_mm": 30,
                    "position": "droite"}
    modele_de(cand)["logo"] = {"taille_mm": 70, "position": "centre"}
    apercu = documents.modeles_apercu({"type": "devis", "candidat": cand})
    assert "entete-logo-centre" in apercu["html"]
    assert "max-width:70.0mm" in apercu["html"]
    assert "data:image/png;base64," in apercu["html"]
    documents.modeles_valider({"candidat": cand})
    assert "entete-logo-centre" in documents.apercu_html("devis")
    html_inter = documents.apercu_html("intervention")
    assert "entete-logo-droite" in html_inter
    assert "max-width:30.0mm" in html_inter
    r = documents.creer_document("devis", devis_donnees(),
                                 formats=("word",))
    _texte, xml, noms = texte_docx(r["chemin_word"])
    assert any(n.startswith("word/media/logo") for n in noms)
    assert 'w:jc w:val="center"' in xml


# ── brief 5 : anciens formats, export/import, import abîmé ──────────────────
def test_ancien_modele_json_toujours_lu(donnees, pdf_factice):
    blocs = copy.deepcopy(documents.TYPES["devis"]["blocs"])
    bloc_de({"blocs": blocs}, "titre")["titre"] = "Ancien modèle"
    chemin = donnees / "documents" / "modeles" / "devis.json"
    chemin.write_text(json.dumps(
        {"version": 1, "type": "devis",
         "theme": {"couleur_principale": "#123456"}, "blocs": blocs}),
        encoding="utf-8")
    etat = documents.modeles_lire()
    assert bloc_de(modele_de(etat["applique"]), "titre")["titre"] \
        == "Ancien modèle"
    assert "#123456" in documents.apercu_html("devis")
    r = documents.creer_document("devis", devis_donnees(),
                                 formats=("word",))
    texte, _x, _n = texte_docx(r["chemin_word"])
    assert "Ancien modèle" in texte


def test_ancien_theme_exporte_toujours_lu(donnees, tmp_path):
    blocs = copy.deepcopy(documents.TYPES["devis"]["blocs"])
    bloc_de({"blocs": blocs}, "titre")["titre"] = "Thème ancien"
    ancien = {"version": 1,
              "reglages": {"theme": {"couleur_principale": "#654321"},
                           "societe": {"nom": "Société Test"}},
              "modeles": {"devis": {"version": 1, "type": "devis",
                                    "blocs": blocs}},
              "logo_base64": ""}
    chemin = tmp_path / "ancien-theme.json"
    chemin.write_text(json.dumps(ancien), encoding="utf-8")
    documents.importer_theme(str(chemin))
    etat = documents.modeles_lire()
    assert bloc_de(modele_de(etat["applique"]), "titre")["titre"] \
        == "Thème ancien"
    assert etat["applique"]["theme"]["couleur_principale"] == "#654321"
    # Les types absents de l'import gardent leurs modèles.
    assert len(etat["applique"]["types"]["visite"]["modeles"]) == 1


def test_export_import_avec_dupliques(donnees, tmp_path, pdf_factice):
    cand = candidat()
    cand = documents.modeles_dupliquer(
        {"type": "devis", "id": "principal", "candidat": cand,
         "nom": "Variante export"})["candidat"]
    cand = documents.modeles_utiliser(
        {"type": "devis", "id": "principal-copie",
         "candidat": cand})["candidat"]
    bloc_de(modele_de(cand, "devis", "principal-copie"),
            "titre")["titre"] = "Variante export"
    documents.modeles_valider({"candidat": cand})
    exporte = documents.modeles_exporter({})
    assert exporte["modeles_par_type"]["devis"]["utilise"] \
        == "principal-copie"
    assert len(exporte["modeles_par_type"]["devis"]["modeles"]) == 2
    assert exporte["modeles"]["devis"]["blocs"][1]["titre"] \
        == "Variante export"
    chemin = tmp_path / "export.json"
    chemin.write_text(json.dumps(exporte), encoding="utf-8")
    # On casse l'état, puis l'import le rétablit.
    documents.modeles_valider({"candidat": candidat()})
    documents.modeles_retablir({"type": "devis", "id": "principal-copie"})
    etat = documents.modeles_importer(str(chemin))
    entree = etat["applique"]["types"]["devis"]
    assert entree["utilise"] == "principal-copie"
    assert [m["nom"] for m in entree["modeles"]] == [
        "Modèle principal", "Variante export"]


def test_import_abime_rien_modifie(donnees, tmp_path):
    documents.modeles_valider({"candidat": candidat()})
    dossier = donnees / "documents" / "modeles"
    avant = {p.name: p.read_bytes() for p in dossier.iterdir()
             if p.is_file()}
    exporte = documents.modeles_exporter({})
    variantes = []
    mauvais = copy.deepcopy(exporte)
    mauvais["modeles_par_type"]["devis"]["modeles"][0]["nom"] = "<b>x</b>"
    variantes.append(mauvais)
    mauvais = copy.deepcopy(exporte)
    mauvais["modeles_par_type"]["devis"]["utilise"] = "inconnu"
    variantes.append(mauvais)
    mauvais = copy.deepcopy(exporte)
    mauvais["logos_base64"] = {"logo-x.png": "PHN2Zz48L3N2Zz4="}
    variantes.append(mauvais)
    variantes.append({"version": 99})
    for contenu in variantes:
        chemin = tmp_path / "theme.json"
        chemin.write_text(json.dumps(contenu), encoding="utf-8")
        with pytest.raises(documents.Erreur):
            documents.importer_theme(str(chemin))
        apres = {p.name: p.read_bytes() for p in dossier.iterdir()
                 if p.is_file()}
        assert apres == avant
    gros = tmp_path / "gros.json"
    gros.write_bytes(b" " * (5 * 1024 * 1024 + 1))
    with pytest.raises(documents.Erreur, match="5 Mo"):
        documents.importer_theme(str(gros))


def test_modele_abime_mis_de_cote(donnees, pdf_factice):
    documents.modeles_valider({"candidat": candidat()})
    registre = donnees / "documents" / "modeles" / "modeles.json"
    registre.write_text("{pas du json", encoding="utf-8")
    etat = documents.modeles_lire()
    assert any("abîmé" in a for a in etat["avertissements"])
    assert bloc_de(modele_de(etat["applique"]), "titre")["titre"] == "Devis"
    r = documents.creer_document("devis", devis_donnees(),
                                 formats=("word",))
    assert any("abîmé" in a for a in r["avertissements"])
    # À la validation, l'abîmé est mis de côté, jamais écrasé.
    documents.modeles_valider({"candidat": candidat()})
    de_cote = list(registre.parent.glob("modeles.json.abime-*"))
    assert len(de_cote) == 1
    assert de_cote[0].read_text(encoding="utf-8") == "{pas du json"
    assert not any("abîmé" in a
                   for a in documents.modeles_lire()["avertissements"])


# ── brief 6 : signatures déplacées, jamais la case du client ────────────────
def test_signatures_deplacees_et_dupliquees(donnees, pdf_factice):
    for genre in ("signature", "cachet"):
        documents.signature_cachet_enregistrer({
            "genre": genre,
            "image": "data:image/png;base64,"
                     + base64.b64encode(png_signature()).decode()})
    cand = candidat()
    modele = modele_de(cand)
    signatures = bloc_de(modele, "signatures")
    signatures["champs"] = list(reversed(signatures["champs"]))
    copie = copy.deepcopy(signatures)
    copie["id"] = "signatures-2"
    modele["blocs"].insert(modele["blocs"].index(signatures), copie)
    # Aperçu candidat : jamais l'image de signature ni du cachet.
    apercu = documents.modeles_apercu({"type": "devis", "candidat": cand})
    assert 'data-genre="signature"' not in apercu["html"]
    assert 'data-genre="cachet"' not in apercu["html"]
    documents.modeles_valider({"candidat": cand})
    r = documents.creer_document(
        "devis", devis_donnees(_signature=True, _cachet=True),
        formats=("word",))
    assert r["signe"] == {"signature": True, "cachet": True}
    _texte, _xml, noms = texte_docx(r["chemin_word"])
    medias = [n for n in noms if n.startswith("word/media/")]
    assert len([n for n in medias if "signature" in n]) == 1
    assert len([n for n in medias if "cachet" in n]) == 1
    html = documents.apercu_donnees(
        "devis", devis_donnees(_signature=True, _cachet=True))["html"]
    assert html.count('data-genre="signature"') == 1
    assert html.count('data-genre="cachet"') == 1
    # Export : aucune image de signature/cachet.
    export = json.dumps(documents.modeles_exporter({}))
    assert "signature-cachet" not in export


# ── brief 7 : SAM ne peut pas écrire un modèle, même en Godmode ─────────────
def test_sam_refuse_sans_preuve_appli(donnees, monkeypatch, capsys):
    cand = candidat()
    monkeypatch.setenv("MAREXGEN_CLE_APPLI", "")
    for appel in (
            documents.modeles_lire,
            lambda: documents.modeles_apercu(
                {"type": "devis", "candidat": cand}),
            lambda: documents.modeles_essai(
                {"type": "devis", "candidat": cand}),
            lambda: documents.modeles_brouillon_ecrire(
                {"candidat": cand}),
            lambda: documents.modeles_valider({"candidat": cand}),
            lambda: documents.modeles_dupliquer(
                {"type": "devis", "id": "principal", "candidat": cand}),
            lambda: documents.modeles_supprimer(
                {"type": "devis", "id": "principal", "candidat": cand}),
            lambda: documents.modeles_exporter({}),
            lambda: documents.modeles_importer("theme.json"),
            lambda: documents.modeles_logo_choisir("logo.png"),
    ):
        with pytest.raises(documents.Erreur, match="réservé"):
            appel()
    # CLI : même refus, message clair, aucun traceback.
    for commande in ("modeles-lire", "modeles-valider",
                     "exporter-theme", "importer-theme"):
        assert documents.main([commande] + (
            ["theme.json"] if commande == "importer-theme" else [])) == 1
        sortie = json.loads(capsys.readouterr().out)
        assert "réservé" in sortie["erreur"]
    # Code de SAM : bloqué par bridge_securite, Godmode compris
    # (garde appelée avant toute autorisation, voir bridge.py).
    for code in (
            "subprocess.run([python, 'documents.py', 'modeles-valider'],"
            " input=json.dumps(candidat))",
            "open('data/documents/modeles/modeles.json', 'w')",
            "open('data/documents/modeles/devis.json', 'w')",
            "documents.modeles_valider({'candidat': c})",
            "subprocess.run([python, 'documents.py', 'importer-theme',"
            " 'theme.json'])",
    ):
        assert code_touche_fichier_protege(code), code
    # Créer un document reste possible pour SAM.
    assert not code_touche_fichier_protege(
        "subprocess.run([python, 'documents.py', 'creer', 'devis'])")


def test_cli_modeles_avec_preuve(donnees, monkeypatch, capsys):
    import io
    charge = json.dumps({"candidat": candidat()}).encode()
    monkeypatch.setattr(sys, "stdin", type(
        "Entree", (), {"buffer": io.BytesIO(charge)})())
    assert documents.main(["modeles-brouillon-ecrire"]) == 0
    assert json.loads(capsys.readouterr().out)["brouillon"]["maj_le"]
    assert documents.main(["modeles-lire"]) == 0
    etat = json.loads(capsys.readouterr().out)
    assert etat["brouillon"] is not None
    assert etat["limites"]["modeles_par_type"] == 10
    assert os.path.exists(documents._chemin_brouillon_editeur())


def test_case_du_client_renommee_jamais_la_notre():
    assert documents._notre_case([
        {"cle": "autre", "libelle": "Le directeur", "lignes": []},
        {"cle": "nous", "libelle": "Technicien", "lignes": []}]) == 1


def test_types_non_modifies_pas_figes(donnees):
    cand = candidat()
    bloc_de(modele_de(cand), "titre")["titre"] = "Offre"
    documents.modeles_valider({"candidat": cand})
    dossier = donnees / "documents" / "modeles"
    registre = json.loads((dossier / "modeles.json").read_text("utf-8"))
    assert list(registre["types"]) == ["devis"]
    assert not (dossier / "visite.json").exists()


def test_logo_de_2_mo_exporte_puis_reimporte(donnees, tmp_path):
    source = tmp_path / "logo.png"
    source.write_bytes(png_logo() + b"\0" * (1900 * 1024))
    documents.enregistrer_logo(str(source))
    chemin = tmp_path / "export.json"
    chemin.write_text(json.dumps(documents.modeles_exporter({}), indent=2),
                      encoding="utf-8")
    assert documents.importer_theme(str(chemin))["importe"]
