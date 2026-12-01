"""Tests de la sortie évènementielle du pont MarexGen (SortieEvenements)."""

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "src"))

from agent_chat import Sortie
from bridge_events import SortieEvenements


def test_sous_classe_de_sortie():
    assert issubclass(SortieEvenements, Sortie)


def test_les_six_methodes_emettent_exactement_un_evenement_chacune(capsys):
    evenements = []
    sortie = SortieEvenements(evenements.append)

    sortie.ecrire("bonjour")
    sortie.ligne("salut")
    sortie.ligne_propre("propre")
    sortie.prefixe("texte en flux", "assistant> ", "\x1b[36m")
    sortie.statut("réflexion…")
    sortie.effacer_statut()

    assert evenements == [
        {"name": "texte_delta", "texte": "bonjour"},
        {"name": "ligne", "texte": "salut"},
        {"name": "ligne_propre", "texte": "propre"},
        {"name": "prefixe", "texte": "texte en flux", "prefixe": "assistant> "},
        {"name": "statut", "texte": "réflexion…"},
        {"name": "statut_efface"},
    ]
    for evenement in evenements:
        for valeur in evenement.values():
            assert "\x1b" not in valeur

    # Rien n'a été écrit sur stdout ni stderr.
    assert capsys.readouterr().out == ""
    assert capsys.readouterr().err == ""


def test_ecrire_vide_n_emet_rien(capsys):
    evenements = []
    sortie = SortieEvenements(evenements.append)

    sortie.ecrire("")

    assert evenements == []
    assert capsys.readouterr().out == ""
