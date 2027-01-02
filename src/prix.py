"""Lot 18-9 : recherche de prix fournisseurs.

    python prix.py fournisseurs-lire            (lecture)
    python prix.py fournisseurs-ecrire          (JSON sur stdin, appli seule)
    python prix.py chercher    {mots}           (lecture)
    python prix.py lire        {url}            (lecture)
    python prix.py noter       {offres}         (écriture dans les données)
    python prix.py historique  {mots} ou {cle}  (lecture)
    python prix.py calculer    {achat…}         (lecture)
    python prix.py oublier     {id}             (appli seule)

Une ligne JSON sur stdout, erreurs courtes en français, jamais de trace.
Les sites où la société ACHÈTE (à ne pas confondre avec « Nos sites »,
les sites de vente de documents.py, dont on réutilise la lecture des
cartes produit). Le prix est lu par le code dans la page, jamais deviné :
JSON-LD, puis microdonnées, puis cartes produit. Un site qui refuse la
lecture (401, 403, 429, anti-robot) rend « a_ouvrir » : on ne contourne
jamais un blocage, pas de faux navigateur, pas de second essai.

Données (jamais dans le dépôt) : <données>/prix/{fournisseurs.json,
historique.json, taux.json}. Le lien entre une ligne de devis et son
offre reste ici : achat, transport, douane, marge et bénéfice ne vont
jamais dans le devis (ni Word, ni PDF, ni Excel, ni JSON, ni aperçu).
"""
import concurrent.futures
import datetime
import decimal
import html as html_module
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET

RACINE = os.path.dirname(os.path.abspath(__file__))
if RACINE not in sys.path:
    sys.path.insert(0, RACINE)
import documents  # noqa: E402
import page_lecture  # noqa: E402
import page_securite  # noqa: E402
import prix_liste  # noqa: E402
import prix_logos  # noqa: E402
import prix_sites  # noqa: E402

Erreur = documents.Erreur

TAXES = ("ht", "ttc", "inconnu")
SITES_MAX = 200                 # prix_sites n'en lit que quelques-uns
HISTORIQUE_MAX = 5000
OFFRES_MAX = 50
DELAI_TOTAL = 35
DELAI_PAGE = 10
TAILLE_PAGE_MAX = 2 * 1024 * 1024
# Parité fixe euro / franc CFA, sans appel réseau.
TAUX_EUR_XOF = decimal.Decimal("655.957")
# Cours du jour de la Banque centrale européenne (autres devises).
URL_BCE = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
TAUX_CACHE_HEURES = 24

REGLAGES_DEFAUT = {"marge_pct": "", "marges_categories": [],
                   "arrondi": 100, "tva_achat_pct": 18}


# Le site refuse la lecture automatique : à ouvrir, jamais contourné.
# Pas une Erreur : documents._chercher_sur_site rattrape Erreur pour
# essayer une autre page du même site ; un refus doit tout arrêter
# (pas de second essai). Lecture commune : page_lecture (lot 19-51).
_RefusSite = page_lecture.RefusSite


# ── dossiers et magasins ────────────────────────────────────────────────────
def dossier_prix():
    return os.path.join(documents.dossier_donnees(), "prix")


def _chemin(nom):
    return os.path.join(dossier_prix(), nom)


def _assurer():
    os.makedirs(dossier_prix(), exist_ok=True)


def _nombre(valeur):
    """Decimal -> nombre JSON (entier si rond, sinon décimal)."""
    if valeur is None:
        return None
    d = valeur if isinstance(valeur, decimal.Decimal) \
        else decimal.Decimal(str(valeur))
    if d == d.to_integral_value():
        return int(d)
    return float(d.normalize())


def _decimal_prix(valeur):
    """Prix lu dans une page ou reçu en JSON -> Decimal ou None.

    Texte : documents._analyser_prix (« 385 000 », « 385.000 »,
    « 1 250,50 »). Nombre JSON : tel quel, jamais via float binaire
    pour la suite des calculs."""
    if valeur is None or isinstance(valeur, bool):
        return None
    if isinstance(valeur, (int, float)):
        try:
            d = decimal.Decimal(str(valeur))
        except decimal.InvalidOperation:
            return None
        return d if d.is_finite() and d > 0 else None
    lu = documents._analyser_prix(str(valeur))
    if lu is None:
        return None
    d = decimal.Decimal(str(lu))
    return d if d > 0 else None


# ── sites fournisseurs et réglages ──────────────────────────────────────────
def _valider_adresse(adresse, libelle="adresse du site"):
    adresse = documents._texte(adresse)
    if adresse and "://" not in adresse:
        adresse = "https://" + adresse
    parties = urllib.parse.urlsplit(adresse)
    if parties.scheme != "https" or not parties.hostname \
            or parties.username or parties.password \
            or any(c.isspace() for c in adresse) \
            or "." not in parties.hostname:
        raise Erreur(f"{libelle} illisible ou non https : « {adresse} » "
                     "(adresse https publique attendue)")
    return adresse


def _classement(brut):
    """Genre, rayons et mots d'un site (prix_sites) ; absents ou faux :
    boutique sans rayon, toujours candidate."""
    def liste(valeur, maxi):
        valeur = valeur if isinstance(valeur, list) else []
        propres = [documents._texte(v)[:60] for v in valeur
                   if isinstance(v, str)]
        return list(dict.fromkeys(v for v in propres if v))[:maxi]

    genre = brut.get("genre")
    return {"genre": genre if genre in prix_sites.GENRES else "boutique",
            "rayons": [r for r in liste(brut.get("rayons"), 12)
                       if r in prix_sites.RAYONS or r == "generaliste"],
            "mots": liste(brut.get("mots"), 60)}


