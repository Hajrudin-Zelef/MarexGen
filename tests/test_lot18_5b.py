"""Lot 18-5 B : suivi des contrats (brief, tests 1-9)."""

import copy
import datetime
import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import agenda as ag  # noqa: E402
import bridge_securite  # noqa: E402
import contrats_suivi as cs  # noqa: E402
import documents as doc  # noqa: E402
import documents_contrats_controles  # noqa: E402
import documents_suivi  # noqa: E402
import documents_themes  # noqa: E402
import documents_volet  # noqa: E402
import documents_word  # noqa: E402

MAINTENANT = datetime.datetime(2027, 1, 1, 9, 0).astimezone()


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path / "app"))
    monkeypatch.delenv("MAREXGEN_DATA", raising=False)
    monkeypatch.setattr(doc, "_preuve_appli", lambda: True)
    monkeypatch.setattr(documents_themes, "_preuve_appli", lambda: True)
    monkeypatch.setattr(documents_contrats_controles, "_preuve_appli", lambda: True)
    monkeypatch.setattr(documents_volet, "_preuve_appli", lambda: True)
    monkeypatch.setattr(
        doc, "generer_pdf_document",
        lambda page, sortie, *a, **k: open(sortie, "wb").write(b"%PDF-1.4"))
    monkeypatch.setattr(
        documents_word, "generer_pdf_document",
        lambda page, sortie, *a, **k: open(sortie, "wb").write(b"%PDF-1.4"))
    monkeypatch.setattr(
        documents_suivi, "generer_pdf_document",
        lambda page, sortie, *a, **k: open(sortie, "wb").write(b"%PDF-1.4"))
    doc.assurer_dossiers(2027)
    return tmp_path / "app"


def contrat_signe(**plus):
    donnees = copy.deepcopy(doc.TYPES["contrat_maintenance"]["exemple"])
    donnees.update({"etat_contrat": "signe", "debut": "2027-01-05",
                    "date": "2027-01-05"})
    donnees.update(plus)
    if "visites_par_an" in plus:
        for ligne in donnees["lignes"]:
            ligne["visites_par_an"] = plus["visites_par_an"]
    return doc.creer_document("contrat_maintenance", donnees,
                              formats={"word"})


def _installer_commun(tmp_path):
    commun = json.loads((RACINE / "tests" / "lot18_5b_commun.json")
                        .read_text(encoding="utf-8"))
    (tmp_path / "agenda").mkdir(parents=True, exist_ok=True)
    (tmp_path / "agenda" / "agenda.json").write_text(json.dumps(
        {"version": 1, "elements": commun["elements"]}), encoding="utf-8")
    for document in commun["documents"]:
        chemin = tmp_path / document["chemin"]
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text(json.dumps(document["contenu"]),
                          encoding="utf-8")
    suivi = tmp_path / "documents" / "suivi-contrats.json"
    suivi.parent.mkdir(parents=True, exist_ok=True)
    suivi.write_text(json.dumps(commun["suivi_contrats"]),
                     encoding="utf-8")
    return commun


def test_1_commun_python_go_memes_dates(tmp_path):
    """Mêmes données que win/lot18_5b_test.go, mêmes dates/alertes.
    Planning devant le contrat, période, mois à programmer, avenant
    brouillon sans effet, résilié et terminé sans alerte."""
    commun = _installer_commun(tmp_path)
    auto = [a for a in ag.echeances_auto(str(tmp_path), MAINTENANT)
            if a["source"].startswith("contrat-")]
    obtenu = sorted(
        ({"source": a["source"], "titre": a["titre"],
          "debut": a["debut"], "en_retard": a["en_retard"],
          "jours": [r["jours"] for r in a["rappels"]]} for a in auto),
        key=lambda a: (a["debut"], a["source"], a["titre"]))
    attendu = sorted(commun["attendu"],
                     key=lambda a: (a["debut"], a["source"], a["titre"]))
    assert obtenu == attendu


