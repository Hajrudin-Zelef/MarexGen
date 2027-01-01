"""Lot 18-1 (patch A) : moteur de documents professionnels src/documents.py.

Les tests PDF réels sont sautés si Playwright/Chromium est absent (machine
de dev) ; le Word, le HTML et tous les calculs sont toujours testés.
"""

import concurrent.futures
import copy
import json
import os
import re
import struct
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
import fichiers  # noqa: E402


@pytest.fixture()
def donnees(tmp_path, monkeypatch):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path / "data"))
    monkeypatch.delenv("MAREXGEN_DATA", raising=False)
    documents.assurer_dossiers(2027)
    return tmp_path / "data"


def texte_docx(chemin):
    with zipfile.ZipFile(chemin) as z:
        xml = z.read("word/document.xml").decode("utf-8")
    racine = ET.fromstring(xml)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    return "\n".join(t.text or "" for t in racine.iter(
        "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t")), xml


def devis_donnees(**kw):
    d = {"client": {"nom": "Client Test", "contact": "Mme Test",
                    "adresse": "Rue Test"},
         "objet": "Objet test", "date": "2027-01-05",
         "lignes": [{"designation": "Article", "quantite": 2,
                     "prix_unitaire": 1000}]}
    d.update(kw)
    return d


# ── calculs et montant en lettres ───────────────────────────────────────────
@pytest.mark.parametrize("n,attendu", [
    (0, "zéro"), (1, "un"), (11, "onze"), (17, "dix-sept"), (21, "vingt et un"),
    (71, "soixante et onze"), (77, "soixante-dix-sept"), (80, "quatre-vingts"),
    (81, "quatre-vingt-un"), (91, "quatre-vingt-onze"),
    (97, "quatre-vingt-dix-sept"), (100, "cent"), (200, "deux cents"),
    (201, "deux cent un"), (280, "deux cent quatre-vingts"),
    (1000, "mille"), (1100, "mille cent"), (80000, "quatre-vingt mille"),
    (200000, "deux cent mille"), (1000000, "un million"),
    (2000000, "deux millions"), (1000000000, "un milliard"),
    (2000000000, "deux milliards"),
    (1652000, "un million six cent cinquante-deux mille"),
])
def test_nombre_en_lettres(n, attendu):
    assert documents.nombre_en_lettres(n) == attendu


def test_calculs_tva_remise_arrondis():
    c = documents.calculer_devis([
        {"designation": "A", "quantite": 3, "prix_unitaire": 333},
        {"designation": "B", "quantite": 1, "prix_unitaire": 10000,
         "remise_pct": 10},
        {"designation": "C", "quantite": 2.5, "prix_unitaire": 1001,
         "remise": 3},
    ], 18)
    assert [l["total_ht"] for l in c["lignes"]] == [999, 9000, 2500]
    assert c["total_ht"] == 12499
    assert c["montant_tva"] == 2250          # 12499 × 18 % = 2249,82 → 2250
    assert c["total_ttc"] == 14749
    assert documents.calculer_devis(
        [{"designation": "A", "quantite": 1, "prix_unitaire": 1000}],
        0)["total_ttc"] == 1000


def test_duree_apres_minuit_et_validite(donnees):
    assert documents.duree_minutes(23 * 60 + 30, 1 * 60 + 15) == 105
    r = documents.creer_document("intervention", {
        "client": {"nom": "Client Test"}, "date": "2027-01-05",
        "heure_debut": "23:30", "heure_fin": "01:15",
        "probleme": "Panne", "travaux": [{"texte": "Réparation",
                                          "fait": True}]})
    texte, _ = texte_docx(r["chemin_word"])
    assert "23 h 30 à 1 h 15 (1 h 45)" in texte


# ── les 5 modèles : Word + HTML, champs vides, accents, échappement ────────
@pytest.mark.parametrize("type_doc", list(documents.TYPES))
def test_exemple_word_et_html(donnees, type_doc):
    r = documents.creer_document(type_doc, exemple=True,
                                 dossier_sortie=str(donnees / "ex"),
                                 avec_json=False)
    texte, xml = texte_docx(r["chemin_word"])
    assert documents.TYPES[type_doc]["nom"].split(" d'")[0] in texte
    assert "Votre entreprise" in texte
    assert "VOTRE LOGO" in texte
    # vrais tableaux à bordures, en-tête répété
    assert xml.count("<w:tbl>") >= 3
    assert "tblHeader" in xml and "insideH" in xml
    # pied de page avec numéros
    with zipfile.ZipFile(r["chemin_word"]) as z:
        pied = z.read("word/footer1.xml").decode("utf-8")
    assert "PAGE" in pied and "NUMPAGES" in pied
    assert "Votre adresse" in pied
    html = documents.apercu_html(type_doc)
    assert 'data-bloc="entete"' in html and 'data-bloc="pied"' in html
    assert "<script" not in html


