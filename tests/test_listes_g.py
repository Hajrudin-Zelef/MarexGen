"""Lot 18-2 G (backend) : supprimer un document créé (corbeille
partagée, une seule version, numéro de devis jamais réutilisé, ligne
du suivi gardée sans lien cassé), accord obligatoire pour SAM même en
Godmode, miniature réservée à l'écran, photo des produits.
Fausses données seulement, aucun nom réel."""

import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import documents  # noqa: E402
import suppression  # noqa: E402
import tableur_service  # noqa: E402
from bridge_autorisations import (  # noqa: E402
    RAISON_SUPPRESSION_LISTE, analyser_action_sensible)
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


def devis(**kw):
    d = {"client": {"nom": "Client Test"}, "objet": "Objet test",
         "date": "2027-01-05",
         "lignes": [{"designation": "Article", "quantite": 1,
                     "prix_unitaire": 1000}]}
    d.update(kw)
    r = documents.creer_document("devis", d, formats=("word", "excel"))
    # PDF factice à côté (le vrai PDF passe par Chromium, absent ici) :
    # la suppression doit emporter les quatre fichiers.
    r["chemin_pdf"] = r["chemin_json"][:-5] + ".pdf"
    Path(r["chemin_pdf"]).write_bytes(b"%PDF-test")
    return r


def test_supprimer_document_tous_fichiers_corbeille(donnees, monkeypatch):
    r = devis()
    chemins = [r["chemin_word"], r["chemin_pdf"], r["chemin_excel"],
               r["chemin_json"]]
    assert all(os.path.isfile(c) for c in chemins)
    partis = []
    vrai = suppression.vers_corbeille

    def espion(chemin):
        partis.append(os.path.basename(chemin))
        vrai(chemin)

    monkeypatch.setattr(suppression, "vers_corbeille", espion)
    # Sans confirmation : refus, rien ne bouge.
    with pytest.raises(documents.Erreur, match="accord demandé"):
        documents.document_supprimer({"chemin_json": r["chemin_json"]})
    assert all(os.path.isfile(c) for c in chemins)
    sortie = documents.document_supprimer(
        {"chemin_json": r["chemin_json"], "confirme": True})
    assert sortie["supprime"] and sortie["numero"] == r["numero"]
    assert sorted(partis) == sorted(os.path.basename(c) for c in chemins)
    assert not any(os.path.exists(c) for c in chemins)
    assert documents.liste_documents()["documents"] == []


def test_supprimer_une_version_les_autres_restent(donnees):
    r1 = devis()
    r2 = documents.creer_document(
        "devis", {**{"client": {"nom": "Client Test"},
                     "objet": "Objet test", "date": "2027-01-05",
                     "lignes": [{"designation": "Article", "quantite": 2,
                                 "prix_unitaire": 1000}]},
                  "_base": r1["chemin_json"]},
        formats=("word",))
    assert r2["numero"].endswith("-V2")
    # Ligne du suivi liée à la V1 : elle reste, pointe vers la V2.
    documents.suivi_ecrire({"genre": "travaux", "ligne": {
        "date": "2027-01-05", "client": "Client Test",
        "travail": "Objet test", "statut": "À faire",
        "numero_devis": r1["numero"],
        "document": os.path.basename(r1["chemin_json"]),
        "source_document": r1["numero"]}})
    documents.document_supprimer(
        {"chemin_json": r1["chemin_json"], "confirme": True})
    assert not os.path.exists(r1["chemin_json"])
    assert os.path.isfile(r2["chemin_json"])
    assert os.path.isfile(r2["chemin_word"])
    ligne = documents.suivi_lire(2027)["travaux"][0]
    assert ligne["document"] == os.path.basename(r2["chemin_json"])
    assert ligne["numero_devis"] == r2["numero"]
    # Supprimer aussi la V2 : la ligne reste, sans lien cassé, et le
    # numéro n'est jamais redonné au devis suivant.
    documents.document_supprimer(
        {"chemin_json": r2["chemin_json"], "confirme": True})
    ligne = documents.suivi_lire(2027)["travaux"][0]
    assert ligne["document"] == "" and ligne["numero_devis"] == r2["numero"]
    r3 = devis()
    assert r3["numero"] != r1["numero"]
    assert int(r3["numero"].rsplit("-", 1)[1]) > \
        int(r1["numero"].rsplit("-", 1)[1])


