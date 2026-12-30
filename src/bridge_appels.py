"""Appels de code mal formés de deepseek-flash (lot 14k-quater) et filet
« code à montrer » (lot 17-bis, point 5).

Le parseur d'``agent_chat.py`` (gelé) attend un paramètre de code nommé. Le
modèle écrit parfois le code directement dans ``<invoke name="python">``, avec
ou sans fence, ou en HTML (``<pre><code>``), ou n'écrit rien du tout. Ici, par-dessus ce parseur : le code
complet est récupéré, sinon le modèle est relancé, deux fois au plus. Le code récupéré
suit le chemin normal (mode Plan, accords, refus) : aucun passe-droit.

Filet 17-bis : le parseur gelé exécute TOUT bloc ``` et s'arrête à sa
fermeture (le texte qui suit est perdu). Sur le flux brut du modèle, AVANT
ce parseur (dans ``_Espion.completions``), un bloc qui n'est pas à exécuter
ici est réécrit en ~~~ : langage non exécuté sur ce PC, ou python/sans
langage sans « # Étape » en tête et invalide en Python (retenu jusqu'à sa
fermeture pour décider). Le reste passe en direct, inchangé. Ce filet ne
peut que retirer une exécution, jamais en ajouter une ; l'intérieur d'un
appel <invoke>/DSML n'est jamais touché. Dans un bloc montré, un début
d'appel cité est cassé par un caractère invisible (retiré à la copie),
sinon le parseur gelé l'exécuterait comme un vrai appel.
"""
import ast
import html
import re
import time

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
RELANCES_MAX = 2
# Le modèle commente parfois sa relance au lieu de réécrire le bloc : « le
# format était mauvais, je relance ? ». L'utilisateur n'a rien à en faire.
_EXCUSE = re.compile(
    r"mal formé|mauvais format|format (?:du bloc|de l.appel)|n.a rien lancé"
    r"|rien n.a été (?:exécuté|lancé)|je relance", re.IGNORECASE)
ABANDON = ("Je n'ai pas réussi à lancer cette étape : rien n'a été fait. Renvoie ta "
           "demande, ou choisis un autre modèle.")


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


# ── Lot 17-bis : filet « code à montrer » ────────────────────────────────────
# Langages exécutés tels quels sur ce PC (en direct, sans retenue) : les
# shells que l'app sait lancer (cf. _LANGAGES ci-dessus et les dialectes de
# bridge_autorisations). Python passe par la retenue (validité + # Étape).
# Tout autre langage (text, cisco, json, javascript, html…) est montré.
_LANGAGES_EXECUTES = {"powershell", "ps1", "pwsh", "shell", "bash", "sh",
                      "zsh", "cmd", "bat", "batch"}
_LANGAGES_PYTHON = {"python", "py", "python3"}
_ETAPE_TETE = re.compile(r"^[ \t]*#[ \t]*[ÉE]tape[ \t]*:")
# Ouverture de fence en début de ligne : préfixe markdown (≤ 3 espaces,
# citations « > ») ou indentation franche (≥ 4 espaces, que le parseur gelé
# exécuterait quand même : le préfixe est alors abandonné à la réécriture).
_PREFIXE_FENCE = r"(?:[ \t]{0,3}(?:>[ \t]?)*|[ \t]{4,})"
_OUVERTURE_FENCE = re.compile(
    r"^(" + _PREFIXE_FENCE + r")(`{3,}|~{3,})([^`\r\n]*)\r?$")
_OUVERTURE_TILDE = re.compile(
    r"^(" + _PREFIXE_FENCE + r")(~{3,})([^\r\n]*)\r?$")
_FERMETURE_FENCE = re.compile(
    r"^(" + _PREFIXE_FENCE + r")(`{3,}|~{3,})[ \t]*\r?$")
# Ligne incomplète qui peut encore devenir une ouverture de fence.
_CANDIDATE_FENCE = re.compile(
    r"^" + _PREFIXE_FENCE + r"(?:`{1,2}|~{1,2}|`{3,}[^`]*|~{3,}.*)$")
