"""Appels de code mal formés de deepseek-flash (lot 14k-quater).

Le parseur d'``agent_chat.py`` (gelé) attend un paramètre de code nommé. Le
modèle écrit parfois le code directement dans ``<invoke name="python">``, avec
ou sans fence, ou en HTML (``<pre><code>``), ou n'écrit rien du tout. Ici, par-dessus ce parseur : le code
complet est récupéré, sinon le modèle est relancé UNE fois. Le code récupéré
suit le chemin normal (mode Plan, accords, refus) : aucun passe-droit.
"""
import ast
import html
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
# Code en HTML : exécuté seulement s'il porte la ligne d'étape obligatoire du
# code à exécuter ; un exemple montré à l'utilisateur ne l'a pas.
_HTML_DEBUT = re.compile(r"<\s*(?:blockquote|pre)\b", re.IGNORECASE)
_HTML = re.compile(r"<pre[^>]*>\s*<code([^>]*)>(.*?)</code>\s*</pre>\s*\Z", re.DOTALL | re.IGNORECASE)
_LANGAGE_HTML = re.compile(r"(?:language|lang)-(\w+)", re.IGNORECASE)
_ETAPE = re.compile(r"^[ \t]*(?:<[^\n]*>)?[ \t]*# Étape\s*:", re.MULTILINE)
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
    return _bloc(langage, code)


def recuperer_html(brut):
    """Code à exécuter écrit en ``<pre><code>`` à la fin de la réponse, ou None."""
    m = _HTML.search(brut)
    if not m or len(re.findall(r"<pre\b", brut, re.IGNORECASE)) != 1:
        return None
    ecrit = _LANGAGE_HTML.search(m.group(1))
    langage = _LANGAGES.get(ecrit.group(1).lower() if ecrit else "python")
    code = html.unescape(m.group(2)).strip("\n")
    return _bloc(langage, code) if langage and _ETAPE.match(code) else None


def _bloc(langage, code):
    code = code.strip("\n").rstrip()
    if not code.strip() or "```" in code:
        return None
    if langage == "python":
        try:
            if not ast.parse(code).body:      # que des commentaires : lignes perdues
                return None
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


class _Retenue:
    """Texte affiché au fil de l'eau, sauf à partir d'un bloc HTML : gardé jusqu'à
    la fin, pour ne pas montrer un code qui va être exécuté."""

    def __init__(self):
        self.attente, self.bloc = "", False

    def ajouter(self, texte):
        self.attente += texte
        if self.bloc:
            return ""
        m = _HTML_DEBUT.search(self.attente)
        if m:
            coupe, self.bloc = m.start(), True
        else:                          # balise peut-être coupée entre deux morceaux
            k = self.attente.rfind("<")
            coupe = k if k >= 0 and len(self.attente) - k < 14 else len(self.attente)
        pret, self.attente = self.attente[:coupe], self.attente[coupe:]
        return pret

    def vider(self):
        reste, self.attente, self.bloc = self.attente, "", False
        return reste


def avec_reprise(parseur, arret_demande=lambda: False):
    """Enveloppe ``run_text_llm_corrige`` ; jamais deux couches, même rappelée."""
    parseur = getattr(parseur, "parseur_origine", parseur)

    def run_text_llm(llm, params):
        messages = list(params.get("messages") or [])
        for essai in range(2):
            espion, retenue = _Espion(llm), _Retenue()
            echec, code_emis = None, False
            # Copie : le parseur ajoute sa consigne au 1er message à chaque appel.
            copie = dict(params, messages=[dict(m) for m in messages])
            for sortie in parseur(espion, copie):
                if sortie.get("type") != "message":
                    reste = retenue.vider()
                    if reste:
                        yield {"type": "message", "content": reste}
                    code_emis = True
                    yield sortie
                elif INCOMPLET in str(sortie.get("content")):
                    echec = sortie
                else:
                    pret = retenue.ajouter(sortie.get("content") or "")
                    if pret:
                        yield dict(sortie, content=pret)
            brut, reste = espion.brut, retenue.vider()
            arret = arret_demande()          # flux coupé par Stop : ni code, ni relance
            code = None
            if not code_emis and not arret:
                code = recuperer(brut) if echec else recuperer_html(brut)
            if code:
                yield code
                return
            # Ligne d'étape sans exécution : le code a été écrit comme du texte.
            rate = echec is not None or (not code_emis and _ETAPE.search(brut) is not None)
            if not rate or essai or arret:
                if reste:
                    yield {"type": "message", "content": reste}
                if echec:
                    yield echec
                return
            avant = brut.split("<", 1)[0].strip()
            messages = messages + [{"role": "assistant", "content": avant or "…"},
                                   {"role": "user", "content": RELANCE}]

    run_text_llm.parseur_origine = parseur
    return run_text_llm
