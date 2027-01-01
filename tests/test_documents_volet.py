"""Lot 18-2 (patch A) : volet Documents, suivi annuel, nos produits,
et les 7 corrections du lot 18-1. Faux sites locaux seulement (aucune
adresse réelle), aucun nom réel."""

import concurrent.futures
import hashlib
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import documents  # noqa: E402
import documents_suivi  # noqa: E402
import documents_word  # noqa: E402
import tableur_xlsx  # noqa: E402

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


@pytest.fixture()
def donnees(tmp_path, monkeypatch):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path / "data"))
    monkeypatch.delenv("MAREXGEN_DATA", raising=False)
    documents.assurer_dossiers(2027)
    # Lot 18-2 G : comme lancé par l'écran (clé d'appli), sinon les
    # suppressions sont refusées sans carte d'accord.
    monkeypatch.setenv("MAREXGEN_CLE_APPLI", "cle-de-test")
    Path(documents.dossier_signature_cachet(), "appli.sha256").write_text(
        hashlib.sha256(b"cle-de-test").hexdigest(), encoding="ascii")
    return tmp_path / "data"


def devis_donnees(**kw):
    d = {"client": {"nom": "Client Test", "contact": "Mme Test",
                    "telephone": "0700000000", "adresse": "Rue Test"},
         "objet": "Objet test", "date": "2027-01-05",
         "lignes": [{"designation": "Article", "quantite": 2,
                     "prix_unitaire": 1000}]}
    d.update(kw)
    return d


# ── correction 1 : "client": "Nom" accepté partout ──────────────────────────
@pytest.mark.parametrize("type_doc,donnees_type", [
    ("devis", {"date": "2027-01-05",
               "lignes": [{"designation": "A", "quantite": 1,
                           "prix_unitaire": 100}]}),
    ("intervention", {"date": "2027-01-05", "probleme": "Panne",
                      "travaux": [{"texte": "Réparé", "fait": True}]}),
    ("visite", {"date": "2027-01-05", "objet": "Visite"}),
])
def test_client_texte_simple(donnees, type_doc, donnees_type):
    r = documents.creer_document(
        type_doc, {"client": "Nom Simple", **donnees_type},
        formats=("word",))
    assert "Nom Simple" in r["titre"]
    stocke = json.loads(Path(r["chemin_json"]).read_text(encoding="utf-8"))
    assert stocke["donnees"]["client"]["nom"] == "Nom Simple"


def test_client_texte_rapport_reunion(donnees):
    # Rapport et réunion n'ont pas de client : la forme texte ne casse rien.
    documents.valider_donnees("rapport", {
        "client": "Nom", "semaine_debut": "2027-01-04",
        "lignes": [{"jour": "Lundi", "travail": "X", "statut": "Terminé"}]})
    documents.valider_donnees("reunion", {
        "client": "Nom", "date": "2027-01-05", "decisions": ["Décidé"]})


# ── formulaire depuis le modèle, aperçu tolérant ────────────────────────────
def test_formulaire_depuis_modele(donnees):
    schema = documents.formulaire_document("devis")
    cles = [c["cle"] for c in schema["champs"]]
    assert "client.nom" in cles and "client.telephone" in cles
    tableaux = {t["cle"]: t for t in schema["tableaux"]}
    assert "lignes" in tableaux and "conditions" in tableaux
    colonnes = [c["cle"] for c in tableaux["lignes"]["colonnes"]]
    assert colonnes[:4] == ["designation", "quantite", "prix_unitaire",
                            "total_ht"]
    assert "detail" in colonnes and "remise_pct" in colonnes
    for type_doc in documents.TYPES:
        schema = documents.formulaire_document(type_doc)
        assert schema["champs"] and schema["nom"]


def test_formulaire_champ_futur_sans_code(donnees):
    # Un champ ajouté dans l'éditeur A4 (bloc texte + information)
    # apparaît dans le formulaire et dans l'aperçu, sans code en plus.
    modele = {"version": 1, "type": "visite", "blocs":
              documents.TYPES["visite"]["blocs"] + [
                  {"id": "extra", "genre": "texte", "titre": "Note libre",
                   "source": "note_libre", "visible": True,
                   "largeur": "pleine", "alignement": "gauche"}]}
    chemin = donnees / "documents" / "modeles" / "visite.json"
    chemin.write_text(json.dumps(modele), encoding="utf-8")
    schema = documents.formulaire_document("visite")
    assert any(c["cle"] == "note_libre" for c in schema["champs"])
    apercu = documents.apercu_donnees("visite", {
        "client": "Client Test", "date": "2027-01-05",
        "note_libre": "Texte du champ futur"})
    assert "Texte du champ futur" in apercu["html"]


def test_apercu_tolere_saisie_en_cours(donnees):
    apercu = documents.apercu_donnees("devis", {"lignes": [{}]})
    assert "client.nom" in apercu["manquants"]
    assert "date" in apercu["manquants"]
    assert apercu["calcule"] is None
    apercu = documents.apercu_donnees("devis", devis_donnees())
    assert apercu["manquants"] == []
    assert apercu["calcule"]["total_ttc"] == 2360