_LANGUE_INFO = re.compile(r"^[ \t]*([A-Za-z][\w+#.-]*)")
# Début d'appel que le parseur gelé reconnaît (DSML ou invoke nommé) : à
# l'intérieur, rien n'est réécrit. Fin d'appel, variantes DSML comprises.
_INVOKE_DEBUT = re.compile(r"<\s*(?:[｜|]+\s*DSML\b|invoke\s+name=)")
_INVOKE_FIN = re.compile(
    r"</\s*(?:[｜|]+\s*DSML\s*[｜|]*\s*)?(?:invoke|calls|function_calls)\s*>")
# Suffixe qui peut encore devenir un début d'appel (coupé entre morceaux).
_INVOKE_PARTIEL = re.compile(
    r"^<\s*(?:[｜|]+\s*(?:D|DS|DSM|DSML)?\s*[｜|]*\s*)?"
    r"(?:i|in|inv|invo|invok|invoke)?\s*(?:n|na|nam|name)?\s*"
    r"(?:=\s*[\"']?[\w.-]*)?$")
_INVOKE_FIN_PARTIELLE = re.compile(
    r"^</?\s*(?:[｜|]+\s*(?:D|DS|DSM|DSML)?\s*[｜|]*\s*)?"
    r"(?:i|in|inv|invo|invok|invoke|c|ca|cal|call|calls|f|fu|fun|func|"
    r"funct|functi|functio|function|function_|function_c|function_ca|"
    r"function_cal|function_call|function_calls)?\s*$")
_BACKTICKS = re.compile(r"`{3,}")
# Dans un bloc montré, un ``` du contenu déclencherait le parseur gelé : on
# le casse par un caractère invisible (retiré à la copie côté écran).
_CASSE = "`\u200b"
# Même casse pour un début d'appel cité dans un bloc montré (correction
# 17-bis v2, point 1) : le motif exact du parseur gelé (_RE_DSML_DEBUT),
# retour à la ligne accepté après « < » et entre « invoke » et « name= ».
# Le caractère invisible juste après « < » suffit : \s* ne le traverse pas.
_APPEL_DEBUT = re.compile(r"<(?=\s*(?:[｜|]+\s*DSML|invoke\s+name=))")
# Suffixe qui peut encore devenir un début d'appel (coupé entre lignes ou
# morceaux) : gardé en attente dans un bloc montré jusqu'à décision.
_APPEL_PARTIEL = re.compile(
    r"<\s*(?:[｜|]+\s*(?:D|DS|DSM)?|i|in|inv|invo|invok|"
    r"invoke(?:\s+(?:n|na|nam|name)?)?)?\Z")


def _casser_backticks(texte):
    return _BACKTICKS.sub(lambda m: _CASSE + m.group(0)[1:], texte)


def _casser_montre(texte):
    """Texte d'un bloc montré, prêt à émettre : ni ``` ni début d'appel
    ne peuvent déclencher le parseur gelé."""
    return _APPEL_DEBUT.sub("<\u200b", _casser_backticks(texte))


def _sans_blocs_montres(brut):
    """Texte sans les blocs ~~~ (pour ne pas relancer sur un « # Étape »
    simplement montré dans un exemple)."""
    lignes, gardees, fence = brut.split("\n"), [], 0
    for ligne in lignes:
        m = _OUVERTURE_TILDE.match(ligne) if not fence else None
        f = _FERMETURE_FENCE.match(ligne) if fence else None
        if m:
            fence = len(m.group(2))
        elif f and f.group(2).startswith("~") and len(f.group(2)) >= fence:
            fence = 0
        elif not fence:
            gardees.append(ligne)
    return "\n".join(gardees)