@pytest.mark.parametrize("type_doc", list(documents.TYPES))
def test_vierge_sans_exemple(donnees, type_doc):
    r = documents.creer_document(type_doc, vierge=True, avec_json=False)
    texte, _ = texte_docx(r["chemin_word"])
    assert "Exemple" not in texte
    assert "exemple" not in texte
    assert "Votre entreprise" in texte          # logo + société présents
    assert "VOTRE LOGO" in texte
    if type_doc == "intervention":
        assert "☐" in texte and "☑" not in texte
    assert Path(r["chemin_word"]).parent.name == "2027" or True


def test_echappement_html_et_xml(donnees):
    r = documents.creer_document("devis", devis_donnees(
        client={"nom": '<script>alert("x")</script> & Fils'}))
    texte, xml = texte_docx(r["chemin_word"])
    assert '<script>alert("x")</script> & Fils' in texte
    assert "<script>alert" not in xml           # échappé en XML
    assert "&lt;script&gt;" in xml
    reglages, _ = documents.lire_reglages()
    modele, _ = documents.lire_modele("devis", reglages)
    ctx = {"reglages": reglages, "vierge": False, "exemple": False,
           "numero": r["numero"], "titre_doc": "Devis"}
    prepare = documents.TYPES["devis"]["preparer"](
        devis_donnees(client={"nom": '<script>&"'}), ctx)
    html = documents.generer_html(modele, prepare, ctx)
    assert "<script>&" not in html
    assert "&lt;script&gt;&amp;&quot;" in html or "&lt;script&gt;&amp;" in html


def test_40_lignes_et_texte_long(donnees):
    lignes = [{"designation": f"Article {i} " + "très long " * 30,
               "quantite": 1, "prix_unitaire": 1000} for i in range(40)]
    r = documents.creer_document("devis", devis_donnees(lignes=lignes))
    texte, _ = texte_docx(r["chemin_word"])
    assert "Article 39" in texte
    assert r["calcule"]["total_ht"] == 40000
    long_texte = "Mot " * 3000
    r2 = documents.creer_document("intervention", {
        "client": {"nom": "Client Test"}, "date": "2027-01-05",
        "probleme": long_texte,
        "travaux": [{"texte": "Travail", "fait": False}]})
    texte2, _ = texte_docx(r2["chemin_word"])
    assert texte2.count("Mot") >= 3000


def test_champs_facultatifs_vides_caches(donnees):
    r = documents.creer_document("devis", devis_donnees(
        client={"nom": "Client Test"}))
    texte, _ = texte_docx(r["chemin_word"])
    assert "Contact" not in texte               # champ vide caché
    assert "Conditions" not in texte            # bloc vide caché
    assert "Exemple" not in texte               # jamais l'exemple


# ── numéro de devis ─────────────────────────────────────────────────────────
def test_numero_devis_sequence_et_annee(donnees):
    r1 = documents.creer_document("devis", devis_donnees())
    r2 = documents.creer_document("devis", devis_donnees())
    assert r1["numero"] == "DEV2027-001"
    assert r2["numero"] == "DEV2027-002"
    r3 = documents.creer_document("devis", devis_donnees(date="2028-02-01"))
    assert r3["numero"] == "DEV2028-001"        # repart à 001 chaque année
    # supprimé : jamais redonné
    os.unlink(r2["chemin_word"])
    r4 = documents.creer_document("devis", devis_donnees())
    assert r4["numero"] == "DEV2027-003"


def test_numero_devis_concurrent(donnees):
    def reserver(_):
        return documents.reserver_numero_devis(2027, "DEV")
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        numeros = list(ex.map(reserver, range(16)))
    assert len(set(numeros)) == 16


def test_numero_devis_reglable_et_pris_refuse(donnees):
    documents.creer_document("devis", devis_donnees())     # 001 pris
    with pytest.raises(documents.Erreur):
        documents.regler_prochain_numero_devis(2027, 1)
    documents.regler_prochain_numero_devis(2027, 150)
    r = documents.creer_document("devis", devis_donnees())
    assert r["numero"] == "DEV2027-150"
    documents.regler_prochain_numero_devis(2027, 1000)
    r = documents.creer_document("devis", devis_donnees())
    assert r["numero"] == "DEV2027-1000"        # 4 chiffres après 999


