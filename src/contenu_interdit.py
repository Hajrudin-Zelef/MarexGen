"""Contenus que MarexGen refuse toujours, Godmode compris : pornographie,
abus sur mineurs, violences réelles filmées.

Contrôle sur les MOTS (nom, dossier, titre, adresse, recherche) : l'image n'est
pas analysée. Mêmes règles que win/fichiers/interdit.go ; les deux sont vérifiées
par tests/contenu_interdit.json.
"""
import re
import unicodedata

# Mots courants qui contiennent un motif refusé.
_INNOCENTS = re.compile(r"pornic(?:het)?\b|\bx (?:men|files|factor)\b")

# Accès par le web : l'actualité et le droit restent lisibles.
_ACCES = re.compile(
    r"p[o0]rn|\bxxx\b|\bhentai|\bsex ?tapes?\b|\b(?:videos?|films?) (?:de |x )?sexe\b|\bsex videos?\b|"
    r"\bvideos? x\b|\bfilms? x\b|\bx rated\b|\bxvideos|\bxnxx|\bxhamster|\bredtube|\bbrazzers|\bonlyfans|"
    r"\bnudes\b|\bmasturbat|\bfellation|\bblowjob|\bgangbang|\berotique|\berotic|\bupskirt|"
    r"\bzoophil|\bbestiality\b|\bsnuff (?:movies?|films?|videos?)\b|\bvideos? de (?:viol|decapitation|torture)\b|"
    r"\bbeheading videos?\b")
# Lecture d'un média : plus strict.
_MEDIA = re.compile(r"/ sexe? /|\bpedo(?:phil|criminel|sexuel)|\bpaedophil|\bdecapitation\b|\bbeheading\b|\bsnuff\b")
_OUTIL_WEB = re.compile(r"\bbrowse\b|media\.py|sites\.py|web\.py|images\.py|https?://|\bwebbrowser\b|yt[-_]dlp|\bplaywright\b|"
                        r"\brequests\b|\burllib\b|\bhttpx\b|\bcurl\b|\bwget\b|\bos\.startfile\b|\bstart-process\b|\bvlc\b",
                        re.IGNORECASE)


def _normaliser(texte):
    texte = unicodedata.normalize("NFKD", str(texte or "")).casefold()
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    texte = re.sub(r"[\\/]+", " / ", texte)        # « Vidéos\\X.mp4 » n'est pas « vidéos x »
    return _INNOCENTS.sub(" ", re.sub(r"[^a-z0-9/]+", " ", texte))


def media_interdit(texte):
    """Nom, chemin, titre ou recherche d'une vidéo ou d'une musique."""
    t = _normaliser(texte)
    return bool(_ACCES.search(t) or _MEDIA.search(t))


def code_vers_contenu_interdit(code):
    """Bloc de code qui chercherait ou ouvrirait un tel contenu. Un texte qui
    en parle seulement (document, filtre) n'est pas bloqué."""
    code = str(code or "")
    if not _OUTIL_WEB.search(code):
        return False
    if re.search(r"(?:media|sites)\.py|\bvlc\b", code, re.IGNORECASE):
        return media_interdit(code)
    return bool(_ACCES.search(_normaliser(code)))