class _FiletCodeMontre:
    """Transforme le flux brut du modèle, morceau par morceau.

    États : texte (prose), montre (bloc ~~~, d'origine ou réécrit), exec
    (bloc ``` exécuté, inchangé), retenu (python/sans langage sans # Étape
    connu : gardé jusqu'à la fermeture), invoke (appel DSML, intact).
    Seuls les blocs retenus et la dernière ligne incomplète d'un bloc sont
    gardés en attente ; la prose et les blocs exécutés passent en direct.
    Un filet par flux (``completions``) : aucun état ne survit au tour.
    """

    def __init__(self):
        self.etat = "texte"
        self.tampon = ""            # entrée pas encore traitée
        self.debut_ligne = True     # le tampon commence en début de ligne
        self.ligne_sortie = ""      # sortie émise sur la ligne en cours
        self.fence = ""             # fence d'ouverture du bloc en cours
        self.prefixe = ""           # préfixe markdown de l'ouverture
        self.info = ""              # info (langage…) de l'ouverture retenue
        self.ouverture = ""         # ligne d'ouverture retenue, telle quelle
        self.retenues = []          # lignes du bloc retenu (avec \n)
        self.etape_possible = True  # # Étape encore possible en tête
        self.reecrit = False        # bloc montré venu d'un ``` réécrit
        self.attente_montre = ""    # suffixe ambigu d'un bloc montré

    # -- mécanique d'émission -------------------------------------------------
    def _emettre(self, sortie, texte):
        if not texte:
            return
        sortie.append(texte)
        self.ligne_sortie = texte.rsplit("\n", 1)[-1] \
            if "\n" in texte else self.ligne_sortie + texte

    def _consommer(self, n):
        morceau, self.tampon = self.tampon[:n], self.tampon[n:]
        self.debut_ligne = morceau.endswith("\n")
        return morceau

    def _emettre_montre(self, sortie, texte):
        """Émet du texte de bloc montré (ouverture comprise) en cassant
        ``` et débuts d'appel. Un suffixe qui peut encore devenir un
        début d'appel (motif coupé entre lignes) reste en attente."""
        texte = _casser_montre(self.attente_montre + texte)
        self.attente_montre = ""
        k = texte.rfind("<")
        if k >= 0 and _APPEL_PARTIEL.match(texte[k:]):
            texte, self.attente_montre = texte[:k], texte[k:]
        self._emettre(sortie, texte)

    def _vider_attente_montre(self, sortie):
        # Fin du bloc montré : le suffixe en attente ne peut plus devenir
        # un appel (la fermeture ou la fin de flux le suit).
        if self.attente_montre:
            self._emettre(sortie, _casser_montre(self.attente_montre))
            self.attente_montre = ""

    def ajouter(self, texte):
        self.tampon += texte
        sortie = []
        while self.tampon and self._pas(sortie):
            pass
        return "".join(sortie)

    def _pas(self, sortie):
        return {"texte": self._pas_texte, "montre": self._pas_montre,
                "exec": self._pas_exec, "retenu": self._pas_retenu,
                "invoke": self._pas_invoke, "carte": self._pas_carte}[self.etat](sortie)

    # -- prose ----------------------------------------------------------------
    def _pas_texte(self, sortie):
        ligne, sep, _ = self.tampon.partition("\n")
        if self.debut_ligne:
            if sep:
                if re.match(r"[ \t]*:::carte\b", ligne):
                    # Carte riche : intacte, sauf un ``` du JSON cassé pour
                    # ne pas déclencher le parseur gelé.
                    self._consommer(len(ligne) + len(sep))
                    self._emettre(sortie, _casser_backticks(ligne) + sep)
                    if not re.search(r":::[ \t]*\r?$", ligne):
                        self.etat = "carte"
                    return True
                if self._ouverture(ligne, sep, sortie, saut=""):
                    return True
            elif _CANDIDATE_FENCE.match(ligne) or re.fullmatch(
                    r"[ \t]{0,3}(?:>[ \t]?)*|[ \t]+", ligne) or re.fullmatch(
                    r"[ \t]*:{1,3}(?:c(?:a(?:r(?:t(?:e)?)?)?)?)?", ligne) \
                    or re.match(r"[ \t]*:::carte\b", ligne):
                return False        # fence, préfixe ou carte coupé : attendre
        return self._prose(sortie, ligne, sep)

    def _prose(self, sortie, ligne, sep):
        """Une ligne de prose (complète si sep) : invoke intact, ``` en ligne
        neutralisé, ouverture de bloc collée au texte reconnue."""
        zone = ligne + sep
        invoke = _INVOKE_DEBUT.search(zone)
        ticks = _BACKTICKS.search(zone)
        tildes = re.search(r"~{3,}", zone)
        if tildes and (not ticks or tildes.start() < ticks.start()) \
                and (not invoke or tildes.start() < invoke.start()):
            # Bloc ~~~ collé au texte : même remise en début de ligne.
            avant, apres = zone[:tildes.start()], zone[tildes.end():]
            if re.fullmatch(r"[ \t]*[\w+#.-]*[ \t]*\r?\n?", apres):
                if not sep:
                    if tildes.start():
                        self._emettre(sortie, self._consommer(tildes.start()))
                        return True
                    return False
                self._emettre(sortie, avant)
                self._consommer(len(avant))
                reste = self.tampon.partition("\n")[0]
                return self._ouverture(reste, "\n", sortie, saut="\n")
            self._emettre(sortie, self._consommer(tildes.end()))
            return True
        if invoke and (not ticks or invoke.start() < ticks.start()):
            n = invoke.end()
            self._emettre(sortie, self._consommer(n))
            self.etat = "invoke"
            return True
        if ticks:
            avant, apres = zone[:ticks.start()], zone[ticks.end():]
            # Bloc collé au texte (« Voici :```python ») : l'info tient en un
            # mot jusqu'à la fin de ligne. On le remet en début de ligne.
            if re.fullmatch(r"[ \t]*[\w+#.-]*[ \t]*\r?\n?", apres):
                if not sep:
                    # Ouverture peut-être coupée : attendre la fin de ligne.
                    if ticks.start():
                        self._emettre(sortie, self._consommer(ticks.start()))
                        return True
                    return False
                self._emettre(sortie, avant)
                self._consommer(len(avant))
                reste = self.tampon.partition("\n")[0]
                return self._ouverture(reste, "\n", sortie, saut="\n")
            # Mention en pleine phrase : ~~~ à la place, jamais exécutée.
            n = ticks.end()
            self._emettre(sortie, avant + "~" * (ticks.end() - ticks.start()))
            self._consommer(n)
            return True
        if sep:
            self._emettre(sortie, self._consommer(len(zone)))
            return True
        # Ligne incomplète : émettre sauf suffixe ambigu (début d'appel ou
        # backticks coupés entre morceaux).
        coupe = len(zone)
        k = zone.rfind("<")
        if k >= 0 and _INVOKE_PARTIEL.match(zone[k:]):
            coupe = k
        m = re.search(r"[`~]+$", zone)
        if m:
            coupe = min(coupe, m.start())
        if not coupe:
            return False
        self._emettre(sortie, self._consommer(coupe))
        return True

    def _ouverture(self, ligne, sep, sortie, saut):
        """Ligne d'ouverture de fence (début de ligne, ou collée au texte avec
        saut='\\n' à insérer avant). True si c'en est une."""
        m = _OUVERTURE_TILDE.match(ligne) or _OUVERTURE_FENCE.match(ligne)
        if not m:
            return False
        prefixe, fence, info = m.group(1), m.group(2), m.group(3)
        if len(prefixe.expandtabs(4)) >= 4 and ">" not in prefixe:
            prefixe = ""            # indentation franche : bloc quand même
        self._consommer(len(ligne) + len(sep))
        self.fence, self.prefixe, self.info = fence, prefixe, info
        self.reecrit = fence.startswith("`")
        if fence.startswith("~"):
            self.etat = "montre"
            self._emettre_montre(sortie, saut + prefixe + fence + info + sep)
            return True
        langue_m = _LANGUE_INFO.match(info)
        langue = langue_m.group(1).lower() if langue_m else ""
        if langue in _LANGAGES_EXECUTES:
            self.etat = "exec"
            self._emettre(sortie, saut + ligne + sep)
        elif langue in _LANGAGES_PYTHON or not langue:
            self.etat = "retenu"
            self.ouverture = saut + ligne + sep
            self.retenues, self.etape_possible = [], True
        else:                       # langage non exécuté ici : montré d'emblée
            self.etat = "montre"
            self._emettre_montre(sortie, saut + prefixe + "~" * len(fence)
                                 + info + sep)
        return True

    # -- blocs ------------------------------------------------------------------
    def _fermeture(self, ligne):
        m = _FERMETURE_FENCE.match(ligne)
        return bool(m and m.group(2)[0] == self.fence[0]
                    and len(m.group(2)) >= len(self.fence))

    def _fermeture_avec_texte(self, ligne, sep):
        """« ``` fin. » dans un bloc réécrit : le parseur gelé fermerait là ;
        le texte après la fence repart en prose. Renvoie True si fermé."""
        if not self.reecrit:
            return False
        m = re.match(r"^" + _PREFIXE_FENCE + r"(`{3,})[ \t]+(\S.*?)[ \t]*\r?$",
                     ligne)
        if not m or len(m.group(1)) < len(self.fence):
            return False
        self.tampon = m.group(2) + sep + self.tampon
        self.debut_ligne = True
        return True

    def _ligne_bloc(self):
        """(ligne, sep) si une ligne complète est là, sinon None."""
        ligne, sep, _ = self.tampon.partition("\n")
        return (ligne, sep) if sep else None

    def _pas_montre(self, sortie):
        lu = self._ligne_bloc()
        if not lu:
            return False
        ligne, sep = lu
        self._consommer(len(ligne) + len(sep))
        if self._fermeture(ligne) or self._fermeture_avec_texte(ligne, sep):
            self.etat = "texte"
            self._vider_attente_montre(sortie)
            self._emettre(sortie, self.prefixe + "~" * len(self.fence) + sep)
        else:
            self._emettre_montre(sortie, ligne + sep)
        return True

    def _pas_exec(self, sortie):
        lu = self._ligne_bloc()
        if not lu:
            return False
        ligne, sep = lu
        self._consommer(len(ligne) + len(sep))
        self._emettre(sortie, ligne + sep)
        # Le parseur gelé ferme au premier ```, même en pleine ligne.
        if self._fermeture(ligne) or "```" in ligne:
            self.etat = "texte"
        return True

    def _pas_retenu(self, sortie):
        lu = self._ligne_bloc()
        if not lu:
            return False
        ligne, sep = lu
        self._consommer(len(ligne) + len(sep))
        if self._fermeture(ligne):
            self._decider(sortie, ligne + sep)
            return True
        if self._fermeture_avec_texte(ligne, sep):
            # Décision sur le bloc, puis le texte après repart en prose ;
            # si le bloc part en exécution, le parseur s'arrêtera avant.
            self._decider(sortie, self.prefixe + self.fence + sep)
            return True
        self.retenues.append(ligne + sep)
        if self.etape_possible and ligne.strip():
            if _ETAPE_TETE.match(ligne):
                # Exécution voulue : tout repart en direct, tel quel.
                self._emettre(sortie, self.ouverture + "".join(self.retenues))
                self.retenues, self.etat = [], "exec"
            elif not ligne.lstrip().startswith("#"):
                self.etape_possible = False
        return True

    def _decider(self, sortie, fermeture):
        contenu = "".join(self.retenues)
        try:
            execute = bool(ast.parse(contenu).body)
        except (SyntaxError, ValueError):
            execute = False
        if execute:
            self._emettre(sortie, self.ouverture + contenu + fermeture)
        else:
            self._emettre(sortie, _casser_montre(self._ouverture_montree()
                                                 + contenu)
                          + self.prefixe + "~" * len(self.fence) + "\n")
        self.retenues, self.etat = [], "texte"

    def _ouverture_montree(self):
        saut = "\n" if self.ouverture.startswith("\n") else ""
        return saut + self.prefixe + "~" * len(self.fence) + self.info + "\n"

    def _pas_carte(self, sortie):
        lu = self._ligne_bloc()
        if not lu:
            return False
        ligne, sep = lu
        self._consommer(len(ligne) + len(sep))
        self._emettre(sortie, _casser_backticks(ligne) + sep)
        if re.search(r":::[ \t]*\r?$", ligne):
            self.etat = "texte"
        return True

    def _pas_invoke(self, sortie):
        fin = _INVOKE_FIN.search(self.tampon)
        if fin:
            self._emettre(sortie, self._consommer(fin.end()))
            self.etat = "texte"
            return True
        coupe = len(self.tampon)
        k = self.tampon.rfind("<")
        if k >= 0 and _INVOKE_FIN_PARTIELLE.match(self.tampon[k:]):
            coupe = k
        if not coupe:
            return False
        self._emettre(sortie, self._consommer(coupe))
        return True

    # -- fin de flux --------------------------------------------------------------
    def vider(self):
        """Fin de flux (réponse finie ou arrêtée) : un bloc retenu ou montré
        non fermé s'affiche, fermé en ~~~, jamais exécuté."""
        sortie, reste, self.tampon = [], self.tampon, ""
        if self.etat in ("montre", "retenu") and reste \
                and self._fermeture_avec_texte(reste, "\n"):
            if self.etat == "retenu":
                self._decider(sortie, self.prefixe + self.fence + "\n")
            else:
                self._vider_attente_montre(sortie)
                self._emettre(sortie, self.prefixe + "~" * len(self.fence) + "\n")
            self.etat, reste, self.tampon = "texte", self.tampon, ""
        if self.etat == "retenu" and reste and self._fermeture(reste):
            self._decider(sortie, reste)   # fermeture sans \n final
        elif self.etat == "retenu":
            contenu = "".join(self.retenues) + reste
            self._emettre(sortie, _casser_montre(self._ouverture_montree()
                                                 + contenu))
            if contenu and not contenu.endswith("\n"):
                self._emettre(sortie, "\n")
            self._emettre(sortie, self.prefixe + "~" * len(self.fence) + "\n")
        elif self.etat == "montre":
            if reste and not self._fermeture(reste):
                self._emettre_montre(sortie, reste)
                if not reste.endswith("\n"):
                    self._vider_attente_montre(sortie)
                    self._emettre(sortie, "\n")
            self._vider_attente_montre(sortie)
            self._emettre(sortie, self.prefixe + "~" * len(self.fence) + "\n")
        elif self.etat == "carte":
            self._emettre(sortie, _casser_backticks(reste))
        elif self.etat in ("exec", "invoke"):
            self._emettre(sortie, reste)
        elif reste:                 # prose : neutraliser un dernier ```
            reste = _BACKTICKS.sub(lambda m: "~" * len(m.group(0)), reste)
            if re.match(r"^" + _PREFIXE_FENCE + r"~{3,}", reste):
                # Ouverture de bloc montré coupée par la fin du flux
                # (pas encore de \n) : son info est du bloc montré.
                reste = _casser_montre(reste)
            self._emettre(sortie, reste)
        self.__init__()
        return "".join(sortie)