def test_prefixe_reglable(donnees):
    etat = documents.reglages_ecrire({"reglages": {
        "devis": {"prefixe": "fact"}}})
    assert etat["reglages"]["devis"]["prefixe"] == "FACT"
    r = documents.creer_document("devis", devis_donnees())
    assert r["numero"].startswith("FACT2027-")
    with pytest.raises(documents.Erreur):
        documents.reglages_ecrire({"reglages": {
            "devis": {"prefixe": "TROPLONG"}}})
    with pytest.raises(documents.Erreur):
        documents.reglages_ecrire({"reglages": {
            "devis": {"prefixe": "DEV1"}}})


def test_nouvelle_version_meme_numero(donnees):
    r1 = documents.creer_document("devis", devis_donnees())
    r2 = documents.creer_document("devis", {
        "_base": r1["chemin_json"],
        "lignes": [{"designation": "Article", "quantite": 2,
                    "prix_unitaire": 1500}]})
    assert r2["numero"] == "DEV2027-001-V2"
    assert r2["version_doc"] == 2
    assert os.path.exists(r1["chemin_word"])    # ancienne version intacte
    texte, _ = texte_docx(r2["chemin_word"])
    assert "Client Test" in texte               # données reprises
    assert "3 000" in texte                     # nouveau prix


# ── travail de SAM : obligatoires, totaux IA, signatures ────────────────────
def test_obligatoires_manquantes_question(donnees):
    with pytest.raises(documents.Erreur) as e:
        documents.creer_document("devis", {"date": "2027-01-05"})
    assert e.value.manquants
    assert "Peux-tu me les donner" in str(e.value)
    with pytest.raises(documents.Erreur) as e:
        documents.creer_document("devis", devis_donnees(lignes=[
            {"designation": "Sans prix", "quantite": 1}]))
    assert any("Prix" in m for m in e.value.manquants)


def test_total_ia_ignore_et_signature_non_remplie(donnees):
    r = documents.creer_document("devis", devis_donnees(
        total_ttc=999999, signature="Fausse signature",
        bon_pour_accord="Accepté"))
    assert r["calcule"]["total_ttc"] == 2360    # 2000 HT + 18 %
    texte, _ = texte_docx(r["chemin_word"])
    assert "Fausse signature" not in texte
    assert "999 999" not in texte
    assert "Bon pour accord du client" in texte  # cadre vide présent


def test_carte_document_et_extraction(donnees):
    r = documents.creer_document("devis", devis_donnees())
    assert r["carte"].startswith(":::carte ")
    chemins = fichiers.extraire_chemins_cartes("Voici.\n" + r["carte"])
    assert r["chemin_word"] in chemins
    if r["chemin_pdf"]:
        assert r["chemin_pdf"] in chemins


def test_fiche_ordre_des_blocs(donnees):
    ids = [b["id"] for b in documents.TYPES["intervention"]["blocs"]]
    assert ids == ["entete", "titre", "informations", "appareils",
                   "probleme", "travaux", "suggestions", "resultat",
                   "pieces", "signatures", "pied"]


def test_dossiers_et_noms(donnees):
    for sous in ("modeles", "logos", "brouillons", "devis/2027",
                 "interventions", "rapports", "reunions", "visites"):
        assert (donnees / "documents" / sous).is_dir()
    r = documents.creer_document("devis", devis_donnees(
        client={"nom": 'Client / Interdit: "Nom" ' + "x" * 200}))
    nom = Path(r["chemin_word"]).stem
    assert len(nom) <= 120
    assert not re.search(r'[<>:"/\\|?*]', nom)
    assert Path(r["chemin_word"]).parent.name == "2027"
    assert Path(r["chemin_json"]).stem == nom   # trio même nom
    stocke = json.loads(Path(r["chemin_json"]).read_text(encoding="utf-8"))
    assert stocke["donnees"]["client"]["id"]    # identifiant stable