def test_numero_supprime_jamais_reutilise_meme_compteur_oublie(donnees):
    r = devis()
    compteur = Path(documents._chemin_compteur())
    compteur.write_text(json.dumps(
        {"version": 1, "annees": {}, "versions": {}}), encoding="utf-8")
    documents.document_supprimer(
        {"chemin_json": r["chemin_json"], "confirme": True})
    suivant = devis()
    assert suivant["numero"] != r["numero"]


def test_supprimer_fichier_deja_absent(donnees):
    r = devis()
    for cle in ("chemin_word", "chemin_pdf", "chemin_excel", "chemin_json"):
        os.unlink(r[cle])
    with pytest.raises(documents.Erreur, match="déjà absent"):
        documents.document_supprimer(
            {"chemin_json": r["chemin_json"], "confirme": True})
    # JSON absent mais Word présent : le reste part quand même.
    r = devis()
    os.unlink(r["chemin_json"])
    os.unlink(r["chemin_pdf"])
    os.unlink(r["chemin_excel"])
    sortie = documents.document_supprimer(
        {"chemin_json": r["chemin_json"], "confirme": True})
    assert sortie["supprime"] and not os.path.exists(r["chemin_word"])


def test_supprimer_fichier_ouvert_rien_touche(donnees, monkeypatch):
    r = devis()

    def refuse(chemin):
        raise suppression.ErreurSuppression("ouvert ailleurs")

    monkeypatch.setattr(suppression, "vers_corbeille", refuse)
    with pytest.raises(documents.Erreur, match="ferme ce fichier"):
        documents.document_supprimer(
            {"chemin_json": r["chemin_json"], "confirme": True})
    # Le Word est le premier : échec = rien d'autre n'est parti.
    for cle in ("chemin_word", "chemin_pdf", "chemin_excel", "chemin_json"):
        assert os.path.isfile(r[cle]), cle
    assert len(documents.liste_documents()["documents"]) == 1


def test_supprimer_refuse_hors_documents_crees(donnees, tmp_path):
    dehors = tmp_path / "ailleurs.json"
    dehors.write_text("{}", encoding="utf-8")
    for chemin in (str(dehors),
                   str(donnees / "documents" / "brouillons" / "x.json"),
                   str(donnees / "documents" / "signature-cachet"
                       / "signature.png"),
                   ""):
        with pytest.raises(documents.Erreur):
            documents.document_supprimer(
                {"chemin_json": chemin, "confirme": True})
    assert dehors.exists()


def test_sam_sans_carte_ne_supprime_rien(donnees, monkeypatch):
    r = devis()
    # SAM : pas la clé de l'appli, pas de carte -> refus, même avec
    # confirme:true fabriqué dans les données.
    monkeypatch.delenv("MAREXGEN_CLE_APPLI", raising=False)
    with pytest.raises(documents.Erreur, match="carte d'accord"):
        documents.document_supprimer(
            {"chemin_json": r["chemin_json"], "confirme": True})
    assert os.path.isfile(r["chemin_json"])
    # Carte accordée (preuve écrite par le pont) : une seule suppression.
    Path(donnees, "documents", "accord-suppression").write_text(
        "1", encoding="ascii")
    sortie = documents.document_supprimer(
        {"chemin_json": r["chemin_json"], "confirme": True})
    assert sortie["supprime"]
    assert not Path(donnees, "documents", "accord-suppression").exists()
    # La preuve est consommée : la suppression suivante redemande.
    r2 = devis()
    with pytest.raises(documents.Erreur, match="carte d'accord"):
        documents.document_supprimer(
            {"chemin_json": r2["chemin_json"], "confirme": True})