def test_2_avenant_signe_remplace_brouillon_rien(app):
    base = contrat_signe()
    liste = cs.lister_contrats(str(app))["contrats"]
    assert len(liste) == 1
    echeances_avant = [e["date"] for e in liste[0]["echeances"]]
    # Avenant en brouillon avec d'autres dates : rien ne change.
    donnees = copy.deepcopy(doc.TYPES["contrat_maintenance"]["exemple"])
    donnees.update({"etat_contrat": "brouillon", "debut": "2027-06-01",
                    "date": "2027-06-01", "paiement": "annuel"})
    avenant = doc.creer_document(
        "contrat_maintenance",
        {**donnees, "_base": base["chemin_json"], "avenant_de": True},
        formats={"word"})
    liste = cs.lister_contrats(str(app))["contrats"]
    assert len(liste) == 1
    assert [e["date"] for e in liste[0]["echeances"]] == echeances_avant
    assert liste[0]["avenants"][0]["etat_libelle"] == "Brouillon"
    # Le même avenant signé remplace les dates, sans doublon.
    doc.creer_document(
        "contrat_maintenance",
        {**donnees, "etat_contrat": "signe",
         "_base": avenant["chemin_json"]},
        formats={"word"})
    liste = cs.lister_contrats(str(app))["contrats"]
    assert len(liste) == 1
    assert liste[0]["debut"] == "2027-06-01"
    dates = [e["date"] for e in liste[0]["echeances"]]
    assert len(dates) == len(set(dates))


def test_3_renouvellement_29_fevrier_et_duree_max(app, monkeypatch):
    base = contrat_signe(debut="2028-02-29", date="2028-02-29",
                         duree_mois=12, duree_max_mois=24)
    apres = datetime.datetime(2029, 3, 1, 9, 0).astimezone()
    contrat = cs.lister_contrats(str(app), apres)["contrats"][0]
    assert contrat["etat_libelle"] == "Renouvelé ou terminé ?"
    assert contrat["fin"] == "2029-02-27"
    cs.action_contrat({"action": "renouveler",
                       "contrat_id": base["numero"]}, str(app), apres)
    contrat = cs.lister_contrats(str(app), apres)["contrats"][0]
    assert contrat["fin"] == "2030-02-27"      # 24 mois, jamais plus
    assert any(e["date"] >= "2029-02-28" for e in contrat["echeances"])
    # Durée maximale atteinte : Terminé, sans question, sans alerte.
    plus_tard = datetime.datetime(2030, 3, 2, 9, 0).astimezone()
    contrat = cs.lister_contrats(str(app), plus_tard)["contrats"][0]
    assert contrat["etat_libelle"] == "Terminé"
    assert not contrat["question_renouvellement"]
    assert cs.dates_agenda(str(app), plus_tard,
                           ag.lire_reglages_alertes(str(app))) == []


def test_4_visite_agenda_deplacee_annulee_une_alerte(app):
    base = contrat_signe(
        visites=[{"id": "v1", "date": "2027-01-20", "site": "Agence A"}],
        visites_par_an=1)
    reglages = ag.lire_reglages_alertes(str(app))
    dates = cs.dates_agenda(str(app), MAINTENANT, reglages, elements=[])
    visites = [d for d in dates if d["source"] == "contrat-visite"]
    assert len(visites) == 1
    assert [r["jours"] for r in visites[0]["rappels"]] == [7, 1]
    rdv = {"id": "rdv1", "genre": "rendez-vous", "titre": "Visite",
           "debut": "2027-01-22T10:00:00+01:00", "statut": "a_faire",
           "type_rdv": "visite", "contrat_id": base["numero"],
           "visite_id": "v1", "exceptions": {}}
    dates = cs.dates_agenda(str(app), MAINTENANT, reglages, elements=[rdv])
    assert not [d for d in dates if d["source"] == "contrat-visite"]
    contrat = cs.lister_contrats(str(app), MAINTENANT, [rdv])["contrats"][0]
    assert contrat["visites"][0]["rdv_date"] == "2027-01-22"
    rdv["statut"] = "annule"
    dates = cs.dates_agenda(str(app), MAINTENANT, reglages, elements=[rdv])
    assert len([d for d in dates if d["source"] == "contrat-visite"]) == 1


def test_6_fiche_liee_faite_supprimee_a_faire(app):
    base = contrat_signe(
        debut="2026-01-05", date="2026-01-05",
        visites=[{"id": "v1", "date": "2026-12-20", "site": "Agence A"}],
        visites_par_an=1)
    rep = cs.preparer_fiche({"contrat_id": base["numero"],
                             "visite_id": "v1"}, str(app))
    brouillon = rep["brouillon"]
    donnees = brouillon["donnees"]
    assert donnees["contrat"] == base["numero"]
    assert donnees["travaux"] and not any(
        t["fait"] for t in donnees["travaux"])
    assert donnees["probleme"] == ""
    # Brouillon commencé : rouvert, pas doublé.
    rep2 = cs.preparer_fiche({"contrat_id": base["numero"],
                              "visite_id": "v1"}, str(app))
    assert rep2["brouillon_id"] == brouillon["id"]
    fiche = doc.creer_document("intervention",
        {**donnees, "probleme": "Visite de contrôle"}, formats={"word"})
    contrat = cs.lister_contrats(str(app))["contrats"][0]
    visite = next(v for v in contrat["visites"] if v["id"] == "v1")
    assert visite["etat"] == "faite" and visite["fiche"]
    os.unlink(fiche["chemin_json"])
    cs._cache.clear()
    contrat = cs.lister_contrats(str(app))["contrats"][0]
    visite = next(v for v in contrat["visites"] if v["id"] == "v1")
    assert visite["etat"] == "a_faire"


