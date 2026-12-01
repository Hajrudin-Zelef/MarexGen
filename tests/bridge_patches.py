"""Tests des patches terminal → événements du pont MarexGen (bridge_patches)."""

import json
import sys
import threading
import time
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "src"))

import agent_chat
import bridge_patches
from bridge_events import SortieEvenements
from bridge_patches import RenduBrut, ThrottleTexte, appliquer_patches

MARKDOWN = "Voici le code :\n```python\nprint('salut')\n```\nFin.\n"


def chunks_demo():
    """Chunks type d'un tour : message markdown + code exécuté + sortie console."""
    return [
        {"type": "message", "role": "assistant", "start": True},
        {"type": "message", "role": "assistant", "content": MARKDOWN},
        {"type": "message", "role": "assistant", "end": True},
        {"type": "code", "format": "python", "start": True},
        {"type": "code", "format": "python", "content": "print('salut')"},
        {"type": "code", "format": "python", "end": True},
        {"type": "console", "format": "output", "start": True},
        {"type": "console", "format": "output", "content": "salut\n"},
        {"type": "console", "format": "output", "end": True},
    ]


def test_rendu_brut_est_sous_classe_de_rendu():
    assert issubclass(RenduBrut, agent_chat.Rendu)


def test_rendu_brut_transmet_markdown_brut_sans_boites_ni_ansi(capsys):
    """(a) Aucune chaîne émise ne contient de boîte terminal (╔ ║ ┌ └ │) ni d'ANSI."""
    evenements = []
    patches = appliquer_patches(agent_chat, evenements.append, {})
    etat = agent_chat.Etat([])
    try:
        rendu = agent_chat.Rendu(SortieEvenements(evenements.append), etat)
        for ch in chunks_demo():
            rendu.traiter(ch)
        rendu.terminer()

        # Contrats lus par executer_tour : markdown brut accumulé + code exécuté.
        assert rendu.texte_agent == MARKDOWN
        assert etat.code_execute is True
        assert etat.phase == "attente"
    finally:
        patches["desappliquer"]()

    assert evenements == [
        {"name": "texte_delta", "texte": MARKDOWN},
        {"name": "texte_delta", "texte": "```python\n"},
        {"name": "texte_delta", "texte": "print('salut')\n```\n"},
        {"name": "exec_output", "texte": "salut\n"},
    ]
    for evenement in evenements:
        for valeur in evenement.values():
            if isinstance(valeur, str):
                for boite in ("╔", "║", "┌", "└", "│"):
                    assert boite not in valeur
                assert "\x1b[" not in valeur

    capté = capsys.readouterr()
    assert capté.out == ""
    assert capté.err == ""


def test_throttle_1000_deltas_max_21_emissions_sans_perte(capsys):
    """(b) 1000 deltas en <100 ms → ≤ 21 événements, contenu intégral, ordre conservé."""
    evenements = []
    patches = appliquer_patches(agent_chat, evenements.append, {})
    try:
        rendu = agent_chat.Rendu(SortieEvenements(evenements.append), agent_chat.Etat([]))
        total = "".join(f"delta{i} " for i in range(1000))
        for i in range(1000):
            rendu.traiter({"type": "message", "role": "assistant", "content": f"delta{i} "})
        rendu.terminer()
    finally:
        patches["desappliquer"]()

    deltas = [ev["texte"] for ev in evenements if ev["name"] == "texte_delta"]
    assert len(deltas) <= 21
    assert "".join(deltas) == total
    assert deltas[-1].endswith("delta999 ")

    capté = capsys.readouterr()
    assert capté.out == ""
    assert capté.err == ""


def test_throttle_texte_injectable_purge_et_vide_sans_perte():
    """Minuteur injectable : premier delta immédiat, cumul flushé à la fenêtre, vider() complet."""

    class FauxMinuteur:
        actifs = []

        def __init__(self, periode, action):
            self.action = action
            self.annule = False
            FauxMinuteur.actifs.append(self)

        def start(self):
            pass

        def cancel(self):
            self.annule = True

    FauxMinuteur.actifs = []
    emis = []
    throttle = ThrottleTexte(emis.append, periode=0.05, fabriquer_minuteur=FauxMinuteur)

    throttle.ajouter("a")
    throttle.ajouter("b")
    assert emis == ["a"]                       # 1er delta immédiat, le 2e attend la fenêtre

    FauxMinuteur.actifs[-1].action()           # la fenêtre se ferme : flush du cumulé
    assert emis == ["a", "b"]

    throttle.ajouter("c")
    throttle.vider()
    assert emis == ["a", "b", "c"]             # vider() n'a rien perdu, rien de doublé
    assert FauxMinuteur.actifs[-1].annule      # le minuteur en cours a bien été annulé


