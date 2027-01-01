# Lot 19-48 (découpage de documents.py) : base commune : constantes, Erreur, dossiers
# de données, verrou, dates, montants, montant en lettres, identifiants, magasins
# JSON. Code déplacé sans changement depuis documents.py ; ne pas importer documents
# ici (chargement en double).

import calendar
import copy
import datetime
import decimal
import json
import os
import re
import sys
import time
import unicodedata
import uuid


RACINE = os.path.dirname(os.path.abspath(__file__))
if RACINE not in sys.path:
    sys.path.insert(0, RACINE)
import ecriture  # noqa: E402
import suppression  # noqa: E402  (lot 18-2 G : corbeille partagée)
import tableur_xlsx  # noqa: E402  (lot 18-2 : Excel devis et suivi)
VERSION_MODELE = 1
CREATE_NO_WINDOW = 0x08000000

POLICES = ("Arial", "Calibri", "Times New Roman", "Georgia")
GENRES_BLOCS = (
    "entete", "titre", "informations", "encadre", "texte", "liste", "cases",
    "tableau", "totaux", "montant_lettres", "signatures", "pied",
    # Lot 18-5 A : article/annexe = blocs du modèle d'un contrat
    # ({id stable, titre, options.texte}, numérotés au rendu, renvois
    # {article:id}/{annexe:id}) ; "articles" = liste dynamique des
    # données, même rendu.
    "article", "annexe", "articles",
    # Lot 18-6 : fiche technique — listes dynamiques des données,
    # déployées dans resoudre_blocs comme les articles des contrats.
    "produits", "options", "accessoires", "sections",
)
FORMATS_COLONNE = ("texte", "nombre", "montant", "etat", "case", "numero")
TAILLE_LOGO_MAX = 2 * 1024 * 1024
DIMENSION_LOGO_MAX = 4000
# Lot 18-6 : photos de la fiche technique (JPEG/PNG locaux seulement).
TAILLE_PHOTO_MAX = 3 * 1024 * 1024
PHOTOS_MAX = 40
TAILLE_THEME_MAX = 5 * 1024 * 1024
# Lot 18-2 F : signature et cachet (une image chacun, dans les données).
TAILLE_SIGNATURE_MAX = 2 * 1024 * 1024
DIMENSION_SIGNATURE_MAX = 2000
PIXELS_SIGNATURE_MAX = 2_000_000
LARGEUR_SIGNATURE_MM = (20, 90)          # bornes du réglage, en mm
LARGEUR_SIGNATURE_DEFAUT = {"signature": 45, "cachet": 50}

THEME_DEFAUT = {
    "couleur_principale": "#0e5a78",
    "couleur_vive": "#8aa5ae",
    "fond_encadre": "#eef4f7",
    "couleur_texte": "#1f2a30",
    "police": "Arial",
    "taille": 10.5,
    "marges": 15,
}
SOCIETE_DEFAUT = {
    "logo": "",
    "nom": "Votre entreprise",
    "activite": "Votre activité",
    "telephone": "Votre téléphone",
    "email": "",
    "adresse": "Votre adresse",
    "rc": "RC",
    "compte": "Compte contribuable",
    "site": "Site web",
}
SERVICE_DEFAUT = {"nom": "Votre service", "email": "Votre e-mail"}
RESPONSABLE_DEFAUT = {
    "nom": "Responsable du service",
    "fonction": "",
    "email": "E-mail du responsable",
}
DEVIS_DEFAUT = {"prefixe": "DEV"}
# Lot 18-5 A : préfixes des contrats, réglables comme celui du devis.
CONTRAT_MAINTENANCE_DEFAUT = {"prefixe": "CMT"}
CONTRAT_LOCATION_DEFAUT = {"prefixe": "CLM"}
# Groupes de réglages « préfixe seul » : clé -> défaut.
_PREFIXES_DEFAUT = {"devis": DEVIS_DEFAUT,
                    "contrat_maintenance": CONTRAT_MAINTENANCE_DEFAUT,
                    "contrat_location": CONTRAT_LOCATION_DEFAUT}
# Lot 18-1 B : éditeur de modèles. Logo réglable (taille = largeur
# maximale en mm, place dans l'en-tête) ; défaut = rendu historique
# (52 mm au plus, à gauche). Modèles nommés : 10 au plus par type.
LOGO_DEFAUT = {"taille_mm": 52, "position": "gauche"}
LOGO_TAILLE_MM = (20, 80)
POSITIONS_LOGO = ("gauche", "centre", "droite")
MODELES_PAR_TYPE_MAX = 10