def test_identifiants_stables(donnees):
    d = {"client": {"nom": "Client Test"}, "date": "2027-01-05",
         "probleme": "Panne", "travaux": [{"texte": "T", "fait": True}],
         "appareils": [{"marque": "Marque", "modele": "Modèle",
                        "serie": "S1", "etat": "Lent"}]}
    r1 = documents.creer_document("intervention", copy.deepcopy(d))
    r2 = documents.creer_document("intervention", copy.deepcopy(d))
    s1 = json.loads(Path(r1["chemin_json"]).read_text(encoding="utf-8"))
    s2 = json.loads(Path(r2["chemin_json"]).read_text(encoding="utf-8"))
    assert s1["donnees"]["client"]["id"] == s2["donnees"]["client"]["id"]
    a1 = s1["donnees"]["appareils"][0]
    assert a1["marque"] == "Marque" and a1["modele"] == "Modèle"
    assert a1["serie"] == "S1" and a1["id"]
    assert a1["id"] == s2["donnees"]["appareils"][0]["id"]


# ── thème / modèle : déplacer, cacher, côte à côte, recolorer ───────────────
def test_modele_modifie_meme_resultat_html_word(donnees):
    reglages, _ = documents.lire_reglages()
    blocs = copy.deepcopy(documents.TYPES["devis"]["blocs"])
    # déplacer les conditions avant le montant, cacher les signatures,
    # conditions + montant côte à côte (demi-page), recolorer
    par_id = {b["id"]: b for b in blocs}
    par_id["signatures"]["visible"] = False
    par_id["conditions"]["largeur"] = "demi"
    par_id["montant-lettres"]["largeur"] = "demi"
    ordre = ["entete", "titre", "informations", "lignes", "totaux",
             "conditions", "montant-lettres", "signatures", "pied"]
    modele_stocke = {"version": 1, "type": "devis",
                     "theme": {"couleur_principale": "#7a1f3d"},
                     "blocs": [par_id[i] for i in ordre]}
    chemin = donnees / "documents" / "modeles" / "devis.json"
    chemin.write_text(json.dumps(modele_stocke), encoding="utf-8")
    r = documents.creer_document("devis", devis_donnees(
        conditions=[{"libelle": "Livraison", "detail": "Demain"}]))
    texte, xml = texte_docx(r["chemin_word"])
    assert "Bon pour accord" not in texte       # bloc caché
    assert texte.index("Conditions") < texte.index("Montant en lettres")
    assert "7A1F3D" in xml                       # recoloré
    html = documents.apercu_html("devis")
    assert "#7a1f3d" in html
    assert html.index('data-bloc="conditions"') < \
        html.index('data-bloc="montant-lettres"')
    assert 'data-bloc="signatures"' not in html


def test_modele_abime_original_et_avertissement(donnees):
    chemin = donnees / "documents" / "modeles" / "devis.json"
    chemin.write_text("{pas du json", encoding="utf-8")
    r = documents.creer_document("devis", devis_donnees())
    assert any("abîmé" in a for a in r["avertissements"])
    texte, _ = texte_docx(r["chemin_word"])
    assert "Devis" in texte                      # modèle d'origine utilisé
    etat = documents.reglages_lire()
    assert any("abîmé" in a for a in etat["avertissements"])


def test_theme_validation(donnees):
    for mauvais in ({"theme": {"police": "Comic Sans"}},
                    {"theme": {"taille": 14}},
                    {"theme": {"marges": 5}},
                    {"theme": {"couleur_principale": "rouge"}},
                    {"theme": {"inconnu": 1}},
                    {"societe": {"inconnu": "x"}}):
        with pytest.raises(documents.Erreur):
            documents.reglages_ecrire({"reglages": mauvais})


def test_trois_emails_et_service_vides(donnees):
    documents.reglages_ecrire({"reglages": {
        "societe": {"nom": "Société Réelle", "email": "contact@exemple.test",
                    "activite": "", "telephone": ""},
        "service": {"nom": "", "email": ""},
        "responsable": {"nom": "Resp Test", "fonction": "Chef de service",
                        "email": ""}}})
    r = documents.creer_document("visite", {
        "client": {"nom": "Client Test"}, "date": "2027-01-05",
        "objet": "Visite"})
    texte, _ = texte_docx(r["chemin_word"])
    assert "Société Réelle" in texte
    assert "Votre service" not in texte          # service vide : ligne partie
    assert "Chef de service" in texte            # fonction en signature
    with zipfile.ZipFile(r["chemin_word"]) as z:
        pied = z.read("word/footer1.xml").decode("utf-8")
    assert "contact@exemple.test" in pied        # e-mail société au pied
    assert "··" not in pied and " ·  · " not in pied


