"""Lot 18-4 A : agenda, notes, propositions de SAM (tests du brief 1-3, 5, 6, 9)."""

import json
import os
import sys
from datetime import datetime, timedelta

import pytest

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "src"))

import agenda as ag  # noqa: E402
import notes as nt  # noqa: E402
from agenda import Agenda, DateFloue, ErreurAgenda, analyser_date_fr  # noqa: E402

# Lundi 4 janvier 2027, 8 h.
MAINTENANT = datetime(2027, 1, 4, 8, 0).astimezone()


def test_dates_francaises_calculees_par_le_code():
    assert analyser_date_fr("mardi à 10 h", MAINTENANT).strftime(
        "%Y-%m-%d %H:%M") == "2027-01-05 10:00"
    assert analyser_date_fr("demain à 9 h", MAINTENANT).strftime(
        "%Y-%m-%d %H:%M") == "2027-01-05 09:00"
    assert analyser_date_fr("le 31", MAINTENANT).strftime(
        "%Y-%m-%d") == "2027-01-31"
    # Le 31 dit en février : 31 mars, jamais un autre jour en silence.
    fevrier = datetime(2027, 2, 1, 8, 0).astimezone()
    assert analyser_date_fr("le 31", fevrier).strftime(
        "%Y-%m-%d") == "2027-03-31"
    with pytest.raises(ErreurAgenda, match="n'existe pas"):
        analyser_date_fr("le 30 février", MAINTENANT)
    assert analyser_date_fr("mardi 5 janvier à 14 heures", MAINTENANT) \
        .strftime("%Y-%m-%d %H:%M") == "2027-01-05 14:00"
    with pytest.raises(DateFloue, match="pas un lundi"):
        analyser_date_fr("lundi 5 janvier", MAINTENANT)
    # Passage de minuit.
    soir = datetime(2027, 1, 4, 23, 30).astimezone()
    assert analyser_date_fr("demain à 0 h 30", soir).strftime(
        "%Y-%m-%d %H:%M") == "2027-01-05 00:30"
    # 29 février d'une année bissextile.
    assert analyser_date_fr("le 29 février 2028", MAINTENANT).strftime(
        "%Y-%m-%d") == "2028-02-29"
    with pytest.raises(DateFloue):
        analyser_date_fr("la semaine prochaine", MAINTENANT)
    with pytest.raises(ErreurAgenda, match="déjà passée"):
        analyser_date_fr("aujourd'hui à 7 h", MAINTENANT)
    assert ag.date_complete_fr(datetime(2027, 1, 5, 10, 0).astimezone()) == \
        "mardi 5 janvier 2027 à 10 h"


def _element(**kw):
    base = {"genre": "rendez-vous", "titre": "Visite de chantier",
            "debut": "2027-01-31T10:00:00+01:00", "duree_minutes": 60,
            "rappels": [{"genre": "veille", "heure": "18:00"},
                        {"minutes": 60}],
            "repetition": {"frequence": "mois", "fin": "2027-05-31"}}
    base.update(kw)
    return base


def test_repetition_31_dernier_jour_et_portees(tmp_path):
    magasin = Agenda(str(tmp_path))
    element = magasin.ecrire(_element())
    debut = datetime(2027, 1, 1).astimezone()
    fin = datetime(2027, 6, 1).astimezone()
    jours = [o["debut"][:10] for o in magasin.lister(
        debut.isoformat(), fin.isoformat(), MAINTENANT)]
    assert jours == ["2027-01-31", "2027-02-28", "2027-03-31",
                     "2027-04-30", "2027-05-31"]
    # Celui-ci : déplacer le 28 février seulement.
    magasin.ecrire({"id": element["id"], "debut": "2027-03-01T11:00:00+01:00"},
                   occurrence="2027-02-28", portee="un")
    jours = [o["debut"][:10] for o in magasin.lister(
        debut.isoformat(), fin.isoformat(), MAINTENANT)]
    assert "2027-03-01" in jours and "2027-02-28" not in jours
    # Celui-ci et les suivants : supprimer à partir du 30 avril.
    magasin.supprimer(element["id"], occurrence="2027-04-30",
                      portee="suivants")
    jours = [o["debut"][:10] for o in magasin.lister(
        debut.isoformat(), fin.isoformat(), MAINTENANT)]
    assert jours == ["2027-01-31", "2027-03-01", "2027-03-31"]
    # Tous.
    magasin.supprimer(element["id"], portee="tous")
    assert magasin.lister(debut.isoformat(), fin.isoformat(),
                          MAINTENANT) == []


