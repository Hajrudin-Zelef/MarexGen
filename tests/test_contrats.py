"""Lot 18-5 A : contrats, devis de contrat, planning, relevé.

Exemples neutres inventés seulement. PDF simulé (le vrai Chromium
est vérifié à la main) ; Word, HTML, Excel et calculs sont réels.
"""

import copy
import datetime
import json
import re
import sys
import zipfile
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import documents  # noqa: E402
import documents_contrats_controles  # noqa: E402
import documents_suivi  # noqa: E402
import documents_themes  # noqa: E402
import documents_volet  # noqa: E402
import documents_word  # noqa: E402


@pytest.fixture()
def docs(tmp_path, monkeypatch):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path / "app"))
    monkeypatch.delenv("MAREXGEN_DATA", raising=False)
    monkeypatch.setattr(documents, "_preuve_appli", lambda: True)
    monkeypatch.setattr(documents_themes, "_preuve_appli", lambda: True)
    monkeypatch.setattr(documents_contrats_controles, "_preuve_appli", lambda: True)
    monkeypatch.setattr(documents_volet, "_preuve_appli", lambda: True)
    monkeypatch.setattr(
        documents, "generer_pdf_document",
        lambda page, sortie, *a, **k: open(sortie, "wb").write(b"%PDF-1.4"))
    monkeypatch.setattr(
        documents_word, "generer_pdf_document",
        lambda page, sortie, *a, **k: open(sortie, "wb").write(b"%PDF-1.4"))
    monkeypatch.setattr(
        documents_suivi, "generer_pdf_document",
        lambda page, sortie, *a, **k: open(sortie, "wb").write(b"%PDF-1.4"))
    documents.assurer_dossiers(2027)
    return documents


def contrat(**plus):
    d = copy.deepcopy(documents.TYPES["contrat_maintenance"]["exemple"])
    d.update(plus)
    return d


def texte_docx(chemin):
    with zipfile.ZipFile(chemin) as z:
        return z.read("word/document.xml").decode("utf-8")


# 1. Échéances : 36 mois en 3, total non divisible par 3, somme exacte.
def test_echeances_somme_exacte_derniere_arrondi():
    ech = documents.echeances(1000001, 3, debut=datetime.date(2027, 1, 5),
                              intervalle_mois=12)
    assert [e["montant"] for e in ech] == [333333, 333333, 333335]
    assert sum(e["montant"] for e in ech) == 1000001
    assert [e["date"] for e in ech] == ["2027-01-05", "2028-01-05",
                                        "2029-01-05"]


def test_location_echeances_dans_donnees(docs):
    d = copy.deepcopy(documents.TYPES["contrat_location"]["exemple"])
    d["lignes"] = [{"designation": "Location (exemple)", "quantite": 36,
                    "prix_unitaire": 10001}]
    res = docs.creer_document("contrat_location", d, formats={"word"})
    garde = json.loads(Path(res["chemin_json"]).read_text("utf-8"))
    ech = garde["donnees"]["echeances"]
    assert len(ech) == 3 and all(e["id"] for e in ech)
    assert sum(e["montant"] for e in ech) == \
        garde["calcule"]["total_ttc"]
    assert garde["donnees"]["etat_contrat"] == "brouillon"
    assert garde["donnees"]["fin"] == "2030-01-04"
    assert garde["donnees"]["preavis_limite"]


# 2. Préavis et durée avec 29 février et fin de mois.
def test_mois_29_fevrier_fin_de_mois():
    assert documents.ajouter_mois(datetime.date(2028, 2, 29), 12) == \
        datetime.date(2029, 2, 28)
    assert documents.ajouter_mois(datetime.date(2027, 1, 31), 1) == \
        datetime.date(2027, 2, 28)
    assert documents.fin_contrat(datetime.date(2028, 2, 29), 12) == \
        datetime.date(2029, 2, 27)
    assert documents.preavis_limite(datetime.date(2027, 1, 1), 12, 3) == \
        datetime.date(2027, 9, 30)
    assert documents.duree_mois_texte(12) == "douze (12) mois"