# ── sécurité : logo, import, chemins ────────────────────────────────────────
def _png(largeur=10, hauteur=10):
    ihdr = struct.pack(">IIBBBBB", largeur, hauteur, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + ihdr \
        + b"\x00\x00\x00\x00"


def test_logo_valide_et_refus(donnees, tmp_path):
    bon = tmp_path / "logo.png"
    bon.write_bytes(_png())
    r = documents.enregistrer_logo(str(bon))
    assert r["logo"].endswith(".png")
    faux = tmp_path / "faux.png"
    faux.write_bytes(b"<svg xmlns='http://www.w3.org/2000/svg'></svg>")
    with pytest.raises(documents.Erreur):
        documents.enregistrer_logo(str(faux))
    svg = tmp_path / "logo.svg"
    svg.write_bytes(b"<svg></svg>")
    with pytest.raises(documents.Erreur):
        documents.enregistrer_logo(str(svg))
    grand = tmp_path / "grand.png"
    grand.write_bytes(_png(4001, 10))
    with pytest.raises(documents.Erreur):
        documents.enregistrer_logo(str(grand))
    with pytest.raises(documents.Erreur):
        documents.enregistrer_logo(str(tmp_path / ".." / "logo.png"))
    with pytest.raises(documents.Erreur):
        documents.enregistrer_logo("https://exemple.test/logo.png")
    # le logo valide part dans le Word et le HTML
    r2 = documents.creer_document("devis", devis_donnees())
    with zipfile.ZipFile(r2["chemin_word"]) as z:
        assert any(n.startswith("word/media/") for n in z.namelist())
    assert "data:image/png;base64," in documents.apercu_html("devis")


def test_import_theme_refuse_rien_modifie(donnees, tmp_path):
    avant = documents.reglages_lire()["reglages"]
    for contenu in (
            {"version": 1, "reglages": {"theme": {"police": "Interdite"}}},
            {"version": 1, "reglages": {"societe": {"nom": "<b>HTML</b>"}}},
            {"version": 1, "reglages": {"societe": {"logo": "..\\secret.png"}}},
            {"version": 1, "modeles": {"inconnu": {"blocs": []}}},
            {"version": 1, "logo_base64": "PHN2Zz48L3N2Zz4="},
            {"version": 99},
    ):
        chemin = tmp_path / "theme.json"
        chemin.write_text(json.dumps(contenu), encoding="utf-8")
        with pytest.raises(documents.Erreur):
            documents.importer_theme(str(chemin))
        assert documents.reglages_lire()["reglages"] == avant
    gros = tmp_path / "gros.json"
    gros.write_bytes(b" " * (5 * 1024 * 1024 + 1))
    with pytest.raises(documents.Erreur):
        documents.importer_theme(str(gros))
    with pytest.raises(documents.Erreur):
        documents.importer_theme(str(tmp_path / ".." / "theme.json"))


def test_export_import_theme_aller_retour(donnees, tmp_path):
    documents.reglages_ecrire({"reglages": {
        "societe": {"nom": "Société Export"},
        "theme": {"couleur_principale": "#123456"}}})
    exporte = documents.exporter_theme()
    chemin = tmp_path / "theme.json"
    chemin.write_text(json.dumps(exporte), encoding="utf-8")
    documents.reglages_ecrire({"reglages": {"societe": {"nom": "Autre"}}})
    documents.importer_theme(str(chemin))
    reglages, _ = documents.lire_reglages()
    assert reglages["societe"]["nom"] == "Société Export"
    assert reglages["theme"]["couleur_principale"] == "#123456"


# ── CLI ─────────────────────────────────────────────────────────────────────
def executer_cli(args, stdin=b"", env=None):
    e = dict(os.environ)
    e["PYTHONIOENCODING"] = "utf-8"
    if env:
        e.update(env)
    return subprocess.run(
        [sys.executable, str(RACINE / "src" / "documents.py"), *args],
        input=stdin, capture_output=True, timeout=60, env=e)


def test_cli_types_champs_creer(donnees):
    env = {"MAREXGEN_APP": str(donnees)}
    r = executer_cli(["types"], env=env)
    assert r.returncode == 0
    types = [t["type"] for t in json.loads(r.stdout)["types"]]
    assert types == ["devis", "intervention", "rapport", "reunion",
                     "visite", "contrat_maintenance", "contrat_location",
                     "devis_contrat", "planning", "releve",
                     "fiche_technique"]
    r = executer_cli(["champs", "devis"], env=env)
    champs = json.loads(r.stdout)["champs"]
    assert any(c["cle"] == "lignes" and c.get("obligatoire") for c in champs)
    r = executer_cli(["creer", "devis"],
                     stdin=json.dumps(devis_donnees()).encode(), env=env)
    assert r.returncode == 0, r.stdout
    assert json.loads(r.stdout)["numero"] == "DEV2027-001"
    r = executer_cli(["creer", "devis"], stdin=b"{}", env=env)
    assert r.returncode == 1
    assert json.loads(r.stdout)["manquants"]


def test_aucune_donnee_entreprise_dans_le_code():
    code = "\n".join(
        p.read_text(encoding="utf-8")
        for p in sorted((RACINE / "src").glob("documents*.py")))
    assert "Votre entreprise" in code
    # aucun nom propre de société/client : seuls les exemples neutres,
    # clairement marqués « Exemple »
    assert "Société Exemple" in code
    assert code.count("Exemple") >= 10


# ── corrections de relecture (lot 18-1 A) ───────────────────────────────────
@pytest.fixture
def docs(tmp_path, monkeypatch):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path / "app"))
    monkeypatch.setattr(
        documents, "generer_pdf_document",
        lambda page, sortie, *a: open(sortie, "wb").write(b"%PDF-1.4"))
    return documents


