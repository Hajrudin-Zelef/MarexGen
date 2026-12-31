"""Tests des patches terminal → événements du pont MarexGen (bridge_patches)."""

import json
import sys
import threading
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


class FauxMinuteur:
    """Minuteur factice : start() ne fait rien ; le test déclenche action() manuellement."""

    actifs = []

    def __init__(self, periode, action):
        self.action = action
        self.annule = False
        FauxMinuteur.actifs.append(self)

    def start(self):
        pass

    def cancel(self):
        self.annule = True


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

    assert evenements[-1] == {"name": "exec_output", "texte": "salut\n"}
    # La fence d'ouverture part paresseusement (au premier contenu) : selon le rythme
    # réel elle forme un delta séparé ou est fusionnée au flush de fermer — le contenu
    # concaténé, lui, est déterministe (aucune perte, ordre conservé).
    deltas = [ev["texte"] for ev in evenements if ev["name"] == "texte_delta"]
    assert deltas and deltas[0] == MARKDOWN
    assert "".join(deltas) == MARKDOWN + "```python\nprint('salut')\n```\n"
    assert [ev for ev in evenements if ev["name"] != "texte_delta"] == [
        {"name": "exec_output", "texte": "salut\n"}]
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
    emis = []
    FauxMinuteur.actifs = []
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


def test_throttle_flux_soutenu_au_plus_une_emission_par_fenetre():
    """Régression (Important 1) : en arrivées continues, une émission immédiate n'a lieu
    que si la dernière date d'au moins periode — l'immédiat initial puis exactement un
    flush par fenêtre (jamais 2 émissions à moins de 50 ms d'intervalle, borne ~20/s)."""
    horloge = [0.0]
    emis = []
    FauxMinuteur.actifs = []
    throttle = ThrottleTexte(emis.append, periode=0.05, fabriquer_minuteur=FauxMinuteur,
                             horloge=lambda: horloge[0])

    throttle.ajouter("a")                      # t=0 : immédiat (première émission)
    assert emis == ["a"]
    throttle.ajouter("b")                      # t=0 : dans la fenêtre → tampon
    horloge[0] = 0.05
    FauxMinuteur.actifs[-1].action()           # fenêtre 1 : flush du cumulé
    assert emis == ["a", "b"]

    horloge[0] = 0.06                          # 10 ms après la dernière émission
    throttle.ajouter("c")
    assert emis == ["a", "b"]                  # PAS d'immédiat (régression) : fenêtre 2
    horloge[0] = 0.11
    FauxMinuteur.actifs[-1].action()
    assert emis == ["a", "b", "c"]

    horloge[0] = 0.12
    throttle.ajouter("d")
    assert emis == ["a", "b", "c"]             # pas d'immédiat : fenêtre 3
    horloge[0] = 0.17
    FauxMinuteur.actifs[-1].action()
    assert emis == ["a", "b", "c", "d"]

    # 3 fenêtres consécutives → 1 immédiat initial + 1 flush par fenêtre, sans perte.
    assert len(emis) == 4
    assert "".join(emis) == "abcd"


def test_throttle_annule_ferme_sans_flush_et_bloque_apres_coup():
    """Régression (Minor 2) : annuler() jette le tampon, annule le minuteur ; plus aucune
    émission après coup ; desappliquer() ferme les throttles restants (pas d'orphelin)."""
    emis = []
    FauxMinuteur.actifs = []
    throttle = ThrottleTexte(emis.append, periode=0.05, fabriquer_minuteur=FauxMinuteur)

    throttle.ajouter("a")                      # immédiat
    throttle.ajouter("b")                      # en attente de la fenêtre
    throttle.annuler()
    assert FauxMinuteur.actifs[-1].annule      # minuteur annulé
    FauxMinuteur.actifs[-1].action()           # un déclenchement tardif ne flushe rien
    throttle.ajouter("c")                      # fermé : plus rien n'est émis
    assert emis == ["a"]

    # Même fermeture sûre via desappliquer() sur un throttle encore vivant du pont.
    evenements = []
    patches = appliquer_patches(agent_chat, evenements.append, {})
    rendu = agent_chat.Rendu(SortieEvenements(evenements.append), agent_chat.Etat([]))
    rendu.traiter({"type": "message", "role": "assistant", "start": True})
    rendu.traiter({"type": "message", "role": "assistant", "content": "en vol"})
    rendu.traiter({"type": "message", "role": "assistant", "content": "suite"})
    minuteur = rendu.delta_texte._minuteur     # réel, en attente de fenêtre
    assert minuteur is not None
    patches["desappliquer"]()
    assert minuteur.finished.is_set()          # annulé : jamais de flush tardif
    rendu.traiter({"type": "message", "role": "assistant", "content": "après"})
    assert evenements == [{"name": "texte_delta", "texte": "en vol"}]


