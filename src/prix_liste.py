"""Lot 19-56 : lire une page de résultats de boutique.

Chaque boutique a son gabarit : on ne se fie donc pas aux noms de classes.
On part des prix affichés et on remonte jusqu'au bloc qui contient le nom du
produit. Le tri garde ce qui répond à la demande : « 10 kVA » n'est ni
« 1000 VA » ni « 20 kVA ». Fonctions pures, aucun nom de site dans le code.
"""
import decimal
import re
import unicodedata
import urllib.parse
from html.parser import HTMLParser

import page_lecture

PAR_SITE = 12

_VIDES = {"img", "br", "input", "hr", "link", "meta", "source", "wbr", "area",
          "col", "embed", "base", "track", "param"}
_MUETS = {"script", "style", "noscript", "template", "svg", "select",
          "textarea", "iframe"}
_TITRES = {"h1", "h2", "h3", "h4", "h5", "h6"}
# Fermeture souvent oubliée : une nouvelle balise ferme la précédente.
_AUTO = {"li", "tr", "td", "th", "option", "p"}
_BARRES = {"del", "s", "strike"}
_CLASSES_BARREES = {"regular-price", "old-price", "price-old", "was-price",
                    "compare-at-price", "prix-barre", "price--compare"}
_CLASSES_CACHEES = {"sr-only", "visually-hidden", "screen-reader-text",
                    "visuallyhidden"}

_NB = r"(?:\d{1,3}(?:[ .,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)"
_DEV = r"(?:F ?CFA|CFA|XOF|F|€|EUR|euros?|\$|USD)"
_MONTANT = rf"(?:{_NB} ?{_DEV}|{_DEV} ?{_NB})"
_RE_PRIX = re.compile(
    rf"(?P<avant>[a-zà-ÿ][a-zà-ÿ' ]{{0,24}} ?:? ?)?(?P<un>{_MONTANT})"
    rf"(?: ?[-–—] ?(?P<deux>{_MONTANT}))? ?\(?(?P<taxe>HT|TTC|H\.T\.?|T\.T\.C\.?)?\)?\*?",
    re.IGNORECASE)
_AVANT = re.compile(r"(prix|price|tarif|a partir de|des|from|sale|regular|"
                    r"promo|ttc|ht|now|seulement)\b")
_PARTIR = re.compile(r"a partir de|\bdes\b|\bfrom\b")
_ACTIONS = re.compile(r"^(ajouter|acheter|voir|details?|apercu|comparer|lire|"
                      r"choix|commander|demander|plus|add|view|quick|select|"
                      r"read|en savoir|favoris|wishlist|promo)\b")
_RIEN = re.compile(r"aucune? (?:produit|resultat|article)|\b0 (?:resultat|"
                   r"produit|article)|no (?:results?|products?)\b|nothing "
                   r"found|n.avons (?:rien|pas) trouve|pas de resultat")
_STOCK = re.compile(r"en stock|rupture(?: de stock)?|sur commande|epuise|"
                    r"indisponible|out of stock")


def simple(texte):
    texte = "".join(c for c in unicodedata.normalize("NFD", str(texte).lower())
                    if not unicodedata.combining(c))
    texte = re.sub(r"(\d) ?[\"″”]", r"\1 pouces ", texte.replace("’", "'"))
    return re.sub(r"\s+", " ", texte).strip()


# ── la page en arbre ────────────────────────────────────────────────────────
class _Noeud:
    __slots__ = ("balise", "attrs", "classes", "parent", "enfants", "_texte")

    def __init__(self, balise, attrs, parent):
        self.balise, self.attrs, self.parent = balise, attrs, parent
        self.classes = set((attrs.get("class") or "").lower().split())
        self.enfants, self._texte = [], None

    def texte(self):
        if self._texte is None:
            # Pile explicite : une page mal fermée peut être très profonde.
            morceaux, pile = [], [self]
            while pile:
                noeud = pile.pop()
                if isinstance(noeud, str):
                    morceaux.append(noeud)
                elif not noeud.classes & _CLASSES_CACHEES or noeud is self:
                    pile.extend(reversed(noeud.enfants))
            self._texte = re.sub(r"\s+", " ", " ".join(morceaux)).strip()
        return self._texte

    def descendants(self):
        pile = [self]
        while pile:
            noeud = pile.pop()
            yield noeud
            pile.extend(e for e in reversed(noeud.enfants)
                        if not isinstance(e, str))

    def ancetres(self):
        noeud = self.parent
        while noeud is not None:
            yield noeud
            noeud = noeud.parent


