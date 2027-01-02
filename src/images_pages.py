"""Lot 19-57 : la photo d'une carte vient de la page déjà lue.

Quand une page est lue (agents : ``_page_lire`` ; page sans fenêtre :
``page_service`` au moment de l'instantané), on garde seulement
l'adresse de sa photo, sans rouvrir la page et sans télécharger le
fichier : ``<données>/images_pages.json``, 400 entrées au plus, les
plus anciennes sortent. Ordre de choix : image du produit dans le
JSON-LD ``Product``, puis ``og:image``, puis ``twitter:image``.
Adresse rendue complète, ``https`` seulement, passée par
``page_securite.valider_url`` (adresse locale ou privée refusée).

Une image générale du site n'est pas une photo de produit : la même
adresse d'image pour deux pages différentes du même site est marquée
``generale`` et n'est utilisée pour aucune des deux.

Fichier abîmé : on repart de zéro, sans erreur. Une panne ici ne doit
jamais empêcher la lecture d'une page ni une réponse : les appelants
entourent l'appel, et ``noter_page`` ne lève pas.
"""

import json
import os
import threading
import urllib.parse
from html.parser import HTMLParser

import ecriture
import page_securite

MAX_ENTREES = 400
MAX_URL = 2000
FICHIER = "images_pages.json"

_VERROU = threading.Lock()


def _chemin(donnees=None):
    return os.path.join(donnees or page_securite.dossier_donnees(),
                        FICHIER)


def normaliser_url(url):
    """Forme de comparaison d'une adresse de page : schéma et site en
    minuscules, « www. », port par défaut et fragment retirés, le
    reste tel quel. "" si illisible ou pas https. Jamais ouverte :
    certains sites ne répondent qu'avec « www. »."""
    brut = str(url or "").strip()
    if not brut or len(brut) > MAX_URL:
        return ""
    try:
        morceaux = urllib.parse.urlsplit(brut)
        port = morceaux.port
    except ValueError:
        return ""
    if morceaux.scheme.lower() != "https" or not morceaux.hostname:
        return ""
    if morceaux.username or morceaux.password:
        return ""
    hote = morceaux.hostname.lower()
    if hote.startswith("www.") and "." in hote[4:]:
        hote = hote[4:]
    if ":" in hote:                      # IPv6 littérale
        hote = f"[{hote}]"
    if port and port != 443:
        hote = f"{hote}:{port}"
    return urllib.parse.urlunsplit(
        ("https", hote, morceaux.path or "/", morceaux.query, ""))


def _site(url):
    """Le site d'une adresse, pour l'image générale : nom sans www."""
    hote = (urllib.parse.urlsplit(str(url or "")).hostname or "").lower()
    return hote[4:] if hote.startswith("www.") else hote


def _image_valide(brute, url_page, resolveur=None):
    """Adresse d'image complète et https, validée, ou ""."""
    brut = brute.strip() if isinstance(brute, str) else ""
    if not brut or len(brut) > MAX_URL:
        return ""
    complete = urllib.parse.urljoin(url_page, brut)
    if not complete.lower().startswith("https://"):
        return ""                        # http refusé, jamais relevé
    if len(complete) > MAX_URL:
        return ""
    try:
        page_securite.valider_url(complete, resolveur=resolveur)
    except Exception:
        return ""                        # privée, locale, introuvable…
    return complete


def _images_jsonld(texte):
    """Adresses d'image des produits d'un bloc JSON-LD, dans l'ordre."""
    try:
        donnees = json.loads(texte)
    except (ValueError, TypeError):
        return []
    trouvees = []

    def images_de(valeur):
        if isinstance(valeur, str):
            trouvees.append(valeur)
        elif isinstance(valeur, list):
            for element in valeur:
                images_de(element)
        elif isinstance(valeur, dict):
            for cle in ("url", "contentUrl"):
                if isinstance(valeur.get(cle), str):
                    trouvees.append(valeur[cle])
                    break

    def visiter(noeud):
        if isinstance(noeud, list):
            for element in noeud:
                visiter(element)
        elif isinstance(noeud, dict):
            genre = noeud.get("@type")
            genres = genre if isinstance(genre, list) else [genre]
            if "Product" in genres:
                images_de(noeud.get("image"))
            for valeur in noeud.values():
                if isinstance(valeur, (dict, list)):
                    visiter(valeur)

    visiter(donnees)
    return trouvees


