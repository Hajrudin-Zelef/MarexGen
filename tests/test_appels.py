"""Lot 14k-quater : appels de code mal formés de deepseek-flash (textes réels du journal)."""
import os
import sys

import pytest

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "src"))

import agent_chat  # noqa: E402
from bridge_appels import INCOMPLET, avec_reprise, recuperer  # noqa: E402
from bridge_patches import appliquer_patches  # noqa: E402

D = "｜｜DSML｜｜ "
DEBUT = "<" + D + "calls>\n"
FIN = "\n</" + D + "parameter>\n</" + D + "invoke>\n</" + D + "calls>"
VIDE = DEBUT + "<" + D + 'invoke name="codes"></' + D + "parameter>\n"
FENCE = (DEBUT + "<" + D + 'invoke name="code">\n```python\n# Étape : Ouvre GitHub\n'
         "print('github')\n```\n</invoke>")
DIRECT = DEBUT + "<" + D + 'invoke name="python">\nfor i in range(2):\n    print(i)\n' + FIN


@pytest.fixture(autouse=True)
def _journal(monkeypatch, tmp_path):
    monkeypatch.setattr(agent_chat, "DOSSIER", str(tmp_path))


class _Llm:
    execution_instructions = "consigne"

    def __init__(self, *reponses):
        self.reponses, self.appels = list(reponses), []

    def completions(self, **params):
        self.appels.append(params["messages"])
        texte = self.reponses.pop(0)
        for i in range(0, len(texte), 7):
            yield {"choices": [{"delta": {"content": texte[i:i + 7]}}]}


def _tour(*reponses, arret=lambda: False):
    llm = _Llm(*reponses)
    params = {"messages": [{"role": "system", "content": "x"}, {"role": "user", "content": "y"}]}
    sorties = list(avec_reprise(agent_chat.run_text_llm_corrige, arret)(llm, params))
    codes = [s for s in sorties if s["type"] == "code"]
    texte = "".join(s["content"] for s in sorties if s["type"] == "message")
    return llm, codes, texte


def test_fence_dans_invoke_recuperee_sans_relance():
    llm, codes, texte = _tour("J'ouvre GitHub.\n" + FENCE)
    assert codes == [{"type": "code", "format": "python",
                      "content": "# Étape : Ouvre GitHub\nprint('github')\n"}]
    assert INCOMPLET not in texte and "J'ouvre GitHub." in texte and len(llm.appels) == 1


def test_code_direct_dans_invoke_recupere():
    llm, codes, _ = _tour(DIRECT)
    assert codes[0]["content"] == "for i in range(2):\n    print(i)\n" and len(llm.appels) == 1


def test_appel_vide_relance_une_fois():
    llm, codes, texte = _tour("Je cherche.\n" + VIDE, "```python\nprint(1)\n```")
    assert "".join(c["content"] for c in codes).strip() == "print(1)"
    assert INCOMPLET not in texte and len(llm.appels) == 2
    relance = llm.appels[1]
    assert relance[-2] == {"role": "assistant", "content": "Je cherche."}
    assert "mal formé" in relance[-1]["content"]
    # La consigne du parseur n'est ajoutée qu'une fois au premier message.
    assert relance[0]["content"] == llm.appels[0][0]["content"]


def test_deux_echecs_puis_message_habituel():
    llm, codes, texte = _tour(VIDE, VIDE)
    assert not codes and texte.count(INCOMPLET) == 1 and len(llm.appels) == 2


def test_stop_ni_relance_ni_code():
    for brut in (VIDE, FENCE):
        llm, codes, _ = _tour(brut, arret=lambda: True)
        assert not codes and len(llm.appels) == 1


@pytest.mark.parametrize("brut", [
    DEBUT + "<" + D + 'invoke name="python">\nprint(1)\nshutil.rm',       # flux coupé
    DEBUT + "<" + D + 'invoke name="code">\n```python\nprint(1)\n',       # fence ouverte
    DEBUT + "<" + D + 'invoke name="code">\n```python\nprint(1)' + FIN,   # fence jamais fermée
    DEBUT + "<" + D + 'invoke name="python">\nJe vais ouvrir GitHub' + FIN,  # phrase
    DEBUT + "<" + D + 'invoke name="browse">\nprint(1)' + FIN,            # outil inconnu
    DEBUT + "<" + D + 'invoke name="code">\n```json\n{}\n```' + FIN,      # pas du code
    VIDE, "", "texte",
])
def test_douteux_jamais_execute(brut):
    assert recuperer(brut) is None


def test_reponses_normales_inchangees():
    for brut in ("Bonjour.", "```python\nprint(1)\n```"):
        attendu = list(agent_chat.run_text_llm_corrige(
            _Llm(brut), {"messages": [{"role": "system", "content": "x"}]}))
        obtenu = list(avec_reprise(agent_chat.run_text_llm_corrige)(
            _Llm(brut), {"messages": [{"role": "system", "content": "x"}]}))
        assert obtenu == attendu


def test_pose_par_le_pont_et_restaure():
    original = agent_chat.run_text_llm_corrige
    patches = appliquer_patches(agent_chat, lambda _: None, {})
    try:
        assert agent_chat.run_text_llm_corrige is not original
    finally:
        patches["desappliquer"]()
    assert agent_chat.run_text_llm_corrige is original