class _Espion:
    """Le ``llm`` d'Open Interpreter, avec une copie du texte reçu.

    Lot 17-bis : c'est ici, sur le flux brut et AVANT le parseur gelé, que
    le filet « code à montrer » transforme le texte (un filet neuf par
    flux). ``brut`` garde le texte transformé : c'est lui que le parseur,
    la récupération d'appel et l'historique voient."""

    def __init__(self, llm):
        self._llm, self.brut = llm, ""

    def __getattr__(self, nom):
        return getattr(self._llm, nom)

    def completions(self, **params):
        filet = _FiletCodeMontre()
        try:
            for morceau in self._llm.completions(**params):
                try:
                    contenu = morceau["choices"][0]["delta"].get("content") or ""
                except Exception:
                    contenu = None
                if not contenu:
                    yield morceau
                    continue
                transforme = filet.ajouter(contenu)
                self.brut += transforme
                if transforme == contenu:
                    yield morceau
                else:
                    delta = dict(morceau["choices"][0]["delta"],
                                 content=transforme)
                    choix = dict(morceau["choices"][0], delta=delta)
                    yield dict(morceau, choices=[choix]
                               + list(morceau["choices"][1:]))
        except Exception:
            # Panne en pleine réponse : le bloc gardé s'affiche quand même.
            reste = filet.vider()
            if reste:
                self.brut += reste
                yield {"choices": [{"delta": {"content": reste}}]}
            raise
        reste = filet.vider()
        if reste:
            self.brut += reste
            yield {"choices": [{"delta": {"content": reste}}]}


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