# 3. Crochet, total faux, visites différentes : validation bloquée,
#    brouillon gardé, erreurs structurées [{champ, message}].
def test_validation_bloque_brouillon_garde(docs):
    d = contrat(prix_ttc_declare=999,
                articles=[{"id": "objet", "titre": "Objet",
                           "texte": "Client [Nom] : 9 visites par an."}])
    validation = docs.valider_contrat("contrat_maintenance", d)
    champs = {e["champ"] for e in validation["erreurs"]}
    assert "prix_ttc_declare" in champs and "articles" in champs
    assert all(set(e) == {"champ", "message"}
               for e in validation["erreurs"])
    res = docs.creer_document("contrat_maintenance", d, formats={"word"})
    assert res["numero"].startswith("CMT2027-")
    assert res["erreurs"]           # signalées, non bloquantes
    with pytest.raises(docs.Erreur) as exc:
        docs.creer_document("contrat_maintenance",
                            {**d, "etat_contrat": "valide"},
                            formats={"word"})
    assert exc.value.erreurs
    with pytest.raises(docs.Erreur):
        docs.creer_document("contrat_maintenance",
                            {**d, "valider": True}, formats={"word"})


def test_visites_article_prix_planning_incoherentes(docs):
    d = contrat(visites=[{"date": "2027-02-01", "site": "Agence A"}])
    erreurs = docs.valider_contrat("contrat_maintenance", d)["erreurs"]
    assert any(e["champ"] == "visites" for e in erreurs)
    d2 = contrat()
    d2["lignes"][0]["visites_par_an"] = 2
    erreurs = docs.valider_contrat("contrat_maintenance", d2)["erreurs"]
    assert any("visites" in e["message"] for e in erreurs)


def test_avertissement_dimanche_et_ferie_sans_bloquer(docs):
    d = contrat(visites_par_an=1,
                lignes=[{**ligne, "visites_par_an": 1}
                        for ligne in contrat()["lignes"]],
                visites=[{"date": "2027-01-10", "site": "Agence A"}],
                jours_feries=["2027-01-10"])
    validation = docs.valider_contrat("contrat_maintenance", d)
    assert len(validation["avertissements"]) == 2
    res = docs.creer_document(
        "contrat_maintenance", {**d, "etat_contrat": "valide"},
        formats={"word"})
    assert res["numero"]


# 4. Article déplacé puis retiré : numéros et renvois justes, renvoi
#    retiré signalé.
def test_article_deplace_retire_renvois(docs):
    articles = [
        {"id": "prix", "titre": "Prix",
         "texte": "Voir {article:objet} et {annexe:prix}."},
        {"id": "objet", "titre": "Objet", "texte": "Objet du contrat."},
    ]
    apercu = docs.apercu_donnees("contrat_maintenance",
                                 contrat(articles=articles))
    assert "Article 1. Prix" in apercu["html"]
    assert "Article 2. Objet" in apercu["html"]
    assert "Voir l&#x27;article 2 et l&#x27;annexe 3." in apercu["html"]
    retire = docs.apercu_donnees(
        "contrat_maintenance", contrat(articles=articles[:1]))
    assert any("retiré" in e["message"] for e in retire["erreurs"])
    assert "introuvable" in retire["html"]


# 5. Variante combinée : communs une fois, bonnes lignes d'entretien,
#    colonnes des deux variantes.
def test_variante_combinee(docs):
    d = contrat(types_equipements=["onduleurs", "videosurveillance"],
                conservation_jours=30)
    apercu = docs.apercu_donnees("contrat_maintenance", d)
    titres = re.findall(r"Article \d+\. ([^<]+)", apercu["html"])
    assert len(titres) == len(set(titres))
    assert "Arrêt de l&#x27;onduleur et test d&#x27;autonomie" in titres
    assert "Images enregistrées" in titres
    assert "test d&#x27;autonomie" in apercu["html"]
    assert "caméra" in apercu["html"]
    assert "Puissance" in apercu["html"]
    assert "Emplacement" in apercu["html"]
    assert apercu["erreurs"] == []