def test_formulaire_et_sam_meme_document(donnees):
    # Mêmes données par le volet (client objet) et par SAM (client texte) :
    # même titre, mêmes totaux, même texte Word.
    par_volet = documents.creer_document("devis", devis_donnees(),
                                         formats=("word",))
    par_sam = documents.creer_document(
        "devis", devis_donnees(client="Client Test"), formats=("word",))
    assert par_volet["calcule"] == par_sam["calcule"]
    def texte(chemin):
        with zipfile.ZipFile(chemin) as z:
            xml = z.read("word/document.xml").decode("utf-8")
        return "\n".join(t.text or "" for t in ET.fromstring(xml).iter(W + "t"))
    assert "Client Test" in texte(par_volet["chemin_word"])
    assert "Client Test" in texte(par_sam["chemin_word"])


def test_devis_40_lignes(donnees):
    lignes = [{"designation": f"Article {i}", "quantite": 1,
               "prix_unitaire": 1000} for i in range(40)]
    r = documents.creer_document("devis", devis_donnees(lignes=lignes),
                                 formats=("word", "excel"))
    assert r["calcule"]["total_ht"] == 40000
    assert r["calcule"]["total_ttc"] == 47200
    feuilles = tableur_xlsx.lire_classeur(
        Path(r["chemin_excel"]).read_bytes())
    valeurs = [c for ligne in feuilles[0]["lignes"] for c in ligne]
    assert 47200 in valeurs and 40000 in valeurs


def test_excel_devis_formules_vivantes(donnees):
    r = documents.creer_document("devis", devis_donnees(),
                                 formats=("excel",))
    with zipfile.ZipFile(r["chemin_excel"]) as z:
        xml = z.read("xl/worksheets/sheet1.xml").decode("utf-8")
    assert "SUM(F" in xml and "ROUND(C" in xml  # formules, pas que valeurs
    assert r["chemin_word"] is None and r["chemin_pdf"] is None


# ── brouillons : fermeture brutale, deux fenêtres ───────────────────────────
def test_brouillon_fermeture_brutale(donnees):
    ecrit = documents.brouillon_ecrire({
        "type": "devis", "donnees": devis_donnees(objet="En cours")})
    brouillon_id = ecrit["brouillon"]["id"]
    # « Fermeture brutale » : aucun enregistrement propre, on relit le
    # fichier tel quel — la saisie est là (écriture atomique).
    relu = documents.brouillon_lire(brouillon_id)
    assert relu["brouillon"]["donnees"]["objet"] == "En cours"
    liste = documents.brouillons_lister()
    assert [b["id"] for b in liste["brouillons"]] == [brouillon_id]


def test_brouillon_deux_fenetres_conflit(donnees):
    ecrit = documents.brouillon_ecrire(
        {"type": "devis", "donnees": devis_donnees()})
    brouillon = ecrit["brouillon"]
    fenetre_a = documents.brouillon_ecrire({
        "id": brouillon["id"], "type": "devis",
        "donnees": devis_donnees(objet="Fenêtre A"),
        "version_connue": brouillon["version"]})
    assert not fenetre_a.get("conflit")
    fenetre_b = documents.brouillon_ecrire({
        "id": brouillon["id"], "type": "devis",
        "donnees": devis_donnees(objet="Fenêtre B"),
        "version_connue": brouillon["version"]})
    assert fenetre_b["conflit"] is True
    assert fenetre_b["brouillon"]["donnees"]["objet"] == "Fenêtre A"
    force = documents.brouillon_ecrire({
        "id": brouillon["id"], "type": "devis",
        "donnees": devis_donnees(objet="Fenêtre B"),
        "version_connue": brouillon["version"], "ecraser": True})
    assert force["brouillon"]["donnees"]["objet"] == "Fenêtre B"


def test_brouillon_suppression_accord(donnees):
    ecrit = documents.brouillon_ecrire(
        {"type": "devis", "donnees": devis_donnees()})
    with pytest.raises(documents.Erreur):
        documents.brouillon_supprimer({"id": ecrit["brouillon"]["id"]})
    assert documents.brouillon_supprimer(
        {"id": ecrit["brouillon"]["id"], "confirme": True})["supprime"]


def test_brouillon_abime_mis_de_cote(donnees):
    dossier = donnees / "documents" / "brouillons"
    (dossier / "abcdef123456.json").write_text("{cassé", encoding="utf-8")
    liste = documents.brouillons_lister()
    assert liste["avertissements"]
    assert list(dossier.glob("*.abime-*"))  # gardé, jamais effacé


