"""Moteur agent_chat : calcul des messages en une passe + durée maximale
d'un tour (budget d'essais des modèles). Aucun appel réseau : litellm
factice injecté dans sys.modules."""

import sys
import time
import types
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

import agent_chat


# ── ajuster_messages : taille calculée une seule fois ────────────────────
def _conversation(nb):
    msgs = [{"role": "system", "content": "système " * 50}]
    for i in range(nb):
        msgs.append({"role": "user", "content": f"question {i} " + "x" * 400})
        msgs.append({"role": "assistant", "content": f"réponse {i} " + "y" * 400})
    msgs.append({"role": "user", "content": "dernière question"})
    return msgs


def test_ajuster_longue_conversation_sans_recalcul(monkeypatch):
    """Sur une longue conversation, estimer_tokens n'est pas rappelé à
    chaque message retiré : le total est tenu par soustraction."""
    appels = []
    vrai = agent_chat.estimer_tokens
    monkeypatch.setattr(agent_chat, "estimer_tokens",
                        lambda m: appels.append(1) or vrai(m))

    msgs = _conversation(2000)
    resultat = agent_chat.ajuster_messages(msgs, budget=2000)

    assert appels == []  # aucun recalcul global pendant les retraits
    assert vrai(resultat) <= 2000 or len(resultat) <= 4
    assert resultat[0]["role"] == "system"
    assert resultat[-1]["content"] == "dernière question"
    assert any("début de la conversation a été retiré" in str(m.get("content"))
               for m in resultat)
    # L'historique d'origine n'est pas touché.
    assert len(msgs) == 4002


def test_ajuster_petit_historique_inchange():
    msgs = [{"role": "system", "content": "s"},
            {"role": "user", "content": "bonjour"}]
    assert agent_chat.ajuster_messages(msgs, budget=10000) == msgs


def test_ajuster_raccourcit_gros_anciens_contenus():
    msgs = [{"role": "system", "content": "s"}]
    msgs += [{"role": "assistant", "content": "z" * 5000} for _ in range(6)]
    msgs += [{"role": "user", "content": f"q{i}"} for i in range(4)]
    resultat = agent_chat.ajuster_messages(msgs, budget=3000)
    assert agent_chat.estimer_tokens(resultat) <= 3000
    assert all(len(str(m["content"])) <= 1600 for m in resultat[1:5])


# ── durée maximale d'un tour ─────────────────────────────────────────────
def _etat_et_sortie(nb_slots):
    slots = [agent_chat.Slot(f"modele-{i}", f"faux/modele-{i}", "Faux", "sk-test")
             for i in range(nb_slots)]
    for slot in slots:
        slot.fenetre = 128000  # pas de recherche de fenêtre via litellm
    return agent_chat.Etat(slots), agent_chat.Sortie()


def _litellm_factice(monkeypatch, completion):
    faux = types.ModuleType("litellm")
    faux.completion = completion
    faux.drop_params = False
    monkeypatch.setitem(sys.modules, "litellm", faux)
    return faux


def test_tour_arrete_au_budget_sans_reponse(monkeypatch):
    """Modèles qui échouent lentement un par un : arrêt au budget avec un
    message clair, sans essayer toute la chaîne."""
    monkeypatch.setattr(agent_chat, "BUDGET_REPONSE_TOUR", 0.15)
    appels = []

    def completion(**params):
        appels.append(params["model"])
        time.sleep(0.05)
        raise Exception("timeout")

    _litellm_factice(monkeypatch, completion)
    etat, sortie = _etat_et_sortie(10)
    completions = agent_chat.fabriquer_completions(etat, sortie)

    with pytest.raises(agent_chat.AucunModele) as exc:
        list(completions(messages=[{"role": "user", "content": "bonjour"}]))
    assert "délai maximal du tour" in str(exc.value)
    assert len(appels) < 10  # la chaîne entière n'a pas été essayée


def test_tour_modele_muet_coupe_a_lecheance(monkeypatch):
    """Un seul modèle qui ne dit rien : l'attente du premier token est
    coupée à l'échéance du tour, pas au délai habituel."""
    monkeypatch.setattr(agent_chat, "BUDGET_REPONSE_TOUR", 0.3)

    def completion(**params):
        time.sleep(2.0)
        yield {"choices": [{"delta": {"content": "trop tard"}}]}

    _litellm_factice(monkeypatch, completion)
    etat, sortie = _etat_et_sortie(3)
    completions = agent_chat.fabriquer_completions(etat, sortie)

    debut = time.time()
    with pytest.raises(agent_chat.AucunModele) as exc:
        list(completions(messages=[{"role": "user", "content": "bonjour"}]))
    assert time.time() - debut < 1.5
    assert "délai maximal du tour" in str(exc.value)