def test_desappliquer_restaure_les_4_symboles_par_identite(capsys):
    """(c) desappliquer() rend à agent_chat ses 4 symboles d'origine (identité is)."""
    originaux = (agent_chat.Rendu, agent_chat.proposer_suite,
                 agent_chat.Surveillant, agent_chat.load_coffre)
    patches = appliquer_patches(agent_chat, lambda evenement: None, {})
    try:
        assert agent_chat.Rendu is RenduBrut
        assert agent_chat.Rendu is not originaux[0]
        assert agent_chat.proposer_suite is not originaux[1]
        assert agent_chat.Surveillant is bridge_patches.SurveillantPont
        assert agent_chat.Surveillant is not originaux[2]
        assert agent_chat.load_coffre is not originaux[3]
    finally:
        patches["desappliquer"]()

    assert agent_chat.Rendu is originaux[0]
    assert agent_chat.proposer_suite is originaux[1]
    assert agent_chat.Surveillant is originaux[2]
    assert agent_chat.load_coffre is originaux[3]

    capté = capsys.readouterr()
    assert capté.out == ""
    assert capté.err == ""


def test_proposer_suite_pont_bloque_et_renvoie_la_valeur(capsys):
    """Émet suite_proposee, bloque sur continuer_event, renvoie continuer_valeur (défaut True)."""
    evenements = []
    etat_pont = {}
    patches = appliquer_patches(agent_chat, evenements.append, etat_pont)
    resultat = []
    try:
        etat_pont["continuer_event"] = threading.Event()
        fil = threading.Thread(target=lambda: resultat.append(agent_chat.proposer_suite()))
        fil.start()
        time.sleep(0.1)
        assert fil.is_alive()                                  # bloqué en attendant l'UI
        assert evenements == [{"name": "suite_proposee"}]      # émis avant le blocage

        etat_pont["continuer_valeur"] = True
        etat_pont["continuer_event"].set()
        fil.join(timeout=2.0)
        assert not fil.is_alive()
        assert resultat == [True]
        assert not etat_pont["continuer_event"].is_set()       # consommé : réutilisable au tour suivant

        fil2 = threading.Thread(target=lambda: resultat.append(agent_chat.proposer_suite()))
        fil2.start()
        time.sleep(0.1)
        assert fil2.is_alive()
        etat_pont["continuer_valeur"] = False                  # l'UI a dit « ne pas continuer »
        etat_pont["continuer_event"].set()
        fil2.join(timeout=2.0)
        assert not fil2.is_alive()
        assert resultat == [True, False]

        del etat_pont["continuer_valeur"]                      # sans valeur posée : défaut True
        etat_pont["continuer_event"] = threading.Event()
        fil3 = threading.Thread(target=lambda: resultat.append(agent_chat.proposer_suite()))
        fil3.start()
        time.sleep(0.05)
        etat_pont["continuer_event"].set()
        fil3.join(timeout=2.0)
        assert resultat == [True, False, True]
    finally:
        patches["desappliquer"]()

    capté = capsys.readouterr()
    assert capté.out == ""
    assert capté.err == ""


def test_surveillant_pont_est_un_no_op_inoffensif(capsys):
    patches = appliquer_patches(agent_chat, lambda evenement: None, {})
    try:
        assert agent_chat.Surveillant is bridge_patches.SurveillantPont
        etat = agent_chat.Etat([])
        surveillant = agent_chat.Surveillant(etat)
        surveillant.demarrer()
        surveillant.arreter()
        assert not etat.annule.is_set()        # ne déclenche jamais d'annulation
    finally:
        patches["desappliquer"]()

    capté = capsys.readouterr()
    assert capté.out == ""
    assert capté.err == ""


def test_load_coffre_pont_dechiffre_et_leve_invalidtoken(tmp_path, capsys):
    """Déchiffre via gen_key ; mot de passe faux → InvalidToken ; ni getpass ni sys.exit ni print."""
    from cryptography.fernet import Fernet, InvalidToken

    secrets = {"openrouter_api_key": "sk-test", "deepseek_api_key": ""}
    chemin = tmp_path / "coffre.enc"
    chemin.write_bytes(
        Fernet(agent_chat.gen_key("mot-de-passe")).encrypt(json.dumps(secrets).encode("utf-8")))

    patches = appliquer_patches(agent_chat, lambda evenement: None, {})
    ancien_coffre = agent_chat.COFFRE
    agent_chat.COFFRE = str(chemin)
    try:
        assert agent_chat.load_coffre("mot-de-passe") == secrets
        with pytest.raises(InvalidToken):
            agent_chat.load_coffre("mauvais mot de passe")

        agent_chat.COFFRE = str(tmp_path / "absent.enc")
        with pytest.raises(OSError):           # coffre absent : pas de sys.exit, une exception
            agent_chat.load_coffre("mot-de-passe")
    finally:
        agent_chat.COFFRE = ancien_coffre
        patches["desappliquer"]()

    capté = capsys.readouterr()
    assert capté.out == ""
    assert capté.err == ""
