"""Lot 18-4 B : rythmes, documents à faire, rapport, bilan (brief 1-6)."""

import json
import os
import sys
from datetime import datetime

import pytest

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "src"))

import agenda as ag  # noqa: E402
import documents as doc  # noqa: E402
from agenda import Agenda, DateFloue  # noqa: E402

# Lundi 4 janvier 2027, 8 h.
MAINTENANT = datetime(2027, 1, 4, 8, 0).astimezone()


def _installer_commun(tmp_path):
    commun = json.loads(open(os.path.join(
        RACINE, "tests", "lot18_4b_commun.json"), encoding="utf-8").read())
    dossier_agenda = tmp_path / "agenda"
    dossier_agenda.mkdir(parents=True, exist_ok=True)
    (dossier_agenda / "agenda.json").write_text(json.dumps(
        {"version": 1, "elements": commun["elements"]}), encoding="utf-8")
    for document in commun["documents"]:
        chemin = tmp_path / document["chemin"]
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text(json.dumps(document["contenu"]),
                          encoding="utf-8")
    suivi = tmp_path / "suivi"
    suivi.mkdir(exist_ok=True)
    (suivi / "suivi.json").write_text(json.dumps(commun["suivi"]),
                                      encoding="utf-8")
    return commun


def test_commun_python_go_memes_donnees_meme_resultat(tmp_path):
    """Mêmes données que win/lot18_4b_test.go, même résultat."""
    commun = _installer_commun(tmp_path)
    auto = [a for a in ag.echeances_auto(str(tmp_path), MAINTENANT)
            if a["source"] in ("document", "rapport-semaine")]
    obtenu = sorted(
        ({"id": a["id"], "titre": a["titre"], "debut": a["debut"],
          "en_retard": a["en_retard"]} for a in auto),
        key=lambda a: a["id"])
    attendu = sorted(commun["attendu_auto"], key=lambda a: a["id"])
    assert obtenu == attendu
    occurrences = Agenda(str(tmp_path)).lister(
        "2026-12-20", "2027-02-01", MAINTENANT)
    assert [o["debut"][:10] for o in occurrences if o["id"] == "e3"] == \
        commun["attendu_occurrences"]["e3"]


def test_une_semaine_sur_deux_passage_annee_et_deplace(tmp_path):
    agenda = Agenda(str(tmp_path))
    element = agenda.ecrire({
        "genre": "rendez-vous", "titre": "Contrôle",
        "debut": "2026-12-26T09:00:00+01:00",
        "repetition": {"frequence": "semaine", "fin": "", "intervalle": 2}})
    jours = [o["debut"][:10] for o in agenda.lister(
        "2026-12-01", "2027-02-15", MAINTENANT)]
    assert jours == ["2026-12-26", "2027-01-09", "2027-01-23",
                     "2027-02-06"]
    # Une occurrence déplacée : les autres gardent la bonne semaine.
    agenda.ecrire({"id": element["id"],
                   "debut": "2027-01-11T09:00:00+01:00"},
                  occurrence="2027-01-09", portee="un")
    jours = [o["debut"][:10] for o in agenda.lister(
        "2026-12-01", "2027-02-15", MAINTENANT)]
    assert jours == ["2026-12-26", "2027-01-11", "2027-01-23",
                     "2027-02-06"]
    # Ancienne répétition sans intervalle : chaque semaine, inchangée.
    agenda.ecrire({"genre": "rendez-vous", "titre": "Ancien",
                   "debut": "2027-01-05",
                   "repetition": {"frequence": "semaine", "fin": ""}})
    jours = [o["debut"][:10] for o in agenda.lister(
        "2027-01-01", "2027-01-31", MAINTENANT) if o["titre"] == "Ancien"]
    assert jours == ["2027-01-05", "2027-01-12", "2027-01-19",
                     "2027-01-26"]


def test_sam_rythmes_et_samedi_a_demander(tmp_path):
    proposition = ag.proposer(str(tmp_path), {
        "action": "ajouter", "quand_texte": "chaque mardi à 10 h",
        "element": {"genre": "rendez-vous", "titre": "Point",
                    "type_rdv": "visite", "rapport_demande": True,
                    "client": "Client exemple"}}, maintenant=MAINTENANT)
    carte = ag.lire_proposition(str(tmp_path), proposition["numero"])
    assert carte["rythme"] == "chaque mardi"
    assert carte["prochaines_dates"] == [
        "mardi 5 janvier 2027 à 10 h", "mardi 12 janvier 2027 à 10 h",
        "mardi 19 janvier 2027 à 10 h"]
    assert carte["element"]["type_rdv"] == "visite"
    assert carte["element"]["rapport_demande"] is True
    assert "Visite, rapport demandé" in carte["resume"]
    with pytest.raises(DateFloue, match="quel samedi commencer"):
        ag.proposer(str(tmp_path), {
            "action": "ajouter", "quand_texte": "un samedi sur deux",
            "element": {"titre": "Contrôle"}}, maintenant=MAINTENANT)
    proposition = ag.proposer(str(tmp_path), {
        "action": "ajouter",
        "quand_texte": "un samedi sur deux à partir du 9 janvier",
        "element": {"titre": "Contrôle"}}, maintenant=MAINTENANT)
    carte = ag.lire_proposition(str(tmp_path), proposition["numero"])
    assert carte["rythme"] == "un samedi sur deux"
    assert carte["element"]["journee_entiere"] is True
    assert carte["prochaines_dates"][0] == "samedi 9 janvier 2027"


