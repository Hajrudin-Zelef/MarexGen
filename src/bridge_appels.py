"""Appels de code mal formés de deepseek-flash (lot 14k-quater).

Le parseur d'``agent_chat.py`` (gelé) attend un paramètre de code nommé. Le
modèle écrit parfois le code directement dans ``<invoke name="python">``, avec
ou sans fence, ou n'écrit rien du tout. Ici, par-dessus ce parseur : le code
complet est récupéré, sinon le modèle est relancé UNE fois. Le code récupéré
suit le chemin normal (mode Plan, accords, refus) : aucun passe-droit.
"""
import ast
import re

INCOMPLET = "[Appel de code incomplet"
_BALISE = r"(?:[｜|]+\s*DSML\s*[｜|]*\s*)?"
_OUVERTURE = re.compile(r"<\s*" + _BALISE + r"invoke\s+name=[\"']?([\w.-]+)[\"']?[^>]*>")
_PARAMETRE = re.compile(r"<\s*" + _BALISE + r"parameter\s+name=")
_FERMETURE = re.compile(r"\s*</\s*" + _BALISE + r"(?:parameter|invoke|function_calls|calls)\s*>")
_FENCE = re.compile(r"\A\s*```([^\n`]*)\n(.*?)\n?```", re.DOTALL)
_LANGAGES = {"python": "python", "py": "python", "powershell": "powershell",
             "shell": "shell", "bash": "shell", "cmd": "shell"}
_OUTILS = {"code", "codes", "run_code", "execute", "execute_code", "run", "exec", "run_python"}
RELANCE = ("Ton appel de code était mal formé : rien n'a été exécuté. Écris maintenant, sans "
           "phrase avant, le bloc ```python ... ``` complet, sans aucune balise.")


def recuperer(brut):
    """Bloc de code du premier appel, ou None s'il manque, est coupé ou douteux."""
    m = _OUVERTURE.search(brut)
    if not m:
        return None
    nom, corps = m.group(1).lower(), brut[m.end():]
    if _PARAMETRE.search(corps) or (nom not in _LANGAGES and nom not in _OUTILS):
        return None
    langage = _LANGAGES.get(nom, "python")
    fence = _FENCE.match(corps)
    if fence:
        ecrit = fence.group(1).strip().lower()
        if ecrit and ecrit not in _LANGAGES:
            return None
        langage, code = _LANGAGES.get(ecrit, langage), fence.group(2)
    else:
        fin = _FERMETURE.search(corps)
        if not fin:                # flux coupé : ne jamais exécuter un code tronqué
            return None
        code = corps[:fin.start()]
    code = code.strip("\n").rstrip()
    if not code.strip() or "```" in code:
        return None
    if langage == "python":
        try:
            ast.parse(code)
        except (SyntaxError, ValueError):
            return None
    return {"type": "code", "format": langage, "content": code + "\n"}


class _Espion:
    """Le ``llm`` d'Open Interpreter, avec une copie du texte brut reçu."""

    def __init__(self, llm):
        self._llm, self.brut = llm, ""

    def __getattr__(self, nom):
        return getattr(self._llm, nom)

    def completions(self, **params):
        for morceau in self._llm.completions(**params):
            try:
                self.brut += morceau["choices"][0]["delta"].get("content") or ""
            except Exception:
                pass
            yield morceau


def avec_reprise(parseur, arret_demande=lambda: False):
    """Enveloppe ``run_text_llm_corrige`` ; jamais deux couches, même rappelée."""
    parseur = getattr(parseur, "parseur_origine", parseur)

    def run_text_llm(llm, params):
        messages = list(params.get("messages") or [])
        for essai in range(2):
            espion, echec = _Espion(llm), None
            # Copie : le parseur ajoute sa consigne au 1er message à chaque appel.
            copie = dict(params, messages=[dict(m) for m in messages])
            for sortie in parseur(espion, copie):
                if sortie.get("type") == "message" and INCOMPLET in str(sortie.get("content")):
                    echec = sortie
                else:
                    yield sortie
            if echec is None:
                return
            arret = arret_demande()          # flux coupé par Stop : ni code, ni relance
            code = None if arret else recuperer(espion.brut)
            if code:
                yield code
                return
            if essai or arret:
                yield echec
                return
            avant = espion.brut.split("<", 1)[0].strip()
            messages = messages + [{"role": "assistant", "content": avant or "…"},
                                   {"role": "user", "content": RELANCE}]

    run_text_llm.parseur_origine = parseur
    return run_text_llm