# 6. Contrat validé non modifiable ; avenant lié, nouveau numéro ;
#    passage validé -> signé en version.
def test_valide_non_modifiable_avenant_lie(docs):
    base = docs.creer_document(
        "contrat_maintenance", contrat(etat_contrat="valide"),
        formats={"word"})
    with pytest.raises(docs.Erreur, match="avenant"):
        docs.creer_document("contrat_maintenance",
                            {"_base": base["chemin_json"],
                             "visites_par_an": 2}, formats={"word"})
    avenant = docs.creer_document(
        "contrat_maintenance",
        {"_base": base["chemin_json"], "avenant_de": base["numero"],
         "visites_par_an": 2,
         "lignes": [{**ligne, "visites_par_an": 2}
                    for ligne in contrat()["lignes"]]},
        formats={"word"})
    assert avenant["numero"] != base["numero"]
    assert avenant["avenant_de"] == base["numero"]
    liste = docs.liste_documents()["documents"]
    ligne = next(x for x in liste if x["numero"] == avenant["numero"])
    assert ligne["avenant_de"] == base["numero"]
    ouvert = docs.document_ouvrir(avenant["chemin_json"])
    assert ouvert["avenant_de"] == base["numero"]
    signe = docs.creer_document(
        "contrat_maintenance",
        {"_base": base["chemin_json"], "etat_contrat": "signe"},
        formats={"word"})
    assert signe["numero"] == base["numero"] + "-V2"


# 7. Nom long, 30 équipements, 14 sites : Word/HTML sans coupure de
#    base (cantSplit, en-tête répété), planning paysage + Excel.
def test_gros_contrat_et_planning(docs):
    equipements = [{"nom": f"Équipement exemple {i}",
                    "type": "ordinateurs_imprimantes",
                    "serie": f"EX-{i:04d}", "site": f"Site {i % 14 + 1}",
                    "annee": "2024", "utilisateur": "Service"}
                   for i in range(1, 31)]
    d = contrat(
        client={"nom": "Société Exemple au Nom Volontairement Très Long "
                       "Pour Tester la Mise en Page"},
        equipements=equipements,
        sites=[{"nom": f"Site {i}"} for i in range(1, 15)],
        lignes=[{"designation": "Équipements (exemple)",
                 "type_equipement": "ordinateurs_imprimantes",
                 "visites_par_an": 4, "quantite": 30,
                 "prix_unitaire": 1000}])
    res = docs.creer_document("contrat_maintenance", d, formats={"word"})
    xml = texte_docx(res["chemin_word"])
    assert all(f"EX-{i:04d}" in xml for i in range(1, 31))
    assert "<w:cantSplit/>" in xml and "<w:tblHeader/>" in xml
    assert "PAGE" in zipfile.ZipFile(res["chemin_word"]).read(
        "word/footer1.xml").decode("utf-8")
    planning = {"client": {"nom": "Société Exemple"}, "annee": 2027,
                "visites_par_an": 3,
                "sites": [{"zone": "Zone", "nom": f"Site {i}",
                           "quantites": {"Ordin.": 2},
                           "mois": {"1": "4", "5": "3", "9": "6"}}
                          for i in range(1, 15)]}
    res = docs.creer_document("planning", planning,
                              formats={"word", "excel"})
    xml = texte_docx(res["chemin_word"])
    assert 'w:orient="landscape"' in xml
    assert all(f"Site {i}" in xml for i in range(1, 15))
    with zipfile.ZipFile(res["chemin_excel"]) as z:
        feuille = z.read("xl/worksheets/sheet1.xml").decode("utf-8")
    assert 'orientation="landscape"' in feuille
    apercu = docs.apercu_donnees("planning", planning)
    assert "A4 landscape" in apercu["html"]