def _location_signee(report):
    donnees = copy.deepcopy(doc.TYPES["contrat_location"]["exemple"])
    donnees.update({"etat_contrat": "signe", "debut": "2027-01-01",
                    "date": "2027-01-01", "forfait_copies_mois": 100,
                    "report_copies": report,
                    "prix_copies": [
                        {"format": "A4, par feuille", "noir": 10,
                         "couleur": 20},
                        {"format": "A3, par feuille", "noir": 30,
                         "couleur": 40}]})
    return doc.creer_document("contrat_location", donnees,
                              formats={"word"})


def _releve(numero, jour, compteurs):
    return doc.creer_document("releve", {
        "client": {"nom": "Société Exemple"}, "date": jour,
        "contrat": numero, "forfait_copies_mois": 100,
        "compteurs": compteurs}, formats={"word"})


def test_7_depassement_report_repartition_un_seul_devis(app):
    base = _location_signee(report=True)
    # Janvier : 60 copies, report 40. Février : 150, droit 140,
    # dépassement 10 réparti noir/couleur.
    _releve(base["numero"], "2027-01-31",
            [{"compteur": "Noir A4", "ancien": 0, "nouveau": 60}])
    _releve(base["numero"], "2027-02-28",
            [{"compteur": "Noir A4", "ancien": 60, "nouveau": 160},
             {"compteur": "Couleur A4", "ancien": 0, "nouveau": 50}])
    contrat = cs.lister_contrats(str(app))["contrats"][0]
    releve = contrat["releves"][-1]
    assert releve["report_avant"] == 40
    assert releve["depassement"] == 10
    with pytest.raises(doc.Erreur, match="exactement 10"):
        cs.devis_depassement(
            {"contrat_id": base["numero"], "releve_id": releve["id"],
             "repartition": {"noir_a4": 9, "couleur_a4": 0}}, str(app))
    rep = cs.devis_depassement(
        {"contrat_id": base["numero"], "releve_id": releve["id"],
         "repartition": {"noir_a4": 6, "couleur_a4": 4}}, str(app))
    lignes = rep["brouillon"]["donnees"]["lignes"]
    assert [(l["quantite"], l["prix_unitaire"]) for l in lignes] == \
        [(4, 20), (6, 10)]
    rep2 = cs.devis_depassement(
        {"contrat_id": base["numero"], "releve_id": releve["id"],
         "repartition": {"noir_a4": 6, "couleur_a4": 4}}, str(app))
    assert rep2["existe"] and rep2["brouillon_id"] == rep["brouillon"]["id"]
    # Sans report : les copies non utilisées sont perdues.
    base2 = _location_signee(report=False)
    _releve(base2["numero"], "2027-01-31",
            [{"compteur": "Noir A4", "ancien": 0, "nouveau": 60}])
    _releve(base2["numero"], "2027-02-28",
            [{"compteur": "Noir A4", "ancien": 60, "nouveau": 210}])
    contrat2 = next(c for c in cs.lister_contrats(str(app))["contrats"]
                    if c["id"] == base2["numero"])
    assert contrat2["releves"][-1]["depassement"] == 50


def test_8_contrat_signe_identique_octet_pour_octet(app):
    base = contrat_signe(
        debut="2025-01-05", date="2025-01-05", duree_mois=12,
        duree_max_mois=36,
        visites=[{"id": "v1", "date": "2025-06-01", "site": "Agence A"}],
        visites_par_an=1)
    chemin = Path(base["chemin_json"])
    avant = hashlib.sha256(chemin.read_bytes()).hexdigest()
    contrat = cs.lister_contrats(str(app))["contrats"][0]
    cs.action_contrat({"action": "payee", "contrat_id": base["numero"],
                       "echeance_id": contrat["echeances"][0]["id"],
                       "date": "2027-01-02"}, str(app))
    cs.action_contrat({"action": "visite-faite",
                       "contrat_id": base["numero"], "visite_id": "v1"},
                      str(app))
    cs.action_contrat({"action": "renouveler",
                       "contrat_id": base["numero"]}, str(app))
    cs.action_contrat({"action": "resilier",
                       "contrat_id": base["numero"],
                       "date": "2027-01-03"}, str(app))
    assert hashlib.sha256(chemin.read_bytes()).hexdigest() == avant
    contrat = cs.lister_contrats(str(app))["contrats"][0]
    assert contrat["etat_libelle"] == "Résilié"
    assert contrat["echeances"][0]["payee_le"] == "2027-01-02"
    # Annulable.
    cs.action_contrat({"action": "payee-annuler",
                       "contrat_id": base["numero"],
                       "echeance_id": contrat["echeances"][0]["id"]},
                      str(app))
    contrat = cs.lister_contrats(str(app))["contrats"][0]
    assert contrat["echeances"][0]["payee_le"] == ""


