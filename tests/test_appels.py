"""Lot 14k-quater : appels de code mal formés de deepseek-flash (textes réels du journal)."""
import os
import sys

import pytest

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "src"))

import agent_chat  # noqa: E402
from bridge_appels import ABANDON, INCOMPLET, avec_reprise, recuperer, recuperer_html  # noqa: E402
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

    def __init__(self, *reponses, taille=7):
        self.reponses, self.appels, self.taille = list(reponses), [], taille

    def completions(self, **params):
        self.appels.append(params["messages"])
        texte = self.reponses.pop(0)
        for i in range(0, len(texte), self.taille):
            yield {"choices": [{"delta": {"content": texte[i:i + self.taille]}}]}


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


def test_trois_echecs_puis_phrase_simple():
    llm, codes, texte = _tour(VIDE, VIDE, VIDE)
    assert not codes and texte == ABANDON and len(llm.appels) == 3
    assert INCOMPLET not in texte and ".py" not in texte


def test_relance_commentee_au_lieu_du_code():
    """Vu sur un PC neuf : « le format du bloc était mauvais, je relance ? »."""
    excuse = "⚠️ Le format du bloc était mauvais, l'outil n'a rien lancé. Je relance maintenant ?"
    llm, codes, texte = _tour(VIDE, excuse, "```python\nprint(2)\n```")
    assert "".join(c["content"] for c in codes).strip() == "print(2)"
    assert "relance" not in texte and len(llm.appels) == 3


def test_vraie_reponse_apres_relance_gardee():
    llm, codes, texte = _tour(VIDE, "La capitale est Yamoussoukro.")
    assert not codes and texte == "La capitale est Yamoussoukro." and len(llm.appels) == 2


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
    # Lot 17-bis : un bloc python sans # Étape est retenu jusqu'à sa
    # fermeture (décision montrer/exécuter) : le découpage en morceaux peut
    # changer, pas le contenu total ni le format.
    def fusion(sorties):
        fusionnees = []
        for s in sorties:
            if fusionnees and fusionnees[-1]["type"] == s["type"] \
                    and fusionnees[-1].get("format") == s.get("format"):
                fusionnees[-1] = dict(fusionnees[-1],
                                      content=fusionnees[-1]["content"] + s["content"])
            else:
                fusionnees.append(dict(s))
        return fusionnees

    for brut in ("Bonjour.", "```python\nprint(1)\n```"):
        attendu = list(agent_chat.run_text_llm_corrige(
            _Llm(brut), {"messages": [{"role": "system", "content": "x"}]}))
        obtenu = list(avec_reprise(agent_chat.run_text_llm_corrige)(
            _Llm(brut), {"messages": [{"role": "system", "content": "x"}]}))
        assert fusion(obtenu) == fusion(attendu)


CODE_HTML = "# Étape : Cherche le clip\nimport subprocess\nprint(1 &lt; 2, r[-1500:])\n"
HTML = '<blockquote> </blockquote>\n<pre><code class="language-python">' + CODE_HTML + "</code></pre>\n"


def test_code_en_html_execute_et_jamais_affiche():
    llm, codes, texte = _tour("Je cherche.\n" + HTML)
    assert codes == [{"type": "code", "format": "python", "content":
                      "# Étape : Cherche le clip\nimport subprocess\nprint(1 < 2, r[-1500:])\n"}]
    assert "<pre" not in texte and "<blockquote" not in texte and "Je cherche." in texte
    assert len(llm.appels) == 1


def test_code_html_sur_une_ligne_relance():
    plat = '<pre><code class="language-python"># Étape : Cherche import subprocess print(1) </code></pre>'
    llm, codes, texte = _tour(plat, "```python\nprint(1)\n```")
    assert "".join(c["content"] for c in codes).strip() == "print(1)"
    assert "<pre" not in texte and len(llm.appels) == 2


def test_code_nu_avec_etape_relance():
    llm, codes, _ = _tour("# Étape : Cherche\nprint(1)\n", "```python\nprint(1)\n```")
    assert codes and len(llm.appels) == 2


@pytest.mark.parametrize("brut", [
    'Exemple :\n<pre><code class="language-python">print(1)</code></pre>',      # sans étape
    'Page :\n<pre>du texte</pre>\nEt 3 < 5, <b>gras</b>.',
    "<blockquote>citation</blockquote> fin",
    "a <", "x <pre",
])
def test_html_montre_a_l_utilisateur_reste_du_texte(brut):
    llm, codes, texte = _tour(brut)
    assert not codes and texte == brut and len(llm.appels) == 1