def test_contrat_sans_compactage_force(docs, monkeypatch):
    appels = []

    def faux_pdf(page, sortie, *a, **k):
        appels.append(page)
        Path(sortie).write_bytes(
            b"%PDF /Type /Page /Type /Page")
    monkeypatch.setattr(docs, "generer_pdf_document", faux_pdf)
    monkeypatch.setattr(documents_word, "generer_pdf_document", faux_pdf)
    monkeypatch.setattr(documents_suivi, "generer_pdf_document", faux_pdf)
    docs.creer_document("contrat_maintenance", contrat(),
                        formats={"pdf"})
    assert len(appels) == 1          # jamais réduit pour une page
    appels.clear()
    docs.creer_document("devis_contrat",
                        copy.deepcopy(
                            docs.TYPES["devis_contrat"]["exemple"]),
                        formats={"pdf"})
    assert len(appels) > 1           # une page : compactages essayés


# 8. Relevé plus petit : choix_compteur remplace / remis_a_zero.
def test_releve_compteur_remplace(docs):
    base = {"client": {"nom": "Société Exemple"}, "date": "2027-01-31",
            "forfait_copies_mois": 100,
            "compteurs": [{"compteur": "Noir A4", "ancien": 5000,
                           "nouveau": 300}]}
    apercu = docs.apercu_donnees("releve", base)
    assert apercu["erreurs"]
    assert "choix_compteur" in apercu["erreurs"][0]["message"]
    assert apercu["erreurs"][0]["champ"] == "compteurs.0.choix_compteur"
    with pytest.raises(docs.Erreur, match="plus petit"):
        docs.creer_document("releve", copy.deepcopy(base), formats={"word"})
    for choix in ("remplace", "remis_a_zero"):
        d = copy.deepcopy(base)
        d["compteurs"][0]["choix_compteur"] = choix
        res = docs.creer_document("releve", d, formats={"word"})
        assert res["calcule"]["total_copies"] == 300
        assert res["calcule"]["depassement"] == 200
        assert res["erreurs"] == []


# 9. Devis et fiche d'avant : mêmes valeurs ; fiche sans les champs
#    facultatifs identique, avec eux affichés.
def test_devis_et_fiche_anciens_inchanges(docs):
    calcule = docs.calculer_devis(
        [{"designation": "A", "quantite": 3, "prix_unitaire": 333},
         {"designation": "B", "quantite": 1, "prix_unitaire": 10000,
          "remise_pct": 10}], 18)
    assert calcule["total_ht"] == 9999
    assert calcule["total_ttc"] == 11799
    fiche = copy.deepcopy(docs.TYPES["intervention"]["exemple"])
    html_sans = docs.apercu_donnees("intervention", fiche)["html"]
    assert "Prochaine visite" not in html_sans
    assert "CMT2027-001" not in html_sans
    html_avec = docs.apercu_donnees(
        "intervention", {**fiche, "prochaine_visite": "2027-03-15",
                         "contrat": "CMT2027-001"})["html"]
    assert "Prochaine visite" in html_avec
    assert "15 mars 2027" in html_avec
    assert "CMT2027-001" in html_avec


# Numérotation : préfixes réglables, compteurs séparés, jamais réutilisé,
# devis de contrat sur le compteur des devis, anciens réglages acceptés.
def test_numerotation_prefixes_et_compteurs(docs):
    anciens = docs.valider_reglages({"devis": {"prefixe": "DEV"}})
    assert anciens["contrat_maintenance"]["prefixe"] == "CMT"
    assert anciens["contrat_location"]["prefixe"] == "CLM"
    docs.reglages_ecrire({"reglages": {
        "contrat_maintenance": {"prefixe": "CTR"}}})
    r1 = docs.creer_document("contrat_maintenance", contrat(),
                             formats={"word"})
    assert r1["numero"] == "CTR2027-001"
    devis = docs.creer_document(
        "devis_contrat",
        {**copy.deepcopy(docs.TYPES["devis_contrat"]["exemple"]),
         "_formats": ["word", "excel"]})
    assert devis["numero"] == "DEV2027-001"
    assert devis["chemin_excel"]
    with pytest.raises(docs.Erreur, match="déjà pris"):
        docs.regler_prochain_numero("contrat_maintenance", 2027, 1)
    assert docs.prochain_numero("contrat_location", 2027, "CLM") == \
        "CLM2027-001"


