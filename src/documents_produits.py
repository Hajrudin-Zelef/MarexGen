# Lot 19-48 (découpage de documents.py) : nos produits : sites de la société, prix lu
# par le code. Code déplacé sans changement depuis documents.py ; ne pas importer
# documents ici (chargement en double).

import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from documents_base import (
    Erreur, _VerrouFichier, _cle_registre, _decimal, _ecrire_json_atomique,
    _lire_json_magasin, _maintenant, arrondir_franc, assurer_dossiers,
    dossier_documents)
from documents_preparation import _texte


# ── nos produits : sites de la société, prix lu par le code ─────────────────
# Aucune adresse dans le code ni les tests : l'utilisateur saisit ses sites
# (Paramètres > Documents > Nos sites). Lecture seule, sans fenêtre, aucun
# panier, aucune commande, aucune connexion. Le prix est lu par le code sur
# la page, jamais deviné par l'IA.
USAGES_SITE = ("vitrine", "e-commerce", "B2B")
PRIX_SITE = ("ht", "ttc", "inconnu")


def _chemin_sites():
    return os.path.join(dossier_documents(), "sites.json")


def _valider_site(brut):
    if not isinstance(brut, dict):
        raise Erreur("site : objet attendu")
    adresse = _texte(brut.get("adresse"))
    if adresse and "://" not in adresse:
        adresse = "https://" + adresse
    parties = urllib.parse.urlsplit(adresse)
    if parties.scheme not in ("http", "https") or not parties.hostname \
            or parties.username or parties.password \
            or any(c.isspace() for c in adresse) \
            or ("." not in parties.hostname
                and parties.hostname != "localhost"):
        raise Erreur(f"adresse de site illisible : « {adresse} »")
    usage = _texte(brut.get("usage")) or "e-commerce"
    if usage not in USAGES_SITE:
        raise Erreur(f"usage inconnu : « {usage} »")
    prix = _texte(brut.get("prix")).lower() or "inconnu"
    if prix not in PRIX_SITE:
        raise Erreur("prix du site : ht, ttc ou inconnu")
    return {"id": str(brut.get("id") or uuid.uuid4().hex)[:64],
            "adresse": adresse.rstrip("/"),
            "nom": _texte(brut.get("nom"))[:120] or parties.hostname,
            "usage": usage, "prix": prix}


def sites_lire():
    assurer_dossiers()
    magasin, avertissements = _lire_json_magasin(
        _chemin_sites(), {"sites": []}, "des sites")
    return {"sites": magasin.get("sites") or [],
            "avertissements": avertissements}


def sites_ecrire(brut):
    if not isinstance(brut, dict) or not isinstance(brut.get("sites"), list):
        raise Erreur("sites : liste attendue")
    if len(brut["sites"]) > 20:
        raise Erreur("20 sites au plus")
    sites = [_valider_site(s) for s in brut["sites"]]
    assurer_dossiers()
    with _VerrouFichier(_chemin_sites()):
        _ecrire_json_atomique(_chemin_sites(),
                              {"version": 1, "sites": sites})
    return {"sites": sites}


