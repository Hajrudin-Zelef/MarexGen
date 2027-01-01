"""Lot 9 : liste de tâches (bridge_taches) et données du résumé du matin
(bridge_resume)."""

import json
import os
import sys
from datetime import datetime, timedelta

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

import bridge_resume  # noqa: E402
from bridge_taches import Taches  # noqa: E402


def test_ajouter_basculer_supprimer_et_ordre(tmp_path):
    t = Taches(str(tmp_path / "taches.json"))
    assert t.lister() == []
    liste = t.ajouter("  Rappeler   le client\nSotaserv ")
    assert [x["texte"] for x in liste] == ["Rappeler le client Sotaserv"]
    t.ajouter("Envoyer la fiche Mediatec")
    premier = t.lister()[0]["id"]
    liste = t.basculer(premier)
    assert [x["texte"] for x in liste] == ["Envoyer la fiche Mediatec", "Rappeler le client Sotaserv"]
    assert liste[1]["fait"] is True and liste[1]["fait_le"]
    assert [x["texte"] for x in t.a_faire()] == ["Envoyer la fiche Mediatec"]
    liste = t.basculer(premier)  # décocher
    assert all(not x["fait"] for x in liste)
    liste = t.supprimer(premier)
    assert [x["texte"] for x in liste] == ["Envoyer la fiche Mediatec"]
    # relu depuis le disque, accents intacts
    relu = json.loads((tmp_path / "taches.json").read_text(encoding="utf-8"))
    assert relu[0]["texte"] == "Envoyer la fiche Mediatec"


def test_doublon_vide_et_inconnue(tmp_path):
    t = Taches(str(tmp_path / "taches.json"))
    t.ajouter("Café")
    assert len(t.ajouter("café")) == 1          # doublon d'une tâche ouverte
    with pytest.raises(ValueError):
        t.ajouter("   ")
    with pytest.raises(ValueError):
        t.ajouter(None)
    with pytest.raises(ValueError):
        t.basculer("inconnue")
    with pytest.raises(ValueError):
        t.supprimer("inconnue")
    assert len(t.ajouter("x" * 900)[-1]["texte"]) == 300


def test_fichier_illisible_mis_de_cote_jamais_ecrase(tmp_path):
    chemin = tmp_path / "taches.json"
    chemin.write_text("{abîmé", encoding="utf-8")
    t = Taches(str(chemin))
    with pytest.raises(ValueError, match="mis de côté"):
        t.lister()
    cotes = [p for p in os.listdir(tmp_path) if p.startswith("taches.json.illisible-")]
    assert len(cotes) == 1
    assert (tmp_path / cotes[0]).read_text(encoding="utf-8") == "{abîmé"
    assert t.lister() == []   # on repart d'une liste vide, l'ancien fichier est gardé


def test_limite_retire_la_plus_ancienne_faite(tmp_path, monkeypatch):
    import bridge_taches
    monkeypatch.setattr(bridge_taches, "TACHES_MAX", 3)
    t = Taches(str(tmp_path / "taches.json"))
    for n in "abc":
        t.ajouter(n)
    with pytest.raises(ValueError, match="trop de tâches"):
        t.ajouter("d")
    t.basculer(t.lister()[0]["id"])
    assert [x["texte"] for x in t.ajouter("d")] == ["b", "c", "d"]


# ── résumé du matin ──
def _ecrire_lignes(chemin, objets):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text("".join(json.dumps(o, ensure_ascii=False) + "\n" for o in objets),
                      encoding="utf-8")


def test_doit_lancer_apres_6h_une_fois_par_jour(tmp_path):
    d = str(tmp_path)
    matin = datetime(2026, 12, 23, 5, 59)
    assert not bridge_resume.doit_lancer(d, matin)
    assert bridge_resume.doit_lancer(d, matin.replace(hour=6, minute=0))
    bridge_resume.marquer_fait(d, matin.replace(hour=7))
    assert not bridge_resume.doit_lancer(d, matin.replace(hour=23))
    assert bridge_resume.doit_lancer(d, matin + timedelta(days=1, hours=1))