def test_devis_contrat_total_visites(docs):
    calcule = docs.calculer_devis(
        [{"designation": "Ordinateurs", "visites_par_an": 3,
          "quantite": 10, "prix_unitaire": 3000}], 18)
    assert calcule["lignes"][0]["total_ht"] == 90000
    assert calcule["total_ttc"] == 106200


# Formulaire : genre choix + options, case, colonnes date/choix.
def test_formulaire_choix_case_colonnes(docs):
    formulaire = docs.formulaire_document("contrat_maintenance")
    champs = {c["cle"]: c for c in formulaire["champs"]}
    assert champs["pieces"]["genre"] == "choix"
    assert champs["pieces"]["options"][0] == {
        "valeur": "comprises", "libelle": "Comprises dans le prix"}
    assert champs["etat_contrat"]["genre"] == "choix"
    assert champs["types_equipements"]["genre"] == "choix"
    tableaux = {t["cle"]: t for t in formulaire["tableaux"]}
    colonnes = {c["cle"]: c
                for c in tableaux["equipements"]["colonnes"]}
    assert colonnes["type"]["genre"] == "choix"
    assert colonnes["type"]["options"]
    visites = {c["cle"]: c for c in tableaux["visites"]["colonnes"]}
    assert visites["date"]["genre"] == "date"
    location = docs.formulaire_document("contrat_location")
    champs_loc = {c["cle"]: c for c in location["champs"]}
    assert champs_loc["report_copies"]["genre"] == "case"
    releve = docs.formulaire_document("releve")
    compteurs = {c["cle"]: c for c in releve["tableaux"][0]["colonnes"]}
    assert compteurs["choix_compteur"]["genre"] == "choix"
    assert [o["valeur"] for o in compteurs["choix_compteur"]["options"]] \
        == ["remplace", "remis_a_zero"]


def test_modeles_articles_blocs_valides(docs):
    for type_doc in ("contrat_maintenance", "contrat_location"):
        blocs = docs.valider_blocs(docs.TYPES[type_doc]["blocs"])
        articles = [b for b in blocs if b["genre"] == "article"]
        annexes = [b for b in blocs if b["genre"] == "annexe"]
        assert len(articles) >= 20 and len(annexes) >= 3
        assert all(b["options"]["texte"] for b in articles)
        assert len({b["id"] for b in blocs}) == len(blocs)


# Relecture : textes et règles vus dans les exemples.
def _texte(html):
    import html as module_html
    return re.sub(r"\s+", " ", module_html.unescape(
        re.sub(r"<[^>]+>", " ", html)))


def test_echeances_aux_dates_de_l_article(docs):
    def plan(type_doc="contrat_maintenance", **plus):
        d = contrat(**plus)
        calcule = docs.calculer_devis(d["lignes"], 18)
        return calcule["total_ttc"], docs._plan_echeances(
            type_doc, d, calcule, datetime.date(2027, 1, 5))
    total, ech = plan()
    assert [e["date"] for e in ech] == ["2027-07-04", "2028-01-04"]
    assert sum(e["montant"] for e in ech) == total
    total, ech = plan(paiement="annuel", duree_mois=36)
    assert [e["montant"] for e in ech] == [total] * 3
    assert [e["date"] for e in ech] == ["2027-01-05", "2028-01-05",
                                        "2029-01-05"]
    assert plan(paiement="à la livraison")[1] == []