def _hote(url):
    try:
        hote = (urllib.parse.urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""
    return hote[4:] if hote.startswith("www.") else hote


class _MemeSite(urllib.request.HTTPRedirectHandler):
    """Une redirection ne sort jamais du site réglé (ni vers le réseau
    local, ni vers un autre site)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if _hote(newurl) != _hote(req.full_url) \
                or not newurl.lower().startswith(("http://", "https://")):
            raise Erreur("le site renvoie vers une autre adresse")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _lire_page(url, delai=10):
    """Lecture seule sans fenêtre. Rend le HTML (2 Mo au plus) ou lève
    Erreur avec un message clair (site en panne…)."""
    requete = urllib.request.Request(url, headers={
        "User-Agent": "MarexGen/1.0 (lecture catalogue)",
        "Accept": "text/html"})
    try:
        ouvreur = urllib.request.build_opener(_MemeSite)
        with ouvreur.open(requete, timeout=delai) as reponse:
            type_contenu = reponse.headers.get_content_type()
            if type_contenu not in ("text/html", "application/xhtml+xml"):
                raise Erreur("page illisible (pas du HTML)")
            octets = reponse.read(2 * 1024 * 1024 + 1)
    except Erreur:
        raise
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 429):
            raise Erreur(f"le site refuse la lecture (réponse {e.code})")
        if e.code == 404:
            raise Erreur("page absente sur ce site")
        raise Erreur(f"site en panne (réponse {e.code})")
    except Exception:
        raise Erreur("site injoignable")
    return octets[:2 * 1024 * 1024].decode("utf-8", errors="replace")


def _analyser_prix(texte):
    """« 385 000 F CFA », « 385.000 », « 385,000 », « 1 250,50 € »,
    « 385,000.00 » → nombre. Le code lit, il ne devine pas : texte sans
    nombre clair = None. Trois chiffres après le dernier point ou la
    dernière virgule : des milliers ; un ou deux : des décimales."""
    if texte is None:
        return None
    propre = re.sub(r"\s", " ", str(texte))
    m = re.search(r"\d(?:[\d .,]*\d)?", propre)
    if not m:
        return None
    brut = m.group(0).replace(" ", "")
    decimales = re.search(r"[.,](\d{1,2})$", brut)
    entier = brut[:decimales.start()] if decimales else brut
    if re.search(r"[.,]", entier) and not re.fullmatch(
            r"\d{1,3}(?:[.,]\d{3})+", entier):
        return None                     # écriture incohérente
    entier = re.sub(r"[.,]", "", entier)
    if decimales and int(decimales.group(1)):
        return float(f"{entier}.{decimales.group(1)}")
    return int(entier)


class _AnalyseurProduits:
    """Extraction tolérante des cartes produit (WooCommerce et boutique
    statique /produits/<nom>.html) avec html.parser de la bibliothèque
    standard. On garde nom, lien, prix, prix barré, stock écrit et la
    photo de la carte (même site seulement, pour les miniatures)."""

    def __init__(self, base):
        from html.parser import HTMLParser

        analyseur = self
        self.base = base
        self.produits = []
        self.liens_categories = []
        self.canonique = ""

        class Parseur(HTMLParser):
            def __init__(self):
                super().__init__(convert_charrefs=True)
                self.carte = None
                self.pile = []
                self.texte_courant = None

            def handle_starttag(self, balise, attrs):
                attrs = dict(attrs)
                classes = (attrs.get("class") or "").split()
                if balise == "link" and attrs.get("rel") == "canonical":
                    analyseur.canonique = urllib.parse.urljoin(
                        analyseur.base, attrs.get("href") or "")
                if balise == "img" and self.carte is not None \
                        and not self.carte.get("image"):
                    # Photo du produit : première image de la carte,
                    # même site seulement (jamais une adresse tierce).
                    source = (attrs.get("src") or attrs.get("data-src")
                              or (attrs.get("srcset") or "").split(",")[0]
                              .strip().split(" ")[0])
                    if source and not source.startswith("data:"):
                        image = urllib.parse.urljoin(
                            analyseur.base, source)
                        if _hote(image) == _hote(analyseur.base) \
                                and image.startswith(("http://", "https://")):
                            self.carte["image"] = image.split("?")[0]
                if balise in ("img", "br", "input", "hr", "link", "meta",
                              "source", "wbr", "area", "col", "embed"):
                    return              # sans fermeture : jamais empilée
                self.pile.append((balise, classes, attrs))
                if balise == "a" and attrs.get("href"):
                    lien = urllib.parse.urljoin(analyseur.base,
                                                attrs["href"])
                    if "/categories/" in lien and lien.endswith(".html") \
                            and _hote(lien) == _hote(analyseur.base):
                        analyseur.liens_categories.append(lien)
                est_carte = balise in ("li", "div", "article") and any(
                    c in classes for c in
                    ("product", "produit", "product-card", "carte-produit",
                     "woocommerce-loop-product"))
                if est_carte and self.carte is None:
                    self.carte = {"profondeur": len(self.pile), "nom": "",
                                  "lien": "", "prix": None,
                                  "prix_barre": None, "stock": "",
                                  "image": "",
                                  "textes": [], "bloc_prix": None,
                                  "plusieurs": False, "page": False}
                if self.carte is not None:
                    if balise == "a" and attrs.get("href"):
                        lien = urllib.parse.urljoin(analyseur.base,
                                                    attrs["href"])
                        if ("/product/" in lien or "/produits/" in lien
                                or "/produit/" in lien) \
                                and _hote(lien) == _hote(analyseur.base) \
                                and not self.carte["lien"]:
                            self.carte["lien"] = lien.split("?")[0]
                    self.texte_courant = (balise, classes)

            def handle_data(self, texte):
                texte = texte.strip()
                if not texte or self.carte is None:
                    return
                self.carte["textes"].append(texte)
                balises = [b for b, _, _ in self.pile]
                classes_toutes = [c for _, cs, _ in self.pile for c in cs]
                if any(c in ("screen-reader-text", "sr-only",
                             "visually-hidden") for c in classes_toutes):
                    return      # « Le prix initial était : … » : pas le prix
                if any(b in ("h1", "h2", "h3", "h4") for b in balises) \
                        and not self.carte["nom"]:
                    self.carte["nom"] = texte
                    self.carte["page"] = "h1" in balises
                prix = _analyser_prix(texte)
                if prix is not None and any(
                        c in classes_toutes for c in
                        ("price", "prix", "amount", "woocommerce-Price-amount")):
                    # Un seul bloc prix compte : celui du produit, pas
                    # ceux des « produits similaires » de la même page.
                    bloc = next((id(a) for _, cs, a in self.pile
                                 if "price" in cs or "prix" in cs), 0)
                    if self.carte["bloc_prix"] in (None, bloc):
                        self.carte["bloc_prix"] = bloc
                        if "del" in balises or "s" in balises:
                            if self.carte["prix_barre"] is None:
                                self.carte["prix_barre"] = prix
                        elif self.carte["prix"] is None:
                            self.carte["prix"] = prix
                        elif self.carte["prix"] != prix:
                            self.carte["plusieurs"] = True
                cle = _cle_registre(texte)
                if any(mot in cle for mot in
                       ("en stock", "rupture", "disponible",
                        "indisponible", "epuise")):
                    if not self.carte["stock"]:
                        self.carte["stock"] = texte[:80]

            def handle_endtag(self, balise):
                if balise not in [b for b, _, _ in self.pile]:
                    return              # fermeture orpheline : ignorée
                while self.pile:
                    sommet, _, _ = self.pile.pop()
                    if sommet == balise:
                        break
                if self.carte is not None \
                        and len(self.pile) < self.carte["profondeur"]:
                    carte, self.carte = self.carte, None
                    if carte["page"] and analyseur.canonique \
                            and _hote(analyseur.canonique) \
                            == _hote(analyseur.base):
                        carte["lien"] = analyseur.canonique
                    if carte["plusieurs"]:
                        # « 10 000 – 20 000 » : à choisir sur le site.
                        carte["prix"] = carte["prix_barre"] = None
                        carte["stock"] = "prix selon le modèle choisi"
                    if carte["lien"] or carte["nom"]:
                        if not carte["nom"]:
                            carte["nom"] = carte["textes"][0] \
                                if carte["textes"] else ""
                        analyseur.produits.append(carte)

        self.parseur = Parseur()

    def analyser(self, page_html):
        try:
            self.parseur.feed(page_html)
            self.parseur.close()
        except Exception:
            pass
        # Repli boutique statique : liens /produits/*.html hors cartes,
        # prix cherché dans le texte qui suit le lien.
        if not self.produits:
            for m in re.finditer(
                    r'href="([^"]*/produits/[^"]+\.html)"[^>]*>(.*?)</a>'
                    r"(.{0,600}?)(?=<a\s|</li>|</div>\s*</div>|$)",
                    page_html, re.IGNORECASE | re.DOTALL):
                lien = urllib.parse.urljoin(self.base, m.group(1))
                nom = re.sub(r"<[^>]+>", " ", m.group(2)).strip()
                suite = re.sub(r"<[^>]+>", " ", m.group(3))
                prix = None
                pm = re.search(
                    r"(\d[\d\s.]{2,}(?:,\d{1,2})?)\s*(?:F\s*CFA|FCFA|XOF|€)",
                    suite)
                if pm:
                    prix = _analyser_prix(pm.group(1))
                barre = None
                bm = re.search(r"<(?:del|s)[^>]*>(.*?)</(?:del|s)>",
                               m.group(3), re.IGNORECASE | re.DOTALL)
                if bm:
                    barre = _analyser_prix(re.sub(r"<[^>]+>", " ",
                                                  bm.group(1)))
                stock = ""
                sm = re.search(r"(en stock|rupture[^<]{0,30}|disponible|"
                               r"indisponible)", suite, re.IGNORECASE)
                if sm:
                    stock = sm.group(1)
                image = ""
                im = re.search(r'<img[^>]+(?:src|data-src)="([^"]+)"',
                               m.group(0), re.IGNORECASE)
                if im and not im.group(1).startswith("data:"):
                    candidate = urllib.parse.urljoin(self.base, im.group(1))
                    if _hote(candidate) == _hote(self.base) \
                            and candidate.startswith(("http://", "https://")):
                        image = candidate.split("?")[0]
                if nom:
                    self.produits.append({
                        "nom": nom, "lien": lien.split("?")[0],
                        "prix": prix, "prix_barre": barre, "stock": stock,
                        "image": image, "textes": []})
        return self.produits


def _correspond(nom, mots):
    cle_nom = _cle_registre(nom)
    return all(_cle_registre(mot) in cle_nom for mot in mots.split()
               if mot.strip())


def _chercher_sur_site(site, mots, lire_page):
    """WooCommerce (/?s=&post_type=product) puis boutique statique
    (/boutique.html, /categories/<nom>.html, /produits/<nom>.html)."""
    base = site["adresse"]
    erreurs = []
    trouves = []
    url_woo = base + "/?s=" + urllib.parse.quote(mots) + "&post_type=product"
    try:
        page = lire_page(url_woo)
        analyseur = _AnalyseurProduits(base + "/")
        trouves = [p for p in analyseur.analyser(page)
                   if _correspond(p["nom"], mots) or "/product/" in p["lien"]]
        trouves = [p for p in trouves if _correspond(p["nom"], mots)]
    except Erreur as e:
        erreurs.append(str(e))
    if not trouves:
        try:
            page = lire_page(base + "/boutique.html")
            analyseur = _AnalyseurProduits(base + "/")
            produits = analyseur.analyser(page)
            trouves = [p for p in produits if _correspond(p["nom"], mots)]
            if not trouves:
                for lien_categorie in analyseur.liens_categories[:8]:
                    try:
                        page_cat = lire_page(lien_categorie)
                    except Erreur:
                        continue
                    analyseur_cat = _AnalyseurProduits(base + "/")
                    trouves += [p for p in analyseur_cat.analyser(page_cat)
                                if _correspond(p["nom"], mots)]
                    if trouves:
                        break
            if not produits and not analyseur.liens_categories:
                erreurs.append("page changée : aucun produit lu sur ce site")
        except Erreur as e:
            erreurs.append(str(e))
    # Dédoublonner par lien, garder l'ordre de la page.
    uniques, vus = [], set()
    for produit in trouves:
        cle = produit["lien"] or produit["nom"]
        if cle not in vus:
            vus.add(cle)
            uniques.append(produit)
    return uniques, erreurs


def produits_chercher(brut, lire_page=None):
    """« Ajoute 3 imprimantes au devis » : cherche sur les sites réglés, rend
    au plus 5 produits (nom, prix, prix barré, site, lien, date de
    lecture, stock écrit ou « à vérifier »). L'utilisateur choisit."""
    mots = _texte((brut or {}).get("mots"))
    if not mots:
        raise Erreur("produits : mots de recherche manquants")
    sites = sites_lire()["sites"]
    if not sites:
        raise Erreur("aucun site réglé (Paramètres > Documents > Nos sites)")
    lire_page = lire_page or _lire_page
    date_lecture = _maintenant()
    par_site, erreurs = [], []
    fin = time.monotonic() + 30         # l'appli attend 45 s au plus

    def lire_borne(url):
        if time.monotonic() > fin:
            raise Erreur("recherche trop longue, réessaie avec un nom précis")
        return lire_page(url)

    for site in sites:
        trouves, erreurs_site = _chercher_sur_site(site, mots, lire_borne)
        for produit in trouves:
            par_site.append({
                "nom": produit["nom"], "prix": produit["prix"],
                "prix_barre": produit["prix_barre"],
                "site": site["nom"], "site_id": site["id"],
                "lien": produit["lien"], "image": produit.get("image") or "",
                "date_lecture": date_lecture,
                "prix_type": site["prix"],
                "stock": produit["stock"] or "à vérifier",
            })
        if not trouves and erreurs_site:
            erreurs.append({"site": site["nom"],
                            "erreur": erreurs_site[-1]})
    # Au plus 5, en gardant les deux sites si le prix diffère : on
    # entrelace par site plutôt que de remplir avec le premier.
    produits = []
    files = {}
    for produit in par_site:
        files.setdefault(produit["site_id"], []).append(produit)
    while len(produits) < 5 and any(files.values()):
        for file in files.values():
            if file and len(produits) < 5:
                produits.append(file.pop(0))
    return {"produits": produits, "erreurs": erreurs,
            "date_lecture": date_lecture}


def produit_ligne(brut):
    """Produit choisi → ligne de devis. Prix HT du site : dans « Prix
    unitaire HT », TVA ajoutée aux totaux. TTC : ramené en HT par le
    code. HT ou TTC inconnu : demander, jamais de TVA en double."""
    brut = brut or {}
    produit = brut.get("produit") or {}
    prix = produit.get("prix")
    if prix in (None, ""):
        raise Erreur("produit sans prix sur le site : prix à saisir "
                     "à la main, jamais deviné")
    prix = _decimal(prix, "prix du produit")
    type_prix = _texte(brut.get("prix_type") or produit.get("prix_type")) \
        .lower()
    tva = _decimal(brut.get("tva_pct", 18), "taux de TVA")
    if type_prix == "inconnu" or type_prix not in ("ht", "ttc"):
        raise Erreur("prix HT ou TTC ? Demande à l'utilisateur avant "
                     "d'ajouter la ligne (jamais de TVA en double)")
    if type_prix == "ttc":
        prix_ht = arrondir_franc(prix * 100 / (100 + tva))
    else:
        prix_ht = arrondir_franc(prix)
    quantite = brut.get("quantite") or 1
    return {"ligne": {
        "designation": _texte(produit.get("nom")),
        "detail": "",
        "quantite": quantite,
        "prix_unitaire": prix_ht,
        # Date et lien gardés dans les données seulement, jamais sur le
        # document du client.
        "source_prix": {
            "site": _texte(produit.get("site")),
            "lien": _texte(produit.get("lien")),
            "date": _texte(produit.get("date_lecture"))[:10],
            "prix_affiche": float(prix) if prix != prix.to_integral_value()
            else int(prix),
            "prix_type": type_prix,
        }}}