class _Arbre(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.racine = self.courant = _Noeud("racine", {}, None)
        self.textes, self.muet = [], 0

    def handle_starttag(self, balise, attrs):
        if balise in _MUETS:
            self.muet += 1
        if self.muet:
            return
        if balise in _AUTO and self.courant.balise == balise:
            self.courant = self.courant.parent
        noeud = _Noeud(balise, {c: v or "" for c, v in attrs}, self.courant)
        self.courant.enfants.append(noeud)
        if balise not in _VIDES:
            self.courant = noeud

    def handle_startendtag(self, balise, attrs):
        if balise not in _MUETS:
            self.handle_starttag(balise, attrs)
            if balise not in _VIDES and not self.muet:
                self.courant = self.courant.parent

    def handle_endtag(self, balise):
        if balise in _MUETS:
            self.muet = max(0, self.muet - 1)
            return
        if self.muet:
            return
        noeud = self.courant
        while noeud is not None and noeud.balise != balise:
            noeud = noeud.parent
        if noeud is not None and noeud.parent is not None:
            self.courant = noeud.parent

    def handle_data(self, texte):
        if not self.muet and texte.strip():
            self.courant.enfants.append(texte)
            if re.search(r"\d", texte):
                self.textes.append(self.courant)


# ── prix ────────────────────────────────────────────────────────────────────
def lire_montant(texte):
    """« 4 039 000 F CFA », « 1 463,93 € », « CFA 25,000 » -> (prix, devise)."""
    nombre = re.search(_NB, texte).group(0).replace(" ", "")
    devise = "XOF"
    if re.search(r"€|eur", texte, re.IGNORECASE):
        devise = "EUR"
    elif re.search(r"\$|usd", texte, re.IGNORECASE):
        devise = "USD"
    decimales = re.search(r"[.,](\d{1,2})$", nombre)
    entier = re.sub(r"[.,]", "", nombre[:decimales.start()] if decimales else nombre)
    prix = decimal.Decimal(entier + ("." + decimales.group(1) if decimales else ""))
    # Sous 100 FCFA : compteur, panier vide, jamais un prix d'achat.
    return (prix, devise) if prix > (99 if devise == "XOF" else 0) else None


def _prix_de(noeud):
    texte = noeud.texte()
    if len(texte) > 70:
        return None
    m = _RE_PRIX.fullmatch(texte)
    avant = simple(m.group("avant") or "") if m else ""
    if not m or (avant and not _AVANT.match(avant)):
        return None
    un = lire_montant(m.group("un"))
    if un is None:
        return None
    deux = lire_montant(m.group("deux")) if m.group("deux") else None
    return {"prix": un[0], "devise": un[1],
            "fourchette": bool(deux and deux[0] != un[0]),
            "partir": bool(_PARTIR.search(avant)),
            "taxe": re.sub(r"\.", "", m.group("taxe") or "").lower()}


def _barre(noeud):
    return any(n.balise in _BARRES or n.classes & (_CLASSES_BARREES | _CLASSES_CACHEES)
               for n in (noeud, *noeud.ancetres()))


# ── produit autour d'un prix ────────────────────────────────────────────────
def _lien_de(noeud, base):
    for n in (noeud, *noeud.descendants(), *noeud.ancetres()):
        if n.balise == "a" and n.attrs.get("href"):
            lien = urllib.parse.urljoin(base, n.attrs["href"].strip())
            if lien.startswith("https://") \
                    and page_lecture._hote(lien) == page_lecture._hote(base):
                return lien.split("#")[0]
    return ""


def _noms(bloc, base):
    """{adresse ou nom: (nom, lien)} des produits nommés dans un bloc."""
    titres, liens = {}, {}
    for n in bloc.descendants():
        if n.balise in _TITRES:
            nom, lien = n.texte(), _lien_de(n, base)
            if len(nom) >= 5 and lien and not _prix_de(n):
                titres.setdefault(lien.split("?")[0], (nom, lien))
        elif n.balise == "a" and n.attrs.get("href"):
            nom, lien = n.texte() or n.attrs.get("title", "").strip(), _lien_de(n, base)
            if len(nom) >= 8 and lien and len(nom) <= 250 \
                    and not _ACTIONS.match(simple(nom)) and not _prix_de(n):
                cle = lien.split("?")[0]
                if len(nom) > len(liens.get(cle, ("",))[0]):
                    liens[cle] = (nom, lien)
    return titres or liens


def _nom_entier(nom, bloc):
    """Nom coupé par « … » : la photo ou le lien porte souvent le nom entier."""
    court = re.sub(r"\s*(?:\.{3}|…)$", "", nom)
    if court == nom:
        return nom
    for n in bloc.descendants():
        for cle in ("title", "alt"):
            entier = n.attrs.get(cle, "").strip()
            if len(entier) > len(court) and simple(entier).startswith(simple(court)):
                return entier
    return court


def _carte_de(noeud, base):
    bloc = noeud
    for bloc in (noeud, *noeud.ancetres()):
        if bloc.balise in ("body", "html", "racine"):
            return None
        noms = _noms(bloc, base)
        if noms:
            # Plusieurs produits d'un coup : ce prix n'appartient à aucun.
            return (bloc, *next(iter(noms.values()))) if len(noms) == 1 else None
    return None


def lire_liste(page, base):
    """{"offres": [...], "noms": [(nom, lien)], "vide": bool} d'une page."""
    arbre = _Arbre()
    try:
        arbre.feed(page)
        arbre.close()
    except Exception:
        pass                            # page abîmée : on garde ce qui est lu
    cartes, vus = {}, set()
    for noeud in arbre.textes:
        # Le plus grand bloc qui n'est encore qu'un prix : « à partir de »
        # et « TTC » sont souvent dans une balise voisine.
        trouve = None
        for n in (noeud, *noeud.ancetres()):
            if len(n.texte()) > 70:
                break
            trouve = n if _prix_de(n) else trouve
        if trouve is None or id(trouve) in vus or _barre(noeud):
            continue
        vus.add(id(trouve))
        carte = _carte_de(trouve, base)
        if carte:
            bloc, nom, lien = carte
            cartes.setdefault(lien.split("?")[0], (bloc, nom, lien, []))[3].append(
                _prix_de(trouve))
    offres = []
    for bloc, nom, lien, prix in cartes.values():
        stock = _STOCK.search(simple(bloc.texte()))
        offres.append({**_prix_final(prix), "designation": _nom_entier(nom, bloc)[:200],
                       "url": lien, "stock": stock.group(0) if stock else ""})
    return {"offres": offres, "noms": list(_noms(arbre.racine, base).values()),
            "vide": bool(_RIEN.search(simple(arbre.racine.texte())))}


def _prix_final(prix):
    valeurs = {p["prix"] for p in prix}
    base = {"devise": prix[0]["devise"], "taxe": "", "a_choisir": False,
            "a_partir_de": any(p["partir"] for p in prix)}
    par_taxe = {p["taxe"]: p["prix"] for p in prix if p["taxe"]}
    if any(p["fourchette"] for p in prix):
        return {**base, "prix": None, "a_choisir": True}
    if len(par_taxe) == 2 and len(valeurs) == 2:
        return {**base, "prix": par_taxe["ht"], "taxe": "ht"}
    if len(valeurs) > 1:
        return {**base, "prix": None, "a_choisir": True}
    # Même montant écrit HT et TTC : le site ne dit pas lequel est vrai.
    return {**base, "prix": prix[0]["prix"],
            "taxe": next(iter(par_taxe)) if len(par_taxe) == 1 else ""}


# ── ce qui répond à la demande ──────────────────────────────────────────────
_UNITES = {"kva": ("va", 1000), "va": ("va", 1), "kw": ("w", 1000), "w": ("w", 1),
           "to": ("go", 1000), "tb": ("go", 1000), "go": ("go", 1), "gb": ("go", 1),
           "ah": ("ah", 1), "v": ("v", 1), "port": ("port", 1), "u": ("u", 1),
           "pouce": ("pouce", 1), "btu": ("btu", 1), "cv": ("cv", 1), "m": ("m", 1)}
_RE_QUANTITE = re.compile(
    r"(?<![a-z0-9.,])(\d{1,3}(?: \d{3})+|\d+(?:[.,]\d+)?)[ -]?("
    + "|".join(sorted(_UNITES, key=len, reverse=True)) + r")s?(?![a-z0-9])")
_PETITS = {"le", "la", "les", "un", "une", "de", "du", "des", "et", "ou", "pour",
           "avec", "sans", "a", "au", "en", "l", "d", "prix"}


def quantites(texte):
    """{unité: {valeurs}} ; 10 kVA et 10 000 VA sont la même chose."""
    lues = {}
    for nombre, unite in _RE_QUANTITE.findall(simple(texte)):
        famille, facteur = _UNITES[unite]
        valeur = decimal.Decimal(nombre.replace(" ", "").replace(",", ".")) * facteur
        lues.setdefault(famille, set()).add(valeur)
    return lues


def _mots(texte):
    return [m[:-1] if len(m) > 3 and m[-1] in "sx" else m
            for m in re.findall(r"[a-z0-9]+", _RE_QUANTITE.sub(" ", simple(texte)))
            if m not in _PETITS]


def _a_le_mot(mot, texte, mots, colle):
    if mot.isdigit():
        return mot in re.findall(r"\d+", texte)
    return mot in colle if len(mot) > 2 else mot in mots


def accord(demande, nom):
    """0 à 1 : part de la demande retrouvée ; 0 = hors sujet, ou une autre
    capacité que celle demandée."""
    voulues, lues = quantites(demande), quantites(nom)
    if any(u in lues and not lues[u] & v for u, v in voulues.items()):
        return 0
    texte = simple(nom)
    mots_nom, colle = set(_mots(nom)), re.sub(r"[^a-z0-9]", "", texte)
    mots = _mots(demande)
    trouves = sum(_a_le_mot(m, texte, mots_nom, colle) for m in mots)
    if mots and trouves * 2 < len(mots):
        return 0
    exactes = sum(u in lues for u in voulues)
    total = len(mots) + len(voulues)
    if not mots and not exactes and total:
        return 0
    return (trouves + exactes) / total if total else 1