def test_message_contient_les_donnees(tmp_path):
    systeme = tmp_path / "systeme"
    _ecrire_lignes(systeme / "activite" / "2026-12-22.jsonl",
                   [{"titre": "Devis Sotaserv.xlsx - Excel", "processus": "EXCEL.EXE"}] * 3
                   + [{"titre": "YouTube", "processus": "chrome.exe"}]
                   + [{"titre": "", "processus": "explorer.exe"}]
                   + ["pas un objet"])
    (systeme / "activite" / "2026-12-22.jsonl").open("a", encoding="utf-8").write("{abîmé\n")
    _ecrire_lignes(systeme / "alertes.jsonl", [
        {"jour": "2026-12-10", "titre": "Vieux", "corps": "x"},
        {"jour": "2026-12-22", "titre": "Disque C: presque plein", "corps": "Il reste 5 Go"},
    ])
    (systeme / "instantane.json").write_text(json.dumps({
        "machine": {"allume_depuis": "2 h 5 min", "ram_libre_pourcent": 41.5},
        "disques": [{"lecteur": "C:", "libre_go": 5, "libre_pourcent": 4.8}],
    }), encoding="utf-8")
    msg = bridge_resume.construire_message(
        datetime(2026, 12, 23, 6, 30), [{"texte": "Fiche Mediatec"}], str(tmp_path),
        ["15:00 Appeler Awa"])
    assert "Fiche Mediatec" in msg
    assert "- 3 min : Devis Sotaserv.xlsx - Excel (EXCEL.EXE)" in msg
    assert msg.index("Devis Sotaserv") < msg.index("YouTube")
    assert "Disque C: presque plein" in msg and "Vieux" not in msg
    assert "PC allumé depuis 2 h 5 min" in msg and "disque C: : 5 Go" in msg
    assert "15:00 Appeler Awa" in msg
    assert "n'exécute aucun code" in msg


def test_ligne_disque_dit_libre_et_occupe(tmp_path):
    # Capture de l'utilisateur : « R: 1.9 Go libres (96.9 %) » lu comme « très chargé ».
    systeme = tmp_path / "systeme"
    systeme.mkdir()
    (systeme / "instantane.json").write_text(json.dumps({"disques": [
        {"lecteur": "R:", "total_go": 1.96, "libre_go": 1.9, "libre_pourcent": 96.9},
        {"lecteur": "D:", "libre_go": 34.1, "libre_pourcent": 7.5},
        {"lecteur": "X:", "libre_go": 1, "libre_pourcent": "?"},
    ]}), encoding="utf-8")
    lignes = bridge_resume.etat_pc(str(systeme))
    assert lignes[0] == "disque R: : 1.9 Go libres sur 1.96 Go (96.9 % libre, 3.1 % occupé)"
    assert lignes[1] == "disque D: : 34.1 Go libres (7.5 % libre, 92.5 % occupé)"
    assert lignes[2] == "disque X: : 1 Go libres"


def test_message_sans_aucune_donnee(tmp_path):
    msg = bridge_resume.construire_message(datetime(2026, 12, 23, 6, 30), [], str(tmp_path))
    for vide in ("(aucune)", "(aucune donnée d'activité)", "(pas de relevé)", "(aucun)"):
        assert vide in msg


# ── lot 19-35 : page Résumés du matin ──
def test_donnees_du_jour_normales(tmp_path):
    systeme = tmp_path / "systeme"
    _ecrire_lignes(systeme / "alertes.jsonl", [
        {"jour": "2026-12-10", "titre": "Vieux", "corps": "x"},
        {"jour": "2026-12-22", "titre": "Disque C: presque plein", "corps": "Il reste 5 Go"},
    ])
    (systeme / "instantane.json").write_text(json.dumps({
        "machine": {"allume_depuis": "2 h 5 min", "ram_libre_pourcent": 41.5},
        "disques": [{"lecteur": "C:", "libre_go": 5, "libre_pourcent": 4.8}],
    }), encoding="utf-8")
    donnees = bridge_resume.donnees_du_jour(
        datetime(2026, 12, 23, 6, 30),
        [{"texte": "Fiche Mediatec"}],
        str(tmp_path),
        ["15:00 Appeler Awa"],
        {"jour": ["10:00 Rendez-vous"], "retards": ["2026-12-22 09:00 Retard"],
         "semaine": ["2026-12-24 Échéance"]},
    )
    assert donnees == {
        "date": "2026-12-23",
        "rendez_vous": ["10:00 Rendez-vous"],
        "taches": ["Fiche Mediatec"],
        "retards": ["2026-12-22 09:00 Retard"],
        "semaine": ["2026-12-24 Échéance"],
        "rappels": ["15:00 Appeler Awa"],
        "alertes": ["Disque C: presque plein : Il reste 5 Go"],
        "pc": ["PC allumé depuis 2 h 5 min", "mémoire libre : 41.5 %",
               "disque C: : 5 Go libres (4.8 % libre, 95.2 % occupé)"],
        "problemes_pc": [{"cle": "disque-c", "titre": "Disque C",
                          "chiffre": "5 Go", "detail": "libres",
                          "niveau": "rouge"}],
    }