def test_repetition_suivants_modifie_la_nouvelle_serie(tmp_path):
    magasin = Agenda(str(tmp_path))
    element = magasin.ecrire(_element(
        debut="2027-01-05T10:00:00+01:00",
        repetition={"frequence": "semaine", "fin": ""}))
    nouveau = magasin.ecrire(
        {"id": element["id"], "titre": "Visite déplacée",
         "debut": "2027-01-19T14:00:00+01:00"},
        occurrence="2027-01-19", portee="suivants")
    assert nouveau["id"] != element["id"]
    debut = datetime(2027, 1, 1).astimezone()
    fin = datetime(2027, 2, 15).astimezone()
    titres = [(o["debut"][:10], o["titre"]) for o in magasin.lister(
        debut.isoformat(), fin.isoformat(), MAINTENANT)]
    assert titres[:2] == [("2027-01-05", "Visite de chantier"),
                          ("2027-01-12", "Visite de chantier")]
    assert ("2027-01-19", "Visite déplacée") in titres


def test_reprise_anciens_sans_perte_ni_double(tmp_path):
    quand = (MAINTENANT + timedelta(days=1)).isoformat()
    (tmp_path / "rappels.json").write_text(json.dumps(
        [{"id": "abc", "quand": quand, "texte": "Appeler le client"}]),
        encoding="utf-8")
    (tmp_path / "taches.json").write_text(json.dumps(
        [{"id": "t1", "texte": "Préparer la fiche", "fait": False}]),
        encoding="utf-8")
    magasin = Agenda(str(tmp_path))
    assert magasin.reprendre_anciens() == {"rappels": 1, "taches": 1}
    assert magasin.reprendre_anciens() == {"rappels": 0, "taches": 0}
    elements = magasin.elements()
    assert [e["titre"] for e in elements] == ["Appeler le client"]
    assert elements[0]["origine"] == "ancien-rappel"
    sauvegarde = tmp_path / "agenda" / "sauvegarde-anciens"
    assert any(n.startswith("rappels.json.") for n in os.listdir(sauvegarde))
    assert any(n.startswith("taches.json.") for n in os.listdir(sauvegarde))
    taches = json.loads((tmp_path / "taches.json").read_text("utf-8"))
    assert taches == [{"id": "t1", "texte": "Préparer la fiche",
                       "fait": False}]     # tenu par le pont, pas réécrit
    # Supprimé dans l'agenda : il ne revient pas depuis rappels.json.
    from rappels import Rappels
    magasin.supprimer("ancien-rappel-abc")
    assert Rappels(str(tmp_path)).lister() == []


def test_conflit_signale_pas_bloque_et_en_retard(tmp_path):
    magasin = Agenda(str(tmp_path))
    magasin.ecrire(_element(repetition=None))
    magasin.ecrire(_element(titre="Autre rendez-vous",
                            debut="2027-01-31T10:30:00+01:00",
                            repetition=None))
    magasin.ecrire({"genre": "echeance", "titre": "Rendre le rapport",
                    "debut": "2027-01-02", "journee_entiere": True})
    debut = datetime(2027, 1, 1).astimezone()
    fin = datetime(2027, 3, 1).astimezone()
    occurrences = magasin.lister(debut.isoformat(), fin.isoformat(),
                                 MAINTENANT)
    conflits = [o["titre"] for o in occurrences if o["conflit"]]
    assert conflits == ["Visite de chantier", "Autre rendez-vous"]
    retard = [o for o in occurrences if o["titre"] == "Rendre le rapport"]
    assert retard[0]["statut_affiche"] == "En retard"


