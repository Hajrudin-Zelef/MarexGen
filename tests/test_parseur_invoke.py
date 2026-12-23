"""Lot 11f-bis : appel d'outil <invoke> sans balises DSML (deepseek-flash)."""
import agent_chat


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
    texte = ('Je lis la page.\n<invoke name="run_code"> <parameter name="language">python</parameter> '
             '<parameter name="code">print("ok")\n</parameter> </invoke>')
    sortie = _executer([texte[i:i + 7] for i in range(0, len(texte), 7)])
    codes = [s for s in sortie if s["type"] == "code"]
    assert codes and codes[0]["content"] == 'print("ok")\n' and codes[0]["format"] == "python"
    assert all("<invoke" not in s["content"] for s in sortie if s["type"] == "message")


def test_dsml_toujours_reconnu():
    texte = ('<｜DSML｜invoke name="run_code"><｜DSML｜parameter name="code">x = 1\n'
             '</｜DSML｜parameter></｜DSML｜invoke>')
    codes = [s for s in _executer([texte]) if s["type"] == "code"]
    assert codes and codes[0]["content"] == "x = 1\n"


def test_fence_markdown_inchangee():
    codes = [s for s in _executer(["```python\nprint(1)\n```"]) if s["type"] == "code"]
    assert codes and codes[0]["content"].strip() == "print(1)"