def test_bloc_code_jamais_alimente_sans_fence_orpheline(capsys):
    """Régression (Minor 1) : bloc code ouvert puis fermé sans contenu (ou contenu blanc)
    → aucune fence émise (pas de bloc de code vide côté frontend)."""
    evenements = []
    patches = appliquer_patches(agent_chat, evenements.append, {})
    try:
        etat = agent_chat.Etat([])
        rendu = agent_chat.Rendu(SortieEvenements(evenements.append), etat)
        rendu.traiter({"type": "code", "format": "python", "start": True})
        rendu.traiter({"type": "code", "format": "python", "content": ""})
        rendu.traiter({"type": "code", "format": "python", "content": "\n\n"})
        rendu.traiter({"type": "code", "format": "python", "end": True})
        assert evenements == []                # ni fence d'ouverture, ni clôture orpheline

        # bloc ensuite réellement alimenté : une ouverture + la clôture, rien de plus
        rendu.traiter({"type": "code", "format": "python", "start": True})
        rendu.traiter({"type": "code", "format": "python", "content": "x = 1"})
        rendu.traiter({"type": "code", "format": "python", "end": True})
        rendu.terminer()
        assert etat.code_execute is True
        deltas = [ev["texte"] for ev in evenements if ev["name"] == "texte_delta"]
        assert deltas
        assert "".join(deltas) == "```python\nx = 1\n```\n"
        assert all(ev["name"] == "texte_delta" for ev in evenements)
    finally:
        patches["desappliquer"]()

    capté = capsys.readouterr()
    assert capté.out == ""
    assert capté.err == ""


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


def test_appliquer_patches_sert_le_deepseek_1214_openrouter(capsys):
    """(d) Le pont sert le modèle OpenRouter V4.1 Flash 1214 sans toucher
    à agent_chat.py : liste remplace l'ancien slug, tarif complété,
    desappliquer() restaure l'état d'origine à l'octet près."""
    liste_avant = agent_chat.OPENROUTER_MODELES
    prix_avant = dict(agent_chat.PRIX)

    patches = appliquer_patches(agent_chat, lambda evenement: None, {})
    try:
        assert "deepseek/deepseek-v4.1-flash-1214" in agent_chat.OPENROUTER_MODELES
        assert "deepseek/deepseek-v4.1-flash" not in agent_chat.OPENROUTER_MODELES
        assert "deepseek/deepseek-flash-latest" in agent_chat.OPENROUTER_MODELES   # secours conservé
        assert agent_chat.PRIX["deepseek/deepseek-v4.1-flash-1214"] == (0.034, 0.009, 0.46)
        assert agent_chat.PRIX["~deepseek/deepseek-flash-latest"] == (0.034, 0.009, 0.46)
    finally:
        patches["desappliquer"]()

    assert agent_chat.OPENROUTER_MODELES == liste_avant
    assert agent_chat.PRIX == prix_avant

    capté = capsys.readouterr()
    assert capté.out == ""
    assert capté.err == ""


def test_proposer_suite_pont_bloque_et_renvoie_la_valeur(capsys):
    """Émet suite_proposee, bloque sur continuer_event, renvoie continuer_valeur (défaut True)."""
    evenements = []
    etat_pont = {}
    emis_suite = threading.Event()             # posé par l'émetteur testé (pas de sleep)

    def capter(evenement):
        evenements.append(evenement)
        if evenement["name"] == "suite_proposee":
            emis_suite.set()

    patches = appliquer_patches(agent_chat, capter, etat_pont)
    resultat = []
    try:
        etat_pont["continuer_event"] = threading.Event()
        fil = threading.Thread(target=lambda: resultat.append(agent_chat.proposer_suite()))
        fil.start()
        assert emis_suite.wait(timeout=2.0)    # suite_proposee émis avant le blocage
        assert fil.is_alive()                  # bloqué : l'événement n'est pas encore posé
        assert evenements == [{"name": "suite_proposee"}]

        etat_pont["continuer_valeur"] = True
        etat_pont["continuer_event"].set()
        fil.join(timeout=2.0)
        assert not fil.is_alive()
        assert resultat == [True]
        assert not etat_pont["continuer_event"].is_set()   # consommé : réutilisable au tour suivant

        fil2 = threading.Thread(target=lambda: resultat.append(agent_chat.proposer_suite()))
        fil2.start()
        assert emis_suite.wait(timeout=2.0)
        assert fil2.is_alive()
        etat_pont["continuer_valeur"] = False  # l'UI a dit « ne pas continuer »
        etat_pont["continuer_event"].set()
        fil2.join(timeout=2.0)
        assert not fil2.is_alive()
        assert resultat == [True, False]

        del etat_pont["continuer_valeur"]      # sans valeur posée : défaut True
        etat_pont["continuer_event"] = threading.Event()
        fil3 = threading.Thread(target=lambda: resultat.append(agent_chat.proposer_suite()))
        fil3.start()
        assert emis_suite.wait(timeout=2.0)
        etat_pont["continuer_event"].set()
        fil3.join(timeout=2.0)
        assert not fil3.is_alive()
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