def test_donnees_du_jour_absentes_ou_abimees(tmp_path):
    vide = {
        "date": "2026-12-23",
        "rendez_vous": [],
        "taches": [],
        "retards": [],
        "semaine": [],
        "rappels": [],
        "alertes": [],
        "pc": [],
        "problemes_pc": [],
    }
    assert bridge_resume.donnees_du_jour(
        datetime(2026, 12, 23, 6, 30), [], str(tmp_path)) == vide
    systeme = tmp_path / "systeme"
    systeme.mkdir()
    (systeme / "alertes.jsonl").write_text("{pas du json\n\nautre chose\n",
                                           encoding="utf-8")
    (systeme / "instantane.json").write_text("{abîmé", encoding="utf-8")
    assert bridge_resume.donnees_du_jour(
        datetime(2026, 12, 23, 6, 30), None, str(tmp_path), None, None) == vide
    # Forme valide mais champs abîmés : jamais d'exception non plus.
    (systeme / "instantane.json").write_text(
        json.dumps({"machine": "non", "disques": 42}), encoding="utf-8")
    resultat = bridge_resume.donnees_du_jour(
        datetime(2026, 12, 23, 6, 30), [], str(tmp_path), [],
        {"jour": "pas une liste", "retards": None, "semaine": 5})
    assert resultat["pc"] == [] and resultat["rendez_vous"] == []
    assert resultat["retards"] == [] and resultat["semaine"] == []


def test_message_demande_deux_lignes_priorite_et_hier(tmp_path):
    msg = bridge_resume.construire_message(
        datetime(2026, 12, 23, 6, 30), [], str(tmp_path))
    assert msg.startswith("RÉSUMÉ DU MATIN — 23/12/2026")
    assert "DEUX lignes seulement" in msg
    assert "PRIORITÉ :" in msg and "HIER :" in msg
    assert "supposition" in msg
    assert "12 lignes" not in msg
    assert "n'exécute aucun code" in msg


@pytest.mark.parametrize("reponse, attendu", [
    ("PRIORITÉ : Finir\n\nSuite", ("Finir", "Suite")),
    ("🎯 **PRIORITÉ :** Finir le devis\nSuite", ("Finir le devis", "Suite")),
    ("**🎯 PRIORITÉ : Finir**\nSuite", ("Finir", "Suite")),
    ("## Priorité : Finir\nSuite", ("Finir", "Suite")),
    ("☀️ Bonjour\n\nPRIORITE : Finir\nSuite", ("Finir", "☀️ Bonjour\n\nSuite")),
    ("Tes priorités : tout\nSuite", ("", "Tes priorités : tout\nSuite")),
    ("", ("", ""))])
def test_separer_priorite(reponse, attendu):
    assert bridge_resume.separer_priorite(reponse) == attendu


def test_ancien_resume_garde_sa_ligne_priorite():
    page = bridge_resume.page_resume({
        "id": "a", "titre": "Résumé du matin — 01/01/2020",
        "historique": [{"agent": "Priorité : Finir\nSuite"}]})
    assert (page["priorite"], page["texte"]) == ("", "Priorité : Finir\nSuite")


# ── lot 19-38 : problèmes du PC, séparation HIER ──
def test_problemes_pc_absent_ou_abime(tmp_path):
    assert bridge_resume.problemes_pc(str(tmp_path)) == []
    (tmp_path / "sante.json").write_text("{abîmé", encoding="utf-8")
    (tmp_path / "instantane.json").write_text("[1, 2]", encoding="utf-8")
    assert bridge_resume.problemes_pc(str(tmp_path)) == []
    # Une source abîmée n'empêche pas l'autre.
    (tmp_path / "instantane.json").write_text(json.dumps({"disques": [
        {"lecteur": "C:", "libre_go": 12, "total_go": 237,
         "libre_pourcent": 5.1}]}), encoding="utf-8")
    assert bridge_resume.problemes_pc(str(tmp_path)) == [
        {"cle": "disque-c", "titre": "Disque C", "chiffre": "12 Go",
         "detail": "libres sur 237 Go", "niveau": "rouge"}]