def _valider_site_fournisseur(brut):
    if not isinstance(brut, dict):
        raise Erreur("site fournisseur : objet attendu")
    adresse = _valider_adresse(brut.get("adresse")).rstrip("/")
    recherche = documents._texte(brut.get("recherche"))
    if recherche:
        if "{mots}" not in recherche:
            raise Erreur("adresse de recherche : elle doit contenir "
                         "« {mots} » à la place des mots cherchés")
        recherche = _valider_adresse(
            recherche.replace("{mots}", "mots-a-chercher-xyz"),
            "adresse de recherche").replace(
                "mots-a-chercher-xyz", "{mots}", 1)
        if documents._hote(recherche) != documents._hote(adresse):
            raise Erreur("adresse de recherche : elle doit être sur le "
                         "même site que l'adresse du fournisseur")
    prix = documents._texte(brut.get("prix")).lower() or "inconnu"
    if prix not in TAXES:
        raise Erreur("prix du site : ht, ttc ou inconnu")
    devise = (documents._texte(brut.get("devise")) or "XOF").upper()
    if not re.fullmatch(r"[A-Z]{3}", devise):
        raise Erreur(f"devise illisible : « {devise} » (XOF, EUR, USD…)")
    return {"id": str(brut.get("id") or uuid.uuid4().hex)[:64],
            "nom": documents._texte(brut.get("nom"))[:120]
            or urllib.parse.urlsplit(adresse).hostname,
            "adresse": adresse, "recherche": recherche, "prix": prix,
            "devise": devise,
            "pays": documents._texte(brut.get("pays"))[:60],
            **_classement(brut)}


def _pct_ou_vide(valeur, libelle, maxi=1000):
    if valeur in (None, ""):
        return ""
    nombre = documents._decimal(valeur, libelle)
    if nombre < 0 or nombre > maxi:
        raise Erreur(f"{libelle} : entre 0 et {maxi} %")
    return _nombre(nombre)


def _valider_reglages(brut):
    brut = brut if isinstance(brut, dict) else {}
    categories = []
    for entree in brut.get("marges_categories") or []:
        if not isinstance(entree, dict):
            continue
        categorie = documents._texte(entree.get("categorie"))[:60]
        marge = _pct_ou_vide(entree.get("marge_pct"),
                             "marge de la catégorie")
        if categorie and marge != "":
            categories.append({"categorie": categorie, "marge_pct": marge})
    arrondi = brut.get("arrondi", 100)
    if arrondi in (None, ""):
        arrondi = 100
    arrondi = documents._decimal(arrondi, "arrondi")
    if arrondi <= 0 or arrondi > 100000:
        raise Erreur("arrondi : un nombre de FCFA positif (100 par défaut)")
    tva = brut.get("tva_achat_pct", 18)
    return {"marge_pct": _pct_ou_vide(brut.get("marge_pct"), "marge"),
            "marges_categories": categories[:50],
            "arrondi": int(arrondi),
            "tva_achat_pct": _pct_ou_vide(tva, "TVA d'achat", maxi=100)}


def _lire_fournisseurs():
    _assurer()
    magasin, avertissements = documents._lire_json_magasin(
        _chemin("fournisseurs.json"),
        {"version": 1, "sites": [], "reglages": dict(REGLAGES_DEFAUT)},
        "des fournisseurs")
    sites = []
    for brut in magasin.get("sites") or []:
        try:
            sites.append(_valider_site_fournisseur(brut))
        except Erreur:
            continue                    # une ligne abîmée ne bloque pas tout
    try:
        reglages = _valider_reglages(magasin.get("reglages"))
    except Erreur:
        reglages = dict(REGLAGES_DEFAUT)
    return sites, reglages, avertissements


def fournisseurs_lire():
    sites, reglages, avertissements = _lire_fournisseurs()
    return {"sites": sites, "reglages": reglages,
            "avertissements": avertissements}


def fournisseurs_ecrire(brut):
    # Réservé à l'écran de l'appli, refusé au code de SAM même en
    # Godmode : la preuve est exigée ici, dans la fonction.
    documents._reserve_appli("l'écran des réglages des fournisseurs")
    brut = brut or {}
    if not isinstance(brut.get("sites"), list):
        raise Erreur("sites fournisseurs : liste attendue")
    if len(brut["sites"]) > SITES_MAX:
        raise Erreur(f"{SITES_MAX} sites fournisseurs au plus")
    sites = [_valider_site_fournisseur(s) for s in brut["sites"]]
    reglages = _valider_reglages(brut.get("reglages"))
    _assurer()
    chemin = _chemin("fournisseurs.json")
    with documents._VerrouFichier(chemin):
        documents._ecrire_json_atomique(
            chemin, {"version": 1, "sites": sites, "reglages": reglages})
    return {"sites": sites, "reglages": reglages, "avertissements": []}