def test_sam_autres_suppressions_aussi_avec_carte(donnees, monkeypatch):
    brouillon = documents.brouillon_ecrire(
        {"type": "devis", "donnees": {"client": {"nom": "Client Test"}}})
    client = documents.client_ecrire({"nom": "Client Test"})["client"]
    ligne = documents.suivi_ecrire({"genre": "travaux", "ligne": {
        "date": "2027-01-05", "client": "Client Test",
        "travail": "Objet", "statut": "À faire"}})["ligne"]
    monkeypatch.delenv("MAREXGEN_CLE_APPLI", raising=False)
    for appel in (
            lambda: documents.brouillon_supprimer(
                {"id": brouillon["brouillon"]["id"], "confirme": True}),
            lambda: documents.client_supprimer(
                {"id": client["id"], "confirme": True}),
            lambda: documents.suivi_supprimer(
                {"genre": "travaux", "id": ligne["id"], "confirme": True}),
            lambda: tableur_service.commande_supprimer(
                {"chemin": "documents/tableurs/2027/Budget.xlsx"}),
            lambda: tableur_service.commande_brouillon_supprimer(
                {"id": "brouillon-test"})):
        with pytest.raises((documents.Erreur, tableur_service.Erreur),
                           match="carte d'accord"):
            appel()
    # Détection côté pont : carte toujours, Godmode compris.
    for code in (
            "subprocess.run([sys.executable, 'src/documents.py', "
            "'document-supprimer'], input='{}')",
            "subprocess.run([sys.executable, 'src/documents.py', "
            "'suivi-supprimer'], input='{}')",
            "subprocess.run([sys.executable, 'src/tableur_service.py', "
            "'supprimer'], input='{}')",
            "documents.document_supprimer({'confirme': True})"):
        raison, extrait = analyser_action_sensible(code)
        assert raison == RAISON_SUPPRESSION_LISTE and extrait, code
    raison, _ = analyser_action_sensible(
        "subprocess.run([sys.executable, 'src/documents.py', 'liste'])")
    assert raison == ""
    # Miniature et preuve d'accord : interdites au code de SAM.
    assert code_touche_fichier_protege(
        "subprocess.run([sys.executable, 'src/documents.py', "
        "'document-miniature'])")
    assert code_touche_fichier_protege(
        "open('data/documents/accord-suppression', 'w')")


def test_miniature_ecran_seulement(donnees, monkeypatch):
    r = devis()
    sortie = documents.document_miniature({"chemin_json": r["chemin_json"]})
    assert "Client Test" in sortie["html"]
    monkeypatch.delenv("MAREXGEN_CLE_APPLI", raising=False)
    with pytest.raises(documents.Erreur, match="réservée à l'écran"):
        documents.document_miniature({"chemin_json": r["chemin_json"]})


def test_liste_taille_et_numero_base(donnees):
    r = devis()
    doc = documents.liste_documents()["documents"][0]
    attendu = sum(os.path.getsize(r[cle]) for cle in
                  ("chemin_word", "chemin_pdf", "chemin_excel",
                   "chemin_json"))
    assert doc["taille"] == attendu and doc["taille"] > 0
    assert doc["numero_base"] == r["numero"]
    assert doc["nom_fichier"]


def test_produit_photo_meme_site_seulement(donnees):
    documents.sites_ecrire({"sites": [{
        "adresse": "https://boutique-test.example",
        "nom": "Boutique test", "usage": "e-commerce", "prix": "ttc"}]})
    page = """<ul><li class="product">
      <a href="/product/article-test/"><img src="/images/article.jpg"
        alt=""></a>
      <h2>Article test</h2>
      <span class="price">10 000 F CFA</span>
      <span>En stock</span></li>
      <li class="product">
      <a href="/product/autre-test/"><img
        src="https://ailleurs.example/photo.jpg" alt=""></a>
      <h2>Autre test</h2>
      <span class="price">20 000 F CFA</span></li></ul>"""
    r = documents.produits_chercher(
        {"mots": "test"}, lire_page=lambda url: page)
    par_nom = {p["nom"]: p for p in r["produits"]}
    assert par_nom["Article test"]["image"] == \
        "https://boutique-test.example/images/article.jpg"
    assert par_nom["Autre test"]["image"] == ""


def test_corbeille_partagee_pas_recopiee():
    # Une seule implémentation : tableur_service ré-exporte celle de
    # suppression.py, documents.py l'utilise aussi.
    source_tableur = Path(tableur_service.__file__).read_text(
        encoding="utf-8")
    assert "SHFileOperationW" not in source_tableur
    assert "suppression.vers_corbeille" in source_tableur
    source_documents = "\n".join(
        chemin.read_text(encoding="utf-8")
        for chemin in sorted(
            Path(documents.__file__).parent.glob("documents*.py")))
    assert "SHFileOperationW" not in source_documents
    assert "suppression.vers_corbeille" in source_documents