def _intervention(agenda, jour, client="Client exemple", **kw):
    return agenda.ecrire({
        "genre": "rendez-vous", "titre": "Dépannage",
        "debut": f"{jour}T10:00:00+01:00", "duree_minutes": 60,
        "client": client, "lieu": "Agence", "type_rdv": "intervention",
        **kw})


def _fiche(tmp_path, jour, client="Client exemple", nom="fiche.json",
           agenda_lien=None):
    dossier = tmp_path / "documents" / "interventions" / jour[:4]
    dossier.mkdir(parents=True, exist_ok=True)
    contenu = {"type": "intervention", "exemple": False,
               "donnees": {"date": jour, "client": {"nom": client},
                           "objet": "Dépannage"}}
    if agenda_lien:
        contenu["agenda"] = agenda_lien
    (dossier / nom).write_text(json.dumps(contenu), encoding="utf-8")


def test_document_a_faire_puis_regle_pas_besoin(tmp_path):
    agenda = Agenda(str(tmp_path))
    _intervention(agenda, "2027-01-02")          # samedi passé
    auto = [a for a in ag.echeances_auto(str(tmp_path), MAINTENANT)
            if a["source"] == "document"]
    assert [a["titre"] for a in auto] == ["Fiche d'intervention à faire"]
    assert auto[0]["en_retard"] is True          # en retard le lendemain
    assert auto[0]["journee_entiere"] is True
    assert all("minutes" not in r for r in auto[0]["rappels"])
    # La fiche créée règle l'échéance (même client, sous 7 jours).
    _fiche(tmp_path, "2027-01-03")
    assert [a for a in ag.echeances_auto(str(tmp_path), MAINTENANT)
            if a["source"] == "document"] == []
    # Pas besoin : l'échéance ne revient plus.
    element = _intervention(agenda, "2027-01-03", client="Autre client")
    agenda.pas_besoin(element["id"], "2027-01-03", "fiche")
    assert [a for a in ag.echeances_auto(str(tmp_path), MAINTENANT)
            if a["source"] == "document"] == []
    # Annulé : rien.
    annule = _intervention(agenda, "2027-01-03", client="Troisième")
    agenda.ecrire({"id": annule["id"], "statut": "annule"})
    assert [a for a in ag.echeances_auto(str(tmp_path), MAINTENANT)
            if a["source"] == "document"] == []


def test_deux_interventions_meme_jour_une_fiche(tmp_path):
    agenda = Agenda(str(tmp_path))
    _intervention(agenda, "2027-01-02")
    _intervention(agenda, "2027-01-02")
    _fiche(tmp_path, "2027-01-02")
    auto = [a for a in ag.echeances_auto(str(tmp_path), MAINTENANT)
            if a["source"] == "document"]
    assert len(auto) == 1        # une fiche ne règle qu'un rendez-vous


def test_rapport_demande_jour_meme(tmp_path):
    agenda = Agenda(str(tmp_path))
    agenda.ecrire({
        "genre": "rendez-vous", "titre": "Visite chantier",
        "debut": "2027-01-03T10:00:00+01:00", "client": "Client exemple",
        "type_rdv": "visite", "rapport_demande": True})
    titres = sorted(a["titre"] for a in ag.echeances_auto(
        str(tmp_path), MAINTENANT) if a["source"] == "document")
    assert titres == ["Rapport de visite à faire"]   # il EST le rapport
    e = _intervention(agenda, "2027-01-03", rapport_demande=True)
    titres = sorted(a["titre"] for a in ag.echeances_auto(
        str(tmp_path), MAINTENANT) if a.get("rdv_id") == e["id"])
    assert titres == ["Fiche d'intervention à faire",
                      "Rapport d'intervention à faire"]