# ── liste, clients ──────────────────────────────────────────────────────────
def test_liste_filtres_et_clients(donnees):
    documents.creer_document("devis", devis_donnees(), formats=("word",))
    documents.creer_document(
        "intervention",
        {"client": {"nom": "Autre Client"}, "date": "2026-06-01",
         "probleme": "Panne",
         "travaux": [{"texte": "Réparé", "fait": True}]},
        formats=("word",))
    liste = documents.liste_documents({})
    assert len(liste["documents"]) == 2
    assert set(liste["clients"]) == {"Client Test", "Autre Client"}
    assert liste["annees"] == [2027, 2026]
    assert len(documents.liste_documents(
        {"type": "devis"})["documents"]) == 1
    assert len(documents.liste_documents(
        {"client": "client test"})["documents"]) == 1
    assert len(documents.liste_documents(
        {"annee": 2026})["documents"]) == 1
    assert len(documents.liste_documents(
        {"recherche": "objet"})["documents"]) == 1
    # Clients proposés à la saisie suivante (nom/contact/tél/adresse).
    clients = documents.clients_lister()["clients"]
    client = next(c for c in clients if c["nom"] == "Client Test")
    assert client["telephone"] == "0700000000"
    assert client["adresse"] == "Rue Test"


def test_modifier_nouvelle_version_et_dupliquer(donnees):
    r = documents.creer_document("devis", devis_donnees(), formats=("word",))
    ouvert = documents.document_ouvrir(r["chemin_json"])
    assert ouvert["donnees"]["client"]["nom"] == "Client Test"
    v2 = documents.creer_document(
        "devis", {**ouvert["donnees"], "_base": ouvert["base"]},
        formats=("word",))
    assert v2["numero"].endswith("-V2")
    copie = documents.creer_document("devis", ouvert["donnees"],
                                     formats=("word",))
    assert not copie["numero"].endswith("-V2")
    assert copie["numero"] != r["numero"]


# ── suivi annuel ────────────────────────────────────────────────────────────
def ligne_travail(**kw):
    ligne = {"date": "2027-03-10", "client": "Client Test",
             "travail": "Installation", "statut": "Terminé",
             "montant": 100000, "reussite": "Réussi", "probleme": "",
             "solution": "", "type": "Installation", "numero_devis": "",
             "document": ""}
    ligne.update(kw)
    return ligne


def test_suivi_resume_code(donnees):
    documents.suivi_ecrire({"genre": "travaux", "ligne": ligne_travail()})
    documents.suivi_ecrire({"genre": "travaux", "ligne": ligne_travail(
        date="2027-04-01", statut="À faire", montant=50000, reussite="",
        travail="Devis en attente")})
    documents.suivi_ecrire({"genre": "travaux", "ligne": ligne_travail(
        date="2027-04-02", statut="Terminé", montant=30000,
        reussite="Échec", travail="Raté", client="Autre Client")})
    documents.suivi_ecrire({"genre": "formations", "ligne": {
        "date": "2027-02-01", "formation": "Réseau", "organisme": "Centre",
        "statut": "Terminé", "heures": 14, "appris": "VLAN"}})
    etat = documents.suivi_lire(2027)
    resume = etat["resume"]
    assert resume["par_statut"]["Terminé"] == 2
    assert resume["taux_reussite"] == 50
    # Généré : terminés seulement (le devis à faire ne compte pas).
    assert resume["montant_genere"] == 130000
    assert resume["montant_a_venir"] == 50000
    assert resume["par_mois"][2]["genere"] == 100000
    bilan = {b["client"]: b for b in resume["par_client"]}
    assert bilan["Client Test"]["genere"] == 100000
    assert bilan["Client Test"]["a_venir"] == 50000
    assert resume["heures_formation"] == 14


def test_suivi_changement_annee(donnees):
    documents.suivi_ecrire({"genre": "travaux", "ligne": ligne_travail()})
    documents.suivi_ecrire({"genre": "travaux", "ligne": ligne_travail(
        date="2026-12-20", travail="Ancien")})
    assert len(documents.suivi_lire(2027)["travaux"]) == 1
    assert len(documents.suivi_lire(2026)["travaux"]) == 1
    assert documents.suivi_lire(2027)["annees"] == [2027, 2026]


def test_suivi_proposition_devis_et_pas_doublon(donnees):
    r = documents.creer_document("devis", devis_donnees(), formats=("word",))
    proposition = r["suivi"]["proposee"]
    assert proposition["par_sam"] is True
    assert proposition["statut"] == "À faire"
    assert proposition["montant"] == 2360
    assert proposition["numero_devis"] == r["numero"]
    # Pas encore ajouté : l'utilisateur décide.
    assert documents.suivi_lire(2027)["travaux"] == []
    documents.suivi_ecrire({"genre": "travaux", "ligne": proposition})
    # Nouvelle version du même document : même ligne mise à jour.
    v2 = documents.creer_document(
        "devis", {**devis_donnees(), "_base": r["chemin_json"],
                  "lignes": [{"designation": "Article", "quantite": 3,
                              "prix_unitaire": 1000}]},
        formats=("word",))
    assert v2["suivi"].get("mise_a_jour") is True
    travaux = documents.suivi_lire(2027)["travaux"]
    assert len(travaux) == 1
    assert travaux[0]["montant"] == 3540