def test_9_sam_refuse_marque_paye(app, monkeypatch, capsys):
    base = contrat_signe()
    monkeypatch.setattr(doc, "_preuve_appli", lambda: False)
    monkeypatch.setattr(documents_themes, "_preuve_appli", lambda: False)
    monkeypatch.setattr(documents_contrats_controles, "_preuve_appli", lambda: False)
    monkeypatch.setattr(documents_volet, "_preuve_appli", lambda: False)
    assert bridge_securite.code_touche_fichier_protege(
        "documents.py contrats-action payee")
    assert bridge_securite.code_touche_fichier_protege(
        "open('suivi-contrats.json','w')")
    entree = json.dumps({"action": "payee", "contrat_id": base["numero"],
                         "echeance_id": "x"})
    monkeypatch.setattr(sys, "stdin", type("E", (), {
        "read": lambda self, *a: entree})())
    assert doc.main(["contrats-action"]) == 1
    sortie = json.loads(capsys.readouterr().out)
    assert "réservé" in sortie["erreur"]
    # La lecture, elle, marche pour SAM.
    lecture = cs.lecture_sam(dossier=str(app))
    assert lecture["contrats"][0]["numero"] == base["numero"]


def test_suivi_illisible_efface_rien_agenda_continue(app):
    contrat_signe()
    chemin = Path(cs.chemin_suivi(str(app)))
    chemin.write_text("{abîmé", encoding="utf-8")
    liste = cs.lister_contrats(str(app))
    assert liste["suivi_illisible"] and liste["contrats"]
    assert chemin.read_text(encoding="utf-8") == "{abîmé"
    dates = ag.echeances_auto(str(app), MAINTENANT)
    assert isinstance(dates, list)
    with pytest.raises(doc.Erreur, match="illisible"):
        cs.action_contrat({"action": "resilier",
                           "contrat_id": liste["contrats"][0]["id"]},
                          str(app))
    assert chemin.read_text(encoding="utf-8") == "{abîmé"


def test_echeance_en_retard_reste_sans_sonner(app):
    contrat_signe(paiement="annuel")
    plus_tard = datetime.datetime(2027, 3, 1, 9, 0).astimezone()
    contrat = cs.lister_contrats(str(app), plus_tard)["contrats"][0]
    assert contrat["echeances_en_retard"] >= 1
    assert contrat["reste_a_payer"] == contrat["montant_ttc"]
    dates = cs.dates_agenda(str(app), plus_tard,
                            ag.lire_reglages_alertes(str(app)))
    retards = [d for d in dates if d["source"] == "contrat-echeance"
               and d["en_retard"]]
    assert retards and all(d["rappels"] == [] for d in retards)


# Relecture : règles vues en vérifiant le lot.
def _un(app, maintenant=None):
    return cs.lister_contrats(str(app), maintenant)["contrats"][0]


def test_contrat_signe_en_v2_garde_planning_et_avenant(app):
    v1 = contrat_signe(etat_contrat="valide")
    planning = {"client": {"nom": "Société Exemple"}, "annee": 2027,
                "contrat": v1["numero"], "visites_par_an": 4,
                "sites": [{"site": "Agence A", "mois_3": "9"}]}
    doc.creer_document("planning", planning, formats={"word"})
    v2 = doc.creer_document("contrat_maintenance", {
        "_base": v1["chemin_json"], "etat_contrat": "signe"},
        formats={"word"})
    assert v2["numero"].endswith("-V2")
    contrat = _un(app)
    assert contrat["id"] == v1["numero"]
    assert [v["date"] for v in contrat["visites"]
            if v["date"] < "2028"] == ["2027-03-09"]


