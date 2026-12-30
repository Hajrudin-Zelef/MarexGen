"""Lot 19-5 partie D : recherche spontanée (module seul, injecté)."""
import json
import os
import sys
from datetime import datetime, timedelta

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "src"))

import recherche_spontanee as rs

T0 = datetime(2026, 12, 30, 10, 0, 0)
MSG = "Quel est le prix du HP EliteBook 840 G6 en ce moment ?"


def sources(n=3):
    return [{"titre": f"Titre {i}", "url": f"https://exemple{i}.com/a",
             "extrait": f"Première phrase {i}. Deuxième phrase {i}."}
            for i in range(n)]


def chercher_compte(resultat=None):
    appels = []

    def fn(sujet):
        appels.append(sujet)
        return sources() if resultat is None else resultat

    return fn, appels


def verifier(dossier, messages=None, quand=T0, fn=None, **kw):
    args = dict(actif=True, licence_valable=True, cle_recherche="cle",
                en_travail=False)
    args.update(kw)
    return rs.verifier(str(dossier), messages or [MSG], maintenant=quand,
                       chercher_fn=fn, **args)


def test_carte_creee_etat_et_attente(tmp_path):
    fn, appels = chercher_compte()
    carte = verifier(tmp_path, fn=fn)
    assert carte is not None
    assert set(carte) == {"id", "sujet", "texte", "sources"}
    assert "EliteBook" in carte["sujet"] and "?" not in carte["sujet"]
    assert appels == [carte["sujet"]]          # jamais le message brut
    assert len(carte["texte"].splitlines()) <= 3
    assert "Première phrase 0." in carte["texte"]
    assert len(carte["sources"]) == 3
    assert carte["sources"][0] == {
        "titre": "Titre 0", "url": "https://exemple0.com/a",
        "domaine": "exemple0.com"}
    assert rs.cartes_en_attente(str(tmp_path)) == [carte]
    etat = json.loads((tmp_path / rs.NOM_ETAT).read_text(encoding="utf-8"))
    assert set(etat) == {"recherches", "refuses", "cartes"}
    assert etat["recherches"][0]["sujet_cle"] == rs._sujet_cle(carte["sujet"])
    assert etat["refuses"] == []
    # Écriture atomique : aucun temporaire abandonné.
    assert [p.name for p in tmp_path.iterdir()] == [rs.NOM_ETAT]


def test_texte_extractif_trois_lignes_max(tmp_path):
    fn, _ = chercher_compte(sources(5))
    carte = verifier(tmp_path, fn=fn)
    assert len(carte["sources"]) == 3
    assert len(carte["texte"].splitlines()) == 3


def test_limite_deux_par_jour_et_une_heure(tmp_path):
    fn, appels = chercher_compte()
    msgs = [MSG,
            "Nouvelle version du firmware du switch Aruba 2930F ?",
            "Panne écran noir sur le serveur Dell R740, code erreur ?"]
    assert verifier(tmp_path, [msgs[0]], fn=fn) is not None
    # Moins d'1 h : silence, aucune recherche.
    assert verifier(tmp_path, [msgs[1]],
                    quand=T0 + timedelta(minutes=59), fn=fn) is None
    assert len(appels) == 1
    # Exactement 1 h : autorisé.
    assert verifier(tmp_path, [msgs[1]],
                    quand=T0 + timedelta(hours=1), fn=fn) is not None
    # Troisième le même jour : plafond atteint.
    assert verifier(tmp_path, [msgs[2]],
                    quand=T0 + timedelta(hours=3), fn=fn) is None
    assert len(appels) == 2
    # Le lendemain : de nouveau possible.
    assert verifier(tmp_path, [msgs[2]],
                    quand=T0 + timedelta(days=1), fn=fn) is not None
    assert len(appels) == 3


def test_portes_reglage_licence_cle_travail(tmp_path):
    fn, appels = chercher_compte()
    for kw in (dict(actif=False), dict(licence_valable=False),
               dict(cle_recherche=""), dict(cle_recherche=None),
               dict(en_travail=True)):
        assert verifier(tmp_path, fn=fn, **kw) is None, kw
    assert appels == []
    assert not (tmp_path / rs.NOM_ETAT).exists()   # rien consommé


def test_sujets_prives_ecartes(tmp_path):
    fn, appels = chercher_compte()
    prives = [
        "Prix du traitement pour la santé de mon enfant ?",
        "Nouveau modèle de téléphone pour le client Dupont ?",
        "Tarif et adresse du client, contrat numéro 123456 ?",
        "Prix reçu par email à contact@exemple.com pour le serveur ?",
        "Panne du serveur, appelle le 07 08 09 10 11 pour le prix ?",
        "Version du logiciel pour gérer mon salaire et ma banque ?",
        "Projet de rénovation de mon domicile, prix des matériaux ?",
    ]
    for msg in prives:
        assert rs.choisir_sujet([msg]) is None, msg
        assert verifier(tmp_path, [msg], fn=fn) is None, msg
    assert appels == []


def test_sans_declencheur_silence(tmp_path):
    fn, appels = chercher_compte()
    assert verifier(tmp_path, ["Bonjour SAM, comment vas-tu ?"],
                    fn=fn) is None
    assert appels == []


def test_silence_si_rien_trouve_mais_tentative_comptee(tmp_path):
    fn, appels = chercher_compte([])
    assert verifier(tmp_path, fn=fn) is None
    assert rs.cartes_en_attente(str(tmp_path)) == []
    # Pas de réessai immédiat : la tentative compte dans le délai d'1 h.
    fn2, appels2 = chercher_compte()
    autre = "Nouvelle version du firmware du switch Aruba 2930F ?"
    assert verifier(tmp_path, [autre],
                    quand=T0 + timedelta(minutes=10), fn=fn2) is None
    assert appels2 == []
    assert len(appels) == 1


