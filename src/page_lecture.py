"""Lecture sûre d'une page https publique, en un seul essai.

Partie commune sortie de prix.py (lot 19-51) pour servir aussi aux
agents (outil page_lire) sans recopier le code : https seulement,
adresse publique vérifiée par page_securite avant l'appel et à chaque
redirection, redirection jamais vers un autre site, sans cookie, sans
connexion, sans faux navigateur. Un site qui refuse (401, 403, 429,
503, page de contrôle anti-robot) lève RefusSite : on ne contourne
jamais un blocage, pas de second essai.
"""

import html as html_module
import re
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

import page_securite

TAILLE_PAGE_MAX = 2 * 1024 * 1024
DELAI_PAGE = 10


class Erreur(Exception):
    """Phrase claire en français, jamais de trace."""


class RefusSite(Exception):
    """Le site refuse la lecture automatique : à dire, jamais contourné.

    Pas une Erreur : l'appelant ne doit pas essayer une autre page du
    même site, un refus arrête tout (pas de second essai)."""

    def __init__(self, url, raison=""):
        super().__init__(raison or "le site refuse la lecture")
        self.url = url
        self.raison = raison


def _hote(url):
    try:
        hote = (urllib.parse.urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""
    return hote[4:] if hote.startswith("www.") else hote


class RedirectionSure(urllib.request.HTTPRedirectHandler):
    """Une redirection ne sort jamais du site de départ, reste en https
    et repasse les contrôles de page_securite."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.lower().startswith("https://"):
            raise Erreur("le site renvoie vers une adresse non https")
        try:
            page_securite.valider_url(newurl)
        except page_securite.ErreurPage as e:
            raise Erreur(str(e))
        if _hote(newurl) != _hote(req.full_url):
            raise Erreur("le site renvoie vers une autre adresse")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def lire_page_https(url, delai=DELAI_PAGE,
                    agent_utilisateur="MarexGen/1.0 (lecture de page)"):
    """HTML d'une page https publique (2 Mo au plus). Refus du site ->
    RefusSite, autre problème -> Erreur, phrases en français."""
    try:
        page_securite.valider_url(url)
    except page_securite.ErreurPage as e:
        raise Erreur(str(e))
    if not url.lower().startswith("https://"):
        raise Erreur("adresse non https refusée")
    requete = urllib.request.Request(url, headers={
        "User-Agent": agent_utilisateur,
        "Accept": "text/html"})
    try:
        ouvreur = urllib.request.build_opener(RedirectionSure)
        with ouvreur.open(requete, timeout=delai) as reponse:
            type_contenu = reponse.headers.get_content_type()
            if type_contenu not in ("text/html", "application/xhtml+xml"):
                raise Erreur("page illisible (pas du HTML)")
            octets = reponse.read(TAILLE_PAGE_MAX + 1)
    except (Erreur, RefusSite):
        raise
    except urllib.error.HTTPError as e:
        # 503 : le plus souvent la page « vérification » d'un anti-robot.
        if e.code in (401, 403, 429, 503):
            raise RefusSite(url, f"le site refuse la lecture "
                                 f"(réponse {e.code})")
        if e.code == 404:
            raise Erreur("page absente sur ce site")
        raise Erreur(f"site en panne (réponse {e.code})")
    except Exception:
        raise Erreur("site injoignable")
    page = octets[:TAILLE_PAGE_MAX].decode("utf-8", errors="replace")
    # Page de contrôle anti-robot servie en 200 : même refus, un seul essai.
    sans_scripts = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", page)
    titre = re.search(r"(?is)<title[^>]*>(.*?)</title>", sans_scripts)
    texte = html_module.unescape(re.sub(r"<[^>]+>", " ", sans_scripts))
    cause = page_securite.refus_site(
        200, titre.group(1) if titre else "", texte)
    if cause:
        raise RefusSite(url, cause)
    return page


# ── HTML -> texte lisible ────────────────────────────────────────────────────
_BLOCS = {"p", "div", "section", "article", "header", "footer", "main",
          "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote",
          "pre", "table", "ul", "ol", "br", "hr"}
# Ni « input » (jamais refermé : tout le reste de la page disparaissait), ni
# « form » (des sites entiers vivent dans un seul formulaire).
_IGNORES = {"script", "style", "noscript", "svg", "iframe",
            "button", "select", "textarea"}


class _TextePage(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.morceaux = []
        self.ignore = 0
        self.titre = ""
        self._dans_titre = False

    def handle_starttag(self, balise, attrs):
        if balise in _IGNORES:
            self.ignore += 1
        elif balise == "title":
            self._dans_titre = True
        elif balise in _BLOCS:
            self.morceaux.append("\n")

    def handle_endtag(self, balise):
        if balise in _IGNORES and self.ignore:
            self.ignore -= 1
        elif balise == "title":
            self._dans_titre = False
        elif balise in _BLOCS:
            self.morceaux.append("\n")

    def handle_data(self, donnees):
        if self.ignore:
            return
        if self._dans_titre:
            self.titre += donnees
        else:
            self.morceaux.append(donnees)


def texte_depuis_html(page, maximum=500_000):
    """(titre, texte) d'une page HTML : les blocs deviennent des lignes,
    les scripts et formulaires disparaissent. Texte borné."""
    analyseur = _TextePage()
    try:
        analyseur.feed(page or "")
        analyseur.close()
    except Exception:
        pass
    lignes = []
    for ligne in "".join(analyseur.morceaux).split("\n"):
        propre = " ".join(ligne.split())
        if propre:
            lignes.append(propre)
    texte = "\n".join(lignes)[:maximum]
    return " ".join(analyseur.titre.split())[:300], texte