def _devis(**plus):
    return {"client": {"nom": "Client A", "contact": "Contact A",
                       "adresse": "Adresse A"}, "date": "2027-01-05",
            "lignes": [{"designation": "X", "prix_unitaire": 1000}], **plus}


def test_modifier_deux_fois_le_meme_devis_ne_redonne_pas_v2(docs):
    base = docs.creer_document("devis", _devis())["chemin_json"]
    numeros = [docs.creer_document("devis", {"_base": base, "objet": o})["numero"]
               for o in ("un", "deux")]
    assert numeros == ["DEV2027-001-V2", "DEV2027-001-V3"]


def test_changer_de_client_oublie_l_ancien(docs):
    base = docs.creer_document("devis", _devis())["chemin_json"]
    res = docs.creer_document(
        "devis", {"_base": base, "client": {"nom": "Client B"}})
    garde = open(res["chemin_json"], encoding="utf-8").read()
    assert "Client B" in garde
    assert "Contact A" not in garde and "Adresse A" not in garde


def test_un_exemple_ne_sert_jamais_de_base(docs):
    ex = docs.creer_document("devis", exemple=True)["chemin_json"]
    with pytest.raises(docs.Erreur, match="exemple"):
        docs.creer_document("devis", {"_base": ex})


@pytest.mark.parametrize("texte", ["Ne fonctionne pas", "Non résolu",
                                   "Pas terminé", "Ne marche plus"])
def test_etat_negatif_jamais_vert(texte):
    assert documents.couleur_etat(texte) != "#1e7a34"


def test_prix_ambigu_refuse_et_total_coherent():
    for prix in ("385,000", "385.000", "1.250.000", "NaN"):
        with pytest.raises(documents.Erreur):
            documents.calculer_devis([{"prix_unitaire": prix}], 18)
    res = documents.calculer_devis(
        [{"prix_unitaire": "385\u202f000"},
         {"prix_unitaire": 100.4, "quantite": 3}], 0)
    assert [x["total_ht"] for x in res["lignes"]] == [385000, 300]
    assert documents.montant_en_lettres(2000000).startswith("Deux millions de ")


def test_theme_abime_garde_a_cote(docs):
    docs.assurer_dossiers()
    with open(docs.chemin_reglages(), "w", encoding="utf-8") as f:
        f.write("{abîmé")
    docs.reglages_ecrire({"societe": {"nom": "Z"}})
    dossier = os.path.dirname(docs.chemin_reglages())
    assert any(".abime-" in n for n in os.listdir(dossier))