def test_rapport_demande_titre_et_versions(donnees):
    base = {"client": {"nom": "Client exemple"}, "date": "2027-01-05",
            "nature": "intervention", "_agenda_element_id": "e1",
            "_agenda_occurrence": "2027-01-05"}
    assert "Rapport d'intervention" in doc.html.unescape(
        doc.apercu_donnees("visite", dict(base))["html"])
    v1 = doc.creer_document("visite", dict(base), formats=("word",))
    v2 = doc.creer_document("visite", {
        "_base": v1["chemin_json"], "conclusion": "Fini"}, formats=("word",))
    docs = ag.documents_crees(str(donnees))
    assert [d["chemin"] for d in docs] == [v2["chemin_json"]]
    assert docs[0]["agenda"]["element_id"] == "e1"
    assert docs[0]["donnees"]["nature"] == "intervention"


def test_rapport_semaine_vendredi_ou_samedi(tmp_path):
    agenda = Agenda(str(tmp_path))
    _intervention(agenda, "2027-01-05")          # mardi, semaine en cours
    auto = [a for a in ag.echeances_auto(str(tmp_path), MAINTENANT)
            if a["source"] == "rapport-semaine"]
    assert [(a["debut"], a["semaine_debut"]) for a in auto] == \
        [("2027-01-08", "2027-01-04")]           # vendredi
    _intervention(agenda, "2027-01-09")          # samedi travaillé
    auto = [a for a in ag.echeances_auto(str(tmp_path), MAINTENANT)
            if a["source"] == "rapport-semaine"]
    assert [a["debut"] for a in auto] == ["2027-01-09"]   # samedi
    # Rapport créé : l'échéance disparaît.
    dossier = tmp_path / "documents" / "rapports" / "2027"
    dossier.mkdir(parents=True)
    (dossier / "rapport.json").write_text(json.dumps({
        "type": "rapport", "exemple": False,
        "donnees": {"semaine_debut": "2027-01-04", "lignes": []}}),
        encoding="utf-8")
    assert [a for a in ag.echeances_auto(str(tmp_path), MAINTENANT)
            if a["source"] == "rapport-semaine"] == []


@pytest.fixture()
def donnees(tmp_path, monkeypatch):
    monkeypatch.setenv("MAREXGEN_APP", str(tmp_path))
    monkeypatch.delenv("MAREXGEN_DATA", raising=False)
    return tmp_path


def test_rapport_preparer_sans_doublon_personnel_absent(donnees):
    agenda = Agenda(str(donnees))
    element = _intervention(agenda, "2027-01-05")
    agenda.ecrire({"genre": "rendez-vous", "titre": "Personnel",
                   "debut": "2027-01-06T18:00:00+01:00"})
    _fiche(donnees, "2027-01-05", agenda_lien={
        "element_id": element["id"], "occurrence": "2027-01-05"})
    resultat = doc.rapport_preparer({"semaine_debut": "2027-01-04"})
    assert resultat["vide"] is False
    assert len(resultat["lignes"]) == 1          # intervention + fiche
    assert "Fiche d'intervention" in resultat["lignes"][0]["source"]
    assert all("Personnel" not in l["travail"]
               for l in resultat["lignes"])
    # Deuxième préparation : rien ajouté, texte à la main gardé.
    brouillon = resultat["brouillon"]
    donnees_brouillon = brouillon["donnees"]
    donnees_brouillon["lignes"][0]["travail"] = "Texte écrit à la main"
    doc.brouillon_ecrire({"id": brouillon["id"], "type": "rapport",
                          "donnees": donnees_brouillon,
                          "version_connue": brouillon["version"]})
    resultat2 = doc.rapport_preparer({"semaine_debut": "2027-01-04"})
    assert resultat2["ajoutees"] == 0
    assert resultat2["brouillon"]["donnees"]["lignes"][0]["travail"] == \
        "Texte écrit à la main"
    # Source absente du document imprimé.
    apercu = doc.apercu_donnees(
        "rapport", resultat2["brouillon"]["donnees"])
    assert "Fiche d'intervention du" not in apercu["html"]


def test_rapport_remis_a_jour_deux_fiches_et_taches(donnees):
    agenda = Agenda(str(donnees))
    _intervention(agenda, "2020-01-07")
    _intervention(agenda, "2020-01-07")
    dossier = donnees / "documents"
    dossier.mkdir(exist_ok=True)
    (dossier / "clients.json").write_text(json.dumps(
        {"clients": [{"nom": "Client exemple"}]}), encoding="utf-8")
    (donnees / "taches.json").write_text(json.dumps([
        {"id": "a", "texte": "Acheter du pain", "fait": True,
         "date": "2020-01-08"},
        {"id": "b", "texte": "Rappeler Client Exemple", "fait": True,
         "date": "2020-01-08"}]), encoding="utf-8")
    r = doc.rapport_preparer({"semaine_debut": "2020-01-06"})
    assert [l["statut"] for l in r["lignes"]] == [
        "En cours", "En cours", "Terminé"]
    assert "pain" not in json.dumps(r, ensure_ascii=False)
    for nom in ("a.json", "b.json"):
        _fiche(donnees, "2020-01-07", nom=nom)
        chemin = dossier / "interventions" / "2020" / nom
        lu = json.loads(chemin.read_text("utf-8"))
        lu["donnees"]["resultat"] = {"etat": "Résolu"}
        chemin.write_text(json.dumps(lu), encoding="utf-8")
    r = doc.rapport_preparer({"semaine_debut": "2020-01-06"})
    assert len(r["lignes"]) == 3 and r["ajoutees"] == 0
    assert [l["statut"] for l in r["brouillon"]["donnees"]["lignes"]] == [
        "Terminé"] * 3


