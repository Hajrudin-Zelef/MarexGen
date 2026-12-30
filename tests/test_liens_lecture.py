"""Liens du jour : SAM lit l'état, ne marque jamais ; phrase du matin."""

import json
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import bridge_resume
import liens_jour
import pytest


def _dossier(tmp_path, jours):
    dossier = tmp_path / "actualites"
    dossier.mkdir()
    (dossier / "etat-liens.json").write_text(
        json.dumps({"jours": jours, "notees": {}}), encoding="utf-8")
    return str(tmp_path)


def test_reste_a_envoyer(tmp_path):
    dossier = _dossier(tmp_path, {
        "2027-01-03": [{"envoye": False}, {"envoye": True}],
        "2027-01-04": [{"envoye": False}],
        "2027-01-05": [{"envoye": True}],
    })
    jours, articles, detail = liens_jour.reste_a_envoyer(dossier)
    assert (jours, articles) == (2, 2)
    assert "2 jours" in liens_jour.phrase_reste(dossier)


def test_rien_a_envoyer(tmp_path):
    dossier = _dossier(tmp_path, {"2027-01-04": [{"envoye": True}]})
    assert "Rien à envoyer" in liens_jour.phrase_reste(dossier)


def test_marquer_refuse_dans_la_fonction(tmp_path):
    dossier = _dossier(tmp_path, {"2027-01-04": [{"envoye": False}]})
    with pytest.raises(PermissionError):
        liens_jour.marquer_envoye(dossier, "2027-01-04")
    # Rien n'a bougé.
    assert liens_jour.reste_a_envoyer(dossier)[1] == 1
    assert liens_jour.main(["marquer-envoye", "--dossier", dossier]) == 1


def test_phrase_oubli_veille(tmp_path):
    dossier = _dossier(tmp_path, {
        "2027-01-04": [{"envoye": False}, {"envoye": False}],
        "2027-01-05": [{"envoye": False}],
    })
    maintenant = datetime(2027, 1, 5, 8, 0)
    phrase = bridge_resume.phrase_liens_oublies(dossier, maintenant)
    assert "1 jour de liens à envoyer (2 articles)" in phrase


def test_phrase_oubli_rien_si_aujourdhui_seulement(tmp_path):
    dossier = _dossier(tmp_path, {"2027-01-05": [{"envoye": False}]})
    assert bridge_resume.phrase_liens_oublies(
        dossier, datetime(2027, 1, 5, 8, 0)) == ""


def test_traduire_apres_stop_et_reflexion_separee():
    import threading
    from types import SimpleNamespace as N
    import bridge
    reponses = []
    pont = N(module_allume=lambda _n: True, authentifie=True, etat=N(annule=threading.Event()),
             etat_pont={"raisonnement_tour": {"texte": "a"}},
             repondre=lambda c, n=None, **k: reponses.append((n, k)))
    pont.etat.annule.set()

    def completions(messages, stream):
        assert not pont.etat.annule.is_set()
        assert "raisonnement_tour" not in pont.etat_pont
        for t in ("[[1]]\n", "Bonjour"):
            yield N(choices=[N(delta=N(content=t))])
    pont.interpreter = N(llm=N(completions=completions))
    bridge.Pont.commande_traduire(pont, {"texte": "[[1]]\nHello"})
    assert reponses == [(None, {"traduction": "[[1]]\nBonjour"})]
    assert pont.etat_pont["raisonnement_tour"] == {"texte": "a"}

    def annule(messages, stream):
        raise KeyboardInterrupt
    pont.interpreter = N(llm=N(completions=annule))
    bridge.Pont.commande_traduire(pont, {"texte": "x"})
    assert reponses[-1][0] == "erreur"


def test_origine_article(tmp_path):
    from types import SimpleNamespace as N
    import bridge
    (tmp_path / "a.md").write_text(
        "# T\n\nTitre : T\nSource : Site\nDate de publication : 2027-01-04\n",
        encoding="utf-8")
    pont = N(corpus_dossier=lambda: str(tmp_path))
    assert bridge.Pont.origine_article(pont, "a.md") == " (Site, 2027-01-04)"
    assert bridge.Pont.origine_article(pont, "absent.md") == ""