# Lot 19-5 : coupure internet / erreur passagère du modèle — attente
# puis reprise du même appel, sans perdre le travail. Seulement si RIEN
# n'a encore été émis pour cet essai (sinon texte ou code en double) et
# jamais après Stop. Délais injectables en test (monkeypatch).
DELAIS_REPRISE = (1.0, 3.0)
_MOTS_TRANSITOIRES = ("timed out", "timeout", "connection", "connexion",
                      "temporarily", "temporary", "overloaded", "rate limit",
                      "429", "502", "503", "504", "eof occurred",
                      "remote end closed", "network")


def _erreur_transitoire(e):
    if isinstance(e, (ConnectionError, TimeoutError)):
        return True
    code = getattr(e, "status_code", None) or getattr(e, "status", None)
    if isinstance(code, int) and (code == 429 or code >= 500):
        return True
    nom = type(e).__name__.lower()
    if any(m in nom for m in ("timeout", "connection", "ratelimit",
                              "internalserver", "serviceunavailable",
                              "apiconnection")):
        return True
    texte = str(e).lower()
    return any(m in texte for m in _MOTS_TRANSITOIRES)


def avec_reprise(parseur, arret_demande=lambda: False):
    """Enveloppe ``run_text_llm_corrige`` ; jamais deux couches, même rappelée."""
    parseur = getattr(parseur, "parseur_origine", parseur)

    def run_text_llm(llm, params):
        messages = list(params.get("messages") or [])
        reprises = 0
        essai = 0
        while essai <= RELANCES_MAX:
            garde = []           # texte d'une relance : montré seulement s'il répond
            espion, retenue = _Espion(llm), _Retenue()
            echec, code_emis, emis = None, False, False
            # Copie : le parseur ajoute sa consigne au 1er message à chaque appel.
            copie = dict(params, messages=[dict(m) for m in messages])
            try:
                flux = parseur(espion, copie)
                for sortie in flux:
                    if sortie.get("type") != "message":
                        reste = retenue.vider()
                        if reste:
                            garde.append({"type": "message", "content": reste})
                        yield from garde
                        garde, code_emis, emis = [], True, True
                        yield sortie
                    elif INCOMPLET in str(sortie.get("content")):
                        echec = sortie
                    else:
                        pret = retenue.ajouter(sortie.get("content") or "")
                        if pret and essai:
                            garde.append(dict(sortie, content=pret))
                        elif pret:
                            emis = True
                            yield dict(sortie, content=pret)
            except Exception as e:
                # Lot 19-5 : coupure/erreur passagère avant toute
                # émission : attente puis même appel, travail gardé.
                if (emis or code_emis or garde or arret_demande()
                        or reprises >= len(DELAIS_REPRISE)
                        or not _erreur_transitoire(e)):
                    raise
                time.sleep(DELAIS_REPRISE[reprises])
                reprises += 1
                continue
            brut, reste = espion.brut, retenue.vider()
            arret = arret_demande()          # flux coupé par Stop : ni code, ni relance
            code = None
            if not code_emis and not arret:
                code = recuperer(brut) if echec else recuperer_html(brut)
            if code:
                yield from garde
                yield code
                return
            # Ligne d'étape sans exécution : le code a été écrit comme du
            # texte. Un « # Étape » dans un bloc montré (~~~) ne compte pas.
            rate = echec is not None or (
                not code_emis
                and _ETAPE.search(_sans_blocs_montres(brut)) is not None)
            excuse = bool(essai) and not code_emis and _EXCUSE.search(brut) is not None
            if (rate or excuse) and essai == RELANCES_MAX and not arret:
                yield {"type": "message", "content": ABANDON}
                return
            if not (rate or excuse) or arret:
                yield from garde
                if reste:
                    yield {"type": "message", "content": reste}
                if echec:
                    yield echec
                return
            avant = brut.split("<", 1)[0].strip()
            messages = messages + [{"role": "assistant", "content": avant or "…"},
                                   {"role": "user", "content": RELANCE}]
            essai += 1

    run_text_llm.parseur_origine = parseur
    return run_text_llm