# ── lecture sûre d'une page (https publique, un seul essai) ─────────────────
# Le code vit dans page_lecture.py, partagé avec les agents (lot 19-51) ;
# ici on garde les noms et les erreurs de prix.py, sans changement.
class _RedirectionSure(page_lecture.RedirectionSure):
    """Comme page_lecture.RedirectionSure, erreurs en prix.Erreur."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        try:
            return super().redirect_request(req, fp, code, msg, headers,
                                            newurl)
        except page_lecture.Erreur as e:
            raise Erreur(str(e))


def _lire_page_secure(url, delai=DELAI_PAGE):
    """HTML d'une page https publique (2 Mo au plus), sans cookie, sans
    connexion, sans faux navigateur. Refus du site -> _RefusSite."""
    try:
        return page_lecture.lire_page_https(
            url, delai, "MarexGen/1.0 (lecture prix fournisseurs)")
    except page_lecture.Erreur as e:
        raise Erreur(str(e))


# ── extraction du prix : JSON-LD, microdonnées, cartes ──────────────────────
def _texte_simple(valeur):
    if isinstance(valeur, dict):
        return documents._texte(valeur.get("name") or valeur.get("@value"))
    if isinstance(valeur, list):
        for element in valeur:
            lu = _texte_simple(element)
            if lu:
                return lu
        return ""
    return documents._texte(valeur)


def _types_noeud(noeud):
    types = noeud.get("@type") or []
    if isinstance(types, str):
        types = [types]
    return {str(t).rsplit("/", 1)[-1] for t in types}


def _produits_jsonld(page):
    produits = []

    def visiter(noeud):
        if isinstance(noeud, list):
            for element in noeud:
                visiter(element)
        elif isinstance(noeud, dict):
            if "Product" in _types_noeud(noeud):
                produits.append(noeud)
            for valeur in noeud.values():
                visiter(valeur)

    for m in re.finditer(
            r'(?is)<script[^>]+type=["\']application/ld\+json["\'][^>]*>'
            r"(.*?)</script>", page):
        try:
            visiter(json.loads(html_module.unescape(m.group(1)).strip()))
        except (ValueError, RecursionError):
            continue                    # JSON-LD cassé : on passe au reste
    return produits


def _stock_schema(valeur):
    texte = _texte_simple(valeur).rsplit("/", 1)[-1].lower()
    return {"instock": "en stock", "outofstock": "rupture de stock",
            "preorder": "en précommande", "backorder": "en réassort",
            "soldout": "épuisé", "limitedavailability": "stock limité",
            }.get(texte, "")


def _offre_vide():
    return {"designation": "", "marque": "", "reference": "",
            "prix": None, "devise": "", "a_partir_de": False,
            "a_choisir": False, "stock": "", "delai": "", "url": ""}


def _offres_jsonld(page):
    offres = []
    for produit in _produits_jsonld(page):
        offre = _offre_vide()
        offre["designation"] = _texte_simple(produit.get("name"))[:200]
        offre["marque"] = _texte_simple(produit.get("brand"))[:80]
        # La référence du fabricant d'abord : « sku » est propre au magasin.
        for cle in ("mpn", "gtin13", "gtin", "sku", "productID"):
            if _texte_simple(produit.get(cle)):
                offre["reference"] = _texte_simple(produit.get(cle))[:80]
                break
        offre["url"] = _texte_simple(produit.get("url"))
        brut_offres = produit.get("offers") or []
        if isinstance(brut_offres, dict):
            brut_offres = [brut_offres]
        prix_lus = []
        for brut in brut_offres:
            if not isinstance(brut, dict):
                continue
            types = _types_noeud(brut)
            devise = _texte_simple(
                brut.get("priceCurrency")).upper()
            if devise:
                offre["devise"] = devise
            if not offre["stock"]:
                offre["stock"] = _stock_schema(brut.get("availability"))
            if not offre["url"]:
                offre["url"] = _texte_simple(brut.get("url"))
            if "AggregateOffer" in types or brut.get("lowPrice") is not None:
                bas = _decimal_prix(brut.get("lowPrice"))
                if bas is not None:
                    prix_lus.append(bas)
                    offre["a_partir_de"] = True
                continue
            prix = _decimal_prix(brut.get("price"))
            if prix is None and isinstance(
                    brut.get("priceSpecification"), dict):
                prix = _decimal_prix(
                    brut["priceSpecification"].get("price"))
            if prix is not None:
                prix_lus.append(prix)
        uniques = sorted(set(prix_lus))
        if len(uniques) == 1:
            offre["prix"] = uniques[0]
        elif len(uniques) > 1 and not offre["a_partir_de"]:
            # Plusieurs prix différents sans moyen de choisir.
            offre["a_choisir"] = True
        elif len(uniques) > 1:
            offre["prix"] = uniques[0]
        if offre["designation"] or offre["prix"] is not None:
            offres.append(offre)
    return offres


class _AnalyseurMicro:
    """Microdonnées itemprop et balises product:price:* (un produit)."""

    def __init__(self):
        from html.parser import HTMLParser
        analyseur = self
        self.prix = []
        self.devise = ""
        self.nom = ""
        self.reference = ""
        self.marque = ""
        self.stock = ""
        self._capture = None            # (genre, morceaux)

        class Parseur(HTMLParser):
            def handle_starttag(self, balise, attrs):
                a = dict(attrs)
                propriete = (a.get("property") or "").lower()
                if balise == "meta":
                    contenu = a.get("content") or ""
                    if propriete == "product:price:amount":
                        prix = _decimal_prix(contenu)
                        if prix is not None:
                            analyseur.prix.append(prix)
                    elif propriete == "product:price:currency":
                        analyseur.devise = contenu.strip().upper()
                    elif propriete == "og:title" and not analyseur.nom:
                        analyseur.nom = contenu.strip()
                    elif propriete == "product:availability":
                        analyseur.stock = _stock_schema(contenu)
                itemprop = (a.get("itemprop") or "").strip()
                if itemprop == "price":
                    prix = _decimal_prix(a.get("content"))
                    if prix is not None:
                        analyseur.prix.append(prix)
                    else:
                        analyseur._capture = ("prix", [])
                elif itemprop == "priceCurrency":
                    analyseur.devise = (a.get("content")
                                        or analyseur.devise).strip().upper()
                elif itemprop in ("name", "sku", "mpn", "brand",
                                  "availability"):
                    if a.get("content"):
                        analyseur._poser(itemprop, a["content"])
                    else:
                        analyseur._capture = (itemprop, [])

            def handle_data(self, texte):
                if analyseur._capture:
                    analyseur._capture[1].append(texte)

            def handle_endtag(self, balise):
                if analyseur._capture:
                    genre, morceaux = analyseur._capture
                    analyseur._capture = None
                    analyseur._poser(genre, " ".join(morceaux).strip())

        self.parseur = Parseur()

    def _poser(self, genre, valeur):
        if not valeur:
            return
        if genre == "prix":
            prix = _decimal_prix(valeur)
            if prix is not None:
                self.prix.append(prix)
        elif genre == "name" and not self.nom:
            self.nom = valeur[:200]
        elif genre in ("sku", "mpn") and not self.reference:
            self.reference = valeur[:80]
        elif genre == "brand" and not self.marque:
            self.marque = valeur[:80]
        elif genre == "availability" and not self.stock:
            self.stock = _stock_schema(valeur) or valeur[:80]

    def analyser(self, page):
        try:
            self.parseur.feed(page)
            self.parseur.close()
        except Exception:
            pass
        if not self.prix and not self.nom:
            return []
        offre = _offre_vide()
        offre.update({"designation": self.nom, "marque": self.marque,
                      "reference": self.reference, "devise": self.devise,
                      "stock": self.stock})
        uniques = sorted(set(self.prix))
        if len(uniques) == 1:
            offre["prix"] = uniques[0]
        elif len(uniques) > 1:
            offre["a_choisir"] = True
        return [offre] if offre["prix"] is not None or offre["a_choisir"] \
            else []


def _offres_cartes(page, base):
    offres = []
    analyseur = documents._AnalyseurProduits(base)
    for carte in analyseur.analyser(page):
        offre = _offre_vide()
        offre["designation"] = documents._texte(carte.get("nom"))[:200]
        offre["url"] = carte.get("lien") or ""
        offre["stock"] = documents._texte(carte.get("stock"))[:80]
        prix = _decimal_prix(carte.get("prix"))
        if prix is not None:
            offre["prix"] = prix
        elif "selon le modèle" in offre["stock"]:
            offre["a_choisir"] = True
            offre["stock"] = ""
        if offre["designation"]:
            offres.append(offre)
    return offres


def extraire_offres(page, url):
    """Ordre du brief : JSON-LD, microdonnées, cartes produit. Une
    étape ne sert que si la précédente n'a donné aucun prix lisible
    (un JSON-LD sans prix ne masque pas les cartes de la page)."""
    for offres in (_offres_jsonld(page),):
        if any(o["prix"] is not None or o["a_choisir"] for o in offres):
            return offres
    micro = _AnalyseurMicro().analyser(page)
    if micro:
        return micro
    cartes = _offres_cartes(page, url)
    if cartes:
        return cartes
    return _offres_jsonld(page)


# ── devises ─────────────────────────────────────────────────────────────────
def _lire_cache_taux():
    try:
        with open(_chemin("taux.json"), encoding="utf-8") as f:
            cache = json.load(f)
        if isinstance(cache, dict) and isinstance(cache.get("taux"), dict):
            return cache
    except Exception:
        pass
    return None


def _telecharger_bce(delai=DELAI_PAGE):
    try:
        page_securite.valider_url(URL_BCE)
    except page_securite.ErreurPage as e:
        raise Erreur(str(e))
    requete = urllib.request.Request(URL_BCE, headers={
        "User-Agent": "MarexGen/1.0 (cours BCE)", "Accept": "application/xml"})
    ouvreur = urllib.request.build_opener(_RedirectionSure)
    with ouvreur.open(requete, timeout=delai) as reponse:
        octets = reponse.read(1024 * 1024)
    racine = ET.fromstring(octets)
    taux, date_cours = {}, ""
    for cube in racine.iter():
        if cube.tag.rsplit("}", 1)[-1] != "Cube":
            continue
        if cube.get("time"):
            date_cours = cube.get("time")
        devise, valeur = cube.get("currency"), cube.get("rate")
        if devise and valeur:
            taux[devise.upper()] = valeur
    if not taux:
        raise Erreur("cours BCE illisible")
    return {"date_cours": date_cours, "taux": taux}


def taux_bce(telecharger=None, maintenant=None):
    """Cours BCE gardés 24 h dans prix/taux.json. Réseau en panne :
    dernier cours gardé (avec sa date), sinon None — jamais inventé."""
    maintenant = maintenant or datetime.datetime.now()
    cache = _lire_cache_taux()
    if cache:
        try:
            recu = datetime.datetime.fromisoformat(
                cache.get("recuperation") or "")
            if maintenant - recu < datetime.timedelta(
                    hours=TAUX_CACHE_HEURES):
                return cache
        except ValueError:
            pass
    try:
        frais = (telecharger or _telecharger_bce)()
    except Exception:
        return cache                    # ancien cours, ou None
    frais = {"recuperation": maintenant.isoformat(timespec="seconds"),
             "date_cours": frais.get("date_cours") or "",
             "taux": frais.get("taux") or {}}
    try:
        _assurer()
        chemin = _chemin("taux.json")
        with documents._VerrouFichier(chemin):
            documents._ecrire_json_atomique(chemin, frais)
    except Exception:
        pass                            # le cours lu reste utilisable
    return frais


def convertir_xof(montant, devise, telecharger=None, maintenant=None):
    """(montant XOF Decimal, taux XOF par unité, date du taux) ou
    (None, None, phrase claire) si le cours est introuvable."""
    devise = (devise or "").upper()
    if devise == "XOF":
        return montant, decimal.Decimal(1), "fixe"
    if devise == "EUR":
        return montant * TAUX_EUR_XOF, TAUX_EUR_XOF, "fixe"
    cours = taux_bce(telecharger=telecharger, maintenant=maintenant)
    brut = (cours or {}).get("taux", {}).get(devise)
    if not brut:
        return None, None, (f"cours {devise} introuvable : pas de "
                            "conversion en FCFA")
    par_euro = decimal.Decimal(str(brut))
    if par_euro <= 0:
        return None, None, (f"cours {devise} illisible : pas de "
                            "conversion en FCFA")
    taux = TAUX_EUR_XOF / par_euro
    return montant * taux, taux, (cours.get("date_cours") or "")


# ── offres : forme rendue, clé, évolution ───────────────────────────────────
def cle_produit(reference, designation):
    """Référence normalisée si elle existe, sinon désignation
    normalisée. Deux références différentes ne sont jamais mélangées."""
    reference = re.sub(r"[^a-z0-9]", "",
                       documents._cle_registre(reference))
    # Un petit numéro est celui d'un magasin : deux boutiques peuvent avoir le
    # même pour deux produits différents.
    if reference and not (reference.isdigit() and len(reference) < 8):
        return "ref:" + reference
    return "nom:" + documents._cle_registre(designation)


def _maintenant_minute():
    return datetime.datetime.now().strftime("%Y-%m-%dT%H:%M")


def _finaliser_offre(brut, fournisseur="", taxe="inconnu", devise_site="",
                     url_page="", telecharger=None):
    prix = brut.get("prix")
    if prix is not None and not isinstance(prix, decimal.Decimal):
        prix = _decimal_prix(prix)
    devise = (documents._texte(brut.get("devise")) or devise_site
              or "XOF").upper()
    url = documents._texte(brut.get("url")) or url_page
    if url and url_page:
        url = urllib.parse.urljoin(url_page, url)
    offre = {
        "id": documents._texte(brut.get("id")),
        "cle": cle_produit(brut.get("reference"), brut.get("designation")),
        "designation": documents._texte(brut.get("designation"))[:200],
        "marque": documents._texte(brut.get("marque"))[:80],
        "reference": documents._texte(brut.get("reference"))[:80],
        "fournisseur": documents._texte(
            brut.get("fournisseur") or fournisseur)[:120],
        "url": url,
        "prix": _nombre(prix),
        "devise": devise,
        "taxe": taxe if taxe in TAXES else "inconnu",
        "a_partir_de": bool(brut.get("a_partir_de")),
        "a_choisir": bool(brut.get("a_choisir")) or prix is None,
        "a_verifier": brut.get("lu_par") == "sam",
        "stock": documents._texte(brut.get("stock"))[:80],
        "delai": documents._texte(brut.get("delai"))[:80],
        "date": documents._texte(brut.get("date")) or _maintenant_minute(),
        "lu_par": brut.get("lu_par") if brut.get("lu_par") in (
            "sam", "utilisateur") else "code",
        "prix_xof": None, "taux": None, "taux_date": "",
        "evolution_pct": None, "a_reverifier": False,
    }
    if prix is not None:
        xof, taux, date_taux = convertir_xof(
            prix, devise, telecharger=telecharger)
        if xof is None:
            offre["conversion_erreur"] = date_taux
        else:
            offre["prix_xof"] = documents.arrondir_franc(xof)
            offre["taux"] = _nombre(
                taux.quantize(decimal.Decimal("0.000001")))
            offre["taux_date"] = date_taux
    return offre


def _date_offre(offre):
    try:
        return datetime.datetime.fromisoformat(
            str(offre.get("date") or "")[:16])
    except ValueError:
        return None


def _avec_evolution(offres, maintenant=None):
    """Hausse/baisse en % vs prix précédent du même fournisseur, même
    devise, même taxe. Plus de 30 jours : « à revérifier »."""
    maintenant = maintenant or datetime.datetime.now()
    triees = sorted(
        offres, key=lambda o: (_date_offre(o) or datetime.datetime.min))
    precedent = {}
    for offre in triees:
        cle = (offre.get("cle"), documents._cle_registre(
            offre.get("fournisseur")), offre.get("devise"),
            offre.get("taxe"))
        avant = precedent.get(cle)
        prix = _decimal_prix(offre.get("prix"))
        if avant is not None and prix is not None and avant > 0:
            offre["evolution_pct"] = _nombre(
                ((prix - avant) * 100 / avant).quantize(
                    decimal.Decimal("0.1")))
        if prix is not None:
            precedent[cle] = prix
        date = _date_offre(offre)
        offre["a_reverifier"] = bool(
            date and maintenant - date > datetime.timedelta(days=30))
    return offres


# ── chercher / lire ─────────────────────────────────────────────────────────
def _pertinentes(offres, mots):
    """Une page de résultats montre aussi des produits conseillés ou d'une
    autre capacité : on garde ce qui répond à la demande, le plus proche
    d'abord."""
    notees = [(prix_liste.accord(mots, " ".join(
        str(offre.get(c) or "") for c in ("designation", "marque", "reference"))),
        i, offre) for i, offre in enumerate(offres)]
    return [{**o, "exacte": note == 1}
            for note, _i, o in sorted(notees, key=lambda n: (-n[0], n[1])) if note]