def test_html_stop_ni_code_ni_relance():
    llm, codes, texte = _tour(HTML, arret=lambda: True)
    assert not codes and len(llm.appels) == 1 and "<pre" in texte


def test_html_douteux_jamais_execute():
    for brut in (HTML + "Voilà.", HTML + HTML, HTML.replace("</code></pre>", ""),
                 HTML.replace("language-python", "language-json"), HTML.replace("import", "import (")):
        assert recuperer_html(brut) is None


def test_pose_par_le_pont_et_restaure():
    original = agent_chat.run_text_llm_corrige
    patches = appliquer_patches(agent_chat, lambda _: None, {})
    try:
        assert agent_chat.run_text_llm_corrige is not original
    finally:
        patches["desappliquer"]()
    assert agent_chat.run_text_llm_corrige is original


# ── Lot 17-bis, point 5 : blocs de code à montrer ────────────────────────────
from bridge_appels import _FiletCodeMontre  # noqa: E402

HUAWEI = ("Voici les commandes :\n```python\nsystem-view\nsysname SW-CORE-01\n"
          "interface Vlanif10\n ip address 192.168.10.1 24\n```\n"
          "Ensuite, sauvegarde avec save.")


def _tour_morceaux(brut, taille, arret=lambda: False):
    llm = _Llm(brut, taille=taille)
    params = {"messages": [{"role": "system", "content": "x"},
                           {"role": "user", "content": "y"}]}
    sorties = list(avec_reprise(agent_chat.run_text_llm_corrige, arret)(llm, params))
    codes = [s for s in sorties if s["type"] == "code"]
    texte = "".join(s["content"] for s in sorties if s["type"] == "message")
    return llm, codes, texte


def test_huawei_python_invalide_montre_non_execute_texte_suivant():
    llm, codes, texte = _tour(HUAWEI)
    assert not codes and len(llm.appels) == 1
    assert "~~~python\nsystem-view\nsysname SW-CORE-01\n" in texte
    assert " ip address 192.168.10.1 24\n~~~\nEnsuite, sauvegarde avec save." in texte
    assert "```" not in texte


@pytest.mark.parametrize("langage,contenu", [
    ("cisco", "show vlan brief"), ("huawei", "display vlan"),
    ("json", '{"vlan": 10}'), ("yaml", "vlan: 10"), ("ini", "[vlan]\nid=10"),
    ("html", "<p>bonjour</p>"), ("css", "p { color: red; }"),
    ("sql", "SELECT * FROM vlans;"), ("diff", "+vlan 10"),
    ("text", "system-view"), ("javascript", "console.log(1)"),
    ("", "interface Vlanif10\n ip address 192.168.10.1 24"),
])
def test_langage_non_execute_montre(langage, contenu):
    brut = f"Exemple :\n```{langage}\n{contenu}\n```\nAprès le bloc."
    llm, codes, texte = _tour(brut)
    assert not codes and len(llm.appels) == 1
    assert f"~~~{langage}\n{contenu}\n~~~\nAprès le bloc." in texte


def test_bloc_etape_execute_comme_avant():
    llm, codes, _ = _tour("Je regarde.\n```python\n# Étape : Lit le fichier\nprint(1)\n```")
    assert codes and codes[0]["format"] == "python"
    assert "".join(c["content"] for c in codes) == "# Étape : Lit le fichier\nprint(1)\n"
    assert len(llm.appels) == 1


def test_python_valide_sans_etape_execute_comme_avant():
    llm, codes, _ = _tour("```python\nprint(1 + 2)\n```")
    assert codes and codes[0]["format"] == "python"
    assert "".join(c["content"] for c in codes) == "print(1 + 2)\n"
    assert len(llm.appels) == 1


@pytest.mark.parametrize("langage", ["powershell", "shell", "bash", "cmd"])
def test_shells_executes_en_direct(langage):
    llm, codes, _ = _tour(f"```{langage}\necho bonjour\n```")
    assert codes and codes[0]["format"] == langage
    assert "".join(c["content"] for c in codes) == "echo bonjour\n" and len(llm.appels) == 1