def test_problemes_pc_ordre_rouge_avant_orange_et_3_max(tmp_path):
    (tmp_path / "sante.json").write_text(json.dumps({
        "sections": [
            {"cle": "reseau", "nom": "Réseau", "niveau": "orange",
             "phrase": "Wi-Fi faible.", "present": True},
            {"cle": "batterie", "nom": "Batterie", "niveau": "orange",
             "phrase": "Batterie usée.", "present": True},
            {"cle": "securite", "nom": "Sécurité", "niveau": "rouge",
             "phrase": "Antivirus arrêté.", "present": True},
            {"cle": "plantages", "nom": "Plantages", "niveau": "rouge",
             "phrase": "Arrêts brutaux.", "present": True},
            {"cle": "maj", "nom": "Mises à jour Windows", "niveau": "vert",
             "phrase": "À jour.", "present": True},
        ],
        "batterie": {"santePourcent": 62},
        "plantages": {"arrets30Jours": 4},
    }), encoding="utf-8")
    (tmp_path / "instantane.json").write_text(json.dumps({"disques": [
        {"lecteur": "D:", "libre_go": 30, "total_go": 237,
         "libre_pourcent": 12.7},
        {"lecteur": "E:", "libre_go": 100, "total_go": 237,
         "libre_pourcent": 42.2},
    ]}), encoding="utf-8")
    problemes = bridge_resume.problemes_pc(str(tmp_path))
    assert [(p["cle"], p["chiffre"], p["niveau"]) for p in problemes] == [
        ("securite", "", "rouge"),
        ("plantages", "4", "rouge"),
        ("reseau", "", "orange"),
    ]
    assert problemes[0]["detail"] == "Antivirus arrêté."


def test_problemes_pc_batterie_et_plantages_sans_chiffre(tmp_path):
    (tmp_path / "sante.json").write_text(json.dumps({
        "sections": [
            {"cle": "batterie", "nom": "Batterie", "niveau": "orange",
             "phrase": "Batterie usée.", "present": True},
            {"cle": "plantages", "nom": "Plantages", "niveau": "orange",
             "phrase": "Des plantages.", "present": True},
        ],
        "batterie": {},
        "plantages": {"arrets30Jours": 0},
    }), encoding="utf-8")
    assert [p["chiffre"] for p in bridge_resume.problemes_pc(str(tmp_path))] == ["", ""]


@pytest.mark.parametrize("reponse, attendu", [
    ("HIER : Tu as travaillé sur le devis, je suppose.\nSuite",
     ("Tu as travaillé sur le devis, je suppose.", "Suite")),
    ("🌙 **HIER :** Fenêtres Excel, sans doute.\nSuite",
     ("Fenêtres Excel, sans doute.", "Suite")),
    ("**🌙 Hier : Fenêtres Excel**\nSuite", ("Fenêtres Excel", "Suite")),
    ("Rien ici\nSuite", ("", "Rien ici\nSuite")),
    ("", ("", ""))])
def test_separer_hier(reponse, attendu):
    assert bridge_resume.separer_hier(reponse) == attendu


def test_page_resume_separe_priorite_hier_et_reste():
    page = bridge_resume.page_resume({
        "id": "a", "titre": "Résumé du matin — 01/01/2027",
        "resume_donnees": {"date": "2027-01-01"},
        "historique": [{"agent": "PRIORITÉ : Finir le devis\n"
                                 "HIER : Excel ouvert, je suppose.\n"
                                 "Tu as encore 1 jour de liens à envoyer."}]})
    assert page["priorite"] == "Finir le devis"
    assert page["hier"] == "Excel ouvert, je suppose."
    assert page["texte"] == "Tu as encore 1 jour de liens à envoyer."


def test_ancien_resume_hier_vide_texte_entier():
    page = bridge_resume.page_resume({
        "id": "a", "titre": "Résumé du matin — 01/01/2020",
        "historique": [{"agent": "Priorité : Finir\nHIER : Excel\nSuite"}]})
    assert page["hier"] == ""
    assert page["texte"] == "Priorité : Finir\nHIER : Excel\nSuite"