def test_periode_precedente_calendaire():
    import datetime as dt
    d = dt.date
    assert doc._periode_precedente("mois", d(2027, 3, 1), d(2027, 3, 31)) \
        == (d(2027, 2, 1), d(2027, 2, 28))
    assert doc._periode_precedente(
        "trimestre", d(2027, 1, 1), d(2027, 3, 31)) \
        == (d(2026, 10, 1), d(2026, 12, 31))
    assert doc._periode_precedente("dates", d(2027, 1, 11), d(2027, 1, 17)) \
        == (d(2027, 1, 4), d(2027, 1, 10))


def test_rapport_semaine_vide_dit_sans_inventer(donnees):
    resultat = doc.rapport_preparer({"semaine_debut": "2027-01-04"})
    assert resultat["brouillon"] is None
    assert resultat["vide"] is True
    assert resultat["lignes"] == []
    assert "Semaine vide" in resultat["message"]


def test_bilan_memes_chiffres_que_suivi(donnees):
    suivi = donnees / "suivi"
    suivi.mkdir(parents=True)
    (suivi / "suivi.json").write_text(json.dumps({
        "travaux": [
            {"id": "t1", "date": "2027-02-10", "client": "Client exemple",
             "travail": "Pose", "statut": "Terminé", "montant": 100000,
             "reussite": "Réussi"},
            {"id": "t2", "date": "2027-03-01", "client": "Client exemple",
             "travail": "Réglage", "statut": "Bloqué", "montant": 50000,
             "probleme": "Pièce manquante"},
            {"id": "t3", "date": "2026-06-01", "client": "Client exemple",
             "travail": "Ancien", "statut": "Terminé", "montant": 40000,
             "reussite": "Réussi"}],
        "formations": [], "certifications": []}), encoding="utf-8")
    attendu = doc.suivi_lire(2027)["resume"]
    resultat = doc.bilan({"periode": "annee", "annee": 2027})
    assert resultat["resume"]["montant_genere"] == \
        attendu["montant_genere"] == 100000
    assert resultat["resume"]["montant_a_venir"] == \
        attendu["montant_a_venir"]
    assert resultat["resume"]["taux_reussite"] == \
        attendu["taux_reussite"] == 100
    assert resultat["points_bloques"] == 1
    assert resultat["comparaison"]["montant_genere"] == 40000
    assert os.path.isfile(resultat["chemin_word"])
    # Une page A4 : le HTML tient en une page (compteur PDF si dispo).
    assert "Bilan" in resultat["html"]
    assert "100 000" in resultat["html"]
    # Écraser demande l'accord.
    assert doc.bilan({"periode": "annee", "annee": 2027})["existe"] is True


def test_proposition_rythme_3_fois_une_fois_refus(tmp_path):
    agenda = Agenda(str(tmp_path))
    for jour in ("2027-01-05", "2027-01-12"):
        agenda.ecrire({"genre": "rendez-vous", "titre": "Point équipe",
                       "debut": jour})
        assert "proposition_rythme" not in agenda.retour
    agenda.ecrire({"genre": "rendez-vous", "titre": "Point équipe",
                   "debut": "2027-01-19"})
    proposition = agenda.retour["proposition_rythme"]
    assert proposition["intervalle"] == 1
    assert proposition["jour"] == "mardi"
    # Une seule fois : le 4e ajout ne repropose pas.
    agenda.ecrire({"genre": "rendez-vous", "titre": "Point équipe",
                   "debut": "2027-01-26"})
    assert "proposition_rythme" not in agenda.retour
    # Refusé : plus jamais pour ce titre.
    agenda.rythme_refuser("Revue")
    for jour in ("2027-01-07", "2027-01-21", "2027-02-04"):
        agenda.ecrire({"genre": "rendez-vous", "titre": "Revue",
                       "debut": jour})
        assert "proposition_rythme" not in agenda.retour
    # Une semaine sur deux repérée aussi.
    for jour in ("2027-01-09", "2027-01-23", "2027-02-06"):
        agenda.ecrire({"genre": "rendez-vous", "titre": "Contrôle",
                       "debut": jour})
    assert agenda.retour["proposition_rythme"]["intervalle"] == 2