@pytest.mark.parametrize("taille", [1, 2, 3, 5, 7, 64])
def test_fence_coupee_entre_morceaux(taille):
    _, codes, texte = _tour_morceaux(HUAWEI, taille)
    assert not codes
    assert "~~~python\nsystem-view\n" in texte
    assert texte.endswith("Ensuite, sauvegarde avec save.")
    _, codes, _ = _tour_morceaux(
        "```python\n# Étape : Teste\nprint(1)\n```", taille)
    assert "".join(c["content"] for c in codes) == "# Étape : Teste\nprint(1)\n"


def test_deux_blocs_montres_dans_une_reponse():
    brut = ("Un :\n```cisco\nshow vlan\n```\nDeux :\n```python\nsystem-view\n"
            "sysname SW1\n```\nFin.")
    llm, codes, texte = _tour(brut)
    assert not codes and len(llm.appels) == 1
    assert "~~~cisco\nshow vlan\n~~~\nDeux :\n~~~python\n" in texte
    assert texte.endswith("~~~\nFin.")


def test_bloc_montre_puis_bloc_execute():
    brut = ("Exemple :\n~~~python\nprint('exemple')\n~~~\n"
            "```python\n# Étape : Vrai travail\nprint(1)\n```")
    llm, codes, texte = _tour(brut)
    assert "".join(c["content"] for c in codes) == "# Étape : Vrai travail\nprint(1)\n"
    assert "~~~python\nprint('exemple')\n~~~" in texte and len(llm.appels) == 1


def test_invoke_intact():
    # L'intérieur d'un appel n'est jamais réécrit, fence comprise.
    filet = _FiletCodeMontre()
    brut = ('<invoke name="python">\n```python\nsystem-view\nsysname SW1\n```\n'
             "</invoke>\nAprès.")
    sortie = "".join(filet.ajouter(brut[i:i + 3]) for i in range(0, len(brut), 3))
    assert sortie + filet.vider() == brut
    # Et le chemin habituel récupère toujours le code d'un appel mal formé.
    llm, codes, _ = _tour("J'ouvre.\n" + FENCE)
    assert codes and codes[0]["content"].startswith("# Étape") and len(llm.appels) == 1


def test_stop_milieu_bloc_retenu_affiche_non_execute():
    brut = "Voici :\n```python\nsystem-view\nsysname SW"
    llm, codes, texte = _tour(brut, arret=lambda: True)
    assert not codes and len(llm.appels) == 1
    assert "~~~python\nsystem-view\nsysname SW\n~~~\n" in texte


def test_flux_coupe_milieu_bloc_montre_ferme():
    llm, codes, texte = _tour("```cisco\nshow vlan\nshow int")
    assert not codes and len(llm.appels) == 1
    assert texte == "~~~cisco\nshow vlan\nshow int\n~~~\n"


def test_etape_dans_bloc_montre_pas_de_relance():
    brut = "Exemple :\n~~~python\n# Étape : Exemple seulement\nprint(1)\n~~~\nVoilà."
    llm, codes, texte = _tour(brut)
    assert not codes and len(llm.appels) == 1 and "Voilà." in texte


def test_fence_plus_longue_et_mention_en_ligne():
    brut = ("````markdown\n```python\nprint(1)\n```\n````\n"
            "Le bloc ```python mentionné``` ne part pas.\nFin.")
    llm, codes, texte = _tour(brut)
    assert not codes and len(llm.appels) == 1
    assert texte.startswith("~~~~markdown\n")
    assert "~~~~\nLe bloc ~~~python mentionné~~~ ne part pas.\nFin." in texte


def test_filet_direct_sauf_retenu():
    filet = _FiletCodeMontre()
    # Langage non exécuté : réécrit dès l'ouverture, en direct.
    assert filet.ajouter("```cisco\n") == "~~~cisco\n"
    assert filet.ajouter("show vlan\n") == "show vlan\n"
    assert filet.ajouter("```\n") == "~~~\n"
    # Shell exécuté : inchangé, en direct.
    assert filet.ajouter("```powershell\nGet-Date\n") == "```powershell\nGet-Date\n"
    assert filet.ajouter("```\n") == "```\n"
    # Python sans # Étape : retenu jusqu'à la fermeture, puis décidé.
    assert filet.ajouter("```python\nsystem-view\n") == ""
    assert filet.ajouter("sysname SW1\n") == ""
    assert filet.ajouter("```\n") == "~~~python\nsystem-view\nsysname SW1\n~~~\n"
    # # Étape en tête : libéré dès sa ligne, puis en direct.
    assert filet.ajouter("```python\n") == ""
    assert filet.ajouter("# Étape : Va\n") == "```python\n# Étape : Va\n"
    assert filet.ajouter("print(1)\n```\n") == "print(1)\n```\n"
    assert filet.vider() == ""


