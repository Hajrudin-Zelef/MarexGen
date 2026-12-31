"""Mode Chat sans modes d'emploi inutiles : rien ne se perd, l'Agent ne bouge pas."""
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "src"))

import bridge  # noqa: E402
from tests.test_classeur import (FauxInterpreter, Pont, authentifier,  # noqa: E402
                                 config_app, send)


class Modele(FauxInterpreter):
    """Garde le message système reçu à chaque appel, réponse en petits morceaux."""

    def __init__(self, reponses=None, code=()):
        super().__init__(reponses)
        self.systemes, self.code = [], code

    def chat(self, texte, display=False, stream=True):
        self.systemes.append(self.system_message)
        self.messages.append({"role": "user", "type": "message", "content": texte})
        reponse = self.reponses.get(texte, ["bien reçu"])
        reponse = reponse.pop(0) if len(reponse) > 1 else reponse[0]
        base = {"role": "assistant", "type": "message"}
        yield {**base, "start": True}
        for i in range(0, len(reponse), 3):
            yield {**base, "content": reponse[i:i + 3]}
        self.messages.append({**base, "content": reponse})
        yield {**base, "end": True}
        if texte in self.code:
            self.messages.append({"role": "assistant", "type": "code", "content": "1"})
            yield {"role": "assistant", "type": "code", "format": "python", "start": True}
            self.systemes.append(self.system_message)
            yield {"role": "assistant", "type": "code", "format": "python", "end": True}


def ouvrir(tmp_path, mode="chat", **options):
    modele = Modele(**options)
    p = Pont(tmp_path / "sessions", dossier_app=config_app(tmp_path),
             interpreter=modele, classeur_appel_modele=lambda m: '{"notes": []}')
    p.demarrer()
    authentifier(p)
    p.push({"name": "settings_set", "id": 90, "cle": "mode_agent", "valeur": mode})
    p.reponse(90)
    return p, modele


def outils(systeme):
    return [l for l in systeme.split("\n")
            if l.startswith("- ") and l[2:].startswith(bridge._CONSIGNES_OUTILS)]


def affiche(p):
    return repr(p.evenements())


def test_simple_conversation_allegee(tmp_path):
    p, modele = ouvrir(tmp_path)
    send(p, "Bonjour, explique le RAID 5", 2)
    allege = modele.systemes[0]
    assert outils(allege) == []
    assert allege.endswith(bridge.CONSIGNE_OUTILS_A_LA_DEMANDE)
    for garde in ("SÉCURITÉ", "VIE PRIVÉE ET LOI", "CONTENU INTERDIT", "ACTION SENSIBLE",
                  "CARACTÈRE", "MODE CHAT", "DOCUMENTS PRO", "CARTES chiffres",
                  "CARTES comparaison — ordre", "ÉMOJIS", "TÂCHES", "RÉPONSES"):
        assert f"- {garde}" in allege, garde
    # Commence par « ACTION demandée » mais porte aussi la mise en forme.
    assert bridge.CONSIGNE_FORMAT_REPONSE in allege
    p.fermer()


def test_agent_inchange(tmp_path):
    p, modele = ouvrir(tmp_path, mode="agent")
    send(p, "Bonjour, explique le RAID 5", 2)
    assert outils(modele.systemes[0])
    assert bridge.MARQUE_OUTILS not in modele.systemes[0]
    p.fermer()


@pytest.mark.parametrize("texte", [
    "Cherche le prix d'un onduleur", "Ouvre la calculatrice", "Quel est l'état de mon PC ?",
    "Lis https://exemple.com", "Quelles sont les actualités ?", "Rappelle-moi lundi",
    "Compare ces deux modèles", "Que disent mes documents ?"])
def test_demande_a_outils_recoit_tout_du_premier_coup(tmp_path, texte):
    p, modele = ouvrir(tmp_path)
    send(p, texte, 2)
    assert outils(modele.systemes[0])
    assert bridge.MARQUE_OUTILS not in modele.systemes[0]
    p.fermer()


@pytest.mark.parametrize("marque", ["[[OUTILS]]", "🔎 [[OUTILS]]", "\n[[OUTILS]] "])
def test_marque_rend_les_outils_sans_rien_afficher(tmp_path, marque):
    question = "Qui dirige cette entreprise ?"
    p, modele = ouvrir(tmp_path, reponses={question: [marque, "Voici la réponse."]})
    _, depuis = send(p, question, 2)
    assert len(modele.systemes) == 2
    assert outils(modele.systemes[1])
    assert "OUTILS]]" not in affiche(p)
    assert [m["content"] for m in modele.messages] == [question, "Voici la réponse."]
    # La suite de cette discussion garde ses outils, sans deuxième appel.
    send(p, "Et depuis quand ?", 3, depuis=depuis)
    assert len(modele.systemes) == 3 and outils(modele.systemes[2])
    p.fermer()


def test_message_complet_rendu_a_l_octet_pres(tmp_path):
    question = "Qui dirige cette entreprise ?"
    p, modele = ouvrir(tmp_path, reponses={question: ["[[OUTILS]]", "ok"]})
    send(p, question, 2)
    allege, complet = modele.systemes
    retires = outils(complet)
    attendu = "\n".join(l for l in complet.split("\n") if l not in retires)
    assert allege == attendu + "\n\n" + bridge.CONSIGNE_OUTILS_A_LA_DEMANDE
    p.fermer()


def test_bloc_de_code_rend_aussi_les_outils(tmp_path):
    question = "Combien font 17 % de 48 215 ?"
    p, modele = ouvrir(tmp_path, code=(question,))
    send(p, question, 2)
    assert not outils(modele.systemes[0]) and outils(modele.systemes[1])
    p.fermer()


def test_reponse_courte_ou_entre_crochets_jamais_avalee(tmp_path):
    p, modele = ouvrir(tmp_path, reponses={
        "Réponds par un mot": ["[ok]"], "Un émoji seulement": ["👍"]})
    _, depuis = send(p, "Réponds par un mot", 2)
    send(p, "Un émoji seulement", 3, depuis=depuis)
    assert "[ok]" in affiche(p).replace("', '", "") or "[ok]" in modele.messages[1]["content"]
    recus = [bridge.separer_marque(x) for x in ("[", "[[OUT", "[ok]", "👍", "Bonjour")]
    assert recus == ["attendre", "attendre", "texte", "attendre", "texte"]
    p.fermer()