def test_suivi_ajouter_sans_demander(donnees):
    assert documents.suivi_lire(2027)["reglages"][
        "ajouter_sans_demander"] is False  # éteint par défaut
    documents.suivi_reglage({"ajouter_sans_demander": True})
    r = documents.creer_document(
        "intervention",
        {"client": "Client Test", "date": "2027-01-05",
         "probleme": "Panne", "travaux": [{"texte": "Réparé", "fait": True}],
         "resultat": {"etat": "Résolu", "detail": "OK"}},
        formats=("word",))
    ajoutee = r["suivi"]["ajoutee"]
    assert ajoutee["par_sam"] is True
    assert ajoutee["statut"] == "Terminé" and ajoutee["reussite"] == "Réussi"
    # Ligne SAM annulable, avec retour pour annuler la suppression.
    retiree = documents.suivi_supprimer(
        {"genre": "travaux", "id": ajoutee["id"], "confirme": True})
    assert retiree["supprimee"]["id"] == ajoutee["id"]
    assert documents.suivi_lire(2027)["travaux"] == []
    documents.suivi_ecrire({"genre": "travaux",
                            "ligne": retiree["supprimee"]})
    assert len(documents.suivi_lire(2027)["travaux"]) == 1


def test_suivi_export_import_identiques(donnees, tmp_path):
    documents.suivi_ecrire({"genre": "travaux", "ligne": ligne_travail()})
    documents.suivi_ecrire({"genre": "formations", "ligne": {
        "date": "2027-02-01", "formation": "Réseau", "organisme": "Centre",
        "statut": "Terminé", "heures": 14, "appris": "VLAN"}})
    documents.suivi_ecrire({"genre": "certifications", "ligne": {
        "nom": "Certif Test", "organisme": "Éditeur", "statut": "Obtenue",
        "date_obtenue": "2027-01-15", "date_expiration": "2030-01-15",
        "score": 850}})
    export = documents.suivi_exporter(
        {"annee": 2027, "formats": ["excel"], "confirme": True})
    apercu = documents.suivi_importer_apercu(export["chemin_excel"])
    assert apercu["comptes"] == {"travaux": 1, "formations": 1,
                                 "certifications": 1}
    assert apercu["erreurs"] == []
    # Réimport dans le même suivi : doublons mis à jour, pas répétés.
    resultat = documents.suivi_importer_accepter({"lignes": apercu["lignes"]})
    assert resultat == {"ajoutees": 0, "mises_a_jour": 3}
    etat = documents.suivi_lire(2027)
    assert etat["travaux"][0]["montant"] == 100000
    assert etat["certifications"][0]["score"] == 850
    # Export existant : accord demandé avant écrasement.
    encore = documents.suivi_exporter({"annee": 2027, "formats": ["excel"]})
    assert encore["existe"] is True


def test_suivi_fichier_abime(donnees):
    dossier = donnees / "suivi"
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / "suivi.json").write_text("{cassé", encoding="utf-8")
    etat = documents.suivi_lire(2027)
    assert etat["avertissements"] and etat["travaux"] == []
    assert list(dossier.glob("*.abime-*"))


# ── nos produits : faux sites locaux seulement ──────────────────────────────
PAGE_WOO = """<html><body><ul class="products">
<li class="product"><a class="woocommerce-LoopProduct-link"
 href="https://boutique.example/product/imprimante-test-a/">
 <h2 class="woocommerce-loop-product__title">Imprimante Test A</h2></a>
 <span class="price"><del><span class="amount">450 000 F CFA</span></del>
 <ins><span class="amount">385 000 F CFA</span></ins></span>
 <p class="stock">En stock</p></li>
<li class="product"><a href="https://boutique.example/product/imprimante-test-b/">
 <h2>Imprimante Test B</h2></a>
 <span class="price"><span class="amount">520 000 F CFA</span></span></li>
<li class="product"><a href="https://boutique.example/product/autre/">
 <h2>Scanner Test</h2></a>
 <span class="price"><span class="amount">90 000 F CFA</span></span></li>
</ul></body></html>"""

PAGE_BOUTIQUE = """<html><body>
<a href="/categories/imprimantes.html">Imprimantes</a>
<div class="produit"><a href="/produits/imprimante-test-a.html">
<h3>Imprimante Test A</h3></a><p class="prix">399 000 F CFA</p></div>
<div class="produit"><a href="/produits/imprimante-sans-prix.html">
<h3>Imprimante Test Sans Prix</h3></a><p>Prix sur demande</p></div>
</body></html>"""


def faux_site(pages):
    def lire(url):
        for morceau, page in pages.items():
            if morceau in url:
                if isinstance(page, Exception):
                    raise page
                return page
        raise documents.Erreur("site injoignable")
    return lire


def regler_sites():
    documents.sites_ecrire({"sites": [
        {"adresse": "https://boutique.example", "nom": "Boutique Test",
         "usage": "e-commerce", "prix": "ht"},
        {"adresse": "https://vitrine.example", "nom": "Vitrine Test",
         "usage": "vitrine", "prix": "ht"},
    ]})