def _lire_resultats(page, url, mots):
    """(offres, état, raison) d'une page de résultats lue."""
    liste = prix_liste.lire_liste(page, url)
    lectures = [_offres_jsonld(page),
                [{**_offre_vide(), **o} for o in liste["offres"]],
                _AnalyseurMicro().analyser(page), _offres_cartes(page, url)]
    chiffrees = [[o for o in _pertinentes(lecture, mots)
                  if o["prix"] is not None or o["a_choisir"]]
                 for lecture in lectures]
    # La lecture qui comprend le plus de produits ; à égalité, la première.
    offres = max(chiffrees, key=lambda c: sum(o["prix"] is not None for o in c)
                 or (0.5 if c else 0))
    if offres:
        return offres[:prix_liste.PAR_SITE], "prix", ""
    proches = [nom for nom, _lien in liste["noms"] if prix_liste.accord(mots, nom) == 1]
    if proches:
        return [], "sans_prix", "produit trouvé, mais prix non affiché"
    vus = max(len(liste["offres"]), len(lectures[0]))
    if vus or liste["vide"]:
        return [], "rien", "rien trouvé pour ce produit"
    return [], "illisible", "page lue, mais aucun produit reconnu"


def _chercher_site(site, mots, lire_page, fin):
    """(offres brutes, adresse lue, état, raison). _RefusSite remonte."""
    reste = fin - time.monotonic()
    if reste <= 0:
        raise Erreur("recherche trop longue sur ce site")
    # Sans adresse de recherche réglée : celle des boutiques WooCommerce.
    modele = site.get("recherche") \
        or site["adresse"] + "/?s={mots}&post_type=product"
    url = modele.replace("{mots}", urllib.parse.quote_plus(mots))
    page = lire_page(url, min(DELAI_PAGE, max(1, reste)))
    offres, etat, raison = _lire_resultats(page, url, mots)
    return offres, url, etat, raison


