"""Lot 19-54 : quels sites fournisseurs lire pour une demande.

La liste de l'utilisateur peut être longue : on n'en lit que quelques-uns,
ceux qui vendent ce produit. Le choix se fait ici, par des mots, sans
modèle d'IA. Fonctions pures, aucun nom de site dans le code.
"""
import re
import unicodedata

PAR_RECHERCHE = 8       # au-delà, la recherche dépasserait son délai
A_CONTACTER_MAX = 4

# Ce qu'un site peut être ; seules les boutiques sont lues d'office.
GENRES = ("boutique", "occasion", "comparateur", "contact")

# Rayon -> mots d'une demande qui y mènent (sans accent, au singulier).
RAYONS = {
    "informatique": "ordinateur pc portable laptop imprimante ecran moniteur "
    "clavier souri ssd disque ram memoire serveur cartouche toner scanner "
    "copieur photocopieur photocopieuse antiviru licence window office "
    "macbook chromebook na webcam usb",
    "telephonie": "telephone smartphone iphone tablette ipad galaxy coque "
    "chargeur",
    "reseau": "routeur switch wifi ethernet rj45 fibre cat5 cat5e cat6 cat6a "
    "cat7 brassage baie rack voip ip ipbx pabx camera videosurveillance poe "
    "antenne sfp pare-feu firewall pointeuse",
    "solaire": "solaire panneau photovoltaique mppt hybride batterie "
    "lithium",
    "energie": "onduleur up kva stabilisateur regulateur groupe electrogene "
    "inverseur at batterie autonomie",
    "electromenager": "climatiseur clim split refrigerateur frigo "
    "congelateur tv televiseur television ventilateur cuisiniere gaziniere "
    "laver enceinte",
    "bureau": "chaise fauteuil ramette papier papeterie classeur stylo "
    "mobilier armoire toner cartouche destructeur",
    "batiment": "ciment cable disjoncteur tableau prise interrupteur "
    "luminaire ampoule peinture carrelage tole tuyau plomberie outillage "
    "perceuse parafoudre goulotte transformateur",
    "services": "installation maintenance etude audit prestataire formation "
    "location depannage",
    "divers": "pneu moto tricycle arduino capteur carburant pompe",
}
_RAYONS_MOTS = {r: frozenset(m.split()) for r, m in RAYONS.items()}
_OCCASION = {"occasion", "reconditionne", "reconditionnee", "main"}
_VIDES = {"le", "la", "les", "un", "une", "de", "du", "des", "et", "ou",
          "pour", "avec", "sans", "a", "au", "en", "l", "d", "prix"}


def mots_de(texte):
    """Mots sans accent ni pluriel, mots vides retirés."""
    texte = "".join(c for c in unicodedata.normalize("NFD", str(texte).lower())
                    if not unicodedata.combining(c))
    return [m[:-1] if len(m) > 2 and m[-1] in "sx" else m
            for m in re.findall(r"[a-z0-9]+(?:-feu)?", texte)
            if m not in _VIDES]


def _points(site, demande, touches):
    """Le rayon principal (le premier) compte plus que les autres, puis les
    mots propres au site (produits, marques) départagent."""
    rayon = 0
    for place, nom in enumerate(site.get("rayons") or ()):
        rayon = max(rayon, touches.get(nom, 0) * (3 if place == 0 else 2))
    propres = set()
    for mot in site.get("mots") or ():
        propres.update(mots_de(mot))
    return rayon + min(3, len(propres.intersection(demande)))


def choisir(sites, mots):
    """(sites à lire, sites à contacter), dans l'ordre d'intérêt puis
    l'ordre de l'utilisateur. Un site sans rayon est toujours candidat :
    l'utilisateur l'a ajouté sans rien préciser."""
    demande = mots_de(mots)
    uniques = set(demande)
    touches = {r: len(uniques & cles) for r, cles in _RAYONS_MOTS.items()}
    occasion = bool(uniques & _OCCASION)
    lus, contacts, generaux, comparateurs = [], [], [], []
    for place, site in enumerate(sites):
        genre = site.get("genre") or "boutique"
        points = _points(site, uniques, touches)
        connu = bool(site.get("rayons") or site.get("mots"))
        if genre == "contact":
            if points:
                contacts.append((-points, place, site))
        elif genre == "occasion" and not occasion:
            continue
        elif genre == "comparateur":
            comparateurs.append(site)
        elif points or not connu:
            # Occasion demandée : ses sites d'abord.
            bonus = 10 if genre == "occasion" else 0
            lus.append((-(points or 1) - bonus, place, site))
        elif "generaliste" in (site.get("rayons") or ()):
            generaux.append((0, place, site))
    lus.sort(key=lambda t: t[:2])
    contacts.sort(key=lambda t: t[:2])
    # Une place reste au premier comparateur : un prix de référence.
    boutiques = PAR_RECHERCHE - min(1, len(comparateurs))
    choisis = [t[2] for t in (lus + generaux)[:boutiques]]
    choisis += comparateurs[:PAR_RECHERCHE - len(choisis)]
    return choisis, [t[2] for t in contacts[:A_CONTACTER_MAX]]