def test_produit_trouve_promo_et_deux_sites(donnees):
    regler_sites()
    lire = faux_site({
        "boutique.example/?s=": PAGE_WOO,
        "vitrine.example/?s=": "<html><body>Rien</body></html>",
        "vitrine.example/boutique.html": PAGE_BOUTIQUE,
    })
    r = documents.produits_chercher({"mots": "Imprimante Test"},
                                    lire_page=lire)
    produits = r["produits"]
    assert len(produits) <= 5
    noms = [(p["nom"], p["site"], p["prix"]) for p in produits]
    # Prix différent entre deux sites : les deux sont montrés.
    assert ("Imprimante Test A", "Boutique Test", 385000) in noms
    assert ("Imprimante Test A", "Vitrine Test", 399000) in noms
    promo = next(p for p in produits if p["prix"] == 385000)
    assert promo["prix_barre"] == 450000
    assert promo["stock"] == "En stock"
    assert promo["lien"].endswith("/product/imprimante-test-a/")
    assert promo["date_lecture"]
    sans_stock = next(p for p in produits if p["nom"] == "Imprimante Test B")
    assert sans_stock["stock"] == "à vérifier"  # pas écrit sur la page
    sans_prix = next(p for p in produits
                     if p["nom"] == "Imprimante Test Sans Prix")
    assert sans_prix["prix"] is None


def test_produit_absent_site_panne_page_changee(donnees):
    regler_sites()
    lire = faux_site({
        "boutique.example": documents.Erreur("site en panne (réponse 500)"),
        "vitrine.example/?s=": "<html><body></body></html>",
        "vitrine.example/boutique.html": "<html><body>Nouveau site</body></html>",
    })
    r = documents.produits_chercher({"mots": "Introuvable"}, lire_page=lire)
    assert r["produits"] == []
    erreurs = {e["site"]: e["erreur"] for e in r["erreurs"]}
    assert "panne" in erreurs["Boutique Test"]
    assert "page changée" in erreurs["Vitrine Test"]


def test_produit_ligne_ht_ttc_inconnu(donnees):
    produit = {"nom": "Imprimante Test A", "prix": 385000,
               "site": "Boutique Test", "lien": "https://x.example/p/",
               "date_lecture": "2027-01-05T10:00:00", "prix_type": "ht"}
    ligne = documents.produit_ligne(
        {"produit": produit, "quantite": 3})["ligne"]
    assert ligne["prix_unitaire"] == 385000  # HT, TVA aux totaux
    assert ligne["quantite"] == 3
    assert ligne["source_prix"]["date"] == "2027-01-05"
    produit_ttc = {**produit, "prix": 118000, "prix_type": "ttc"}
    ligne_ttc = documents.produit_ligne({"produit": produit_ttc})["ligne"]
    assert ligne_ttc["prix_unitaire"] == 100000  # ramené en HT par le code
    produit_inconnu = {**produit, "prix_type": "inconnu"}
    with pytest.raises(documents.Erreur, match="HT ou TTC"):
        documents.produit_ligne({"produit": produit_inconnu})
    ligne_forcee = documents.produit_ligne(
        {"produit": produit_inconnu, "prix_type": "ht"})["ligne"]
    assert ligne_forcee["prix_unitaire"] == 385000
    with pytest.raises(documents.Erreur, match="sans prix"):
        documents.produit_ligne({"produit": {**produit, "prix": None}})


def test_prix_garde_donnees_pas_document_client(donnees):
    ligne = documents.produit_ligne({"produit": {
        "nom": "Imprimante Test A", "prix": 385000, "site": "Boutique Test",
        "lien": "https://boutique.example/product/a/",
        "date_lecture": "2026-12-20T10:00:00", "prix_type": "ht"},
        "quantite": 1})["ligne"]
    r = documents.creer_document("devis", devis_donnees(lignes=[ligne]),
                                 formats=("word",))
    with zipfile.ZipFile(r["chemin_word"]) as z:
        xml = z.read("word/document.xml").decode("utf-8")
    assert "boutique.example" not in xml  # lien : données seulement
    stocke = json.loads(Path(r["chemin_json"]).read_text(encoding="utf-8"))
    assert stocke["donnees"]["lignes"][0]["source_prix"]["lien"]
    # Brouillon de plus de 7 jours : proposer de vérifier les prix.
    vieux = (datetime.date.today() - datetime.timedelta(days=10)).isoformat()
    a_verifier = documents.prix_a_verifier({"lignes": [
        {**ligne, "source_prix": {**ligne["source_prix"], "date": vieux}}]})
    assert len(a_verifier) == 1
    recent = documents.prix_a_verifier({"lignes": [
        {**ligne, "source_prix": {
            **ligne["source_prix"],
            "date": datetime.date.today().isoformat()}}]})
    assert recent == []


def test_sites_validation(donnees):
    with pytest.raises(documents.Erreur):
        documents.sites_ecrire({"sites": [{"adresse": "pas une adresse !!"}]})
    r = documents.sites_ecrire({"sites": [
        {"adresse": "boutique.example", "nom": "Boutique",
         "usage": "B2B", "prix": "ttc"}]})
    assert r["sites"][0]["adresse"] == "https://boutique.example"
    assert documents.sites_lire()["sites"][0]["prix"] == "ttc"