def test_silence_si_chercheur_leve_ou_sources_incitables(tmp_path):
    def casse(sujet):
        raise RuntimeError("moteur en panne")

    assert verifier(tmp_path, fn=casse) is None
    fn, _ = chercher_compte([{"titre": "Sans lien", "extrait": "Texte."},
                             {"titre": "X", "url": "javascript:alert(1)"}])
    assert verifier(tmp_path, ["Panne écran noir serveur Dell R740 ?"],
                    quand=T0 + timedelta(hours=2), fn=fn) is None
    assert rs.cartes_en_attente(str(tmp_path)) == []


def test_refus_sujet_ne_revient_jamais(tmp_path):
    fn, appels = chercher_compte()
    carte = verifier(tmp_path, fn=fn)
    assert rs.refuser(str(tmp_path), carte["id"]) is True
    assert rs.cartes_en_attente(str(tmp_path)) == []
    assert rs.refuser(str(tmp_path), carte["id"]) is False   # déjà refusée
    assert rs.refuser(str(tmp_path), "inconnu") is False
    # Même sujet un autre jour : jamais reproposé, aucune recherche.
    assert verifier(tmp_path, quand=T0 + timedelta(days=30),
                    fn=fn) is None
    assert len(appels) == 1
    etat = json.loads((tmp_path / rs.NOM_ETAT).read_text(encoding="utf-8"))
    assert etat["refuses"] == [rs._sujet_cle(carte["sujet"])]


def test_sujet_deja_recherche_pas_repropose(tmp_path):
    fn, appels = chercher_compte()
    assert verifier(tmp_path, fn=fn) is not None
    assert verifier(tmp_path, quand=T0 + timedelta(days=2),
                    fn=fn) is None
    assert len(appels) == 1


def test_message_plus_ancien_si_recent_refuse(tmp_path):
    fn, _ = chercher_compte()
    carte = verifier(tmp_path, fn=fn)
    rs.refuser(str(tmp_path), carte["id"])
    autre = "Nouvelle version du firmware du switch Aruba 2930F ?"
    carte2 = verifier(tmp_path, [autre, MSG],
                      quand=T0 + timedelta(days=1), fn=fn)
    assert carte2 is not None and "Aruba" in carte2["sujet"]


def test_etat_abime_silence_sans_ecrasement(tmp_path):
    chemin = tmp_path / rs.NOM_ETAT
    chemin.write_text("{pas du json", encoding="utf-8")
    fn, appels = chercher_compte()
    assert verifier(tmp_path, fn=fn) is None
    assert appels == []
    assert rs.cartes_en_attente(str(tmp_path)) == []
    assert rs.refuser(str(tmp_path), "x") is False
    assert chemin.read_text(encoding="utf-8") == "{pas du json"
    # Structure fausse : même silence.
    chemin.write_text('{"recherches": "non"}', encoding="utf-8")
    assert verifier(tmp_path, fn=fn) is None
    assert appels == []


def test_messages_dicts_seul_utilisateur_compte(tmp_path):
    fn, appels = chercher_compte()
    messages = [
        {"role": "assistant", "content": MSG},
        {"role": "system", "content": MSG},
    ]
    assert verifier(tmp_path, messages, fn=fn) is None
    assert appels == []
    messages.append({"role": "user", "content": MSG})
    assert verifier(tmp_path, messages, fn=fn) is not None


def test_choisir_sujet_categories(tmp_path):
    assert rs.choisir_sujet(
        ["Panne onduleur APC, code erreur F06, que faire ?"]) is not None
    assert rs.choisir_sujet(
        ["Projet de migration du réseau wifi vers la norme 7 ?"]) is not None
    assert rs.choisir_sujet(["Merci beaucoup, à demain !"]) is None
    assert rs.choisir_sujet([]) is None


def test_parser_sortie_web():
    sortie = ("(réponse gardée du 30/12/2026 10:00)\n"
              "[1] Titre A — exemple.com\n"
              "    Extrait A.\n"
              "    https://exemple.com/a\n"
              "[2] Titre B\n"
              "    https://exemple.com/b\n"
              "2 résultat(s)\n")
    sources = rs._parser_sortie_web(sortie)
    assert sources[0] == {"titre": "Titre A", "domaine": "exemple.com",
                          "extrait": "Extrait A.",
                          "url": "https://exemple.com/a"}
    assert sources[1]["url"] == "https://exemple.com/b"


def test_maintenant_formats(tmp_path):
    fn, _ = chercher_compte()
    carte = rs.verifier(str(tmp_path), [MSG], True, True, True, False,
                        T0.timestamp(), chercher_fn=fn)
    assert carte is not None
    assert rs.verifier(str(tmp_path), [MSG], True, True, True, False,
                       "pas une date", chercher_fn=fn) is None


def test_nom_de_client_jamais_cherche(tmp_path):
    appels = []
    base = dict(actif=True, licence_valable=True, cle_recherche=True,
                en_travail=False, maintenant="2026-12-30T10:00:00",
                chercher_fn=lambda s: appels.append(s) or [])
    for messages, noms in (
            (["panne imprimante canon chez Untel ce matin"], ()),
            (["panne imprimante canon de Sodexim ce matin"], ["Sodexim"]),
            (["prix imprimante canon laser"], None)):
        assert rs.verifier(
            tmp_path, messages, noms_prives=noms, **base) is None
    assert appels == []