class _Balises(HTMLParser):
    """Les balises qui portent la photo : JSON-LD, og:image,
    twitter:image. Le reste de la page ne nous regarde pas."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.jsonld = []
        self.og = ""
        self.twitter = ""
        self._dans_jsonld = False
        self._morceaux = []

    def handle_starttag(self, balise, attributs):
        attrs = {str(cle).lower(): (valeur or "")
                 for cle, valeur in attributs}
        if balise == "script" and \
                attrs.get("type", "").strip().lower() == \
                "application/ld+json":
            self._dans_jsonld = True
            self._morceaux = []
        elif balise == "meta":
            contenu = attrs.get("content", "").strip()
            if not contenu:
                return
            if attrs.get("property", "").strip().lower() == "og:image" \
                    and not self.og:
                self.og = contenu
            elif attrs.get("name", "").strip().lower() == \
                    "twitter:image" and not self.twitter:
                self.twitter = contenu

    def handle_data(self, donnees):
        if self._dans_jsonld:
            self._morceaux.append(donnees)

    def handle_endtag(self, balise):
        if balise == "script" and self._dans_jsonld:
            self._dans_jsonld = False
            self.jsonld.append("".join(self._morceaux))
            self._morceaux = []


def balises_depuis_html(html):
    """{jsonld: [textes], og, twitter} d'un HTML déjà lu."""
    analyseur = _Balises()
    try:
        analyseur.feed(str(html or ""))
        analyseur.close()
    except Exception:
        pass                             # HTML abîmé : ce qui est lu suffit
    return {"jsonld": analyseur.jsonld, "og": analyseur.og,
            "twitter": analyseur.twitter}


def extraire_image(balises, url_page, resolveur=None):
    """La photo de la page, ou "". ``balises`` : le dict de
    ``balises_depuis_html`` (ou rendu par la page sans fenêtre).
    Ordre : JSON-LD Product, og:image, twitter:image ; la première
    adresse valide gagne, une adresse refusée laisse la suivante."""
    if not normaliser_url(url_page) or not isinstance(balises, dict):
        return ""
    candidates = []
    for texte in balises.get("jsonld") or ():
        if isinstance(texte, str):
            candidates.extend(_images_jsonld(texte))
    candidates.append(balises.get("og"))
    candidates.append(balises.get("twitter"))
    for candidate in candidates:
        image = _image_valide(candidate, url_page, resolveur)
        if image:
            return image
    return ""


def charger(donnees=None):
    """Les entrées gardées, de la plus ancienne à la plus récente.
    Fichier absent ou abîmé : on repart de zéro, sans erreur."""
    try:
        with open(_chemin(donnees), encoding="utf-8") as fichier:
            brut = json.load(fichier)
    except (OSError, ValueError):
        return []
    entrees_brutes = brut.get("entrees") if isinstance(brut, dict) else None
    if not isinstance(entrees_brutes, list):
        return []
    entrees = []
    for entree in entrees_brutes:
        if not isinstance(entree, dict):
            continue
        url = normaliser_url(entree.get("url"))
        image = str(entree.get("image") or "").strip()
        if url and image.lower().startswith("https://") \
                and len(image) <= MAX_URL:
            entrees.append({"url": url, "image": image,
                            "generale": bool(entree.get("generale"))})
    return entrees[-MAX_ENTREES:]


def _marquer_generales(entrees):
    """Même image, deux pages différentes du même site : générale,
    donc utilisée pour aucune des deux. Recalculé à chaque écriture :
    si une page change de photo, l'autre redevient utilisable."""
    par_image = {}
    for entree in entrees:
        par_image.setdefault((_site(entree["url"]), entree["image"]),
                             set()).add(entree["url"])
    for entree in entrees:
        entree["generale"] = len(
            par_image[(_site(entree["url"]), entree["image"])]) > 1
    return entrees


def noter(url_page, image, donnees=None):
    """Garde l'adresse de la photo d'une page lue. Rend l'adresse
    gardée, ou "" si la page ou l'image ne convient pas."""
    url = normaliser_url(url_page)
    image = str(image or "").strip()
    if not url or not image.lower().startswith("https://") \
            or len(image) > MAX_URL:
        return ""
    with _VERROU:
        entrees = [e for e in charger(donnees) if e["url"] != url]
        entrees.append({"url": url, "image": image, "generale": False})
        entrees = _marquer_generales(entrees[-MAX_ENTREES:])
        ecriture.ecrire_json(_chemin(donnees), {"entrees": entrees})
    return image


def noter_page(url_page, html=None, balises=None, donnees=None,
               resolveur=None):
    """À la lecture d'une page : extraire puis garder sa photo.
    Ne lève jamais ; rend l'adresse gardée ou ""."""
    try:
        if balises is None:
            if not html:
                return ""
            balises = balises_depuis_html(html)
        image = extraire_image(balises, url_page, resolveur=resolveur)
        if not image:
            return ""
        return noter(url_page, image, donnees=donnees)
    except Exception:
        return ""


def image_pour(url_page, donnees=None):
    """La photo gardée pour cette page, ou "" (absente, ou générale
    du site). Ne lève jamais."""
    try:
        url = normaliser_url(url_page)
        if not url:
            return ""
        for entree in charger(donnees):
            if entree["url"] == url:
                return "" if entree["generale"] else entree["image"]
    except Exception:
        pass
    return ""