def _eclaircir(couleur):
    """Couleur éclaircie de moitié vers le blanc (fond « libelle »,
    lot 18-2B point 6) : aucun nouveau champ de thème."""
    brut = str(couleur).lstrip("#")
    canaux = [int(brut[i:i + 2], 16) for i in (0, 2, 4)]
    return "#" + "".join(
        f"{int((c + 255) / 2 + 0.5):02x}" for c in canaux)


class Erreur(Exception):
    """Erreur courte en français (jamais de traceback vers SAM)."""

    def __init__(self, message, manquants=None, erreurs=None):
        super().__init__(message)
        self.manquants = manquants or []
        # Erreurs structurées [{champ, message}] (lot 18-5 A).
        self.erreurs = erreurs or []


# ── dossiers de données ─────────────────────────────────────────────────────
def dossier_donnees():
    """Même fonction que fichiers.py / bridge.py : MAREXGEN_APP, sinon
    MAREXGEN_DATA, sinon ./data. Jamais de chemin fixe."""
    base = os.environ.get("MAREXGEN_APP", "").strip() \
        or os.environ.get("MAREXGEN_DATA", "").strip() or "data"
    return os.path.abspath(base)


def dossier_documents():
    return os.path.join(dossier_donnees(), "documents")


def _exiger_accord_suppression():
    """Lot 18-2 G : écran de l'appli, ou carte d'accord de SAM — même
    en Godmode, SAM ne supprime rien sans cette carte (suppression.py)."""
    if not suppression.suppression_autorisee(dossier_donnees()):
        raise Erreur("suppression refusée : l'accord de l'utilisateur "
                     "manque (carte d'accord obligatoire)")


def assurer_dossiers(annee=None):
    """Crée l'arborescence documents/ si elle manque. Ne déplace, ne
    renomme et ne supprime jamais rien d'existant."""
    base = dossier_documents()
    for sous in ("modeles", "logos", "brouillons", "signature-cachet"):
        os.makedirs(os.path.join(base, sous), exist_ok=True)
    for info in TYPES.values():
        os.makedirs(os.path.join(base, info["dossier"]), exist_ok=True)
        if annee:
            os.makedirs(os.path.join(base, info["dossier"], str(annee)),
                        exist_ok=True)
    return base


def _ecrire_atomique(chemin, donnees):
    ecriture.ecrire_atomique(chemin, donnees)