def _ordre(offre):
    """Ce qui répond exactement d'abord, puis le moins cher."""
    prix = offre.get("prix_xof")
    return (not offre.get("exacte"), prix is None, prix or 0)


def chercher(brut, lire_page=None, telecharger=None, suivre=None):
    """Cherche sur les sites choisis. `suivre(site)` reçoit chaque site dès
    qu'il a répondu, pour un écran qui se remplit sans attendre le plus
    lent."""
    mots = documents._texte((brut or {}).get("mots"))
    if not mots:
        raise Erreur("prix fournisseurs : mots de recherche manquants")
    sites, _reglages, _avert = _lire_fournisseurs()
    if not sites:
        raise Erreur("aucun site fournisseur réglé "
                     "(Paramètres > Documents > Fournisseurs)")
    total = len(sites)
    sites, contacts = prix_sites.choisir(sites, mots)
    contacts = [{"site": s["nom"], "url": s["adresse"]} for s in contacts]
    lire_page = lire_page or _lire_page_secure
    fin = time.monotonic() + DELAI_TOTAL
    suivre = suivre or (lambda _etape: None)
    suivre({"sites": [{"site": s["nom"], "url": s["adresse"], "etat": "attente"}
                      for s in sites],
            "sites_total": total, "a_contacter": contacts})

    def travail(site):
        url, offres, etat, raison = site["adresse"], [], "erreur", ""
        try:
            brutes, url, etat, raison = _chercher_site(site, mots, lire_page, fin)
            for brute in brutes:
                # Le réglage de l'utilisateur passe avant ce que dit la page.
                taxe = site["prix"] if site["prix"] != "inconnu" \
                    else brute.get("taxe") or "inconnu"
                offre = _finaliser_offre(
                    brute, fournisseur=site["nom"], taxe=taxe,
                    devise_site=site["devise"], url_page=url,
                    telecharger=telecharger)
                offres.append({**offre, "exacte": brute["exacte"]})
        except _RefusSite as refus:
            url, etat, raison = refus.url, "refuse", "refuse la lecture automatique"
        except Erreur as e:
            raison = str(e)
        except Exception:
            raison = "site injoignable"
        return {"site": site["nom"], "url": url, "etat": etat,
                "raison": raison, "offres": sorted(offres, key=_ordre)}

    lus = [None] * len(sites)
    # Pas de « with » : il attendrait les sites trop lents.
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=8)
    futurs = {pool.submit(travail, s): i for i, s in enumerate(sites)}
    try:
        for futur in concurrent.futures.as_completed(
                futurs, timeout=max(0, fin - time.monotonic())):
            lus[futurs[futur]] = futur.result()
            suivre({"site": futur.result()})
    except concurrent.futures.TimeoutError:
        pass
    pool.shutdown(wait=False, cancel_futures=True)
    for i, site in enumerate(sites):
        if lus[i] is None:
            lus[i] = {"site": site["nom"], "url": site["adresse"],
                      "etat": "erreur", "offres": [],
                      "raison": "recherche trop longue sur ce site"}
    offres = sorted((o for s in lus for o in s["offres"]), key=_ordre)
    return {"offres": offres[:OFFRES_MAX],
            "a_ouvrir": [{"site": s["site"], "a_ouvrir": True, "url": s["url"]}
                         for s in lus if s["etat"] == "refuse"],
            "erreurs": [{"site": s["site"], "erreur": s["raison"]}
                        for s in lus if s["etat"] not in ("prix", "refuse")],
            "sites": [{c: s[c] for c in ("site", "url", "etat", "raison")}
                      | {"nombre": len(s["offres"])} for s in lus],
            "date_lecture": _maintenant_minute(),
            "sites_lus": [s["nom"] for s in sites], "sites_total": total,
            "a_contacter": contacts}