def test_devis_expire_puis_accepte(tmp_path):
    dossier_devis = tmp_path / "documents" / "devis" / "2026"
    dossier_devis.mkdir(parents=True)
    (dossier_devis / "devis-1.json").write_text(json.dumps({
        "type": "devis", "numero": "DV2026-001",
        "numero_base": "DV2026-001", "version_doc": 1,
        "donnees": {"date": "2026-12-20", "validite_jours": 10,
                    "client": {"nom": "Client exemple"},
                    "objet": "Travaux"},
    }), encoding="utf-8")
    auto = ag.echeances_auto(str(tmp_path), MAINTENANT)
    assert [a["source"] for a in auto] == ["devis"]
    assert auto[0]["debut"] == "2026-12-30" and auto[0]["en_retard"]
    # Accepté : un travail du suivi porte ce numéro, en cours.
    suivi = tmp_path / "suivi"
    suivi.mkdir()
    (suivi / "suivi.json").write_text(json.dumps({"travaux": [{
        "id": "t1", "date": "2027-01-04", "statut": "En cours",
        "travail": "Travaux", "numero_devis": "DV2026-001"}],
        "certifications": []}), encoding="utf-8")
    # Le devis accepté ne donne plus d'échéance (lot 18-4 B : il reste
    # le rapport de la semaine, le travail du suivi compte).
    assert [a for a in ag.echeances_auto(str(tmp_path), MAINTENANT)
            if a["source"] == "devis"] == []


def test_certification_et_travail_bloque(tmp_path):
    suivi = tmp_path / "suivi"
    suivi.mkdir()
    (suivi / "suivi.json").write_text(json.dumps({
        "travaux": [{"id": "t1", "date": "2026-12-20", "statut": "Bloqué",
                     "travail": "Pose du coffret", "client": ""}],
        "certifications": [{"id": "c1", "nom": "Habilitation exemple",
                            "statut": "Obtenue",
                            "date_expiration": "2027-03-05"}],
    }), encoding="utf-8")
    auto = ag.echeances_auto(str(tmp_path), MAINTENANT)
    sources = {(a["source"], a["debut"]) for a in auto}
    assert ("travail", "2026-12-27") in sources
    assert ("certification", "2027-01-04") in sources  # 60 jours avant
    assert ("certification", "2027-02-18") in sources  # 15 jours avant


def test_proposition_sam_rien_sans_clic(tmp_path):
    from bridge_securite import masquer
    proposition = ag.proposer(str(tmp_path), {
        "action": "ajouter", "quand_texte": "mardi à 10 h",
        "element": {"genre": "rendez-vous", "titre": "Visite",
                    "client": "Client exemple"},
    }, maintenant=MAINTENANT)
    assert proposition["date_complete"] == "mardi 5 janvier 2027 à 10 h"
    # La carte passe par masquer sans être changée (numéro court).
    assert masquer(proposition["carte"]) == proposition["carte"]
    # Rien n'est écrit avant le clic, même en appliquant sans accord.
    assert Agenda(str(tmp_path)).elements() == []
    with pytest.raises(ErreurAgenda, match="accord manquant"):
        ag.appliquer_proposition(str(tmp_path), proposition["numero"])
    assert Agenda(str(tmp_path)).elements() == []
    # Le clic écrit la preuve d'accord (côté Go), puis l'application passe.
    accords = tmp_path / "agenda" / "accords-agenda"
    accords.mkdir(parents=True)
    (accords / f"{proposition['numero']}.json").write_text(
        json.dumps({"action": "ajouter"}), encoding="utf-8")
    resultat = ag.appliquer_proposition(str(tmp_path),
                                        proposition["numero"])
    assert resultat["ok"]
    assert [e["titre"] for e in Agenda(str(tmp_path)).elements()] == ["Visite"]
    # Date floue : SAM doit demander.
    with pytest.raises(DateFloue):
        ag.proposer(str(tmp_path), {
            "action": "ajouter", "quand_texte": "la semaine prochaine",
            "element": {"titre": "Visite"}}, maintenant=MAINTENANT)