# ── Word : schéma officiel, compatibilité, alignement des totaux ───────────
# Ordres imposés par le schéma OOXML (CT_TblPr, CT_TrPr, CT_TcPr, CT_PPr,
# CT_RPr) : chaque .docx généré est vérifié contre ces ordres.
ORDRES = {
    "tblPr": ["tblStyle", "tblpPr", "tblOverlap", "bidiVisual",
              "tblStyleRowBandSize", "tblStyleColBandSize", "tblW", "jc",
              "tblCellSpacing", "tblInd", "tblBorders", "shd", "tblLayout",
              "tblCellMar", "tblLook", "tblCaption", "tblDescription"],
    "trPr": ["cnfStyle", "divId", "gridBefore", "gridAfter", "wBefore",
             "wAfter", "cantSplit", "trHeight", "tblHeader",
             "tblCellSpacing", "jc", "hidden", "ins", "del"],
    "tcPr": ["cnfStyle", "tcW", "gridSpan", "hMerge", "vMerge",
             "tcBorders", "shd", "noWrap", "tcMar", "textDirection",
             "tcFitText", "vAlign", "hideMark"],
    "pPr": ["pStyle", "keepNext", "keepLines", "pageBreakBefore",
            "framePr", "widowControl", "numPr", "suppressLineNumbers",
            "pBdr", "shd", "tabs", "suppressAutoHyphens", "kinsoku",
            "wordWrap", "overflowPunct", "topLinePunct", "autoSpaceDE",
            "autoSpaceDN", "bidi", "adjustRightInd", "snapToGrid",
            "spacing", "ind", "contextualSpacing", "mirrorIndents",
            "suppressOverlap", "jc", "textDirection", "textAlignment",
            "textboxTightWrap", "outlineLvl", "divId", "cnfStyle", "rPr",
            "sectPr"],
    "rPr": ["rStyle", "rFonts", "b", "bCs", "i", "iCs", "caps",
            "smallCaps", "strike", "dstrike", "outline", "shadow",
            "emboss", "imprint", "noProof", "snapToGrid", "vanish",
            "webHidden", "color", "spacing", "w", "kern", "position",
            "sz", "szCs", "highlight", "u", "effect", "bdr", "shd",
            "fitText", "vertAlign", "rtl", "cs", "em", "lang"],
    "sectPr": ["headerReference", "footerReference", "footnotePr",
               "endnotePr", "type", "pgSz", "pgMar", "paperSrc",
               "pgBorders", "lnNumType", "pgNumType", "cols", "formProt",
               "vAlign", "noEndnote", "titlePg", "textDirection"],
}


def verifier_schema_docx(chemin):
    with zipfile.ZipFile(chemin) as z:
        noms = z.namelist()
        assert "word/settings.xml" in noms
        settings = z.read("word/settings.xml").decode("utf-8")
        # Correction 4 : compatibilité « normal » (mode 15).
        assert 'w:name="compatibilityMode"' in settings
        assert 'w:val="15"' in settings
        for partie in ("word/document.xml", "word/footer1.xml"):
            racine = ET.fromstring(z.read(partie))
            for element in racine.iter():
                nom = element.tag.replace(W, "")
                if nom in ORDRES:
                    enfants = [e.tag.replace(W, "") for e in element]
                    positions = [ORDRES[nom].index(e) for e in enfants
                                 if e in ORDRES[nom]]
                    assert positions == sorted(positions), \
                        f"{partie} {nom} : {enfants}"
                if nom == "tc":
                    # Chaque cellule finit par un paragraphe.
                    enfants = [e.tag.replace(W, "") for e in element
                               if e.tag.replace(W, "") != "tcPr"]
                    assert enfants and enfants[-1] == "p", \
                        f"cellule sans paragraphe final : {enfants}"


@pytest.mark.parametrize("type_doc", list(documents.TYPES))
def test_word_schema_et_exemples(donnees, type_doc):
    r = documents.creer_document(type_doc, exemple=True, formats=("word",))
    verifier_schema_docx(r["chemin_word"])
    vierge = documents.creer_document(type_doc, vierge=True,
                                      formats=("word",), avec_json=False)
    verifier_schema_docx(vierge["chemin_word"])


def test_word_totaux_alignes(donnees):
    # Correction 3 : les totaux ne dépassent plus à droite (tblInd 0,
    # largeur demi-page exacte, grille = largeur du tableau).
    r = documents.creer_document("devis", devis_donnees(), formats=("word",))
    with zipfile.ZipFile(r["chemin_word"]) as z:
        racine = ET.fromstring(z.read("word/document.xml"))
    for tbl in racine.iter(W + "tbl"):
        tbl_pr = tbl.find(W + "tblPr")
        if tbl_pr is None:
            continue
        tbl_w = tbl_pr.find(W + "tblW")
        tbl_ind = tbl_pr.find(W + "tblInd")
        assert tbl_ind is not None and tbl_ind.get(W + "w") == "0"
        grille = tbl.find(W + "tblGrid")
        if grille is not None and tbl_w is not None \
                and tbl_w.get(W + "type") == "dxa":
            somme = sum(int(c.get(W + "w")) for c in grille)
            assert somme == int(tbl_w.get(W + "w"))