def lire(brut, lire_page=None, telecharger=None):
    brut = brut or {}
    url = documents._texte(brut.get("url"))
    if not url:
        raise Erreur("prix fournisseurs : adresse de la page manquante")
    if not url.lower().startswith("https://"):
        raise Erreur("adresse non https refusée")
    sites, _reglages, _avert = _lire_fournisseurs()
    site = next((s for s in sites
                 if documents._hote(s["adresse"]) == documents._hote(url)),
                None)
    lire_page = lire_page or _lire_page_secure
    try:
        page = lire_page(url, DELAI_PAGE)
    except _RefusSite as refus:
        return {"offres": [], "erreurs": [],
                "a_ouvrir": [{"site": (site or {}).get("nom")
                              or documents._hote(url),
                              "a_ouvrir": True, "url": refus.url}]}
    offres = [_finaliser_offre(
        brute, fournisseur=(site or {}).get("nom", ""),
        taxe=(site or {}).get("prix", "inconnu"),
        devise_site=(site or {}).get("devise", ""), url_page=url,
        telecharger=telecharger)
        for brute in extraire_offres(page, url)]
    return {"offres": offres[:OFFRES_MAX], "a_ouvrir": [], "erreurs": []}


# ── historique ──────────────────────────────────────────────────────────────
def _lire_historique():
    _assurer()
    magasin, avertissements = documents._lire_json_magasin(
        _chemin("historique.json"),
        {"version": 1, "offres": [], "liens_devis": []},
        "de l'historique des prix")
    offres = [o for o in magasin.get("offres") or []
              if isinstance(o, dict)]
    liens = [l for l in magasin.get("liens_devis") or []
             if isinstance(l, dict)]
    return offres, liens, avertissements


def _ecrire_historique(offres, liens):
    chemin = _chemin("historique.json")
    documents._ecrire_json_atomique(
        chemin, {"version": 1, "offres": offres, "liens_devis": liens})


def _valider_offre_noter(brut):
    if not isinstance(brut, dict):
        raise Erreur("offre : objet attendu")
    prix = _decimal_prix(brut.get("prix"))
    if prix is None:
        raise Erreur("offre sans prix : rien à noter (prix jamais deviné)")
    url = documents._texte(brut.get("url"))
    parties = urllib.parse.urlsplit(url)
    if parties.scheme not in ("http", "https") or not parties.hostname:
        raise Erreur("offre sans adresse valable : rien à noter")
    devise = documents._texte(brut.get("devise")).upper()
    if not re.fullmatch(r"[A-Z]{3}", devise):
        raise Erreur("offre sans devise : rien à noter")
    if not documents._texte(brut.get("designation")) \
            and not documents._texte(brut.get("reference")):
        raise Erreur("offre sans désignation ni référence : rien à noter")
    taxe = documents._texte(brut.get("taxe")).lower() or "inconnu"
    if taxe not in TAXES:
        raise Erreur("taxe de l'offre : ht, ttc ou inconnu")
    date = documents._texte(brut.get("date")) or _maintenant_minute()
    if _date_offre({"date": date}) is None:
        raise Erreur(f"date de l'offre illisible : « {date} »")
    offre = _finaliser_offre(
        {**brut, "prix": prix, "devise": devise, "date": date},
        fournisseur=documents._texte(brut.get("fournisseur")),
        taxe=taxe, devise_site=devise, url_page=url)
    offre.pop("conversion_erreur", None)
    return offre