def test_visites_sans_date_a_programmer_jamais_fiche_due(app):
    contrat_signe(visites=[])
    contrat = _un(app)
    assert contrat["visites"] and all(
        v["a_programmer"] for v in contrat["visites"])
    avril = datetime.datetime(2027, 4, 20, 9, 0).astimezone()
    dates = [d for d in cs.dates_agenda(
        str(app), avril, ag.lire_reglages_alertes(str(app)))
        if d["source"].startswith(("contrat-visite", "contrat-fiche"))]
    assert dates and all(d["source"] == "contrat-visite"
                         and not d["rappels"] for d in dates)


def test_avenant_plus_tard_garde_ce_qui_etait_du_et_les_paiements(app):
    base = contrat_signe(paiement="trimestriel")
    avant = _un(app)["echeances"]
    cs.action_contrat({"action": "payee", "contrat_id": base["numero"],
                       "echeance_id": avant[0]["id"]}, str(app))
    avenant = doc.creer_document("contrat_maintenance", {
        "_base": base["chemin_json"], "avenant_de": True,
        "debut": "2027-07-05", "date": "2027-07-05"}, formats={"word"})
    for etat in ("valide", "signe"):
        avenant = doc.creer_document("contrat_maintenance", {
            "_base": avenant["chemin_json"], "etat_contrat": etat},
            formats={"word"})
    apres = _un(app)["echeances"]
    assert [e["date"] for e in apres[:2]] == ["2027-04-04", "2027-07-04"]
    assert [bool(e["payee_le"]) for e in apres] == [True] + [False] * 5
    assert len({e["id"] for e in apres}) == len(apres) == 6


def test_renouvele_pas_de_visite_en_double(app):
    base = contrat_signe(
        debut="2025-01-05", date="2025-01-05", duree_mois=24,
        duree_max_mois=60, visites_par_an=1, visites=[
            {"id": "a", "date": "2025-06-01", "site": "Agence A"},
            {"id": "b", "date": "2026-06-01", "site": "Agence A"}])
    apres = datetime.datetime(2027, 1, 10, 9, 0).astimezone()
    cs.action_contrat({"action": "renouveler",
                       "contrat_id": base["numero"]}, str(app), apres)
    visites = _un(app, apres)["visites"]
    assert [v["date"] for v in visites] == [
        "2025-06-01", "2026-06-01", "2027-06-01"]
    assert visites[-1]["a_programmer"]


def test_fiche_faite_a_la_main_regle_la_visite(app):
    base = contrat_signe(visites=[
        {"id": "v1", "date": "2027-01-20", "site": "Agence A"}],
        visites_par_an=1)
    fiche = copy.deepcopy(doc.TYPES["intervention"]["exemple"])
    fiche.update({"date": "2027-01-21", "site": "Agence A",
                  "contrat": base["numero"]})
    doc.creer_document("intervention", fiche, formats={"word"})
    assert _un(app)["visites"][0]["etat"] == "faite"


def test_un_seul_devis_et_compteur_flou_demande(app):
    base = _location_signee(report=False)
    _releve(base["numero"], "2027-01-31",
            [{"compteur": "Total", "ancien": 0, "nouveau": 130}])
    releve = _un(app)["releves"][0]
    assert releve["formats"] == list(cs.FORMATS_COPIES)
    demande = {"contrat_id": base["numero"], "releve_id": releve["id"]}
    with pytest.raises(doc.Erreur, match="exactement 30"):
        cs.devis_depassement(demande, str(app))
    rep = cs.devis_depassement(
        {**demande, "repartition": {"noir_a4": 30}}, str(app))
    devis = doc.creer_document("devis", rep["brouillon"]["donnees"],
                               formats={"word"})
    for f in (app / "documents" / "brouillons").glob("*.json"):
        f.unlink()                      # l'écran le retire après création
    assert _un(app)["releves"][0]["devis"] == devis["numero"]
    with pytest.raises(doc.Erreur, match="existe déjà"):
        cs.devis_depassement(
            {**demande, "repartition": {"noir_a4": 30}}, str(app))


def test_sam_ne_marque_rien_meme_en_important_le_module(app, monkeypatch):
    base = contrat_signe()
    monkeypatch.setattr(doc, "_preuve_appli", lambda: False)
    monkeypatch.setattr(documents_themes, "_preuve_appli", lambda: False)
    monkeypatch.setattr(documents_contrats_controles, "_preuve_appli", lambda: False)
    monkeypatch.setattr(documents_volet, "_preuve_appli", lambda: False)
    with pytest.raises(doc.Erreur, match="réservé"):
        cs.action_contrat({"action": "resilier",
                           "contrat_id": base["numero"]}, str(app))