def test_notes_md_main_relu_et_deux_versions(tmp_path):
    magasin = nt.Notes(str(tmp_path))
    creee = magasin.ecrire({"titre": "Réunion de chantier",
                            "texte": "# Points\n\n- Voir le coffret",
                            "etiquettes": ["chantier"],
                            "client": "Client exemple"})["note"]
    fichiers = list((tmp_path / "notes").glob("*.md"))
    assert len(fichiers) == 1
    assert "titre: Réunion de chantier" in fichiers[0].read_text("utf-8")
    # Changée à la main pendant qu'elle est ouverte : relue, rien de perdu.
    contenu = fichiers[0].read_text("utf-8").replace(
        "Voir le coffret", "Voir le coffret et le disjoncteur")
    fichiers[0].write_text(contenu, encoding="utf-8")
    assert "disjoncteur" in magasin.lire(creee["id"])["texte"]
    # Changée des deux côtés : les deux versions sont gardées.
    resultat = magasin.ecrire({
        "id": creee["id"], "titre": "Réunion de chantier",
        "texte": "Version de l'écran",
        "empreinte_base": creee["empreinte"]})
    assert resultat["conflit"]
    titres = [n["titre"] for n in magasin.lister()]
    assert "Réunion de chantier" in titres
    assert "Réunion de chantier (autre version)" in titres
    assert "disjoncteur" in magasin.lire(creee["id"])["texte"]
    # Recherche dans tout le texte, épingle d'abord.
    magasin.ecrire({"titre": "Autre note", "texte": "rien",
                    "epingle": True})
    assert magasin.lister("disjoncteur")[0]["id"] == creee["id"]
    assert magasin.lister()[0]["titre"] == "Autre note"


def test_5000_elements(tmp_path):
    magasin = Agenda(str(tmp_path))
    elements = []
    for i in range(5000):
        elements.append(ag.valider_element({
            "id": f"e{i}", "genre": "echeance", "titre": f"Échéance {i}",
            "debut": "2027-02-01", "journee_entiere": True,
            "rappels": []}))
    chemin = tmp_path / "agenda" / "agenda.json"
    chemin.parent.mkdir(parents=True)
    chemin.write_text(json.dumps({"version": 1, "elements": elements,
                                  "reprise": {"faite": "x"}}),
                      encoding="utf-8")
    debut = datetime(2027, 1, 1).astimezone()
    fin = datetime(2027, 3, 1).astimezone()
    assert len(magasin.lister(debut.isoformat(), fin.isoformat(),
                              MAINTENANT)) == 5000


def _accepter(tmp_path, numero, action="ajouter", corrections=None):
    accords = tmp_path / "agenda" / "accords-agenda"
    accords.mkdir(parents=True, exist_ok=True)
    (accords / f"{numero}.json").write_text(json.dumps(
        {"action": action, "corrections": corrections}), encoding="utf-8")
    return ag.appliquer_proposition(str(tmp_path), numero)


def test_sam_reporte_sans_effacer_client_lieu_note_ni_heure(tmp_path):
    magasin = Agenda(str(tmp_path))
    magasin.ecrire(_element(debut="2027-01-06T15:30:00", client="Client A",
                            lieu="Atelier", note="Apporter le testeur",
                            rappels=[{"minutes": 15}], repetition=None))
    p = ag.proposer(str(tmp_path), {
        "action": "reporter", "titre": "visite", "quand_texte": "vendredi",
        "element": {"debut": "2030-01-01", "statut": "fait"}}, MAINTENANT)
    assert p["date_complete"] == "vendredi 8 janvier 2027 à 15 h 30"
    _accepter(tmp_path, p["numero"])
    e, = magasin.elements()
    assert (e["client"], e["lieu"], e["note"], e["rappels"], e["statut"]) == (
        "Client A", "Atelier", "Apporter le testeur", [{"minutes": 15}],
        "a_faire")
    # Une carte ne sert qu'une fois, et garde son état.
    assert ag.lire_proposition(str(tmp_path), p["numero"])["etat"] == "fait"
    with pytest.raises(ErreurAgenda, match="déjà servi"):
        _accepter(tmp_path, p["numero"])