@pytest.mark.skipif(not shutil.which("soffice"),
                    reason="LibreOffice absent")
@pytest.mark.parametrize("type_doc", list(documents.TYPES))
def test_word_libreoffice_ouvre(donnees, tmp_path, type_doc):
    r = documents.creer_document(type_doc, exemple=True, formats=("word",))
    sortie = tmp_path / "lo"
    sortie.mkdir()
    res = subprocess.run(
        ["soffice", "--headless", "--convert-to", "pdf",
         "--outdir", str(sortie), r["chemin_word"]],
        capture_output=True, timeout=120)
    assert res.returncode == 0, res.stderr.decode(errors="replace")
    assert list(sortie.glob("*.pdf"))


# ── xlsx : aller-retour, archive piégée ─────────────────────────────────────
def test_xlsx_aller_retour():
    octets = tableur_xlsx.ecrire_classeur([{
        "nom": "Feuille", "largeurs": [20, 14], "figer": 1,
        "lignes": [[{"v": "Titre", "gras": True}, "Valeur"],
                   ["Nombre", {"v": 1234, "fmt": "montant"}],
                   ["Formule", {"v": 2468, "f": "B2*2"}],
                   ["Date", datetime.date(2027, 1, 5)]]}])
    feuilles = tableur_xlsx.lire_classeur(octets)
    assert feuilles[0]["lignes"][0] == ["Titre", "Valeur"]
    assert feuilles[0]["lignes"][1][1] == 1234
    assert feuilles[0]["lignes"][2][1] == 2468
    assert feuilles[0]["lignes"][3][1] == datetime.date(2027, 1, 5)


def test_xlsx_archive_piegee():
    import io
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as z:
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e "x">]>'
                   "<workbook/>")
    with pytest.raises(tableur_xlsx.ErreurXlsx):
        tableur_xlsx.lire_classeur(tampon.getvalue())
    with pytest.raises(tableur_xlsx.ErreurXlsx):
        tableur_xlsx.lire_classeur(b"pas un zip")


def test_creer_concurrent_pas_doublon_numero(donnees):
    def creer(_):
        return documents.creer_document("devis", devis_donnees(),
                                        formats=("word",))["numero"]
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        numeros = list(pool.map(creer, range(4)))
    assert len(set(numeros)) == 4


# ── corrections de relecture (lot 18-2 A) ───────────────────────────────────
@pytest.fixture
def base18(tmp_path, monkeypatch):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path / "app"))
    monkeypatch.setattr(
        documents, "generer_pdf_document",
        lambda page, sortie, *a: open(sortie, "wb").write(b"%PDF-1.4"))
    monkeypatch.setattr(
        documents_word, "generer_pdf_document",
        lambda page, sortie, *a: open(sortie, "wb").write(b"%PDF-1.4"))
    monkeypatch.setattr(
        documents_suivi, "generer_pdf_document",
        lambda page, sortie, *a: open(sortie, "wb").write(b"%PDF-1.4"))
    documents.assurer_dossiers(2027)
    return documents


@pytest.mark.parametrize("texte,attendu", [
    ("385,000 CFA", 385000), ("385.000 F CFA", 385000),
    ("385\u202f000\u00a0FCFA", 385000), ("385,000.00", 385000),
    ("385000.00", 385000), ("1 250,50 €", 1250.5), ("1.250.000", 1250000),
    ("12,34,5", None), ("Sur devis", None)])
def test_prix_des_sites(texte, attendu):
    assert documents._analyser_prix(texte) == attendu


PROMO = """<ul><li class="product type-product"><a href="/product/k1/">
<img src="x"><h2>Kyocera K1</h2></a></p><span class="price">
<del aria-hidden="true"><span class="amount"><bdi>500,000 CFA</bdi></span></del>
<span class="screen-reader-text">Le prix initial était : 500,000 CFA.</span>
<ins aria-hidden="true"><span class="amount"><bdi>385,000 CFA</bdi></span></ins>
<span class="screen-reader-text">Le prix actuel est : 385,000 CFA.</span>
</span></li><li class="product"><a href="/product/k2/"><h2>Kyocera K2</h2></a>
<span class="price"><span class="amount">10 000 CFA</span> –
<span class="amount">20 000 CFA</span></span></li></ul>"""

PAGE = """<head><link rel="canonical" href="https://boutique.test/product/k1/">
</head><div class="product type-product"><h1>Kyocera K1</h1><p class="price">
<span class="amount">385 000 CFA</span></p><section><ul><li class="product">
<a href="/product/autre/"><h2>Autre</h2></a><span class="price">
<span class="amount">1 000 CFA</span></span></li></ul></section></div>"""