def test_load_coffre_pont_lit_le_format_v2(tmp_path, capsys):
    """Lot D : le pont déchiffre un coffre v2 (scrypt + sel) comme un v1 —
    sans getpass ni sys.exit ni print, mauvais mot de passe → InvalidToken."""
    from cryptography.fernet import InvalidToken
    from bridge_coffre import chiffrer_coffre

    secrets = {"app_password": "op", "deepseek_api_key": "sk-test"}
    chemin = tmp_path / "coffre.enc"
    chemin.write_bytes(chiffrer_coffre(secrets, "mot-de-passe"))

    ancien_coffre = agent_chat.COFFRE
    agent_chat.COFFRE = str(chemin)
    patches = appliquer_patches(agent_chat, lambda evenement: None, {})
    try:
        assert agent_chat.load_coffre("mot-de-passe") == secrets
        with pytest.raises(InvalidToken):
            agent_chat.load_coffre("mauvais mot de passe")
    finally:
        agent_chat.COFFRE = ancien_coffre
        patches["desappliquer"]()
    assert capsys.readouterr().out == ""



def test_exec_output_geant_tronque_a_64_ko(capsys):
    """Lot stabilité : un exec_output > 64 Ko est coupé à 64 Ko + suffixe
    explicite (le throttle 20/s, lui, ne change pas)."""
    from bridge_protocol import SUFFIXE_TRONCATURE, TEXTE_EVENEMENT_MAX

    evenements = []
    patches = appliquer_patches(agent_chat, evenements.append, {})
    try:
        rendu = agent_chat.Rendu(SortieEvenements(evenements.append),
                                 agent_chat.Etat([]))
        rendu.traiter({"type": "console", "format": "output", "start": True})
        rendu.traiter({"type": "console", "format": "output",
                       "content": "y" * (TEXTE_EVENEMENT_MAX + 5000)})
        rendu.traiter({"type": "console", "format": "output", "end": True})
        rendu.terminer()
    finally:
        patches["desappliquer"]()

    sorties = [ev["texte"] for ev in evenements if ev["name"] == "exec_output"]
    assert sorties == ["y" * TEXTE_EVENEMENT_MAX + SUFFIXE_TRONCATURE]
    assert capsys.readouterr().out == ""


def test_proposer_suite_delai_expire_renvoie_false(monkeypatch, capsys):
    """Lot stabilité : sans réponse « continuer ? » dans le délai, retour
    False (jamais un blocage sans fin) et événement attente_expiree émis
    pour que l'UI ferme ses boutons."""
    monkeypatch.setattr(bridge_patches, "DELAI_CONTINUER", 0.2)
    evenements = []
    etat_pont = {"continuer_event": threading.Event()}
    patches = appliquer_patches(agent_chat, evenements.append, etat_pont)
    try:
        assert agent_chat.proposer_suite() is False
    finally:
        patches["desappliquer"]()

    assert evenements == [
        {"name": "suite_proposee"},
        {"name": "attente_expiree", "genre": "suite"},
    ]
    assert capsys.readouterr().out == ""


def test_proposer_suite_ignore_un_continuer_tardif(monkeypatch, capsys):
    """Un « continuer » reçu après expiration ne doit pas valider la suite
    suivante sans que l'utilisateur l'ait vue."""
    monkeypatch.setattr(bridge_patches, "DELAI_CONTINUER", 0.2)
    evenements = []
    evenement = threading.Event()
    etat_pont = {"continuer_event": evenement}
    patches = appliquer_patches(agent_chat, evenements.append, etat_pont)
    try:
        assert agent_chat.proposer_suite() is False      # expire
        etat_pont["continuer_valeur"] = True              # clic tardif
        evenement.set()
        assert agent_chat.proposer_suite() is False      # doit réexpirer
    finally:
        patches["desappliquer"]()
    assert [e["name"] for e in evenements].count("attente_expiree") == 2
    assert capsys.readouterr().out == ""