def test_sam_vise_la_prochaine_fois_et_n_invente_pas_l_heure(tmp_path):
    magasin = Agenda(str(tmp_path))
    magasin.ecrire(_element(debut="2026-11-02T10:00:00",
                            repetition={"frequence": "semaine", "fin": ""}))
    p = ag.proposer(str(tmp_path), {
        "action": "reporter", "titre": "Visite", "quand_texte": "mercredi"},
        MAINTENANT)
    carte = ag.lire_proposition(str(tmp_path), p["numero"])
    assert carte["occurrence"] == "2027-01-04"
    assert "celui-ci seulement" in carte["resume"]
    _accepter(tmp_path, p["numero"])
    assert [o["debut"][:16] for o in magasin.lister(
        "2027-01-04", "2027-01-12", MAINTENANT)] == [
            "2027-01-06T10:00", "2027-01-11T10:00"]
    p = ag.proposer(str(tmp_path), {
        "action": "ajouter", "quand_texte": "jeudi",
        "element": {"titre": "Inventaire"}}, MAINTENANT)
    assert p["date_complete"] == "jeudi 7 janvier 2027"


def test_occurrence_deplacee_puis_faite_garde_sa_date(tmp_path):
    magasin = Agenda(str(tmp_path))
    e = magasin.ecrire(_element(debut="2027-01-05T10:00:00", repetition={
        "frequence": "semaine", "fin": ""}))
    magasin.ecrire({"id": e["id"], "debut": "2027-01-07T11:00:00"},
                   "2027-01-05", "un")
    magasin.ecrire({"id": e["id"], "statut": "fait"}, "2027-01-05", "un")
    o = magasin.lister("2027-01-04", "2027-01-10", MAINTENANT)[0]
    assert o["debut"][:16] == "2027-01-07T11:00" and o["statut"] == "fait"
    # Série décalée d'un jour : l'exception suit.
    magasin.ecrire({"id": e["id"], "debut": "2027-01-13T10:00:00"},
                   "2027-01-12", "tous")
    retour = magasin.retour
    assert list(magasin.elements()[0]["exceptions"]) == ["2027-01-06"]
    magasin.restaurer(retour)
    assert list(magasin.elements()[0]["exceptions"]) == ["2027-01-05"]
    # Retirer la répétition.
    magasin.ecrire({"id": e["id"], "repetition": None})
    assert magasin.elements()[0]["repetition"] is None


def test_illisible_garde_et_auto_anciens_non_signales(tmp_path):
    (tmp_path / "agenda").mkdir()
    chemin = tmp_path / "agenda" / "agenda.json"
    chemin.write_text(json.dumps({"elements": [
        {"id": "x", "titre": "Cassé", "debut": "n'importe"}]}), "utf-8")
    magasin = Agenda(str(tmp_path))
    magasin.ecrire(_element(repetition=None))
    magasin.ecrire(_element(repetition=None))
    garde = json.loads(chemin.read_text("utf-8"))["illisibles"]
    assert [g["id"] for g in garde] == ["x"]
    dossier = tmp_path / "documents" / "devis" / "2026"
    dossier.mkdir(parents=True)
    (dossier / "d.json").write_text(json.dumps({
        "type": "devis", "numero": "D1", "donnees": {
            "date": "2026-06-01", "validite_jours": 15}}), "utf-8")
    assert ag.echeances_auto(str(tmp_path), MAINTENANT) == []


def test_note_bloc_notes_copie_et_titre_sur_une_ligne(tmp_path):
    magasin = nt.Notes(str(tmp_path))
    n = magasin.ecrire({"titre": "Un\nid: pirate", "texte": "é"})["note"]
    assert n["titre"] == "Un id: pirate"
    chemin = tmp_path / "notes" / n["fichier"]
    brut = chemin.read_text("utf-8")
    chemin.write_bytes(b"\xef\xbb\xbf" + brut.replace(
        "\n", "\r\n").encode("utf-8"))
    assert magasin.lire(n["id"])["texte"] == "é"
    (tmp_path / "notes" / "zz-copie.md").write_bytes(chemin.read_bytes())
    assert len({x["id"] for x in magasin.lister()}) == 2