def _produits(page):
    return documents._AnalyseurProduits("https://boutique.test/").analyser(page)


def test_promotion_prix_variable_et_page_produit():
    k1, k2 = _produits(PROMO)
    assert (k1["prix"], k1["prix_barre"]) == (385000, 500000)
    assert k2["prix"] is None               # fourchette : jamais devinée
    seul = _produits(PAGE)[0]
    assert (seul["nom"], seul["prix"]) == ("Kyocera K1", 385000)
    assert seul["lien"] == "https://boutique.test/product/k1/"


def test_redirection_hors_du_site_refusee():
    import urllib.request
    req = urllib.request.Request("https://www.boutique.test/?s=a")
    suivi = documents._MemeSite()
    assert suivi.redirect_request(
        req, None, 302, "", {}, "https://boutique.test/product/a/")
    for cible in ("http://127.0.0.1/", "https://ailleurs.test/",
                  "file:///c:/x"):
        with pytest.raises(documents.Erreur):
            suivi.redirect_request(req, None, 302, "", {}, cible)


def _devis18(**plus):
    return {"client": "Client A", "date": "2027-01-05",
            "lignes": [{"designation": "X", "prix_unitaire": 1000}], **plus}


def test_devis_modifie_ne_remet_pas_le_travail_a_faire(base18):
    r = base18.creer_document("devis", _devis18())
    base18.suivi_ecrire({"genre": "travaux", "ligne": {
        **r["suivi"]["proposee"], "statut": "Terminé", "reussite": "Réussi"}})
    v2 = base18.creer_document("devis", {
        "_base": r["chemin_json"],
        "lignes": [{"designation": "X", "prix_unitaire": 2000}]})
    ligne = v2["suivi"]["ajoutee"]
    assert (ligne["statut"], ligne["reussite"], ligne["montant"]) == (
        "Terminé", "Réussi", 2360)
    assert len(base18.suivi_lire(2027)["travaux"]) == 1


@pytest.mark.parametrize("etat,statut,reussite", [
    ("Non résolu", "En cours", ""), ("Résolu", "Terminé", "Réussi"),
    ("", "En cours", ""), ("En panne", "Bloqué", "Échec")])
def test_statut_de_la_fiche_jamais_invente(base18, etat, statut, reussite):
    r = base18.creer_document("intervention", {
        "client": "C", "date": "2027-01-05", "probleme": "p",
        "travaux": [{"texte": "t", "fait": True}, {"texte": "", "fait": False}],
        "resultat": {"etat": etat, "detail": ""}})
    p = r["suivi"]["proposee"]
    assert (p["statut"], p["reussite"]) == (statut, reussite)


def test_ligne_sans_date_visible_et_import_sans_perte(base18):
    base18.suivi_ecrire({"genre": "certifications",
                         "ligne": {"nom": "CCNA", "statut": "À faire",
                                   "organisme": "Cisco"}})
    assert base18.suivi_lire()["certifications"][0]["nom"] == "CCNA"
    base18.suivi_importer_accepter({"lignes": {"certifications": [
        {"nom": "CCNA", "score": 90}]}})
    ligne = base18.suivi_lire()["certifications"][0]
    assert (ligne["organisme"], ligne["score"]) == ("Cisco", 90)


def test_lignes_vides_du_formulaire_pas_imprimees(base18):
    r = base18.creer_document("devis", _devis18(
        lignes=[{"designation": "X", "prix_unitaire": 1000},
                {"designation": "", "prix_unitaire": "", "quantite": 1}],
        conditions=[{"libelle": "", "detail": ""}]))
    donnees = json.load(open(r["chemin_json"], encoding="utf-8"))["donnees"]
    assert len(donnees["lignes"]) == 1 and donnees["conditions"] == []


def test_excel_remise_en_francs(base18):
    r = base18.creer_document("devis", _devis18(
        lignes=[{"designation": "X", "prix_unitaire": 1000, "quantite": 3,
                 "remise": 500}], _formats=["excel"]))
    with zipfile.ZipFile(r["chemin_excel"]) as z:
        feuille = z.read("xl/worksheets/sheet1.xml").decode()
    assert "ROUND(C7*D7-500,0)</f><v>2500</v>" in feuille
    import fichiers
    assert r["chemin_excel"] in fichiers.extraire_chemins_cartes(r["carte"])


def test_fichier_occupe_jamais_mis_de_cote(base18, monkeypatch):
    base18.client_ecrire({"nom": "Client A"})
    monkeypatch.setattr(base18.time, "sleep", lambda s: None)
    vrai = open

    def occupe(chemin, *a, **k):
        if str(chemin).endswith("clients.json"):
            raise PermissionError("occupé")
        return vrai(chemin, *a, **k)

    monkeypatch.setattr("builtins.open", occupe)
    with pytest.raises(base18.Erreur, match="occupé"):
        base18.clients_lister()
    monkeypatch.setattr("builtins.open", vrai)
    noms = os.listdir(os.path.dirname(base18._chemin_clients()))
    assert not any("abime" in n for n in noms)