def _purger(offres, maintenant=None):
    """24 mois et 5 000 entrées au plus, les plus récentes gardées."""
    maintenant = maintenant or datetime.datetime.now()
    try:
        limite = maintenant.replace(year=maintenant.year - 2)
    except ValueError:                  # 29 février
        limite = maintenant.replace(year=maintenant.year - 2, day=28)
    gardees = [o for o in offres
               if (_date_offre(o) or maintenant) >= limite]
    gardees.sort(key=lambda o: (_date_offre(o)
                                or datetime.datetime.min))
    return gardees[-HISTORIQUE_MAX:]


def noter(brut, maintenant=None):
    brut = brut or {}
    entrees = brut.get("offres")
    if not isinstance(entrees, list) or not entrees:
        raise Erreur("noter : liste d'offres attendue")
    validees = []
    for entree in entrees:
        lien = entree.get("lien_devis") if isinstance(entree, dict) \
            else None
        validees.append((_valider_offre_noter(entree),
                         lien if isinstance(lien, dict) else None))
    _assurer()
    chemin = _chemin("historique.json")
    ajoutees, doublons, rendues = 0, 0, []
    with documents._VerrouFichier(chemin):
        offres, liens, _avert = _lire_historique()
        for offre, lien in validees:
            meme = next(
                (o for o in offres
                 if o.get("cle") == offre["cle"]
                 and documents._cle_registre(o.get("fournisseur"))
                 == documents._cle_registre(offre["fournisseur"])
                 and str(o.get("date") or "")[:10] == offre["date"][:10]
                 and _decimal_prix(o.get("prix"))
                 == _decimal_prix(offre["prix"])
                 and o.get("devise") == offre["devise"]),
                None)
            if meme is not None:
                doublons += 1
                retenue = meme
            else:
                offre["id"] = offre["id"] or uuid.uuid4().hex
                offres.append(offre)
                ajoutees += 1
                retenue = offre
            if lien:
                # Le lien ligne de devis <-> offre reste ici, jamais
                # dans le document du client.
                liens.append({
                    "offre_id": retenue.get("id") or "",
                    "brouillon_id": documents._texte(
                        lien.get("brouillon_id"))[:64],
                    "designation": documents._texte(
                        lien.get("designation"))[:200],
                    "quantite": lien.get("quantite"),
                    "prix_unitaire": lien.get("prix_unitaire"),
                    "date": _maintenant_minute()})
            rendues.append(retenue)
        offres = _purger(offres, maintenant)
        _ecrire_historique(offres, liens[-HISTORIQUE_MAX:])
        toutes = [dict(o) for o in offres]
    _avec_evolution(toutes, maintenant)
    par_id = {o.get("id"): o for o in toutes}
    return {"ajoutees": ajoutees, "doublons": doublons,
            "offres": [par_id.get(o.get("id"), o) for o in rendues]}


def historique(brut, maintenant=None):
    brut = brut or {}
    offres, _liens, avertissements = _lire_historique()
    offres = [dict(o) for o in offres]
    _avec_evolution(offres, maintenant)
    cle = documents._texte(brut.get("cle"))
    mots = documents._texte(brut.get("mots"))
    if cle:
        offres = [o for o in offres if o.get("cle") == cle]
    elif mots:
        offres = [o for o in offres if documents._correspond(
            " ".join(str(o.get(c) or "") for c in
                     ("designation", "reference", "marque",
                      "fournisseur")), mots)]
    offres.sort(key=lambda o: (_date_offre(o)
                               or datetime.datetime.min), reverse=True)
    return {"offres": offres[:200], "avertissements": avertissements}


def oublier(brut):
    documents._reserve_appli("l'écran Prix")
    identifiant = documents._texte((brut or {}).get("id"))
    if not identifiant:
        raise Erreur("oublier : identifiant de l'entrée manquant")
    _assurer()
    chemin = _chemin("historique.json")
    with documents._VerrouFichier(chemin):
        offres, liens, _avert = _lire_historique()
        restantes = [o for o in offres if o.get("id") != identifiant]
        if len(restantes) == len(offres):
            raise Erreur("entrée d'historique introuvable")
        liens = [l for l in liens if l.get("offre_id") != identifiant]
        _ecrire_historique(restantes, liens)
    return {"oublie": True}


