"""Lot 11f-bis : appel d'outil <invoke> sans balises DSML (deepseek-flash).

Lot 11f-ter (GO propriétaire) : récupération des appels non fermés +
journal appels-incomplets.log. Les balises fermantes sont construites par
concaténation (jamais de littéral fermant dans les sources).
"""
import agent_chat


def _fin(nom):
    return "</" + nom + ">"


_FIN_PARAM = _fin("parameter")
_FIN_INVOKE = _fin("invoke")
_FIN_PARAM_DSML = "</" + "｜DSML｜parameter>"
_FIN_INVOKE_DSML = "</" + "｜DSML｜invoke>"
_LANG_PARAM = '<parameter name="language">python' + _FIN_PARAM


class _Llm:
    execution_instructions = ""

    def __init__(self, morceaux):
        self.morceaux = morceaux

    def completions(self, **_):
        for m in self.morceaux:
            yield {"choices": [{"delta": {"content": m}}]}


def _executer(morceaux):
    params = {"messages": [{"role": "system", "content": "x"}]}
    return list(agent_chat.run_text_llm_corrige(_Llm(morceaux), params))


def test_invoke_sans_dsml_devient_code():
    texte = ('Je lis la page.\n<invoke name="run_code"> ' + _LANG_PARAM + ' '
             '<parameter name="code">print("ok")\n' + _FIN_PARAM + ' ' + _FIN_INVOKE)
    sortie = _executer([texte[i:i + 7] for i in range(0, len(texte), 7)])
    codes = [s for s in sortie if s["type"] == "code"]
    assert codes and codes[0]["content"] == 'print("ok")\n' and codes[0]["format"] == "python"
    assert all("<invoke" not in s["content"] for s in sortie if s["type"] == "message")


def test_dsml_toujours_reconnu():
    texte = ('<｜DSML｜invoke name="run_code"><｜DSML｜parameter name="code">x = 1\n'
             + _FIN_PARAM_DSML + _FIN_INVOKE_DSML)
    codes = [s for s in _executer([texte]) if s["type"] == "code"]
    assert codes and codes[0]["content"] == "x = 1\n"


def test_fence_markdown_inchangee():
    codes = [s for s in _executer(["```python\nprint(1)\n```"]) if s["type"] == "code"]
    assert codes and codes[0]["content"].strip() == "print(1)"


# ── Lot 11f-ter : appels de code incomplets (GO propriétaire) ──────────────
def test_invoke_non_ferme_recupere_le_code(monkeypatch, tmp_path):
    """Balise non fermée -> le code est récupéré et exécuté quand même,
    avec une trace « récupéré » dans le journal."""
    monkeypatch.setattr(agent_chat, "DOSSIER", str(tmp_path))
    texte = ('Je lis la page.\n<invoke name="run_code">'
             '<parameter name="language">python' + _FIN_PARAM +
             '<parameter name="code">print("ok")')
    codes = [s for s in _executer([texte]) if s["type"] == "code"]
    assert codes, "le code non fermé doit être récupéré"
    assert codes[0]["content"] == 'print("ok")\n'
    assert codes[0]["format"] == "python"
    journal = (tmp_path / "appels-incomplets.log").read_text(encoding="utf-8")
    assert "récupéré" in journal and 'print("ok")' in journal


def test_parametre_script_recupere(monkeypatch, tmp_path):
    """Le paramètre peut s'appeler script (pas seulement code)."""
    monkeypatch.setattr(agent_chat, "DOSSIER", str(tmp_path))
    texte = ('<invoke name="run_code">' + _LANG_PARAM +
             '<parameter name="script">x = 2\n' + _FIN_PARAM + _FIN_INVOKE)
    codes = [s for s in _executer([texte]) if s["type"] == "code"]
    assert codes and codes[0]["content"] == "x = 2\n"


def test_sans_parametre_incomplet_et_journal(monkeypatch, tmp_path):
    """Aucun paramètre de code -> message « incomplet » inchangé + une
    ligne « perdu » dans le journal (DOSSIER redirigé vers tmp_path)."""
    monkeypatch.setattr(agent_chat, "DOSSIER", str(tmp_path))
    texte = '<invoke name="run_code">' + _LANG_PARAM
    sortie = _executer([texte])
    assert any(s["type"] == "message" and "Appel de code incomplet" in s["content"]
               for s in sortie)
    journal = (tmp_path / "appels-incomplets.log").read_text(encoding="utf-8")
    assert "perdu" in journal and "run_code" in journal