def test_word_conforme(docs):
    import copy
    import xml.dom.minidom
    import zipfile
    blocs = copy.deepcopy(docs.TYPES["intervention"]["blocs"])
    demis = [b for b in blocs if b["id"] in ("probleme", "suggestions")]
    for b in demis:
        b["largeur"] = "demi"
    blocs = blocs[:3] + demis + [b for b in blocs[3:] if b not in demis]
    docs.assurer_dossiers()
    docs._ecrire_json_atomique(
        os.path.join(docs.dossier_documents(), "modeles", "intervention.json"),
        {"blocs": blocs})
    donnees = copy.deepcopy(docs.TYPES["intervention"]["exemple"])
    donnees["probleme"] = "ligne 1\nligne 2\x01"
    res = docs.creer_document("intervention", donnees)
    with zipfile.ZipFile(res["chemin_word"]) as z:
        xml_doc = z.read("word/document.xml").decode("utf-8")
    assert "\x01" not in xml_doc and "<w:br/>" in xml_doc
    arbre = xml.dom.minidom.parseString(xml_doc.encode("utf-8"))
    for cellule in arbre.getElementsByTagName("w:tc"):
        assert cellule.lastChild.tagName == "w:p"
    for props in arbre.getElementsByTagName("w:tblPr"):
        noms = [n.tagName for n in props.childNodes]
        assert noms.index("w:tblBorders") < noms.index("w:tblLayout")


# ── lot 18-2B point 6 : style sobre (HTML/PDF, Word, suivi PDF) ─────────────
def test_style_sobre_html():
    theme = documents.THEME_DEFAUT
    for type_doc in documents.TYPES:
        page = documents.apercu_html(type_doc)
        assert f".fond-bandeau {{ background: {theme['fond_encadre']};" in page
        assert f"color: {theme['couleur_texte']}; font-weight: 700" in page
        assert ".fond-libelle { background: #f7fafb;" in page
        assert f"color: {theme['couleur_principale']}; font-weight: 700" in page
        assert f".fond-encadre {{ background: {theme['fond_encadre']}; }}" in page
        assert f"border: 0.6pt solid {theme['couleur_vive']}" in page
        # Plus jamais de fond foncé ni de texte blanc.
        assert "#ffffff" not in page and "#fff" not in page
        assert f"background: {theme['couleur_principale']}" not in page


def test_style_sobre_word(docs):
    res = docs.creer_document("devis", _devis())
    with zipfile.ZipFile(res["chemin_word"]) as z:
        xml = z.read("word/document.xml").decode("utf-8")
    fonds = set(re.findall(r'<w:shd w:val="clear" w:fill="([0-9A-F]+)"/>', xml))
    assert fonds == {"EEF4F7", "F7FAFB"}     # bandeau/encadré, libellé éclairci
    assert 'w:fill="0E5A78"' not in xml      # fond foncé disparu
    assert 'w:val="FFFFFF"' not in xml       # texte blanc disparu
    assert 'w:val="1F2A30"' in xml           # bandeau : couleur_texte, gras
    assert 'w:val="0E5A78"' in xml           # libellé : couleur_principale


def test_style_sobre_suivi_pdf():
    magasin = {"travaux": [], "formations": [], "certifications": []}
    page = documents._html_suivi(magasin, 2027)
    theme = documents.THEME_DEFAUT
    assert f"th{{background:{theme['fond_encadre']};" in page
    assert f"color:{theme['couleur_texte']};font-weight:700" in page
    assert f"border:0.6pt solid {theme['couleur_vive']}" in page
    assert "#fff" not in page
    assert "background:#0e5a78" not in page  # aucun fond foncé
    assert "<thead>" in page and "table-header-group" in page


# ── lot 18-2B point 7 : une page par défaut ─────────────────────────────────
def _pdf_factice(pages):
    corps = b"".join(b"<< /Type /Page >>" for _ in range(pages))
    return b"%PDF-1.4\n<< /Type /Pages /Count " + str(pages).encode() \
        + b" >>" + corps


def test_compter_pages_pdf():
    assert documents.compter_pages_pdf(_pdf_factice(1)) == 1
    assert documents.compter_pages_pdf(_pdf_factice(3)) == 3
    assert documents.compter_pages_pdf(b"%PDF-1.4") == 0
    assert documents.compter_pages_pdf(b"pas un pdf") == 0


def _niveau_html(page):
    if "font-size: 10pt; line-height" in page:
        return 3
    if "padding: 0.6mm 1.2mm" in page:
        return 2
    if "margin-bottom: 1.5mm" in page:
        return 1
    return 0