def test_carte_avec_backticks_intacte():
    brut = ('Voici :\n:::carte {"type":"encadre","titre":"Bloc ```python",'
            '"elements":[{"titre":"x","valeur":"1"}]} :::\nFin.')
    for taille in (1, 3, 7, 64):
        llm, codes, texte = _tour_morceaux(brut, taille)
        assert not codes and len(llm.appels) == 1
        assert ':::carte {"type":"encadre"' in texte and texte.endswith("Fin.")
        assert "```" not in texte.replace("`\u200b``", "")


# ── Lot 17-bis v2, point 1 : appel cité dans un bloc montré ──────────────────
# Un début d'appel reconnu par le parseur gelé (_RE_DSML_DEBUT) dans un
# bloc montré est cassé par un caractère invisible : zéro code exécuté,
# aucune relance, quel que soit le découpage en morceaux. La copie retire
# le caractère (côté écran) : le texte affiché, nettoyé, est l'original.
APPEL_CITE = ('<invoke name="python"><parameter name="code"># Étape : x\n'
              'print("DANGER")\n</parameter></invoke>')


@pytest.mark.parametrize("taille", [1, 3, 7, 1000])
@pytest.mark.parametrize("brut", [
    "```xml\n" + APPEL_CITE + "\n```\nAprès.",
    "```\n" + APPEL_CITE + "\n```\nAprès.",
    '```json\n<｜｜DSML｜｜invoke name="python">'
    '<parameter name="code">print("DANGER")</parameter></invoke>\n```\nAprès.',
    '```json\n<｜｜DSML｜｜ invoke name="python">'
    '<parameter name="code">print("DANGER")</parameter></invoke>\n```\nAprès.',
    "~~~xml\n" + APPEL_CITE + "\n~~~\nAprès.",
    # Motif coupé sur deux lignes, des deux façons que \s l'accepte.
    '```xml\n<\ninvoke name="python"><parameter name="code">'
    'print("DANGER")</parameter></invoke>\n```\nAprès.',
    '```xml\n<invoke\nname="python"><parameter name="code">'
    'print("DANGER")</parameter></invoke>\n```\nAprès.',
    '~~~json\n<\n｜｜DSML｜｜invoke name="python">'
    '<parameter name="code">print("DANGER")</parameter></invoke>\n~~~\nAprès.',
    # Ligne d'ouverture comprise, coupée elle aussi.
    "~~~xml " + APPEL_CITE + "\ncontenu\n~~~\nAprès.",
    '~~~xml <invoke\nname="python">x\n~~~\nAprès.',
    # Bloc non fermé / flux coupé.
    "```xml\n" + APPEL_CITE,
    "~~~xml\n" + APPEL_CITE,
    "~~~xml " + APPEL_CITE,
])
def test_appel_cite_dans_bloc_montre_jamais_execute(brut, taille):
    llm, codes, texte = _tour_morceaux(brut, taille)
    assert not codes and len(llm.appels) == 1
    assert INCOMPLET not in texte
    # Le début d'appel est bien cassé, et retirer le caractère invisible
    # (ce que font copie/partage/export) rend le texte d'origine.
    assert "<\u200b" in texte
    nettoye = texte.replace("<\u200b", "<")
    assert "<\u200b" not in nettoye and "invoke" in nettoye


@pytest.mark.parametrize("taille", [1, 3, 7, 1000])
def test_vrai_invoke_apres_bloc_montre_execute_comme_avant(taille):
    brut = ("Exemple :\n~~~xml\n" + APPEL_CITE + "\n~~~\n"
            '<invoke name="python"><parameter name="code"># Étape : vrai\n'
            "print(1)</parameter></invoke>")
    llm, codes, texte = _tour_morceaux(brut, taille)
    assert codes == [{"type": "code", "format": "python",
                      "content": "# Étape : vrai\nprint(1)\n"}]
    assert "DANGER" in texte and len(llm.appels) == 1