# ── prix de vente ───────────────────────────────────────────────────────────
def calculer(brut, telecharger=None):
    brut = brut or {}
    _sites, reglages, _avert = _lire_fournisseurs()
    if brut.get("achat") in (None, ""):
        raise Erreur("prix d'achat manquant")
    achat = documents._decimal(brut["achat"], "prix d'achat")
    if achat <= 0:
        raise Erreur("prix d'achat : doit être positif")
    devise = (documents._texte(brut.get("devise")) or "XOF").upper()
    if not re.fullmatch(r"[A-Z]{3}", devise):
        raise Erreur(f"devise illisible : « {devise} »")
    taxe = documents._texte(brut.get("taxe")).lower()
    if taxe not in ("ht", "ttc"):
        raise Erreur("prix HT ou TTC ? Demande à l'utilisateur avant "
                     "de calculer (jamais de TVA en double)")
    etapes, avertissements = [], []
    achat_ht = achat
    if taxe == "ttc":
        # La TVA réglée est celle du pays : elle ne vaut pas pour un prix TTC
        # en euros ou en dollars.
        tva_brut = brut.get("tva_achat_pct", reglages["tva_achat_pct"]
                            if devise == "XOF" else "")
        if tva_brut in (None, ""):
            raise Erreur("prix TTC : indique la TVA du pays du fournisseur "
                         "(20 % en France, par exemple)")
        tva = documents._decimal(tva_brut, "TVA d'achat")
        if tva < 0 or tva > 100:
            raise Erreur("TVA d'achat : entre 0 et 100 %")
        achat_ht = achat * 100 / (100 + tva)
        etapes.append(
            f"Achat TTC {documents.formater_montant(documents.arrondir_franc(achat))} "
            f"{devise} ramené en HT (TVA {_nombre(tva)} %)")
    xof, taux, date_taux = convertir_xof(
        achat_ht, devise, telecharger=telecharger)
    if xof is None:
        raise Erreur(date_taux)
    achat_ht_xof = documents.arrondir_franc(xof)
    etapes.append(f"Achat HT : {documents.formater_montant(achat_ht_xof)} "
                  "FCFA")
    if brut.get("transport") in (None, ""):
        transport = 0
        avertissements.append("transport non compris")
    else:
        transport = documents.arrondir_franc(
            documents._decimal(brut["transport"], "transport"))
        if transport < 0:
            raise Erreur("transport : doit être positif ou nul")
        etapes.append(f"Transport : {documents.formater_montant(transport)} "
                      "FCFA")
    if brut.get("douane_pct") in (None, ""):
        douane = 0
        avertissements.append("douane non comprise")
    else:
        pct = documents._decimal(brut["douane_pct"], "douane")
        if pct < 0 or pct > 1000:
            raise Erreur("douane : entre 0 et 1000 %")
        douane = documents.arrondir_franc(
            decimal.Decimal(achat_ht_xof + transport) * pct / 100)
        etapes.append(f"Douane {_nombre(pct)} % sur achat + transport : "
                      f"{documents.formater_montant(douane)} FCFA")
    cout = achat_ht_xof + transport + douane
    etapes.append(f"Coût : {documents.formater_montant(cout)} FCFA")
    marge_brut = brut.get("marge_pct")
    if marge_brut in (None, ""):
        categorie = documents._cle_registre(brut.get("categorie"))
        for entree in reglages["marges_categories"]:
            if documents._cle_registre(entree["categorie"]) == categorie \
                    and categorie:
                marge_brut = entree["marge_pct"]
                break
    if marge_brut in (None, ""):
        marge_brut = reglages["marge_pct"]
    if marge_brut in (None, ""):
        raise Erreur("marge manquante : demande-la à l'utilisateur, "
                     "n'en choisis pas une")
    marge = documents._decimal(marge_brut, "marge")
    if marge < 0 or marge > 1000:
        raise Erreur("marge : entre 0 et 1000 %")
    arrondi_brut = brut.get("arrondi", reglages["arrondi"])
    if arrondi_brut in (None, ""):
        arrondi_brut = reglages["arrondi"]
    arrondi = int(documents._decimal(arrondi_brut, "arrondi"))
    if arrondi <= 0:
        raise Erreur("arrondi : un nombre de FCFA positif")
    vente_brute = decimal.Decimal(cout) * (1 + marge / 100)
    vente_ht = int((vente_brute / arrondi).to_integral_value(
        rounding=decimal.ROUND_CEILING)) * arrondi
    benefice = vente_ht - cout
    etapes.append(f"Marge {_nombre(marge)} % : vente HT "
                  f"{documents.formater_montant(vente_ht)} FCFA "
                  f"(arrondie au supérieur à {arrondi} FCFA)")
    etapes.append(f"Bénéfice : {documents.formater_montant(benefice)} FCFA")
    return {"achat_ht_xof": achat_ht_xof, "transport": transport,
            "douane": douane, "cout": cout, "marge_pct": _nombre(marge),
            "benefice": benefice, "vente_ht": vente_ht,
            "etapes": etapes, "avertissements": avertissements,
            "taux": _nombre(taux.quantize(decimal.Decimal("0.000001"))),
            "taux_date": date_taux}


# ── CLI ─────────────────────────────────────────────────────────────────────
COMMANDES = ("fournisseurs-lire", "fournisseurs-ecrire", "chercher",
             "lire", "noter", "historique", "calculer", "oublier",
             "logos")


def _ligne_suivi(suivi):
    """Une ligne JSON par site répondu, avant la ligne du résultat ; rien
    sans numéro de suivi (le code de SAM attend une seule ligne)."""
    if not isinstance(suivi, str) or not suivi:
        return None
    return lambda etape: print(json.dumps(
        {"suivi": suivi[:40], "etape": etape}, ensure_ascii=False), flush=True)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        if not argv or argv[0] not in COMMANDES:
            raise Erreur("commande prix inconnue")
        commande = argv[0]
        brut = sys.stdin.read(1024 * 1024)
        donnees = json.loads(brut) if brut.strip() else {}
        if not isinstance(donnees, dict):
            raise Erreur("données JSON : objet attendu")
        fonctions = {
            "fournisseurs-lire": lambda: fournisseurs_lire(),
            "fournisseurs-ecrire": lambda: fournisseurs_ecrire(donnees),
            "chercher": lambda: chercher(
                donnees, suivre=_ligne_suivi(donnees.get("suivi"))),
            "lire": lambda: lire(donnees),
            "noter": lambda: noter(donnees),
            "historique": lambda: historique(donnees),
            "calculer": lambda: calculer(donnees),
            "oublier": lambda: oublier(donnees),
            "logos": lambda: prix_logos.logos(donnees, _chemin("logos")),
        }
        print(json.dumps(fonctions[commande](), ensure_ascii=False))
        return 0
    except Erreur as e:
        print(json.dumps({"erreur": str(e)}, ensure_ascii=False))
        return 1
    except ValueError:
        print(json.dumps({"erreur": "données JSON illisibles"},
                         ensure_ascii=False))
        return 1
    except Exception as e:              # jamais de trace vers l'écran/SAM
        print(json.dumps({"erreur": f"erreur ({type(e).__name__})"},
                         ensure_ascii=False))
        return 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace",
                               newline="")
    except Exception:
        pass
    code = main()
    sys.stdout.flush()
    # Un site trop lent est encore lu dans son fil : ne pas l'attendre.
    os._exit(code)