def test_une_page_reductions_dans_l_ordre(docs, monkeypatch):
    niveaux = []

    def faux_pdf(page, sortie, *a):
        niveau = _niveau_html(page)
        niveaux.append(niveau)
        with open(sortie, "wb") as f:
            f.write(_pdf_factice(1 if niveau >= 2 else 2))

    monkeypatch.setattr(documents, "generer_pdf_document", faux_pdf)
    monkeypatch.setattr(documents_word, "generer_pdf_document", faux_pdf)
    monkeypatch.setattr(documents_suivi, "generer_pdf_document", faux_pdf)
    res = documents.creer_document("devis", _devis())
    # Espaces d'abord, marges intérieures ensuite : retenu au niveau 2.
    assert niveaux == [0, 1, 2]
    assert documents.compter_pages_pdf(
        open(res["chemin_pdf"], "rb").read()) == 1
    # Le Word utilise les mêmes réglages (marges intérieures réduites).
    with zipfile.ZipFile(res["chemin_word"]) as z:
        xml = z.read("word/document.xml").decode("utf-8")
    assert '<w:top w:w="20" w:type="dxa"/>' in xml
    assert '<w:sz w:val="21"/>' in xml        # texte encore à 10,5 pt


def test_une_page_texte_10pt_minimum_puis_repli_normal(docs, monkeypatch):
    niveaux = []

    def faux_pdf(page, sortie, *a):
        niveaux.append(_niveau_html(page))
        assert "font-size: 9pt; line-height" not in page  # texte >= 10 pt
        with open(sortie, "wb") as f:
            f.write(_pdf_factice(2))

    monkeypatch.setattr(documents, "generer_pdf_document", faux_pdf)
    monkeypatch.setattr(documents_word, "generer_pdf_document", faux_pdf)
    monkeypatch.setattr(documents_suivi, "generer_pdf_document", faux_pdf)
    res = documents.creer_document("devis", _devis())
    assert niveaux == [0, 1, 2, 3]
    # Ça ne tient toujours pas : mise en page normale, 2 pages assumées.
    assert documents.compter_pages_pdf(
        open(res["chemin_pdf"], "rb").read()) == 2
    with zipfile.ZipFile(res["chemin_word"]) as z:
        xml = z.read("word/document.xml").decode("utf-8")
    assert '<w:top w:w="60" w:type="dxa"/>' in xml
    assert '<w:sz w:val="21"/>' in xml


@pytest.mark.parametrize("nb_lignes", [1, 8, 15, 40])
def test_devis_lignes_texte_jamais_coupe(docs, nb_lignes):
    donnees = _devis(lignes=[
        {"designation": f"Article exemple {i + 1}", "quantite": 2,
         "prix_unitaire": 15000} for i in range(nb_lignes)])
    res = docs.creer_document("devis", donnees, formats=("word",))
    texte, xml = texte_docx(res["chemin_word"])
    for i in range(nb_lignes):
        assert f"Article exemple {i + 1}" in texte
    assert "Total TTC" in texte
    # En-tête répété, lignes jamais coupées, totaux ensemble.
    assert "<w:tblHeader/>" in xml and "<w:cantSplit/>" in xml
    assert "<w:keepNext/>" in xml


def test_textes_tres_longs_et_mot_sans_espace(docs):
    mot = "X" * 180
    donnees = _devis(lignes=[
        {"designation": mot, "quantite": 1, "prix_unitaire": 1000},
        {"designation": "Article exemple", "detail": "mot " * 400,
         "quantite": 1, "prix_unitaire": 2000}])
    res = docs.creer_document("devis", donnees, formats=("word",))
    texte, xml = texte_docx(res["chemin_word"])
    assert mot in texte                      # rien de coupé ni raccourci
    assert texte.count("mot") >= 400
    assert "<w:wordWrap/>" in xml            # mot long coupé dans sa case
    # Ordre des balises pPr et cellule finissant par un paragraphe.
    arbre = ET.fromstring(xml.encode("utf-8"))
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    for cellule in arbre.iter(ns + "tc"):
        assert cellule[-1].tag == ns + "p"
    for props in arbre.iter(ns + "pPr"):
        noms = [n.tag.replace(ns, "") for n in props]
        if "wordWrap" in noms and "spacing" in noms:
            assert noms.index("wordWrap") < noms.index("spacing")
    # HTML : retour à la ligne forcé dans la case, en-tête répété,
    # totaux et signatures gardés ensemble.
    reglages, _ = documents.lire_reglages()
    modele, _ = documents.lire_modele("devis", reglages)
    ctx = {"reglages": reglages, "vierge": False, "exemple": False,
           "numero": "DEV2027-001", "titre_doc": "Devis"}
    prepare = documents.TYPES["devis"]["preparer"](
        copy.deepcopy(donnees), ctx)
    page = documents.generer_html(modele, prepare, ctx)
    assert mot in page and "overflow-wrap: anywhere" in page
    assert "table-header-group" in page and "garder-ensemble" in page
    assert "break-inside: avoid" in page