def test_textes_des_exemples(docs):
    texte = _texte(docs.apercu_donnees(
        "contrat_maintenance", contrat())["html"])
    assert "dans l'annexe 1" in texte and "planning de l'annexe 4" in texte
    assert "dans annexe" not in texte and "de annexe" not in texte
    assert "sauvegarde du Client ; • équipement qui n'est pas dans " \
           "l'annexe 1. Tarif" in texte
    assert "Deux fois par an" in texte
    location = _texte(docs.apercu_donnees("contrat_location", copy.deepcopy(
        docs.TYPES["contrat_location"]["exemple"]))["html"])
    assert "Relevé des compteurs" in location
    assert "antivirus" not in location and "logiciels métiers" not in location
    assert "3 échéances" in location


def test_sam_brouillon_seulement_et_articles_avec_carte(docs, monkeypatch):
    base = docs.creer_document("contrat_maintenance", contrat(),
                               formats={"word"})
    lu = docs.document_ouvrir(base["chemin_json"])["donnees"]
    monkeypatch.setattr(docs, "_preuve_appli", lambda: False)
    monkeypatch.setattr(documents_themes, "_preuve_appli", lambda: False)
    monkeypatch.setattr(documents_contrats_controles, "_preuve_appli", lambda: False)
    monkeypatch.setattr(documents_volet, "_preuve_appli", lambda: False)
    res = docs.creer_document(
        "contrat_maintenance", contrat(etat_contrat="signe"),
        formats={"word"})
    assert res["etat_contrat"] == "brouillon"
    articles = copy.deepcopy(lu["articles"])
    articles[0]["texte"] = "Texte changé."
    changement = {"_base": base["chemin_json"], "articles": articles}
    res = docs.creer_document("contrat_maintenance",
                              copy.deepcopy(changement), formats={"word"})
    assert "Texte changé." not in texte_docx(res["chemin_word"])
    (Path(docs.dossier_signature_cachet()) / "accord-articles").write_text("1")
    res = docs.creer_document("contrat_maintenance", changement,
                              formats={"word"})
    assert "Texte changé." in texte_docx(res["chemin_word"])


def test_avenant_signe_puis_nouvel_avenant(docs):
    def creer(**d):
        return docs.creer_document("contrat_maintenance", d,
                                   formats={"word"})
    base = creer(**contrat(etat_contrat="valide"))
    garde = json.loads(Path(base["chemin_json"]).read_text("utf-8"))
    assert "_articles_generes" not in garde["donnees"]      # texte figé
    a1 = creer(_base=base["chemin_json"], avenant_de=True)
    assert a1["avenant_de"] == base["numero"]
    assert a1["etat_contrat"] == "brouillon"
    assert not json.loads(Path(a1["chemin_json"]).read_text(
        "utf-8")).get("remplace")
    v = creer(_base=a1["chemin_json"], etat_contrat="valide")
    s = creer(_base=v["chemin_json"], etat_contrat="signe")
    assert s["numero"] == a1["numero"] + "-V3"
    a2 = creer(_base=s["chemin_json"], avenant_de=True)
    assert a2["avenant_de"] == s["numero"]


def test_ferie_note_dans_l_agenda(docs, monkeypatch):
    import agenda
    monkeypatch.setattr(agenda, "_magasin_brut", lambda dossier: ([
        {"titre": "Jour férié", "debut": "2026-05-01",
         "repetition": {"frequence": "annee"}}], []))
    avert = docs._avertissements_visites([datetime.date(2028, 5, 1)], [])
    assert len(avert) == 1 and "férié" in avert[0]["message"]


def test_planning_saisi_a_l_ecran(docs):
    d = {"client": {"nom": "Société Exemple"}, "annee": 2027,
         "visites_par_an": 2, "sites": [
             {"site": "Agence A", "quantites": "Ordin. 7, Impr. 6",
              "mois_1": "4", "mois_6": "7"}]}
    apercu = docs.apercu_donnees("planning", d)
    assert apercu["erreurs"] == []
    assert apercu["calcule"]["quantites"] == {"Ordin.": 7, "Impr.": 6}