def _ecrire_json_atomique(chemin, objet):
    _ecrire_atomique(
        chemin,
        (json.dumps(objet, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


class _VerrouFichier:
    """Verrou inter-processus par création exclusive (compteur de devis,
    registres d'identifiants). Un verrou abandonné (> 30 s) est repris."""

    def __init__(self, chemin, delai=10.0):
        self.chemin = chemin + ".verrou"
        self.delai = delai
        self.fd = None

    def __enter__(self):
        os.makedirs(os.path.dirname(self.chemin) or ".", exist_ok=True)
        fin = time.monotonic() + self.delai
        while True:
            try:
                self.fd = os.open(self.chemin,
                                  os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(self.fd, str(os.getpid()).encode())
                return self
            except (FileExistsError, PermissionError):
                # Windows : PermissionError tant qu'un verrou voisin s'efface.
                try:
                    age = time.time() - os.path.getmtime(self.chemin)
                    if age > 30:
                        os.unlink(self.chemin)
                        continue
                except OSError:
                    pass
                if time.monotonic() > fin:
                    raise Erreur("fichier occupé, réessaie dans un instant")
                time.sleep(0.02)

    def __exit__(self, *exc):
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = None
        try:
            os.unlink(self.chemin)
        except OSError:
            pass
        return False


# ── dates, heures, durées ───────────────────────────────────────────────────
MOIS_FR = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet",
           "août", "septembre", "octobre", "novembre", "décembre")
JOURS_FR = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi",
            "dimanche")


def analyser_date(valeur, libelle="date"):
    if isinstance(valeur, datetime.date) and not isinstance(
            valeur, datetime.datetime):
        return valeur
    texte = str(valeur or "").strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.datetime.strptime(texte, fmt).date()
        except ValueError:
            continue
    raise Erreur(f"{libelle} illisible : « {texte} » (AAAA-MM-JJ attendu)")


def date_fr(d, jour_semaine=False):
    if d is None:
        return ""
    texte = f"{d.day} {MOIS_FR[d.month - 1]} {d.year}"
    if jour_semaine:
        texte = f"{JOURS_FR[d.weekday()].capitalize()} {texte}"
    return texte


def analyser_heure(valeur, libelle="heure"):
    texte = str(valeur or "").strip().lower().replace("h", ":")
    m = re.fullmatch(r"(\d{1,2})(?::(\d{1,2}))?", texte)
    if not m:
        raise Erreur(f"{libelle} illisible : « {valeur} » (HH:MM attendu)")
    h, mn = int(m.group(1)), int(m.group(2) or 0)
    if h > 23 or mn > 59:
        raise Erreur(f"{libelle} illisible : « {valeur} »")
    return h * 60 + mn


def heure_fr(minutes):
    h, mn = divmod(minutes % (24 * 60), 60)
    return f"{h} h {mn:02d}" if mn else f"{h} h"


def duree_minutes(debut, fin):
    """Durée d'intervention, y compris après minuit (fin < début)."""
    d = fin - debut
    if d < 0:
        d += 24 * 60
    return d


def duree_fr(minutes):
    h, mn = divmod(minutes, 60)
    if h and mn:
        return f"{h} h {mn:02d}"
    if h:
        return f"{h} h"
    return f"{mn} min"


# ── montants : FCFA entiers, arrondi au franc ───────────────────────────────
def _decimal(valeur, libelle):
    if isinstance(valeur, bool) or valeur is None:
        raise Erreur(f"{libelle} manquant ou illisible")
    texte = re.sub(r"\s", "", str(valeur))
    # « 385,000 » : 385 ou 385 000 ? Jamais deviné sur un prix.
    if isinstance(valeur, str) and re.fullmatch(r"-?\d{1,3}(?:[.,]\d{3})+", texte):
        raise Erreur(f"{libelle} ambigu : « {valeur} » (écris-le sans "
                     "virgule ni point, par exemple 385000)")
    try:
        nombre = decimal.Decimal(texte.replace(",", "."))
    except decimal.InvalidOperation:
        raise Erreur(f"{libelle} illisible : « {valeur} »")
    if not nombre.is_finite():
        raise Erreur(f"{libelle} illisible : « {valeur} »")
    return nombre


def arrondir_franc(valeur):
    return int(valeur.quantize(decimal.Decimal("1"),
                                rounding=decimal.ROUND_HALF_UP))


def formater_montant(n):
    """1 652 000 — espaces fines insécables remplacées par des espaces
    ordinaires (identiques en HTML, PDF et Word)."""
    signe = "-" if n < 0 else ""
    chiffres = str(abs(int(n)))
    groupes = []
    while chiffres:
        groupes.append(chiffres[-3:])
        chiffres = chiffres[:-3]
    return signe + " ".join(reversed(groupes))


def formater_nombre(valeur):
    d = _decimal(valeur, "nombre")
    if d == d.to_integral_value():
        return formater_montant(int(d))
    texte = format(d.normalize(), "f").replace(".", ",")
    return texte


# ── montant en lettres (français) ───────────────────────────────────────────
_UNITES = ("zéro", "un", "deux", "trois", "quatre", "cinq", "six", "sept",
           "huit", "neuf", "dix", "onze", "douze", "treize", "quatorze",
           "quinze", "seize", "dix-sept", "dix-huit", "dix-neuf")
_DIZAINES = ("", "", "vingt", "trente", "quarante", "cinquante", "soixante",
             "soixante", "quatre-vingt", "quatre-vingt")


def _lettres_moins_100(n, devant_mille=False):
    if n < 20:
        return _UNITES[n]
    dizaine, unite = divmod(n, 10)
    base = _DIZAINES[dizaine]
    if dizaine in (7, 9):            # soixante-dix…, quatre-vingt-dix…
        reste = n - (60 if dizaine == 7 else 80)
        if reste == 11 and dizaine == 7:
            return "soixante et onze"
        return f"{base}-{_UNITES[reste]}"
    if unite == 0:
        # 80 prend un s, sauf devant mille (quatre-vingt mille).
        return base + ("s" if n == 80 and not devant_mille else "")
    if unite == 1 and dizaine != 8:  # vingt et un, mais quatre-vingt-un
        return f"{base} et un"
    return f"{base}-{_UNITES[unite]}"


def _lettres_moins_1000(n, devant_mille=False):
    centaines, reste = divmod(n, 100)
    morceaux = []
    if centaines:
        if centaines == 1:
            morceaux.append("cent")
        else:
            # 200 prend un s, sauf devant mille (deux cent mille).
            s = "s" if reste == 0 and not devant_mille else ""
            morceaux.append(f"{_UNITES[centaines]} cent{s}")
    if reste:
        morceaux.append(_lettres_moins_100(reste, devant_mille))
    return " ".join(morceaux)


def nombre_en_lettres(n):
    n = int(n)
    if n == 0:
        return "zéro"
    if n < 0:
        return "moins " + nombre_en_lettres(-n)
    echelles = ((10 ** 12, "billion"), (10 ** 9, "milliard"),
                (10 ** 6, "million"), (10 ** 3, "mille"))
    morceaux = []
    reste = n
    for valeur, nom in echelles:
        q, reste = divmod(reste, valeur)
        if not q:
            continue
        if nom == "mille":
            morceaux.append("mille" if q == 1
                            else _lettres_moins_1000(q, True) + " mille")
        elif q == 1:
            morceaux.append(f"un {nom}")
        else:
            morceaux.append(f"{_lettres_moins_1000(q)} {nom}s")
    if reste:
        morceaux.append(_lettres_moins_1000(reste))
    return " ".join(morceaux)


def montant_en_lettres(n):
    texte = nombre_en_lettres(n)
    # « un million de francs », mais « un million deux cent mille francs ».
    de = " de" if n and int(n) % 10 ** 6 == 0 else ""
    # Singulier pour 0 et 1 : « Zéro franc », « Un franc ».
    unite = " franc CFA TTC" if abs(int(n)) <= 1 else " francs CFA TTC"
    return texte[0].upper() + texte[1:] + de + unite


def calculer_devis(lignes, tva_pct):
    """Totaux faits par le code : un total fourni par l'IA est ignoré.
    Remise facultative par ligne : remise_pct (%) ou remise (francs).
    Lot 18-5 A : une ligne de contrat peut porter « visites_par_an »
    (ou « visites ») : total = visites × quantité × prix unitaire HT.
    Sans ce champ, le calcul est exactement celui d'avant."""
    calculees = []
    total_ht = 0
    total_brut = 0
    for i, ligne in enumerate(lignes, 1):
        qte = _decimal(ligne.get("quantite", 1), f"quantité ligne {i}")
        visites_brut = ligne.get("visites_par_an", ligne.get("visites"))
        visites = _decimal(visites_brut, f"visites ligne {i}") \
            if visites_brut not in (None, "") else decimal.Decimal(1)
        # Arrondi d'abord : le prix affiché × la quantité donne le total.
        pu = decimal.Decimal(arrondir_franc(_decimal(
            ligne.get("prix_unitaire"), f"prix unitaire ligne {i}")))
        if qte <= 0:
            raise Erreur(f"quantité ligne {i} : doit être positive")
        if visites <= 0:
            raise Erreur(f"visites ligne {i} : doit être positif")
        if pu < 0:
            raise Erreur(f"prix unitaire ligne {i} : doit être positif ou nul")
        brut = visites * qte * pu
        if ligne.get("remise_pct") not in (None, ""):
            pct = _decimal(ligne["remise_pct"], f"remise ligne {i}")
            if pct < 0 or pct > 100:
                raise Erreur(f"remise ligne {i} : entre 0 et 100 %")
            net = brut * (decimal.Decimal(100) - pct) / 100
        elif ligne.get("remise") not in (None, ""):
            remise = _decimal(ligne["remise"], f"remise ligne {i}")
            if remise < 0:
                raise Erreur(f"remise ligne {i} : doit être positive ou nulle")
            net = brut - remise
            if net < 0:
                raise Erreur(f"remise ligne {i} : dépasse le montant de la ligne")
        else:
            net = brut
        total = arrondir_franc(net)
        total_ht += total
        total_brut += arrondir_franc(brut)
        calculee = {**ligne, "quantite": float(qte)
                    if qte != qte.to_integral_value() else int(qte),
                    "prix_unitaire": arrondir_franc(pu),
                    "total_ht": total}
        if visites_brut not in (None, ""):
            calculee["visites_par_an"] = float(visites) \
                if visites != visites.to_integral_value() else int(visites)
        calculees.append(calculee)
    tva = _decimal(tva_pct, "taux de TVA")
    if tva < 0 or tva > 100:
        raise Erreur("taux de TVA : entre 0 et 100 %")
    montant_tva = arrondir_franc(decimal.Decimal(total_ht) * tva / 100)
    return {
        "lignes": calculees,
        "total_brut": total_brut,
        "remise_totale": total_brut - total_ht,
        "total_ht": total_ht,
        "tva_pct": float(tva) if tva != tva.to_integral_value() else int(tva),
        "montant_tva": montant_tva,
        "total_ttc": total_ht + montant_tva,
    }


# ── lot 18-5 A : mois, durées en lettres, échéances ────────────────────────
def ajouter_mois(jour, mois):
    """Ajoute des mois (négatifs possibles), fin de mois respectée :
    31 janvier + 1 mois = 28/29 février ; 29 février + 12 mois =
    28 février l'année suivante."""
    total = jour.year * 12 + (jour.month - 1) + int(mois)
    annee, mois0 = divmod(total, 12)
    dernier = calendar.monthrange(annee, mois0 + 1)[1]
    return datetime.date(annee, mois0 + 1, min(jour.day, dernier))


def fin_contrat(debut, duree_mois):
    """Dernier jour du contrat : début + durée − 1 jour (12 mois à
    partir du 1er janvier = jusqu'au 31 décembre)."""
    return ajouter_mois(debut, int(duree_mois)) - datetime.timedelta(days=1)


def preavis_limite(debut, duree_mois, preavis_mois):
    """Date limite pour prévenir avant la fin : fin − préavis (mois)."""
    return ajouter_mois(fin_contrat(debut, duree_mois), -int(preavis_mois))


def duree_mois_texte(mois):
    """« douze (12) mois » : lettres et chiffres du même champ."""
    n = int(mois)
    return f"{nombre_en_lettres(n)} ({n}) mois"


def echeances(total_ttc, nombre, debut=None, intervalle_mois=None):
    """Échéances d'un total TTC : parts égales, la dernière reçoit la
    différence d'arrondi (somme toujours exacte). Dates facultatives :
    première à `debut`, puis tous les `intervalle_mois` mois.
    Rend [{numero, date (ISO ou ""), montant}]."""
    nombre = int(nombre)
    if nombre < 1:
        raise Erreur("nombre d'échéances : 1 au moins")
    total = int(total_ttc)
    part = total // nombre
    montants = [part] * (nombre - 1) + [total - part * (nombre - 1)]
    resultat = []
    for i, montant in enumerate(montants):
        jour = ""
        if debut is not None and intervalle_mois:
            jour = ajouter_mois(debut, i * int(intervalle_mois)).isoformat()
        elif debut is not None and i == 0:
            jour = debut.isoformat()
        resultat.append({"numero": i + 1, "date": jour, "montant": montant})
    return resultat


# ── identifiants stables client / appareil ──────────────────────────────────
def _cle_registre(texte):
    texte = unicodedata.normalize("NFKD", str(texte or ""))
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", texte.strip().lower())


def assigner_identifiants(donnees):
    """Un identifiant stable par client et par appareil, gardé dans les
    données (servira à l'historique par machine). Lot 18-5 A : aussi
    les sites et équipements d'un contrat/planning (registre, comme
    les appareils), et un id sur chaque visite, échéance et compteur
    (préparé pour le lot 18-5 B, sans affichage)."""
    chemin = os.path.join(dossier_documents(), "modeles",
                          "identifiants.json")
    assurer_dossiers()
    with _VerrouFichier(chemin):
        try:
            with open(chemin, encoding="utf-8") as f:
                registre = json.load(f)
            clients = registre.setdefault("clients", {})
            appareils = registre.setdefault("appareils", {})
            sites_reg = registre.setdefault("sites", {})
            equipements_reg = registre.setdefault("equipements", {})
        except Exception:
            _mettre_de_cote(chemin)
            clients, appareils, sites_reg, equipements_reg = {}, {}, {}, {}
            registre = {"clients": clients, "appareils": appareils,
                        "sites": sites_reg, "equipements": equipements_reg}
        client = donnees.get("client")
        if isinstance(client, dict) and client.get("nom"):
            if not client.get("id"):
                cle = _cle_registre(client["nom"])
                client["id"] = clients.get(cle) or uuid.uuid4().hex
                clients[cle] = client["id"]
        for appareil in donnees.get("appareils") or []:
            if not isinstance(appareil, dict) or appareil.get("id"):
                continue
            cle = _cle_registre("|".join(
                str(appareil.get(k) or "") for k in
                ("marque", "modele", "serie", "nom")))
            if cle.strip("|"):
                appareil["id"] = appareils.get(cle) or uuid.uuid4().hex
                appareils[cle] = appareil["id"]
        # Sites : « Agence A » vaut {"nom": "Agence A"} (contrats).
        sites = donnees.get("sites")
        if isinstance(sites, list):
            donnees["sites"] = [
                {"nom": site} if isinstance(site, str) else site
                for site in sites]
            for site in donnees["sites"]:
                if not isinstance(site, dict) or site.get("id"):
                    continue
                cle = _cle_registre("|".join(
                    str(site.get(k) or "") for k in ("nom", "ville", "zone")))
                if cle.strip("|"):
                    site["id"] = sites_reg.get(cle) or uuid.uuid4().hex
                    sites_reg[cle] = site["id"]
        for equipement in donnees.get("equipements") or []:
            if not isinstance(equipement, dict) or equipement.get("id"):
                continue
            cle = _cle_registre("|".join(
                str(equipement.get(k) or "") for k in
                ("marque", "modele", "serie", "nom", "site")))
            if cle.strip("|"):
                equipement["id"] = equipements_reg.get(cle) \
                    or uuid.uuid4().hex
                equipements_reg[cle] = equipement["id"]
        for cle_liste in ("visites", "echeances", "compteurs"):
            for element in donnees.get(cle_liste) or []:
                if isinstance(element, dict) and not element.get("id"):
                    element["id"] = uuid.uuid4().hex
        _ecrire_json_atomique(chemin, registre)
    return donnees


def _mettre_de_cote(chemin):
    """Un fichier abîmé est gardé à côté, jamais écrasé ni effacé."""
    if os.path.exists(chemin):
        horodatage = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        os.replace(chemin, f"{chemin}.abime-{horodatage}")


# ── lot 18-2 patch A : volet Documents, suivi annuel, nos produits ──────────
# Le volet (frontend) et SAM passent par les mêmes fonctions et les mêmes
# données : un document commencé avec SAM s'ouvre dans le volet, et inverse.

def _lire_json_magasin(chemin, defaut, libelle):
    """Magasin JSON géré par l'appli. Abîmé : mis de côté (jamais effacé),
    valeurs d'origine, et l'appli le dit (avertissement rendu)."""
    if not os.path.exists(chemin):
        return copy.deepcopy(defaut), []
    try:
        for essai in range(20):
            try:
                with open(chemin, encoding="utf-8") as f:
                    texte = f.read()
                break
            except FileNotFoundError:
                return copy.deepcopy(defaut), []
            except UnicodeDecodeError:
                raise
            except OSError:
                # Fichier seulement occupé : jamais pris pour un fichier
                # abîmé, sinon des données saines partiraient de côté.
                if essai == 19:
                    raise Erreur(f"le fichier {libelle} est occupé, "
                                 "réessaie dans un instant")
                time.sleep(0.05)
        brut = json.loads(texte)
        if not isinstance(brut, type(defaut)):
            raise ValueError("structure")
        return brut, []
    except (ValueError, RecursionError):
        _mettre_de_cote(chemin)
        return copy.deepcopy(defaut), [
            f"Le fichier {libelle} était abîmé : il a été mis de côté "
            "(pas effacé) et repart à vide."]


def _maintenant():
    return datetime.datetime.now().isoformat(timespec="seconds")


def _valeur_chemin(donnees, chemin):
    courant = donnees
    for morceau in chemin.split("."):
        if not isinstance(courant, dict):
            return None
        courant = courant.get(morceau)
    return courant


def _charger_base(chemin_json, type_doc):
    """Nouvelle version : reprendre les données gardées avec le document."""
    reel = os.path.realpath(str(chemin_json))
    base_docs = os.path.realpath(dossier_documents())
    if not reel.startswith(base_docs + os.sep) or not reel.endswith(".json"):
        raise Erreur("document de base introuvable dans les documents")
    try:
        with open(reel, encoding="utf-8") as f:
            stocke = json.load(f)
    except Exception:
        raise Erreur("document de base illisible")
    if stocke.get("type") != type_doc or not isinstance(
            stocke.get("donnees"), dict):
        raise Erreur("document de base d'un autre type")
    if stocke.get("exemple"):
        raise Erreur("un exemple ne peut pas servir de base")
    return stocke


# TYPES est lu par assurer_dossiers ; le registre dépend des
# préparateurs, qui dépendent de cette base : import en bas
# de fichier pour casser le cycle (documents.py importe
# documents_base en premier).
from documents_types import TYPES  # noqa: E402
