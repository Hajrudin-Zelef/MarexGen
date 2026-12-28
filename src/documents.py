"""Lot 18-1 (patch A) : documents professionnels — moteur de modèles A4.

    python documents.py types
    python documents.py champs <type>
    python documents.py creer <type>          (données JSON sur stdin)
    python documents.py vierge <type>
    python documents.py exemple <type> [--dossier <dossier>]
    python documents.py apercu <type>         (HTML d'aperçu, données d'exemple)
    python documents.py reglages-lire
    python documents.py reglages-ecrire       (JSON sur stdin)
    python documents.py logo <chemin>
    python documents.py importer-theme <chemin>
    python documents.py exporter-theme
    python documents.py formulaire <type>     (champs du volet, depuis le modèle)
    python documents.py valider <type>        (contrôles, erreurs structurées)
    python documents.py apercu-donnees <type> (HTML, données sur stdin, tolérant)
    python documents.py liste                 (documents créés, filtres sur stdin)
    python documents.py brouillon-ecrire|lire|supprimer, brouillons-lister
    python documents.py document-supprimer (corbeille, accord obligatoire)
    python documents.py document-miniature (écran seulement)
    python documents.py clients-lister, client-ecrire|supprimer
    python documents.py sites-lire, sites-ecrire   (Nos produits)
    python documents.py produits-chercher, produit-ligne
    python documents.py suivi-lire|ecrire|supprimer|proposer|accepter
    python documents.py suivi-exporter, suivi-importer-apercu|accepter
    python documents.py rapport-preparer (rapport de la semaine, brouillon)
    python documents.py bilan            (bilan direction, une page A4)
    python documents.py signature-cachet-lire|enregistrer|supprimer|largeur
        (page Signature et cachet de l'appli seulement, jamais SAM)
    python documents.py modeles-lire|apercu|essai|brouillon-ecrire|
        brouillon-abandonner|valider|dupliquer|renommer|utiliser|
        retablir|supprimer|exporter   (JSON sur stdin, éditeur de
        modèles de l'appli seulement, jamais SAM)
    python documents.py modeles-importer|modeles-logo-choisir <chemin>
        (sélecteur Windows de l'appli seulement, jamais SAM)

Un modèle est un JSON versionné : thème, société/service/responsable et une
liste ordonnée de BLOCS génériques (en-tête, titre, informations, encadré,
texte, liste, cases, tableau, totaux, montant en lettres, signatures, pied).
Le même JSON produit l'aperçu HTML, le PDF (Chromium via src/pdf.py) et le
Word .docx (bibliothèque standard). Aucune présentation codée à part.

Les types de documents vivent dans le registre TYPES : ajouter un type
(contrat, planning, relevé…) = une entrée du registre (champs, blocs,
préparation des valeurs), sans toucher au moteur de rendu.

Lot 18-5 A : contrat_maintenance, contrat_location, devis_contrat,
planning (paysage, Excel), releve ; fiche d'intervention avec
prochaine_visite/contrat facultatifs. Articles du contrat : blocs
article/annexe du modèle (id stable, options.texte) ou données
« articles » [{id, titre, texte}] ; {champ} repris des champs,
{article:id}/{annexe:id} renvois recalculés. État etat_contrat
(brouillon/valide/signe), avenant_de, erreurs [{champ, message}].

Données (jamais dans le dépôt) : <données>/documents/{modeles,logos,
brouillons,devis/AAAA,interventions/AAAA,rapports/AAAA,reunions/AAAA,
visites/AAAA,contrats-maintenance/AAAA,contrats-location/AAAA,
devis-contrats/AAAA,plannings/AAAA,releves/AAAA}. Le dépôt ne
contient que les modèles neutres ci-dessous.
"""

import argparse
import base64
import binascii
import calendar
import copy
import datetime
import decimal
import hashlib
import hmac
import html
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
import zlib

RACINE = os.path.dirname(os.path.abspath(__file__))
if RACINE not in sys.path:
    sys.path.insert(0, RACINE)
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


def _remplacer(source, cible):
    """os.replace, avec reprise : Windows refuse tant qu'un autre processus
    lit la cible (aperçu, liste, antivirus)."""
    for essai in range(20):
        try:
            os.replace(source, cible)
            return
        except PermissionError:
            if essai == 19:
                raise
            time.sleep(0.05)


def _ecrire_atomique(chemin, donnees):
    """Écriture atomique : temporaire du même dossier, fsync, remplacement."""
    dossier = os.path.dirname(chemin) or "."
    os.makedirs(dossier, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".marexgen-doc-", dir=dossier)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(donnees)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        _remplacer(tmp, chemin)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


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


# ── validation champ par champ (thème, modèle, import) ──────────────────────
_RE_COULEUR = re.compile(r"^#[0-9a-fA-F]{6}$")
_RE_PREFIXE = re.compile(r"^[A-Za-z]{1,6}$")


def _texte_valide(valeur, champ, maxi=300):
    if not isinstance(valeur, str):
        raise Erreur(f"{champ} : texte attendu")
    if len(valeur) > maxi:
        raise Erreur(f"{champ} : {maxi} caractères au plus")
    if any(ord(c) < 32 and c not in "\n\t" for c in valeur):
        raise Erreur(f"{champ} : caractère interdit")
    return valeur.strip()


def _texte_sans_html_ni_chemin(valeur, champ, maxi=300):
    texte = _texte_valide(valeur, champ, maxi)
    if "<" in texte or ">" in texte:
        raise Erreur(f"{champ} : HTML refusé")
    if ".." in texte or "://" in texte:
        raise Erreur(f"{champ} : chemin ou adresse refusé")
    return texte


def valider_theme(brut, partiel=False):
    if not isinstance(brut, dict):
        raise Erreur("thème : objet attendu")
    inconnues = set(brut) - set(THEME_DEFAUT)
    if inconnues:
        raise Erreur(f"thème : champ inconnu « {sorted(inconnues)[0]} »")
    theme = {} if partiel else dict(THEME_DEFAUT)
    for cle in ("couleur_principale", "couleur_vive", "fond_encadre",
                "couleur_texte"):
        if cle in brut:
            if not isinstance(brut[cle], str) or not _RE_COULEUR.match(brut[cle]):
                raise Erreur(f"thème.{cle} : couleur #rrggbb attendue")
            theme[cle] = brut[cle].lower()
    if "police" in brut:
        if brut["police"] not in POLICES:
            raise Erreur("thème.police : Arial, Calibri, Times New Roman "
                         "ou Georgia")
        theme["police"] = brut["police"]
    if "taille" in brut:
        taille = brut["taille"]
        if isinstance(taille, bool) or not isinstance(taille, (int, float)) \
                or not 10 <= taille <= 12:
            raise Erreur("thème.taille : entre 10 et 12 pt")
        theme["taille"] = float(taille)
    if "marges" in brut:
        marges = brut["marges"]
        if isinstance(marges, bool) or not isinstance(marges, (int, float)) \
                or not 12 <= marges <= 25:
            raise Erreur("thème.marges : entre 12 et 25 mm")
        theme["marges"] = float(marges)
    return theme


def valider_logo_reglage(brut, partiel=False, avec_fichier=False):
    """Réglage du logo : taille (largeur max, mm) et place dans
    l'en-tête ; avec_fichier ajoute le nom du fichier image (global
    ou « seulement ce modèle »). Partiel : seuls les champs donnés."""
    if not isinstance(brut, dict):
        raise Erreur("logo : objet attendu")
    autorisees = {"taille_mm", "position"} | ({"fichier"} if avec_fichier
                                              else set())
    inconnues = set(brut) - autorisees
    if inconnues:
        raise Erreur(f"logo : champ inconnu « {sorted(inconnues)[0]} »")
    logo = {} if partiel else dict(LOGO_DEFAUT)
    if avec_fichier and not partiel:
        logo["fichier"] = ""
    if "taille_mm" in brut:
        taille = brut["taille_mm"]
        if isinstance(taille, bool) or not isinstance(taille, (int, float)) \
                or not LOGO_TAILLE_MM[0] <= taille <= LOGO_TAILLE_MM[1]:
            raise Erreur(f"logo.taille_mm : entre {LOGO_TAILLE_MM[0]} et "
                         f"{LOGO_TAILLE_MM[1]} mm")
        logo["taille_mm"] = float(taille)
    if "position" in brut:
        if brut["position"] not in POSITIONS_LOGO:
            raise Erreur("logo.position : gauche, centre ou droite")
        logo["position"] = brut["position"]
    if "fichier" in brut:
        fichier = brut["fichier"]
        if not isinstance(fichier, str) or (fichier and (
                fichier != os.path.basename(fichier) or ".." in fichier
                or "/" in fichier or "\\" in fichier
                or not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", fichier))):
            raise Erreur("logo.fichier : nom de fichier simple attendu")
        logo["fichier"] = fichier
    return logo


def _valider_groupe(brut, defaut, nom, html_interdit=False):
    if not isinstance(brut, dict):
        raise Erreur(f"{nom} : objet attendu")
    inconnues = set(brut) - set(defaut)
    if inconnues:
        raise Erreur(f"{nom} : champ inconnu « {sorted(inconnues)[0]} »")
    groupe = dict(defaut)
    for cle, valeur in brut.items():
        if html_interdit:
            groupe[cle] = _texte_sans_html_ni_chemin(valeur, f"{nom}.{cle}")
        else:
            groupe[cle] = _texte_valide(valeur, f"{nom}.{cle}")
    return groupe


def valider_reglages(brut, html_interdit=False):
    """Réglages communs aux 5 modèles : thème, société, service,
    responsable, préfixe de devis. Chaque champ est validé."""
    if not isinstance(brut, dict):
        raise Erreur("réglages : objet attendu")
    inconnues = set(brut) - {"version", "theme", "societe", "service",
                             "responsable", "logo"} - set(_PREFIXES_DEFAUT)
    if inconnues:
        raise Erreur(f"réglages : champ inconnu « {sorted(inconnues)[0]} »")
    if brut.get("version", VERSION_MODELE) != VERSION_MODELE:
        raise Erreur("réglages : version non prise en charge")
    reglages = {
        "version": VERSION_MODELE,
        "theme": valider_theme(brut.get("theme") or {}),
        "societe": _valider_groupe(brut.get("societe") or {}, SOCIETE_DEFAUT,
                                   "societe", html_interdit),
        "service": _valider_groupe(brut.get("service") or {}, SERVICE_DEFAUT,
                                   "service", html_interdit),
        "responsable": _valider_groupe(brut.get("responsable") or {},
                                       RESPONSABLE_DEFAUT, "responsable",
                                       html_interdit),
        **{cle: dict(defaut) for cle, defaut in _PREFIXES_DEFAUT.items()},
        # Lot 18-1 B : absent des anciens theme.json/thèmes exportés,
        # le défaut (52 mm, gauche) redonne le rendu historique.
        "logo": valider_logo_reglage(brut.get("logo") or {}),
    }
    logo = reglages["societe"]["logo"]
    if logo and (logo != os.path.basename(logo) or ".." in logo
                 or "/" in logo or "\\" in logo
                 or not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", logo)):
        raise Erreur("societe.logo : nom de fichier simple attendu")
    # Préfixes (devis, contrats) : absents des anciens réglages, les
    # défauts DEV/CMT/CLM s'appliquent, rien ne casse.
    for cle in _PREFIXES_DEFAUT:
        groupe = brut.get(cle) or {}
        if not isinstance(groupe, dict) or set(groupe) - {"prefixe"}:
            raise Erreur(f"{cle} : seul le préfixe est réglable ici")
        if "prefixe" in groupe:
            prefixe = groupe["prefixe"]
            if not isinstance(prefixe, str) \
                    or not _RE_PREFIXE.match(prefixe):
                raise Erreur(f"{cle}.prefixe : 6 lettres au plus")
            reglages[cle]["prefixe"] = prefixe.upper()
    return reglages


def reglages_defaut():
    return valider_reglages({})


def _valider_champ_bloc(brut, genre):
    if not isinstance(brut, dict):
        raise Erreur("bloc.champs : objet attendu")
    autorisees = {"cle", "libelle", "largeur", "alignement", "format",
                  "lignes"}
    if set(brut) - autorisees:
        raise Erreur(f"bloc.champs : champ inconnu "
                     f"« {sorted(set(brut) - autorisees)[0]} »")
    champ = {}
    for cle in ("cle", "libelle"):
        if cle in brut:
            champ[cle] = _texte_sans_html_ni_chemin(brut[cle], f"champ.{cle}",
                                                    120)
    if "largeur" in brut:
        largeur = brut["largeur"]
        if largeur == "pleine":
            champ["largeur"] = "pleine"
        elif isinstance(largeur, (int, float)) and not isinstance(largeur, bool) \
                and 1 <= largeur <= 100:
            champ["largeur"] = float(largeur)
        else:
            raise Erreur("champ.largeur : nombre entre 1 et 100 ou « pleine »")
    if "alignement" in brut:
        if brut["alignement"] not in ("gauche", "centre", "droite"):
            raise Erreur("champ.alignement : gauche, centre ou droite")
        champ["alignement"] = brut["alignement"]
    if "format" in brut:
        if brut["format"] not in FORMATS_COLONNE:
            raise Erreur("champ.format : format inconnu")
        champ["format"] = brut["format"]
    if "lignes" in brut:
        lignes = brut["lignes"]
        if not isinstance(lignes, list) or len(lignes) > 6 or not all(
                isinstance(x, str) and len(x) <= 200 and "<" not in x
                and ">" not in x for x in lignes):
            raise Erreur("champ.lignes : liste de textes courts attendue")
        champ["lignes"] = lignes
    if genre in ("tableau", "informations") and not champ.get("libelle"):
        raise Erreur("champ.libelle : manquant")
    return champ


def valider_blocs(brut):
    if not isinstance(brut, list) or not brut or len(brut) > 60:
        raise Erreur("blocs : liste de 1 à 60 blocs attendue")
    blocs, ids = [], set()
    for i, b in enumerate(brut):
        if not isinstance(b, dict):
            raise Erreur(f"blocs[{i}] : objet attendu")
        autorisees = {"id", "genre", "titre", "visible", "largeur",
                      "alignement", "source", "champs", "lignes_vierges",
                      "options"}
        if set(b) - autorisees:
            raise Erreur(f"blocs[{i}] : champ inconnu "
                         f"« {sorted(set(b) - autorisees)[0]} »")
        genre = b.get("genre")
        if genre not in GENRES_BLOCS:
            raise Erreur(f"blocs[{i}].genre : genre inconnu")
        bloc = {"id": _texte_sans_html_ni_chemin(b.get("id") or f"bloc-{i+1}",
                                                 "bloc.id", 60),
                "genre": genre, "visible": True, "largeur": "pleine",
                "alignement": "gauche"}
        if bloc["id"] == "signature-cachet":
            raise Erreur("bloc.id « signature-cachet » réservé")
        if bloc["id"] in ids:
            raise Erreur(f"bloc.id en double : « {bloc['id']} »")
        ids.add(bloc["id"])
        if "titre" in b:
            bloc["titre"] = _texte_sans_html_ni_chemin(b["titre"], "bloc.titre",
                                                       200)
        if "visible" in b:
            if not isinstance(b["visible"], bool):
                raise Erreur("bloc.visible : vrai ou faux attendu")
            bloc["visible"] = b["visible"]
        if "largeur" in b:
            if b["largeur"] not in ("pleine", "demi"):
                raise Erreur("bloc.largeur : pleine ou demi")
            bloc["largeur"] = b["largeur"]
        if "alignement" in b:
            if b["alignement"] not in ("gauche", "centre", "droite"):
                raise Erreur("bloc.alignement : gauche, centre ou droite")
            bloc["alignement"] = b["alignement"]
        if "source" in b:
            if not re.fullmatch(r"[a-z0-9_]{1,60}", str(b["source"])):
                raise Erreur("bloc.source : clé simple attendue")
            bloc["source"] = b["source"]
        if "champs" in b:
            if not isinstance(b["champs"], list) or len(b["champs"]) > 20:
                raise Erreur("bloc.champs : liste attendue")
            bloc["champs"] = [_valider_champ_bloc(c, genre)
                              for c in b["champs"]]
        if "lignes_vierges" in b:
            n = b["lignes_vierges"]
            if isinstance(n, bool) or not isinstance(n, int) or not 0 <= n <= 60:
                raise Erreur("bloc.lignes_vierges : entre 0 et 60")
            bloc["lignes_vierges"] = n
        if "options" in b:
            options = b["options"]
            if not isinstance(options, dict) or len(options) > 10:
                raise Erreur("bloc.options : objet attendu")
            propres = {}
            for cle, valeur in options.items():
                if not re.fullmatch(r"[a-z0-9_]{1,40}", cle):
                    raise Erreur("bloc.options : clé simple attendue")
                if isinstance(valeur, bool):
                    propres[cle] = valeur
                elif isinstance(valeur, (int, float)) and abs(valeur) <= 10000:
                    propres[cle] = valeur
                elif isinstance(valeur, str) and cle == "texte":
                    # Contenu libre d'un bloc ajouté dans l'éditeur :
                    # texte simple, échappé au rendu, jamais du HTML.
                    if "<" in valeur or ">" in valeur:
                        raise Erreur("options.texte : HTML interdit")
                    propres[cle] = _texte_valide(valeur, "options.texte", 2000)
                elif isinstance(valeur, str):
                    propres[cle] = _texte_sans_html_ni_chemin(
                        valeur, f"options.{cle}", 200)
                elif isinstance(valeur, list) and len(valeur) <= 20 and all(
                        isinstance(x, str) and len(x) <= 200 and "<" not in x
                        for x in valeur):
                    propres[cle] = valeur
                else:
                    raise Erreur(f"options.{cle} : valeur refusée")
            bloc["options"] = propres
        blocs.append(bloc)
    return blocs


def valider_modele(brut, type_doc):
    if not isinstance(brut, dict):
        raise Erreur("modèle : objet attendu")
    if set(brut) - {"version", "type", "theme", "blocs", "logo"}:
        raise Erreur("modèle : champ inconnu")
    if brut.get("version", VERSION_MODELE) != VERSION_MODELE:
        raise Erreur("modèle : version non prise en charge")
    if brut.get("type", type_doc) != type_doc:
        raise Erreur("modèle : type différent")
    modele = {"version": VERSION_MODELE, "type": type_doc,
              "blocs": valider_blocs(brut.get("blocs"))}
    if "theme" in brut:
        modele["theme"] = valider_theme(brut["theme"], partiel=True)
    if "logo" in brut:
        # « Seulement ce modèle » : champs partiels du logo.
        modele["logo"] = valider_logo_reglage(
            brut["logo"], partiel=True, avec_fichier=True)
    return modele


# ── logo : signature vérifiée, PNG/JPEG, 2 Mo, 4000 px ──────────────────────
def analyser_logo(octets):
    """Retourne (extension, largeur, hauteur) ou lève Erreur. Pas de SVG,
    pas d'adresse web : seuls les octets comptent."""
    if len(octets) > TAILLE_LOGO_MAX:
        raise Erreur("logo trop grand (2 Mo au plus)")
    if octets.startswith(b"\x89PNG\r\n\x1a\n"):
        if len(octets) < 24 or octets[12:16] != b"IHDR":
            raise Erreur("logo PNG illisible")
        largeur, hauteur = struct.unpack(">II", octets[16:24])
        ext = "png"
    elif octets.startswith(b"\xff\xd8"):
        largeur = hauteur = None
        i = 2
        while i + 9 < len(octets):
            if octets[i] != 0xFF:
                break
            marqueur = octets[i + 1]
            if marqueur in (0xC0, 0xC1, 0xC2):
                hauteur, largeur = struct.unpack(">HH", octets[i + 5:i + 9])
                break
            longueur = struct.unpack(">H", octets[i + 2:i + 4])[0]
            if longueur < 2:
                break
            i += 2 + longueur
        if not largeur:
            raise Erreur("logo JPEG illisible")
        ext = "jpg"
    else:
        raise Erreur("logo refusé : PNG ou JPEG seulement (pas de SVG)")
    if largeur > DIMENSION_LOGO_MAX or hauteur > DIMENSION_LOGO_MAX \
            or largeur < 1 or hauteur < 1:
        raise Erreur("logo trop grand (4000 px au plus)")
    return ext, largeur, hauteur


def _copier_logo(chemin_source):
    """Vérifie et copie un logo dans les données (nom par empreinte,
    jamais d'écrasement). Ne touche à aucun réglage : l'appelant
    décide si le logo devient global tout de suite (Paramètres) ou
    seulement à la validation de l'éditeur (candidat)."""
    if ".." in re.split(r"[\\/]", str(chemin_source)):
        raise Erreur("chemin refusé (..)")
    if re.match(r"^[a-z]+://", str(chemin_source), re.IGNORECASE):
        raise Erreur("logo refusé : pas d'adresse web")
    try:
        with open(chemin_source, "rb") as f:
            octets = f.read(TAILLE_LOGO_MAX + 1)
    except OSError:
        raise Erreur("logo introuvable ou illisible")
    ext, largeur, hauteur = analyser_logo(octets)
    assurer_dossiers()
    nom = "logo-" + hashlib.sha256(octets).hexdigest()[:16] + "." + ext
    cible = os.path.join(dossier_documents(), "logos", nom)
    if not os.path.exists(cible):
        _ecrire_atomique(cible, octets)
    return {"logo": nom, "largeur": largeur, "hauteur": hauteur}


def enregistrer_logo(chemin_source):
    resultat = _copier_logo(chemin_source)
    reglages, _ = lire_reglages()
    reglages["societe"]["logo"] = resultat["logo"]
    ecrire_reglages(reglages)
    return resultat


def lire_logo(reglages, fichier=None):
    """(octets, extension) du logo réglé (ou du fichier demandé, lot
    18-1 B : logo « seulement ce modèle »), ou (None, None). Un logo
    abîmé ou absent retombe sur le placeholder, sans casser le
    document."""
    nom = fichier if fichier is not None else \
        (reglages.get("societe") or {}).get("logo") or ""
    if not nom or nom != os.path.basename(nom):
        return None, None
    chemin = os.path.join(dossier_documents(), "logos", nom)
    try:
        with open(chemin, "rb") as f:
            octets = f.read(TAILLE_LOGO_MAX + 1)
        ext, _, _ = analyser_logo(octets)
        return octets, ext
    except (OSError, Erreur):
        return None, None


# ── signature et cachet (lot 18-2 F) ─────────────────────────────────────────
# Une signature et un cachet au plus, dans data/documents/signature-cachet/
# (jamais dans le dépôt, un export de thème/modèles, un journal ou un
# message à une IA : rien ici ne les journalise ni ne les renvoie à SAM —
# les commandes signature-cachet-* sont interdites au code de SAM par
# bridge_securite, et signer un document exige sa carte d'accord).
# L'import (photo/scan PNG ou JPEG) est recadré et réécrit en PNG par la
# toile du volet, comme la réécriture des photos du Tableur : photo
# redressée (orientation de l'appareil), fond blanc rendu transparent,
# données cachées (lieu, appareil) perdues. Ici, le contenu est revérifié
# et le PNG est réécrit propre : seuls IHDR, IDAT et IEND subsistent.
def dossier_signature_cachet():
    return os.path.join(dossier_documents(), "signature-cachet")


def _chemin_signature_cachet(genre):
    if genre not in ("signature", "cachet"):
        raise Erreur("signature ou cachet attendu")
    return os.path.join(dossier_signature_cachet(), genre + ".png")


def _libelle_signature(genre):
    return "la signature" if genre == "signature" else "le cachet"


def _morceau_png(genre_morceau, donnees):
    return (struct.pack(">I", len(donnees)) + genre_morceau + donnees
            + struct.pack(">I", binascii.crc32(genre_morceau + donnees)
                          & 0xFFFFFFFF))


def analyser_png_propre(octets, genre="signature"):
    """Vrai PNG, taille et dimensions limitées, réécrit propre.

    Rend (largeur, hauteur, octets_propres). Tout le reste est refusé
    avec un message clair : faux PNG (texte renommé), fichier abîmé
    (CRC, données illisibles), trop grand, image vide ou entièrement
    transparente. Les morceaux annexes (texte, lieu, appareil, heure…)
    sont jetés : le PNG gardé ne contient que l'image."""
    libelle = _libelle_signature(genre)
    if len(octets) > TAILLE_SIGNATURE_MAX:
        raise Erreur(f"{libelle} : image trop grande (2 Mo au plus)")
    if octets.startswith(b"\xff\xd8"):
        raise Erreur(f"{libelle} : photo JPEG à importer depuis la page "
                     "« Signature et cachet » (elle y est réécrite en PNG "
                     "propre, sans ses données cachées)")
    if not octets.startswith(b"\x89PNG\r\n\x1a\n"):
        raise Erreur(f"{libelle} refusé : PNG ou JPEG seulement, et le "
                     "contenu doit être une vraie image")
    morceaux, position = [], 8
    while position + 8 <= len(octets):
        longueur = struct.unpack(">I", octets[position:position + 4])[0]
        genre_morceau = octets[position + 4:position + 8]
        fin = position + 8 + longueur
        if fin + 4 > len(octets):
            raise Erreur(f"{libelle} : image abîmée (fichier incomplet)")
        donnees = octets[position + 8:fin]
        crc = struct.unpack(">I", octets[fin:fin + 4])[0]
        if binascii.crc32(genre_morceau + donnees) & 0xFFFFFFFF != crc:
            raise Erreur(f"{libelle} : image abîmée (contrôle en échec)")
        morceaux.append((genre_morceau, donnees))
        position = fin + 4
        if genre_morceau == b"IEND":
            break
    genres = [g for g, _ in morceaux]
    if not morceaux or genres[0] != b"IHDR" or genres[-1] != b"IEND" \
            or b"IDAT" not in genres:
        raise Erreur(f"{libelle} : image abîmée (PNG incomplet)")
    entete = morceaux[0][1]
    if len(entete) != 13:
        raise Erreur(f"{libelle} : image abîmée (en-tête illisible)")
    largeur, hauteur = struct.unpack(">II", entete[:8])
    profondeur, type_couleur, compression, filtre, entrelace = entete[8:13]
    octets_pixel = {2: 3, 6: 4}.get(type_couleur)
    if profondeur != 8 or octets_pixel is None or compression or filtre \
            or entrelace:
        raise Erreur(f"{libelle} : format d'image non pris en charge, "
                     "réimporte-la depuis la page « Signature et cachet »")
    if not (4 <= largeur <= DIMENSION_SIGNATURE_MAX
            and 4 <= hauteur <= DIMENSION_SIGNATURE_MAX
            and largeur * hauteur <= PIXELS_SIGNATURE_MAX):
        raise Erreur(f"{libelle} : image trop grande "
                     f"({DIMENSION_SIGNATURE_MAX} px au plus)")
    attendu = hauteur * (1 + largeur * octets_pixel)
    decompresseur = zlib.decompressobj()
    try:
        brut = decompresseur.decompress(
            b"".join(d for g, d in morceaux if g == b"IDAT"), attendu + 1)
    except zlib.error:
        raise Erreur(f"{libelle} : image abîmée (données illisibles)")
    if len(brut) != attendu or not decompresseur.eof \
            or decompresseur.unused_data:
        raise Erreur(f"{libelle} : image abîmée (données incomplètes)")
    pas = 1 + largeur * octets_pixel
    visible = False
    for rang in range(hauteur):
        ligne = brut[rang * pas:(rang + 1) * pas]
        if ligne[0] > 4:
            raise Erreur(f"{libelle} : image abîmée (lignes illisibles)")
        if type_couleur == 6 and max(ligne[4::4], default=0) > 10:
            visible = True
        elif type_couleur == 2 and min(ligne[1:], default=255) < 245:
            visible = True
    if not visible:
        raise Erreur(f"{libelle} : image vide (rien de visible dedans)")
    propre = (b"\x89PNG\r\n\x1a\n" + _morceau_png(b"IHDR", entete)
              + _morceau_png(b"IDAT", zlib.compress(brut, 6))
              + _morceau_png(b"IEND", b""))
    if len(propre) > TAILLE_SIGNATURE_MAX:
        raise Erreur(f"{libelle} : image trop grande (2 Mo au plus)")
    return largeur, hauteur, propre


def _reglages_signature_cachet():
    chemin = os.path.join(dossier_signature_cachet(), "reglages.json")
    try:
        with open(chemin, encoding="utf-8") as f:
            brut = json.load(f)
    except Exception:
        return {}
    return brut if isinstance(brut, dict) else {}


def _ecrire_reglages_signature_cachet(reglages):
    assurer_dossiers()
    _ecrire_json_atomique(
        os.path.join(dossier_signature_cachet(), "reglages.json"),
        {"version": 1, **{g: reglages[g] for g in ("signature", "cachet")
                          if isinstance(reglages.get(g), dict)}})


def _largeur_mm_signature(genre, valeur=None):
    if valeur is None:
        valeur = (_reglages_signature_cachet().get(genre) or {}).get(
            "largeur_mm")
    try:
        largeur = float(str(valeur).replace(",", "."))
    except (TypeError, ValueError):
        largeur = LARGEUR_SIGNATURE_DEFAUT[genre]
    basse, haute = LARGEUR_SIGNATURE_MM
    return max(basse, min(haute, largeur))


# Petit cache de lecture (aperçu pendant la saisie) : chemin + date + taille.
_cache_signature = {}


def _lire_image_signature(genre):
    """(octets, largeur_px, hauteur_px) ou None si absent/abîmé.

    Ne lève jamais : un fichier supprimé ou abîmé à la main donne un
    document sans signature, avec un message (voir creer_document)."""
    chemin = _chemin_signature_cachet(genre)
    try:
        etat = os.stat(chemin)
    except OSError:
        return None
    cle = (chemin, etat.st_mtime_ns, etat.st_size)
    if cle in _cache_signature:
        return _cache_signature[cle]
    try:
        with open(chemin, "rb") as f:
            octets = f.read(TAILLE_SIGNATURE_MAX + 1)
        largeur, hauteur, propre = analyser_png_propre(octets, genre)
        resultat = (propre, largeur, hauteur)
    except (OSError, Erreur):
        resultat = None
    _cache_signature.clear()
    _cache_signature[cle] = resultat
    return resultat


def signature_cachet_lire():
    """État pour la page Signature et cachet (et l'insertion Tableur).

    L'image revient en data: pour l'affichage dans l'appli seulement."""
    _reserve_appli()
    assurer_dossiers()
    sortie = {}
    for genre in ("signature", "cachet"):
        image = _lire_image_signature(genre)
        present = os.path.exists(_chemin_signature_cachet(genre))
        sortie[genre] = {
            "present": bool(image),
            "abime": present and not image,
            "largeur_mm": _largeur_mm_signature(genre),
            "largeur_px": image[1] if image else 0,
            "hauteur_px": image[2] if image else 0,
            "image": ("data:image/png;base64,"
                      + base64.b64encode(image[0]).decode()) if image else "",
        }
    sortie["largeur_min_mm"], sortie["largeur_max_mm"] = \
        LARGEUR_SIGNATURE_MM
    return sortie


def signature_cachet_enregistrer(brut):
    """Enregistre (ou remplace, avec confirmation) la signature ou le
    cachet. L'image arrive en PNG propre de la toile du volet ; elle est
    revérifiée et réécrite ici, écriture atomique dans les données."""
    _reserve_appli()
    brut = brut or {}
    genre = brut.get("genre")
    chemin = _chemin_signature_cachet(genre)
    if os.path.exists(chemin) and not brut.get("confirme_remplacer"):
        raise Erreur(f"{_libelle_signature(genre)} existe déjà : "
                     "confirme le remplacement")
    image = brut.get("image") or ""
    if isinstance(image, str) and image.startswith("data:"):
        entete, _, image = image.partition(",")
        if entete.lower() not in ("data:image/png;base64",
                                  "data:image/jpeg;base64"):
            raise Erreur(f"{_libelle_signature(genre)} refusé : "
                         "PNG ou JPEG seulement")
    try:
        octets = base64.b64decode(image, validate=True)
    except Exception:
        raise Erreur(f"{_libelle_signature(genre)} : image illisible")
    _, _, propre = analyser_png_propre(octets, genre)
    assurer_dossiers()
    _ecrire_atomique(chemin, propre)
    reglages = _reglages_signature_cachet()
    reglages[genre] = {"largeur_mm": _largeur_mm_signature(
        genre, brut.get("largeur_mm"))}
    _ecrire_reglages_signature_cachet(reglages)
    return signature_cachet_lire()


def signature_cachet_supprimer(brut):
    _reserve_appli()
    brut = brut or {}
    genre = brut.get("genre")
    chemin = _chemin_signature_cachet(genre)
    if not brut.get("confirme"):
        raise Erreur(f"suppression de {_libelle_signature(genre)} : "
                     "accord demandé")
    try:
        os.unlink(chemin)
    except OSError:
        raise Erreur(f"{_libelle_signature(genre)} : déjà absent")
    reglages = _reglages_signature_cachet()
    reglages.pop(genre, None)
    _ecrire_reglages_signature_cachet(reglages)
    return signature_cachet_lire()


def signature_cachet_largeur(brut):
    _reserve_appli()
    brut = brut or {}
    genre = brut.get("genre")
    _chemin_signature_cachet(genre)
    if not _lire_image_signature(genre):
        raise Erreur(f"{_libelle_signature(genre)} : aucune image "
                     "enregistrée")
    reglages = _reglages_signature_cachet()
    reglages[genre] = {"largeur_mm": _largeur_mm_signature(
        genre, brut.get("largeur_mm"))}
    _ecrire_reglages_signature_cachet(reglages)
    return signature_cachet_lire()


def _preuve_appli():
    """Vrai si l'appel vient de l'écran de MarexGen : l'app Go passe une clé
    tirée au démarrage, dont seule l'empreinte est sur le disque. Le code de
    SAM ne reçoit jamais cette clé."""
    cle = os.environ.get("MAREXGEN_CLE_APPLI") or ""
    try:
        with open(os.path.join(dossier_signature_cachet(), "appli.sha256"),
                  encoding="ascii") as f:
            attendue = f.read(64)
    except (OSError, UnicodeError):
        return False
    return bool(cle) and hmac.compare_digest(
        hashlib.sha256(cle.encode()).hexdigest(), attendue)


def _accord_sam(nom="accord"):
    """Accord donné sur la carte (écrit par le pont) : il sert une seule
    fois, pour un seul document, dans les dix minutes."""
    chemin = os.path.join(dossier_signature_cachet(), nom)
    try:
        age = time.time() - os.stat(chemin).st_mtime
        os.unlink(chemin)
    except OSError:
        return False
    return -5 <= age <= 600


def _reserve_appli(quoi="la page « Signature et cachet »"):
    if not _preuve_appli():
        raise Erreur(f"réservé à {quoi} de MarexGen")


def _images_demandees(signature, cachet, apercu=False):
    """Images à poser, et avertissements si une demandée manque.

    Demandée mais absente, abîmée ou supprimée : le document se génère
    sans elle, et le dit — jamais d'échec, jamais de pose en silence."""
    images, avertissements = {}, []
    # L'aperçu rend les images dans sa réponse : jamais pour SAM.
    if (signature or cachet) and not _preuve_appli() \
            and (apercu or not _accord_sam()):
        return {}, ["Signature ou cachet non posé : l'accord de "
                    "l'utilisateur manque pour ce document."]
    for genre, demande in (("signature", signature), ("cachet", cachet)):
        if not demande:
            continue
        image = _lire_image_signature(genre)
        if not image:
            avertissements.append(
                ("Signature demandée mais introuvable ou abîmée"
                   if genre == "signature"
                   else "Cachet demandé mais introuvable ou abîmé")
                + f" : document généré sans {_libelle_signature(genre)}. "
                "Vérifie la page « Signature et cachet ».")
            continue
        octets, largeur_px, hauteur_px = image
        images[genre] = {
            "octets": octets, "largeur_px": largeur_px,
            "hauteur_px": hauteur_px,
            "largeur_mm": _largeur_mm_signature(genre),
        }
    return images, avertissements


def _placement_signature_cachet(images, largeur_zone_mm, haut_texte_mm,
                                a_droite=False):
    """Poses (x, y, largeur, hauteur en mm, relatifs à la zone).

    Signature devant, cachet derrière : le cachet peut toucher la
    signature (léger recouvrement) sans la cacher ni cacher un texte —
    les images sont sous les lignes de texte, fond transparent.
    Hauteur bornée pour garder le document sur une page quand il y
    tenait ; la largeur réglée est gardée tant que la hauteur le permet."""
    poses = {}
    for genre, hauteur_max in (("signature", 22.0), ("cachet", 30.0)):
        image = images.get(genre)
        if not image:
            continue
        largeur = float(image["largeur_mm"])
        hauteur = largeur * image["hauteur_px"] / image["largeur_px"]
        if hauteur > hauteur_max:
            largeur *= hauteur_max / hauteur
            hauteur = hauteur_max
        poses[genre] = {"genre": genre, "largeur_mm": round(largeur, 2),
                        "hauteur_mm": round(hauteur, 2)}
    if not poses:
        return [], haut_texte_mm
    recouvrement = 8.0
    if len(poses) == 2:
        groupe = (poses["signature"]["largeur_mm"]
                  + poses["cachet"]["largeur_mm"] - recouvrement)
        x = largeur_zone_mm - groupe if a_droite else 1.0
        x = max(0.0, min(x, max(0.0, largeur_zone_mm - groupe)))
        poses["signature"]["x_mm"] = round(x, 2)
        poses["cachet"]["x_mm"] = round(
            min(x + poses["signature"]["largeur_mm"] - recouvrement,
                max(0.0, largeur_zone_mm
                    - poses["cachet"]["largeur_mm"])), 2)
    else:
        pose = next(iter(poses.values()))
        pose["x_mm"] = round(
            max(0.0, largeur_zone_mm - pose["largeur_mm"])
            if a_droite else 1.0, 2)
    bas = haut_texte_mm
    for genre, decalage in (("cachet", 1.0), ("signature", 2.0)):
        if genre in poses:
            poses[genre]["y_mm"] = round(haut_texte_mm + decalage, 2)
            bas = max(bas, poses[genre]["y_mm"]
                      + poses[genre]["hauteur_mm"])
    ordre = [poses[g] for g in ("cachet", "signature") if g in poses]
    return ordre, bas


# ── réglages et modèles stockés dans les données ────────────────────────────
def chemin_reglages():
    return os.path.join(dossier_documents(), "modeles", "theme.json")


def lire_reglages():
    """(réglages, avertissements). Fichier abîmé : réglages neutres
    d'origine, et l'appli le dit (avertissement)."""
    chemin = chemin_reglages()
    if not os.path.exists(chemin):
        return reglages_defaut(), []
    try:
        with open(chemin, encoding="utf-8") as f:
            return valider_reglages(json.load(f)), []
    except Exception:
        return reglages_defaut(), [
            "Le fichier de thème est abîmé : les réglages d'origine sont "
            "utilisés."]


def _mettre_de_cote(chemin):
    """Un fichier abîmé est gardé à côté, jamais écrasé ni effacé."""
    if os.path.exists(chemin):
        horodatage = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        os.replace(chemin, f"{chemin}.abime-{horodatage}")


def ecrire_reglages(reglages):
    assurer_dossiers()
    propres = valider_reglages(reglages)
    if lire_reglages()[1]:
        _mettre_de_cote(chemin_reglages())
    _ecrire_json_atomique(chemin_reglages(), propres)


# ── lot 18-1 B : modèles nommés, candidat de l'éditeur, brouillon ───────────
# Stockage (dans les données, jamais dans le dépôt) :
#   modeles/modeles.json        registre : par type, modèles nommés
#                               (10 au plus) et celui qui est utilisé
#   modeles/<type>.json         ancien format, toujours lu s'il n'y a
#                               pas de registre, et réécrit en miroir du
#                               modèle utilisé à chaque validation
#   modeles/theme.json          réglages globaux (thème, logo, société…)
#   modeles/brouillon-editeur.json  candidat non validé de l'éditeur
# Un « candidat » est l'état complet de l'éditeur : thème et logo
# globaux + les 5 types. Rien n'est appliqué avant modeles-valider.
# Portée : theme/logo d'un modèle nommé = « seulement ce modèle »
# (champs partiels) ; absent = le global s'applique, et un champ égal
# au global est élagué pour que le modèle suive les futurs globaux.
# Toutes les commandes modeles-* sont réservées à l'appli
# (_reserve_appli, même preuve que signature-cachet) et interdites au
# code de SAM par bridge_securite, Godmode compris.

def _chemin_registre_modeles():
    return os.path.join(dossier_documents(), "modeles", "modeles.json")


def _chemin_brouillon_editeur():
    return os.path.join(dossier_documents(), "modeles",
                        "brouillon-editeur.json")


def _chemin_modele_ancien(type_doc):
    return os.path.join(dossier_documents(), "modeles", type_doc + ".json")


def _modele_original(type_doc):
    return {"id": "principal", "nom": "Modèle principal",
            "blocs": copy.deepcopy(TYPES[type_doc]["blocs"])}


def _valider_modele_nomme(brut, type_doc):
    if not isinstance(brut, dict):
        raise Erreur(f"modèle {type_doc} : objet attendu")
    inconnues = set(brut) - {"id", "nom", "blocs", "theme", "logo"}
    if inconnues:
        raise Erreur(f"modèle {type_doc} : champ inconnu "
                     f"« {sorted(inconnues)[0]} »")
    id_ = brut.get("id") or "principal"
    if not isinstance(id_, str) or not re.fullmatch(
            r"[a-z0-9][a-z0-9-]{0,39}", id_):
        raise Erreur(f"modèle {type_doc}.id : lettres minuscules, "
                     "chiffres et tirets (40 au plus)")
    nom = _texte_sans_html_ni_chemin(
        brut.get("nom") or "Modèle principal", f"modèle {type_doc}.nom", 60)
    if not nom:
        raise Erreur(f"modèle {type_doc}.nom : nom manquant")
    # Pas de règle de position ici : un ancien modèle (en-tête ou
    # pied déplacé avant ce lot) doit toujours s'ouvrir ; l'écran
    # empêche de les déplacer, l'aperçu signale le cas.
    modele = {"id": id_, "nom": nom,
              "blocs": valider_blocs(brut.get("blocs"))}
    if brut.get("theme"):
        modele["theme"] = valider_theme(brut["theme"], partiel=True)
    if brut.get("logo"):
        modele["logo"] = valider_logo_reglage(
            brut["logo"], partiel=True, avec_fichier=True)
    return modele


def _valider_entree_type(brut, type_doc):
    """{utilise, modeles:[…]} d'un type : 1 à 10 modèles nommés, ids
    et noms uniques, un seul utilisé."""
    if not isinstance(brut, dict):
        raise Erreur(f"modeles.{type_doc} : objet attendu")
    inconnues = set(brut) - {"utilise", "modeles"}
    if inconnues:
        raise Erreur(f"modeles.{type_doc} : champ inconnu "
                     f"« {sorted(inconnues)[0]} »")
    bruts = brut.get("modeles")
    if not isinstance(bruts, list) or not 1 <= len(bruts) \
            <= MODELES_PAR_TYPE_MAX:
        raise Erreur(f"modeles.{type_doc} : de 1 à "
                     f"{MODELES_PAR_TYPE_MAX} modèles attendus")
    modeles = [_valider_modele_nomme(m, type_doc) for m in bruts]
    ids = [m["id"] for m in modeles]
    if len(set(ids)) != len(ids):
        raise Erreur(f"modeles.{type_doc} : id de modèle en double")
    noms = [m["nom"].casefold() for m in modeles]
    if len(set(noms)) != len(noms):
        raise Erreur(f"modeles.{type_doc} : deux modèles portent le "
                     "même nom")
    utilise = brut.get("utilise") or ids[0]
    if utilise not in ids:
        raise Erreur(f"modeles.{type_doc}.utilise : modèle inconnu")
    return {"utilise": utilise, "modeles": modeles}


def _valider_types_modeles(brut, complet=False):
    if not isinstance(brut, dict):
        raise Erreur("candidat.types : objet attendu")
    inconnus = set(brut) - set(TYPES)
    if inconnus:
        raise Erreur(f"candidat.types : type inconnu "
                     f"« {sorted(inconnus)[0]} »")
    if complet and set(brut) != set(TYPES):
        manquants = [t for t in TYPES if t not in brut]
        raise Erreur("candidat.types : types manquants "
                     + ", ".join(manquants))
    if not brut:
        raise Erreur("candidat.types : aucun type")
    return {t: _valider_entree_type(brut[t], t) for t in TYPES if t in brut}


def _lire_registre_modeles():
    """(types ou None, avertissements, abîmé). Lecture seule : un
    registre abîmé n'est mis de côté qu'à la prochaine écriture
    validée, jamais pendant une lecture ou une création."""
    chemin = _chemin_registre_modeles()
    if not os.path.exists(chemin):
        return None, [], False
    try:
        with open(chemin, encoding="utf-8") as f:
            brut = json.load(f)
        if not isinstance(brut, dict) or set(brut) - {"version", "types"} \
                or brut.get("version", VERSION_MODELE) != VERSION_MODELE:
            raise Erreur("registre : structure inconnue")
        return _valider_types_modeles(brut.get("types")), [], False
    except Exception:
        return None, ["Le fichier des modèles est abîmé : les modèles "
                      "d'origine sont utilisés. Il sera mis de côté à "
                      "la prochaine validation."], True


def _lire_modele_ancien(type_doc):
    """Ancien modeles/<type>.json : (modèle validé ou None,
    avertissements, abîmé)."""
    chemin = _chemin_modele_ancien(type_doc)
    if not os.path.exists(chemin):
        return None, [], False
    try:
        with open(chemin, encoding="utf-8") as f:
            return valider_modele(json.load(f), type_doc), [], False
    except Exception:
        return None, [f"Le modèle « {TYPES[type_doc]['nom']} » est "
                      "abîmé : le modèle d'origine est utilisé."], True


def _entree_appliquee(type_doc, registre):
    """Entrée {utilise, modeles} appliquée d'un type : registre, sinon
    ancien fichier (devenu le modèle principal), sinon l'original."""
    if registre and type_doc in registre:
        return copy.deepcopy(registre[type_doc]), []
    ancien, avertissements, _abime = _lire_modele_ancien(type_doc)
    if ancien is not None:
        modele = {"id": "principal", "nom": "Modèle principal",
                  "blocs": ancien["blocs"]}
        if ancien.get("theme"):
            modele["theme"] = ancien["theme"]
        if ancien.get("logo"):
            modele["logo"] = ancien["logo"]
        return {"utilise": "principal", "modeles": [modele]}, avertissements
    return {"utilise": "principal",
            "modeles": [_modele_original(type_doc)]}, avertissements


def _elaguer_surcharges(candidat):
    """Retire des modèles les champs theme/logo égaux au global :
    ils suivront les prochains changements globaux."""
    for entree in candidat["types"].values():
        for modele in entree["modeles"]:
            for cle, global_ in (("theme", candidat["theme"]),
                                 ("logo", candidat["logo"])):
                if modele.get(cle):
                    reste = {k: v for k, v in modele[cle].items()
                             if global_.get(k) != v}
                    if reste:
                        modele[cle] = reste
                    else:
                        modele.pop(cle, None)
    return candidat


def _etat_applique():
    """(candidat appliqué complet, reglages, avertissements)."""
    reglages, avertissements = lire_reglages()
    registre, avert_registre, _abime = _lire_registre_modeles()
    avertissements += avert_registre
    types = {}
    for type_doc in TYPES:
        types[type_doc], avert = _entree_appliquee(type_doc, registre)
        avertissements += avert
    candidat = {
        "version": VERSION_MODELE,
        "theme": dict(reglages["theme"]),
        "logo": {"fichier": reglages["societe"]["logo"],
                 "taille_mm": reglages["logo"]["taille_mm"],
                 "position": reglages["logo"]["position"]},
        "types": types,
    }
    return _elaguer_surcharges(candidat), reglages, avertissements


def _modele_choisi(candidat, type_doc, id_=None):
    if type_doc not in TYPES:
        raise Erreur(f"type inconnu : {type_doc}")
    entree = candidat["types"].get(type_doc)
    if entree is None:
        raise Erreur(f"candidat.types : type « {type_doc} » manquant")
    voulu = id_ or entree["utilise"]
    for modele in entree["modeles"]:
        if modele["id"] == voulu:
            return modele
    raise Erreur(f"modèle inconnu pour {type_doc} : « {voulu} »")


def _modele_effectif(type_doc, modele, reglages, theme_global,
                     logo_global):
    """Modèle prêt pour le moteur : thème et logo effectifs (global
    + surcharge « seulement ce modèle »)."""
    theme = dict(theme_global)
    theme.update(modele.get("theme") or {})
    logo = dict(logo_global)
    logo.update(modele.get("logo") or {})
    return {"version": VERSION_MODELE, "type": type_doc,
            "id": modele["id"], "nom": modele["nom"],
            "theme": theme, "logo": logo,
            "societe": reglages["societe"], "service": reglages["service"],
            "responsable": reglages["responsable"],
            "blocs": copy.deepcopy(modele["blocs"])}


def lire_modele(type_doc, reglages):
    """Modèle effectif utilisé pour ce type (formulaire, SAM,
    création, vierge, nouvelle version : toujours celui-ci).
    Registre des modèles nommés, sinon ancien modeles/<type>.json,
    sinon l'original. Abîmé : original + avertissement."""
    candidat, _reglages, avertissements = _etat_applique()
    # Les avertissements des autres types ne concernent pas celui-ci,
    # sauf le registre commun et le thème.
    avertissements = [a for a in avertissements
                      if "modèles est abîmé" in a or "thème est abîmé" in a
                      or f"« {TYPES[type_doc]['nom']} »" in a]
    modele = _modele_choisi(candidat, type_doc)
    # Thème/logo globaux relus depuis les réglages fournis (l'appelant
    # vient de les lire), surcharges du modèle par-dessus.
    theme_global = dict(reglages["theme"])
    logo_global = {"fichier": reglages["societe"]["logo"],
                   "taille_mm": reglages["logo"]["taille_mm"],
                   "position": reglages["logo"]["position"]}
    return _modele_effectif(type_doc, modele, reglages, theme_global,
                            logo_global), avertissements


def _candidat_valide(brut, complet=False):
    """Valide un candidat champ par champ et le normalise. Formes
    acceptées : candidat complet/partiel {theme?, logo?, types:{…}}
    ou léger {type, modele:{…}, theme?, logo?} (aperçu/essai).
    Theme/logo absents ou partiels : complétés par le global appliqué."""
    if not isinstance(brut, dict):
        raise Erreur("candidat : objet attendu")
    if isinstance(brut.get("candidat"), dict) and "types" not in brut \
            and "modele" not in brut:
        brut = brut["candidat"]
    inconnues = set(brut) - {"version", "theme", "logo", "types",
                             "type", "modele"}
    if inconnues:
        raise Erreur(f"candidat : champ inconnu "
                     f"« {sorted(inconnues)[0]} »")
    if brut.get("version", VERSION_MODELE) != VERSION_MODELE:
        raise Erreur("candidat : version non prise en charge")
    applique, _reglages, _avert = _etat_applique()
    theme = dict(applique["theme"])
    if brut.get("theme") is not None:
        theme.update(valider_theme(brut["theme"], partiel=True))
    logo = dict(applique["logo"])
    if brut.get("logo") is not None:
        logo.update(valider_logo_reglage(
            brut["logo"], partiel=True, avec_fichier=True))
    if "modele" in brut:
        type_doc = brut.get("type")
        if type_doc not in TYPES:
            raise Erreur("candidat.type : type inconnu")
        modele = _valider_modele_nomme(brut["modele"], type_doc)
        types = {type_doc: {"utilise": modele["id"], "modeles": [modele]}}
    else:
        types = _valider_types_modeles(brut.get("types"), complet=complet)
    candidat = {"version": VERSION_MODELE, "theme": theme, "logo": logo,
                "types": types}
    return _elaguer_surcharges(candidat)


def _contraste(couleur_a, couleur_b):
    def luminance(couleur):
        canaux = [int(couleur[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        canaux = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
                  for c in canaux]
        return 0.2126 * canaux[0] + 0.7152 * canaux[1] + 0.0722 * canaux[2]
    la, lb = luminance(couleur_a), luminance(couleur_b)
    haut, bas = max(la, lb), min(la, lb)
    return (haut + 0.05) / (bas + 0.05)


def _avertissements_theme(theme):
    """Couleur illisible : signalée, jamais bloquée."""
    avertissements = []
    if _contraste(theme["couleur_texte"], "#ffffff") < 4.5:
        avertissements.append(
            "Couleur du texte peu lisible sur fond blanc (signalée, "
            "pas bloquée).")
    if _contraste(theme["couleur_texte"], theme["fond_encadre"]) < 4.5:
        avertissements.append(
            "Couleur du texte peu lisible sur le fond des encadrés "
            "(signalée, pas bloquée).")
    if _contraste(theme["couleur_principale"], "#ffffff") < 3:
        avertissements.append(
            "Couleur principale peu lisible sur fond blanc (signalée, "
            "pas bloquée).")
    return avertissements


def _avertissements_modele(type_doc, modele, theme_effectif):
    avertissements = _avertissements_theme(theme_effectif)
    genres = [b["genre"] for b in modele["blocs"]]
    if "entete" in genres and genres.index("entete") != 0:
        avertissements.append(
            "L'en-tête n'est pas en haut de la page (ancien modèle).")
    if "pied" in genres and genres.index("pied") != len(genres) - 1:
        avertissements.append(
            "Le pied de page n'est pas en bas de la page (ancien "
            "modèle).")
    if type_doc == "devis":
        totaux = [b for b in modele["blocs"] if b["genre"] == "totaux"]
        if not totaux or not any(b.get("visible", True) for b in totaux):
            avertissements.append(
                "Attention : les totaux du devis sont cachés, le client "
                "ne verra pas le montant à payer.")
    return avertissements


def _avertissements_candidat(candidat):
    avertissements = _avertissements_theme(candidat["theme"])
    if "devis" in candidat["types"]:
        modele = _modele_choisi(candidat, "devis")
        theme = dict(candidat["theme"])
        theme.update(modele.get("theme") or {})
        for avert in _avertissements_modele("devis", modele, theme):
            if avert not in avertissements:
                avertissements.append(avert)
    return avertissements


def _reglages_candidat(candidat, base):
    """Réglages globaux du candidat par-dessus une base (société,
    service, responsable, préfixe préservés)."""
    reglages = copy.deepcopy(base)
    reglages["theme"] = dict(candidat["theme"])
    reglages["logo"] = {"taille_mm": candidat["logo"]["taille_mm"],
                        "position": candidat["logo"]["position"]}
    reglages["societe"]["logo"] = candidat["logo"]["fichier"]
    return valider_reglages(reglages)


def _ecrire_etat_applique(candidat, reglages_base=None):
    """Applique un candidat complet : miroirs anciens formats,
    registre, réglages globaux — chaque fichier en écriture atomique,
    sous verrou. Un fichier abîmé rencontré est mis de côté (jamais
    écrasé) avant d'être remplacé. Tout est validé avant d'écrire."""
    if set(candidat["types"]) != set(TYPES):
        raise Erreur("candidat.types : types manquants")
    assurer_dossiers()
    with _VerrouFichier(_chemin_registre_modeles()):
        base = reglages_base or lire_reglages()[0]
        reglages = _reglages_candidat(candidat, base)
        origines = {t: _valider_entree_type(
            {"utilise": "principal", "modeles": [_modele_original(t)]}, t)
            for t in TYPES}
        _types, _avert, registre_abime = _lire_registre_modeles()
        if registre_abime:
            _mettre_de_cote(_chemin_registre_modeles())
        for type_doc in TYPES:
            _ancien, _avert, ancien_abime = _lire_modele_ancien(type_doc)
            if ancien_abime:
                _mettre_de_cote(_chemin_modele_ancien(type_doc))
            # Type resté d'origine : rien n'est figé, il suivra les
            # prochaines améliorations du modèle d'origine.
            if candidat["types"][type_doc] == origines[type_doc] \
                    and not os.path.exists(_chemin_modele_ancien(type_doc)):
                continue
            modele = _modele_choisi(candidat, type_doc)
            miroir = {"version": VERSION_MODELE, "type": type_doc,
                      "blocs": modele["blocs"]}
            if modele.get("theme"):
                miroir["theme"] = modele["theme"]
            if modele.get("logo"):
                miroir["logo"] = modele["logo"]
            _ecrire_json_atomique(_chemin_modele_ancien(type_doc), miroir)
        changes = {t: e for t, e in candidat["types"].items()
                   if e != origines[t]
                   or t in (_types or {})
                   or os.path.exists(_chemin_modele_ancien(t))}
        if changes:
            _ecrire_json_atomique(_chemin_registre_modeles(), {
                "version": VERSION_MODELE, "types": changes})
        ecrire_reglages(reglages)


def _lire_brouillon_editeur():
    """(brouillon {candidat, maj_le} ou None, avertissements)."""
    chemin = _chemin_brouillon_editeur()
    if not os.path.exists(chemin):
        return None, []
    try:
        with open(chemin, encoding="utf-8") as f:
            brut = json.load(f)
        if not isinstance(brut, dict) or set(brut) - {
                "version", "maj_le", "candidat"}:
            raise Erreur("brouillon : structure inconnue")
        candidat = _candidat_valide(brut.get("candidat"), complet=True)
        return {"candidat": candidat,
                "maj_le": str(brut.get("maj_le") or "")}, []
    except Exception:
        return None, ["Le brouillon de l'éditeur de modèles est abîmé : "
                      "il n'est pas repris (il sera mis de côté au "
                      "prochain brouillon)."]


def _supprimer_brouillon_editeur():
    try:
        os.unlink(_chemin_brouillon_editeur())
    except OSError:
        pass


def _etat_editeur():
    candidat, _reglages, avertissements = _etat_applique()
    brouillon, avert_brouillon = _lire_brouillon_editeur()
    avertissements = list(dict.fromkeys(
        avertissements + avert_brouillon
        + _avertissements_candidat(candidat)))
    return {
        "candidat": candidat, "applique": candidat,
        "brouillon": brouillon,
        "types": [{"type": t, "nom": i["nom"]} for t, i in TYPES.items()],
        "genres_blocs": list(GENRES_BLOCS),
        "originaux": {t: copy.deepcopy(i["blocs"])
                      for t, i in TYPES.items()},
        "limites": {"modeles_par_type": MODELES_PAR_TYPE_MAX,
                    "logo_taille_mm": list(LOGO_TAILLE_MM),
                    "positions_logo": list(POSITIONS_LOGO),
                    "polices": list(POLICES)},
        "avertissements": avertissements,
    }


def modeles_lire():
    """État de l'éditeur : candidat appliqué, brouillon éventuel à
    reprendre, originaux, limites, avertissements."""
    _reserve_appli("l'éditeur de modèles")
    assurer_dossiers()
    return _etat_editeur()


def _charge_candidat(brut, complet=False):
    """Candidat d'une charge {candidat:{…}} ou candidat direct ;
    sans candidat, l'état appliqué (base des transformations)."""
    brut = brut or {}
    if not isinstance(brut, dict):
        raise Erreur("charge : objet attendu")
    if isinstance(brut.get("candidat"), dict):
        return _candidat_valide(brut["candidat"], complet=complet)
    if "types" in brut or "modele" in brut:
        return _candidat_valide(brut, complet=complet)
    candidat, _reglages, _avert = _etat_applique()
    return candidat


def modeles_apercu(brut):
    """Aperçu HTML rapide du modèle candidat (données d'exemple,
    aucun PDF lancé, jamais de signature ni de cachet). Chaque bloc
    visible porte data-bloc ; les blocs cachés ou vides avec
    l'exemple portent un repère data-cache utilisable par l'écran,
    absent du PDF et du Word."""
    _reserve_appli("l'éditeur de modèles")
    assurer_dossiers()
    brut = brut or {}
    type_doc = brut.get("type")
    if type_doc not in TYPES:
        raise Erreur(f"type inconnu : {type_doc}")
    candidat = _charge_candidat(brut)
    modele_nomme = _modele_choisi(candidat, type_doc, brut.get("id"))
    _applique, reglages, _avert = _etat_applique()
    reglages = _reglages_candidat(candidat, reglages)
    modele = _modele_effectif(type_doc, modele_nomme, reglages,
                              candidat["theme"], candidat["logo"])
    ctx = {"reglages": reglages, "vierge": False, "exemple": True,
           "numero": f"{reglages['devis']['prefixe']}2027-001"
           if type_doc == "devis" else None,
           "titre_doc": TYPES[type_doc]["nom"],
           "signature_cachet": {}}
    prepare = TYPES[type_doc]["preparer"](
        copy.deepcopy(TYPES[type_doc]["exemple"]), ctx)
    html_apercu = generer_html(modele, prepare, ctx, inclure_pied=True,
                               reperes_caches=True)
    rendus = set(re.findall(r'data-bloc="([^"]+)"', html_apercu))
    blocs = [{"id": b["id"], "genre": b["genre"],
              "titre": b.get("titre", ""),
              "visible": bool(b.get("visible", True)),
              "cache": b["id"] not in rendus
              or f'data-bloc="{b["id"]}" data-cache="1"' in html_apercu}
             for b in modele_nomme["blocs"]]
    return {"type": type_doc, "id": modele_nomme["id"],
            "html": html_apercu, "blocs": blocs,
            "avertissements": _avertissements_modele(
                type_doc, modele_nomme, modele["theme"])}


def modeles_essai(brut):
    """Essai Word + PDF du modèle candidat avec les données
    d'exemple : rien n'est validé, aucun numéro réel n'est réservé
    (numéro d'exemple), jamais de signature ni de cachet."""
    _reserve_appli("l'éditeur de modèles")
    assurer_dossiers()
    brut = brut or {}
    type_doc = brut.get("type")
    if type_doc not in TYPES:
        raise Erreur(f"type inconnu : {type_doc}")
    if brut.get("format") not in (None, "word", "pdf"):
        raise Erreur("format : word ou pdf attendu")
    candidat = _charge_candidat(brut)
    modele_nomme = _modele_choisi(candidat, type_doc, brut.get("id"))
    _applique, reglages, _avert = _etat_applique()
    reglages = _reglages_candidat(candidat, reglages)
    modele = _modele_effectif(type_doc, modele_nomme, reglages,
                              candidat["theme"], candidat["logo"])
    # Word et PDF toujours produits (même mise en page vérifiée),
    # quel que soit le bouton d'essai cliqué.
    resultat = creer_document(type_doc, exemple=True, avec_json=False,
                              formats=("word", "pdf"),
                              _modele=modele, _reglages=reglages)
    resultat["essai"] = True
    resultat["format"] = brut.get("format")
    resultat["id"] = modele_nomme["id"]
    for avert in _avertissements_modele(type_doc, modele_nomme,
                                        modele["theme"]):
        if avert not in resultat["avertissements"]:
            resultat["avertissements"].append(avert)
    return resultat


def modeles_brouillon_ecrire(brut):
    """Garde le candidat complet comme brouillon persistant (fermer
    l'appli ne perd rien). L'état appliqué ne bouge pas ; un
    candidat invalide ne modifie rien, brouillon précédent compris."""
    _reserve_appli("l'éditeur de modèles")
    assurer_dossiers()
    candidat = _charge_candidat(brut, complet=True)
    chemin = _chemin_brouillon_editeur()
    with _VerrouFichier(chemin):
        _ancien, avertissements = _lire_brouillon_editeur()
        if avertissements:
            _mettre_de_cote(chemin)
        maj_le = datetime.datetime.now().isoformat(timespec="seconds")
        _ecrire_json_atomique(chemin, {
            "version": VERSION_MODELE, "maj_le": maj_le,
            "candidat": candidat})
    return {"brouillon": {"candidat": candidat, "maj_le": maj_le},
            "avertissements": _avertissements_candidat(candidat)}


def modeles_brouillon_abandonner(brut=None):
    """Abandonne le brouillon (confirmation à l'écran) et rend
    l'état de l'éditeur, brouillon absent."""
    _reserve_appli("l'éditeur de modèles")
    assurer_dossiers()
    _supprimer_brouillon_editeur()
    return _etat_editeur()


def modeles_valider(brut):
    """Valider seulement applique : candidat complet -> état
    appliqué (registre, miroirs, thème/logo globaux), brouillon
    effacé. Invalide : rien n'est modifié."""
    _reserve_appli("l'éditeur de modèles")
    assurer_dossiers()
    candidat = _charge_candidat(brut, complet=True)
    _ecrire_etat_applique(candidat)
    _supprimer_brouillon_editeur()
    return _etat_editeur()


def _transformation(brut, appliquer):
    """Dupliquer/renommer/utiliser/rétablir/supprimer agissent sur
    le candidat fourni (ou l'appliqué) et rendent le nouveau
    candidat : rien n'est appliqué avant modeles-valider, l'écran
    garde le résultat en brouillon."""
    _reserve_appli("l'éditeur de modèles")
    assurer_dossiers()
    brut = brut or {}
    type_doc = brut.get("type")
    if type_doc not in TYPES:
        raise Erreur(f"type inconnu : {type_doc}")
    candidat = _charge_candidat(brut)
    if type_doc not in candidat["types"]:
        raise Erreur(f"candidat.types : type « {type_doc} » manquant")
    appliquer(candidat, type_doc, brut)
    # Revalidation complète du candidat transformé, champ par champ.
    candidat = _candidat_valide(
        candidat, complet=set(candidat["types"]) == set(TYPES))
    return {"candidat": candidat,
            "avertissements": _avertissements_candidat(candidat)}


def modeles_dupliquer(brut):
    def appliquer(candidat, type_doc, brut):
        entree = candidat["types"][type_doc]
        if len(entree["modeles"]) >= MODELES_PAR_TYPE_MAX:
            raise Erreur(f"{MODELES_PAR_TYPE_MAX} modèles au plus par "
                         "type : supprime-en un avant de dupliquer")
        source = _modele_choisi(candidat, type_doc, brut.get("id"))
        copie = copy.deepcopy(source)
        ids = {m["id"] for m in entree["modeles"]}
        base = (source["id"] + "-copie")[:40].rstrip("-")
        id_, n = base, 2
        while id_ in ids:
            suffixe = f"-{n}"
            id_ = base[:40 - len(suffixe)] + suffixe
            n += 1
        copie["id"] = id_
        noms = {m["nom"].casefold() for m in entree["modeles"]}
        nom = brut.get("nom")
        if nom:
            nom = _texte_sans_html_ni_chemin(nom, "nom", 60)
            if not nom or nom.casefold() in noms:
                raise Erreur("nom déjà porté par un modèle de ce type")
        else:
            nom = (source["nom"] + " (copie)")[:60]
            n = 2
            while nom.casefold() in noms:
                suffixe = f" (copie {n})"
                nom = source["nom"][:60 - len(suffixe)] + suffixe
                n += 1
        copie["nom"] = nom
        rang = entree["modeles"].index(source)
        entree["modeles"].insert(rang + 1, copie)
    return _transformation(brut, appliquer)


def modeles_renommer(brut):
    def appliquer(candidat, type_doc, brut):
        modele = _modele_choisi(candidat, type_doc, brut.get("id"))
        nom = _texte_sans_html_ni_chemin(brut.get("nom") or "", "nom", 60)
        if not nom:
            raise Erreur("nom : nom manquant")
        autres = [m for m in candidat["types"][type_doc]["modeles"]
                  if m is not modele]
        if nom.casefold() in {m["nom"].casefold() for m in autres}:
            raise Erreur("nom déjà porté par un modèle de ce type")
        modele["nom"] = nom
    return _transformation(brut, appliquer)


def modeles_utiliser(brut):
    def appliquer(candidat, type_doc, brut):
        modele = _modele_choisi(candidat, type_doc, brut.get("id"))
        candidat["types"][type_doc]["utilise"] = modele["id"]
    return _transformation(brut, appliquer)


def modeles_retablir(brut):
    """Rétablit l'original du modèle choisi (blocs d'origine, plus
    de surcharge theme/logo), nom et id gardés. Confirmation à
    l'écran ; appliqué seulement à la validation."""
    def appliquer(candidat, type_doc, brut):
        modele = _modele_choisi(candidat, type_doc, brut.get("id"))
        modele["blocs"] = copy.deepcopy(TYPES[type_doc]["blocs"])
        modele.pop("theme", None)
        modele.pop("logo", None)
    return _transformation(brut, appliquer)


def modeles_supprimer(brut):
    """Supprime un modèle du candidat. Le modèle utilisé ne se
    supprime pas. Confirmation à l'écran ; appliqué seulement à
    la validation."""
    def appliquer(candidat, type_doc, brut):
        entree = candidat["types"][type_doc]
        modele = _modele_choisi(candidat, type_doc, brut.get("id"))
        if modele["id"] == entree["utilise"]:
            raise Erreur("le modèle utilisé ne se supprime pas : "
                         "utilise d'abord un autre modèle")
        entree["modeles"].remove(modele)
    return _transformation(brut, appliquer)


def modeles_logo_choisir(chemin_source):
    """Logo choisi dans l'éditeur (sélecteur Windows) : vérifié et
    copié dans les données, mais aucun réglage ne change avant
    validation — le candidat référence le fichier rendu."""
    _reserve_appli("l'éditeur de modèles")
    resultat = _copier_logo(chemin_source)
    return {"logo": {"fichier": resultat["logo"],
                     "largeur": resultat["largeur"],
                     "hauteur": resultat["hauteur"]}}


# ── compteurs de numéros : jamais deux fois le même numéro ─────────────────
# Lot 18-5 A : le compteur historique (annees/versions à la racine du
# fichier) reste celui des devis — et des devis de contrat. Les
# contrats ont le leur sous « compteurs » : un numéro supprimé n'est
# jamais réutilisé, quel que soit le type.
def _chemin_compteur():
    return os.path.join(dossier_documents(), "modeles", "compteur-devis.json")


def _lire_annees(brut):
    annees = {}
    for annee, info in (brut or {}).items():
        pris = sorted({int(n) for n in info.get("pris", []) if int(n) >= 1})
        annees[str(int(annee))] = {
            "prochain": max(1, int(info.get("prochain", 1))), "pris": pris}
    return annees


def _lire_compteur_brut():
    chemin = _chemin_compteur()
    if not os.path.exists(chemin):
        return {"version": VERSION_MODELE, "annees": {}, "versions": {},
                "compteurs": {}}
    try:
        with open(chemin, encoding="utf-8") as f:
            brut = json.load(f)
        compteurs = {}
        for cle, info in (brut.get("compteurs") or {}).items():
            compteurs[str(cle)] = {
                "annees": _lire_annees(info.get("annees")),
                "versions": {str(k): max(1, int(v)) for k, v in
                             (info.get("versions") or {}).items()}}
        return {"version": VERSION_MODELE,
                "annees": _lire_annees(brut.get("annees")),
                "versions": {str(k): max(1, int(v))
                             for k, v in (brut.get("versions") or {}).items()},
                "compteurs": compteurs}
    except Exception:
        raise Erreur("compteur de numéros illisible : aucun numéro donné "
                     "pour ne pas risquer un doublon")


def _compteur_de(compteur, cle):
    """Sous-compteur d'une clé (« devis » = racine historique)."""
    if cle == "devis":
        return compteur
    return compteur["compteurs"].setdefault(
        cle, {"annees": {}, "versions": {}})


def _prochain_libre(info):
    n = info["prochain"]
    pris = set(info["pris"])
    while n in pris:
        n += 1
    return n


def prochain_numero(cle, annee, prefixe):
    """Prochain numéro d'un compteur (lecture seule, pour Paramètres)."""
    compteur = _lire_compteur_brut()
    info = _compteur_de(compteur, cle)["annees"].get(
        str(annee), {"prochain": 1, "pris": []})
    return f"{prefixe}{annee}-{_prochain_libre(info):03d}"


def prochain_numero_devis(annee, prefixe):
    return prochain_numero("devis", annee, prefixe)


def reserver_numero(cle, annee, prefixe):
    """Réserve et persiste le numéro AVANT de générer les fichiers, sous
    verrou : deux créations rapprochées ou un arrêt de l'appli ne donnent
    jamais deux fois le même numéro, et un numéro pris n'est jamais redonné
    (même si le document est ensuite supprimé)."""
    assurer_dossiers()
    with _VerrouFichier(_chemin_compteur()):
        compteur = _lire_compteur_brut()
        info = _compteur_de(compteur, cle)["annees"].setdefault(
            str(annee), {"prochain": 1, "pris": []})
        n = _prochain_libre(info)
        info["pris"] = sorted(set(info["pris"]) | {n})
        info["prochain"] = n + 1
        _ecrire_json_atomique(_chemin_compteur(), compteur)
    return f"{prefixe}{annee}-{n:03d}"


def reserver_numero_devis(annee, prefixe):
    return reserver_numero("devis", annee, prefixe)


def reserver_version(cle, numero_base, version_connue):
    """Version suivante d'un document numéroté, réservée sous verrou :
    modifier deux fois le même document donne -V2 puis -V3."""
    with _VerrouFichier(_chemin_compteur()):
        compteur = _lire_compteur_brut()
        versions = _compteur_de(compteur, cle)["versions"]
        version = max(versions.get(numero_base, 1), version_connue) + 1
        versions[numero_base] = version
        _ecrire_json_atomique(_chemin_compteur(), compteur)
    return version


def reserver_version_devis(numero_base, version_connue):
    return reserver_version("devis", numero_base, version_connue)


def regler_prochain_numero(cle, annee, numero):
    """Reprendre une numérotation existante. Un numéro déjà pris est refusé."""
    if isinstance(numero, bool) or not isinstance(numero, int) or numero < 1:
        raise Erreur("prochain numéro : nombre positif attendu")
    assurer_dossiers()
    with _VerrouFichier(_chemin_compteur()):
        compteur = _lire_compteur_brut()
        info = _compteur_de(compteur, cle)["annees"].setdefault(
            str(annee), {"prochain": 1, "pris": []})
        if numero in info["pris"]:
            raise Erreur(f"numéro {numero} déjà pris pour {annee}")
        info["prochain"] = numero
        _ecrire_json_atomique(_chemin_compteur(), compteur)
    return numero


def regler_prochain_numero_devis(annee, numero):
    return regler_prochain_numero("devis", annee, numero)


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


# ── noms de fichiers ────────────────────────────────────────────────────────
def nettoyer_nom(texte):
    texte = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", str(texte or ""))
    texte = re.sub(r"\s+", "-", texte.strip())
    texte = re.sub(r"-{2,}", "-", texte).strip("-. ")
    if texte.upper() in {"CON", "PRN", "AUX", "NUL"}:
        texte += "-doc"
    return texte


def nom_base_document(type_doc, prepare, numero=None, version=1):
    date_iso = prepare["date_doc"].isoformat() if prepare.get("date_doc") else ""
    client = nettoyer_nom(prepare.get("client_nom") or "")
    if type_doc == "devis" or numero:
        # Tout document numéroté (devis, devis de contrat, contrats) :
        # numéro d'abord, comme le devis d'avant.
        morceaux = [numero or "Devis", client, date_iso]
    elif type_doc == "intervention":
        morceaux = ["Intervention", client, date_iso]
    elif type_doc == "rapport":
        morceaux = ["Rapport-hebdomadaire", date_iso]
    elif type_doc == "reunion":
        morceaux = ["Compte-rendu-reunion", date_iso]
    elif type_doc == "visite":
        morceaux = ["Rapport-visite", client, date_iso]
    else:
        morceaux = [nettoyer_nom(TYPES[type_doc]["nom"]), client, date_iso]
    if version > 1 and not numero:
        morceaux.append(f"V{version}")
    nom = "_".join(m for m in morceaux if m)
    if len(nom) > 120:                      # 120 caractères au plus
        nom = nom[:120].rstrip("-_. ")
    return nom or "Document"


# ── préparation des valeurs (une fonction par type, blocs génériques) ───────
def _texte(valeur):
    if valeur is None:
        return ""
    if isinstance(valeur, list):
        return ", ".join(_texte(v) for v in valeur if _texte(v))
    return str(valeur).strip()


def _client_nom(d):
    client = d.get("client")
    if isinstance(client, dict):
        return _texte(client.get("nom"))
    return _texte(client)


def normaliser_donnees(donnees):
    """« client »: "Nom" vaut {"client": {"nom": "Nom"}} (correction
    18-2, tous les types) : SAM et le formulaire donnent le même document.
    Modifie et rend le dict."""
    if isinstance(donnees, dict) and isinstance(donnees.get("client"), str):
        donnees["client"] = {"nom": donnees["client"].strip()}
    if not isinstance(donnees, dict):
        return donnees
    # Lot 18-5 A : formes courtes de SAM ramenées aux colonnes du
    # formulaire, sinon l'écran montre un tableau vide.
    delais = donnees.get("delais")
    if isinstance(delais, dict):
        villes = _texte(delais.get("villes_proches"))
        donnees["delais"] = [
            {"lieu": "Abidjan", "delai": _texte(delais.get("abidjan"))},
            {"lieu": "Villes proches" + (f" : {villes}" if villes else ""),
             "delai": _texte(delais.get("proches"))},
            {"lieu": "Autres villes", "delai": _texte(delais.get("autres"))}]
    if isinstance(donnees.get("contacts_service"), list):
        donnees["contacts"] = donnees.pop("contacts_service")
    # Lot 18-6 : les départs de l'architecture sont aussi le tableau
    # « departs » du formulaire (même liste, jamais deux saisies).
    architecture = donnees.get("architecture")
    if isinstance(architecture, dict) \
            and isinstance(architecture.get("departs"), list) \
            and not isinstance(donnees.get("departs"), list):
        donnees["departs"] = architecture["departs"]
    for site in donnees.get("sites") or [] \
            if isinstance(donnees.get("sites"), list) else []:
        if not isinstance(site, dict):
            continue
        if isinstance(site.get("mois"), dict):
            for rang, valeur in site.pop("mois").items():
                site[f"mois_{rang}"] = valeur
        if isinstance(site.get("quantites"), dict):
            site["quantites"] = ", ".join(
                f"{k} {v}" for k, v in site["quantites"].items()
                if v not in (None, ""))
    return donnees


def _quantites_site(site):
    """« Ordinateurs 7, Imprimantes 6 » → {"Ordinateurs": 7, …}."""
    return {nom.strip(" :x×"): int(nombre) for nom, nombre in re.findall(
        r"([^\d,;·]+?)\s*(\d+)", _texte((site or {}).get("quantites")))}


def retirer_vides(donnees):
    """Lignes laissées vides dans le formulaire : elles ne sont jamais
    imprimées. Modifie et rend le dict."""
    if not isinstance(donnees, dict):
        return donnees

    def vide(cle, ligne):
        if isinstance(ligne, dict):
            return not any(
                _texte(v) for k, v in ligne.items()
                if not isinstance(v, bool)
                and not (cle == "lignes" and k == "quantite"))
        return ligne is None or (isinstance(ligne, str) and not ligne.strip())

    for cle, valeur in donnees.items():
        if isinstance(valeur, list) and not cle.startswith("_"):
            donnees[cle] = [x for x in valeur if not vide(cle, x)]
    return donnees


def _date_ou_none(valeur, libelle, ctx):
    """En aperçu (saisie en cours), une date vide ou illisible donne un
    blanc au lieu d'une erreur ; en génération, l'erreur reste."""
    try:
        return analyser_date(valeur, libelle)
    except Erreur:
        if ctx.get("apercu"):
            return None
        raise


def _heure_ou_none(valeur, libelle, ctx):
    try:
        return analyser_heure(valeur, libelle)
    except Erreur:
        if ctx.get("apercu"):
            return None
        raise


def _contact_client(client, d):
    contact = _texte(client.get("contact") or d.get("contact"))
    telephone = _texte(client.get("telephone"))
    if telephone and re.sub(r"\D", "", telephone) not in \
            re.sub(r"\D", "", contact):
        return ", ".join(x for x in (contact, telephone) if x)
    return contact


def _appareil_nom(a):
    if _texte(a.get("nom")):
        return _texte(a["nom"])
    return " ".join(x for x in (_texte(a.get("marque")),
                                _texte(a.get("modele"))) if x)


def _preparer_devis(d, ctx):
    vierge = ctx["vierge"]
    date_doc = None if vierge else _date_ou_none(d.get("date"), "date du devis", ctx)
    validite = d.get("validite_jours", 15)
    if isinstance(validite, bool) or not isinstance(validite, (int, float)) \
            or not 0 <= validite <= 3650:
        if not ctx.get("apercu"):
            raise Erreur("validite_jours : entre 0 et 3650")
        validite = 15
    calcule = None
    lignes = []
    if vierge:
        lignes = [{"designation": "", "quantite": "", "prix_unitaire": "",
                   "total_ht": ""} for _ in range(8)]
        conditions = [{"libelle": lib, "detail": ""} for lib in
                      ("Livraison", "Paiement", "Garantie")]
    else:
        try:
            calcule = calculer_devis(d.get("lignes") or [],
                                     d.get("tva_pct", 18))
        except Erreur:
            if not ctx.get("apercu"):
                raise
            calcule = None
        lignes_brutes = calcule["lignes"] if calcule else [
            {**l, "total_ht": ""} for l in d.get("lignes") or []
            if isinstance(l, dict)]
        for ligne in lignes_brutes:
            designation = [( _texte(ligne.get("designation")), "gras")]
            if _texte(ligne.get("detail")):
                designation.append((_texte(ligne["detail"]), "gris"))
            if ligne.get("remise_pct") not in (None, ""):
                designation.append(
                    (f"Remise {_texte(ligne['remise_pct'])} %", "gris"))
            elif ligne.get("remise") not in (None, "", 0):
                designation.append((
                    "Remise " + formater_nombre(ligne["remise"]) + " F CFA",
                    "gris"))
            lignes.append({"designation": designation,
                           "quantite": ligne.get("quantite", ""),
                           "prix_unitaire": ligne.get("prix_unitaire", ""),
                           "total_ht": ligne.get("total_ht", "")})
        conditions = [{"libelle": _texte(c.get("libelle")),
                       "detail": _texte(c.get("detail"))}
                      for c in d.get("conditions") or [] if isinstance(c, dict)]
    client = d.get("client") if isinstance(d.get("client"), dict) else {}
    valeurs = {
        "sous_titre": _texte(d.get("objet")),
        "client": _client_nom(d),
        "contact": _contact_client(client, d),
        "adresse": _texte(client.get("adresse") or d.get("adresse")),
        "numero": ctx.get("numero") or "",
        "date": date_fr(date_doc),
        "valable_jusquau": date_fr(
            date_doc + datetime.timedelta(days=int(validite)))
        if date_doc else "",
    }
    return {"valeurs": valeurs, "listes": {"lignes": lignes,
                                           "conditions": conditions},
            "calcule": calcule, "date_doc": date_doc,
            "client_nom": _client_nom(d)}


def _preparer_intervention(d, ctx):
    vierge = ctx["vierge"]
    date_doc = None if vierge else _date_ou_none(d.get("date"), "date", ctx)
    horaires = ""
    if not vierge and d.get("heure_debut") and d.get("heure_fin"):
        debut = _heure_ou_none(d["heure_debut"], "heure de début", ctx)
        fin = _heure_ou_none(d["heure_fin"], "heure de fin", ctx)
        if debut is not None and fin is not None:
            horaires = (f"{heure_fr(debut)} à {heure_fr(fin)} "
                        f"({duree_fr(duree_minutes(debut, fin))})")
    elif not vierge and d.get("heure_debut"):
        debut = _heure_ou_none(d["heure_debut"], "heure de début", ctx)
        horaires = heure_fr(debut) if debut is not None else ""
    if vierge:
        appareils = [{"appareil": "", "serie": "", "etat": ""}
                     for _ in range(2)]
        travaux = [{"texte": "", "fait": False} for _ in range(4)]
        pieces = [{"nom": "", "reference": "", "quantite": ""}
                  for _ in range(2)]
        resultat = [{"resultat": "", "detail": ""}]
    else:
        appareils = [{"appareil": _appareil_nom(a),
                      "serie": _texte(a.get("serie")),
                      "etat": _texte(a.get("etat"))}
                     for a in d.get("appareils") or [] if isinstance(a, dict)]
        travaux = [{"texte": _texte(t.get("texte") if isinstance(t, dict) else t),
                    "fait": bool(t.get("fait")) if isinstance(t, dict) else False}
                   for t in d.get("travaux") or []]
        pieces = [{"nom": _texte(p.get("nom")),
                   "reference": _texte(p.get("reference")),
                   "quantite": p.get("quantite", "")}
                  for p in d.get("pieces") or [] if isinstance(p, dict)]
        res = d.get("resultat") if isinstance(d.get("resultat"), dict) else {}
        resultat = [{"resultat": _texte(res.get("etat") or d.get("resultat_etat")),
                     "detail": _texte(res.get("detail") or d.get("resultat_detail"))}]
        if not resultat[0]["resultat"] and not resultat[0]["detail"]:
            resultat = []
    valeurs = {
        "sous_titre": _texte(d.get("objet")) or "Maintenance informatique",
        "client": _client_nom(d), "site": _texte(d.get("site")),
        "demande_par": _texte(d.get("demande_par")),
        "date": date_fr(date_doc), "horaires": horaires,
        "technicien": _texte(d.get("technicien")),
        "prochaine_visite": date_fr(_date_ou_none(
            d["prochaine_visite"], "prochaine visite", ctx))
            if d.get("prochaine_visite") else "",
        "contrat": _texte(d.get("contrat")),
        "probleme": _texte(d.get("probleme")),
        "suggestions": _texte(d.get("suggestions")),
    }
    if vierge:
        valeurs["sous_titre"] = _texte(d.get("objet"))
    return {"valeurs": valeurs,
            "listes": {"appareils": appareils, "travaux": travaux,
                       "pieces": pieces, "resultat": resultat},
            "calcule": None, "date_doc": date_doc,
            "client_nom": _client_nom(d)}


def _preparer_rapport(d, ctx):
    vierge = ctx["vierge"]
    reglages = ctx["reglages"]
    debut = fin = None
    if not vierge:
        debut = _date_ou_none(d.get("semaine_debut") or d.get("date_debut"),
                              "début de semaine", ctx)
        fin = _date_ou_none(d["semaine_fin"], "fin de semaine", ctx) \
            if d.get("semaine_fin") else \
            (debut + datetime.timedelta(days=5) if debut else None)
    lignes = [] if vierge else [
        {"jour": _texte(l.get("jour")), "client": _texte(l.get("client")),
         "travail": _texte(l.get("travail")), "statut": _texte(l.get("statut"))}
        for l in d.get("lignes") or [] if isinstance(l, dict)]
    if vierge:
        lignes = [{"jour": "", "client": "", "travail": "", "statut": ""}
                  for _ in range(6)]
    compteurs = {"termine": 0, "en_cours": 0, "bloque": 0}
    for ligne in lignes:
        statut = _cle_registre(ligne["statut"])
        if statut.startswith("termin"):
            compteurs["termine"] += 1
        elif statut.startswith("en cours"):
            compteurs["en_cours"] += 1
        elif statut.startswith("bloqu"):
            compteurs["bloque"] += 1
    responsable = reglages["responsable"]
    redige_par = _texte(d.get("redige_par")) or responsable["nom"]
    if not d.get("redige_par") and responsable.get("fonction"):
        redige_par = f"{redige_par}, {responsable['fonction']}"
    sous_titre = ""
    if debut and fin:
        sous_titre = (f"Semaine du {JOURS_FR[debut.weekday()]} {debut.day} "
                      f"au {JOURS_FR[fin.weekday()]} {date_fr(fin)}")
    valeurs = {
        "sous_titre": sous_titre,
        "redige_par": "" if vierge else redige_par,
        "email_responsable": "" if vierge else responsable["email"],
        "service": "" if vierge else reglages["service"]["nom"],
        "semaine": str(debut.isocalendar()[1]) if debut else "",
        "decision": _texte(d.get("decision_attendue")),
    }
    blocages = [{"point": "", "besoin": "", "qui": ""}] if vierge else [
        {"point": _texte(b.get("point")), "besoin": _texte(b.get("besoin")),
         "qui": _texte(b.get("qui"))}
        for b in d.get("blocages") or [] if isinstance(b, dict)]
    a_faire = ["", "", ""] if vierge else [_texte(x) for x in
                                           d.get("a_faire") or []]
    resume = [{"termine": "" if vierge else compteurs["termine"],
               "en_cours": "" if vierge else compteurs["en_cours"],
               "bloque": "" if vierge else compteurs["bloque"],
               "decision": valeurs["decision"]}]
    return {"valeurs": valeurs,
            "listes": {"resume": resume, "lignes": lignes,
                       "blocages": blocages, "a_faire": a_faire},
            "calcule": {"compteurs": compteurs}, "date_doc": debut,
            "client_nom": ""}


def _preparer_reunion(d, ctx):
    vierge = ctx["vierge"]
    date_doc = None if vierge else _date_ou_none(d.get("date"), "date", ctx)
    date_valeur = date_fr(date_doc, jour_semaine=True)
    if not vierge and d.get("heure_debut"):
        debut = _heure_ou_none(d["heure_debut"], "heure de début", ctx)
        if debut is not None:
            date_valeur += f", {heure_fr(debut)}"
            fin = _heure_ou_none(d["heure_fin"], "heure de fin", ctx) \
                if d.get("heure_fin") else None
            if fin is not None:
                date_valeur += f" à {heure_fr(fin)}"
    prochaine = []
    if vierge:
        prochaine = [{"date": "", "heure": "", "lieu": ""}]
    elif isinstance(d.get("prochaine"), dict) and d["prochaine"]:
        p = d["prochaine"]
        prochaine = [{
            "date": date_fr(_date_ou_none(p["date"], "prochaine réunion", ctx),
                            jour_semaine=True) if p.get("date") else "",
            "heure": (heure_fr(h) if (h := _heure_ou_none(
                p["heure"], "heure", ctx)) is not None else "")
            if p.get("heure") else "",
            "lieu": _texte(p.get("lieu"))}]
    valeurs = {
        "sous_titre": _texte(d.get("objet")),
        "date": date_valeur, "lieu": _texte(d.get("lieu")),
        "presents": _texte(d.get("presents")),
        "absents": _texte(d.get("absents")),
    }
    listes = {
        "decisions": ["", ""] if vierge else [_texte(x) for x in
                                              d.get("decisions") or []],
        "actions": [{"action": "", "responsable": "", "pour_le": ""}
                    for _ in range(3)] if vierge else [
            {"action": _texte(a.get("action")),
             "responsable": _texte(a.get("responsable")),
             "pour_le": _texte(a.get("pour_le"))}
            for a in d.get("actions") or [] if isinstance(a, dict)],
        "dossiers": [{"service": "", "dossier": "", "avancement": "",
                      "statut": ""} for _ in range(3)] if vierge else [
            {"service": _texte(x.get("service")),
             "dossier": _texte(x.get("dossier")),
             "avancement": _texte(x.get("avancement")),
             "statut": _texte(x.get("statut"))}
            for x in d.get("dossiers") or [] if isinstance(x, dict)],
        "prochaine": prochaine,
    }
    return {"valeurs": valeurs, "listes": listes, "calcule": None,
            "date_doc": date_doc, "client_nom": ""}


def _preparer_visite(d, ctx):
    vierge = ctx["vierge"]
    date_doc = None if vierge else _date_ou_none(d.get("date"), "date", ctx)
    personne = _texte(d.get("personne"))
    if personne and _texte(d.get("personne_fonction")):
        personne += ", " + _texte(d["personne_fonction"])
    valeurs = {
        "sous_titre": _texte(d.get("objet_court") or d.get("objet")),
        "client": _client_nom(d), "lieu": _texte(d.get("lieu")),
        "date": date_fr(date_doc), "personne": personne,
        "equipe": _texte(d.get("equipe")), "objet": _texte(d.get("objet")),
        "besoin": _texte(d.get("besoin")),
        "conclusion": _texte(d.get("conclusion")),
    }
    listes = {
        "appareils": [{"appareil": "", "endroit": "", "usage": "", "etat": ""}
                      for _ in range(3)] if vierge else [
            {"appareil": _appareil_nom(a), "endroit": _texte(a.get("endroit")),
             "usage": _texte(a.get("usage")), "etat": _texte(a.get("etat"))}
            for a in d.get("appareils") or [] if isinstance(a, dict)],
        "constats": ["", "", ""] if vierge else [_texte(x) for x in
                                                 d.get("constats") or []],
        "actions": [{"action": "", "responsable": "", "pour_le": ""}
                    for _ in range(3)] if vierge else [
            {"action": _texte(a.get("action")),
             "responsable": _texte(a.get("responsable")),
             "pour_le": _texte(a.get("pour_le"))}
            for a in d.get("actions") or [] if isinstance(a, dict)],
    }
    return {"valeurs": valeurs, "listes": listes, "calcule": None,
            "date_doc": date_doc, "client_nom": _client_nom(d)}


# ── lot 18-6 : fiche technique universelle ──────────────────────────────────
# Blocs sans donnée absents, aucun prix, photos locales vérifiées par
# leurs premiers octets (jamais l'extension, jamais de téléchargement).
def _analyser_photo(octets):
    """(extension, largeur, hauteur) d'un JPEG ou PNG lu dans l'en-tête
    du fichier, sans Pillow. Lève Erreur avec une phrase claire."""
    if len(octets) > TAILLE_PHOTO_MAX:
        raise Erreur("photo refusée : 3 Mo au plus par photo")
    if octets.startswith(b"\x89PNG\r\n\x1a\n"):
        if len(octets) < 24 or octets[12:16] != b"IHDR":
            raise Erreur("photo refusée : PNG illisible")
        largeur, hauteur = struct.unpack(">II", octets[16:24])
        ext = "png"
    elif octets.startswith(b"\xff\xd8"):
        largeur = hauteur = None
        i = 2
        while i + 1 < len(octets):
            if octets[i] != 0xFF:
                i += 1
                continue
            marqueur = octets[i + 1]
            if marqueur == 0xFF:            # bourrage avant le marqueur
                i += 1
                continue
            if marqueur in (0x01, 0xD8, 0xD9) or 0xD0 <= marqueur <= 0xD7:
                i += 2
                continue
            if marqueur == 0xDA or i + 4 > len(octets):
                break                       # image sans en-tête de taille
            longueur = struct.unpack(">H", octets[i + 2:i + 4])[0]
            if longueur < 2:
                break
            if marqueur in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                            0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF) \
                    and i + 9 <= len(octets):
                hauteur, largeur = struct.unpack(">HH", octets[i + 5:i + 9])
                break
            i += 2 + longueur
        if not largeur or not hauteur:
            raise Erreur("photo refusée : JPEG illisible")
        ext = "jpg"
    else:
        raise Erreur("photo refusée : JPEG ou PNG seulement")
    if largeur < 1 or hauteur < 1:
        raise Erreur("photo refusée : taille en pixels illisible")
    return ext, largeur, hauteur


def _rotation_exif(octets):
    """(degrés à tourner, octets sans cette consigne) : un téléphone range
    souvent l'image couchée et note seulement comment la redresser. Le PDF
    suit la note ; Word ne la suit pas toujours, on la neutralise pour lui."""
    i = 2
    while i + 4 <= len(octets) and octets[i] == 0xFF and octets[i + 1] != 0xDA:
        longueur = struct.unpack(">H", octets[i + 2:i + 4])[0]
        bloc = octets[i + 4:i + 2 + longueur]
        if octets[i + 1] == 0xE1 and bloc.startswith(b"Exif\0\0"):
            tiff = bloc[6:]
            ordre = {b"II": "<", b"MM": ">"}.get(tiff[:2])
            try:
                debut = struct.unpack(ordre + "I", tiff[4:8])[0]
                nombre = struct.unpack(ordre + "H", tiff[debut:debut + 2])[0]
                for k in range(nombre):
                    entree = tiff[debut + 2 + 12 * k:debut + 14 + 12 * k]
                    if struct.unpack(ordre + "H", entree[:2])[0] == 0x0112:
                        sens = struct.unpack(ordre + "H", entree[8:10])[0]
                        place = i + 10 + debut + 2 + 12 * k + 8
                        droit = octets[:place] + struct.pack(ordre + "H", 1) \
                            + octets[place + 2:]
                        return {3: 180, 6: 90, 8: 270}.get(sens, 0), droit
            except (struct.error, TypeError):
                return 0, octets
            return 0, octets
        if longueur < 2:
            return 0, octets
        i += 2 + longueur
    return 0, octets


def _candidats_photo(fichier):
    if os.path.isabs(fichier):
        return [fichier]
    return [os.path.join(dossier_documents(), fichier),
            os.path.join(dossier_donnees(), fichier), fichier]


def _lire_photo(brut, alt_defaut, avertissements, champ, cache):
    """Photo préparée {octets, ext, largeur, hauteur, legende, alt} ou
    None : introuvable ou refusée, le document se crée sans elle et un
    avertissement le dit. Aucun téléchargement, jamais la signature."""
    if isinstance(brut, str):
        brut = {"fichier": brut}
    if not isinstance(brut, dict):
        return None
    fichier = _texte(brut.get("fichier"))
    if not fichier:
        return None
    legende = _texte(brut.get("legende"))
    nom_court = os.path.basename(fichier.rstrip("/\\")) or fichier

    def refuser(message):
        avertissements.append({"champ": champ, "message": message})
        return None

    if fichier.startswith("//") or re.match(
            r"^[a-z][a-z0-9+.-]*://", fichier, re.IGNORECASE):
        return refuser(
            f"Photo refusée ({nom_court}) : les adresses http ne sont "
            "pas acceptées, choisis un fichier local JPEG ou PNG.")
    candidats = _candidats_photo(fichier)
    reserve = os.path.realpath(dossier_signature_cachet())
    if any(os.path.realpath(c) == reserve
           or os.path.realpath(c).startswith(reserve + os.sep)
           for c in candidats):
        return refuser(f"Photo refusée ({nom_court}) : ce fichier est "
                       "réservé, choisis une autre photo.")
    chemin = next((c for c in candidats if os.path.isfile(c)), None)
    if chemin is None:
        return refuser(f"Photo introuvable ({nom_court}) : le document "
                       "est créé sans elle.")
    cle_cache = os.path.realpath(chemin)
    if cle_cache not in cache:
        try:
            with open(chemin, "rb") as f:
                octets = f.read(TAILLE_PHOTO_MAX + 1)
        except OSError:
            return refuser(f"Photo illisible ({nom_court}) : le document "
                           "est créé sans elle.")
        try:
            ext, largeur, hauteur = _analyser_photo(octets)
        except Erreur as e:
            return refuser(f"{e} ({nom_court}) : le document est créé "
                           "sans elle.")
        rotation, droit = _rotation_exif(octets) if ext == "jpg" \
            else (0, octets)
        if rotation in (90, 270):
            largeur, hauteur = hauteur, largeur
        cache[cle_cache] = {"octets": octets, "ext": ext, "largeur": largeur,
                            "hauteur": hauteur, "rotation": rotation,
                            "octets_word": droit if rotation else octets}
    return {**cache[cle_cache], "legende": legende,
            "alt": legende or alt_defaut or "Photo"}


def _photos_declarees(donnees):
    """Toutes les photos déclarées (produits, options, accessoires)."""
    declarees = []

    def produit(p):
        if isinstance(p, dict):
            for photo in p.get("photos") or []:
                declarees.append(photo)

    for p in donnees.get("produits") or []:
        produit(p)
    for option in donnees.get("options") or []:
        if isinstance(option, dict):
            for p in option.get("produits") or []:
                produit(p)
    for accessoire in donnees.get("accessoires") or []:
        if isinstance(accessoire, dict) and accessoire.get("photo"):
            declarees.append(accessoire["photo"])
    return [p for p in declarees
            if _texte(p.get("fichier") if isinstance(p, dict) else p)]


def _copier_photos_fiche(donnees):
    """À la création : chaque photo valide est copiée dans le dossier
    de données des documents (photos/, nom par empreinte, jamais
    d'écrasement) et les données pointent sur la copie — le document
    peut être refait si l'original est supprimé. Une photo refusée ou
    introuvable garde son chemin : le préparateur l'avertira."""
    if len(_photos_declarees(donnees)) > PHOTOS_MAX:
        raise Erreur(f"Trop de photos : {PHOTOS_MAX} au plus par document.")
    cache, avertissements = {}, []

    def copier(brut):
        photo = _lire_photo(brut, "", avertissements, "produits", cache)
        if photo is None:
            return brut
        nom = "photo-" + hashlib.sha256(photo["octets"]).hexdigest()[:16] \
            + "." + photo["ext"]
        dossier = os.path.join(dossier_documents(), "photos")
        os.makedirs(dossier, exist_ok=True)
        cible = os.path.join(dossier, nom)
        if not os.path.exists(cible):
            _ecrire_atomique(cible, photo["octets"])
        if isinstance(brut, dict):
            return {**brut, "fichier": "photos/" + nom}
        return "photos/" + nom

    for p in donnees.get("produits") or []:
        if isinstance(p, dict) and isinstance(p.get("photos"), list):
            p["photos"] = [copier(photo) for photo in p["photos"]]
    for option in donnees.get("options") or []:
        if isinstance(option, dict):
            for p in option.get("produits") or []:
                if isinstance(p, dict) and isinstance(p.get("photos"), list):
                    p["photos"] = [copier(photo) for photo in p["photos"]]
    for accessoire in donnees.get("accessoires") or []:
        if isinstance(accessoire, dict) and accessoire.get("photo"):
            accessoire["photo"] = copier(accessoire["photo"])
    return donnees


def _liste_textes(valeur):
    if isinstance(valeur, list):
        return [t for t in (_texte(v) for v in valeur) if t]
    texte = _texte(valeur)
    return [ligne.strip() for ligne in texte.splitlines() if ligne.strip()]


def _quantite_texte(valeur):
    if valeur is None or isinstance(valeur, bool):
        return ""
    if isinstance(valeur, (int, float)):
        try:
            return formater_nombre(valeur)
        except Erreur:
            return _texte(valeur)
    return _texte(valeur)


def _caracteristiques(brut):
    lignes = []
    for c in brut or []:
        if not isinstance(c, dict):
            continue
        libelle, valeur = _texte(c.get("libelle")), _texte(c.get("valeur"))
        if libelle or valeur:
            lignes.append({"libelle": libelle,
                           "valeur": valeur or "à confirmer"})
    return lignes


def _produit_non_vide(p):
    if not isinstance(p, dict):
        return False
    return bool(_texte(p.get("nom")) or _texte(p.get("reference"))
                or _texte(p.get("marque")) or _texte(p.get("description"))
                or _texte(p.get("essentiel")) or _texte(p.get("remarque"))
                or _caracteristiques(p.get("caracteristiques"))
                or [ph for ph in p.get("photos") or []
                    if _texte(ph.get("fichier")
                              if isinstance(ph, dict) else ph)])


def _produit_prepare(brut, total, erreurs, avertissements, cache, compteur):
    if not _produit_non_vide(brut):
        return None
    caracteristiques = _caracteristiques(brut.get("caracteristiques"))
    taille = _texte(brut.get("taille")).lower()
    if taille not in ("", "grande", "ligne"):
        erreurs.append({"champ": "produits", "message":
                        "Taille de produit inconnue : « grande » ou "
                        "« ligne » attendu."})
        taille = ""
    if not taille:
        taille = "grande" if total <= 1 or len(caracteristiques) >= 4 \
            else "ligne"
    nom = _texte(brut.get("nom")) or " ".join(
        x for x in (_texte(brut.get("marque")),
                    _texte(brut.get("reference"))) if x)
    photos_brutes = [ph for ph in brut.get("photos") or []
                     if _texte(ph.get("fichier")
                               if isinstance(ph, dict) else ph)]
    compteur["n"] += len(photos_brutes)
    if len(photos_brutes) > 3:
        avertissements.append({"champ": "produits", "message":
                               f"Produit « {nom} » : 3 photos au plus, "
                               "les suivantes sont ignorées."})
        photos_brutes = photos_brutes[:3]
    if taille == "ligne" and len(photos_brutes) > 1:
        avertissements.append({"champ": "produits", "message":
                               f"Produit « {nom} » en ligne : seule la "
                               "première photo est montrée."})
    photos = [photo for photo in (
        _lire_photo(ph, nom, avertissements, "produits", cache)
        for ph in photos_brutes) if photo]
    essentiel = _texte(brut.get("essentiel")) \
        or _texte(brut.get("description")) or " · ".join(
            f"{c['libelle']} : {c['valeur']}"
            for c in caracteristiques[:2] if c["libelle"])
    return {"nom": nom, "reference": _texte(brut.get("reference")),
            "marque": _texte(brut.get("marque")),
            "quantite": _quantite_texte(brut.get("quantite")),
            "taille": taille, "photos": photos,
            "description": _texte(brut.get("description"))
            or _texte(brut.get("essentiel")),
            "essentiel": essentiel, "caracteristiques": caracteristiques,
            "remarque": _texte(brut.get("remarque")),
            "source": _texte(brut.get("source"))}


def _produits_prepares(bruts, erreurs, avertissements, cache, compteur):
    bruts = [p for p in bruts or [] if isinstance(p, dict)]
    total = sum(1 for p in bruts if _produit_non_vide(p))
    return [p for p in (_produit_prepare(
        brut, total, erreurs, avertissements, cache, compteur)
        for brut in bruts) if p]


def _preparer_fiche_technique(d, ctx):
    vierge = ctx["vierge"]
    date_doc = None if vierge else _date_ou_none(d.get("date"), "date", ctx)
    erreurs, avertissements, cache, compteur = [], [], {}, {"n": 0}
    architecture = d.get("architecture") \
        if isinstance(d.get("architecture"), dict) else {}
    flux = _liste_textes(architecture.get("flux"))
    departs = [{"depart": _texte(x.get("depart")),
                "equipement": _texte(x.get("equipement")),
                "desserte": _texte(x.get("desserte"))}
               for x in (d.get("departs")
                         if isinstance(d.get("departs"), list)
                         else architecture.get("departs")) or []
               if isinstance(x, dict) and any(
                   _texte(x.get(cle))
                   for cle in ("depart", "equipement", "desserte"))]
    composition = [{"reference": _texte(x.get("reference")),
                    "designation": _texte(x.get("designation")),
                    "quantite": _quantite_texte(x.get("quantite"))}
                   for x in d.get("composition") or []
                   if isinstance(x, dict) and (
                       _texte(x.get("reference"))
                       or _texte(x.get("designation")))]
    produits = _produits_prepares(d.get("produits"), erreurs,
                                  avertissements, cache, compteur)
    performances = [{"libelle": _texte(x.get("libelle")),
                     "valeur": _texte(x.get("valeur")) or "à confirmer"}
                    for x in d.get("performances") or []
                    if isinstance(x, dict) and (
                        _texte(x.get("libelle")) or _texte(x.get("valeur")))]
    options = []
    for brut in d.get("options") or []:
        if not isinstance(brut, dict):
            continue
        option = {"titre": _texte(brut.get("titre")),
                  "texte": _texte(brut.get("texte")),
                  "produits": _produits_prepares(
                      brut.get("produits"), erreurs, avertissements,
                      cache, compteur),
                  "remarque": _texte(brut.get("remarque"))}
        if option["titre"] or option["texte"] or option["produits"] \
                or option["remarque"]:
            options.append(option)
    comparaison = []
    for brut in d.get("comparaison") or []:
        if not isinstance(brut, dict):
            continue
        valeurs_brutes = brut.get("valeurs")
        if isinstance(valeurs_brutes, str):
            valeurs = [v.strip() for v in valeurs_brutes.split("|")]
        elif isinstance(valeurs_brutes, list):
            valeurs = [_texte(v) for v in valeurs_brutes]
        else:
            valeurs = []
        if _texte(brut.get("critere")) or any(valeurs):
            comparaison.append({"critere": _texte(brut.get("critere")),
                                "valeurs": valeurs})
    for ligne in comparaison:
        if len(ligne["valeurs"]) != len(options):
            erreurs.append({"champ": "comparaison", "message":
                            "Comparaison des options : chaque critère "
                            f"doit avoir {len(options)} valeur(s), une "
                            f"par option (le critère « {ligne['critere']} »"
                            f" en a {len(ligne['valeurs'])})."})
            break
    accessoires = []
    for brut in d.get("accessoires") or []:
        if not isinstance(brut, dict):
            continue
        nom = _texte(brut.get("nom"))
        photo_brute = brut.get("photo")
        if photo_brute and _texte(photo_brute.get("fichier")
                                  if isinstance(photo_brute, dict)
                                  else photo_brute):
            compteur["n"] += 1
            photo = _lire_photo(photo_brute, nom, avertissements,
                                "accessoires", cache)
        else:
            photo = None
        accessoire = {"nom": nom,
                      "quantite": _quantite_texte(brut.get("quantite")),
                      "usage": _texte(brut.get("usage")), "photo": photo}
        if nom or accessoire["usage"] or accessoire["quantite"] or photo:
            accessoires.append(accessoire)
    if compteur["n"] > PHOTOS_MAX:
        erreurs.append({"champ": "produits", "message":
                        f"Trop de photos : {PHOTOS_MAX} au plus par "
                        "document."})
    sections = []
    for brut in d.get("sections") or []:
        if not isinstance(brut, dict):
            continue
        section = {"titre": _texte(brut.get("titre")),
                   "texte": _texte(brut.get("texte")),
                   "points": _liste_textes(brut.get("points"))}
        if section["titre"] or section["texte"] or section["points"]:
            sections.append(section)
    sources = []
    for source in _liste_textes(d.get("sources")) + [
            p["source"] for p in produits] + [
            p["source"] for option in options for p in option["produits"]]:
        if source and source not in sources:
            sources.append(source)
    contexte, objectifs = _texte(d.get("contexte")), \
        _liste_textes(d.get("objectifs"))
    note_architecture = _texte(architecture.get("note"))
    garantie, validite = _texte(d.get("garantie")), _texte(d.get("validite"))
    texte_garantie = "\n".join(
        ligne for ligne in (
            f"Garantie : {garantie}" if garantie else "",
            f"Validité : {validite}" if validite else "") if ligne)
    valeurs = {
        "titre_fiche": _texte(d.get("titre")),
        "sous_titre": _texte(d.get("sous_titre")),
        "client": _client_nom(d), "site": _texte(d.get("site")),
        "reference_dossier": _texte(d.get("reference_dossier")),
        "date": date_fr(date_doc), "resume": _texte(d.get("resume")),
        "composition_note": _texte(d.get("composition_note")),
        "performances_note": _texte(d.get("performances_note")),
        "architecture_note": note_architecture if departs else "",
    }
    listes = {
        "objectifs": objectifs, "departs": departs,
        "composition": composition, "performances": performances,
        "produits": produits, "options": options,
        "accessoires": accessoires, "sections": sections,
        "contexte_objectifs": [{"titre": "", "texte": contexte,
                                "points": objectifs}]
        if contexte or objectifs else [],
        "architecture_intro": [{
            "titre": "",
            "texte": " → ".join(flux) if flux else (
                note_architecture if not departs else ""),
            "points": [], "flux": bool(flux)}]
        if flux or departs or note_architecture else [],
        "garantie_sections": (
            [{"titre": "Garantie et validité", "texte": texte_garantie,
              "points": []}] if texte_garantie else [])
        + ([{"titre": "", "texte": "Sources : " + " ; ".join(sources),
             "points": [], "note": True}] if sources else []),
    }
    fiche = {"produits": produits, "options": options,
             "comparaison": comparaison,
             "choisir": _texte(d.get("choisir")),
             "accessoires": accessoires, "sections": sections}
    if erreurs and not ctx.get("apercu") and not vierge:
        raise Erreur(" ".join(e["message"] for e in erreurs),
                     erreurs=erreurs)
    return {"valeurs": valeurs, "listes": listes, "fiche": fiche,
            "calcule": None, "date_doc": date_doc,
            "client_nom": _client_nom(d),
            "validation": {"erreurs": erreurs,
                           "avertissements": avertissements}}


# ── lot 18-5 A : contrats, devis de contrat, planning, relevé ──────────────
# Articles communs écrits UNE fois ci-dessous ; chaque variante
# d'équipement ajoute ses articles, ses colonnes, ses lignes
# d'entretien et ses exclusions. Un contrat peut couvrir plusieurs
# types (types_equipements) : aucun article commun en double.
# Dans un texte d'article, {champ} est repris depuis les champs du
# contrat (client, visites_par_an, duree, prix_ttc…) et
# {article:identifiant} / {annexe:identifiant} sont les renvois :
# numérotation et renvois sont recalculés à chaque rendu depuis les
# identifiants stables des articles (données « articles » :
# [{id, titre, texte}], modifiables/déplaçables/retirés par
# l'utilisateur ; sans « articles », les articles ci-dessous sont
# générés et gardés dans les données à la création).
TYPES_EQUIPEMENTS = {
    "onduleurs": {
        "libelle": "onduleurs", "titre": "Contrat de maintenance d'onduleurs",
        "objet": "l'entretien, le dépannage et l'assistance technique des "
                 "onduleurs du Client, pour garder une alimentation "
                 "électrique sûre et une autonomie suffisante",
        "articles": ["arret_autonomie", "batteries"],
        "colonnes": [("puissance", "Puissance", 14),
                     ("batteries", "Batteries (date de pose)", 18)],
        "entretien": [
            "État général, bruits, alarmes et journal des événements",
            "Raccordements, signaux et ventilation",
            "Tensions d'entrée et de sortie, taux de charge",
            "Batteries : état, date de pose et test d'autonomie "
            "(avec l'accord écrit du Client)",
            "Filtre et nettoyage, réglages et mises à jour, test final",
        ],
        "exclusions": ["batteries en fin de vie ou gonflées, sauf si elles "
                       "sont comprises dans le prix"],
    },
    "scanners": {
        "libelle": "scanners", "titre": "Contrat de maintenance de scanners",
        "objet": "l'entretien, le dépannage et l'assistance technique des "
                 "scanners du Client, pour garder une numérisation nette "
                 "et sans bourrage",
        "articles": ["documents_client"],
        "colonnes": [("compteur", "Compteur", 14)],
        "entretien": [
            "Numérisation d'essai avant de commencer",
            "Dépoussiérage, retrait des agrafes, trombones et morceaux "
            "de papier",
            "Vitres, rouleaux, circuit papier et capteurs",
            "Compteur, usure des rouleaux, réglages et mises à jour",
            "Numérisation finale avec l'utilisateur",
        ],
        "exclusions": ["documents abîmés par des agrafes ou trombones "
                       "laissés dans les pages"],
    },
    "photocopieurs": {
        "libelle": "photocopieurs",
        "titre": "Contrat de maintenance de photocopieurs",
        "objet": "l'entretien, le dépannage et l'assistance technique des "
                 "photocopieurs du Client, pour les garder en bon état de "
                 "fonctionnement",
        "articles": [],
        "colonnes": [("compteur", "Compteur", 14)],
        "entretien": [
            "Copie, impression et numérisation d'essai avant de commencer",
            "Nettoyage général et dépoussiérage",
            "Nettoyage du circuit papier et des tambours",
            "Contrôle des rouleaux, des capteurs et des bacs",
            "Réglage de la qualité d'image",
            "Contrôle du réseau, du pilote et des mises à jour",
            "Relevé des compteurs",
            "Test de bon fonctionnement avec l'utilisateur",
        ],
        "exclusions": [],
    },
    "ordinateurs_imprimantes": {
        "libelle": "ordinateurs et imprimantes",
        "titre": "Contrat de maintenance informatique",
        "objet": "l'entretien, le dépannage et l'assistance technique des "
                 "ordinateurs et imprimantes du Client, pour les garder "
                 "en bon état de fonctionnement",
        "articles": ["donnees_sauvegardes", "acces_distance"],
        "colonnes": [("utilisateur", "Utilisateur ou service", 18)],
        "entretien": [
            "Ordinateur : nettoyage, ventilation, disque et mémoire",
            "Ordinateur : mises à jour, antivirus et sauvegarde vérifiée",
            "Ordinateur : réseau, programmes au démarrage, test final",
            "Imprimante : essai, nettoyage, circuit papier et capteurs",
            "Imprimante : tambours, rouleaux, qualité d'image, compteurs",
            "Imprimante : réseau, pilote et mises à jour, test final",
        ],
        "exclusions": ["logiciels métiers et licences, sauf accord écrit",
                       "perte de données sans sauvegarde du Client"],
    },
    "videosurveillance": {
        "libelle": "vidéosurveillance",
        "titre": "Contrat de maintenance de vidéosurveillance",
        "objet": "l'entretien, le dépannage et l'assistance technique du "
                 "système de vidéosurveillance du Client, pour garder des "
                 "images nettes et des enregistrements disponibles",
        "articles": ["images_enregistrees", "mots_de_passe",
                     "limite_service"],
        "colonnes": [("emplacement", "Emplacement", 18)],
        "entretien": [
            "Image de chaque caméra, de jour et en vision de nuit",
            "Nettoyage des objectifs et des dômes, angle et fixation",
            "Câbles, connecteurs, alimentations et ports PoE",
            "Enregistreur : ventilation, disques, date et heure, jours "
            "enregistrés",
            "Relecture d'un enregistrement par caméra, alertes et accès "
            "à distance",
            "Comptes et mises à jour testées, avec l'accord du Client, "
            "puis test final",
        ],
        "exclusions": ["vandalisme, vol, caméra masquée ou déplacée par "
                       "une autre personne",
                       "panne d'internet ou du réseau qui ne dépend pas "
                       "du Prestataire"],
    },
    "autre": {
        "libelle": "autres équipements",
        "titre": "Contrat de maintenance",
        "objet": "l'entretien, le dépannage et l'assistance technique des "
                 "équipements du Client, pour les garder en bon état de "
                 "fonctionnement",
        "articles": [],
        "colonnes": [],
        "entretien": [
            "Essai avant de commencer et état général",
            "Nettoyage et dépoussiérage",
            "Réglages et mises à jour utiles",
            "Test final avec l'utilisateur",
        ],
        "exclusions": [],
    },
}

# Textes communs (maintenance et location partagent ce qui est commun).
_ARTICLES = {
    "objet": ("Objet",
              "Le Prestataire assure {objet}."),
    "equipements_sites": ("Équipements et sites",
              "La liste des équipements et des sites est dans "
              "{annexe:equipements}. Un ajout, un retrait ou un "
              "changement de site se fait par avenant et peut modifier "
              "le prix."),
    "prestations": ("Prestations",
              "Entretien préventif : {visites_par_an} visites par an, "
              "selon le planning de {annexe:planning}. Le travail fait "
              "à chaque visite est dans {annexe:service}.\n"
              "Dépannage : aide par téléphone, puis intervention sur "
              "place si le problème continue.\n"
              "Conseil : aide au choix du matériel et formation des "
              "utilisateurs."),
    "horaires_delais": ("Horaires et délais",
              "Les interventions ont lieu du lundi au vendredi, "
              "{horaires}. Les deux parties peuvent convenir par écrit "
              "d'un autre jour ou d'une autre heure.\n"
              "Les délais d'arrivée sont dans {annexe:service}."),
    "demande_suivi": ("Demande et suivi d'une intervention",
              "Le Client fait sa demande par écrit. En urgence, il peut "
              "téléphoner, puis il confirme par écrit. La demande donne "
              "la date, l'heure, le site, l'équipement et le problème.\n"
              "Les techniciens portent une tenue et un badge. Le Client "
              "vérifie leur identité, puis leur donne accès à "
              "l'équipement.\n"
              "Chaque intervention donne lieu à une fiche avec les "
              "heures, le travail fait et les pièces remplacées. Elle "
              "est signée par le technicien et par le Client."),
    "pieces_consommables": ("Pièces et consommables",
              "La main-d'œuvre et les déplacements prévus au contrat "
              "sont compris dans le prix.\n"
              "Pièces de rechange : {pieces}.\n"
              "Consommables et kits d'entretien : {consommables}."),
    "arret_autonomie": ("Arrêt de l'onduleur et test d'autonomie",
              "Le test d'autonomie peut couper la charge : il se fait "
              "seulement avec l'accord écrit du Client, à un moment "
              "convenu. Le résultat est noté sur la fiche "
              "d'intervention."),
    "batteries": ("Batteries",
              "L'état et la date de pose des batteries sont relevés à "
              "chaque visite. Des batteries en fin de vie sont signalées "
              "par écrit ; leur remplacement se fait {pieces_batteries}."),
    "documents_client": ("Documents du Client",
              "Le Client retire les agrafes et trombones avant de "
              "numériser. Le Prestataire ne lit pas le contenu des "
              "documents et ne garde aucune copie."),
    "donnees_sauvegardes": ("Données et sauvegardes",
              "Le Client garde une sauvegarde à jour de ses données. "
              "Avant un travail qui peut toucher aux données, le "
              "Prestataire prévient le Client et attend son accord "
              "écrit."),
    "acces_distance": ("Accès et prise en main à distance",
              "La prise en main à distance se fait seulement avec "
              "l'accord du Client, pour le temps de l'intervention. "
              "Les mots de passe restent la propriété du Client."),
    "images_enregistrees": ("Images enregistrées",
              "Le Client décide de l'usage des caméras et en reste "
              "responsable. Le Prestataire regarde les images seulement "
              "pour les réglages et les tests ; il ne copie et ne "
              "transmet aucune image sans demande écrite du Client.\n"
              "Durée de conservation demandée par le Client : "
              "{conservation_jours} jours."),
    "mots_de_passe": ("Mots de passe et accès à distance",
              "Les mots de passe d'usine sont changés et les accès "
              "administrateur remis au Client. L'accès à distance du "
              "Prestataire est ouvert seulement avec l'accord du Client "
              "et fermé à la fin du contrat."),
    "limite_service": ("Limite du service",
              "Le système aide à la surveillance, mais ne garantit pas "
              "l'absence de vol ou d'incident. Le Prestataire ne "
              "surveille pas les images en direct. Entre deux visites, "
              "le Client vérifie régulièrement que les caméras "
              "s'affichent et que l'enregistrement fonctionne."),
    "non_couvert": ("Ce qui n'est pas couvert",
              "Ces cas sont facturés à part, après un devis accepté :\n"
              "• accident, foudre, incendie, dégât des eaux ou problème "
              "électrique ;\n"
              "• mauvaise utilisation, négligence, ou déplacement de "
              "l'équipement sans accord ;\n"
              "• réparation faite par une autre société ;\n"
              "• fournitures non prévues par le fabricant ;{exclusions}\n"
              "• équipement qui n'est pas dans {annexe:equipements}.\n"
              "Tarif hors contrat : {tarif_hors_contrat} F CFA TTC par "
              "heure, plus le déplacement."),
    "panne_longue": ("Équipement en panne longue ou hors service",
              "Le Prestataire fait un diagnostic et remet un rapport "
              "qui explique la panne et les solutions.\n"
              "Équipement de remplacement pendant la réparation : "
              "{remplacement}. Il reste la propriété du Prestataire.\n"
              "Le remplacement définitif est à la charge du Client, "
              "après un devis accepté."),
    "obligations_client": ("Obligations du Client",
              "• Donner les informations utiles et l'accès aux "
              "équipements. Un déplacement inutile, par manque d'accès, "
              "peut être facturé.\n"
              "• Utiliser les équipements selon les consignes du "
              "fabricant, avec une prise de terre et loin de la "
              "chaleur.\n"
              "• Ne pas modifier les réglages, et signaler tout "
              "problème sans attendre."),
    "obligations_prestataire": ("Obligations du Prestataire",
              "• Faire le travail dans les règles de l'art, avec un "
              "personnel compétent.\n"
              "• Respecter la loi et déclarer son personnel.\n"
              "• Présenter le planning des visites et noter les "
              "anomalies constatées."),
    "prix": ("Prix",
              "Le prix est de {prix_ttc} F CFA TTC {periode_prix} "
              "({prix_lettres}). Le détail est dans {annexe:prix}.\n"
              "Le prix peut être révisé chaque année, à la hausse ou à "
              "la baisse, si les deux parties sont d'accord. La partie "
              "qui le demande explique ses raisons. Sans accord, le "
              "contrat prend fin sans indemnité."),
    "paiement": ("Paiement",
              "{paiement}\n"
              "Les frais supplémentaires acceptés sont facturés à part."),
    "duree_renouvellement": ("Durée et renouvellement",
              "Le contrat dure {duree}. Il commence le {debut} et se "
              "termine le {fin}.\n"
              "Il se renouvelle ensuite chaque année, sans dépasser "
              "{duree_max} au total.\n"
              "Pour ne pas le renouveler, une partie prévient l'autre "
              "{preavis} avant la fin (au plus tard le "
              "{preavis_limite}), par lettre recommandée avec accusé de "
              "réception ou par lettre remise contre signature."),
    "resiliation": ("Résiliation",
              "Une partie peut résilier le contrat si l'autre ne "
              "respecte pas ses obligations, en cas de faute grave, ou "
              "si une procédure collective est ouverte contre le "
              "Prestataire.\n"
              "La partie qui se plaint envoie d'abord une mise en "
              "demeure qui explique les faits. La résiliation prend "
              "effet quinze (15) jours après, sauf cas de force majeure "
              "prouvé dans ce délai.\n"
              "La résiliation se fait sans indemnité. Chaque partie "
              "garde le droit de demander réparation."),
    "force_majeure": ("Force majeure",
              "Le Prestataire n'est pas responsable d'un retard ou d'un "
              "empêchement dû à un cas de force majeure ou à un conflit "
              "social. Une grève de son propre personnel ou le départ "
              "d'un agent ne sont pas des cas de force majeure."),
    "responsabilite": ("Responsabilité et assurance",
              "Le Prestataire répond des dommages causés par son "
              "personnel pendant les interventions, envers le Client et "
              "envers les tiers. Une assurance de responsabilité civile, "
              "souscrite auprès d'une compagnie solvable, couvre ces "
              "dommages."),
    "confidentialite": ("Confidentialité",
              "Les documents et les informations échangés pendant le "
              "contrat sont confidentiels. Le Prestataire ne les "
              "communique à personne et fait respecter cette règle par "
              "son personnel."),
    "cession": ("Cession et sous-traitance",
              "Le Prestataire ne peut transférer ses droits ou ses "
              "obligations, en tout ou en partie, sans l'accord écrit "
              "du Client."),
    "modification": ("Modification",
              "Toute modification du contrat se fait par un avenant "
              "signé par les deux parties."),
    "droit_litiges": ("Droit applicable et litiges",
              "Le contrat suit le droit ivoirien. Les parties cherchent "
              "d'abord un accord amiable. Sans accord, le litige est "
              "porté devant le tribunal de commerce compétent."),
    "documents_contrat": ("Documents du contrat",
              "Les annexes font partie du contrat et ont la même valeur. "
              "En cas de contradiction, {annexe:service} (niveau de "
              "service) passe avant les autres articles.\n"
              "Chaque partie choisit son siège comme adresse pour tout "
              "ce qui concerne le contrat."),
    # Location avec forfait de copies.
    "objet_location": ("Objet",
              "Le Prestataire loue au Client le photocopieur décrit "
              "dans {annexe:equipements}, l'installe, l'entretient et "
              "le dépanne pendant toute la durée du contrat."),
    "livraison": ("Livraison et mise en service",
              "Le prix comprend la livraison, l'installation, la "
              "configuration, l'ajout des utilisateurs, la formation et "
              "le test de bon fonctionnement.\n"
              "Un procès-verbal de mise en service, signé par les deux "
              "parties, donne la date et les compteurs de départ."),
    "propriete": ("Propriété du matériel",
              "Le photocopieur reste la propriété exclusive du "
              "Prestataire. Le Client ne peut ni le vendre, ni le "
              "prêter, ni le déplacer sans accord écrit.\n"
              "À la fin du contrat, le Client rend le photocopieur avec "
              "ses accessoires. L'usure normale est acceptée."),
    "forfait_compteurs": ("Forfait de copies et compteurs",
              "Le forfait est de {forfait_copies} copies par mois, tous "
              "formats confondus, en noir et en couleur.\n"
              "Les compteurs sont relevés chaque {frequence_releve} sur "
              "une fiche signée par les deux parties.\n"
              "Les copies au-delà du forfait sont facturées aux prix de "
              "{annexe:prix}. Les copies non utilisées {report_copies}."),
    "entretien_location": ("Entretien et dépannage",
              "Entretien préventif : {visites_par_an} visites par an, "
              "selon un planning accepté par les deux parties.\n"
              "Dépannage : aide par téléphone, puis intervention sur "
              "place dans les délais de {annexe:service}.\n"
              "Les pièces, les toners, la main-d'œuvre et les "
              "déplacements sont compris. Le papier {papier}."),
    "horaires": ("Horaires",
              "Les interventions ont lieu du lundi au vendredi, "
              "{horaires}. Les deux parties peuvent convenir par écrit "
              "d'un autre moment."),
    "hors_service_location": ("Photocopieur hors service",
              "Si le photocopieur ne peut plus être réparé, le "
              "Prestataire le remplace par un modèle équivalent "
              "{remplacement}, sans frais pour le Client."),
    "obligations_client_location": ("Obligations du Client",
              "• Donner les informations utiles et l'accès au "
              "photocopieur.\n"
              "• L'utiliser selon les consignes, avec une installation "
              "électrique conforme et une prise de terre.\n"
              "• Signaler sans attendre une panne, un vol ou un "
              "dommage."),
    "obligations_prestataire_location": ("Obligations du Prestataire",
              "• Faire le travail dans les règles de l'art, avec un "
              "personnel compétent.\n"
              "• Respecter la loi et déclarer son personnel."),
}
_ARTICLES_MAINTENANCE = (
    "objet", "equipements_sites", "prestations", "horaires_delais",
    "demande_suivi", "pieces_consommables", "@specifiques", "non_couvert",
    "panne_longue", "obligations_client", "obligations_prestataire",
    "prix", "paiement", "duree_renouvellement", "resiliation",
    "force_majeure", "responsabilite", "confidentialite", "cession",
    "modification", "droit_litiges", "documents_contrat")
_ARTICLES_LOCATION = (
    "objet_location", "livraison", "propriete", "forfait_compteurs",
    "entretien_location", "horaires", "demande_suivi",
    "hors_service_location", "non_couvert",
    "obligations_client_location", "obligations_prestataire_location",
    "prix", "paiement", "duree_renouvellement", "resiliation",
    "force_majeure", "responsabilite", "confidentialite", "cession",
    "modification", "droit_litiges", "documents_contrat")
ANNEXES_CONTRAT = {
    "contrat_maintenance": (("equipements", "Équipements et sites"),
                            ("service", "Niveau de service"),
                            ("prix", "Prix"),
                            ("planning", "Planning")),
    "contrat_location": (("equipements", "Photocopieur"),
                         ("service", "Niveau de service"),
                         ("prix", "Prix")),
}
ETATS_CONTRAT = ("brouillon", "valide", "signe")


def _types_equipements(d):
    """types_equipements (liste) ou type_equipement (un seul), sans
    doublon, ordre gardé. Inconnus rendus à part pour le signaler."""
    bruts = d.get("types_equipements") or d.get("type_equipement") or []
    if isinstance(bruts, str):
        bruts = [b.strip() for b in re.split(r"[,;]", bruts) if b.strip()]
    types, inconnus = [], []
    for brut in bruts if isinstance(bruts, list) else []:
        cle = _cle_registre(brut).replace(" ", "_")
        cle = {"ordinateur_imprimante": "ordinateurs_imprimantes",
               "ordinateurs_et_imprimantes": "ordinateurs_imprimantes",
               "onduleur": "onduleurs", "scanner": "scanners",
               "photocopieur": "photocopieurs", "copieur": "photocopieurs",
               "copieurs": "photocopieurs",
               "video": "videosurveillance"}.get(cle, cle)
        if cle in TYPES_EQUIPEMENTS:
            if cle not in types:
                types.append(cle)
        elif cle:
            inconnus.append(str(brut))
    return types, inconnus


def _types_contrat(type_doc, d):
    """Types du contrat ; une location porte toujours sur un photocopieur."""
    if type_doc == "contrat_location":
        return ["photocopieurs"]
    return _types_equipements(d)[0]


def _entier_champ(d, cle, defaut=None):
    valeur = d.get(cle, defaut)
    if valeur in (None, "") or isinstance(valeur, bool):
        return None
    try:
        return int(_decimal(valeur, cle))
    except Erreur:
        return None


def _articles_bruts(type_doc, d):
    """Articles du contrat : ceux des données s'ils existent (ids
    stables, ordre de l'utilisateur), sinon générés depuis la base
    commune + les variantes (communs une seule fois)."""
    fournis = [] if d.get("_articles_generes") else [
        a for a in d.get("articles") or [] if isinstance(a, dict)]
    if fournis:
        articles = []
        for i, a in enumerate(fournis, 1):
            id_ = _texte(a.get("id")) or f"article-{i}"
            articles.append({"id": id_, "titre": _texte(a.get("titre")),
                             "texte": _texte(a.get("texte"))})
        return articles
    types = _types_contrat(type_doc, d)
    if type_doc == "contrat_location":
        ids = list(_ARTICLES_LOCATION)
    else:
        ids = []
        for id_ in _ARTICLES_MAINTENANCE:
            if id_ == "@specifiques":
                for type_eq in types:
                    for spec in TYPES_EQUIPEMENTS[type_eq]["articles"]:
                        if spec not in ids:
                            ids.append(spec)
            elif id_ not in ids:
                ids.append(id_)
    exclusions = []
    for type_eq in types:
        for exclusion in TYPES_EQUIPEMENTS[type_eq]["exclusions"]:
            if exclusion not in exclusions:
                exclusions.append(exclusion)
    articles = []
    for id_ in ids:
        titre, texte = _ARTICLES[id_]
        if id_ == "non_couvert" and exclusions:
            texte = texte.replace(
                "{exclusions}",
                "".join(f"\n• {e} ;" for e in exclusions))
        else:
            texte = texte.replace("{exclusions}", "")
        articles.append({"id": id_, "titre": titre, "texte": texte})
    return articles


_CHOIX_TEXTES = {
    "pieces": {"comprises": "comprises dans le prix",
               "compris": "comprises dans le prix",
               "sur_devis": "sur devis accepté par le Client",
               "non_comprises": "sur devis accepté par le Client"},
    "consommables": {"compris": "compris dans le prix",
                     "comprises": "compris dans le prix",
                     "sur_devis": "sur devis accepté par le Client",
                     "non_compris": "sur devis accepté par le Client"},
    "remplacement": {"oui": "oui, sous {delai_remplacement}",
                     "non": "non",
                     "accord": "selon accord séparé",
                     "selon_accord": "selon accord séparé"},
}


def _choix_texte(d, cle, defaut=""):
    valeur = _texte(d.get(cle))
    if not valeur:
        return defaut
    return _CHOIX_TEXTES.get(cle, {}).get(
        _cle_registre(valeur).replace(" ", "_"), valeur)


_PAS_PAIEMENT = {"annuel": 12, "semestriel": 6, "trimestriel": 3,
                 "mensuel": 1}
_LIBELLES_PAIEMENT = {"annuel": "Une fois par an",
                      "semestriel": "Deux fois par an",
                      "trimestriel": "Chaque trimestre",
                      "mensuel": "Chaque mois"}


def _genre_paiement(d):
    cle = _cle_registre(d.get("paiement") or "").replace(" ", "_")
    cle = {"une_fois_par_an": "annuel", "deux_fois_par_an": "semestriel",
           "en_echeances": "echeances"}.get(cle, cle)
    if cle in _PAS_PAIEMENT or cle == "echeances":
        return cle
    return "echeances" if not cle and _entier_champ(
        d, "nombre_echeances") else ""


def _libelle_paiement(d):
    genre = _genre_paiement(d)
    if genre == "echeances":
        nombre = _entier_champ(d, "nombre_echeances") or 1
        return f"{nombre} échéance" + ("s" if nombre > 1 else "")
    return _LIBELLES_PAIEMENT.get(genre) or _texte(d.get("paiement"))


def _total_contrat(type_doc, d, calcule):
    """Total dû sur toute la durée : le prix d'une maintenance est « par
    an », celui d'une location couvre déjà toute la durée."""
    duree = _entier_champ(d, "duree_mois") or 12
    if type_doc == "contrat_maintenance" and duree > 12:
        return arrondir_franc(
            decimal.Decimal(calcule["total_ttc"]) * duree / 12)
    return calcule["total_ttc"]


def _plan_echeances(type_doc, d, calcule, debut):
    """Échéances du contrat, aux mêmes moments que l'article Paiement :
    annuel au début de l'année, le reste à la fin de chaque période.
    Paiement écrit librement : aucune date inventée."""
    genre = _genre_paiement(d)
    if not calcule or not genre:
        return []
    duree = _entier_champ(d, "duree_mois") or 12
    total = _total_contrat(type_doc, d, calcule)
    if genre == "echeances":
        nombre = max(1, _entier_champ(d, "nombre_echeances") or 1)
        return echeances(total, nombre, debut=debut,
                         intervalle_mois=max(1, duree // nombre))
    pas = _PAS_PAIEMENT[genre]
    plan = echeances(total, max(1, -(-duree // pas)))
    for i, echeance in enumerate(plan):
        if debut is not None:
            echeance["date"] = (
                ajouter_mois(debut, 12 * i) if genre == "annuel" else
                fin_contrat(debut, min(duree, pas * (i + 1)))).isoformat()
    return plan


def _contexte_articles(type_doc, d, ctx, calcule, debut, fin, numero):
    """Valeurs reprises dans les articles depuis les champs uniques.
    Champ absent : crochet visible « [à compléter : …] », jamais une
    valeur inventée ; la validation le bloque."""
    types = _types_contrat(type_doc, d)
    manquants = []

    def champ(cle, valeur, libelle):
        if valeur in (None, ""):
            manquants.append({"champ": cle,
                              "message": f"{libelle} manquant"})
            return f"[à compléter : {libelle}]"
        return str(valeur)

    visites = _entier_champ(d, "visites_par_an")
    duree = _entier_champ(d, "duree_mois")
    duree_max = _entier_champ(d, "duree_max_mois")
    preavis = _entier_champ(d, "preavis_mois")
    horaires = d.get("horaires")
    if isinstance(horaires, dict):
        horaires = " et ".join(
            f"de {_texte(horaires.get(k))}" for k in ("matin", "apres_midi")
            if _texte(horaires.get(k)))
    horaires = _texte(horaires)
    if horaires and not horaires.startswith("de "):
        horaires = "de " + horaires
    nombre_ech = _entier_champ(d, "nombre_echeances")
    total_ttc = calcule["total_ttc"] if calcule else None
    genre_paiement = _genre_paiement(d)
    if genre_paiement == "annuel":
        paiement = ("Le prix est payé une fois par an, à la date "
                    "d'effet du contrat."
                    if type_doc == "contrat_maintenance"
                    and (duree or 12) <= 12 else
                    "Le prix est payé une fois par an, à la date d'effet "
                    "du contrat puis à chaque date anniversaire.")
    elif genre_paiement == "semestriel":
        paiement = ("Le prix est payé en deux fois par an, à la fin de "
                    "chaque semestre, après le rapport de visite.")
    elif genre_paiement == "trimestriel":
        paiement = "Le prix est payé à la fin de chaque trimestre."
    elif genre_paiement == "mensuel":
        paiement = "Le prix est payé à la fin de chaque mois."
    elif genre_paiement == "echeances":
        nombre_ech = nombre_ech or 1
        if nombre_ech == 1:
            paiement = "Le prix est payé en une fois, à la date d'effet."
        elif duree == nombre_ech * 12:
            paiement = (
                f"Le prix est payé en {nombre_en_lettres(nombre_ech)} "
                f"({nombre_ech}) échéances : la première à la date "
                "d'effet, les suivantes dans les trente (30) jours "
                "après chaque date anniversaire.")
        else:
            paiement = (
                f"Le prix est payé en {nombre_en_lettres(nombre_ech)} "
                f"({nombre_ech}) échéances, aux dates du tableau de "
                "l'annexe « Prix ».")
    else:
        paiement = _texte(d.get("paiement"))
    objet = ""
    if types:
        objet = TYPES_EQUIPEMENTS[types[0]]["objet"] if len(types) == 1 \
            else ("l'entretien, le dépannage et l'assistance technique "
                  "des équipements du Client (" + ", ".join(
                      TYPES_EQUIPEMENTS[t]["libelle"] for t in types)
                  + "), pour les garder en bon état de fonctionnement")
    valeurs = {
        "client": champ("client.nom", _client_nom(d), "nom du client"),
        "reference": numero or "[à compléter : référence]",
        "types_equipements": ", ".join(
            TYPES_EQUIPEMENTS[t]["libelle"] for t in types)
            or champ("types_equipements", "", "type d'équipement"),
        "objet": objet or champ("types_equipements", "",
                                "type d'équipement"),
        "visites_par_an": champ("visites_par_an", visites,
                                "visites par an"),
        "horaires": champ("horaires", horaires, "horaires"),
        "pieces": champ("pieces", _choix_texte(d, "pieces"),
                        "pièces comprises ou sur devis"),
        "pieces_batteries": _choix_texte(d, "pieces")
            or "[à compléter : pièces comprises ou sur devis]",
        "consommables": champ("consommables",
                              _choix_texte(d, "consommables"),
                              "consommables compris ou sur devis"),
        "remplacement": champ(
            "remplacement",
            _choix_texte(d, "remplacement").replace(
                "{delai_remplacement}",
                _texte(d.get("delai_remplacement")) or "48 heures"),
            "équipement de remplacement"),
        "duree": champ("duree_mois",
                       duree_mois_texte(duree) if duree else "",
                       "durée du contrat"),
        "duree_max": champ("duree_max_mois",
                           duree_mois_texte(duree_max) if duree_max else "",
                           "durée maximale"),
        "preavis": champ("preavis_mois",
                         duree_mois_texte(preavis) if preavis else "",
                         "préavis"),
        "debut": champ("debut", date_fr(debut), "date de début"),
        "fin": date_fr(fin) or "[à compléter : date de fin]",
        "preavis_limite": date_fr(
            preavis_limite(debut, duree, preavis))
            if debut and duree and preavis else
            "[à compléter : date limite de préavis]",
        "paiement": champ("paiement", paiement, "mode de paiement"),
        "periode_prix": "par an" if type_doc == "contrat_maintenance"
                        and (duree or 12) >= 12
                        else f"pour {duree_mois_texte(duree)}" if duree
                        else "pour la durée du contrat",
        "prix_ht": formater_montant(calcule["total_ht"]) if calcule
                   else "[à compléter : prix HT]",
        "prix_ttc": formater_montant(total_ttc) if calcule
                    else "[à compléter : prix TTC]",
        "prix_lettres": montant_en_lettres(total_ttc) if calcule
                        else "[à compléter : montant en lettres]",
        "tarif_hors_contrat": champ(
            "tarif_hors_contrat",
            formater_montant(_entier_champ(d, "tarif_hors_contrat"))
            if _entier_champ(d, "tarif_hors_contrat") is not None else "",
            "tarif hors contrat"),
        "forfait_copies": champ(
            "forfait_copies_mois",
            formater_montant(_entier_champ(d, "forfait_copies_mois"))
            if _entier_champ(d, "forfait_copies_mois") is not None else "",
            "forfait de copies par mois"),
        "frequence_releve": _texte(d.get("frequence_releve")) or "mois",
        "report_copies": "sont reportées au mois suivant"
                         if d.get("report_copies") else "ne sont pas "
                         "reportées",
        "papier": "est compris" if d.get("papier_compris")
                  else "n'est pas compris",
        "exclusions": "".join(
            f"\n• {e} ;" for t in types
            for e in TYPES_EQUIPEMENTS[t]["exclusions"]),
        "conservation_jours": champ(
            "conservation_jours", _entier_champ(d, "conservation_jours"),
            "durée de conservation des images (jours)"),
    }
    # Le champ conservation ne concerne que la vidéosurveillance.
    if "videosurveillance" not in types:
        manquants = [m for m in manquants
                     if m["champ"] != "conservation_jours"]
    if type_doc == "contrat_maintenance":
        manquants = [m for m in manquants
                     if m["champ"] != "forfait_copies_mois"]
    else:  # location : ni pièces/consommables en choix, ni type requis
        manquants = [m for m in manquants if m["champ"] not in
                     ("pieces", "consommables", "types_equipements")]
    return valeurs, manquants


_RE_RENVOI = re.compile(r"\{(article|annexe):([a-z0-9_-]+)\}")


def _texte_renvoi(m, rang):
    """« l'annexe 2 » dans la phrase, « L'annexe 2 » en début de phrase ;
    un « l' » déjà écrit devant le renvoi n'est pas doublé."""
    avant = m.string[:m.start()]
    mot = f"{m.group(1)} {rang}"
    if avant.endswith(("l'", "l’", "L'", "L’")):
        return mot
    debut = not avant.strip() or re.search(r"(?:\n|[.!?•]\s*)$", avant)
    return ("L'" if debut else "l'") + mot
_RE_CHAMP_ARTICLE = re.compile(r"\{([a-z_]+)\}")


def _resoudre_articles(type_doc, bruts, valeurs):
    """Numérote les articles et résout renvois et champs. Rend
    (articles affichés, problèmes de renvoi/champ)."""
    rangs = {a["id"]: i for i, a in enumerate(bruts, 1)}
    annexes = {id_: i for i, (id_, _t) in
               enumerate(ANNEXES_CONTRAT.get(type_doc, ()), 1)}
    problemes = []

    def renvoi(m):
        genre, id_ = m.group(1), m.group(2)
        table = rangs if genre == "article" else annexes
        if id_ in table:
            return _texte_renvoi(m, table[id_])
        problemes.append({
            "champ": "articles",
            "message": f"Renvoi vers {genre} « {id_} » retiré ou "
                       "inconnu : corrige le renvoi ou remets l'article."})
        return f"[{genre} introuvable : {id_}]"

    def champ_article(m):
        cle = m.group(1)
        if cle in valeurs:
            return valeurs[cle]
        problemes.append({
            "champ": "articles",
            "message": f"Champ inconnu dans un article : {{{cle}}}."})
        return m.group(0)

    articles = []
    for i, a in enumerate(bruts, 1):
        texte = _RE_CHAMP_ARTICLE.sub(
            champ_article, _RE_RENVOI.sub(renvoi, a["texte"]))
        titre = _RE_CHAMP_ARTICLE.sub(
            champ_article, _RE_RENVOI.sub(renvoi, a["titre"]))
        articles.append({"id": a["id"],
                         "titre": f"Article {i}. {titre}" if titre
                                  else f"Article {i}.",
                         "texte": texte})
    return articles, problemes


def _partie_texte(partie, defauts):
    lignes = []
    for cle in ("nom", "forme", "adresse", "rc", "compte", "telephone",
                "email", "representant"):
        valeur = _texte((partie or {}).get(cle)) or defauts.get(cle, "")
        if valeur:
            lignes.append(("Représenté par " + valeur)
                          if cle == "representant" else valeur)
    return "\n".join(lignes)


def _equipements_lignes(d):
    lignes = []
    for i, e in enumerate(d.get("equipements") or [], 1):
        if not isinstance(e, dict):
            continue
        type_eq = _texte(e.get("type"))
        lignes.append({
            "numero": i, "equipement": _appareil_nom(e),
            "type": TYPES_EQUIPEMENTS.get(type_eq, {}).get(
                "libelle", type_eq),
            "serie": _texte(e.get("serie")), "site": _texte(e.get("site")),
            "annee": _texte(e.get("annee")),
            "puissance": _texte(e.get("puissance")),
            "batteries": _texte(e.get("batteries")),
            "compteur": _texte(e.get("compteur")),
            "utilisateur": _texte(e.get("utilisateur")),
            "emplacement": _texte(e.get("emplacement")),
            "quantite": e.get("quantite", 1)})
    return lignes


def _lignes_prix(d, ctx):
    """Lignes de prix calculées par calculer_devis (visites × quantité
    × prix unitaire pour les contrats). Tolérant en aperçu/vierge."""
    if ctx["vierge"]:
        return None, [{"designation": "", "zone": "", "visites_par_an": "",
                       "quantite": "", "prix_unitaire": "",
                       "total_ht": ""} for _ in range(4)]
    calcule = None
    try:
        calcule = calculer_devis(d.get("lignes") or [], d.get("tva_pct", 18))
    except Erreur:
        if not ctx.get("apercu"):
            raise
    brutes = calcule["lignes"] if calcule else [
        {**l, "total_ht": ""} for l in d.get("lignes") or []
        if isinstance(l, dict)]
    lignes = []
    for ligne in brutes:
        designation = [(_texte(ligne.get("designation")), "gras")]
        if _texte(ligne.get("detail")):
            designation.append((_texte(ligne["detail"]), "gris"))
        lignes.append({
            "designation": designation, "zone": _texte(ligne.get("zone")),
            "visites_par_an": ligne.get("visites_par_an",
                                        ligne.get("visites", "")),
            "quantite": ligne.get("quantite", ""),
            "prix_unitaire": ligne.get("prix_unitaire", ""),
            "total_ht": ligne.get("total_ht", "")})
    return calcule, lignes


def _preparer_contrat(type_doc, d, ctx):
    vierge = ctx["vierge"]
    date_doc = None if vierge else _date_ou_none(
        d.get("debut") or d.get("date"), "date de début du contrat", ctx)
    duree = _entier_champ(d, "duree_mois")
    fin = fin_contrat(date_doc, duree) if date_doc and duree else None
    calcule, lignes = _lignes_prix(d, ctx)
    valeurs_art, manquants = _contexte_articles(
        type_doc, d, ctx, calcule, date_doc, fin, ctx.get("numero"))
    bruts = _articles_bruts(type_doc, {} if vierge else d)
    articles, problemes_renvois = _resoudre_articles(
        type_doc, bruts, valeurs_art)
    types = _types_contrat(type_doc, d)
    equipements = _equipements_lignes(d)
    if vierge:
        equipements = [{"numero": i, "equipement": "", "type": "",
                        "serie": "", "site": "", "annee": "",
                        "puissance": "", "batteries": "", "compteur": "",
                        "utilisateur": "", "emplacement": "",
                        "quantite": ""} for i in range(1, 6)]
    sites = d.get("sites") or []
    sites_texte = ", ".join(
        _texte(s.get("nom") or s.get("ville")) if isinstance(s, dict)
        else _texte(s) for s in sites if _texte(
            s.get("nom") if isinstance(s, dict) else s))
    if not sites_texte:
        sites_texte = ", ".join(sorted({
            e["site"] for e in equipements if e["site"]}))
    quantite_eq = sum(_entier_champ(e, "quantite", 1) or 1
                      for e in d.get("equipements") or []
                      if isinstance(e, dict))
    equipements_resume = ""
    if quantite_eq:
        equipements_resume = f"{quantite_eq} " + (
            ", ".join(TYPES_EQUIPEMENTS[t]["libelle"] for t in types)
            or "équipement(s)")
    normaliser_donnees(d)
    lignes_delais = [{"lieu": _texte(x.get("lieu")),
                      "delai": _texte(x.get("delai"))}
                     for x in d.get("delais") or [] if isinstance(x, dict)] \
        or [{"lieu": lieu, "delai": ""} for lieu in
            ("Abidjan", "Villes proches", "Autres villes")]
    entretien = []
    for type_eq in types or (["autre"] if vierge else []):
        for travail in TYPES_EQUIPEMENTS[type_eq]["entretien"]:
            entretien.append({
                "numero": len(entretien) + 1,
                "type": TYPES_EQUIPEMENTS[type_eq]["libelle"].capitalize(),
                "travail": travail})
    contacts = [{"niveau": _texte(c.get("niveau")),
                 "quand": _texte(c.get("quand")),
                 "contact": _texte(c.get("contact")),
                 "telephone": _texte(c.get("telephone")
                                     or c.get("email"))}
                for c in d.get("contacts") or []
                if isinstance(c, dict)]
    # Échéances : fournies (contrôlées) ou calculées, somme exacte.
    echeances_calculees = [] if vierge else _plan_echeances(
        type_doc, d, calcule, date_doc)
    echeances_affichees = []
    fournies = [e for e in d.get("echeances") or []
                if isinstance(e, dict) and not e.get("calculee")]
    for i, e in enumerate(fournies or echeances_calculees, 1):
        jour = None
        if e.get("date"):
            jour = _date_ou_none(e["date"], "date d'échéance", ctx)
        echeances_affichees.append({
            "numero": i, "date": date_fr(jour),
            "montant": e.get("montant", "")})
    visites = []
    for v in d.get("visites") or []:
        if not isinstance(v, dict):
            continue
        jour = _date_ou_none(v["date"], "date de visite", ctx) \
            if v.get("date") else None
        visites.append({"date": date_fr(jour) or _texte(v.get("periode")),
                        "site": _texte(v.get("site")),
                        "objet": _texte(v.get("objet"))})
    reglages = ctx["reglages"]
    client = d.get("client") if isinstance(d.get("client"), dict) else {}
    prestataire = d.get("prestataire") \
        if isinstance(d.get("prestataire"), dict) else {}
    parties = [{
        "client": _partie_texte(client, {}),
        "prestataire": _partie_texte(prestataire, {
            "nom": reglages["societe"]["nom"],
            "adresse": reglages["societe"]["adresse"],
            "rc": reglages["societe"]["rc"],
            "compte": reglages["societe"]["compte"],
            "telephone": reglages["societe"]["telephone"],
            "email": reglages["service"]["email"],
            "representant": reglages["responsable"]["nom"]}),
    }]
    equipement_loc = d.get("equipement") \
        if isinstance(d.get("equipement"), dict) else {}
    caracteristiques = [
        {"caracteristique": libelle, "detail": _texte(
            equipement_loc.get(cle))}
        for cle, libelle in (
            ("nom", "Marque et modèle"), ("serie", "N° de série"),
            ("site", "Site"), ("fonctions", "Fonctions"),
            ("formats", "Formats et couleur"), ("vitesse", "Vitesse"),
            ("bacs", "Bacs papier"), ("accessoires", "Accessoires"),
            ("compteurs_depart", "Compteurs au départ"))
        if _texte(equipement_loc.get(cle)) or vierge]
    prix_copies = []
    brut_copies = d.get("prix_copies") or {}
    if isinstance(brut_copies, dict):
        for format_, prix in brut_copies.items():
            if isinstance(prix, dict):
                prix_copies.append({
                    "format": _texte(format_),
                    "noir": prix.get("noir", ""),
                    "couleur": prix.get("couleur", "")})
    elif isinstance(brut_copies, list):
        prix_copies = [{"format": _texte(x.get("format")),
                        "noir": x.get("noir", ""),
                        "couleur": x.get("couleur", "")}
                       for x in brut_copies if isinstance(x, dict)]
    annexes = ANNEXES_CONTRAT[type_doc]
    valeurs = {
        "sous_titre": _texte(d.get("objet")) or (
            "Entretien préventif, dépannage et assistance"
            if type_doc == "contrat_maintenance" else
            "Location de photocopieur avec forfait de copies"),
        "reference": ctx.get("numero") or "",
        "client": _client_nom(d),
        "equipements_resume": equipements_resume,
        "sites_resume": sites_texte,
        "visites_info": (f"{valeurs_art['visites_par_an']} par an"
                         if not vierge else ""),
        "duree_info": duree_mois_texte(duree) if duree else "",
        "prix_info": (f"{valeurs_art['prix_ttc']} F CFA TTC"
                      if calcule else ""),
        "paiement_info": _libelle_paiement(d),
        "forfait_info": (f"{valeurs_art['forfait_copies']} copies par mois"
                         if _entier_champ(d, "forfait_copies_mois")
                         else ""),
        "etat_info": {"brouillon": "Brouillon", "valide": "Validé",
                      "signe": "Signé"}.get(
                          _etat_contrat(d), ""),
        "avenant_info": (f"Avenant au contrat {_texte(d.get('avenant_de'))}"
                         if _texte(d.get("avenant_de")) else ""),
        "fait_a": ("Fait en deux exemplaires originaux.\nÀ "
                   + (_texte(d.get("lieu_signature")) or "Abidjan")
                   + ", le " + (date_fr(_date_ou_none(
                       d["date_signature"], "date de signature", ctx))
                       if not vierge and d.get("date_signature")
                       else "____ / ____ / ________")),
    }
    for i, (_id, titre) in enumerate(annexes, 1):
        valeurs[f"annexe_{i}"] = f"Annexe {i}. {titre}"
    validation = {"erreurs": [], "problemes": [], "avertissements": []}
    if not vierge and not ctx.get("exemple"):
        validation = valider_contrat(type_doc, d)
    prepare = {
        "valeurs": valeurs,
        "listes": {"parties": parties, "articles": articles,
                   "equipements": equipements, "delais": lignes_delais,
                   "entretien": entretien, "contacts": contacts,
                   "lignes": lignes, "echeances": echeances_affichees,
                   "visites": visites,
                   "caracteristiques": caracteristiques,
                   "prix_copies": prix_copies},
        "calcule": ({**calcule, "echeances": echeances_calculees,
                     "debut": date_doc.isoformat() if date_doc else "",
                     "fin": fin.isoformat() if fin else "",
                     "preavis_limite": valeurs_art["preavis_limite"]}
                    if calcule else None),
        "date_doc": date_doc, "client_nom": _client_nom(d),
        "validation": validation, "valeurs_articles": valeurs_art,
        "problemes_renvois": problemes_renvois,
        "champs_manquants": manquants,
    }
    return prepare


def _preparer_contrat_maintenance(d, ctx):
    return _preparer_contrat("contrat_maintenance", d, ctx)


def _preparer_contrat_location(d, ctx):
    return _preparer_contrat("contrat_location", d, ctx)


def _preparer_devis_contrat(d, ctx):
    """Devis de contrat : même moteur que le devis, lignes
    visites × quantité × prix unitaire (calculer_devis)."""
    prepare = _preparer_devis(d, ctx)
    calcule, lignes = _lignes_prix(d, ctx)
    prepare["listes"]["lignes"] = lignes
    if calcule:
        prepare["calcule"] = calcule
    duree = _entier_champ(d, "duree_mois")
    types, _ = _types_equipements(d)
    prepare["valeurs"].update({
        "duree_info": duree_mois_texte(duree) if duree else "",
        "visites_info": (f"{_entier_champ(d, 'visites_par_an')} par an"
                         if _entier_champ(d, "visites_par_an") else ""),
        "types_info": ", ".join(TYPES_EQUIPEMENTS[t]["libelle"]
                                for t in types),
    })
    compris = [_texte(x) for x in d.get("compris") or [] if _texte(x)]
    sur_devis = [_texte(x) for x in d.get("sur_devis") or [] if _texte(x)]
    if not compris and not ctx["vierge"]:
        compris = ["Visites d'entretien préventif",
                   "Dépannage et main-d'œuvre", "Mises à jour et réglages",
                   "Déplacements prévus au contrat"]
        if _choix_texte(d, "pieces").startswith("comprises"):
            compris.append("Pièces de rechange")
        if _choix_texte(d, "consommables").startswith("compris"):
            compris.append("Consommables et kits d'entretien")
    if not sur_devis and not ctx["vierge"]:
        sur_devis = ["Interventions les jours fériés",
                     "Équipements hors de la liste"]
        if not _choix_texte(d, "pieces").startswith("comprises"):
            sur_devis.insert(0, "Pièces de rechange")
        if not _choix_texte(d, "consommables").startswith("compris"):
            sur_devis.insert(1, "Consommables et kits d'entretien")
    prepare["listes"]["compris"] = compris
    prepare["listes"]["sur_devis"] = sur_devis
    prepare["validation"] = {"erreurs": [], "problemes": [], "avertissements": []} \
        if ctx["vierge"] or ctx.get("exemple") \
        else valider_contrat("devis_contrat", d)
    return prepare


_MOIS_COURTS = ("Jan", "Fév", "Mar", "Avr", "Mai", "Juin", "Juil",
                "Aoû", "Sep", "Oct", "Nov", "Déc")


def _site_mois(site):
    """12 cellules mois d'un site de planning : champ mois
    {1: "3", 4: "4-5"} ou mois_1…mois_12, ou visites datées."""
    cellules = [""] * 12
    mois = site.get("mois") if isinstance(site.get("mois"), dict) else {}
    for i in range(12):
        valeur = mois.get(str(i + 1), mois.get(i + 1,
                                               site.get(f"mois_{i + 1}")))
        if valeur not in (None, ""):
            cellules[i] = _texte(valeur)
    for visite in site.get("visites") or []:
        if not isinstance(visite, dict):
            continue
        jour = None
        if visite.get("date"):
            try:
                jour = analyser_date(visite["date"], "date de visite")
            except Erreur:
                jour = None
        if jour:
            texte = str(jour.day)
            rang = jour.month - 1
        elif visite.get("mois"):
            rang = int(visite["mois"]) - 1
            texte = _texte(visite.get("jour") or visite.get("periode"))
        else:
            continue
        if 0 <= rang < 12 and texte:
            cellules[rang] = (cellules[rang] + ", " + texte).strip(", ") \
                if cellules[rang] else texte
    return cellules


def _nombre_visites(cellules):
    """« 4 » ou « 8-12 » = une visite ; « 3, 17 » = deux."""
    return sum(len([m for m in re.split(r"[,;]", c) if m.strip()])
               for c in cellules if c)


def _preparer_planning(d, ctx):
    vierge = ctx["vierge"]
    annee = _entier_champ(d, "annee") or (
        analyser_date(d["date"], "date").year if d.get("date")
        and not vierge else datetime.date.today().year)
    date_doc = datetime.date(annee, 1, 1)
    normaliser_donnees(d)
    lignes, total_visites, totaux_qte = [], 0, {}
    for i, site in enumerate(d.get("sites") or [], 1):
        if not isinstance(site, dict):
            continue
        cellules = _site_mois(site)
        visites = _nombre_visites(cellules)
        total_visites += visites
        quantites = _quantites_site(site)
        for cle, valeur in quantites.items():
            totaux_qte[cle] = totaux_qte.get(cle, 0) + valeur
        ligne = {"numero": i, "zone": _texte(site.get("zone")),
                 "site": _texte(site.get("nom") or site.get("site")),
                 "equipements": " · ".join(
                     f"{cle}\u00a0{valeur}" for cle, valeur in quantites.items())
                     or _texte(site.get("quantites")),
                 "visites": visites}
        for rang, cellule in enumerate(cellules, 1):
            ligne[f"mois_{rang}"] = cellule
        lignes.append(ligne)
    if vierge:
        lignes = [{"numero": i, "zone": "", "site": "", "equipements": "",
                   "visites": "",
                   **{f"mois_{r}": "" for r in range(1, 13)}}
                  for i in range(1, 6)]
    elif lignes:
        total = {"numero": "", "zone": "", "site": "Total",
                 "equipements": " · ".join(
                     f"{cle}\u00a0{valeur}" for cle, valeur in totaux_qte.items()),
                 "visites": total_visites}
        for rang in range(1, 13):
            total[f"mois_{rang}"] = ""
        lignes.append(total)
    notes = [{"travail": _texte(d.get("travail")) or (
                  "Contrôle avant intervention, nettoyage complet, "
                  "réglages, mises à jour, réponse aux problèmes "
                  "signalés, test de bon fonctionnement."),
              "bilan": _texte(d.get("bilan")),
              "a_savoir": _texte(d.get("a_savoir")) or (
                  "Les nombres sont les jours du mois. Une date peut "
                  "changer, avec l'accord des deux parties.")}]
    valeurs = {
        "sous_titre": _texte(d.get("objet"))
                      or f"Janvier à décembre {annee}",
        "client": _client_nom(d), "contrat": _texte(d.get("contrat")),
        "visites_info": (f"{_entier_champ(d, 'visites_par_an')} par an "
                         "et par site"
                         if _entier_champ(d, "visites_par_an") else ""),
        "responsable": _texte(d.get("responsable"))
                       or ctx["reglages"]["responsable"]["nom"],
        "annee_info": str(annee),
    }
    return {"valeurs": valeurs,
            "listes": {"sites": lignes, "notes": notes},
            "calcule": {"annee": annee, "total_visites": total_visites,
                        "quantites": totaux_qte},
            "date_doc": date_doc, "client_nom": _client_nom(d),
            "validation": {"erreurs": [], "problemes": [], "avertissements": []}
            if vierge or ctx.get("exemple") else valider_planning(d),
            "orientation": "paysage"}


def _preparer_releve(d, ctx):
    vierge = ctx["vierge"]
    date_doc = None if vierge else _date_ou_none(
        d.get("date") or d.get("date_releve"), "date du relevé", ctx)
    compteurs, total_copies, problemes = [], 0, []
    for c in d.get("compteurs") or []:
        if not isinstance(c, dict):
            continue
        ancien = _entier_champ(c, "ancien")
        nouveau = _entier_champ(c, "nouveau")
        choix = _cle_registre(c.get("choix_compteur") or c.get("choix")
                              or d.get("choix_compteur")
                              or d.get("choix") or "").replace(" ", "_")
        copies = ""
        if ancien is not None and nouveau is not None:
            if nouveau >= ancien:
                copies = nouveau - ancien
            elif choix in ("remplace", "compteur_remplace", "remis_a_zero",
                           "remis_zero"):
                # Compteur remplacé ou remis à zéro : les copies sont
                # celles du nouveau compteur depuis zéro.
                copies = nouveau
            else:
                problemes.append({
                    "champ": f"compteurs.{len(compteurs)}.choix_compteur",
                    "message": f"Compteur « {_texte(c.get('compteur'))} » : "
                               "nouveau relevé plus petit que l'ancien. "
                               "Choisis « Compteur remplacé » ou « Remis à "
                               "zéro » (choix_compteur : remplace ou "
                               "remis_a_zero)."})
            total_copies += copies or 0
        compteurs.append({"compteur": _texte(c.get("compteur")),
                          "ancien": ancien if ancien is not None else "",
                          "nouveau": nouveau if nouveau is not None else "",
                          "copies": copies})
    if vierge:
        compteurs = [{"compteur": nom, "ancien": "", "nouveau": "",
                      "copies": ""} for nom in
                     ("Noir A4", "Couleur A4", "Noir A3", "Couleur A3")]
    forfait = _entier_champ(d, "forfait_copies_mois",
                            _entier_champ(d, "forfait"))
    depassement = max(0, total_copies - forfait) \
        if forfait is not None and compteurs and not vierge else ""
    resume = [{"libelle": "Total des copies", "valeur": total_copies
               if not vierge else ""}]
    if forfait is not None or vierge:
        resume.append({"libelle": "Forfait du mois",
                       "valeur": forfait if forfait is not None else ""})
        resume.append({"libelle": "Au-delà du forfait",
                       "valeur": depassement})
    equipement = d.get("equipement") \
        if isinstance(d.get("equipement"), dict) else {}
    valeurs = {
        "sous_titre": _texte(d.get("objet")) or "Photocopieur en location",
        "client": _client_nom(d), "date_releve": date_fr(date_doc),
        "site": _texte(d.get("site")), "periode": _texte(d.get("periode")),
        "contact": _contact_client(
            d.get("client") if isinstance(d.get("client"), dict) else {}, d),
        "contrat": _texte(d.get("contrat")),
        "equipement_info": _appareil_nom(equipement)
                           or _texte(d.get("equipement_nom")),
        "serie": _texte(equipement.get("serie") or d.get("serie")),
        "etat_info": _texte(d.get("etat_contrat") or d.get("etat")),
        "observations": _texte(d.get("observations")),
    }
    etat = [{"etat": valeurs["etat_info"],
             "detail": _texte(d.get("etat_detail"))}] \
        if valeurs["etat_info"] or d.get("etat_detail") else []
    return {"valeurs": valeurs,
            "listes": {"compteurs": compteurs, "resume_releve": resume,
                       "etat_releve": etat},
            "calcule": {"total_copies": total_copies,
                        "forfait": forfait, "depassement": depassement},
            "date_doc": date_doc, "client_nom": _client_nom(d),
            "validation": {"erreurs": problemes, "problemes": problemes, "avertissements": []}}


# ── contrôles avant validation (lot 18-5 A §3) ─────────────────────────────
def _problemes_crochets(donnees, chemin=""):
    """Tout champ entre crochets restant, avec son chemin."""
    problemes = []
    if isinstance(donnees, dict):
        for cle, valeur in donnees.items():
            if cle in ("id", "_signature", "_cachet"):
                continue
            problemes += _problemes_crochets(
                valeur, f"{chemin}.{cle}" if chemin else cle)
    elif isinstance(donnees, list):
        for i, valeur in enumerate(donnees):
            problemes += _problemes_crochets(valeur, f"{chemin}.{i}")
    elif isinstance(donnees, str) and re.search(r"\[[^\]]+\]", donnees):
        problemes.append({
            "champ": chemin,
            "message": f"Champ entre crochets restant ({chemin}) : "
                       f"« {donnees[:80]} »."})
    return problemes


def _feries_agenda():
    """Jours fériés que l'utilisateur a notés dans l'agenda (« férié »
    dans le titre) : dates exactes, et (mois, jour) s'ils reviennent
    chaque année. Aucune liste de jours fériés dans le code."""
    exacts, annuels = set(), set()
    try:
        import agenda as module_agenda
        elements, _ = module_agenda._magasin_brut(dossier_donnees())
        for element in elements:
            if "ferie" not in _cle_registre(element.get("titre")):
                continue
            jour = datetime.date.fromisoformat(str(element["debut"])[:10])
            if (element.get("repetition") or {}).get("frequence") == "annee":
                annuels.add((jour.month, jour.day))
            else:
                exacts.add(jour)
    except Exception:
        return set(), set()          # simple avertissement : jamais bloquant
    return exacts, annuels


def _avertissements_visites(dates, jours_feries):
    avertissements = []
    feries, annuels = _feries_agenda()
    for jour in jours_feries or []:
        try:
            feries.add(analyser_date(jour, "jour férié"))
        except Erreur:
            continue
    for jour in dates:
        if jour.weekday() == 6:
            avertissements.append({
                "champ": "visites",
                "message": f"Visite un dimanche : {date_fr(jour)} "
                           "(avertissement seulement)."})
        if jour in feries or (jour.month, jour.day) in annuels:
            avertissements.append({
                "champ": "visites",
                "message": f"Visite un jour férié noté : {date_fr(jour)} "
                           "(avertissement seulement)."})
    return avertissements


def _dates_visites(d):
    dates = []
    for v in d.get("visites") or []:
        if isinstance(v, dict) and v.get("date"):
            try:
                dates.append(analyser_date(v["date"], "date de visite"))
            except Erreur:
                continue
    return dates


def valider_contrat(type_doc, d):
    """Contrôles du code avant de valider un contrat (ou un devis de
    contrat) : rend {"problemes": [{champ, message}],
    "avertissements": [...]}. Un problème bloque la validation ;
    le brouillon s'enregistre toujours. Ne modifie rien."""
    problemes, avertissements = [], []
    d = normaliser_donnees(copy.deepcopy(d or {}))
    problemes += _problemes_crochets(d)
    types, inconnus = _types_equipements(d)
    for inconnu in inconnus:
        problemes.append({"champ": "types_equipements",
                          "message": f"Type d'équipement inconnu : "
                                     f"« {inconnu} » ({', '.join(TYPES_EQUIPEMENTS)})."})
    etat = _etat_contrat(d)
    if type_doc in ("contrat_maintenance", "contrat_location") \
            and etat not in ETATS_CONTRAT:
        problemes.append({"champ": "etat_contrat",
                          "message": "État inconnu : brouillon, valide "
                                     "ou signe."})
    # Totaux : recalculés par calculer_devis, jamais crus sur parole.
    calcule = None
    lignes = [l for l in d.get("lignes") or [] if isinstance(l, dict)]
    if lignes:
        try:
            calcule = calculer_devis(lignes, d.get("tva_pct", 18))
        except Erreur as e:
            problemes.append({"champ": "lignes", "message": str(e)})
    if calcule:
        for i, (brute, calculee) in enumerate(
                zip(lignes, calcule["lignes"]), 1):
            if brute.get("total_ht") not in (None, "") \
                    and _entier_champ(brute, "total_ht") \
                    != calculee["total_ht"]:
                problemes.append({
                    "champ": f"lignes.{i - 1}.total_ht",
                    "message": f"Ligne {i} : total HT fourni "
                               f"({brute['total_ht']}) différent du total "
                               f"calculé ({calculee['total_ht']})."})
        declares = (("total_ht_declare", calcule["total_ht"], "total HT"),
                    ("montant_tva_declare", calcule["montant_tva"], "TVA"),
                    ("prix_ttc_declare", calcule["total_ttc"], "total TTC"),
                    ("prix_annuel_ttc", calcule["total_ttc"], "prix TTC"),
                    ("prix_total_ttc", calcule["total_ttc"], "prix TTC"))
        for cle, attendu, libelle in declares:
            if d.get(cle) not in (None, "") \
                    and _entier_champ(d, cle) != attendu:
                problemes.append({
                    "champ": cle,
                    "message": f"Le {libelle} déclaré ({d[cle]}) ne "
                               f"concorde pas avec le calcul ({attendu})."})
        lettres = _texte(d.get("montant_lettres_declare"))
        if lettres and _cle_registre(lettres) != _cle_registre(
                montant_en_lettres(calcule["total_ttc"])):
            problemes.append({
                "champ": "montant_lettres_declare",
                "message": "Le montant en lettres déclaré ne concorde "
                           "pas avec le total TTC calculé : "
                           + montant_en_lettres(calcule["total_ttc"])})
        fournies = [e for e in d.get("echeances") or []
                    if isinstance(e, dict) and not e.get("calculee")]
        if fournies:
            somme = sum(_entier_champ(e, "montant") or 0 for e in fournies)
            attendu = _total_contrat(type_doc, d, calcule)
            if somme != attendu:
                problemes.append({
                    "champ": "echeances",
                    "message": f"Somme des échéances ({somme}) différente "
                               f"du total TTC ({attendu}) : "
                               "la dernière échéance reçoit la "
                               "différence d'arrondi."})
    if type_doc == "devis_contrat":
        visites = _entier_champ(d, "visites_par_an")
        for i, ligne in enumerate(lignes, 1):
            lv = _entier_champ(ligne, "visites_par_an",
                               _entier_champ(ligne, "visites"))
            if visites and lv and lv != visites:
                problemes.append({
                    "champ": f"lignes.{i - 1}.visites_par_an",
                    "message": f"Ligne {i} : {lv} visites par an, contre "
                               f"{visites} dans le champ visites_par_an."})
        return {"erreurs": problemes, "problemes": problemes,
            "avertissements": avertissements}
    # Contrats : champs essentiels (crochets visibles sinon).
    debut = None
    if d.get("debut") or d.get("date"):
        try:
            debut = analyser_date(d.get("debut") or d.get("date"), "début")
        except Erreur as e:
            problemes.append({"champ": "debut", "message": str(e)})
    duree = _entier_champ(d, "duree_mois")
    duree_max = _entier_champ(d, "duree_max_mois")
    preavis = _entier_champ(d, "preavis_mois")
    visites = _entier_champ(d, "visites_par_an")
    fin = fin_contrat(debut, duree) if debut and duree else None
    valeurs_art, manquants = _contexte_articles(
        type_doc, d, {}, calcule, debut, fin, d.get("numero"))
    for manquant in manquants:
        if not any(p["champ"] == manquant["champ"] for p in problemes):
            problemes.append(manquant)
    if not lignes:
        problemes.append({"champ": "lignes",
                          "message": "Aucune ligne de prix (annexe prix)."})
    if duree and duree_max and duree_max < duree:
        problemes.append({"champ": "duree_max_mois",
                          "message": "Durée maximale plus courte que la "
                                     "durée du contrat."})
    if duree and preavis and preavis > duree:
        problemes.append({"champ": "preavis_mois",
                          "message": "Préavis plus long que la durée du "
                                     "contrat."})
    if type_doc == "contrat_location" \
            and _entier_champ(d, "forfait_copies_mois") is None:
        problemes.append({"champ": "forfait_copies_mois",
                          "message": "Forfait de copies par mois manquant."})
    # Articles : ids uniques, renvois, visites écrites en toutes lettres
    # chiffres dans un article modifié à la main.
    bruts = _articles_bruts(type_doc, d)
    ids = [a["id"] for a in bruts]
    if len(set(ids)) != len(ids):
        problemes.append({"champ": "articles",
                          "message": "Deux articles portent le même "
                                     "identifiant."})
    _articles, problemes_renvois = _resoudre_articles(
        type_doc, bruts, valeurs_art)
    problemes += problemes_renvois
    if visites:
        for a in bruts:
            for m in re.finditer(r"(\d+)\s*visites?\s+par an", a["texte"]):
                if int(m.group(1)) != visites:
                    problemes.append({
                        "champ": "articles",
                        "message": f"Article « {a['titre']} » : "
                                   f"{m.group(1)} visites par an, contre "
                                   f"{visites} dans le champ "
                                   "visites_par_an."})
        for i, ligne in enumerate(lignes, 1):
            lv = _entier_champ(ligne, "visites_par_an",
                               _entier_champ(ligne, "visites"))
            if lv and lv != visites:
                problemes.append({
                    "champ": f"lignes.{i - 1}.visites_par_an",
                    "message": f"Ligne de prix {i} : {lv} visites par "
                               f"an, contre {visites} dans l'article "
                               "des prestations."})
    # Visites du planning joint : nombre par site, mois, durée.
    visites_liste = [v for v in d.get("visites") or []
                     if isinstance(v, dict)]
    if visites and visites_liste:
        par_site = {}
        for v in visites_liste:
            par_site[_texte(v.get("site"))] = \
                par_site.get(_texte(v.get("site")), 0) + 1
        annees = max(1, round((duree or 12) / 12))
        for site, nombre in par_site.items():
            # Planning de la première année seule, ou de toute la durée.
            if nombre not in (visites, visites * annees):
                problemes.append({
                    "champ": "visites",
                    "message": f"Planning : {nombre} visite(s) pour "
                               f"« {site or 'site non nommé'} », contre "
                               f"{visites * annees} attendues "
                               f"({visites} par an)."})
    if visites and not visites_liste \
            and type_doc == "contrat_maintenance":
        avertissements.append({
            "champ": "visites",
            "message": "Aucune date de visite dans le contrat : joins le "
                       "document « Planning annuel »."})
    for v in visites_liste:
        if not v.get("date"):
            continue
        try:
            jour = analyser_date(v["date"], "date de visite")
        except Erreur as e:
            problemes.append({"champ": "visites", "message": str(e)})
            continue
        if v.get("mois") and int(v["mois"]) != jour.month:
            problemes.append({
                "champ": "visites",
                "message": f"Visite du {date_fr(jour)} rangée dans le "
                           f"mois {v['mois']} du planning."})
        if debut and fin and not debut <= jour <= fin:
            problemes.append({
                "champ": "visites",
                "message": f"Visite du {date_fr(jour)} hors de la durée "
                           f"du contrat ({date_fr(debut)} au "
                           f"{date_fr(fin)})."})
    avertissements += _avertissements_visites(
        _dates_visites(d), d.get("jours_feries"))
    # Quantités : équipements, lignes de prix typées, planning, déclaré.
    equipements = [e for e in d.get("equipements") or []
                   if isinstance(e, dict)]
    qte_eq = sum(_entier_champ(e, "quantite", 1) or 1 for e in equipements)
    declaree = _entier_champ(d, "quantite_equipements")
    if declaree is not None and equipements and declaree != qte_eq:
        problemes.append({
            "champ": "quantite_equipements",
            "message": f"Quantité déclarée ({declaree}) différente de la "
                       f"liste des équipements ({qte_eq})."})
    lignes_typees = [l for l in lignes if l.get("type_equipement")]
    if lignes_typees and equipements:
        qte_lignes = sum(_entier_champ(l, "quantite", 1) or 1
                         for l in lignes_typees)
        if qte_lignes != qte_eq:
            problemes.append({
                "champ": "lignes",
                "message": f"Quantités des lignes de prix typées "
                           f"({qte_lignes}) différentes de la liste des "
                           f"équipements ({qte_eq})."})
    sites = [s for s in d.get("sites") or [] if isinstance(s, dict)]
    qte_planning = sum(sum(_quantites_site(s).values()) for s in sites)
    if qte_planning and equipements and qte_planning != qte_eq:
        problemes.append({
            "champ": "sites",
            "message": f"Quantités du planning ({qte_planning}) "
                       f"différentes de la liste des équipements "
                       f"({qte_eq})."})
    return {"erreurs": problemes, "problemes": problemes,
            "avertissements": avertissements}


def valider_planning(d):
    """Contrôles du planning annuel : visites par site, quantités,
    dimanche/jour férié noté (avertissement seulement)."""
    d = normaliser_donnees(copy.deepcopy(d or {}))
    problemes = _problemes_crochets(d)
    avertissements = []
    visites = _entier_champ(d, "visites_par_an")
    annee = _entier_champ(d, "annee") or datetime.date.today().year
    for site in d.get("sites") or []:
        if not isinstance(site, dict):
            continue
        cellules = _site_mois(site)
        nombre = _nombre_visites(cellules)
        if visites and nombre != visites:
            problemes.append({
                "champ": "sites",
                "message": f"Site « {_texte(site.get('nom') or site.get('site'))} » : "
                           f"{nombre} visite(s) dans l'année, contre "
                           f"{visites} par an."})
        dates = []
        for rang, cellule in enumerate(cellules, 1):
            for m in re.finditer(r"(?:^|[,;])\s*(\d{1,2})", cellule or ""):
                try:
                    dates.append(datetime.date(annee, rang,
                                               int(m.group(1))))
                except ValueError:
                    problemes.append({
                        "champ": "sites",
                        "message": f"Site « {_texte(site.get('nom') or site.get('site'))} » : "
                                   f"jour impossible en "
                                   f"{_MOIS_COURTS[rang - 1]} "
                                   f"« {cellule} »."})
        avertissements += _avertissements_visites(
            dates, d.get("jours_feries"))
    return {"erreurs": problemes, "problemes": problemes,
            "avertissements": avertissements}


def _contrat_reserve(donnees, ancien, notes):
    """SAM (sans la clé de l'écran) prépare des brouillons : valider ou
    signer reste un clic de l'utilisateur, et un article ne change
    qu'après sa carte d'accord."""
    if _preuve_appli():
        return
    if donnees["etat_contrat"] != "brouillon":
        donnees["etat_contrat"] = "brouillon"
        notes.append("Contrat laissé en brouillon : c'est l'utilisateur "
                     "qui le valide ou le signe, dans Documents.")
    if donnees.get("articles") and \
            donnees["articles"] != ancien.get("articles") \
            and not _accord_sam("accord-articles"):
        for cle in ("articles", "_articles_generes"):
            donnees.pop(cle, None)
            if ancien.get(cle):
                donnees[cle] = copy.deepcopy(ancien[cle])
        notes.append("Articles inchangés : l'accord de l'utilisateur "
                     "manque pour les modifier.")


def _etat_contrat(donnees):
    etat = _cle_registre((donnees or {}).get("etat_contrat")
                         or (donnees or {}).get("etat") or "")
    return {"validee": "valide", "signee": "signe"}.get(etat, etat) \
        or "brouillon"


def _sans_ids(valeur):
    """Copie sans ids ni champs calculés/enrichis, pour comparer un
    contrat validé à sa version signée (seul l'état doit changer)."""
    if isinstance(valeur, dict):
        return {k: _sans_ids(v) for k, v in valeur.items()
                if k not in ("id", "calculee", "etat_contrat", "etat",
                             "valider", "fin", "preavis_limite",
                             "_articles_generes", "echeances", "articles",
                             "date_signature", "lieu_signature")}
    if isinstance(valeur, list):
        return [_sans_ids(v) for v in valeur]
    return valeur

def _enrichir_donnees(type_doc, d, prepare, modele):
    """Données gardées pour le lot 18-5 B (sans affichage) : articles
    générés, début/fin/préavis calculés, échéances et visites avec id
    stable. Modifie et rend le dict (jamais un exemple ni un vierge)."""
    if type_doc in ("contrat_maintenance", "contrat_location"):
        if not d.get("articles") or d.get("_articles_generes"):
            # Texte du modèle de l'utilisateur. Brouillon : il suit le
            # modèle ; validé : il est figé avec le contrat.
            d["articles"] = [
                {"id": b["id"], "titre": b.get("titre", ""),
                 "texte": (b.get("options") or {}).get("texte", "")}
                for b in modele["blocs"]
                if b.get("genre") == "article" and b.get("visible", True)]
            d["_articles_generes"] = True
        if d.get("etat_contrat") in ("valide", "signe"):
            d.pop("_articles_generes", None)
        calcule = prepare.get("calcule") or {}
        if calcule.get("debut"):
            d["debut"] = calcule["debut"]
        if calcule.get("fin"):
            d["fin"] = calcule["fin"]
        duree = _entier_champ(d, "duree_mois")
        preavis = _entier_champ(d, "preavis_mois")
        if prepare.get("date_doc") and duree and preavis:
            d["preavis_limite"] = preavis_limite(
                prepare["date_doc"], duree, preavis).isoformat()
        anciennes = [e for e in d.get("echeances") or []
                     if isinstance(e, dict)]
        if calcule.get("echeances") and (
                not anciennes
                or all(e.get("calculee") for e in anciennes)):
            # Échéances calculées : régénérées si le total a changé
            # (avenant), ids gardés par numéro.
            ids = {e.get("numero"): e.get("id") for e in anciennes}
            d["echeances"] = [
                dict(e, id=ids.get(e["numero"]) or uuid.uuid4().hex,
                     calculee=True) for e in calcule["echeances"]]
        for e in d.get("echeances") or []:
            if isinstance(e, dict) and not e.get("id"):
                e["id"] = uuid.uuid4().hex
    if type_doc == "planning" and not d.get("visites"):
        annee = _entier_champ(d, "annee") or datetime.date.today().year
        visites = []
        for site in d.get("sites") or []:
            if not isinstance(site, dict):
                continue
            for rang, cellule in enumerate(_site_mois(site), 1):
                if not cellule:
                    continue
                m = re.match(r"\s*(\d{1,2})", cellule)
                jour = ""
                if m:
                    try:
                        jour = datetime.date(
                            annee, rang, int(m.group(1))).isoformat()
                    except ValueError:
                        jour = ""
                visites.append({
                    "id": uuid.uuid4().hex,
                    "site": _texte(site.get("nom") or site.get("site")),
                    "site_id": site.get("id", ""), "mois": rang,
                    "periode": cellule, "date": jour})
        d["visites"] = visites
    return d


# ── registre des types de documents (extensible sans toucher au moteur) ─────
def _bloc(id_, genre, **kw):
    return {"id": id_, "genre": genre, "visible": True, "largeur": "pleine",
            "alignement": "gauche", **kw}


def _infos(id_, paires):
    return _bloc(id_, "informations", champs=[
        {"cle": cle, "libelle": libelle} for cle, libelle in paires])


def _tableau(id_, source, colonnes, **kw):
    return _bloc(id_, "tableau", source=source, champs=[
        {"cle": c[0], "libelle": c[1], "largeur": c[2],
         "alignement": c[3] if len(c) > 3 else "gauche",
         "format": c[4] if len(c) > 4 else "texte"} for c in colonnes], **kw)


def _entete_titre_pied(titre):
    return [_bloc("entete", "entete"),
            _bloc("titre", "titre", titre=titre)]


def _signatures(id_, champs):
    return _bloc(id_, "signatures", champs=[
        {"libelle": libelle, "lignes": lignes} for libelle, lignes in champs])


def _blocs_articles(ids):
    """Blocs article du modèle par défaut : id stable, titre, texte
    en options.texte (éditeur de modèles). Les articles spécifiques
    d'une variante sont insérés au rendu selon types_equipements."""
    return [_bloc(id_, "article", titre=_ARTICLES[id_][0],
                  options={"texte": _ARTICLES[id_][1]})
            for id_ in ids if id_ != "@specifiques"]


def _bloc_annexe(id_, titre, texte):
    return _bloc("annexe-" + id_, "annexe", titre=titre,
                 options={"texte": texte})


_ACTIONS = (("action", "Action à faire", 52), ("responsable", "Responsable", 26),
            ("pour_le", "Pour le", 22))

TYPES = {
    "devis": {
        "nom": "Devis", "dossier": "devis", "preparer": _preparer_devis,
        "numerotation": {"compteur": "devis", "reglage": "devis"},
        "blocs": _entete_titre_pied("Devis") + [
            _infos("informations", [
                ("client", "Client"), ("numero", "Numéro"),
                ("contact", "Contact"), ("date", "Date"),
                ("adresse", "Adresse"), ("valable_jusquau", "Valable jusqu'au"),
            ]),
            _tableau("lignes", "lignes", [
                ("designation", "Désignation", 52),
                ("quantite", "Qté", 8, "centre", "nombre"),
                ("prix_unitaire", "Prix unitaire HT", 20, "droite", "montant"),
                ("total_ht", "Total HT", 20, "droite", "montant"),
            ], lignes_vierges=8),
            _bloc("totaux", "totaux", largeur="demi", alignement="droite"),
            _bloc("montant-lettres", "montant_lettres",
                  titre="Montant en lettres"),
            _tableau("conditions", "conditions", [
                ("libelle", "Conditions", 26), ("detail", "Détail", 74),
            ], options={"cacher_si_vide": True}),
            _signatures("signatures", [
                ("{service|Votre service}", ["Nom, date et signature :"]),
                ("Bon pour accord du client",
                 ["Nom, date, cachet et signature :"]),
            ]),
            _bloc("pied", "pied"),
        ],
        "champs": [
            {"cle": "client.nom", "libelle": "Nom du client", "obligatoire": True},
            {"cle": "client.contact", "libelle": "Contact du client"},
            {"cle": "client.telephone", "libelle": "Téléphone du client"},
            {"cle": "client.adresse", "libelle": "Adresse du client"},
            {"cle": "objet", "libelle": "Objet (sous-titre)"},
            {"cle": "date", "libelle": "Date du devis (AAAA-MM-JJ)",
             "obligatoire": True},
            {"cle": "validite_jours", "libelle": "Validité en jours (défaut 15)"},
            {"cle": "tva_pct", "libelle": "TVA en % (défaut 18, 0 possible)"},
            {"cle": "lignes", "libelle": "Lignes : designation, detail, "
             "quantite, prix_unitaire, remise_pct ou remise",
             "obligatoire": True},
            {"cle": "conditions", "libelle": "Conditions : libelle, detail"},
        ],
        "exemple": {
            "client": {"nom": "Société Exemple",
                       "contact": "Mme Exemple, 07 00 00 00 00",
                       "adresse": "Adresse exemple"},
            "objet": "Équipement informatique (exemple)",
            "date": "2027-01-05", "validite_jours": 15, "tva_pct": 18,
            "lignes": [
                {"designation": "Ordinateur de bureau (exemple)",
                 "detail": "Écran, clavier et souris compris",
                 "quantite": 3, "prix_unitaire": 385000},
                {"designation": "Commutateur 24 ports (exemple)",
                 "detail": "Garantie 2 ans", "quantite": 1,
                 "prix_unitaire": 165000},
                {"designation": "Installation et mise en service (exemple)",
                 "detail": "Pose, câblage, tests et prise en main",
                 "quantite": 1, "prix_unitaire": 80000},
            ],
            "conditions": [
                {"libelle": "Livraison",
                 "detail": "3 jours ouvrés après la commande"},
                {"libelle": "Paiement",
                 "detail": "50 % à la commande, 50 % à la livraison"},
                {"libelle": "Garantie",
                 "detail": "1 an sur le matériel, sauf mention différente"},
            ],
        },
    },
    "intervention": {
        "nom": "Fiche d'intervention", "dossier": "interventions",
        "preparer": _preparer_intervention,
        "blocs": _entete_titre_pied("Fiche d'intervention") + [
            _infos("informations", [
                ("client", "Client"), ("date", "Date"),
                ("site", "Site"), ("horaires", "Horaires"),
                ("demande_par", "Demandé par"), ("technicien", "Technicien"),
            ]),
            _tableau("appareils", "appareils", [
                ("appareil", "Appareil", 44),
                ("serie", "Numéro de série", 28),
                ("etat", "État à l'arrivée", 28, "gauche", "etat"),
            ], options={"cacher_si_vide": True}),
            _bloc("probleme", "texte", titre="Problème signalé",
                  source="probleme"),
            _bloc("travaux", "cases", titre="Travail effectué",
                  source="travaux"),
            _bloc("suggestions", "texte", titre="Suggestions",
                  source="suggestions", options={"cacher_si_vide": True}),
            _tableau("resultat", "resultat", [
                ("resultat", "Résultat", 26, "gauche", "etat"),
                ("detail", "Détail", 74),
            ], options={"cacher_si_vide": True}),
            _tableau("pieces", "pieces", [
                ("nom", "Pièce utilisée", 52), ("reference", "Référence", 32),
                ("quantite", "Qté", 16, "centre", "nombre"),
            ], options={"cacher_si_vide": True}),
            _signatures("signatures", [
                ("Technicien", ["Nom :", "Signature :"]),
                ("Client", ["Nom et qualité :", "Signature et cachet :"]),
            ]),
            _bloc("pied", "pied"),
        ],
        "champs": [
            {"cle": "client.nom", "libelle": "Nom du client", "obligatoire": True},
            {"cle": "site", "libelle": "Site"},
            {"cle": "demande_par", "libelle": "Demandé par"},
            {"cle": "date", "libelle": "Date (AAAA-MM-JJ)", "obligatoire": True},
            {"cle": "heure_debut", "libelle": "Heure de début (HH:MM)"},
            {"cle": "heure_fin", "libelle": "Heure de fin (HH:MM, après minuit possible)"},
            {"cle": "technicien", "libelle": "Technicien"},
            {"cle": "objet", "libelle": "Objet (sous-titre)"},
            {"cle": "appareils", "libelle": "Appareils : marque, modele, "
             "serie, etat (ou nom)"},
            {"cle": "probleme", "libelle": "Problème signalé", "obligatoire": True},
            {"cle": "travaux", "libelle": "Travaux : texte, fait (vrai/faux)",
             "obligatoire": True},
            {"cle": "suggestions", "libelle": "Suggestions"},
            {"cle": "resultat", "libelle": "Résultat : etat, detail"},
            {"cle": "pieces", "libelle": "Pièces : nom, reference, quantite"},
            {"cle": "prochaine_visite",
             "libelle": "Prochaine visite (AAAA-MM-JJ, facultatif)"},
            {"cle": "contrat",
             "libelle": "Contrat (référence, facultatif)"},
        ],
        "exemple": {
            "client": {"nom": "Société Exemple"}, "site": "Agence exemple",
            "demande_par": "M. Exemple, 07 00 00 00 00",
            "date": "2026-12-15", "heure_debut": "10:45", "heure_fin": "13:20",
            "technicien": "Nom du technicien",
            "objet": "Maintenance informatique",
            "appareils": [
                {"nom": "Ordinateur de bureau, poste 1 (exemple)",
                 "serie": "EX-0001", "etat": "Ne démarre pas"},
                {"nom": "Ordinateur de bureau, poste 2 (exemple)",
                 "serie": "EX-0002", "etat": "Lent"},
            ],
            "probleme": "Le poste 1 ne démarre plus. Le poste 2 est lent à "
                        "l'ouverture des fichiers. (exemple)",
            "travaux": [
                {"texte": "Diagnostic avec l'utilisateur", "fait": True},
                {"texte": "Remplacement du bloc d'alimentation du poste 1",
                 "fait": True},
                {"texte": "Nettoyage et mise à jour du poste 2", "fait": True},
                {"texte": "Test des deux postes devant l'utilisateur",
                 "fait": True},
            ],
            "suggestions": "Prévoir un onduleur pour le poste 1. (exemple)",
            "resultat": {"etat": "Résolu",
                         "detail": "Les deux postes fonctionnent."},
            "pieces": [{"nom": "Bloc d'alimentation 300 W (exemple)",
                        "reference": "EX-ALIM-300", "quantite": 1}],
        },
    },
    "rapport": {
        "nom": "Rapport hebdomadaire", "dossier": "rapports",
        "preparer": _preparer_rapport,
        "blocs": _entete_titre_pied("Rapport hebdomadaire") + [
            _infos("informations", [
                ("redige_par", "Rédigé par"), ("service", "Service"),
                ("email_responsable", "E-mail"), ("semaine", "Semaine"),
            ]),
            _tableau("resume", "resume", [
                ("termine", "Terminé", 12, "centre", "nombre"),
                ("en_cours", "En cours", 12, "centre", "nombre"),
                ("bloque", "Bloqué", 12, "centre", "nombre"),
                ("decision", "Décision attendue", 64),
            ]),
            _tableau("lignes", "lignes", [
                ("jour", "Jour", 14), ("client", "Client", 24),
                ("travail", "Travail", 42),
                ("statut", "Statut", 20, "gauche", "etat"),
            ]),
            _tableau("blocages", "blocages", [
                ("point", "Point bloqué", 40), ("besoin", "Ce qu'il faut", 38),
                ("qui", "Qui", 22),
            ], options={"cacher_si_vide": True}),
            _bloc("a-faire", "liste", titre="À faire la semaine prochaine",
                  source="a_faire", options={"cacher_si_vide": True}),
            _bloc("pied", "pied"),
        ],
        "champs": [
            {"cle": "semaine_debut", "libelle": "Premier jour de la semaine "
             "(AAAA-MM-JJ)", "obligatoire": True},
            {"cle": "semaine_fin", "libelle": "Dernier jour (défaut : début + 5 jours)"},
            {"cle": "redige_par", "libelle": "Rédigé par (défaut : responsable réglé)"},
            {"cle": "decision_attendue", "libelle": "Décision attendue"},
            {"cle": "lignes", "libelle": "Lignes : jour, client, travail, "
             "statut (Terminé, En cours, Bloqué)", "obligatoire": True},
            {"cle": "blocages", "libelle": "Blocages : point, besoin, qui"},
            {"cle": "a_faire", "libelle": "À faire la semaine prochaine (liste)"},
        ],
        "exemple": {
            "semaine_debut": "2026-12-14", "semaine_fin": "2026-12-19",
            "decision_attendue": "Valider l'achat de la pièce du copieur "
                                 "(exemple)",
            "lignes": [
                {"jour": "Lundi", "client": "Société Exemple",
                 "travail": "Dépannage de deux ordinateurs",
                 "statut": "Terminé"},
                {"jour": "Mardi", "client": "Client Exemple",
                 "travail": "Entretien de l'onduleur", "statut": "Terminé"},
                {"jour": "Mercredi", "client": "Agence Exemple",
                 "travail": "Configuration du réseau Wi-Fi",
                 "statut": "Terminé"},
                {"jour": "Jeudi", "client": "Client Exemple",
                 "travail": "Installation d'un serveur", "statut": "En cours"},
                {"jour": "Vendredi", "client": "École Exemple",
                 "travail": "Copieur : pièce à commander", "statut": "Bloqué"},
                {"jour": "Samedi", "client": "Société Exemple",
                 "travail": "Contrôle après dépannage", "statut": "Terminé"},
            ],
            "blocages": [{"point": "Copieur de l'École Exemple à l'arrêt",
                          "besoin": "Accord pour commander la pièce",
                          "qui": "Direction"}],
            "a_faire": ["Finir l'installation du serveur (exemple)",
                        "Remplacer la pièce du copieur dès sa réception",
                        "Préparer la visite de maintenance (exemple)"],
        },
    },
    "reunion": {
        "nom": "Compte rendu de réunion", "dossier": "reunions",
        "preparer": _preparer_reunion,
        "blocs": _entete_titre_pied("Compte rendu de réunion") + [
            _infos("informations", [
                ("date", "Date"), ("lieu", "Lieu"),
                ("presents", "Présents"), ("absents", "Absents"),
            ]),
            _bloc("decisions", "liste", titre="Décision prise",
                  source="decisions", options={"cacher_si_vide": True}),
            _tableau("actions", "actions", list(_ACTIONS),
                     options={"cacher_si_vide": True}),
            _tableau("dossiers", "dossiers", [
                ("service", "Service", 20), ("dossier", "Dossier", 30),
                ("avancement", "Où on en est", 32),
                ("statut", "Statut", 18, "gauche", "etat"),
            ], options={"cacher_si_vide": True}),
            _tableau("prochaine", "prochaine", [
                ("date", "Prochaine réunion", 52), ("heure", "Heure", 22),
                ("lieu", "Lieu", 26),
            ], options={"cacher_si_vide": True}),
            _bloc("pied", "pied"),
        ],
        "champs": [
            {"cle": "objet", "libelle": "Objet (sous-titre)"},
            {"cle": "date", "libelle": "Date (AAAA-MM-JJ)", "obligatoire": True},
            {"cle": "heure_debut", "libelle": "Heure de début (HH:MM)"},
            {"cle": "heure_fin", "libelle": "Heure de fin (HH:MM)"},
            {"cle": "lieu", "libelle": "Lieu"},
            {"cle": "presents", "libelle": "Présents (liste ou texte)"},
            {"cle": "absents", "libelle": "Absents (liste ou texte)"},
            {"cle": "decisions", "libelle": "Décisions prises (liste)",
             "obligatoire": True},
            {"cle": "actions", "libelle": "Actions : action, responsable, pour_le"},
            {"cle": "dossiers", "libelle": "Dossiers : service, dossier, "
             "avancement, statut"},
            {"cle": "prochaine", "libelle": "Prochaine réunion : date, heure, lieu"},
        ],
        "exemple": {
            "objet": "Réunion hebdomadaire de suivi des services (exemple)",
            "date": "2026-12-15", "heure_debut": "09:00", "heure_fin": "10:15",
            "lieu": "Siège",
            "presents": ["Direction", "Commercial", "Infrastructure",
                         "Technique"],
            "absents": ["Administration"],
            "decisions": [
                "Le serveur sera remplacé par un modèle qui respecte le "
                "budget. (exemple)",
                "Chaque service aura sa propre adresse e-mail avant fin "
                "janvier. (exemple)",
            ],
            "actions": [
                {"action": "Envoyer la nouvelle offre de serveur",
                 "responsable": "Infrastructure", "pour_le": "18 décembre"},
                {"action": "Relancer le fournisseur pour les ordinateurs",
                 "responsable": "Commercial", "pour_le": "17 décembre"},
                {"action": "Créer les adresses e-mail par service",
                 "responsable": "Infrastructure", "pour_le": "31 janvier"},
            ],
            "dossiers": [
                {"service": "Commercial", "dossier": "Dossier d'appel d'offres",
                 "avancement": "Attestation à fournir, obligatoire",
                 "statut": "En cours"},
                {"service": "Commercial", "dossier": "Agrément fournisseur",
                 "avancement": "Dossier déposé", "statut": "Terminé"},
                {"service": "Infrastructure", "dossier": "Serveur",
                 "avancement": "Première offre au-dessus du budget",
                 "statut": "En cours"},
                {"service": "Infrastructure", "dossier": "Ordinateurs",
                 "avancement": "Pas de réponse du fournisseur",
                 "statut": "Bloqué"},
                {"service": "Technique", "dossier": "Messagerie",
                 "avancement": "Espace de stockage à libérer",
                 "statut": "En cours"},
            ],
            "prochaine": {"date": "2026-12-22", "heure": "09:00",
                          "lieu": "Siège"},
        },
    },
    "visite": {
        "nom": "Rapport de visite", "dossier": "visites",
        "preparer": _preparer_visite,
        "blocs": _entete_titre_pied("Rapport de visite") + [
            _infos("informations", [
                ("client", "Client"), ("date", "Date"),
                ("lieu", "Lieu"), ("personne", "Personne rencontrée"),
                ("equipe", "Notre équipe"), ("objet", "Objet"),
            ]),
            _bloc("besoin", "texte", titre="Besoin du client", source="besoin",
                  options={"cacher_si_vide": True}),
            _tableau("appareils", "appareils", [
                ("appareil", "Appareil", 34), ("endroit", "Endroit", 24),
                ("usage", "Usage", 20),
                ("etat", "État", 22, "gauche", "etat"),
            ], options={"cacher_si_vide": True}),
            _bloc("constats", "liste", titre="Constat", source="constats",
                  options={"cacher_si_vide": True}),
            _bloc("conclusion", "texte", titre="Conclusion",
                  source="conclusion", options={"cacher_si_vide": True}),
            _tableau("actions", "actions", list(_ACTIONS),
                     options={"cacher_si_vide": True}),
            _signatures("signatures", [
                ("{fonction|Responsable du service}",
                 ["{email_responsable}", "Nom, date et signature :"]),
                ("Vu par la direction", ["Nom, date et signature :"]),
            ]),
            _bloc("pied", "pied"),
        ],
        "champs": [
            {"cle": "client.nom", "libelle": "Nom du client", "obligatoire": True},
            {"cle": "lieu", "libelle": "Lieu"},
            {"cle": "date", "libelle": "Date (AAAA-MM-JJ)", "obligatoire": True},
            {"cle": "personne", "libelle": "Personne rencontrée"},
            {"cle": "personne_fonction", "libelle": "Fonction de la personne"},
            {"cle": "equipe", "libelle": "Notre équipe"},
            {"cle": "objet", "libelle": "Objet"},
            {"cle": "objet_court", "libelle": "Sous-titre (défaut : objet)"},
            {"cle": "besoin", "libelle": "Besoin du client"},
            {"cle": "appareils", "libelle": "Appareils : marque, modele, "
             "serie, endroit, usage, etat (ou nom)"},
            {"cle": "constats", "libelle": "Constats (liste)"},
            {"cle": "conclusion", "libelle": "Conclusion"},
            {"cle": "actions", "libelle": "Actions : action, responsable, pour_le"},
        ],
        "exemple": {
            "client": {"nom": "Société Exemple"}, "lieu": "Adresse exemple",
            "date": "2026-12-08", "personne": "M. Exemple",
            "personne_fonction": "responsable technique",
            "equipe": "Technicien et commercial",
            "objet": "Maintenance de 2 traceurs",
            "objet_court": "Proposition d'un contrat de maintenance (exemple)",
            "besoin": "Le client demande un contrat de maintenance "
                      "préventive et curative pour ses deux traceurs. (exemple)",
            "appareils": [
                {"nom": "Traceur grand format A (exemple)",
                 "endroit": "Salle d'impression", "usage": "70 % par jour",
                 "etat": "Moyen"},
                {"nom": "Traceur grand format B (exemple)",
                 "endroit": "Salle d'impression", "usage": "70 % par jour",
                 "etat": "Fuite d'encre"},
            ],
            "constats": [
                "Les deux machines servent beaucoup et manquent d'entretien.",
                "Une fuite d'encre a été vue pendant l'essai du traceur B.",
                "Le client gère lui-même son réseau et son informatique.",
            ],
            "conclusion": "Le client veut une deuxième offre pour comparer. "
                          "(exemple)",
            "actions": [
                {"action": "Envoyer l'offre de contrat de maintenance",
                 "responsable": "Commercial", "pour_le": "15 décembre"},
                {"action": "Envoyer les documents administratifs",
                 "responsable": "Administration", "pour_le": "12 décembre"},
                {"action": "Proposer un technicien spécialisé",
                 "responsable": "Technique", "pour_le": "15 décembre"},
            ],
        },
    },
    "contrat_maintenance": {
        "nom": "Contrat de maintenance", "dossier": "contrats-maintenance",
        "preparer": _preparer_contrat_maintenance, "une_page": False,
        "numerotation": {"compteur": "contrat_maintenance",
                         "reglage": "contrat_maintenance"},
        "blocs": _entete_titre_pied("Contrat de maintenance") + [
            _infos("informations", [
                ("reference", "Référence"), ("client", "Client"),
                ("equipements_resume", "Équipements"),
                ("sites_resume", "Sites"),
                ("visites_info", "Visites"), ("duree_info", "Durée"),
                ("prix_info", "Prix"), ("paiement_info", "Paiement"),
                ("etat_info", "État"), ("avenant_info", "Avenant"),
            ]),
            _tableau("parties", "parties", [
                ("client", "Le Client", 50),
                ("prestataire", "Le Prestataire", 50)]),
        ] + _blocs_articles(_ARTICLES_MAINTENANCE) + [
            _bloc("fait-a", "texte", titre="Signature", source="fait_a"),
            _signatures("signatures", [
                ("Pour le Prestataire",
                 ["Nom et fonction :",
                  "« Lu et approuvé », signature et cachet :"]),
                ("Pour le Client",
                 ["Nom et fonction :",
                  "« Lu et approuvé », signature et cachet :"]),
            ]),
            _bloc_annexe("equipements", "Équipements et sites",
                         "Équipements couverts par le contrat."),
            _tableau("equipements", "equipements", [
                ("numero", "N°", 6, "centre", "nombre"),
                ("equipement", "Équipement", 34),
                ("serie", "N° de série", 20),
                ("site", "Site", 24),
                ("annee", "Année", 16, "centre")]),
            _bloc_annexe("service", "Niveau de service",
                         "Délais d'arrivée et travail fait à chaque "
                         "visite."),
            _tableau("delais", "delais", [
                ("lieu", "Lieu", 55),
                ("delai", "Arrivée sur place au plus tard", 45)]),
            _tableau("entretien", "entretien", [
                ("type", "Type", 26),
                ("travail", "Travail fait à chaque visite", 74)]),
            _tableau("contacts", "contacts", [
                ("niveau", "Niveau", 22), ("quand", "Quand", 28),
                ("contact", "Contact", 25),
                ("telephone", "Téléphone et e-mail", 25)],
                options={"cacher_si_vide": True}),
            _bloc_annexe("prix", "Prix", "Détail du prix du contrat."),
            _tableau("lignes", "lignes", [
                ("zone", "Zone", 16), ("designation", "Désignation", 34),
                ("visites_par_an", "Visites par an", 12, "centre",
                 "nombre"),
                ("quantite", "Qté", 8, "centre", "nombre"),
                ("prix_unitaire", "Prix unitaire HT", 16, "droite",
                 "montant"),
                ("total_ht", "Total HT", 14, "droite", "montant")]),
            _bloc("totaux", "totaux", largeur="demi", alignement="droite"),
            _bloc("montant-lettres", "montant_lettres",
                  titre="Montant en lettres"),
            _tableau("echeances", "echeances", [
                ("numero", "Échéance", 20, "centre", "nombre"),
                ("date", "Date", 40),
                ("montant", "Montant TTC", 40, "droite", "montant")],
                options={"cacher_si_vide": True}),
            _bloc_annexe("planning", "Planning",
                         "Planning annuel des visites, accepté par les "
                         "deux parties (document Planning joint si les "
                         "dates ne sont pas ci-dessous)."),
            _tableau("visites", "visites", [
                ("date", "Date", 30), ("site", "Site", 35),
                ("objet", "Objet", 35)],
                options={"cacher_si_vide": True}),
            _bloc("pied", "pied"),
        ],
        "champs": [
            {"cle": "client.nom", "libelle": "Nom du client (repris partout)"},
            {"cle": "client.forme", "libelle": "Client : forme juridique"},
            {"cle": "client.adresse", "libelle": "Client : adresse du siège"},
            {"cle": "client.rc", "libelle": "Client : registre de commerce"},
            {"cle": "client.representant",
             "libelle": "Client : représenté par (nom et fonction)"},
            {"cle": "types_equipements",
             "libelle": "Types d'équipements (liste : photocopieurs, onduleurs, "
                        "scanners, ordinateurs_imprimantes, videosurveillance, autre)"},
            {"cle": "equipements",
             "libelle": "Équipements : nom ou marque+modele, type, serie, "
                        "site, annee, puissance, batteries, compteur, "
                        "utilisateur, emplacement, quantite"},
            {"cle": "sites", "libelle": "Sites : nom, ville, zone, quantites"},
            {"cle": "visites_par_an", "libelle": "Visites par an"},
            {"cle": "horaires",
             "libelle": "Horaires (ex. 8 h à 12 h 30 et 13 h 30 à 17 h)"},
            {"cle": "delais",
             "libelle": "Délais par zone : abidjan, villes_proches, "
                        "proches, autres"},
            {"cle": "pieces", "libelle": "Pièces de rechange", "genre": "choix",
             "options": [{"valeur": "comprises",
                          "libelle": "Comprises dans le prix"},
                         {"valeur": "sur_devis",
                          "libelle": "Sur devis accepté"}]},
            {"cle": "consommables", "libelle": "Consommables", "genre": "choix",
             "options": [{"valeur": "compris",
                          "libelle": "Compris dans le prix"},
                         {"valeur": "sur_devis",
                          "libelle": "Sur devis accepté"}]},
            {"cle": "remplacement", "libelle": "Équipement de remplacement",
             "genre": "choix",
             "options": [{"valeur": "oui", "libelle": "Oui"},
                         {"valeur": "non", "libelle": "Non"},
                         {"valeur": "accord",
                          "libelle": "Selon accord séparé"}]},
            {"cle": "delai_remplacement",
             "libelle": "Délai de remplacement (ex. 48 heures)"},
            {"cle": "duree_mois", "libelle": "Durée en mois"},
            {"cle": "duree_max_mois", "libelle": "Durée maximale en mois"},
            {"cle": "preavis_mois", "libelle": "Préavis en mois"},
            {"cle": "debut", "libelle": "Date de début (AAAA-MM-JJ)"},
            {"cle": "paiement", "libelle": "Paiement", "genre": "choix",
             "options": [{"valeur": "annuel", "libelle": "Annuel"},
                         {"valeur": "semestriel",
                          "libelle": "Semestriel"},
                         {"valeur": "trimestriel",
                          "libelle": "Trimestriel"},
                         {"valeur": "mensuel", "libelle": "Mensuel"},
                         {"valeur": "echeances",
                          "libelle": "En échéances"}]},
            {"cle": "nombre_echeances", "libelle": "Nombre d'échéances"},
            {"cle": "lignes",
             "libelle": "Lignes de prix : zone, designation, "
                        "type_equipement, visites_par_an, quantite, "
                        "prix_unitaire"},
            {"cle": "tva_pct", "libelle": "TVA en % (défaut 18)"},
            {"cle": "tarif_hors_contrat",
             "libelle": "Tarif hors contrat TTC par heure"},
            {"cle": "conservation_jours",
             "libelle": "Vidéosurveillance : jours de conservation"},
            {"cle": "contacts",
             "libelle": "Contacts : niveau, quand, contact, telephone"},
            {"cle": "visites",
             "libelle": "Visites du planning : date, site, mois, objet"},
            {"cle": "jours_feries",
             "libelle": "Jours fériés notés (dates, avertissement seul)"},
            {"cle": "articles",
             "libelle": "Articles : id, titre, texte ({champ}, "
                        "{article:id}, {annexe:id})"},
            {"cle": "etat_contrat", "libelle": "État du contrat",
             "genre": "choix", "options": [
                 {"valeur": "brouillon", "libelle": "Brouillon"},
                 {"valeur": "valide", "libelle": "Validé"},
                 {"valeur": "signe", "libelle": "Signé"}]},
            {"cle": "avenant_de",
             "libelle": "Avenant au contrat (référence d'origine)"},
            {"cle": "objet", "libelle": "Objet (sous-titre)"},
        ],
        "exemple": {
            "client": {"nom": "Société Exemple",
                       "forme": "SARL au capital exemple",
                       "adresse": "Adresse exemple",
                       "rc": "RC exemple",
                       "representant": "Mme Exemple, gérante"},
            "types_equipements": ["ordinateurs_imprimantes"],
            "equipements": [
                {"nom": "Ordinateur de bureau (exemple)",
                 "type": "ordinateurs_imprimantes", "serie": "EX-0001",
                 "site": "Agence A", "annee": "2024",
                 "utilisateur": "Accueil", "quantite": 10},
                {"nom": "Imprimante (exemple)",
                 "type": "ordinateurs_imprimantes", "serie": "EX-0002",
                 "site": "Agence A", "annee": "2024",
                 "utilisateur": "Accueil", "quantite": 2},
            ],
            "sites": [{"nom": "Agence A", "zone": "Abidjan"}],
            "visites_par_an": 4,
            "horaires": "8 h à 12 h 30 et 13 h 30 à 17 h",
            "delais": {"abidjan": "2 heures", "proches": "4 heures",
                       "autres": "24 heures"},
            "pieces": "sur_devis", "consommables": "sur_devis",
            "remplacement": "accord",
            "duree_mois": 12, "duree_max_mois": 36, "preavis_mois": 3,
            "debut": "2027-01-05", "date": "2027-01-05",
            "paiement": "semestriel", "tva_pct": 18,
            "tarif_hors_contrat": 50000,
            "lignes": [
                {"zone": "Abidjan", "designation": "Ordinateurs (exemple)",
                 "type_equipement": "ordinateurs_imprimantes",
                 "visites_par_an": 4, "quantite": 10,
                 "prix_unitaire": 3000},
                {"zone": "Abidjan", "designation": "Imprimantes (exemple)",
                 "type_equipement": "ordinateurs_imprimantes",
                 "visites_par_an": 4, "quantite": 2,
                 "prix_unitaire": 2500},
            ],
            "contacts": [
                {"niveau": "1. Accueil", "quand": "Jours ouvrés",
                 "contact": "Service exemple",
                 "telephone": "07 00 00 00 00"}],
            "etat": "brouillon",
        },
    },
    "contrat_location": {
        "nom": "Contrat de location", "dossier": "contrats-location",
        "preparer": _preparer_contrat_location, "une_page": False,
        "numerotation": {"compteur": "contrat_location",
                         "reglage": "contrat_location"},
        "blocs": _entete_titre_pied("Contrat de location et de maintenance")
        + [
            _infos("informations", [
                ("reference", "Référence"), ("client", "Client"),
                ("forfait_info", "Forfait"), ("sites_resume", "Sites"),
                ("visites_info", "Visites"), ("duree_info", "Durée"),
                ("prix_info", "Prix total"), ("paiement_info", "Paiement"),
                ("etat_info", "État"), ("avenant_info", "Avenant"),
            ]),
            _tableau("parties", "parties", [
                ("client", "Le Client", 50),
                ("prestataire", "Le Prestataire", 50)]),
        ] + _blocs_articles(_ARTICLES_LOCATION) + [
            _bloc("fait-a", "texte", titre="Signature", source="fait_a"),
            _signatures("signatures", [
                ("Pour le Prestataire",
                 ["Nom et fonction :",
                  "« Lu et approuvé », signature et cachet :"]),
                ("Pour le Client",
                 ["Nom et fonction :",
                  "« Lu et approuvé », signature et cachet :"]),
            ]),
            _bloc_annexe("equipements", "Photocopieur",
                         "Photocopieur loué au Client."),
            _tableau("caracteristiques", "caracteristiques", [
                ("caracteristique", "Caractéristique", 35),
                ("detail", "Détail", 65)]),
            _bloc_annexe("service", "Niveau de service",
                         "Délais d'arrivée et travail fait à chaque "
                         "visite."),
            _tableau("delais", "delais", [
                ("lieu", "Lieu", 55),
                ("delai", "Arrivée sur place au plus tard", 45)]),
            _tableau("entretien", "entretien", [
                ("type", "Type", 26),
                ("travail", "Travail fait à chaque visite", 74)]),
            _tableau("contacts", "contacts", [
                ("niveau", "Niveau", 22), ("quand", "Quand", 28),
                ("contact", "Contact", 25),
                ("telephone", "Téléphone et e-mail", 25)],
                options={"cacher_si_vide": True}),
            _bloc_annexe("prix", "Prix", "Détail du prix du contrat."),
            _tableau("lignes", "lignes", [
                ("designation", "Désignation", 46),
                ("quantite", "Qté ou mois", 14, "centre", "nombre"),
                ("prix_unitaire", "Prix unitaire HT", 20, "droite",
                 "montant"),
                ("total_ht", "Total HT", 20, "droite", "montant")]),
            _bloc("totaux", "totaux", largeur="demi", alignement="droite"),
            _bloc("montant-lettres", "montant_lettres",
                  titre="Montant en lettres"),
            _tableau("echeances", "echeances", [
                ("numero", "Échéance", 20, "centre", "nombre"),
                ("date", "Date", 40),
                ("montant", "Montant TTC", 40, "droite", "montant")],
                options={"cacher_si_vide": True}),
            _tableau("prix-copies", "prix_copies", [
                ("format", "Copie au-delà du forfait", 50),
                ("noir", "Noir", 25, "droite", "montant"),
                ("couleur", "Couleur", 25, "droite", "montant")],
                options={"cacher_si_vide": True}),
            _bloc("pied", "pied"),
        ],
        "champs": [
            {"cle": "client.nom", "libelle": "Nom du client (repris partout)"},
            {"cle": "client.forme", "libelle": "Client : forme juridique"},
            {"cle": "client.adresse", "libelle": "Client : adresse du siège"},
            {"cle": "client.rc", "libelle": "Client : registre de commerce"},
            {"cle": "client.representant",
             "libelle": "Client : représenté par (nom et fonction)"},
            {"cle": "equipement.nom",
             "libelle": "Photocopieur : marque et modèle"},
            {"cle": "equipement.serie", "libelle": "N° de série"},
            {"cle": "equipement.site", "libelle": "Site d'installation"},
            {"cle": "equipement.fonctions", "libelle": "Fonctions"},
            {"cle": "equipement.formats", "libelle": "Formats et couleur"},
            {"cle": "equipement.vitesse", "libelle": "Vitesse"},
            {"cle": "equipement.bacs", "libelle": "Bacs papier"},
            {"cle": "equipement.accessoires", "libelle": "Accessoires"},
            {"cle": "equipement.compteurs_depart",
             "libelle": "Compteurs au départ"},
            {"cle": "papier_compris", "genre": "case",
             "libelle": "Papier compris"},
            {"cle": "sites", "libelle": "Sites : nom, ville, zone"},
            {"cle": "forfait_copies_mois",
             "libelle": "Forfait de copies par mois"},
            {"cle": "frequence_releve",
             "libelle": "Relevé des compteurs (ex. mois)"},
            {"cle": "report_copies", "genre": "case",
             "libelle": "Copies non utilisées reportées"},
            {"cle": "prix_copies",
             "libelle": "Prix par copie au-delà : format, noir, couleur"},
            {"cle": "visites_par_an", "libelle": "Visites par an"},
            {"cle": "horaires",
             "libelle": "Horaires (ex. 8 h à 12 h 30 et 13 h 30 à 17 h)"},
            {"cle": "delais",
             "libelle": "Délais par zone : abidjan, villes_proches, "
                        "proches, autres"},
            {"cle": "remplacement",
             "libelle": "Remplacement si irréparable (ex. sous 48 heures)"},
            {"cle": "duree_mois", "libelle": "Durée en mois"},
            {"cle": "duree_max_mois", "libelle": "Durée maximale en mois"},
            {"cle": "preavis_mois", "libelle": "Préavis en mois"},
            {"cle": "debut", "libelle": "Date de début (AAAA-MM-JJ)"},
            {"cle": "paiement", "libelle": "Paiement", "genre": "choix",
             "options": [{"valeur": "annuel", "libelle": "Annuel"},
                         {"valeur": "semestriel",
                          "libelle": "Semestriel"},
                         {"valeur": "echeances",
                          "libelle": "En échéances"}]},
            {"cle": "nombre_echeances", "libelle": "Nombre d'échéances"},
            {"cle": "lignes",
             "libelle": "Lignes de prix : designation, quantite (mois), "
                        "prix_unitaire"},
            {"cle": "tva_pct", "libelle": "TVA en % (défaut 18)"},
            {"cle": "tarif_hors_contrat",
             "libelle": "Tarif hors contrat TTC par heure"},
            {"cle": "contacts",
             "libelle": "Contacts : niveau, quand, contact, telephone"},
            {"cle": "visites",
             "libelle": "Visites du planning : date, site, mois, objet"},
            {"cle": "jours_feries",
             "libelle": "Jours fériés notés (dates, avertissement seul)"},
            {"cle": "articles",
             "libelle": "Articles : id, titre, texte ({champ}, "
                        "{article:id}, {annexe:id})"},
            {"cle": "etat_contrat", "libelle": "État du contrat",
             "genre": "choix", "options": [
                 {"valeur": "brouillon", "libelle": "Brouillon"},
                 {"valeur": "valide", "libelle": "Validé"},
                 {"valeur": "signe", "libelle": "Signé"}]},
            {"cle": "avenant_de",
             "libelle": "Avenant au contrat (référence d'origine)"},
            {"cle": "objet", "libelle": "Objet (sous-titre)"},
        ],
        "exemple": {
            "client": {"nom": "Société Exemple",
                       "forme": "SARL au capital exemple",
                       "adresse": "Adresse exemple",
                       "rc": "RC exemple",
                       "representant": "Mme Exemple, gérante"},
            "equipement": {"nom": "Copieur A3 couleur (exemple)",
                           "serie": "EX-0001", "site": "Agence A, accueil",
                           "fonctions": "Impression, copie, numérisation",
                           "formats": "A4 et A3, noir et couleur",
                           "vitesse": "25 pages par minute",
                           "bacs": "2 bacs", "accessoires": "Socle",
                           "compteurs_depart": "Noir A4 : 0"},
            "sites": [{"nom": "Agence A", "zone": "Abidjan"}],
            "forfait_copies_mois": 2500, "frequence_releve": "mois",
            "prix_copies": [{"format": "A4, par feuille", "noir": 20,
                             "couleur": 40},
                            {"format": "A3, par feuille", "noir": 100,
                             "couleur": 200}],
            "visites_par_an": 4,
            "horaires": "8 h à 12 h 30 et 13 h 30 à 17 h",
            "delais": {"abidjan": "2 heures", "proches": "4 heures",
                       "autres": "24 heures"},
            "remplacement": "sous 48 heures",
            "duree_mois": 36, "duree_max_mois": 60, "preavis_mois": 3,
            "debut": "2027-01-05", "date": "2027-01-05",
            "paiement": "echeances", "nombre_echeances": 3,
            "tva_pct": 18, "tarif_hors_contrat": 50000,
            "lignes": [
                {"designation": "Mise à disposition et installation "
                                "(exemple)", "quantite": 1,
                 "prix_unitaire": 100000},
                {"designation": "Forfait mensuel de copies et "
                                "d'entretien (exemple)", "quantite": 36,
                 "prix_unitaire": 60000},
            ],
            "etat": "brouillon",
        },
    },
    "devis_contrat": {
        "nom": "Devis de contrat", "dossier": "devis-contrats",
        "preparer": _preparer_devis_contrat,
        "numerotation": {"compteur": "devis", "reglage": "devis"},
        "blocs": _entete_titre_pied("Devis de contrat de maintenance") + [
            _infos("informations", [
                ("client", "Client"), ("numero", "Numéro"),
                ("contact", "Contact"), ("date", "Date"),
                ("duree_info", "Durée"),
                ("valable_jusquau", "Valable jusqu'au"),
                ("visites_info", "Visites"), ("types_info", "Équipements"),
            ]),
            _tableau("lignes", "lignes", [
                ("zone", "Zone", 16), ("designation", "Équipement", 32),
                ("visites_par_an", "Visites par an", 12, "centre",
                 "nombre"),
                ("quantite", "Qté", 8, "centre", "nombre"),
                ("prix_unitaire", "Prix unitaire HT", 16, "droite",
                 "montant"),
                ("total_ht", "Total HT", 16, "droite", "montant"),
            ], lignes_vierges=6),
            _bloc("totaux", "totaux", largeur="demi", alignement="droite"),
            _bloc("montant-lettres", "montant_lettres",
                  titre="Montant en lettres"),
            _bloc("compris", "liste", titre="Compris dans le prix",
                  source="compris", largeur="demi"),
            _bloc("sur-devis", "liste", titre="Sur devis séparé",
                  source="sur_devis", largeur="demi"),
            _signatures("signatures", [
                ("{service|Votre service}", ["Nom, date et signature :"]),
                ("Bon pour accord du client",
                 ["Nom, date, cachet et signature :"]),
            ]),
            _bloc("pied", "pied"),
        ],
        "champs": [
            {"cle": "client.nom", "libelle": "Nom du client",
             "obligatoire": True},
            {"cle": "client.contact", "libelle": "Contact du client"},
            {"cle": "client.telephone", "libelle": "Téléphone du client"},
            {"cle": "objet", "libelle": "Objet (sous-titre)"},
            {"cle": "date", "libelle": "Date du devis (AAAA-MM-JJ)",
             "obligatoire": True},
            {"cle": "validite_jours", "libelle": "Validité en jours (défaut 15)"},
            {"cle": "duree_mois", "libelle": "Durée du contrat en mois"},
            {"cle": "visites_par_an", "libelle": "Visites par an"},
            {"cle": "types_equipements",
             "libelle": "Types d'équipements (liste)"},
            {"cle": "pieces", "libelle": "Pièces : comprises ou sur_devis"},
            {"cle": "consommables", "libelle": "Consommables", "genre": "choix",
             "options": [{"valeur": "compris",
                          "libelle": "Compris dans le prix"},
                         {"valeur": "sur_devis",
                          "libelle": "Sur devis accepté"}]},
            {"cle": "tva_pct", "libelle": "TVA en % (défaut 18, 0 possible)"},
            {"cle": "lignes",
             "libelle": "Lignes : zone, designation, type_equipement, "
                        "visites_par_an, quantite, prix_unitaire",
             "obligatoire": True},
            {"cle": "compris", "libelle": "Compris dans le prix (liste)"},
            {"cle": "sur_devis", "libelle": "Sur devis séparé (liste)"},
        ],
        "exemple": {
            "client": {"nom": "Société Exemple",
                       "contact": "Mme Exemple, 07 00 00 00 00"},
            "objet": "Entretien du parc informatique sur 12 mois (exemple)",
            "date": "2027-01-05", "validite_jours": 15, "tva_pct": 18,
            "duree_mois": 12, "visites_par_an": 3,
            "types_equipements": ["ordinateurs_imprimantes"],
            "pieces": "sur_devis", "consommables": "sur_devis",
            "lignes": [
                {"zone": "Abidjan", "designation": "Ordinateur de bureau",
                 "type_equipement": "ordinateurs_imprimantes",
                 "visites_par_an": 3, "quantite": 10,
                 "prix_unitaire": 3000},
                {"zone": "Abidjan", "designation": "Imprimante",
                 "type_equipement": "ordinateurs_imprimantes",
                 "visites_par_an": 3, "quantite": 4,
                 "prix_unitaire": 2500},
                {"zone": "Déplacements",
                 "designation": "Frais logistiques",
                 "visites_par_an": 3, "quantite": 1,
                 "prix_unitaire": 50000},
            ],
        },
    },
    "planning": {
        "nom": "Planning annuel", "dossier": "plannings",
        "preparer": _preparer_planning, "orientation": "paysage",
        "blocs": _entete_titre_pied("Planning annuel de maintenance") + [
            _infos("informations", [
                ("client", "Client"), ("contrat", "Contrat"),
                ("visites_info", "Visites"),
                ("responsable", "Responsable"),
            ]),
            _tableau("sites", "sites", [
                ("numero", "N°", 4, "centre", "nombre"),
                ("zone", "Zone", 9), ("site", "Site", 11),
                ("equipements", "Équipements", 12),
            ] + [(f"mois_{i}", _MOIS_COURTS[i - 1], 4.8, "centre")
                 for i in range(1, 13)]
            + [("visites", "Visites", 7, "centre", "nombre")],
                lignes_vierges=5),
            _tableau("notes", "notes", [
                ("travail", "Travail fait à chaque visite", 40),
                ("bilan", "Bilan de fin d'année", 30),
                ("a_savoir", "À savoir", 30)]),
            _signatures("signatures", [
                ("{service|Votre service}", ["Nom, date et signature :"]),
                ("Accord du client", ["Nom, date et signature :"]),
            ]),
            _bloc("pied", "pied"),
        ],
        "champs": [
            {"cle": "client.nom", "libelle": "Nom du client",
             "obligatoire": True},
            {"cle": "contrat", "libelle": "Référence du contrat"},
            {"cle": "annee", "libelle": "Année du planning"},
            {"cle": "visites_par_an", "libelle": "Visites par an et par site"},
            {"cle": "responsable", "libelle": "Responsable"},
            {"cle": "sites",
             "libelle": "Sites : zone, nom, quantites, mois "
                        "{1: jour ou période, …} ou mois_1…mois_12",
             "obligatoire": True},
            {"cle": "travail", "libelle": "Travail fait à chaque visite"},
            {"cle": "bilan", "libelle": "Bilan de fin d'année"},
            {"cle": "a_savoir", "libelle": "À savoir"},
            {"cle": "jours_feries",
             "libelle": "Jours fériés notés (dates, avertissement seul)"},
            {"cle": "objet", "libelle": "Objet (sous-titre)"},
        ],
        "exemple": {
            "client": {"nom": "Société Exemple"}, "contrat": "CMT2027-001",
            "annee": 2027, "visites_par_an": 3,
            "responsable": "Responsable du service",
            "sites": [
                {"zone": "Abidjan", "nom": "Agence A",
                 "quantites": {"Ordin.": 7, "Impr.": 6},
                 "mois": {"1": "4", "5": "3", "9": "6"}},
                {"zone": "Abidjan", "nom": "Siège",
                 "quantites": {"Ordin.": 20, "Impr.": 8},
                 "mois": {"1": "8-12", "5": "7-11", "9": "13-15"}},
                {"zone": "Autres villes", "nom": "Agence B",
                 "quantites": {"Ordin.": 5, "Impr.": 3},
                 "mois": {"2": "9", "6": "7", "10": "11"}},
            ],
            "bilan": "Rapport bilan remis en décembre 2027 (exemple).",
        },
    },
    "releve": {
        "nom": "Relevé de compteur", "dossier": "releves",
        "preparer": _preparer_releve,
        "blocs": _entete_titre_pied("Relevé de compteur") + [
            _infos("informations", [
                ("client", "Client"), ("date_releve", "Date du relevé"),
                ("site", "Site"), ("periode", "Période"),
                ("contact", "Contact"), ("contrat", "Contrat"),
                ("equipement_info", "Marque et modèle"),
                ("serie", "N° de série"),
            ]),
            _tableau("compteurs", "compteurs", [
                ("compteur", "Compteur", 34),
                ("ancien", "Ancien relevé", 22, "droite", "nombre"),
                ("nouveau", "Nouveau relevé", 22, "droite", "nombre"),
                ("copies", "Copies faites", 22, "droite", "nombre")],
                lignes_vierges=4),
            _tableau("resume", "resume_releve", [
                ("libelle", "Total", 60),
                ("valeur", "Copies", 40, "droite", "nombre")]),
            _tableau("etat", "etat_releve", [
                ("etat", "État du photocopieur", 34, "gauche", "etat"),
                ("detail", "Détail", 66)],
                options={"cacher_si_vide": True}),
            _bloc("observations", "texte", titre="Observations",
                  source="observations",
                  options={"cacher_si_vide": True}),
            _signatures("signatures", [
                ("Technicien", ["Nom :", "Signature :"]),
                ("Client", ["Nom et qualité :", "Signature et cachet :"]),
            ]),
            _bloc("pied", "pied"),
        ],
        "champs": [
            {"cle": "client.nom", "libelle": "Nom du client",
             "obligatoire": True},
            {"cle": "client.contact", "libelle": "Contact du client"},
            {"cle": "site", "libelle": "Site"},
            {"cle": "date", "libelle": "Date du relevé (AAAA-MM-JJ)",
             "obligatoire": True},
            {"cle": "periode", "libelle": "Période (ex. Janvier 2027)"},
            {"cle": "contrat", "libelle": "Référence du contrat"},
            {"cle": "equipement.nom",
             "libelle": "Photocopieur : marque et modèle"},
            {"cle": "equipement.serie", "libelle": "N° de série"},
            {"cle": "compteurs",
             "libelle": "Compteurs : compteur, ancien, nouveau, "
                        "choix_compteur (remplace ou remis_a_zero "
                        "si nouveau plus petit)",
             "obligatoire": True},
            {"cle": "forfait_copies_mois",
             "libelle": "Forfait de copies du mois"},
            {"cle": "etat", "libelle": "État du photocopieur"},
            {"cle": "etat_detail", "libelle": "Détail de l'état"},
            {"cle": "observations", "libelle": "Observations"},
        ],
        "exemple": {
            "client": {"nom": "Société Exemple",
                       "contact": "M. Exemple, 07 00 00 00 00"},
            "site": "Agence A, accueil", "date": "2027-01-31",
            "periode": "Janvier 2027", "contrat": "CLM2027-001",
            "equipement": {"nom": "Copieur A3 couleur (exemple)",
                           "serie": "EX-0001"},
            "compteurs": [
                {"compteur": "Noir A4", "ancien": 10000, "nouveau": 12100},
                {"compteur": "Couleur A4", "ancien": 2000, "nouveau": 2400},
                {"compteur": "Noir A3", "ancien": 300, "nouveau": 330},
                {"compteur": "Couleur A3", "ancien": 80, "nouveau": 95},
            ],
            "forfait_copies_mois": 2500,
            "etat": "Fonctionne", "etat_detail": "Aucune anomalie constatée.",
            "observations": "Prévoir un toner noir pour le mois prochain. "
                            "(exemple)",
        },
    },
    "fiche_technique": {
        "nom": "Fiche technique", "dossier": "fiches-techniques",
        "preparer": _preparer_fiche_technique, "une_page": False,
        # Aucune numérotation : les autres types sans facturation
        # (intervention, rapport, réunion, visite, planning, relevé)
        # n'en ont pas.
        "blocs": _entete_titre_pied("Fiche technique") + [
            _infos("informations", [
                ("client", "Client"), ("site", "Site"),
                ("reference_dossier", "Référence du dossier"),
                ("date", "Date"),
            ]),
            _bloc("resume", "encadre", titre="Résumé", source="resume",
                  options={"cacher_si_vide": True}),
            _bloc("contexte", "sections", titre="Contexte et objectifs",
                  source="contexte_objectifs",
                  options={"cacher_si_vide": True, "titre_bloc": True}),
            _bloc("architecture", "sections", titre="Architecture",
                  source="architecture_intro",
                  options={"cacher_si_vide": True, "titre_bloc": True}),
            _tableau("departs", "departs", [
                ("depart", "Départ", 30), ("equipement", "Équipement", 35),
                ("desserte", "Desserte", 35),
            ], titre="Départs",
                options={"cacher_si_vide": True,
                         "note_source": "architecture_note"}),
            _tableau("composition", "composition", [
                ("reference", "Référence", 28),
                ("designation", "Désignation", 54),
                ("quantite", "Quantité", 18, "centre"),
            ], titre="Composition",
                options={"cacher_si_vide": True, "titre_section": True,
                         "note_source": "composition_note"}),
            _bloc("produits", "produits", titre="Produits",
                  source="produits", options={"cacher_si_vide": True}),
            _tableau("performances", "performances", [
                ("libelle", "Libellé", 45), ("valeur", "Valeur", 55),
            ], titre="Performances",
                options={"cacher_si_vide": True, "titre_section": True,
                         "note_source": "performances_note"}),
            _bloc("options", "options", titre="Options", source="options",
                  options={"cacher_si_vide": True}),
            _bloc("accessoires", "accessoires", titre="Accessoires",
                  source="accessoires",
                  options={"cacher_si_vide": True}),
            _bloc("sections", "sections", titre="Sections",
                  source="sections", options={"cacher_si_vide": True}),
            _bloc("garantie", "sections",
                  titre="Garantie, validité et sources",
                  source="garantie_sections",
                  options={"cacher_si_vide": True}),
            _signatures("signatures", [
                ("Pour l'entreprise", ["Nom, date et signature :"]),
                ("Bon pour accord",
                 ["Nom, date, cachet et signature :"]),
            ]),
            _bloc("pied", "pied"),
        ],
        "champs": [
            {"cle": "titre", "libelle": "Titre de la fiche",
             "obligatoire": True},
            {"cle": "sous_titre", "libelle": "Sous-titre"},
            {"cle": "client.nom", "libelle": "Nom du client",
             "obligatoire": True},
            {"cle": "site", "libelle": "Site"},
            {"cle": "reference_dossier",
             "libelle": "Référence du dossier"},
            {"cle": "date", "libelle": "Date (AAAA-MM-JJ)",
             "obligatoire": True},
            {"cle": "resume", "libelle": "Résumé", "genre": "texte_long"},
            {"cle": "contexte", "libelle": "Contexte",
             "genre": "texte_long"},
            {"cle": "objectifs", "libelle": "Objectifs (liste)",
             "genre": "liste"},
            {"cle": "architecture.flux",
             "libelle": "Architecture : flux principal (liste, "
                        "ex. Réseau, Onduleur, Postes)",
             "genre": "liste"},
            {"cle": "architecture.note", "libelle": "Architecture : note",
             "genre": "texte_long"},
            {"cle": "departs",
             "libelle": "Départs : depart, equipement, desserte"},
            {"cle": "composition",
             "libelle": "Composition : reference, designation, quantite "
                        "(nombre ou texte)"},
            {"cle": "composition_note", "libelle": "Note de composition",
             "genre": "texte_long"},
            {"cle": "produits",
             "libelle": "Produits : nom, reference, marque, quantite, "
                        "taille (grande ou ligne), photos "
                        "[{fichier local JPEG/PNG, legende}], description, "
                        "essentiel, caracteristiques [{libelle, valeur}], "
                        "remarque, source"},
            {"cle": "performances",
             "libelle": "Performances : libelle, valeur"},
            {"cle": "performances_note",
             "libelle": "Note des performances", "genre": "texte_long"},
            {"cle": "options",
             "libelle": "Options : titre, texte, produits, remarque"},
            {"cle": "comparaison",
             "libelle": "Comparaison : critere, valeurs (une par option)"},
            {"cle": "choisir", "libelle": "Comment choisir",
             "genre": "texte_long"},
            {"cle": "accessoires",
             "libelle": "Accessoires : nom, quantite, usage, "
                        "photo {fichier local JPEG/PNG}"},
            {"cle": "sections",
             "libelle": "Sections libres : titre, texte, points (liste)"},
            {"cle": "garantie", "libelle": "Garantie",
             "genre": "texte_long"},
            {"cle": "validite", "libelle": "Validité",
             "genre": "texte_long"},
            {"cle": "sources", "libelle": "Sources (liste)",
             "genre": "liste"},
        ],
        "exemple": {
            "titre": "Fiche technique — onduleur et batteries (exemple)",
            "sous_titre": "Alimentation secourue du site (exemple)",
            "resume": "Un onduleur protège les postes et le réseau du "
                      "site, avec deux options d'autonomie. (exemple)",
            "client": {"nom": "Société Exemple"},
            "site": "Agence exemple",
            "reference_dossier": "EX-2027-001",
            "date": "2027-01-05",
            "contexte": "Les coupures arrêtent les postes et le réseau "
                        "plusieurs fois par mois. (exemple)",
            "objectifs": ["Garder les postes allumés pendant les "
                          "coupures courtes",
                          "Éteindre proprement si la coupure dure"],
            "architecture": {
                "flux": ["Secteur", "Onduleur", "Postes et réseau"],
                "departs": [
                    {"depart": "Départ A", "equipement": "Onduleur",
                     "desserte": "Postes de l'accueil"},
                    {"depart": "Départ B", "equipement": "Onduleur",
                     "desserte": "Baie réseau"}],
                "note": "Les prises secourues sont repérées en rouge. "
                        "(exemple)"},
            "composition": [
                {"reference": "EX-OND-3000", "designation":
                 "Onduleur 3 000 VA (exemple)", "quantite": 1},
                {"reference": "EX-BAT-9AH", "designation":
                 "Batterie 9 Ah (exemple)", "quantite": 4}],
            "composition_note": "Batteries internes comprises. (exemple)",
            "produits": [
                {"nom": "Onduleur tour (exemple)", "reference":
                 "EX-OND-3000", "marque": "Marque Exemple", "quantite": 1,
                 "description": "Onduleur en ligne double conversion "
                                "pour les postes et la baie réseau. "
                                "(exemple)",
                 "caracteristiques": [
                     {"libelle": "Puissance", "valeur": "3 000 VA"},
                     {"libelle": "Technologie",
                      "valeur": "En ligne double conversion"},
                     {"libelle": "Prises de sortie", "valeur": "8"},
                     {"libelle": "Écran", "valeur": "LCD"}],
                 "remarque": "À poser dans un local ventilé. (exemple)",
                 "source": "Fiche du constructeur Exemple (exemple)"},
                {"nom": "Batterie 9 Ah (exemple)", "reference":
                 "EX-BAT-9AH", "marque": "Marque Exemple", "quantite": 4,
                 "essentiel": "Batterie interne de l'onduleur",
                 "caracteristiques": [
                     {"libelle": "Capacité", "valeur": "9 Ah"}]},
                {"nom": "Carte réseau (exemple)", "reference":
                 "EX-CARTE-RJ45", "marque": "Marque Exemple", "quantite": 1,
                 "essentiel": "Supervision de l'onduleur par le réseau",
                 "caracteristiques": [
                     {"libelle": "Port", "valeur": "RJ45"}]}],
            "performances": [
                {"libelle": "Autonomie à mi-charge",
                 "valeur": "12 minutes (exemple)"},
                {"libelle": "Temps de recharge", "valeur": "4 heures"}],
            "performances_note": "Autonomie mesurée avec les batteries "
                                 "neuves. (exemple)",
            "options": [
                {"titre": "Autonomie courte (exemple)",
                 "texte": "Batteries internes seulement.",
                 "produits": [{"nom": "Onduleur tour (exemple)",
                               "reference": "EX-OND-3000", "quantite": 1,
                               "essentiel": "3 000 VA, batteries "
                                            "internes"}],
                 "remarque": "Suffit pour les coupures courtes."},
                {"titre": "Autonomie longue (exemple)",
                 "texte": "Coffret de batteries en plus.",
                 "produits": [{"nom": "Coffret batteries (exemple)",
                               "reference": "EX-COFFRET-8", "quantite": 1,
                               "essentiel": "8 batteries de 9 Ah"}],
                 "remarque": "Prévoir la place au sol du coffret."}],
            "comparaison": [
                {"critere": "Autonomie à mi-charge",
                 "valeurs": ["12 minutes", "35 minutes"]},
                {"critere": "Place au sol",
                 "valeurs": ["Onduleur seul", "Onduleur et coffret"]}],
            "choisir": "Coupures courtes : option A. Coupures longues "
                       "fréquentes : option B. (exemple)",
            "accessoires": [
                {"nom": "Câble de sortie (exemple)", "quantite": 4,
                 "usage": "Relier les postes à l'onduleur"},
                {"nom": "Étiquettes de repérage (exemple)",
                 "quantite": "1 planche",
                 "usage": "Repérer les prises secourues"}],
            "sections": [
                {"titre": "Installation (exemple)",
                 "texte": "Pose, raccordement et test devant le client.",
                 "points": ["Vérifier la terre",
                            "Tester une coupure simulée"]}],
            "garantie": "2 ans sur l'onduleur, 1 an sur les batteries "
                        "(exemple).",
            "validite": "Fiche valable 30 jours (exemple).",
            "sources": ["Fiche du constructeur Exemple (exemple)"],
        },
    },
}


# ── résolution : modèle + valeurs → structure commune HTML/Word ─────────────
def couleur_etat(texte):
    """État : couleur ET mot. Vert terminé/résolu, orange en cours, rouge
    bloqué/panne."""
    t = _cle_registre(texte)
    if re.match(r"(aucune?|sans|pas de|pas d.) ?(panne|anomalie|probleme|"
                r"defaut|fuite)", t):
        return "#1e7a34"
    # « Ne fonctionne pas », « non résolu », « pas terminé » : jamais vert.
    negation = re.search(r"\b(ne|n|non|pas|plus|jamais|defaut)\b", t)
    if not negation and re.search(
            r"\b(termin|resolu|fonctionne|marche|ok\b|fait(e|s|es)?\b|livre|"
            r"valide)", t):
        return "#1e7a34"
    if re.search(r"bloqu|(demarre|fonctionne|marche|allume|repond) (pas|plus)|"
                 r"fuite|panne|hors service|arret|refus|echec|defaut|"
                 r"defectueu|casse", t):
        return "#b3261e"
    if t:
        return "#9a6206"
    return None


def _resoudre_gabarit(texte, reglages):
    """{service}, {fonction|défaut}, {email_responsable}… Ligne vide si la
    valeur est vide et sans défaut : elle disparaît proprement."""
    valeurs = {
        "service": reglages["service"]["nom"],
        "email_service": reglages["service"]["email"],
        "responsable": reglages["responsable"]["nom"],
        "fonction": reglages["responsable"]["fonction"],
        "email_responsable": reglages["responsable"]["email"],
        "societe": reglages["societe"]["nom"],
    }

    def remplacer(m):
        cle, _, defaut = m.group(1).partition("|")
        return valeurs.get(cle.strip(), "") or defaut

    return re.sub(r"\{([a-z_]+(?:\|[^}]*)?)\}", remplacer, texte or "").strip()


def ligne_entete(reglages):
    societe, service = reglages["societe"], reglages["service"]
    morceaux = [societe["activite"], societe["telephone"], service["email"]]
    return " · ".join(m for m in morceaux if m)


def lignes_entete(reglages):
    """Une ligne si elle tient, sinon l'activité puis téléphone et e-mail :
    jamais une adresse coupée au milieu."""
    entiere = ligne_entete(reglages)
    activite = reglages["societe"]["activite"]
    if len(entiere) <= 64 or not activite:
        return [entiere] if entiere else []
    suite = " · ".join(m for m in (reglages["societe"]["telephone"],
                                   reglages["service"]["email"]) if m)
    return [ligne for ligne in (activite, suite) if ligne]


def ligne_pied(reglages):
    societe = reglages["societe"]
    morceaux = [societe["adresse"], societe["rc"], societe["compte"],
                societe["email"], societe["site"]]
    return " · ".join(m for m in morceaux if m)


def _cellule(segments, fond=None, align="gauche", span=1, liste=False,
             numero=None):
    if isinstance(segments, str):
        segments = [(segments, "")]
    return {"segments": [(str(t), s) for t, s in segments], "fond": fond,
            "align": align, "span": span, "liste": liste, "numero": numero}


def _cellule_valeur(valeur, champ):
    fmt = champ.get("format", "texte")
    align = champ.get("alignement", "gauche")
    if isinstance(valeur, list):            # segments (désignation + détail)
        return _cellule(valeur, align=align)
    if valeur in (None, ""):
        return _cellule("", align=align)
    if fmt == "montant":
        return _cellule(formater_montant(int(valeur)), align=align)
    if fmt == "nombre":
        try:
            return _cellule(formater_nombre(valeur), align=align)
        except Erreur:
            return _cellule(_texte(valeur), align=align)
    if fmt == "etat":
        texte = _texte(valeur)
        return _cellule([("● " + texte, "etat")], align=align) \
            if texte else _cellule("", align=align)
    if fmt == "case":
        return _cellule([("☑" if valeur else "☐", "case")], align="centre")
    return _cellule(_texte(valeur), align=align)


_RE_CASE_AUTRE = re.compile(
    r"client|bon pour accord|direction|vu par|destinataire|ma[iî]tre d.ouvrage"
    r"|re[cç]u par|r[eé]ceptionn", re.IGNORECASE)


def _notre_case(champs):
    """Rang de la case où signer : la première qui n'est pas celle du client
    ou d'un autre, quel que soit l'ordre du modèle ; None s'il n'y en a pas."""
    # cle « autre » : posée par l'éditeur quand une case du client est
    # renommée ; son nouveau titre ne la rend jamais nôtre.
    return next((i for i, champ in enumerate(champs)
                 if champ.get("cle") != "autre"
                 and not _RE_CASE_AUTRE.search(" ".join(
                     [str(champ.get("libelle") or "")]
                     + [str(x) for x in champ.get("lignes") or []]))), None)


# ── lot 18-6 : déploiement des blocs de la fiche technique ──────────────────
# Même structure commune que les autres blocs : tableaux et paragraphes
# lus par le HTML et le Word. Une photo garde ses proportions : sa taille
# d'affichage tient dans la case, jamais étirée ni coupée.
def _cellule_photo(photo, max_largeur_mm, max_hauteur_mm, segments=None):
    ratio = photo["largeur"] / photo["hauteur"]
    largeur = min(max_largeur_mm, max_hauteur_mm * ratio)
    cellule = _cellule(segments or [])
    cellule["photo"] = {**photo, "largeur_mm": round(largeur, 2),
                        "hauteur_mm": round(largeur / ratio, 2)}
    return cellule


def _bloc_fiche(bloc, rang, titre_section=None, table=None,
                paragraphes=None):
    resolu = {"id": bloc["id"] if rang == 0 else f"{bloc['id']}-{rang + 1}",
              "genre": bloc["genre"], "largeur": "pleine",
              "alignement": "gauche", "titre": bloc.get("titre", "")}
    if titre_section:
        resolu["titre_section"] = titre_section
    if table is not None:
        resolu["table"] = table
    if paragraphes is not None:
        resolu["paragraphes"] = paragraphes
    return resolu


def _paragraphe(segments, style=""):
    if isinstance(segments, str):
        segments = [(segments, "")]
    return {"segments": [(str(t), s) for t, s in segments if t],
            "style": style, "fond": None}


def _produits_resolus(produits, bloc, contenu_mm, titre_section=None):
    resolus, rang = [], 0

    def ajouter(**kw):
        nonlocal rang
        titre = titre_section if rang == 0 else None
        resolus.append(_bloc_fiche(bloc, rang, titre_section=titre, **kw))
        rang += 1

    i = 0
    while i < len(produits):
        produit = produits[i]
        if produit["taille"] == "ligne":
            groupe = []
            while i < len(produits) and produits[i]["taille"] == "ligne":
                groupe.append(produits[i])
                i += 1
            avec_photo = any(p["photos"] for p in groupe)
            entetes = (["Photo"] if avec_photo else []) + [
                "Produit", "Quantité", "L'essentiel"]
            colonnes = [18, 34, 12, 36] if avec_photo else [40, 14, 46]
            lignes = [{"cellules": [_cellule(t, fond="bandeau")
                                    for t in entetes], "entete": True}]
            for p in groupe:
                detail = " · ".join(x for x in (
                    p["marque"],
                    f"Référence : {p['reference']}" if p["reference"] else "")
                    if x)
                cellules = []
                if avec_photo:
                    cellules.append(
                        _cellule_photo(p["photos"][0], 30, 24)
                        if p["photos"] else _cellule(""))
                cellules.append(_cellule(
                    [(p["nom"], "gras")]
                    + ([(detail, "gris")] if detail else [])))
                cellules.append(_cellule(p["quantite"], align="centre"))
                cellules.append(_cellule(p["essentiel"]))
                lignes.append({"cellules": cellules})
            ajouter(table={"colonnes": colonnes, "lignes": lignes})
            continue
        i += 1
        detail = " · ".join(x for x in (
            produit["marque"],
            f"Référence : {produit['reference']}"
            if produit["reference"] else "",
            f"Quantité : {produit['quantite']}"
            if produit["quantite"] else "") if x)
        paragraphes = [_paragraphe(produit["nom"], "sous-titre")]
        if detail:
            paragraphes.append(_paragraphe([(detail, "gris")], "detail"))
        ajouter(paragraphes=paragraphes)
        if produit["photos"]:
            nombre = len(produit["photos"])
            ajouter(table={
                "colonnes": [100 / nombre] * nombre, "sans_bordures": True,
                "lignes": [{"cellules": [
                    _cellule_photo(photo, contenu_mm / nombre - 4, 52)
                    for photo in produit["photos"]]}]})
        if produit["description"]:
            ajouter(paragraphes=[_paragraphe(produit["description"])])
        if produit["caracteristiques"]:
            lignes = [{"cellules": [_cellule("Caractéristique",
                                             fond="bandeau"),
                                    _cellule("Valeur", fond="bandeau")],
                       "entete": True}]
            lignes += [{"cellules": [_cellule(c["libelle"]),
                                     _cellule(c["valeur"])]}
                       for c in produit["caracteristiques"]]
            ajouter(table={"colonnes": [40, 60], "lignes": lignes})
        if produit["remarque"]:
            ajouter(paragraphes=[_paragraphe(
                [("Remarque : " + produit["remarque"], "italique")])])
    return resolus


def _options_resolues(fiche, bloc, contenu_mm):
    options = fiche["options"]
    resolus, rang = [], 0

    def ajouter(**kw):
        nonlocal rang
        titre = bloc.get("titre", "Options") if rang == 0 else None
        resolus.append(_bloc_fiche(bloc, rang, titre_section=titre, **kw))
        rang += 1

    for i, option in enumerate(options):
        lettre = chr(65 + i) if i < 26 else str(i + 1)
        titre = f"Option {lettre}" + (
            f" — {option['titre']}" if option["titre"] else "")
        paragraphes = [_paragraphe(titre, "sous-titre")]
        if option["texte"]:
            paragraphes.append(_paragraphe(option["texte"]))
        ajouter(paragraphes=paragraphes)
        for sous in _produits_resolus(option["produits"], bloc, contenu_mm):
            sous["id"] = f"{bloc['id']}-{rang + 1}"
            rang += 1
            resolus.append(sous)
        if option["remarque"]:
            ajouter(paragraphes=[_paragraphe(
                [("Remarque : " + option["remarque"], "italique")])])
    if fiche["comparaison"]:
        ajouter(paragraphes=[_paragraphe("Les options en bref",
                                         "sous-titre")])
        entetes = ["Critère"] + [
            f"Option {chr(65 + i) if i < 26 else i + 1}"
            for i in range(len(options))]
        reste = 66 / max(1, len(options))
        lignes = [{"cellules": [_cellule(t, fond="bandeau")
                                for t in entetes], "entete": True}]
        for ligne in fiche["comparaison"]:
            lignes.append({"cellules": [_cellule(ligne["critere"])] + [
                _cellule(v) for v in ligne["valeurs"]]})
        ajouter(table={"colonnes": [34] + [reste] * len(options),
                       "lignes": lignes})
    if fiche["choisir"]:
        ajouter(paragraphes=[_paragraphe("Comment choisir", "sous-titre"),
                             _paragraphe(fiche["choisir"])])
    return resolus


def _accessoires_resolus(accessoires, bloc, contenu_mm):
    lignes = []
    for i in range(0, len(accessoires), 2):
        cellules = []
        for accessoire in accessoires[i:i + 2]:
            segments = [(accessoire["nom"], "gras")]
            if accessoire["quantite"]:
                segments.append((f"Quantité : {accessoire['quantite']}",
                                 "gris"))
            if accessoire["usage"]:
                segments.append((accessoire["usage"], ""))
            cellules.append(
                _cellule_photo(accessoire["photo"], 36, 28, segments)
                if accessoire["photo"] else _cellule(segments))
        if len(cellules) == 1:
            vide = _cellule("")
            vide["fond"] = "aucun"
            cellules.append(vide)
        lignes.append({"cellules": cellules})
    return [_bloc_fiche(bloc, 0, titre_section=bloc.get("titre",
                                                        "Accessoires"),
                        table={"colonnes": [50, 50], "lignes": lignes})]


def _sections_resolues(sections, bloc, options):
    resolus = []
    for i, section in enumerate(sections):
        titre = bloc.get("titre", "") if options.get("titre_bloc") \
            and i == 0 else section.get("titre", "")
        paragraphes = []
        if section.get("texte"):
            paragraphes.append(_paragraphe(
                [(section["texte"], "note" if section.get("note") else "")],
                "flux" if section.get("flux") else ""))
        paragraphes += [_paragraphe("• " + point)
                        for point in section.get("points") or []]
        resolus.append(_bloc_fiche(bloc, i, titre_section=titre or None,
                                   paragraphes=paragraphes))
    return resolus


def resoudre_blocs(modele, prepare, ctx, inclure_caches=False):
    """Structure commune : le HTML et le Word lisent exactement ceci.
    inclure_caches (aperçu de l'éditeur seulement, jamais PDF/Word) :
    les blocs cachés ou vides reviennent comme repères à leur place,
    pour pouvoir les choisir et les remontrer."""
    reglages = ctx["reglages"]
    valeurs, listes = prepare["valeurs"], prepare["listes"]
    # Numérotation des blocs article/annexe du modèle (renvois
    # {article:id} / {annexe:id} résolus depuis les ids stables).
    rangs_article, rangs_annexe = {}, {}
    for b in modele["blocs"]:
        if b["genre"] == "article" and b.get("visible", True):
            rangs_article[b["id"]] = len(rangs_article) + 1
        elif b["genre"] == "annexe" and b.get("visible", True):
            cle = b["id"][len("annexe-"):] if b["id"].startswith(
                "annexe-") else b["id"]
            rangs_annexe[cle] = len(rangs_annexe) + 1
    valeurs_articles = prepare.get("valeurs_articles") or {}

    def substituer(texte):
        def renvoi(m):
            table = rangs_article if m.group(1) == "article" \
                else rangs_annexe
            if m.group(2) in table:
                return _texte_renvoi(m, table[m.group(2)])
            return f"[{m.group(1)} introuvable : {m.group(2)}]"
        texte = _RE_RENVOI.sub(renvoi, texte or "")
        return _RE_CHAMP_ARTICLE.sub(
            lambda m: valeurs_articles.get(m.group(1), m.group(0)), texte)

    resolus = []
    pose_faite = False
    for bloc in modele["blocs"]:
        genre, options = bloc["genre"], bloc.get("options") or {}
        source = bloc.get("source")
        cache = not bloc.get("visible", True)
        if not cache and options.get("cacher_si_vide") and (
                not ctx["vierge"]
                or modele.get("type") == "fiche_technique"):
            # Lot 18-6 : un bloc sans donnée n'apparaît pas, même sur
            # le modèle vierge (ni titre, ni tableau vide).
            contenu = listes.get(source, valeurs.get(source)) if source else None
            if genre == "options":
                fiche = prepare.get("fiche") or {}
                contenu = contenu or fiche.get("comparaison") \
                    or fiche.get("choisir")
            cache = not contenu
        if cache:
            if inclure_caches:
                resolus.append({
                    "id": bloc["id"], "genre": genre,
                    "largeur": bloc.get("largeur", "pleine"),
                    "alignement": bloc.get("alignement", "gauche"),
                    "titre": bloc.get("titre", ""), "cache": True,
                    "visible": bool(bloc.get("visible", True))})
            continue
        resolu = {"id": bloc["id"], "genre": genre,
                  "largeur": bloc.get("largeur", "pleine"),
                  "alignement": bloc.get("alignement", "gauche"),
                  "titre": bloc.get("titre", "")}
        if genre == "entete":
            resolu["entete"] = True
        elif genre == "titre":
            # Lot 18-6 : le titre de la fiche vient des données.
            if valeurs.get("titre_fiche"):
                resolu["titre"] = valeurs["titre_fiche"]
            resolu["sous_titre"] = valeurs.get("sous_titre", "")
        elif genre == "pied":
            resolu["pied"] = ligne_pied(reglages)
        elif genre == "informations":
            champs = bloc.get("champs") or []
            if not ctx["vierge"]:
                champs = [c for c in champs
                          if _texte(valeurs.get(c.get("cle")))
                          or _texte(options.get("texte"))]
            lignes = []
            for i in range(0, len(champs), 2):
                paire = champs[i:i + 2]
                cellules = []
                for champ in paire:
                    cellules.append(_cellule(champ["libelle"], fond="libelle"))
                    cellules.append(_cellule(
                        _texte(valeurs.get(champ.get("cle")))
                        or _texte(options.get("texte")),
                        span=3 if len(paire) == 1 and len(champs) > 1 else 1))
                lignes.append({"cellules": cellules})
            resolu["table"] = {"colonnes": [17, 33, 17, 33], "lignes": lignes}
        elif genre in ("texte", "encadre"):
            contenu = _texte(valeurs.get(source)) or _texte(
                options.get("texte"))
            resolu["table"] = {"colonnes": [100], "lignes": [
                {"cellules": [_cellule(bloc.get("titre", ""), fond="bandeau")],
                 "entete": True},
                {"cellules": [_cellule(
                    contenu, fond="encadre" if genre == "encadre" else None)],
                 "hauteur_mm": 10 if not contenu else None},
            ]}
        elif genre in ("liste", "cases"):
            elements = listes.get(source) or [
                ligne for ligne in _texte(options.get("texte")).splitlines()
                if ligne.strip()]
            if genre == "liste":
                colonnes = [13, 87] if bloc.get("largeur") == "demi" \
                    else [7, 93]
                entetes = ["N°", bloc.get("titre", "")]
            else:
                colonnes = [7, 83, 10]
                entetes = ["N°", bloc.get("titre", ""), "Fait"]
            lignes = [{"cellules": [
                _cellule(t, fond="bandeau",
                         align="centre" if i != 1 else "gauche")
                for i, t in enumerate(entetes)], "entete": True}]
            for n, element in enumerate(elements, 1):
                if isinstance(element, dict):
                    texte, fait = _texte(element.get("texte")), \
                        bool(element.get("fait"))
                else:
                    texte, fait = _texte(element), False
                cellules = [_cellule("", align="centre", numero=n),
                            _cellule(texte, liste=(genre == "liste"))]
                if genre == "cases":
                    cellules.append(_cellule(
                        [("☑" if fait else "☐", "case")], align="centre"))
                lignes.append({"cellules": cellules})
            if not elements:
                lignes.append({"cellules": [_cellule("", align="centre",
                                                     numero=1), _cellule("")]
                               + ([_cellule("☐", align="centre")]
                                  if genre == "cases" else [])})
            resolu["table"] = {"colonnes": colonnes, "lignes": lignes}
        elif genre == "tableau":
            champs = bloc.get("champs") or []
            lignes = [{"cellules": [
                _cellule(c["libelle"], fond="bandeau",
                         align=c.get("alignement", "gauche")) for c in champs],
                "entete": True}]
            for rang in listes.get(source) or []:
                lignes.append({"cellules": [
                    _cellule_valeur(rang.get(c.get("cle")), c) for c in champs]})
            if len(lignes) == 1:
                lignes.append({"cellules": [_cellule("") for _ in champs]})
            # Lot 18-6 : titre de section numéroté et note en petit
            # sous le tableau (composition, performances, départs).
            if options.get("titre_section") and bloc.get("titre"):
                resolu["titre_section"] = bloc["titre"]
            note = _texte(valeurs.get(options.get("note_source")))
            if note and champs:
                lignes.append({"cellules": [
                    _cellule([(note, "note")], span=len(champs))]})
            resolu["table"] = {
                "colonnes": [c.get("largeur", 10) for c in champs],
                "lignes": lignes}
        elif genre in ("produits", "options", "accessoires", "sections"):
            # Lot 18-6 : déploiement comme les articles des contrats.
            contenu_mm = 210 - 2 * modele["theme"]["marges"]
            fiche = prepare.get("fiche") or {}
            if genre == "produits":
                resolus += _produits_resolus(
                    listes.get(source) or [], bloc, contenu_mm,
                    titre_section=bloc.get("titre", "Produits"))
            elif genre == "options":
                resolus += _options_resolues(fiche, bloc, contenu_mm)
            elif genre == "accessoires":
                resolus += _accessoires_resolus(
                    listes.get(source) or [], bloc, contenu_mm)
            else:
                resolus += _sections_resolues(
                    listes.get(source) or [], bloc, options)
            continue
        elif genre == "article":
            titre = substituer(bloc.get("titre", ""))
            rang = rangs_article.get(bloc["id"], 0)
            resolu["table"] = {"colonnes": [100], "lignes": [
                {"cellules": [_cellule([
                    (f"Article {rang}. {titre}" if titre
                     else f"Article {rang}.", "titre-article"),
                    (substituer(options.get("texte", "")), "")])]}]}
        elif genre == "annexe":
            cle = bloc["id"][len("annexe-"):] if bloc["id"].startswith(
                "annexe-") else bloc["id"]
            rang = rangs_annexe.get(cle, 0)
            lignes = [{"cellules": [_cellule(
                f"Annexe {rang}. {substituer(bloc.get('titre', ''))}",
                fond="bandeau")], "entete": True}]
            if _texte(options.get("texte")):
                lignes.append({"cellules": [_cellule(
                    substituer(options["texte"]))]})
            resolu["table"] = {"colonnes": [100], "lignes": lignes}
        elif genre == "articles":
            # Un article = une ligne (titre + texte) : le titre n'est
            # jamais seul en bas de page et la ligne n'est pas coupée
            # (tr break-inside avoid / cantSplit Word).
            lignes = [{"cellules": [_cellule(
                [(a["titre"], "titre-article"), (a["texte"], "")])]}
                for a in listes.get(source) or []]
            if not lignes:
                lignes = [{"cellules": [_cellule("")]}]
            resolu["table"] = {"colonnes": [100], "lignes": lignes}
        elif genre == "totaux":
            calcule = prepare.get("calcule")
            lignes = []
            if calcule and calcule.get("remise_totale"):
                lignes.append({"cellules": [
                    _cellule("Total avant remise"),
                    _cellule(formater_montant(calcule["total_brut"]),
                             align="droite")]})
                lignes.append({"cellules": [
                    _cellule("Remise"),
                    _cellule("- " + formater_montant(calcule["remise_totale"]),
                             align="droite")]})
            if calcule:
                lignes += [
                    {"cellules": [_cellule("Total HT"),
                                  _cellule([(formater_montant(
                                      calcule["total_ht"]), "gras")],
                                      align="droite")]},
                    {"cellules": [
                        _cellule(f"TVA {formater_nombre(calcule['tva_pct'])} %"),
                        _cellule([(formater_montant(
                            calcule["montant_tva"]), "gras")],
                            align="droite")]},
                    {"cellules": [
                        _cellule("Total TTC", fond="bandeau"),
                        _cellule(formater_montant(calcule["total_ttc"])
                                 + " F CFA", fond="bandeau", align="droite")]},
                ]
            else:
                lignes += [
                    {"cellules": [_cellule("Total HT"), _cellule("")]},
                    {"cellules": [_cellule("TVA 18 %"), _cellule("")]},
                    {"cellules": [_cellule("Total TTC", fond="bandeau"),
                                  _cellule("", fond="bandeau")]},
                ]
            resolu["table"] = {"colonnes": [46, 54], "lignes": lignes}
        elif genre == "montant_lettres":
            calcule = prepare.get("calcule")
            texte = montant_en_lettres(calcule["total_ttc"]) if calcule else ""
            resolu["table"] = {"colonnes": [100], "lignes": [
                {"cellules": [_cellule(bloc.get("titre", "Montant en lettres"),
                                       fond="bandeau")], "entete": True},
                {"cellules": [_cellule([(texte, "gras")])],
                 "hauteur_mm": 8 if not texte else None},
            ]}
        elif genre == "signatures":
            champs = bloc.get("champs") or []
            cellules = []
            for champ in champs:
                libelle = _resoudre_gabarit(champ.get("libelle", ""), reglages)
                segments = [(libelle, "libelle-signature")] if libelle else []
                for ligne in champ.get("lignes") or []:
                    texte = _resoudre_gabarit(ligne, reglages)
                    if texte:
                        segments.append((texte, "gris"))
                if cellules:
                    cellules.append({"segments": [], "fond": "aucun",
                                     "align": "gauche", "span": 1,
                                     "liste": False, "numero": None})
                cellules.append(_cellule(segments))
            ecarts = max(0, len(champs) - 1)
            largeur_cadre = (100 - 2.2 * ecarts) / max(1, len(champs))
            colonnes = []
            for i in range(len(champs)):
                if i:
                    colonnes.append(2.2)
                colonnes.append(largeur_cadre)
            hauteur_mm = 29
            images = ctx.get("signature_cachet") or {}
            notre_case = _notre_case(champs)
            # Une seule pose, même si le bloc signatures est dupliqué
            # dans l'éditeur : toujours notre case, jamais celle du
            # client, quel que soit l'ordre des blocs.
            if images and notre_case is not None and not pose_faite:
                contenu_mm = 210 - 2 * modele["theme"]["marges"]
                zone_mm = contenu_mm * largeur_cadre / 100 - 4
                case = cellules[2 * notre_case]      # une case d'écart entre deux
                lignes_texte = len(case["segments"])
                haut_texte = 2.0 + lignes_texte * 4.6
                poses, bas = _placement_signature_cachet(
                    images, zone_mm, haut_texte)
                case["images"] = poses
                pose_faite = True
                hauteur_mm = max(29, round(bas + 2, 2))
            resolu["table"] = {
                "colonnes": colonnes,
                "lignes": [{"cellules": cellules,
                            "hauteur_mm": hauteur_mm,
                            "sans_coupure": True}],
                "signatures": True}
        resolus.append(resolu)
    # Lot 18-6 : titres de blocs visibles numérotés par le code,
    # seulement s'il y en a au moins trois, sans trou (un bloc absent
    # ne compte pas).
    titres = [b for b in resolus if b.get("titre_section")]
    if len(titres) >= 3:
        for rang, b in enumerate(titres, 1):
            b["titre_section"] = f"{rang}. {b['titre_section']}"
    images = ctx.get("signature_cachet") or {}
    if images and not pose_faite:
        # Modèle sans case à nous : bas à droite du contenu, dans un
        # espace réservé (rien n'est recouvert), avant le pied.
        contenu_mm = 210 - 2 * modele["theme"]["marges"]
        poses, bas = _placement_signature_cachet(
            images, contenu_mm, 0, a_droite=True)
        bloc = {"id": "signature-cachet", "genre": "signature-cachet",
                "largeur": "pleine", "alignement": "droite", "titre": "",
                "images": poses, "hauteur_mm": round(bas + 2, 2)}
        rang = next((i for i, b in enumerate(resolus)
                     if b["genre"] == "pied"), len(resolus))
        resolus.insert(rang, bloc)
    return resolus


def grouper_rangees(resolus):
    """Blocs demi-page côte à côte (grille pleine/demi, jamais au pixel)."""
    rangees, i = [], 0
    while i < len(resolus):
        bloc = resolus[i]
        if bloc["largeur"] == "demi" and i + 1 < len(resolus) \
                and resolus[i + 1]["largeur"] == "demi" \
                and resolus[i + 1]["genre"] not in ("entete", "titre", "pied"):
            rangees.append([bloc, resolus[i + 1]])
            i += 2
        else:
            rangees.append([bloc])
            i += 1
    return rangees


# ── rendu HTML (aperçu et PDF : un seul générateur) ─────────────────────────
def _segments_html(cellule):
    morceaux = []
    for texte, style in cellule["segments"]:
        if not texte:
            continue
        echappe = html.escape(texte).replace("\n", "<br>")
        if style == "gras":
            morceaux.append(f"<strong>{echappe}</strong>")
        elif style == "gris":
            morceaux.append(f'<span class="gris">{echappe}</span>')
        elif style == "note":
            morceaux.append(f'<span class="note-fiche">{echappe}</span>')
        elif style == "italique":
            morceaux.append(f'<span class="italique">{echappe}</span>')
        elif style == "titre-article":
            morceaux.append(
                f'<span class="article-titre">{echappe}</span>')
        elif style == "libelle-signature":
            morceaux.append(f'<span class="signature-titre">{echappe}</span>')
        elif style == "etat":
            couleur = couleur_etat(texte[2:] if texte.startswith("● ") else texte)
            morceaux.append(
                f'<span class="etat" style="color:{couleur}">{echappe}</span>')
        elif style == "case":
            morceaux.append(f'<span class="case">{echappe}</span>')
        else:
            morceaux.append(echappe)
    joint = "<br>".join(morceaux)
    return joint if joint else "&nbsp;"


def _images_html(poses, images):
    """Signature/cachet posés en mm (mêmes poses que le Word)."""
    morceaux = []
    for pose in poses or []:
        image = (images or {}).get(pose["genre"])
        if not image:
            continue
        morceaux.append(
            f'<img class="img-signature-cachet" '
            f'data-genre="{pose["genre"]}" '
            f'alt="{"Signature" if pose["genre"] == "signature" else "Cachet"}" '
            f'style="left:{pose["x_mm"]}mm;top:{pose["y_mm"]}mm;'
            f'width:{pose["largeur_mm"]}mm;height:{pose["hauteur_mm"]}mm;'
            f'z-index:{2 if pose["genre"] == "signature" else 1}" '
            f'src="data:image/png;base64,'
            + base64.b64encode(image["octets"]).decode() + '">')
    return "".join(morceaux)


def _table_html(bloc, images=None):
    table = bloc["table"]
    total = sum(table["colonnes"]) or 100
    cols = "".join(f'<col style="width:{c / total * 100:.2f}%">'
                   for c in table["colonnes"])
    entetes, corps = [], []
    for ligne in table["lignes"]:
        cellules = []
        for cellule in ligne["cellules"]:
            balise = "th" if ligne.get("entete") else "td"
            classes = []
            if cellule["fond"] == "aucun":
                classes.append("sans-bordure")
            elif cellule["fond"]:
                classes.append("fond-" + cellule["fond"])
            if cellule["align"] != "gauche":
                classes.append("al-" + cellule["align"])
            if cellule.get("images"):
                classes.append("cellule-signatures")
            attributs = f' class="{" ".join(classes)}"' if classes else ""
            if cellule["span"] > 1:
                attributs += f' colspan="{cellule["span"]}"'
            contenu = _segments_html(cellule) \
                + _images_html(cellule.get("images"), images)
            if cellule.get("photo"):
                # Lot 18-6 : photo et légende dans la même cellule,
                # proportions gardées (largeur/hauteur en mm).
                photo = cellule["photo"]
                mime = "image/png" if photo["ext"] == "png" \
                    else "image/jpeg"
                figure = (
                    f'<figure class="photo-fiche">'
                    f'<img alt="{html.escape(photo["alt"], quote=True)}" '
                    f'style="width:{photo["largeur_mm"]}mm;'
                    f'height:{photo["hauteur_mm"]}mm" '
                    f'src="data:{mime};base64,'
                    + base64.b64encode(photo["octets"]).decode() + '">')
                if photo.get("legende"):
                    figure += (f'<figcaption>'
                               f'{html.escape(photo["legende"])}'
                               f'</figcaption>')
                figure += "</figure>"
                contenu = figure + (contenu if any(
                    t for t, _s in cellule["segments"]) else "")
            if cellule.get("numero") is not None:
                contenu = str(cellule["numero"])
            cellules.append(f"<{balise}{attributs}>{contenu}</{balise}>")
        style = ""
        if ligne.get("hauteur_mm"):
            style = f' style="height:{ligne["hauteur_mm"]}mm"'
        classe = ' class="sans-coupure"' if ligne.get("sans_coupure") else ""
        rendu = f"<tr{classe}{style}>{''.join(cellules)}</tr>"
        (entetes if ligne.get("entete") else corps).append(rendu)
    thead = f"<thead>{''.join(entetes)}</thead>" if entetes else ""
    classe = "bloc-table sans-bordures" if table.get("sans_bordures") \
        else "bloc-table"
    return (f'<table class="{classe}"><colgroup>{cols}</colgroup>{thead}'
            f"<tbody>{''.join(corps)}</tbody></table>")


def _logo_effectif(modele, reglages):
    """Logo effectif {fichier, taille_mm, position} : surcharge du
    modèle (lot 18-1 B) sinon réglages globaux, défauts historiques
    pour les anciens dictionnaires sans réglage de logo."""
    logo = {"fichier": (reglages.get("societe") or {}).get("logo") or "",
            "taille_mm": (reglages.get("logo") or {}).get(
                "taille_mm", LOGO_DEFAUT["taille_mm"]),
            "position": (reglages.get("logo") or {}).get(
                "position", LOGO_DEFAUT["position"])}
    logo.update(modele.get("logo") or {})
    return logo


def generer_html(modele, prepare, ctx, inclure_pied=True, compactage=0,
                 reperes_caches=False):
    """HTML A4 complet, sans script ni réseau (CSP fermée, logo en data:).
    Sert à l'aperçu (cadre isolé) et au PDF. compactage (lot 18-2B
    point 7, une page par défaut) : 1 = espaces entre blocs réduits,
    2 = + marges intérieures des tableaux réduites, 3 = + texte à
    10 pt au minimum. Jamais de texte coupé ni raccourci.
    reperes_caches (éditeur seulement) : repères data-cache des blocs
    cachés/vides, jamais dans le PDF."""
    theme = modele["theme"]
    reglages = ctx["reglages"]
    societe, service = reglages["societe"], reglages["service"]
    logo = _logo_effectif(modele, reglages)
    logo_taille = float(logo["taille_mm"])
    logo_hauteur_max = round(logo_taille * 19 / 52, 2)
    logo_octets, logo_ext = lire_logo(reglages, logo["fichier"])
    if logo_octets:
        mime = "image/png" if logo_ext == "png" else "image/jpeg"
        logo_html = (f'<img class="logo" alt="Logo" '
                     f'style="max-width:{logo_taille}mm;'
                     f'max-height:{logo_hauteur_max}mm" '
                     f'src="data:{mime};base64,'
                     + base64.b64encode(logo_octets).decode() + '">')
    else:
        logo_html = (
            f'<div class="logo-vide" style="width:'
            f'{round(logo_taille * 42 / 52, 2)}mm;height:'
            f'{round(logo_taille * 18 / 52, 2)}mm">VOTRE LOGO</div>')
    marges = theme["marges"]
    taille = min(theme["taille"], 10) if compactage >= 3 else theme["taille"]
    espace_bloc = 1.5 if compactage >= 1 else 4
    padding_cellule = "0.6mm 1.2mm" if compactage >= 2 else "1.5mm 2mm"
    orientation = ctx.get("orientation") or TYPES.get(
        modele.get("type"), {}).get("orientation")
    paysage = orientation == "paysage"
    css = f"""
@page {{ size: A4{' landscape' if paysage else ''}; margin: {marges}mm; }}
* {{ box-sizing: border-box; }}
body {{ font-family: "{theme['police']}", Arial, sans-serif;
  font-size: {taille}pt; line-height: 1.35; color: {theme['couleur_texte']};
  margin: 0; }}
.rangee {{ display: flex; gap: 4mm; align-items: flex-start; }}
.bloc {{ margin-bottom: {espace_bloc}mm; }}
.bloc.demi {{ width: calc(50% - 2mm); flex: none; }}
.bloc.demi.droite-seul {{ margin-left: auto; }}
.entete {{ display: flex; justify-content: space-between; align-items: flex-start; }}
.entete-logo-droite {{ flex-direction: row-reverse; }}
.entete-logo-droite .entete-infos {{ text-align: left; }}
.entete-logo-centre {{ flex-direction: column; align-items: center; }}
.entete-logo-centre .entete-infos {{ text-align: center; }}
.logo {{ max-width: 52mm; max-height: 19mm; object-fit: contain; }}
.logo-vide {{ width: 42mm; height: 18mm; background: {theme['fond_encadre']};
  color: #66757d; display: flex; align-items: center; justify-content: center;
  letter-spacing: 1px; font-size: 10pt; }}
.entete-infos {{ text-align: right; }}
.bloc-cache {{ border: 0.6pt dashed {theme['couleur_vive']};
  color: #66757d; padding: 2mm; font-size: 9.5pt; }}
.entete-societe {{ font-weight: 700; font-size: 13pt; }}
.entete-service {{ font-weight: 700; font-size: 12pt;
  color: {theme['couleur_principale']}; }}
.entete-ligne {{ color: #66757d; font-size: 9.5pt; }}
h1.titre-doc {{ font-size: 26pt; line-height: 1.1; margin: {1 if compactage >= 1 else 2}mm 0 0;
  color: {theme['couleur_principale']}; font-weight: 700; }}
.sous-titre {{ color: #66757d; font-size: 12pt; margin-top: 0.5mm; }}
table.bloc-table {{ width: calc(100% - 1px); border-collapse: collapse;
  table-layout: fixed; }}
.bloc-table th, .bloc-table td {{ border: 0.6pt solid {theme['couleur_vive']};
  padding: {padding_cellule}; text-align: left; vertical-align: top;
  overflow-wrap: anywhere; }}
.bloc-table thead {{ display: table-header-group; }}
.bloc-table tr {{ break-inside: avoid; }}
.bloc-table tr.sans-coupure {{ break-inside: avoid; page-break-inside: avoid; }}
.bloc.garder-ensemble {{ break-inside: avoid; page-break-inside: avoid; }}
.fond-bandeau {{ background: {theme['fond_encadre']};
  color: {theme['couleur_texte']}; font-weight: 700; }}
.fond-libelle {{ background: {_eclaircir(theme['fond_encadre'])};
  color: {theme['couleur_principale']}; font-weight: 700; }}
.fond-encadre {{ background: {theme['fond_encadre']}; }}
.bloc-table td.sans-bordure {{ border: none; padding: 0; }}
.al-centre {{ text-align: center !important; }}
.al-droite {{ text-align: right !important; }}
.gris {{ color: #66757d; }}
.etat {{ font-weight: 700; }}
.case {{ color: {theme['couleur_principale']}; font-size: 12pt; }}
.signature-titre {{ color: {theme['couleur_principale']}; font-weight: 700; }}
.article-titre {{ color: {theme['couleur_principale']}; font-weight: 700; }}
.bloc-table td.cellule-signatures {{ position: relative; overflow: visible; }}
.zone-signature-cachet {{ position: relative; }}
.img-signature-cachet {{ position: absolute; object-fit: contain; }}
.pied {{ border-top: 0.6pt solid {theme['couleur_vive']}; padding-top: 2mm;
  display: flex; justify-content: space-between; color: #66757d;
  font-size: 8.5pt; }}
"""
    if modele.get("type") == "fiche_technique":
        # Lot 18-6 : couleurs du thème seulement, aucun trait sur le
        # bord gauche ; titre jamais séparé de son premier contenu,
        # photo et légende jamais séparées.
        css += f"""
h2.titre-section {{ font-size: 13pt; margin: 2mm 0 1.5mm;
  color: {theme['couleur_principale']}; break-after: avoid;
  page-break-after: avoid; }}
.paragraphes p {{ margin: 0 0 1.5mm; }}
.paragraphes p.sous-titre {{ font-weight: 700; font-size: 11.5pt;
  color: {theme['couleur_principale']}; margin-top: 2mm;
  break-after: avoid; page-break-after: avoid; }}
.paragraphes p.detail {{ break-after: avoid; page-break-after: avoid; }}
.paragraphes p.flux {{ font-weight: 700; text-align: center;
  background: {theme['fond_encadre']}; padding: 2mm; }}
.note-fiche {{ opacity: 0.75; font-size: 9pt; }}
.italique {{ font-style: italic; }}
figure.photo-fiche {{ margin: 0 0 1mm; break-inside: avoid;
  page-break-inside: avoid; }}
figure.photo-fiche img {{ display: block; object-fit: contain; }}
figure.photo-fiche figcaption {{ opacity: 0.75; font-size: 9pt;
  margin-top: 0.5mm; }}
table.bloc-table.sans-bordures th, table.bloc-table.sans-bordures td {{
  border: none; padding: 1mm 2mm 1mm 0; }}
"""
    morceaux = []
    for rangee in grouper_rangees(resoudre_blocs(
            modele, prepare, ctx, inclure_caches=reperes_caches)):
        rendus = []
        for bloc in rangee:
            classes = "bloc" + (" demi" if bloc["largeur"] == "demi" else "")
            if bloc["genre"] in ("totaux", "signatures", "montant_lettres"):
                classes += " garder-ensemble"
            if bloc["genre"] == "articles":
                classes += " articles"
            if bloc["largeur"] == "demi" and len(rangee) == 1 \
                    and bloc["alignement"] == "droite":
                classes += " droite-seul"
            if bloc.get("cache"):
                libelle = bloc["titre"] or bloc["genre"]
                etat = "caché" if not bloc.get("visible", True) \
                    else "vide avec l'exemple"
                contenu = (f'<div class="bloc-cache">Bloc {etat} : '
                           f'{html.escape(libelle)}</div>')
            elif bloc["genre"] == "entete":
                droite = [f'<div class="entete-societe">'
                          f'{html.escape(societe["nom"])}</div>']
                if service["nom"]:
                    droite.append(f'<div class="entete-service">'
                                  f'{html.escape(service["nom"])}</div>')
                for ligne in lignes_entete(reglages):
                    droite.append(f'<div class="entete-ligne">'
                                  f'{html.escape(ligne)}</div>')
                contenu = (f'<div class="entete entete-logo-'
                           f'{logo["position"]}">{logo_html}'
                           f'<div class="entete-infos">{"".join(droite)}'
                           f"</div></div>")
            elif bloc["genre"] == "titre":
                contenu = f'<h1 class="titre-doc">{html.escape(bloc["titre"])}</h1>'
                if bloc.get("sous_titre"):
                    contenu += (f'<div class="sous-titre">'
                                f'{html.escape(bloc["sous_titre"])}</div>')
            elif bloc["genre"] == "pied":
                if not inclure_pied:
                    continue
                pages = "Page … / …" if ctx.get("une_page") is False \
                    else "Page 1 / 1"
                contenu = (f'<div class="pied"><span>'
                           f'{html.escape(bloc["pied"])}</span>'
                           f"<span>{pages}</span></div>")
            elif bloc["genre"] == "signature-cachet":
                contenu = (
                    f'<div class="zone-signature-cachet" '
                    f'style="height:{bloc["hauteur_mm"]}mm">'
                    + _images_html(bloc.get("images"),
                                   ctx.get("signature_cachet"))
                    + "</div>")
            else:
                contenu = ""
                if bloc.get("titre_section"):
                    contenu += (f'<h2 class="titre-section">'
                                f'{html.escape(bloc["titre_section"])}'
                                f'</h2>')
                if bloc.get("paragraphes") is not None:
                    paragraphes = []
                    for paragraphe in bloc["paragraphes"]:
                        classe = paragraphe.get("style") or ""
                        attribut = f' class="{classe}"' if classe else ""
                        paragraphes.append(
                            f"<p{attribut}>"
                            + _segments_html(paragraphe) + "</p>")
                    contenu += ('<div class="paragraphes">'
                                + "".join(paragraphes) + "</div>")
                if bloc.get("table") is not None:
                    contenu += _table_html(bloc,
                                           ctx.get("signature_cachet"))
            attributs = f'data-bloc="{html.escape(bloc["id"], quote=True)}"'
            if bloc.get("cache"):
                attributs += ' data-cache="1"'
            if reperes_caches:
                genre = html.escape(bloc["genre"], quote=True)
                attributs += f' data-genre="{genre}"'
            rendus.append(f'<div class="{classes}" {attributs}>'
                          f"{contenu}</div>")
        if rendus:
            morceaux.append(f'<div class="rangee">{"".join(rendus)}</div>'
                            if len(rangee) > 1 else rendus[0])
    titre_doc = ctx.get("titre_doc") or "Document"
    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:">
<title>{html.escape(titre_doc)}</title><style>{css}</style></head>
<body>{''.join(morceaux)}</body></html>"""


# ── rendu Word .docx (bibliothèque standard : zipfile + XML) ────────────────
def _x(texte):
    # Un caractère de contrôle rend le fichier illisible pour Word.
    propre = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]",
                    "", str(texte))
    return html.escape(propre, quote=True)


def _hex(couleur):
    return couleur.lstrip("#").upper()


class _Docx:
    def __init__(self, modele, reglages, compactage=0, images=None,
                 orientation=None):
        # Mêmes réglages que le PDF retenu (point 7) : 1 espaces,
        # 2 marges intérieures des tableaux, 3 texte à 10 pt minimum.
        self.compactage = compactage
        self.theme = modele["theme"]
        self.taille_texte = min(self.theme["taille"], 10) \
            if compactage >= 3 else self.theme["taille"]
        self.reglages = reglages
        self.marges_twips = int(self.theme["marges"] * 56.7)
        self.paysage = orientation == "paysage"
        self.largeur_contenu = (16838 if self.paysage else 11906) \
            - 2 * self.marges_twips
        self.logo_reglage = _logo_effectif(modele, reglages)
        self.logo_octets, self.logo_ext = lire_logo(
            reglages, self.logo_reglage["fichier"])
        # Lot 18-2 F : signature/cachet à poser (mêmes poses que le PDF).
        self.images = images or {}
        self.numerotations = 0
        self.corps = []
        # Lot 18-6 : photos de la fiche, intégrées au fichier (une
        # copie par empreinte, relations dans _paquet).
        self.photos = {}
        self.photo_rang = 0
        self.image_rang = 0

    def _image_ancree(self, pose, x_mm, y_mm):
        """Image flottante ancrée au paragraphe courant : x depuis la
        marge, y depuis le paragraphe. Cachet derrière (behindDoc),
        signature devant ; aucune hauteur ajoutée au texte."""
        genre = pose["genre"]
        cx = int(pose["largeur_mm"] * 36000)
        cy = int(pose["hauteur_mm"] * 36000)
        derriere = 1 if genre == "cachet" else 0
        rang = 1 if genre == "cachet" else 2
        nom = "Signature" if genre == "signature" else "Cachet"
        rid = "rIdSignature" if genre == "signature" else "rIdCachet"
        return (
            '<w:r><w:drawing>'
            f'<wp:anchor distT="0" distB="0" distL="0" distR="0" '
            f'simplePos="0" relativeHeight="{rang}" '
            f'behindDoc="{derriere}" locked="0" layoutInCell="1" '
            f'allowOverlap="1" '
            f'xmlns:wp="http://schemas.openxmlformats.org/'
            f'drawingml/2006/wordprocessingDrawing">'
            '<wp:simplePos x="0" y="0"/>'
            f'<wp:positionH relativeFrom="margin">'
            f'<wp:posOffset>{int(x_mm * 36000)}</wp:posOffset>'
            f'</wp:positionH>'
            f'<wp:positionV relativeFrom="paragraph">'
            f'<wp:posOffset>{int(y_mm * 36000)}</wp:posOffset>'
            f'</wp:positionV>'
            f'<wp:extent cx="{cx}" cy="{cy}"/>'
            '<wp:effectExtent l="0" t="0" r="0" b="0"/>'
            '<wp:wrapNone/>'
            f'<wp:docPr id="{10 + rang}" name="{nom}"/>'
            '<a:graphic xmlns:a="http://schemas.openxmlformats.org/'
            'drawingml/2006/main"><a:graphicData uri="http://schemas.'
            'openxmlformats.org/drawingml/2006/picture">'
            '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/'
            'drawingml/2006/picture"><pic:nvPicPr>'
            f'<pic:cNvPr id="{10 + rang}" name="{genre}"/>'
            '<pic:cNvPicPr/></pic:nvPicPr>'
            f'<pic:blipFill><a:blip r:embed="{rid}"/>'
            '<a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            f'<pic:spPr><a:xfrm><a:off x="0" y="0"/>'
            f'<a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            '<a:prstGeom prst="rect"/></pic:spPr></pic:pic>'
            '</a:graphicData></a:graphic></wp:anchor>'
            '</w:drawing></w:r>')

    def _run(self, texte, gras=False, couleur=None, taille=None, italique=False):
        police = _x(self.theme["police"])
        sz = int((taille or self.taille_texte) * 2)
        props = [f'<w:rFonts w:ascii="{police}" w:hAnsi="{police}" '
                 f'w:cs="{police}"/>']      # ordre imposé par le format
        if gras:
            props.append("<w:b/>")
        if italique:
            props.append("<w:i/>")
        if couleur:
            props.append(f'<w:color w:val="{_hex(couleur)}"/>')
        props += [f'<w:sz w:val="{sz}"/>', f'<w:szCs w:val="{sz}"/>']
        lignes = "<w:br/>".join(
            f'<w:t xml:space="preserve">{_x(ligne)}</w:t>'
            for ligne in str(texte).replace("\r\n", "\n").split("\n"))
        return f"<w:r><w:rPr>{''.join(props)}</w:rPr>{lignes}</w:r>"

    def _paragraphe(self, runs, align=None, style=None, avant=0, apres=0,
                    numerotation=None, garder_suivant=False, exact=False):
        props = []
        if style:
            props.append(f'<w:pStyle w:val="{style}"/>')
        if garder_suivant:
            props.append("<w:keepNext/>")
        if numerotation:
            props.append(
                f"<w:numPr><w:ilvl w:val=\"0\"/>"
                f'<w:numId w:val="{numerotation}"/></w:numPr>')
        props.append("<w:wordWrap/>")
        ligne = 'w:line="20" w:lineRule="exact"' if exact \
            else 'w:line="276" w:lineRule="auto"'
        props.append(f'<w:spacing w:before="{avant}" w:after="{apres}" '
                     f'{ligne}/>')
        if align:
            props.append(f'<w:jc w:val="{align}"/>')
        return f"<w:p><w:pPr>{''.join(props)}</w:pPr>{''.join(runs)}</w:p>"

    def _runs_cellule(self, cellule):
        runs = []
        for i, (texte, style) in enumerate(cellule["segments"]):
            if not texte:
                continue
            if runs:
                runs.append("<w:r><w:br/></w:r>")
            if style == "gras":
                couleur_gras = self.theme["couleur_texte"] \
                    if cellule["fond"] == "bandeau" else None
                runs.append(self._run(texte, gras=True,
                                      couleur=couleur_gras))
            elif style == "gris":
                runs.append(self._run(texte, couleur="#66757d"))
            elif style == "note":
                runs.append(self._run(
                    texte, couleur=self.theme["couleur_texte"], taille=9))
            elif style == "italique":
                runs.append(self._run(texte, italique=True))
            elif style == "titre-article":
                runs.append(self._run(
                    texte, gras=True,
                    couleur=self.theme["couleur_principale"]))
            elif style == "libelle-signature":
                runs.append(self._run(
                    texte, gras=True,
                    couleur=self.theme["couleur_principale"]))
            elif style == "etat":
                mot = texte[2:] if texte.startswith("● ") else texte
                runs.append(self._run(texte, gras=True,
                                      couleur=couleur_etat(mot)))
            elif style == "case":
                runs.append(self._run(
                    texte, couleur=self.theme["couleur_principale"],
                    taille=12))
            else:
                gras = cellule["fond"] in ("bandeau", "libelle")
                couleur = None
                if cellule["fond"] == "bandeau":
                    couleur = self.theme["couleur_texte"]
                elif cellule["fond"] == "libelle":
                    couleur = self.theme["couleur_principale"]
                runs.append(self._run(texte, gras=gras, couleur=couleur))
        return runs

    def _image_inline(self, photo):
        """Photo intégrée au Word, proportions gardées (extent en mm
        calculé à la résolution), texte alternatif = légende sinon
        nom du produit."""
        empreinte = hashlib.sha256(photo["octets"]).hexdigest()
        if empreinte not in self.photos:
            self.photo_rang += 1
            self.photos[empreinte] = {
                "rid": f"rIdPhoto{self.photo_rang}",
                "nom": f"photo{self.photo_rang}.{photo['ext']}",
                "ext": photo["ext"],
                "octets": photo.get("octets_word") or photo["octets"]}
        rid = self.photos[empreinte]["rid"]
        cx = int(photo["largeur_mm"] * 36000)
        cy = int(photo["hauteur_mm"] * 36000)
        # Photo de téléphone : on tourne l'image. Comme Word l'écrit
        # lui-même, sa taille est celle d'avant rotation, et effectExtent
        # réserve la place qu'elle prend en plus une fois debout.
        rotation = photo.get("rotation") or 0
        ax, ay = (cy, cx) if rotation in (90, 270) else (cx, cy)
        plus_l, plus_h = max(0, (cx - ax) // 2), max(0, (cy - ay) // 2)
        tourner = f' rot="{rotation * 60000}"' if rotation else ""
        self.image_rang += 1
        identifiant = 100 + self.image_rang  # unique, même photo répétée
        alt = _x(photo.get("alt") or "Photo")
        return (
            '<w:r><w:drawing>'
            '<wp:inline distT="0" distB="0" distL="0" distR="0" '
            'xmlns:wp="http://schemas.openxmlformats.org/'
            'drawingml/2006/wordprocessingDrawing">'
            f'<wp:extent cx="{ax}" cy="{ay}"/>'
            f'<wp:effectExtent l="{plus_l}" t="{plus_h}" r="{plus_l}" '
            f'b="{plus_h}"/>'
            f'<wp:docPr id="{identifiant}" name="Photo" descr="{alt}"/>'
            '<a:graphic xmlns:a="http://schemas.openxmlformats.org/'
            'drawingml/2006/main"><a:graphicData uri="http://schemas.'
            'openxmlformats.org/drawingml/2006/picture">'
            '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/'
            'drawingml/2006/picture"><pic:nvPicPr>'
            f'<pic:cNvPr id="{identifiant}" name="photo" descr="{alt}"/>'
            '<pic:cNvPicPr/></pic:nvPicPr>'
            f'<pic:blipFill><a:blip r:embed="{rid}"/>'
            '<a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            f'<pic:spPr><a:xfrm{tourner}><a:off x="0" y="0"/>'
            f'<a:ext cx="{ax}" cy="{ay}"/></a:xfrm>'
            '<a:prstGeom prst="rect"/></pic:spPr></pic:pic>'
            '</a:graphicData></a:graphic></wp:inline></w:drawing></w:r>')

    def _paragraphes(self, bloc):
        morceaux = []
        for paragraphe in bloc.get("paragraphes") or []:
            style = paragraphe.get("style") or ""
            if style == "sous-titre":
                runs = [self._run(
                    texte, gras=True, taille=11.5,
                    couleur=self.theme["couleur_principale"])
                    for texte, _s in paragraphe["segments"]]
                morceaux.append(self._paragraphe(
                    runs, avant=120, apres=60, garder_suivant=True))
            elif style == "flux":
                runs = [self._run(texte, gras=True)
                        for texte, _s in paragraphe["segments"]]
                morceaux.append(self._paragraphe(
                    runs, align="center", avant=60, apres=60))
            else:
                morceaux.append(self._paragraphe(
                    self._runs_cellule(paragraphe), apres=60,
                    garder_suivant=style == "detail"))
        return "".join(morceaux)

    def _table(self, bloc, largeur_dxa):
        table = bloc["table"]
        total = sum(table["colonnes"]) or 100
        largeurs = [max(200, int(largeur_dxa * c / total))
                    for c in table["colonnes"]]
        # Somme exacte : ni dépassement ni retrait caché.
        largeurs[-1] = max(200, largeurs[-1]
                           + largeur_dxa - sum(largeurs))
        if table.get("sans_bordures"):
            bordure = ('<w:tblBorders>' + "".join(
                f'<w:{cote} w:val="nil" w:sz="0" w:space="0" '
                f'w:color="auto"/>'
                for cote in ("top", "left", "bottom", "right",
                             "insideH", "insideV")) + "</w:tblBorders>")
        else:
            bordure = (f'<w:tblBorders>'
                       + "".join(
                           f'<w:{cote} w:val="single" w:sz="4" w:space="0" '
                           f'w:color="{_hex(self.theme["couleur_vive"])}"/>'
                           for cote in ("top", "left", "bottom", "right",
                                        "insideH", "insideV"))
                       + "</w:tblBorders>")
        align_table = {"droite": "right", "centre": "center"}.get(
            bloc["alignement"], "left")
        marge_v, marge_h = (20, 60) if self.compactage >= 2 else (60, 110)
        props = (f'<w:tblPr><w:tblW w:w="{largeur_dxa}" w:type="dxa"/>'
                 f'<w:jc w:val="{align_table}"/>'
                 f'<w:tblInd w:w="0" w:type="dxa"/>'
                 f'{bordure}<w:tblLayout w:type="fixed"/>'
                 f'<w:tblCellMar><w:top w:w="{marge_v}" w:type="dxa"/>'
                 f'<w:left w:w="{marge_h}" w:type="dxa"/>'
                 f'<w:bottom w:w="{marge_v}" w:type="dxa"/>'
                 f'<w:right w:w="{marge_h}" w:type="dxa"/>'
                 f'</w:tblCellMar></w:tblPr>')
        grille = ("<w:tblGrid>" + "".join(
            f'<w:gridCol w:w="{w}"/>' for w in largeurs) + "</w:tblGrid>")
        numerotation = None
        if bloc["genre"] == "liste":
            self.numerotations += 1
            numerotation = self.numerotations
        lignes = []
        for rang, ligne in enumerate(table["lignes"]):
            row_props = ["<w:cantSplit/>"]
            if ligne.get("hauteur_mm"):
                row_props.append(
                    f'<w:trHeight w:val="{int(ligne["hauteur_mm"] * 56.7)}" '
                    f'w:hRule="atLeast"/>')
            if ligne.get("entete"):
                row_props.append("<w:tblHeader/>")
            cellules = []
            for j, cellule in enumerate(ligne["cellules"]):
                span = cellule["span"]
                largeur_cellule = sum(largeurs[j:j + span])
                cell_props = [f'<w:tcW w:w="{largeur_cellule}" w:type="dxa"/>']
                if span > 1:
                    cell_props.append(f'<w:gridSpan w:val="{span}"/>')
                if cellule["fond"] in ("bandeau", "encadre"):
                    cell_props.append(
                        f'<w:shd w:val="clear" w:fill="'
                        f'{_hex(self.theme["fond_encadre"])}"/>')
                elif cellule["fond"] == "libelle":
                    cell_props.append(
                        f'<w:shd w:val="clear" w:fill="'
                        f'{_hex(_eclaircir(self.theme["fond_encadre"]))}"/>')
                if cellule["fond"] == "aucun":
                    cell_props.append(
                        '<w:tcBorders>' + "".join(
                            f'<w:{c} w:val="nil" w:sz="0" w:space="0" '
                            f'w:color="auto"/>' for c in
                            ("top", "left", "bottom", "right"))
                        + '</w:tcBorders>')
                cell_props.append('<w:vAlign w:val="top"/>')
                align = {"centre": "center", "droite": "right"}.get(
                    cellule["align"])
                if cellule.get("numero") is not None and numerotation:
                    paragraphe = self._paragraphe(
                        [], align="center", numerotation=numerotation)
                elif cellule.get("numero") is not None:
                    paragraphe = self._paragraphe(
                        [self._run(str(cellule["numero"]))], align="center")
                else:
                    ancres = [self._image_ancree(
                        pose, pose["x_mm"], max(0.0, pose["y_mm"] - 1.0))
                        for pose in cellule.get("images") or []
                        if pose["genre"] in self.images]
                    paragraphe = self._paragraphe(
                        ancres + self._runs_cellule(cellule), align=align,
                        garder_suivant=bloc["genre"] in (
                            "totaux", "montant_lettres")
                        and rang < len(table["lignes"]) - 1)
                    if cellule.get("photo"):
                        # Lot 18-6 : photo, légende et texte dans la
                        # même cellule (ligne jamais coupée).
                        photo = cellule["photo"]
                        morceaux = [self._paragraphe(
                            [self._image_inline(photo)],
                            garder_suivant=bool(photo.get("legende")))]
                        if photo.get("legende"):
                            morceaux.append(self._paragraphe(
                                [self._run(
                                    photo["legende"],
                                    couleur=self.theme["couleur_texte"],
                                    taille=9)],
                                apres=40))
                        if any(t for t, _s in cellule["segments"]):
                            morceaux.append(paragraphe)
                        paragraphe = "".join(morceaux)
                cellules.append(
                    f"<w:tc><w:tcPr>{''.join(cell_props)}</w:tcPr>"
                    f"{paragraphe}</w:tc>")
            lignes.append(f"<w:tr><w:trPr>{''.join(row_props)}</w:trPr>"
                          f"{''.join(cellules)}</w:tr>")
        return f"<w:tbl>{props}{grille}{''.join(lignes)}</w:tbl>"

    def _entete(self):
        # Lot 18-1 B : taille et place du logo réglables (global ou
        # seulement ce modèle), même rendu que le HTML/PDF. Défaut
        # 52 mm à gauche = rendu historique.
        societe, service = self.reglages["societe"], self.reglages["service"]
        position = self.logo_reglage["position"]
        taille = float(self.logo_reglage["taille_mm"])
        align_logo = {"gauche": "left", "centre": "center",
                      "droite": "right"}[position]
        align_infos = {"gauche": "right", "centre": "center",
                       "droite": "left"}[position]
        if self.logo_octets:
            _, larg_px, haut_px = analyser_logo(self.logo_octets)
            ratio = larg_px / haut_px
            larg_mm = min(taille, taille * 19 / 52 * ratio)
            haut_mm = larg_mm / ratio
            cx, cy = int(larg_mm * 36000), int(haut_mm * 36000)
            cellule_logo = (
                f'<w:p><w:pPr><w:jc w:val="{align_logo}"/></w:pPr>'
                '<w:r><w:drawing>'
                f'<wp:inline distT="0" distB="0" distL="0" distR="0" '
                f'xmlns:wp="http://schemas.openxmlformats.org/'
                f'drawingml/2006/wordprocessingDrawing">'
                f'<wp:extent cx="{cx}" cy="{cy}"/>'
                '<wp:docPr id="1" name="Logo"/>'
                '<a:graphic xmlns:a="http://schemas.openxmlformats.org/'
                'drawingml/2006/main"><a:graphicData uri="http://schemas.'
                'openxmlformats.org/drawingml/2006/picture">'
                '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/'
                'drawingml/2006/picture"><pic:nvPicPr>'
                '<pic:cNvPr id="0" name="logo"/><pic:cNvPicPr/></pic:nvPicPr>'
                '<pic:blipFill><a:blip r:embed="rIdLogo"/>'
                '<a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
                f'<pic:spPr><a:xfrm><a:off x="0" y="0"/>'
                f'<a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
                '<a:prstGeom prst="rect"/></pic:spPr></pic:pic>'
                '</a:graphicData></a:graphic></wp:inline></w:drawing>'
                '</w:r></w:p>')
            largeur_logo_mm = taille
        else:
            cellule_logo = self._paragraphe(
                [self._run("VOTRE LOGO", couleur="#66757d")],
                align="center", avant=int(260 * taille / 52),
                apres=int(260 * taille / 52))
            largeur_logo_mm = taille * 42 / 52
        infos = [self._paragraphe(
            [self._run(societe["nom"], gras=True, taille=13)],
            align=align_infos)]
        if service["nom"]:
            infos.append(self._paragraphe(
                [self._run(service["nom"], gras=True, taille=12,
                           couleur=self.theme["couleur_principale"])],
                align=align_infos))
        for ligne in lignes_entete(self.reglages):
            infos.append(self._paragraphe(
                [self._run(ligne, couleur="#66757d", taille=9.5)],
                align=align_infos))
        fond = (f'<w:shd w:val="clear" '
                f'w:fill="{_hex(self.theme["fond_encadre"])}"/>'
                if not self.logo_octets else "")
        bordures = (
            '<w:tblBorders>'
            + "".join(f'<w:{c} w:val="nil" w:sz="0" w:space="0" '
                      f'w:color="auto"/>' for c in
                      ("top", "left", "bottom", "right", "insideH",
                       "insideV"))
            + '</w:tblBorders><w:tblLayout w:type="fixed"/>'
              '<w:tblCellMar><w:left w:w="0" w:type="dxa"/>'
              '<w:right w:w="0" w:type="dxa"/></w:tblCellMar>')
        if position == "centre":
            return (
                f'<w:tbl><w:tblPr><w:tblW w:w="{self.largeur_contenu}" '
                f'w:type="dxa"/><w:tblInd w:w="0" w:type="dxa"/>'
                f'{bordures}</w:tblPr><w:tblGrid>'
                f'<w:gridCol w:w="{self.largeur_contenu}"/></w:tblGrid>'
                f'<w:tr><w:tc><w:tcPr><w:tcW '
                f'w:w="{self.largeur_contenu}" w:type="dxa"/>{fond}'
                f'<w:vAlign w:val="center"/></w:tcPr>{cellule_logo}'
                f'</w:tc></w:tr>'
                f'<w:tr><w:tc><w:tcPr><w:tcW '
                f'w:w="{self.largeur_contenu}" w:type="dxa"/>'
                f'<w:vAlign w:val="top"/></w:tcPr>{"".join(infos)}'
                f'</w:tc></w:tr></w:tbl>')
        demi = int(min(largeur_logo_mm * 56.7,
                       self.largeur_contenu - 40 * 56.7))
        reste = self.largeur_contenu - demi
        cellule_logo = (
            f'<w:tc><w:tcPr><w:tcW w:w="{demi}" w:type="dxa"/>{fond}'
            f'<w:vAlign w:val="center"/></w:tcPr>{cellule_logo}</w:tc>')
        cellule_infos = (
            f'<w:tc><w:tcPr><w:tcW w:w="{reste}" w:type="dxa"/>'
            f'<w:vAlign w:val="top"/></w:tcPr>{"".join(infos)}</w:tc>')
        cellules = (cellule_logo + cellule_infos if position == "gauche"
                    else cellule_infos + cellule_logo)
        colonnes = (f'<w:gridCol w:w="{demi}"/><w:gridCol w:w="{reste}"/>'
                    if position == "gauche" else
                    f'<w:gridCol w:w="{reste}"/><w:gridCol w:w="{demi}"/>')
        return (
            f'<w:tbl><w:tblPr><w:tblW w:w="{self.largeur_contenu}" '
            f'w:type="dxa"/><w:tblInd w:w="0" w:type="dxa"/>'
            f'{bordures}</w:tblPr><w:tblGrid>{colonnes}</w:tblGrid>'
            f'<w:tr>{cellules}</w:tr></w:tbl>')


    def _bloc(self, bloc, largeur_dxa):
        if bloc["genre"] == "entete":
            return self._entete()
        if bloc["genre"] == "titre":
            morceaux = [self._paragraphe(
                [self._run(bloc["titre"], gras=True, taille=26,
                           couleur=self.theme["couleur_principale"])],
                style="Heading1",
                avant=60 if self.compactage >= 1 else 140,
                garder_suivant=True)]
            if bloc.get("sous_titre"):
                morceaux.append(self._paragraphe(
                    [self._run(bloc["sous_titre"], couleur="#66757d",
                               taille=12)],
                    apres=40 if self.compactage >= 1 else 160,
                    garder_suivant=True))
            return "".join(morceaux)
        if bloc["genre"] == "pied":
            return ""           # pied de page Word (footer), avec numéros
        if bloc["genre"] == "signature-cachet":
            # Espace réservé en bas à droite : paragraphe de la hauteur
            # des images, ancres aux mêmes poses que le PDF.
            ancres = [self._image_ancree(pose, pose["x_mm"], pose["y_mm"])
                      for pose in bloc.get("images") or []
                      if pose["genre"] in self.images]
            hauteur = int(bloc["hauteur_mm"] * 56.7)
            return (f'<w:p><w:pPr><w:spacing w:before="0" w:after="0" '
                    f'w:line="{hauteur}" w:lineRule="exact"/></w:pPr>'
                    f'{"".join(ancres)}</w:p>')
        morceaux = []
        if bloc.get("titre_section"):
            # Lot 18-6 : titre jamais séparé de son premier contenu.
            morceaux.append(self._paragraphe(
                [self._run(bloc["titre_section"], gras=True, taille=13,
                           couleur=self.theme["couleur_principale"])],
                avant=140, apres=80, garder_suivant=True))
        if bloc.get("paragraphes") is not None:
            morceaux.append(self._paragraphes(bloc))
        if bloc.get("table") is not None:
            morceaux.append(self._table(bloc, largeur_dxa))
        return "".join(morceaux)

    def construire(self, resolus, titre_doc):
        rangees = grouper_rangees(resolus)
        for i, rangee in enumerate(rangees):
            if len(rangee) == 2:
                ecart = int(4 * 56.7)
                demi = (self.largeur_contenu - ecart) // 2
                cellules = []
                for bloc in rangee:
                    cellules.append(
                        f'<w:tc><w:tcPr><w:tcW w:w="{demi}" w:type="dxa"/>'
                        f'<w:vAlign w:val="top"/></w:tcPr>'
                        # Une cellule finit toujours par un paragraphe,
                        # sinon Word déclare le fichier endommagé.
                        f'{self._bloc(bloc, demi)}'
                        '<w:p><w:pPr><w:spacing w:before="0" w:after="0" '
                        'w:line="20" w:lineRule="exact"/></w:pPr></w:p>'
                        '</w:tc>')
                self.corps.append(
                    f'<w:tbl><w:tblPr><w:tblW w:w="{self.largeur_contenu}" '
                    'w:type="dxa"/><w:tblInd w:w="0" w:type="dxa"/>'
                    '<w:tblBorders>'
                    + "".join(f'<w:{c} w:val="nil" w:sz="0" w:space="0" '
                              f'w:color="auto"/>' for c in
                              ("top", "left", "bottom", "right", "insideH",
                               "insideV"))
                    + f'</w:tblBorders><w:tblLayout w:type="fixed"/>'
                      '<w:tblCellMar><w:left w:w="0" w:type="dxa"/>'
                      '<w:right w:w="0" w:type="dxa"/></w:tblCellMar>'
                      '</w:tblPr><w:tblGrid>'
                      f'<w:gridCol w:w="{demi}"/>'
                      f'<w:gridCol w:w="{ecart}"/>'
                      f'<w:gridCol w:w="{demi}"/></w:tblGrid>'
                      f'<w:tr>{cellules[0]}'
                      f'<w:tc><w:tcPr><w:tcW w:w="{ecart}" w:type="dxa"/>'
                      f'</w:tcPr><w:p/></w:tc>{cellules[1]}</w:tr></w:tbl>')
            else:
                bloc = rangee[0]
                largeur = self.largeur_contenu // 2 \
                    if bloc["largeur"] == "demi" else self.largeur_contenu
                rendu = self._bloc(bloc, largeur)
                if rendu:
                    self.corps.append(rendu)
            if i < len(rangees) - 1:
                self.corps.append(self._paragraphe(
                    [self._run("", taille=4)],
                    apres=60,
                    exact=self.compactage >= 1))
        return self._paquet(titre_doc)

    def _pied_xml(self):
        pied = ligne_pied(self.reglages)
        police = _x(self.theme["police"])
        champ = lambda nom: (  # noqa: E731
            f'<w:r><w:rPr><w:rFonts w:ascii="{police}" w:hAnsi="{police}"/>'
            f'<w:color w:val="66757D"/><w:sz w:val="17"/></w:rPr>'
            f'<w:fldChar w:fldCharType="begin"/></w:r>'
            f'<w:r><w:instrText xml:space="preserve"> {nom} </w:instrText></w:r>'
            f'<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
            f'<w:r><w:rPr><w:color w:val="66757D"/><w:sz w:val="17"/></w:rPr>'
            f'<w:t>1</w:t></w:r>'
            f'<w:r><w:fldChar w:fldCharType="end"/></w:r>')
        return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:ftr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:p><w:pPr><w:pBdr><w:top w:val="single" w:sz="4" w:space="6" w:color="{_hex(self.theme['couleur_vive'])}"/></w:pBdr>
<w:tabs><w:tab w:val="right" w:pos="{self.largeur_contenu}"/></w:tabs></w:pPr>
<w:r><w:rPr><w:rFonts w:ascii="{police}" w:hAnsi="{police}"/><w:color w:val="66757D"/><w:sz w:val="17"/></w:rPr><w:t xml:space="preserve">{_x(pied)}</w:t></w:r>
<w:r><w:tab/></w:r>
<w:r><w:rPr><w:rFonts w:ascii="{police}" w:hAnsi="{police}"/><w:color w:val="66757D"/><w:sz w:val="17"/></w:rPr><w:t xml:space="preserve">Page </w:t></w:r>
{champ('PAGE')}
<w:r><w:rPr><w:color w:val="66757D"/><w:sz w:val="17"/></w:rPr><w:t xml:space="preserve"> / </w:t></w:r>
{champ('NUMPAGES')}
</w:p></w:ftr>"""

    def _paquet(self, titre_doc):
        police = _x(self.theme["police"])
        sz = int(self.taille_texte * 2)
        section = (
            f'<w:sectPr><w:footerReference w:type="default" r:id="rIdFooter"/>'
            + (f'<w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/>'
             if self.paysage else
             f'<w:pgSz w:w="11906" w:h="16838"/>')
            + f'<w:pgMar w:top="{self.marges_twips}" '
            f'w:bottom="{self.marges_twips}" w:left="{self.marges_twips}" '
            f'w:right="{self.marges_twips}" w:header="0" '
            f'w:footer="{max(200, self.marges_twips // 2)}" w:gutter="0"/>'
            f'</w:sectPr>')
        document = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
<w:body>{''.join(self.corps)}{section}</w:body></w:document>"""
        styles = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="{police}" w:hAnsi="{police}"/><w:color w:val="{_hex(self.theme['couleur_texte'])}"/><w:sz w:val="{sz}"/></w:rPr></w:rPrDefault></w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>
<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:pPr><w:outlineLvl w:val="0"/></w:pPr><w:rPr><w:b/><w:color w:val="{_hex(self.theme['couleur_principale'])}"/><w:sz w:val="52"/></w:rPr></w:style>
</w:styles>"""
        nums = "".join(
            f'<w:num w:numId="{n}"><w:abstractNumId w:val="0"/></w:num>'
            for n in range(1, self.numerotations + 1))
        numbering = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:numbering xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/><w:lvlText w:val="%1"/><w:lvlJc w:val="center"/><w:pPr><w:ind w:left="0" w:hanging="0"/></w:pPr></w:lvl></w:abstractNum>
{nums}</w:numbering>"""
        parametres_doc = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:defaultTabStop w:val="720"/>
<w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat>
</w:settings>"""
        rels_doc = [
            ('rIdSettings', 'settings.xml',
             'http://schemas.openxmlformats.org/officeDocument/2006/'
             'relationships/settings'),
            ('rIdStyles', 'styles.xml',
             'http://schemas.openxmlformats.org/officeDocument/2006/'
             'relationships/styles'),
            ('rIdNumbering', 'numbering.xml',
             'http://schemas.openxmlformats.org/officeDocument/2006/'
             'relationships/numbering'),
            ('rIdFooter', 'footer1.xml',
             'http://schemas.openxmlformats.org/officeDocument/2006/'
             'relationships/footer'),
        ]
        if self.logo_octets:
            rels_doc.append(('rIdLogo', f'media/logo.{self.logo_ext}',
                             'http://schemas.openxmlformats.org/officeDocument/'
                             '2006/relationships/image'))
        for genre, rid in (("signature", "rIdSignature"),
                           ("cachet", "rIdCachet")):
            if genre in self.images:
                rels_doc.append(
                    (rid, f'media/{genre}.png',
                     'http://schemas.openxmlformats.org/officeDocument/'
                     '2006/relationships/image'))
        for photo in self.photos.values():
            rels_doc.append(
                (photo["rid"], f'media/{photo["nom"]}',
                 'http://schemas.openxmlformats.org/officeDocument/'
                 '2006/relationships/image'))
        rels_xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                    '<Relationships xmlns="http://schemas.openxmlformats.org/'
                    'package/2006/relationships">'
                    + "".join(f'<Relationship Id="{i}" Type="{t}" '
                              f'Target="{cible}"/>'
                              for i, cible, t in rels_doc)
                    + "</Relationships>")
        types_contenu = [
            ('rels', 'application/vnd.openxmlformats-package.'
                     'relationships+xml'),
            ('xml', 'application/xml'),
        ]
        if self.logo_octets:
            types_contenu.append(
                (self.logo_ext, 'image/png' if self.logo_ext == 'png'
                 else 'image/jpeg'))
        if self.images and all(e != 'png' for e, _ in types_contenu):
            types_contenu.append(('png', 'image/png'))
        for photo in self.photos.values():
            if all(e != photo["ext"] for e, _ in types_contenu):
                types_contenu.append(
                    (photo["ext"], 'image/png' if photo["ext"] == 'png'
                     else 'image/jpeg'))
        content_types = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/'
            'content-types">'
            + "".join(f'<Default Extension="{e}" ContentType="{t}"/>'
                      for e, t in types_contenu)
            + '<Override PartName="/word/document.xml" ContentType="'
              'application/vnd.openxmlformats-officedocument.'
              'wordprocessingml.document.main+xml"/>'
              '<Override PartName="/word/settings.xml" ContentType="'
              'application/vnd.openxmlformats-officedocument.'
              'wordprocessingml.settings+xml"/>'
              '<Override PartName="/word/styles.xml" ContentType="'
              'application/vnd.openxmlformats-officedocument.'
              'wordprocessingml.styles+xml"/>'
              '<Override PartName="/word/numbering.xml" ContentType="'
              'application/vnd.openxmlformats-officedocument.'
              'wordprocessingml.numbering+xml"/>'
              '<Override PartName="/word/footer1.xml" ContentType="'
              'application/vnd.openxmlformats-officedocument.'
              'wordprocessingml.footer+xml"/>'
              '<Override PartName="/docProps/core.xml" ContentType="'
              'application/vnd.openxmlformats-package.core-properties+xml"/>'
              '</Types>')
        core = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:title>{_x(titre_doc)}</dc:title></cp:coreProperties>"""
        racine_rels = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/'
            'package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/'
            'officeDocument/2006/relationships/officeDocument" '
            'Target="word/document.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/'
            'package/2006/relationships/metadata/core-properties" '
            'Target="docProps/core.xml"/></Relationships>')
        import io
        tampon = io.BytesIO()
        with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", content_types)
            z.writestr("_rels/.rels", racine_rels)
            z.writestr("word/document.xml", document)
            z.writestr("word/settings.xml", parametres_doc)
            z.writestr("word/styles.xml", styles)
            z.writestr("word/numbering.xml", numbering)
            z.writestr("word/footer1.xml", self._pied_xml())
            z.writestr("word/_rels/document.xml.rels", rels_xml)
            z.writestr("docProps/core.xml", core)
            if self.logo_octets:
                z.writestr(f"word/media/logo.{self.logo_ext}",
                           self.logo_octets)
            for genre in ("signature", "cachet"):
                if genre in self.images:
                    z.writestr(f"word/media/{genre}.png",
                               self.images[genre]["octets"])
            for photo in self.photos.values():
                z.writestr(f'word/media/{photo["nom"]}', photo["octets"])
        return tampon.getvalue()


def generer_docx(modele, prepare, ctx, compactage=0):
    resolus = resoudre_blocs(modele, prepare, ctx)
    return _Docx(modele, ctx["reglages"], compactage,
                 ctx.get("signature_cachet"),
                 orientation=ctx.get("orientation") or TYPES.get(
                     modele.get("type"), {}).get("orientation")).construire(
        resolus, ctx.get("titre_doc") or "Document")


# ── PDF : Chromium de Playwright via src/pdf.py (mêmes protections) ─────────
def generer_pdf_document(page_html, sortie, marges_mm, pied, paysage=False):
    script = os.path.join(RACINE, "pdf.py")
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    kwargs = {}
    if os.name == "nt":
        kwargs["creationflags"] = CREATE_NO_WINDOW
    try:
        res = subprocess.run(
            [sys.executable, script, "--html", "--marge", str(marges_mm),
             f"--pied={pied}"] + (["--paysage"] if paysage else [])
            + [sortie],
            input=page_html.encode("utf-8"), capture_output=True,
            timeout=32, env=env, **kwargs)
    except subprocess.TimeoutExpired:
        raise Erreur("PDF impossible : délai dépassé")
    except Exception:
        raise Erreur("PDF impossible : génération impossible")
    if res.returncode != 0 or not os.path.isfile(sortie) \
            or os.path.getsize(sortie) == 0:
        sortie_texte = res.stdout.decode("utf-8", errors="replace")
        raison = "génération impossible"
        for ligne in reversed(sortie_texte.splitlines()):
            if ligne.lower().startswith("pdf impossible"):
                raison = ligne.split(":", 1)[-1].strip() or raison
                break
        raise Erreur(f"PDF impossible : {raison}")


def compter_pages_pdf(octets):
    """Nombre de pages d'un PDF (Chromium/Skia : objets /Type /Page en
    clair, /Count de l'arbre des pages en secours). 0 = illisible."""
    if not octets or not octets.startswith(b"%PDF"):
        return 0
    pages = len(re.findall(rb"/Type\s*/Page(?![\w])", octets))
    if pages:
        return pages
    comptes = [int(n) for n in re.findall(rb"/Count\s+(\d+)", octets)]
    return max(comptes) if comptes else 0


def _pdf_une_page(modele, prepare, ctx, reglages, dossier):
    """Une page par défaut (point 7) : génère le PDF, compte ses pages,
    et si besoin réduit dans cet ordre — espaces entre blocs, marges
    intérieures des tableaux, texte à 10 pt au minimum. Si ça ne tient
    toujours pas, mise en page normale (2 pages ou plus). Aucun texte
    coupé ni raccourci. Rend (compactage retenu, octets du PDF) ; le
    Word utilise le même compactage."""
    niveaux = [0, 1, 2]
    if modele["theme"]["taille"] > 10:
        niveaux.append(3)
    normal = None
    for niveau in niveaux:
        page_html = generer_html(modele, prepare, ctx, inclure_pied=False,
                                 compactage=niveau)
        fd, tmp_pdf = tempfile.mkstemp(prefix=".marexgen-doc-",
                                       suffix=".pdf", dir=dossier)
        os.close(fd)
        try:
            _paysage = (ctx.get("orientation") or TYPES.get(
                modele.get("type"), {}).get("orientation")) == "paysage"
            generer_pdf_document(
                page_html, tmp_pdf, modele["theme"]["marges"],
                ligne_pied(reglages),
                **({"paysage": True} if _paysage else {}))
            with open(tmp_pdf, "rb") as f:
                octets = f.read()
        finally:
            if os.path.exists(tmp_pdf):
                os.unlink(tmp_pdf)
        if niveau == 0:
            normal = octets
        pages = compter_pages_pdf(octets)
        if pages == 1 or pages == 0:
            # 0 = comptage impossible : on garde ce PDF tel quel,
            # sans empiler des réductions à l'aveugle.
            return niveau, octets
        if niveau == 0 and pages > 2:
            break               # jamais sur une page : pas de PDF inutile
    return 0, normal


# ── création d'un document (Word + PDF + JSON, même nom) ────────────────────
_CLES_INTERDITES = {"signature", "signatures", "cachet", "bon_pour_accord",
                    "bon_pour_accord_client"}
_CLES_TOTAUX_IA = {"total", "total_ht", "total_ttc", "montant_tva", "ttc",
                   "ht", "montant_en_lettres"}


def _valeur_chemin(donnees, chemin):
    courant = donnees
    for morceau in chemin.split("."):
        if not isinstance(courant, dict):
            return None
        courant = courant.get(morceau)
    return courant


def valider_donnees(type_doc, donnees):
    """Obligatoires manquantes : question courte, jamais d'invention
    (prix, n° de série, nom, date)."""
    if not isinstance(donnees, dict):
        raise Erreur("données : objet JSON attendu")
    retirer_vides(normaliser_donnees(donnees))
    manquants = []
    for champ in TYPES[type_doc]["champs"]:
        if not champ.get("obligatoire"):
            continue
        valeur = _valeur_chemin(donnees, champ["cle"])
        if valeur is None or (isinstance(valeur, str) and not valeur.strip()) \
                or (isinstance(valeur, list) and not valeur):
            manquants.append(champ["libelle"])
    if type_doc in ("devis", "devis_contrat") \
            and isinstance(donnees.get("lignes"), list):
        for i, ligne in enumerate(donnees["lignes"], 1):
            if not isinstance(ligne, dict) \
                    or not _texte(ligne.get("designation")):
                manquants.append(f"Désignation de la ligne {i}")
            elif ligne.get("prix_unitaire") in (None, ""):
                manquants.append(f"Prix unitaire de la ligne {i}")
    if manquants:
        raise Erreur("Il manque : " + ", ".join(manquants)
                     + ". Peux-tu me les donner ?", manquants=manquants)


def _fusionner(base, dessus):
    resultat = copy.deepcopy(base)
    for cle, valeur in dessus.items():
        if isinstance(valeur, dict) and isinstance(resultat.get(cle), dict):
            resultat[cle] = _fusionner(resultat[cle], valeur)
        else:
            resultat[cle] = copy.deepcopy(valeur)
    return resultat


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


def _nom_libre(dossier, base, extensions):
    candidat, n = base, 1
    while any(os.path.exists(os.path.join(dossier, candidat + ext))
              for ext in extensions):
        n += 1
        candidat = f"{base}-{n}"
    return candidat


def creer_document(type_doc, donnees=None, vierge=False, exemple=False,
                   dossier_sortie=None, avec_json=True, formats=None,
                   signature=False, cachet=False,
                   _modele=None, _reglages=None):
    """formats : sous-ensemble de {"word", "pdf", "excel"} (excel : devis
    seulement). Défaut : Word + PDF, comme au lot 18-1.
    signature/cachet (lot 18-2 F) : posés seulement si demandés pour CE
    document (case cochée, ou "_signature"/"_cachet": true dans les
    données — pour SAM, la carte d'accord est exigée avant, voir
    bridge_autorisations). Jamais sur un vierge ni un exemple, jamais
    repris d'une version précédente.
    _modele/_reglages (lot 18-1 B, essai de l'éditeur seulement) :
    modèle candidat effectif au lieu du modèle utilisé appliqué —
    réservé à l'exemple, rien n'est validé ni numéroté pour de vrai.
    Sans eux, le modèle utilisé du type s'applique toujours
    (formulaire, SAM, vierge, nouvelle version)."""
    if type_doc not in TYPES:
        raise Erreur(f"type inconnu : {type_doc} "
                     f"({', '.join(TYPES)})")
    if _modele is not None and not exemple:
        raise Erreur("modèle candidat : essai d'exemple seulement")
    assurer_dossiers()
    reglages, avertissements = lire_reglages()
    if _reglages is not None:
        reglages = _reglages
    if _modele is not None:
        modele = _modele
    else:
        modele, avert_modele = lire_modele(type_doc, reglages)
        avertissements += avert_modele
    info = TYPES[type_doc]
    version_doc, numero_base = 1, None
    base_stocke, avenant = None, False
    lien_agenda = {}
    remplace = ""
    notes = []
    if vierge:
        donnees = {}
    elif exemple:
        donnees = copy.deepcopy(info["exemple"])
    else:
        donnees = normaliser_donnees(copy.deepcopy(donnees or {}))
        # Demandées pour ce document seulement, jamais stockées dans
        # les données (une nouvelle version repart sans, par défaut).
        demande_signature = donnees.pop("_signature", None) is True
        demande_cachet = donnees.pop("_cachet", None) is True
        signature = bool(signature) or demande_signature
        cachet = bool(cachet) or demande_cachet
        if formats is None and donnees.get("_formats"):
            formats = donnees.pop("_formats")
        else:
            donnees.pop("_formats", None)
        base_ref = donnees.pop("_base", None) or donnees.pop("base", None)
        saisie = donnees
        # Lot 18-4 B : document créé depuis une échéance de l'agenda —
        # le lien (élément + occurrence) est gardé à côté des données,
        # jamais imprimé ; l'échéance disparaît quand il existe.
        element_id = _texte(donnees.pop("_agenda_element_id", None))[:64]
        occurrence = _texte(donnees.pop("_agenda_occurrence", None))[:10]
        if element_id and re.fullmatch(r"\d{4}-\d{2}-\d{2}", occurrence):
            lien_agenda = {"element_id": element_id,
                           "occurrence": occurrence}
        if base_ref:
            stocke = _charger_base(base_ref, type_doc)
            base_stocke = stocke
            # Version d'avant : ne compte plus pour l'agenda ni le rapport.
            remplace = os.path.relpath(
                os.path.realpath(str(base_ref)),
                os.path.realpath(dossier_documents())).replace(os.sep, "/")
            if not lien_agenda and isinstance(stocke.get("agenda"), dict):
                lien_agenda = stocke["agenda"]
            ancien, nouveau = stocke["donnees"], donnees
            if _client_nom(nouveau) and _cle_registre(_client_nom(nouveau)) \
                    != _cle_registre(_client_nom(ancien)):
                # Autre client : rien de l'ancien (identifiant, contact,
                # adresse) ne doit rester sur le document.
                ancien = {k: v for k, v in ancien.items()
                          if k not in ("client", "contact", "adresse")}
            donnees = normaliser_donnees(_fusionner(
                normaliser_donnees(copy.deepcopy(ancien)), nouveau))
            version_doc = int(stocke.get("version_doc") or 1) + 1
            numero_base = stocke.get("numero_base") or stocke.get("numero")
            if numero_base:
                numero_base = re.sub(r"-V\d+$", "", str(numero_base))
        for cle in list(donnees):
            if cle in ("_signature", "_cachet"):
                donnees.pop(cle)      # jamais repris d'une autre version
            elif cle in _CLES_INTERDITES:
                donnees.pop(cle)
                notes.append("Signature/cachet non remplis par SAM.")
            elif cle in _CLES_TOTAUX_IA:
                donnees.pop(cle)
                notes.append("Total fourni ignoré : recalculé par le code.")
        valider_donnees(type_doc, donnees)
        assigner_identifiants(donnees)
        # Lot 18-5 A : un contrat validé/signé ne change plus ; une
        # modification crée un avenant lié (avenant_de), nouveau
        # numéro. Seul le passage validé -> signé, sans autre
        # changement, reste une version du même contrat.
        if type_doc in ("contrat_maintenance", "contrat_location"):
            ancien = (base_stocke or {}).get("donnees") or {}
            etat_base = _etat_contrat(ancien) if base_stocke else "brouillon"
            demande = saisie.get("avenant_de")
            avenant = etat_base != "brouillon" and bool(demande) \
                and demande != ancien.get("avenant_de")
            if avenant and not (saisie.get("etat_contrat")
                                or saisie.get("etat")):
                donnees["etat_contrat"] = "brouillon"
            donnees["etat_contrat"] = _etat_contrat(donnees)
            donnees.pop("etat", None)
            # Articles changés : ce ne sont plus ceux du modèle.
            if donnees.get("articles") != ancien.get("articles"):
                donnees.pop("_articles_generes", None)
            _contrat_reserve(donnees, ancien, notes)
            if avenant:
                # Document à part : le contrat d'origine reste en vigueur.
                donnees["avenant_de"] = base_stocke.get("numero") or ""
                donnees.pop("date_signature", None)
                version_doc, numero_base, remplace = 1, None, ""
                lien_agenda = {}
            elif etat_base == "valide" \
                    and donnees["etat_contrat"] == "signe" \
                    and _sans_ids(donnees) == _sans_ids(ancien) \
                    and donnees.get("articles") == ancien.get("articles"):
                donnees = {**copy.deepcopy(ancien), **{
                    cle: donnees[cle] for cle in
                    ("etat_contrat", "date_signature", "lieu_signature")
                    if donnees.get(cle)}}
            elif etat_base != "brouillon":
                raise Erreur(
                    "Ce contrat est " + ("signé" if etat_base == "signe"
                                         else "validé")
                    + " : il ne change plus. Crée un avenant lié "
                    "(avenant_de : référence du contrat).",
                    erreurs=[{"champ": "avenant_de",
                              "message": "Contrat validé ou signé : crée "
                                         "un avenant pour le modifier."}])
            elif donnees.get("avenant_de") is True:
                donnees["avenant_de"] = ""
        if reglages["societe"]["nom"] == SOCIETE_DEFAUT["nom"]:
            avertissements.append(
                "La société n'est pas renseignée (Paramètres > Documents).")
    if vierge or exemple:
        signature = cachet = False
    images, avert_images = _images_demandees(signature, cachet)
    avertissements += avert_images
    signe = {"signature": "signature" in images,
             "cachet": "cachet" in images}
    ctx = {"reglages": reglages, "vierge": vierge, "exemple": exemple,
           "numero": None, "titre_doc": info["nom"],
           "orientation": info.get("orientation"),
           "une_page": info.get("une_page", True),
           "signature_cachet": images}
    modele = _adapter_titre(modele, type_doc, donnees)
    if type_doc == "fiche_technique" and not vierge and not exemple:
        # Lot 18-6 : photos copiées dans les données des documents,
        # le document peut être refait si l'original est supprimé.
        _copier_photos_fiche(donnees)
    prepare = info["preparer"](donnees, ctx)
    # Contrôles du code : bloquants seulement si le contrat est
    # validé/signé ou si valider:true (brouillon toujours
    # enregistrable, problèmes signalés en avertissements).
    validation = prepare.get("validation") or {
        "erreurs": [], "avertissements": []}
    if type_doc in ("contrat_maintenance", "contrat_location") \
            and not vierge and not exemple:
        validation = {**validation, "erreurs":
                      validation.get("erreurs", [])
                      + _problemes_renvois_modele(modele)}
    doit_valider = not vierge and not exemple and (
        _texte(donnees.get("etat_contrat")) in ("valide", "signe")
        or donnees.get("valider") is True or type_doc == "releve")
    if doit_valider and validation.get("erreurs"):
        raise Erreur(
            "À corriger : " + " ".join(
                e["message"] for e in validation["erreurs"]),
            manquants=[e["champ"] for e in validation["erreurs"]],
            erreurs=validation["erreurs"])
    for avert in validation.get("avertissements", []):
        avertissements.append(avert["message"])
    if not doit_valider:
        for erreur in validation.get("erreurs", []):
            avertissements.append(
                "À corriger avant validation : " + erreur["message"])
    numero = None
    numerotation = info.get("numerotation")
    if numerotation and not vierge:
        prefixe = reglages[numerotation["reglage"]]["prefixe"]
        if exemple:
            numero = f"{prefixe}2027-001"
        elif numero_base and not avenant:
            version_doc = reserver_version(
                numerotation["compteur"], numero_base, version_doc - 1)
            numero = f"{numero_base}-V{version_doc}"
        else:
            annee_numero = prepare["date_doc"].year \
                if prepare.get("date_doc") else datetime.date.today().year
            numero = reserver_numero(numerotation["compteur"],
                                     annee_numero, prefixe)
        ctx["numero"] = numero
        prepare = info["preparer"](donnees, ctx)
    annee = prepare["date_doc"].year if prepare.get("date_doc") \
        else datetime.date.today().year
    if dossier_sortie:
        dossier = os.path.abspath(dossier_sortie)
        os.makedirs(dossier, exist_ok=True)
    elif exemple:
        # Les exemples ne vivent jamais parmi les vrais documents.
        dossier = os.path.join(dossier_documents(), "brouillons")
        os.makedirs(dossier, exist_ok=True)
    else:
        dossier = os.path.join(dossier_documents(), info["dossier"],
                               str(annee))
        os.makedirs(dossier, exist_ok=True)
    if vierge:
        base_nom = "Vierge_" + nettoyer_nom(info["nom"])
    elif exemple:
        base_nom = "Exemple_" + nom_base_document(
            type_doc, prepare, numero, version_doc)
    else:
        base_nom = nom_base_document(type_doc, prepare, numero, version_doc)
    formats = set(formats or ("word", "pdf"))
    inconnus = formats - {"word", "pdf", "excel"}
    if inconnus or not formats:
        raise Erreur("formats : word, pdf et/ou excel attendus")
    if "excel" in formats and type_doc not in (
            "devis", "devis_contrat", "planning"):
        raise Erreur("Excel : devis, devis de contrat et planning "
                     "seulement (suivi : export à part)")
    extensions = ([".docx"] if "word" in formats else []) \
        + ([".pdf"] if "pdf" in formats else []) \
        + ([".xlsx"] if "excel" in formats else []) \
        + ([".json"] if avec_json else [])
    base_nom = _nom_libre(dossier, base_nom, extensions)
    chemin_word = os.path.join(dossier, base_nom + ".docx") \
        if "word" in formats else None
    chemin_pdf = os.path.join(dossier, base_nom + ".pdf") \
        if "pdf" in formats else None
    chemin_excel = os.path.join(dossier, base_nom + ".xlsx") \
        if "excel" in formats else None
    chemin_json = os.path.join(dossier, base_nom + ".json") if avec_json \
        else None
    # Une page par défaut (point 7) : le PDF est généré d'abord pour
    # compter ses pages et choisir les réductions éventuelles ; le
    # Word utilise exactement les mêmes réglages. Word seul : le PDF
    # de contrôle est généré quand même, puis jeté.
    compactage, pdf_octets, pdf_erreur = 0, None, None
    if chemin_word or chemin_pdf:
        try:
            # Fiche technique : une page si ça tient, plusieurs sinon.
            if info.get("une_page", True) or type_doc == "fiche_technique":
                compactage, pdf_octets = _pdf_une_page(
                    modele, prepare, ctx, reglages, dossier)
            else:
                # Contrat : plusieurs pages, texte jamais réduit pour
                # gagner une page ; pied « Page x / y » du moteur PDF.
                page_html = generer_html(modele, prepare, ctx,
                                         inclure_pied=False, compactage=0)
                fd, tmp_pdf = tempfile.mkstemp(
                    prefix=".marexgen-doc-", suffix=".pdf", dir=dossier)
                os.close(fd)
                try:
                    generer_pdf_document(page_html, tmp_pdf,
                                         modele["theme"]["marges"],
                                         ligne_pied(reglages))
                    with open(tmp_pdf, "rb") as f:
                        pdf_octets = f.read()
                finally:
                    if os.path.exists(tmp_pdf):
                        os.unlink(tmp_pdf)
        except Erreur as e:
            pdf_erreur = str(e)
            if not chemin_pdf:
                avertissements.append(
                    "Mise en page « une page » non vérifiée : " + pdf_erreur)
                pdf_erreur = None
    if chemin_word:
        _ecrire_atomique(chemin_word,
                         generer_docx(modele, prepare, ctx, compactage))
    if chemin_excel:
        _ecrire_atomique(chemin_excel,
                         generer_excel_planning(donnees, prepare)
                         if type_doc == "planning" else
                         generer_excel_devis(donnees, prepare, numero,
                                             images))
    if not vierge and not exemple:
        _enrichir_donnees(type_doc, donnees, prepare, modele)
    if chemin_json:
        _ecrire_json_atomique(chemin_json, {
            "version": VERSION_MODELE, "type": type_doc,
            "numero": numero, "numero_base": numero_base or numero,
            "version_doc": version_doc,
            "cree_le": datetime.datetime.now().isoformat(timespec="seconds"),
            "exemple": exemple, "vierge": vierge,
            # Marque « signé » pour la liste ; jamais dans les données,
            # donc jamais reprise par une nouvelle version/duplication.
            "signe": signe,
            "agenda": lien_agenda, "remplace": remplace,
            "donnees": donnees, "calcule": prepare.get("calcule"),
            # Modèle utilisé au moment de la création (trace seulement :
            # une nouvelle version prend le modèle utilisé du moment).
            "modele": {"id": modele.get("id", "principal"),
                       "nom": modele.get("nom", "Modèle principal")},
            "reglages": {k: reglages[k] for k in
                         ("theme", "societe", "service", "responsable",
                          "logo")},
            "avertissements": avertissements,
            "erreurs": validation.get("erreurs", [])
                       if not doit_valider else [],
            "etat_contrat": _texte(donnees.get("etat_contrat")) or None,
            "avenant_de": _texte(donnees.get("avenant_de")) or None,
        })
    if chemin_pdf:
        if pdf_octets:
            _ecrire_atomique(chemin_pdf, pdf_octets)
        else:
            chemin_pdf = None
    titre = info["nom"] + (f" {numero}" if numero else "")
    if prepare.get("client_nom"):
        titre += f" — {prepare['client_nom']}"
    carte = {"type": "document", "titre": titre,
             "pdf": chemin_pdf or "", "word": chemin_word or "",
             "excel": chemin_excel or "", "dossier": dossier}
    resultat = {
        "type": type_doc, "titre": titre, "numero": numero,
        "version_doc": version_doc,
        "chemin_word": chemin_word, "chemin_pdf": chemin_pdf,
        "chemin_excel": chemin_excel,
        "chemin_json": chemin_json, "dossier": dossier,
        "carte": ":::carte " + json.dumps(carte, ensure_ascii=False) + " :::",
        "avertissements": avertissements, "notes": notes,
        "signe": signe,
        "erreurs": validation.get("erreurs", [])
                   if not doit_valider else [],
        "validation": validation,
        "etat_contrat": _texte(donnees.get("etat_contrat")) or None,
        "avenant_de": _texte(donnees.get("avenant_de")) or None,
    }
    if prepare.get("calcule"):
        resultat["calcule"] = {k: v for k, v in prepare["calcule"].items()
                               if k != "lignes"}
    if pdf_erreur:
        resultat["note"] = pdf_erreur + (
            " Le Word est créé." if chemin_word else "")
    if not vierge and not exemple:
        # Clients proposés à la saisie suivante ; suivi annuel proposé
        # (ou ajouté si le réglage « sans me demander » est actif).
        try:
            memoriser_client(donnees)
        except Erreur as e:
            avertissements.append(str(e))
        if type_doc in ("devis", "intervention") and chemin_json:
            try:
                resultat["suivi"] = suivi_apres_document(
                    type_doc, donnees, prepare, numero, chemin_json,
                    source_id=numero_base or (
                        re.sub(r"-V\d+$", "", numero) if numero else None)
                    or base_ref or chemin_json)
            except Erreur as e:
                avertissements.append(str(e))
    return resultat


def apercu_html(type_doc):
    """Aperçu HTML avec les données d'exemple (jamais un vrai document)."""
    if type_doc not in TYPES:
        raise Erreur(f"type inconnu : {type_doc}")
    assurer_dossiers()
    reglages, _ = lire_reglages()
    modele, _ = lire_modele(type_doc, reglages)
    numerotation = TYPES[type_doc].get("numerotation")
    ctx = {"reglages": reglages, "vierge": False, "exemple": True,
           "numero": f"{reglages[numerotation['reglage']]['prefixe']}"
                     "2027-001" if numerotation else None,
           "orientation": TYPES[type_doc].get("orientation"),
           "une_page": TYPES[type_doc].get("une_page", True),
           "titre_doc": TYPES[type_doc]["nom"]}
    exemple = copy.deepcopy(TYPES[type_doc]["exemple"])
    modele = _adapter_titre(modele, type_doc, exemple)
    prepare = TYPES[type_doc]["preparer"](exemple, ctx)
    return generer_html(modele, prepare, ctx, inclure_pied=True)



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


# ── formulaire construit depuis le modèle ───────────────────────────────────
# Le formulaire du volet est dérivé des champs du registre ET des blocs du
# modèle effectif : un champ ajouté dans l'éditeur A4 (bloc texte, liste,
# tableau ou information avec une nouvelle clé) y apparaît sans code en plus.
_GENRES_CHAMP = {
    "date": "date", "semaine_debut": "date", "semaine_fin": "date",
    "debut": "date", "prochaine_visite": "date",
    "heure_debut": "heure", "heure_fin": "heure",
    "validite_jours": "nombre", "tva_pct": "nombre",
    "visites_par_an": "nombre", "duree_mois": "nombre",
    "duree_max_mois": "nombre", "preavis_mois": "nombre",
    "nombre_echeances": "nombre", "forfait_copies_mois": "nombre",
    "tarif_hors_contrat": "nombre", "conservation_jours": "nombre",
    "annee": "nombre",
    "probleme": "texte_long", "suggestions": "texte_long",
    "besoin": "texte_long", "conclusion": "texte_long",
    "objet": "texte_long", "decision_attendue": "texte_long",
    "observations": "texte_long",
}
_LISTES_TEXTE = {"decisions", "constats", "a_faire", "compris",
                 "sur_devis", "jours_feries"}
_OPTIONS_TYPES_EQUIPEMENTS = [
    {"valeur": cle, "libelle": info["libelle"].capitalize()}
    for cle, info in TYPES_EQUIPEMENTS.items()]
# Colonnes du formulaire par tableau connu (le bloc donne libellés et
# formats ; on ajoute les colonnes de saisie absentes du document imprimé,
# ex. détail et remise du devis). Les clés inconnues d'une ligne (marque,
# modèle, source du prix…) sont gardées telles quelles par le volet.
_COLONNES_SUPPLEMENTAIRES = {
    "lignes": [
        {"cle": "detail", "libelle": "Détail", "genre": "texte"},
        {"cle": "remise_pct", "libelle": "Remise %", "genre": "nombre"},
    ],
    "appareils": [
        {"cle": "marque", "libelle": "Marque", "genre": "texte"},
        {"cle": "modele", "libelle": "Modèle", "genre": "texte"},
    ],
    "equipements": [
        {"cle": "type", "libelle": "Type", "genre": "choix",
         "options": _OPTIONS_TYPES_EQUIPEMENTS},
        {"cle": "quantite", "libelle": "Quantité", "genre": "nombre"},
        {"cle": "puissance", "libelle": "Puissance", "genre": "texte"},
        {"cle": "batteries", "libelle": "Batteries", "genre": "texte"},
        {"cle": "compteur", "libelle": "Compteur", "genre": "texte"},
        {"cle": "utilisateur", "libelle": "Utilisateur", "genre": "texte"},
        {"cle": "emplacement", "libelle": "Emplacement", "genre": "texte"},
    ],
    "lignes": [
        {"cle": "detail", "libelle": "Détail", "genre": "texte"},
        {"cle": "type_equipement", "libelle": "Type d'équipement",
         "genre": "choix", "options": _OPTIONS_TYPES_EQUIPEMENTS},
        {"cle": "remise_pct", "libelle": "Remise %", "genre": "nombre"},
    ],
    "compteurs": [
        {"cle": "choix_compteur", "libelle": "Si nouveau plus petit",
         "genre": "choix",
         "options": [{"valeur": "remplace",
                      "libelle": "Compteur remplacé"},
                     {"valeur": "remis_a_zero",
                      "libelle": "Remis à zéro"}]},
    ],
    "sites": [
        {"cle": "quantites", "libelle": "Quantités", "genre": "texte"},
    ],
}
# Colonnes de tableau en choix/date (formulaire du volet).
_COLONNES_CHOIX = {"type": _OPTIONS_TYPES_EQUIPEMENTS,
                   "type_equipement": _OPTIONS_TYPES_EQUIPEMENTS}
_COLONNES_DATE = {"date"}
_CLES_TABLEAU_RENOMMEES = {"appareil": "nom"}
_SOURCES_NON_SAISIES = {"resume", "resultat", "parties", "entretien",
                        "resume_releve", "etat_releve", "notes",
                        "articles", "echeances",
                        # Lot 18-6 : comparaison éditée avec les options.
                        "comparaison",
                        "caracteristiques"}  # calculées ou champs simples


def formulaire_document(type_doc):
    """Schéma du formulaire du volet pour un type, depuis le modèle."""
    if type_doc not in TYPES:
        raise Erreur(f"type inconnu : {type_doc}")
    assurer_dossiers()
    reglages, avertissements = lire_reglages()
    modele, avert_modele = lire_modele(type_doc, reglages)
    avertissements += avert_modele
    info = TYPES[type_doc]
    champs, vus = [], set()
    for champ in info["champs"]:
        cle = champ["cle"]
        libelle = re.sub(r"\s*\((?:AAAA|HH|défaut)[^)]*\)\s*$", "",
                         champ["libelle"]).strip()
        if cle in _LISTES_TEXTE:
            champs.append({"cle": cle, "libelle": libelle, "genre": "liste",
                           "obligatoire": bool(champ.get("obligatoire"))})
            vus.add(cle)
        elif cle == "resultat":
            champs.append({"cle": "resultat.etat", "libelle": "Résultat",
                           "genre": "texte", "obligatoire": False})
            champs.append({"cle": "resultat.detail",
                           "libelle": "Détail du résultat",
                           "genre": "texte_long", "obligatoire": False})
            vus.add(cle)
        elif cle == "prochaine":
            for sous, lib, genre in (("date", "Prochaine réunion (date)",
                                      "date"),
                                     ("heure", "Heure", "heure"),
                                     ("lieu", "Lieu", "texte")):
                champs.append({"cle": f"prochaine.{sous}", "libelle": lib,
                               "genre": genre, "obligatoire": False})
            vus.add(cle)
        elif champ.get("genre"):
            entree = {"cle": cle, "libelle": libelle,
                      "genre": champ["genre"],
                      "obligatoire": bool(champ.get("obligatoire"))}
            if champ.get("options"):
                entree["options"] = champ["options"]
            champs.append(entree)
            vus.add(cle)
        elif cle in ("lignes", "conditions", "appareils", "travaux",
                     "pieces", "actions", "dossiers", "blocages",
                     "equipements", "sites", "compteurs", "articles",
                     "contacts", "visites", "prix_copies",
                     "equipement", "delais",
                     # Lot 18-6 : tableaux depuis les blocs, listes
                     # imbriquées éditées par le volet (produits,
                     # options, accessoires, sections, comparaison).
                     "departs", "composition", "performances", "produits",
                     "options", "comparaison", "accessoires", "sections"):
            continue                    # tableaux : depuis les blocs
        elif cle == "types_equipements":
            champs.append({"cle": cle, "libelle": "Types d'équipements",
                           "genre": "choix", "multiple": True,
                           "options": _OPTIONS_TYPES_EQUIPEMENTS,
                           "obligatoire": bool(champ.get("obligatoire"))})
            vus.add(cle)
        else:
            genre = champ.get("genre") or _GENRES_CHAMP.get(
                cle.rsplit(".", 1)[-1], "texte")
            entree = {"cle": cle, "libelle": libelle, "genre": genre,
                      "obligatoire": bool(champ.get("obligatoire"))}
            if champ.get("options"):
                entree["options"] = champ["options"]
            champs.append(entree)
            vus.add(cle)
    tableaux = []
    for bloc in modele["blocs"]:
        if not bloc.get("visible", True):
            continue
        genre, source = bloc["genre"], bloc.get("source")
        if genre == "tableau" and source and source not in _SOURCES_NON_SAISIES:
            colonnes = []
            for c in bloc.get("champs") or []:
                cle = _CLES_TABLEAU_RENOMMEES.get(c.get("cle"), c.get("cle"))
                if not cle:
                    continue
                fmt = c.get("format", "texte")
                colonne = {
                    "cle": cle, "libelle": c["libelle"],
                    "genre": "calcule" if cle in ("total_ht", "copies")
                    else "choix" if cle in _COLONNES_CHOIX
                    else "date" if cle in _COLONNES_DATE
                    else "nombre" if fmt in ("nombre", "montant")
                    else "texte"}
                if cle in _COLONNES_CHOIX:
                    colonne["options"] = _COLONNES_CHOIX[cle]
                colonnes.append(colonne)
            for extra in _COLONNES_SUPPLEMENTAIRES.get(source, []):
                if extra["cle"] not in {c["cle"] for c in colonnes}:
                    colonnes.append(dict(extra))
            obligatoire = any(
                ch["cle"] == source and ch.get("obligatoire")
                for ch in info["champs"])
            tableaux.append({"cle": source,
                             "libelle": bloc.get("titre") or {
                                 "lignes": "Lignes",
                                 "equipements": "Équipements",
                                 "sites": "Sites et visites",
                                 "compteurs": "Compteurs",
                                 "delais": "Délais par zone",
                                 "contacts": "Contacts du service",
                                 "echeances": "Échéances",
                                 "visites": "Visites du planning",
                                 "caracteristiques": "Photocopieur",
                                 "prix_copies": "Prix au-delà du forfait",
                                 "conditions": "Conditions",
                                 "appareils": "Appareils",
                                 "pieces": "Pièces utilisées",
                                 "actions": "Actions à faire",
                                 "dossiers": "Dossiers",
                                 "blocages": "Points bloqués",
                             }.get(source, source),
                             "colonnes": colonnes,
                             "obligatoire": obligatoire})
            vus.add(source)
        elif genre in ("liste", "cases") and source and source not in vus:
            if genre == "cases":
                tableaux.append({
                    "cle": source, "libelle": bloc.get("titre") or source,
                    "colonnes": [{"cle": "texte", "libelle": "Travail",
                                  "genre": "texte"},
                                 {"cle": "fait", "libelle": "Fait",
                                  "genre": "case"}],
                    "obligatoire": any(
                        ch["cle"] == source and ch.get("obligatoire")
                        for ch in info["champs"])})
            else:
                champs.append({"cle": source,
                               "libelle": bloc.get("titre") or source,
                               "genre": "liste", "obligatoire": False})
            vus.add(source)
        elif genre in ("texte", "encadre") and source \
                and source not in vus and source != "fait_a":
            champs.append({"cle": source,
                           "libelle": bloc.get("titre") or source,
                           "genre": "texte_long", "obligatoire": False})
            vus.add(source)
        elif genre == "informations":
            # Champ d'information ajouté dans l'éditeur : saisie texte,
            # valeur reprise dans l'aperçu et le document (voir
            # apercu_donnees : les clés scalaires inconnues passent).
            for c in bloc.get("champs") or []:
                cle = c.get("cle")
                if cle and cle not in vus and cle not in (
                        "client", "numero", "date", "valable_jusquau",
                        "contact", "adresse", "horaires", "redige_par",
                        "email_responsable", "service", "semaine", "site",
                        "demande_par", "technicien", "lieu", "presents",
                        "absents", "personne", "equipe", "objet",
                        "reference", "equipements_resume", "sites_resume",
                        "visites_info", "duree_info", "prix_info",
                        "paiement_info", "forfait_info", "etat_info",
                        "avenant_info", "types_info", "contrat",
                        "date_releve", "periode", "equipement_info",
                        "serie", "annee_info", "fait_a",
                        "reference_dossier"):
                    champs.append({"cle": cle, "libelle": c["libelle"],
                                   "genre": "texte", "obligatoire": False})
                    vus.add(cle)
    return {"type": type_doc, "nom": info["nom"], "champs": champs,
            "tableaux": tableaux, "avertissements": avertissements}


def apercu_donnees(type_doc, donnees):
    """Aperçu A4 pendant la saisie : tolérant (champs vides ou illisibles
    = blancs), mêmes blocs que le PDF. Rend aussi les obligatoires vides
    et les totaux calculés par le code (devis)."""
    if type_doc not in TYPES:
        raise Erreur(f"type inconnu : {type_doc}")
    assurer_dossiers()
    reglages, avertissements = lire_reglages()
    modele, avert_modele = lire_modele(type_doc, reglages)
    avertissements += avert_modele
    donnees = donnees or {}
    saisies = bool(donnees.get("lignes"))
    donnees = retirer_vides(normaliser_donnees(copy.deepcopy(donnees)))
    donnees.pop("_formats", None)
    # Aperçu signé seulement si la case est cochée pour ce document.
    demande_signature = donnees.pop("_signature", None) is True
    demande_cachet = donnees.pop("_cachet", None) is True
    images, avert_images = _images_demandees(
        demande_signature, demande_cachet, apercu=True)
    avertissements += avert_images
    base_ref = donnees.pop("_base", None) or donnees.pop("base", None)
    numero = None
    if base_ref:
        try:
            stocke = _charger_base(base_ref, type_doc)
            numero = stocke.get("numero")
        except Erreur:
            numero = None
    ctx = {"reglages": reglages, "vierge": False, "exemple": False,
           "apercu": True, "numero": numero,
           "orientation": TYPES[type_doc].get("orientation"),
           "une_page": TYPES[type_doc].get("une_page", True),
           "titre_doc": TYPES[type_doc]["nom"],
           "signature_cachet": images}
    modele = _adapter_titre(modele, type_doc, donnees)
    prepare = TYPES[type_doc]["preparer"](donnees, ctx)
    # Champs ajoutés dans l'éditeur : valeur scalaire reprise telle quelle.
    for cle, valeur in donnees.items():
        if cle not in prepare["valeurs"] and isinstance(
                valeur, (str, int, float)):
            prepare["valeurs"][cle] = _texte(valeur)
    manquants = []
    for champ in TYPES[type_doc]["champs"]:
        if not champ.get("obligatoire"):
            continue
        valeur = _valeur_chemin(donnees, champ["cle"])
        if valeur is None or (isinstance(valeur, str) and not valeur.strip()) \
                or (isinstance(valeur, list) and not valeur):
            manquants.append(champ["cle"])
    if type_doc in ("devis", "devis_contrat"):
        # Toutes les lignes vides : montrer la première à remplir.
        lignes = donnees.get("lignes") or []
        if not lignes and saisies:
            manquants = [m for m in manquants if m != "lignes"]
            lignes = [{}]
        for i, ligne in enumerate(lignes):
            if not isinstance(ligne, dict) \
                    or not _texte(ligne.get("designation")):
                manquants.append(f"lignes.{i}.designation")
            elif ligne.get("prix_unitaire") in (None, ""):
                manquants.append(f"lignes.{i}.prix_unitaire")
    calcule = prepare.get("calcule")
    validation = prepare.get("validation") or {
        "erreurs": [], "avertissements": []}
    if type_doc in ("contrat_maintenance", "contrat_location"):
        validation = {**validation, "erreurs":
                      validation.get("erreurs", [])
                      + _problemes_renvois_modele(modele)}
    return {"html": generer_html(modele, prepare, ctx, inclure_pied=True),
            "manquants": manquants,
            "erreurs": validation.get("erreurs", []),
            "avertissements_detail": validation.get("avertissements", []),
            "validation": validation,
            "calcule": {k: v for k, v in calcule.items() if k != "lignes"}
            if calcule and (type_doc != "devis" or donnees.get("lignes"))
            else None,
            "avertissements": avertissements}


# ── brouillons (sauvegarde automatique, reprise après fermeture brutale) ────
def _dossier_brouillons():
    return os.path.join(dossier_documents(), "brouillons")


def _chemin_brouillon(brouillon_id):
    if not re.fullmatch(r"[A-Za-z0-9-]{8,64}", str(brouillon_id or "")):
        raise Erreur("brouillon introuvable")
    return os.path.join(_dossier_brouillons(), brouillon_id + ".json")


def brouillon_ecrire(brut):
    """Écrit le brouillon (atomique, sous verrou). Deux fenêtres sur le
    même brouillon : la version connue doit correspondre, sinon conflit
    rendu au volet (recharger ou écraser en connaissance de cause)."""
    if not isinstance(brut, dict) or brut.get("type") not in TYPES:
        raise Erreur("brouillon : type inconnu")
    assurer_dossiers()
    brouillon_id = brut.get("id") or uuid.uuid4().hex
    chemin = _chemin_brouillon(brouillon_id)
    with _VerrouFichier(chemin):
        actuel, avertissements = _lire_json_magasin(
            chemin, {}, "du brouillon")
        version_connue = brut.get("version_connue")
        if actuel and version_connue is not None \
                and int(actuel.get("version") or 0) != int(version_connue) \
                and not brut.get("ecraser"):
            return {"conflit": True, "brouillon": actuel,
                    "avertissements": avertissements}
        donnees_brouillon = normaliser_donnees(
            copy.deepcopy(brut.get("donnees") or {}))
        # Jamais de signature dans un brouillon : la case se recoche
        # pour chaque document, au moment de générer.
        for cle in ("_signature", "_cachet", "signature", "cachet"):
            donnees_brouillon.pop(cle, None)
        brouillon = {
            "id": brouillon_id, "type": brut["type"],
            "donnees": donnees_brouillon,
            "base": brut.get("base") or "",
            "version": int(actuel.get("version") or 0) + 1,
            "cree_le": actuel.get("cree_le") or _maintenant(),
            "modifie_le": _maintenant(),
        }
        _ecrire_json_atomique(chemin, brouillon)
    return {"brouillon": brouillon, "avertissements": avertissements}


def brouillon_lire(brouillon_id):
    chemin = _chemin_brouillon(brouillon_id)
    brouillon, avertissements = _lire_json_magasin(chemin, {}, "du brouillon")
    if not brouillon:
        raise Erreur("brouillon introuvable")
    normaliser_donnees(brouillon.get("donnees"))
    return {"brouillon": brouillon, "avertissements": avertissements,
            "prix_a_verifier": prix_a_verifier(brouillon.get("donnees") or {})}


def brouillons_lister():
    assurer_dossiers()
    brouillons, avertissements = [], []
    dossier = _dossier_brouillons()
    for nom in sorted(os.listdir(dossier)) if os.path.isdir(dossier) else []:
        if not nom.endswith(".json") or nom.startswith("Exemple_"):
            continue
        brouillon, avert = _lire_json_magasin(
            os.path.join(dossier, nom), {}, "du brouillon")
        avertissements += avert
        if brouillon.get("type") in TYPES:
            donnees = brouillon.get("donnees") or {}
            brouillons.append({
                "id": brouillon["id"], "type": brouillon["type"],
                "nom_type": TYPES[brouillon["type"]]["nom"],
                "client": _client_nom(donnees),
                "objet": _texte(donnees.get("objet")),
                "modifie_le": brouillon.get("modifie_le") or "",
                "base": brouillon.get("base") or "",
            })
    brouillons.sort(key=lambda b: b["modifie_le"], reverse=True)
    return {"brouillons": brouillons, "avertissements": avertissements}


def brouillon_supprimer(brut):
    if not isinstance(brut, dict) or not brut.get("confirme"):
        raise Erreur("suppression du brouillon : accord demandé")
    _exiger_accord_suppression()
    chemin = _chemin_brouillon(brut.get("id"))
    try:
        os.unlink(chemin)
    except OSError:
        raise Erreur("brouillon introuvable")
    return {"supprime": True}


def prix_a_verifier(donnees):
    """Lignes de devis dont le prix lu sur un site date de plus de 7 jours
    (proposer de vérifier à la réouverture du brouillon)."""
    a_verifier = []
    limite = datetime.date.today() - datetime.timedelta(days=7)
    for i, ligne in enumerate(donnees.get("lignes") or []):
        if not isinstance(ligne, dict):
            continue
        source = ligne.get("source_prix")
        if not isinstance(source, dict) or not source.get("date"):
            continue
        try:
            jour = analyser_date(str(source["date"])[:10], "date du prix")
        except Erreur:
            continue
        if jour < limite:
            a_verifier.append({"ligne": i,
                               "designation": _texte(ligne.get("designation")),
                               "date": jour.isoformat(),
                               "lien": _texte(source.get("lien")),
                               "site": _texte(source.get("site"))})
    return a_verifier


# ── liste des documents créés ───────────────────────────────────────────────
def liste_documents(filtres=None):
    """Documents créés (Word/PDF/Excel + JSON de données), plus récents
    d'abord. Filtres : recherche, type, client, année."""
    assurer_dossiers()
    filtres = filtres or {}
    documents, avertissements = [], []
    base = dossier_documents()
    for type_doc, info in TYPES.items():
        dossier_type = os.path.join(base, info["dossier"])
        if not os.path.isdir(dossier_type):
            continue
        for annee in sorted(os.listdir(dossier_type), reverse=True):
            dossier = os.path.join(dossier_type, annee)
            if not os.path.isdir(dossier):
                continue
            for nom in sorted(os.listdir(dossier)):
                if not nom.endswith(".json"):
                    continue
                chemin_json = os.path.join(dossier, nom)
                try:
                    with open(chemin_json, encoding="utf-8") as f:
                        stocke = json.load(f)
                except Exception:
                    avertissements.append(
                        f"Document illisible (données abîmées) : {nom}")
                    continue
                if stocke.get("exemple") or stocke.get("type") != type_doc:
                    continue
                donnees = normaliser_donnees(
                    copy.deepcopy(stocke.get("donnees") or {}))
                racine = chemin_json[:-5]
                chemins = {ext: racine + ext for ext in
                           (".docx", ".pdf", ".xlsx")
                           if os.path.exists(racine + ext)}
                date_doc = _texte(donnees.get("date")
                                  or donnees.get("debut")
                                  or donnees.get("semaine_debut")
                                  or (str(donnees["annee"]) + "-01-01"
                                      if donnees.get("annee") else ""))
                titre = info["nom"]
                if stocke.get("numero"):
                    titre += f" {stocke['numero']}"
                if _client_nom(donnees):
                    titre += f" — {_client_nom(donnees)}"
                documents.append({
                    "type": type_doc, "nom_type": info["nom"],
                    "titre": titre, "client": _client_nom(donnees),
                    "objet": _texte(donnees.get("objet")),
                    "date": date_doc,
                    "annee": int(annee) if annee.isdigit() else None,
                    "numero": stocke.get("numero") or "",
                    "numero_base": stocke.get("numero_base") or "",
                    "version_doc": stocke.get("version_doc") or 1,
                    # Lot 18-2 G (Détail) : taille de tous les fichiers
                    # de cette version, données comprises.
                    "taille": sum(
                        os.path.getsize(c) for c in
                        [chemin_json, *chemins.values()]
                        if os.path.exists(c)),
                    "nom_fichier": nom[:-5],
                    "signe": {
                        "signature": bool(
                            (stocke.get("signe") or {}).get("signature")),
                        "cachet": bool(
                            (stocke.get("signe") or {}).get("cachet")),
                    },
                    "cree_le": stocke.get("cree_le") or "",
                    "etat_contrat": _texte(
                        donnees.get("etat_contrat")
                        or donnees.get("etat")) or None,
                    "avenant_de": _texte(donnees.get("avenant_de"))
                                  or None,
                    "erreurs": stocke.get("erreurs") or [],
                    "avertissements": stocke.get("avertissements") or [],
                    "chemin_json": chemin_json,
                    "chemin_word": chemins.get(".docx", ""),
                    "chemin_pdf": chemins.get(".pdf", ""),
                    "chemin_excel": chemins.get(".xlsx", ""),
                    "dossier": dossier,
                })
    documents.sort(key=lambda d: (d["date"], d["cree_le"]), reverse=True)
    recherche = _cle_registre(filtres.get("recherche") or "")
    if recherche:
        documents = [d for d in documents if recherche in _cle_registre(
            f"{d['titre']} {d['objet']} {d['numero']}")]
    if filtres.get("type"):
        documents = [d for d in documents if d["type"] == filtres["type"]]
    if filtres.get("client"):
        documents = [d for d in documents
                     if _cle_registre(d["client"])
                     == _cle_registre(filtres["client"])]
    if filtres.get("annee"):
        documents = [d for d in documents
                     if d["annee"] == int(filtres["annee"])]
    clients = sorted({d["client"] for d in documents if d["client"]})
    annees = sorted({d["annee"] for d in documents if d["annee"]},
                    reverse=True)
    return {"documents": documents, "clients": clients, "annees": annees,
            "types": [{"type": t, "nom": i["nom"]} for t, i in TYPES.items()],
            "avertissements": avertissements}


def document_ouvrir(chemin_json):
    """Données d'un document créé, pour Modifier (nouvelle version) ou
    Dupliquer (copie sans numéro) dans le volet."""
    reel = os.path.realpath(str(chemin_json or ""))
    base_docs = os.path.realpath(dossier_documents())
    if not reel.startswith(base_docs + os.sep) or not reel.endswith(".json"):
        raise Erreur("document introuvable dans les documents")
    try:
        with open(reel, encoding="utf-8") as f:
            stocke = json.load(f)
    except Exception:
        raise Erreur("document illisible")
    if stocke.get("type") not in TYPES or stocke.get("exemple"):
        raise Erreur("document introuvable dans les documents")
    donnees = normaliser_donnees(copy.deepcopy(stocke.get("donnees") or {}))
    for cle in ("_signature", "_cachet", "signature", "cachet"):
        donnees.pop(cle, None)   # nouvelle version/duplication : sans
    return {"type": stocke["type"], "donnees": donnees, "base": reel,
            "numero": stocke.get("numero") or "",
            "etat_contrat": _texte(donnees.get("etat_contrat")
                                   or donnees.get("etat")) or None,
            "avenant_de": _texte(donnees.get("avenant_de")) or None,
            "erreurs": stocke.get("erreurs") or [],
            "avertissements": stocke.get("avertissements") or [],
            "signe": {"signature": False, "cachet": False},
            "prix_a_verifier": prix_a_verifier(donnees)}


def _document_cree_chemin(chemin_json):
    """Chemin validé d'UN document créé : documents/<type>/<année>/<nom>.json,
    jamais un brouillon, un modèle ou la signature. Rend (chemin, type)."""
    reel = os.path.realpath(str(chemin_json or ""))
    base_docs = os.path.realpath(dossier_documents())
    relatif = os.path.relpath(reel, base_docs)
    morceaux = relatif.split(os.sep)
    dossiers = {info["dossier"]: type_doc for type_doc, info in TYPES.items()}
    if len(morceaux) != 3 or morceaux[0] not in dossiers \
            or not morceaux[1].isdigit() \
            or not morceaux[2].endswith(".json") \
            or morceaux[2].startswith(("Exemple_", "Vierge_")):
        raise Erreur("document introuvable dans les documents créés")
    return reel, dossiers[morceaux[0]]


def _garder_numero_devis_supprime(numero_base):
    """Un numéro de devis supprimé n'est jamais réutilisé : il reste
    « pris » dans le compteur, même si le compteur l'avait oublié
    (document repris d'ailleurs)."""
    m = re.search(r"(\d{4})-(\d+)$", str(numero_base or ""))
    if not m:
        return
    annee, numero = m.group(1), int(m.group(2))
    assurer_dossiers()
    with _VerrouFichier(_chemin_compteur()):
        compteur = _lire_compteur_brut()
        info = compteur["annees"].setdefault(
            annee, {"prochain": 1, "pris": []})
        info["pris"] = sorted(set(info["pris"]) | {numero})
        info["prochain"] = max(info["prochain"], numero + 1)
        _ecrire_json_atomique(_chemin_compteur(), compteur)


def _suivi_apres_suppression_document(chemin_json, numero_base):
    """La ligne du suivi liée reste, sans lien cassé : elle pointe vers
    une autre version du même document si elle existe, sinon le champ
    « Document lié » est vidé (le numéro de devis, lui, reste écrit)."""
    nom_json = os.path.basename(chemin_json)
    restantes = []
    if numero_base:
        restantes = [d for d in liste_documents()["documents"]
                     if d.get("numero_base") == numero_base]
        restantes.sort(key=lambda d: d.get("version_doc") or 1,
                       reverse=True)
    maj = False
    with _VerrouFichier(_chemin_suivi()):
        magasin, _ = _lire_suivi()
        for ligne in magasin.get("travaux") or []:
            if ligne.get("document") != nom_json \
                    and ligne.get("source_document") != chemin_json:
                continue
            if restantes:
                ligne["document"] = os.path.basename(
                    restantes[0]["chemin_json"])
                if restantes[0].get("numero"):
                    ligne["numero_devis"] = restantes[0]["numero"]
            else:
                ligne["document"] = ""
                if ligne.get("source_document") == chemin_json:
                    ligne["source_document"] = ""
            maj = True
        if maj:
            _ecrire_suivi(magasin)
    return maj


def document_supprimer(brut):
    """Lot 18-2 G : UNE version d'un document créé part à la corbeille
    de Windows, avec tous ses fichiers (Word, PDF, Excel, données).
    Les autres versions restent. Accord obligatoire : l'écran, ou la
    carte d'accord pour SAM (même en Godmode)."""
    if not isinstance(brut, dict) or not brut.get("confirme"):
        raise Erreur("suppression du document : accord demandé")
    _exiger_accord_suppression()
    reel, type_doc = _document_cree_chemin(brut.get("chemin_json"))
    racine = reel[:-5]
    chemins = [racine + ext for ext in (".docx", ".pdf", ".xlsx", ".json")
               if os.path.isfile(racine + ext)]
    if not chemins:
        raise Erreur("Ce document est déjà absent : rien à supprimer, "
                     "la liste va être relue.")
    stocke = {}
    if os.path.isfile(reel):
        try:
            with open(reel, encoding="utf-8") as f:
                stocke = json.load(f)
        except Exception:
            raise Erreur("document illisible : suppression refusée, "
                         "rien n'a été touché")
        if stocke.get("type") != type_doc or stocke.get("exemple"):
            raise Erreur("document introuvable dans les documents créés")
    numero = stocke.get("numero") or ""
    numero_base = stocke.get("numero_base") or numero
    if type_doc == "devis" and numero_base:
        _garder_numero_devis_supprime(
            re.sub(r"-V\d+$", "", str(numero_base)))
    supprimes = []
    for chemin in chemins:
        try:
            suppression.vers_corbeille(chemin)
        except suppression.ErreurSuppression:
            reste = [os.path.basename(c) for c in chemins
                     if os.path.isfile(c)]
            raise Erreur(
                f"Suppression impossible pour {os.path.basename(chemin)} : "
                "ferme ce fichier s'il est ouvert (Word, PDF ou Excel), "
                "puis réessaie. "
                + (f"Déjà dans la corbeille : {', '.join(supprimes)}. "
                   if supprimes else "Rien n'a été supprimé. ")
                + f"Reste : {', '.join(reste)}.")
        supprimes.append(os.path.basename(chemin))
    avertissements = []
    suivi_maj = False
    try:
        suivi_maj = _suivi_apres_suppression_document(
            reel, re.sub(r"-V\d+$", "", str(numero_base)) if numero_base
            else "")
    except Exception:
        avertissements.append(
            "Document supprimé, mais le suivi n'a pas pu être mis à jour.")
    return {"supprime": True, "fichiers": supprimes, "numero": numero,
            "suivi_mis_a_jour": suivi_maj,
            "avertissements": avertissements}


def document_miniature(brut):
    """Lot 18-2 G : aperçu A4 d'un document créé, pour la miniature.
    Demandé seulement quand l'affichage Miniatures est choisi et la
    carte visible ; gardé en cache par l'écran, jamais au démarrage.
    Réservé à l'écran : une miniature signée contient l'image de la
    signature, qui ne part jamais vers SAM."""
    if not _preuve_appli():
        raise Erreur("miniature réservée à l'écran de MarexGen")
    reel, type_doc = _document_cree_chemin((brut or {}).get("chemin_json"))
    try:
        with open(reel, encoding="utf-8") as f:
            stocke = json.load(f)
    except Exception:
        raise Erreur("document illisible")
    if stocke.get("type") != type_doc or stocke.get("exemple"):
        raise Erreur("document introuvable dans les documents créés")
    donnees = copy.deepcopy(stocke.get("donnees") or {})
    signe = stocke.get("signe") or {}
    donnees["_base"] = reel
    if signe.get("signature"):
        donnees["_signature"] = True
    if signe.get("cachet"):
        donnees["_cachet"] = True
    r = apercu_donnees(type_doc, donnees)
    return {"html": r["html"], "avertissements": r.get("avertissements") or []}


# ── clients (proposés à la saisie suivante) ─────────────────────────────────
def _chemin_clients():
    return os.path.join(dossier_documents(), "clients.json")


def clients_lister():
    assurer_dossiers()
    magasin, avertissements = _lire_json_magasin(
        _chemin_clients(), {"clients": []}, "des clients")
    clients = [c for c in magasin.get("clients") or []
               if isinstance(c, dict) and c.get("nom")]
    clients.sort(key=lambda c: _cle_registre(c["nom"]))
    return {"clients": clients, "avertissements": avertissements}


def _valider_client(brut):
    if not isinstance(brut, dict):
        raise Erreur("client : objet attendu")
    client = {}
    for cle, maxi in (("nom", 200), ("contact", 200), ("telephone", 60),
                      ("adresse", 300)):
        valeur = brut.get(cle) or ""
        if not isinstance(valeur, str) or len(valeur) > maxi:
            raise Erreur(f"client.{cle} : texte trop long")
        client[cle] = valeur.strip()
    if not client["nom"]:
        raise Erreur("client : nom manquant")
    if brut.get("id"):
        client["id"] = str(brut["id"])[:64]
    return client


def client_ecrire(brut):
    assurer_dossiers()
    client = _valider_client(brut)
    chemin = _chemin_clients()
    with _VerrouFichier(chemin):
        magasin, avertissements = _lire_json_magasin(
            chemin, {"clients": []}, "des clients")
        clients = magasin.get("clients") or []
        cle = _cle_registre(client["nom"])
        for i, existant in enumerate(clients):
            if (client.get("id") and existant.get("id") == client["id"]) \
                    or _cle_registre(existant.get("nom")) == cle:
                client["id"] = existant.get("id") or uuid.uuid4().hex
                # Ne pas effacer un champ connu avec un champ vide.
                for champ in ("contact", "telephone", "adresse"):
                    if not client[champ]:
                        client[champ] = existant.get(champ) or ""
                client["modifie_le"] = _maintenant()
                clients[i] = client
                break
        else:
            client["id"] = client.get("id") or uuid.uuid4().hex
            client["modifie_le"] = _maintenant()
            clients.append(client)
        _ecrire_json_atomique(chemin, {"version": 1, "clients": clients})
    return {"client": client, "avertissements": avertissements}


def client_supprimer(brut):
    if not isinstance(brut, dict) or not brut.get("confirme"):
        raise Erreur("suppression du client : accord demandé")
    _exiger_accord_suppression()
    chemin = _chemin_clients()
    with _VerrouFichier(chemin):
        magasin, _ = _lire_json_magasin(chemin, {"clients": []}, "des clients")
        avant = magasin.get("clients") or []
        clients = [c for c in avant if c.get("id") != brut.get("id")]
        if len(clients) == len(avant):
            raise Erreur("client introuvable")
        _ecrire_json_atomique(chemin, {"version": 1, "clients": clients})
    return {"supprime": True}


def memoriser_client(donnees):
    """Après génération : le client est proposé à la saisie suivante."""
    client = donnees.get("client")
    if isinstance(client, dict) and _texte(client.get("nom")):
        client_ecrire({k: _texte(client.get(k)) for k in
                       ("nom", "contact", "telephone", "adresse")})


# ── Excel du devis (formules vivantes) ──────────────────────────────────────
def generer_excel_devis(donnees, prepare, numero, images=None):
    calcule = prepare.get("calcule") or {"lignes": [], "total_ht": 0,
                                         "tva_pct": 18, "montant_tva": 0,
                                         "total_ttc": 0}
    # Devis de contrat : colonne Visites par an, formule
    # visites × quantité × prix (sans elle, feuille inchangée).
    avec_visites = any(l.get("visites_par_an") not in (None, "")
                       for l in calcule["lignes"])
    entetes = [{"v": "Désignation", "gras": True},
               {"v": "Détail", "gras": True}]
    if avec_visites:
        entetes.append({"v": "Visites par an", "gras": True})
    entetes += [{"v": "Quantité", "gras": True},
                {"v": "Prix unitaire HT", "gras": True},
                {"v": "Remise %", "gras": True},
                {"v": "Total HT", "gras": True}]
    lignes = [
        [{"v": "Devis " + (numero or ""), "gras": True}],
        ["Client", _client_nom(donnees)],
        ["Date", _texte(donnees.get("date"))],
        ["Objet", _texte(donnees.get("objet"))],
        [],
        entetes,
    ]
    decalage = 1 if avec_visites else 0
    col_qte = chr(ord("C") + decalage)
    col_pu = chr(ord("D") + decalage)
    col_remise = chr(ord("E") + decalage)
    col_total = chr(ord("F") + decalage)
    premiere = len(lignes) + 1
    for i, ligne in enumerate(calcule["lignes"]):
        r = premiere + i
        remise_pct, remise = 0, 0
        if ligne.get("remise_pct") not in (None, ""):
            remise_pct = float(_decimal(ligne["remise_pct"], "remise"))
        elif ligne.get("remise") not in (None, ""):
            remise = _decimal(ligne["remise"], "remise")
        base_formule = f"C{r}*{col_qte}{r}*{col_pu}{r}" \
            if avec_visites else f"C{r}*D{r}"
        cellules = [_texte(ligne.get("designation")),
                    _texte(ligne.get("detail"))]
        if avec_visites:
            cellules.append({"v": ligne.get("visites_par_an", 1),
                             "fmt": "nombre"})
        cellules += [
            {"v": ligne["quantite"], "fmt": "nombre"},
            {"v": ligne["prix_unitaire"], "fmt": "montant"},
            {"v": remise_pct, "fmt": "nombre"},
            {"v": ligne["total_ht"], "fmt": "montant",
             "f": f"ROUND({base_formule}-{remise},0)" if remise else
                  f"ROUND({base_formule}*(1-{col_remise}{r}/100),0)"},
        ]
        lignes.append(cellules)
    derniere = premiere + len(calcule["lignes"]) - 1
    r_ht = derniere + 2
    vides = [""] * (4 + decalage)
    lignes += [
        [],
        vides + [{"v": "Total HT", "gras": True},
                 {"v": calcule["total_ht"], "fmt": "montant", "gras": True,
                  "f": f"SUM({col_total}{premiere}:{col_total}{derniere})"}],
        vides + [{"v": f"TVA {formater_nombre(calcule['tva_pct'])} %",
                  "gras": True},
                 {"v": calcule["montant_tva"], "fmt": "montant",
                  "gras": True,
                  "f": f"ROUND({col_total}{r_ht}"
                       f"*{calcule['tva_pct']}/100,0)"}],
        vides + [{"v": "Total TTC", "gras": True},
                 {"v": calcule["total_ttc"], "fmt": "montant", "gras": True,
                  "f": f"{col_total}{r_ht}+{col_total}{r_ht + 1}"}],
    ]
    feuille = {"nom": "Devis", "lignes": lignes,
               "largeurs": [44, 34] + ([14] if avec_visites else [])
               + [12, 18, 12, 18], "figer": 6}
    if images:
        # Posés sous les totaux, comme une image du Tableur (lot 18-2 E).
        poses, _ = _placement_signature_cachet(images, 180, 0)
        feuille["dessins"] = [{
            "id": f"signature-cachet-{pose['genre']}", "type": "image",
            "image": "data:image/png;base64," + base64.b64encode(
                images[pose["genre"]]["octets"]).decode(),
            "formatImage": "png", "colonne": 1, "ligne": r_ht + 4,
            "dx": round(pose["x_mm"] * 96 / 25.4),
            "dy": round(pose["y_mm"] * 96 / 25.4),
            "largeur": round(pose["largeur_mm"] * 96 / 25.4),
            "hauteur": round(pose["hauteur_mm"] * 96 / 25.4),
            "plan": rang,
        } for rang, pose in enumerate(poses)]
    return tableur_xlsx.ecrire_classeur([feuille])


def generer_excel_planning(donnees, prepare):
    """Planning annuel en Excel (tableur_xlsx existant), page paysage,
    une ligne par site et 12 mois, comme le document."""
    lignes = [
        [{"v": "Planning annuel de maintenance", "gras": True}],
        ["Client", _client_nom(donnees)],
        ["Contrat", _texte(donnees.get("contrat"))],
        ["Année", (prepare.get("calcule") or {}).get("annee", "")],
        [],
        [{"v": libelle, "gras": True} for libelle in
         ("N°", "Zone", "Site", "Équipements") + _MOIS_COURTS
         + ("Visites",)],
    ]
    for ligne in prepare["listes"].get("sites") or []:
        lignes.append(
            [ligne.get("numero", ""), ligne.get("zone", ""),
             {"v": ligne.get("site", ""),
              "gras": ligne.get("site") == "Total"},
             ligne.get("equipements", "")]
            + [ligne.get(f"mois_{i}", "") for i in range(1, 13)]
            + [{"v": ligne.get("visites", ""), "fmt": "nombre"}])
    feuille = {"nom": "Planning", "lignes": lignes,
               "largeurs": [6, 16, 22, 24] + [8] * 12 + [10],
               "figer": 6,
               "page": {"orientation": "paysage", "format": "A4",
                        "largeurPages": 1, "hauteurPages": 1,
                        "numero": "complet"}}
    return tableur_xlsx.ecrire_classeur([feuille])


# ── suivi annuel (data/suivi/) ──────────────────────────────────────────────
STATUTS_TRAVAIL = ("À faire", "En cours", "Terminé", "Bloqué")
REUSSITES = ("Réussi", "Partiel", "Échec")
STATUTS_FORMATION = ("À faire", "En cours", "Terminé", "Bloqué")
STATUTS_CERTIFICATION = ("À faire", "En cours", "Obtenue", "Expirée")

SUIVI_CHAMPS = {
    "travaux": ("date", "client", "travail", "statut", "montant",
                "reussite", "probleme", "solution", "type", "numero_devis",
                "document"),
    "formations": ("date", "formation", "organisme", "statut", "heures",
                   "appris"),
    "certifications": ("nom", "organisme", "statut", "date_obtenue",
                       "date_expiration", "score"),
}
SUIVI_LIBELLES = {
    "travaux": ("Date", "Client", "Travail", "Statut", "Montant",
                "Réussite", "Problème rencontré", "Solution", "Type",
                "N° de devis", "Document lié"),
    "formations": ("Date", "Formation", "Organisme", "Statut", "Heures",
                   "Ce qui a été appris"),
    "certifications": ("Nom", "Organisme", "Statut", "Date obtenue",
                       "Date d'expiration", "Score"),
}
SUIVI_DEFAUT = {"version": 1, "reglages": {"ajouter_sans_demander": False},
                "travaux": [], "formations": [], "certifications": []}


def dossier_suivi():
    return os.path.join(dossier_donnees(), "suivi")


def _chemin_suivi():
    return os.path.join(dossier_suivi(), "suivi.json")


def _lire_suivi():
    os.makedirs(dossier_suivi(), exist_ok=True)
    magasin, avertissements = _lire_json_magasin(
        _chemin_suivi(), SUIVI_DEFAUT, "du suivi")
    for genre in SUIVI_CHAMPS:
        if not isinstance(magasin.get(genre), list):
            magasin[genre] = []
    if not isinstance(magasin.get("reglages"), dict):
        magasin["reglages"] = {"ajouter_sans_demander": False}
    return magasin, avertissements


def _ecrire_suivi(magasin):
    os.makedirs(dossier_suivi(), exist_ok=True)
    _ecrire_json_atomique(_chemin_suivi(), magasin)


def _annee_ligne(genre, ligne):
    for cle in ("date", "date_obtenue", "date_expiration"):
        valeur = _texte(ligne.get(cle))
        if len(valeur) >= 4 and valeur[:4].isdigit():
            return int(valeur[:4])
    # Sans date (certification à passer, travail à planifier) : année en
    # cours, sinon la ligne n'apparaîtrait nulle part.
    return datetime.date.today().year


def _valider_ligne_suivi(genre, brut):
    if genre not in SUIVI_CHAMPS or not isinstance(brut, dict):
        raise Erreur("suivi : genre inconnu")
    ligne = {}
    for cle in SUIVI_CHAMPS[genre]:
        valeur = brut.get(cle)
        if cle in ("montant", "heures", "score"):
            if valeur in (None, ""):
                ligne[cle] = ""
            else:
                nombre = _decimal(valeur, cle)
                ligne[cle] = int(nombre) if nombre == nombre.to_integral_value() \
                    else float(nombre)
        elif cle.startswith("date"):
            texte = _texte(valeur)
            if texte:
                texte = analyser_date(texte, cle).isoformat()
            ligne[cle] = texte
        else:
            if valeur is not None and not isinstance(valeur, str):
                valeur = str(valeur)
            ligne[cle] = (valeur or "").strip()[:1000]
    statuts = {"travaux": STATUTS_TRAVAIL, "formations": STATUTS_FORMATION,
               "certifications": STATUTS_CERTIFICATION}[genre]
    if ligne.get("statut") and ligne["statut"] not in statuts:
        raise Erreur(f"statut inconnu : « {ligne['statut']} » "
                     f"({', '.join(statuts)})")
    if genre == "travaux" and ligne.get("reussite") \
            and ligne["reussite"] not in REUSSITES:
        raise Erreur(f"réussite inconnue : « {ligne['reussite']} »")
    ligne["id"] = str(brut.get("id") or uuid.uuid4().hex)[:64]
    ligne["par_sam"] = bool(brut.get("par_sam"))
    ligne["source_document"] = _texte(brut.get("source_document"))[:500]
    return ligne


def resume_suivi(magasin, annee, debut=None, fin=None):
    """Résumé calculé par le code, jamais par l'IA. Lot 18-4 B : avec
    debut/fin (dates), même formule sur la période du bilan — pas une
    deuxième formule."""
    if debut is not None and fin is not None:
        def dans_periode(ligne, cles):
            for cle in cles:
                valeur = _texte(ligne.get(cle))[:10]
                if len(valeur) == 10:
                    return debut.isoformat() <= valeur <= fin.isoformat()
            return False
        travaux = [l for l in magasin["travaux"]
                   if dans_periode(l, ("date",))]
        formations = [l for l in magasin["formations"]
                      if dans_periode(l, ("date",))]
        certifications = [l for l in magasin["certifications"]
                          if dans_periode(l, ("date_obtenue",
                                              "date_expiration"))]
    else:
        travaux = [l for l in magasin["travaux"]
                   if _annee_ligne("travaux", l) == annee]
        formations = [l for l in magasin["formations"]
                      if _annee_ligne("formations", l) == annee]
        certifications = [l for l in magasin["certifications"]
                          if _annee_ligne("certifications", l) == annee]
    par_statut = {s: 0 for s in STATUTS_TRAVAIL}
    for ligne in travaux:
        if ligne.get("statut") in par_statut:
            par_statut[ligne["statut"]] += 1
    termines = [l for l in travaux if l.get("statut") == "Terminé"]
    juges = [l for l in termines if l.get("reussite") in REUSSITES]
    reussis = [l for l in juges if l["reussite"] == "Réussi"]
    # Un devis ne compte comme montant généré que travail terminé.
    genere = sum(int(l["montant"]) for l in termines
                 if isinstance(l.get("montant"), (int, float)))
    a_venir = sum(int(l["montant"]) for l in travaux
                  if l.get("statut") in ("À faire", "En cours")
                  and isinstance(l.get("montant"), (int, float)))
    par_mois = []
    for mois in range(1, 13):
        du_mois = [l for l in travaux
                   if _texte(l.get("date"))[5:7] == f"{mois:02d}"]
        par_mois.append({
            "mois": MOIS_FR[mois - 1], "nombre": len(du_mois),
            "genere": sum(int(l["montant"]) for l in du_mois
                          if l.get("statut") == "Terminé"
                          and isinstance(l.get("montant"), (int, float)))})
    par_client = {}
    for ligne in travaux:
        client = _texte(ligne.get("client")) or "Sans client"
        bilan = par_client.setdefault(
            client, {"client": client, "nombre": 0, "genere": 0,
                     "a_venir": 0})
        bilan["nombre"] += 1
        if isinstance(ligne.get("montant"), (int, float)):
            if ligne.get("statut") == "Terminé":
                bilan["genere"] += int(ligne["montant"])
            elif ligne.get("statut") in ("À faire", "En cours"):
                bilan["a_venir"] += int(ligne["montant"])
    aujourdhui = datetime.date.today()
    expirees = bientot = 0
    for ligne in magasin["certifications"]:
        if not ligne.get("date_expiration"):
            continue
        try:
            expiration = analyser_date(ligne["date_expiration"],
                                       "expiration")
        except Erreur:
            continue
        if expiration < aujourdhui:
            expirees += 1
        elif expiration <= aujourdhui + datetime.timedelta(days=60):
            bientot += 1
    return {
        "annee": annee, "par_statut": par_statut,
        "nombre_travaux": len(travaux),
        "taux_reussite": round(100 * len(reussis) / len(juges))
        if juges else None,
        "montant_genere": genere, "montant_a_venir": a_venir,
        "par_mois": par_mois,
        "par_client": sorted(par_client.values(),
                             key=lambda b: -b["genere"]),
        "formations": len(formations),
        "heures_formation": sum(l["heures"] for l in formations
                                if isinstance(l.get("heures"), (int, float))),
        "certifications": len(certifications),
        "certifications_expirees": expirees,
        "certifications_bientot": bientot,
    }


def suivi_lire(annee=None):
    magasin, avertissements = _lire_suivi()
    annee = int(annee or datetime.date.today().year)
    annees = sorted({a for genre in SUIVI_CHAMPS
                     for l in magasin[genre]
                     if (a := _annee_ligne(genre, l))} | {annee},
                    reverse=True)
    return {
        "annee": annee, "annees": annees,
        "reglages": magasin["reglages"],
        "travaux": [l for l in magasin["travaux"]
                    if _annee_ligne("travaux", l) == annee],
        "formations": [l for l in magasin["formations"]
                       if _annee_ligne("formations", l) == annee],
        "certifications": [l for l in magasin["certifications"]
                           if _annee_ligne("certifications", l) == annee],
        "resume": resume_suivi(magasin, annee),
        "avertissements": avertissements,
    }


def suivi_ecrire(brut):
    """Ajoute ou met à jour une ligne. Pas de doublon : même id, ou même
    document source, = même ligne mise à jour."""
    if not isinstance(brut, dict):
        raise Erreur("suivi : objet attendu")
    genre = brut.get("genre")
    ligne = _valider_ligne_suivi(genre, brut.get("ligne") or {})
    with _VerrouFichier(_chemin_suivi()):
        magasin, avertissements = _lire_suivi()
        lignes = magasin[genre]
        for i, existante in enumerate(lignes):
            if existante.get("id") == ligne["id"] or (
                    ligne["source_document"]
                    and existante.get("source_document")
                    == ligne["source_document"]):
                ligne["id"] = existante.get("id") or ligne["id"]
                ligne["par_sam"] = ligne["par_sam"] or \
                    bool(existante.get("par_sam"))
                lignes[i] = ligne
                break
        else:
            lignes.append(ligne)
        _ecrire_suivi(magasin)
    return {"ligne": ligne, "avertissements": avertissements}


def suivi_supprimer(brut):
    """Suppression avec accord ; la ligne est rendue pour pouvoir annuler
    (ligne ajoutée par SAM annulable d'un clic)."""
    if not isinstance(brut, dict) or not brut.get("confirme"):
        raise Erreur("suppression dans le suivi : accord demandé")
    _exiger_accord_suppression()
    genre = brut.get("genre")
    if genre not in SUIVI_CHAMPS:
        raise Erreur("suivi : genre inconnu")
    with _VerrouFichier(_chemin_suivi()):
        magasin, _ = _lire_suivi()
        lignes = magasin[genre]
        for i, ligne in enumerate(lignes):
            if ligne.get("id") == brut.get("id"):
                retiree = lignes.pop(i)
                _ecrire_suivi(magasin)
                return {"supprimee": retiree}
    raise Erreur("ligne de suivi introuvable")


def suivi_reglage(brut):
    if not isinstance(brut, dict) \
            or not isinstance(brut.get("ajouter_sans_demander"), bool):
        raise Erreur("réglage du suivi : vrai ou faux attendu")
    with _VerrouFichier(_chemin_suivi()):
        magasin, _ = _lire_suivi()
        magasin["reglages"]["ajouter_sans_demander"] = \
            brut["ajouter_sans_demander"]
        _ecrire_suivi(magasin)
    return {"reglages": magasin["reglages"]}


def proposition_suivi(type_doc, donnees, prepare, numero, chemin_json,
                      source_id=None):
    """Ligne de suivi proposée après une fiche ou un devis. Rien n'est
    inventé : montant du devis = TTC calculé, fiche sans montant."""
    if type_doc == "devis":
        calcule = prepare.get("calcule") or {}
        travail = _texte(donnees.get("objet")) or ", ".join(
            _texte(l.get("designation"))
            for l in donnees.get("lignes") or [] if isinstance(l, dict))
        ligne = {"date": _texte(donnees.get("date")),
                 "client": _client_nom(donnees), "travail": travail,
                 "statut": "À faire",
                 "montant": calcule.get("total_ttc", ""),
                 "reussite": "", "probleme": "", "solution": "",
                 "type": "Devis", "numero_devis": numero or "",
                 "document": os.path.basename(chemin_json or "")}
    else:
        resultat = donnees.get("resultat") \
            if isinstance(donnees.get("resultat"), dict) else {}
        etat = _texte(resultat.get("etat") or donnees.get("resultat_etat"))
        # Même lecture que la couleur du document : « Non résolu » n'est
        # jamais un travail réussi, un résultat absent n'est pas inventé.
        couleur = couleur_etat(etat)
        if couleur == "#1e7a34":
            statut, reussite = "Terminé", "Réussi"
        elif couleur == "#b3261e":
            statut, reussite = "Bloqué", "Échec"
        elif _cle_registre(etat).startswith("partiel"):
            statut, reussite = "En cours", "Partiel"
        else:
            statut, reussite = "En cours", ""
        travaux = ", ".join(
            _texte(t.get("texte") if isinstance(t, dict) else t)
            for t in donnees.get("travaux") or [])
        ligne = {"date": _texte(donnees.get("date")),
                 "client": _client_nom(donnees),
                 "travail": _texte(donnees.get("objet")) or travaux,
                 "statut": statut, "montant": "", "reussite": reussite,
                 "probleme": _texte(donnees.get("probleme")),
                 "solution": _texte(resultat.get("detail")) or travaux,
                 "type": "Intervention", "numero_devis": "",
                 "document": os.path.basename(chemin_json or "")}
    ligne["par_sam"] = True
    # Identité stable du document (numéro de base du devis, document
    # d'origine pour une fiche) : une nouvelle version met à jour la
    # même ligne de suivi, jamais un doublon.
    ligne["source_document"] = source_id or chemin_json or ""
    return ligne


def suivi_apres_document(type_doc, donnees, prepare, numero, chemin_json,
                         source_id=None):
    """Après génération : ligne proposée à accepter/corriger/refuser, ou
    ajoutée tout de suite si le réglage « Ajouter sans me demander » est
    actif (éteint par défaut). Marquée SAM, annulable."""
    proposition = proposition_suivi(type_doc, donnees, prepare, numero,
                                    chemin_json, source_id)
    magasin, _ = _lire_suivi()
    existante = next((l for l in magasin["travaux"]
                      if l.get("source_document")
                      == proposition["source_document"]), None)
    if existante:
        # Mise à jour de la même ligne, jamais un doublon : les champs
        # corrigés par l'utilisateur (problème, solution, réussite) ne
        # sont pas écrasés par une proposition vide.
        fusion = dict(existante)
        if type_doc == "devis":
            # Un devis modifié ne remet pas le travail « À faire ».
            for cle in ("client", "montant", "numero_devis", "document"):
                fusion[cle] = proposition[cle]
        else:
            for cle, valeur in proposition.items():
                if valeur not in (None, "") and not (
                        cle == "statut" and not proposition["reussite"]):
                    fusion[cle] = valeur
        fusion["id"] = existante["id"]
        resultat = suivi_ecrire({"genre": "travaux", "ligne": fusion})
        return {"ajoutee": resultat["ligne"], "mise_a_jour": True}
    if magasin["reglages"].get("ajouter_sans_demander"):
        resultat = suivi_ecrire({"genre": "travaux", "ligne": proposition})
        return {"ajoutee": resultat["ligne"]}
    return {"proposee": proposition}


def _lignes_export_suivi(magasin, annee):
    feuilles = []
    for genre, nom in (("travaux", "Travaux"), ("formations", "Formations"),
                       ("certifications", "Certifications")):
        lignes = [[{"v": lib, "gras": True}
                   for lib in SUIVI_LIBELLES[genre]]]
        for ligne in magasin[genre]:
            if _annee_ligne(genre, ligne) != annee:
                continue
            rangee = []
            for cle in SUIVI_CHAMPS[genre]:
                valeur = ligne.get(cle, "")
                if cle == "montant" and isinstance(valeur, (int, float)):
                    rangee.append({"v": valeur, "fmt": "montant"})
                elif cle in ("heures", "score") \
                        and isinstance(valeur, (int, float)):
                    rangee.append({"v": valeur, "fmt": "nombre"})
                else:
                    rangee.append(_texte(valeur))
            lignes.append(rangee)
        feuilles.append({"nom": nom, "lignes": lignes,
                         "largeurs": [16] * len(SUIVI_CHAMPS[genre]),
                         "figer": 1})
    resume = resume_suivi(magasin, annee)
    lignes_resume = [[{"v": f"Suivi {annee} — résumé", "gras": True}], []]
    for statut, nombre in resume["par_statut"].items():
        lignes_resume.append([f"Travaux — {statut}", nombre])
    lignes_resume += [
        ["Taux de réussite %", resume["taux_reussite"] or ""],
        ["Montant généré (terminés)",
         {"v": resume["montant_genere"], "fmt": "montant"}],
        ["Montant à venir", {"v": resume["montant_a_venir"],
                             "fmt": "montant"}],
        [], [{"v": "Par mois", "gras": True},
             {"v": "Travaux", "gras": True}, {"v": "Généré", "gras": True}],
    ]
    for mois in resume["par_mois"]:
        lignes_resume.append([mois["mois"].capitalize(), mois["nombre"],
                              {"v": mois["genere"], "fmt": "montant"}])
    lignes_resume += [[], [{"v": "Par client", "gras": True},
                           {"v": "Travaux", "gras": True},
                           {"v": "Généré", "gras": True},
                           {"v": "À venir", "gras": True}]]
    for bilan in resume["par_client"]:
        lignes_resume.append([bilan["client"], bilan["nombre"],
                              {"v": bilan["genere"], "fmt": "montant"},
                              {"v": bilan["a_venir"], "fmt": "montant"}])
    feuilles.append({"nom": "Résumé", "lignes": lignes_resume,
                     "largeurs": [34, 14, 18, 18], "figer": 1})
    return feuilles


def _html_suivi(magasin, annee, theme=None):
    # Même style sobre que les documents (point 6) : bandeau
    # fond_encadre / couleur_texte gras, traits couleur_vive fins.
    theme = theme or THEME_DEFAUT
    resume = resume_suivi(magasin, annee)
    morceaux = [f"<h1>Suivi {annee}</h1>"]
    morceaux.append(
        "<table><thead><tr><th>Statut</th><th>Travaux</th></tr></thead><tbody>"
        + "".join(f"<tr><td>{html.escape(s)}</td><td>{n}</td></tr>"
                  for s, n in resume["par_statut"].items())
        + f"<tr><td>Taux de réussite</td><td>"
          f"{resume['taux_reussite'] if resume['taux_reussite'] is not None else '—'}"
          f"{' %' if resume['taux_reussite'] is not None else ''}</td></tr>"
        + f"<tr><td>Montant généré (terminés)</td><td>"
          f"{formater_montant(resume['montant_genere'])} F CFA</td></tr>"
        + f"<tr><td>Montant à venir</td><td>"
          f"{formater_montant(resume['montant_a_venir'])} F CFA</td></tr>"
        + "</tbody></table>")
    for genre, nom in (("travaux", "Travaux"), ("formations", "Formations"),
                       ("certifications", "Certifications")):
        morceaux.append(f"<h2>{nom}</h2><table><thead><tr>"
                        + "".join(f"<th>{html.escape(lib)}</th>"
                                  for lib in SUIVI_LIBELLES[genre])
                        + "</tr></thead><tbody>")
        for ligne in magasin[genre]:
            if _annee_ligne(genre, ligne) != annee:
                continue
            cellules = []
            for cle in SUIVI_CHAMPS[genre]:
                valeur = ligne.get(cle, "")
                texte = formater_montant(valeur) + " F CFA" \
                    if cle == "montant" and isinstance(valeur, (int, float)) \
                    else _texte(valeur)
                cellules.append(f"<td>{html.escape(texte)}</td>")
            morceaux.append("<tr>" + "".join(cellules) + "</tr>")
        morceaux.append("</tbody></table>")
    morceaux.append("<h2>Par mois</h2><table><thead><tr><th>Mois</th>"
                    "<th>Travaux</th><th>Généré</th></tr></thead><tbody>"
                    + "".join(
                        f"<tr><td>{html.escape(m['mois'].capitalize())}</td>"
                        f"<td>{m['nombre']}</td>"
                        f"<td>{formater_montant(m['genere'])} F CFA</td></tr>"
                        for m in resume["par_mois"]) + "</tbody></table>")
    morceaux.append("<h2>Par client</h2><table><thead><tr><th>Client</th>"
                    "<th>Travaux</th><th>Généré</th><th>À venir</th></tr>"
                    "</thead><tbody>"
                    + "".join(
                        f"<tr><td>{html.escape(b['client'])}</td>"
                        f"<td>{b['nombre']}</td>"
                        f"<td>{formater_montant(b['genere'])} F CFA</td>"
                        f"<td>{formater_montant(b['a_venir'])} F CFA</td></tr>"
                        for b in resume["par_client"]) + "</tbody></table>")
    css = (f"body{{font-family:{theme['police']},Arial,sans-serif;"
           f"font-size:{theme['taille']}pt;color:{theme['couleur_texte']}}}"
           f"h1{{font-size:20pt;color:{theme['couleur_principale']}}}"
           f"h2{{font-size:13pt;margin-top:6mm;padding:1.2mm 1.6mm;"
           f"background:{theme['fond_encadre']};"
           f"color:{theme['couleur_texte']};font-weight:700;"
           f"border:0.6pt solid {theme['couleur_vive']};"
           "break-after:avoid}"
           "table{width:100%;border-collapse:collapse;margin-bottom:4mm}"
           f"th,td{{border:0.6pt solid {theme['couleur_vive']};"
           "padding:1.2mm 1.6mm;text-align:left;vertical-align:top;"
           "overflow-wrap:anywhere}"
           "thead{display:table-header-group}tr{break-inside:avoid}"
           f"th{{background:{theme['fond_encadre']};"
           f"color:{theme['couleur_texte']};font-weight:700}}")
    return ("<!doctype html><html lang=\"fr\"><head><meta charset=\"utf-8\">"
            "<meta http-equiv=\"Content-Security-Policy\" "
            "content=\"default-src 'none'; style-src 'unsafe-inline'\">"
            f"<title>Suivi {annee}</title><style>{css}</style></head>"
            f"<body>{''.join(morceaux)}</body></html>")


def suivi_exporter(brut):
    """Export Excel et/ou PDF par année, dans data/suivi/exports/.
    Écraser un export existant demande l'accord (confirme)."""
    brut = brut or {}
    annee = int(brut.get("annee") or datetime.date.today().year)
    formats = set(brut.get("formats") or ("excel", "pdf"))
    if not formats or formats - {"excel", "pdf"}:
        raise Erreur("export du suivi : excel et/ou pdf attendus")
    magasin, avertissements = _lire_suivi()
    dossier = os.path.join(dossier_suivi(), "exports")
    os.makedirs(dossier, exist_ok=True)
    chemins = {}
    if "excel" in formats:
        chemins["excel"] = os.path.join(dossier, f"Suivi-{annee}.xlsx")
    if "pdf" in formats:
        chemins["pdf"] = os.path.join(dossier, f"Suivi-{annee}.pdf")
    existants = [c for c in chemins.values() if os.path.exists(c)]
    if existants and not brut.get("confirme"):
        return {"existe": True,
                "fichiers": [os.path.basename(c) for c in existants],
                "avertissements": avertissements}
    resultat = {"annee": annee, "avertissements": avertissements}
    if "excel" in chemins:
        _ecrire_atomique(chemins["excel"], tableur_xlsx.ecrire_classeur(
            _lignes_export_suivi(magasin, annee)))
        resultat["chemin_excel"] = chemins["excel"]
    if "pdf" in chemins:
        fd, tmp = tempfile.mkstemp(prefix=".marexgen-suivi-", suffix=".pdf",
                                   dir=dossier)
        os.close(fd)
        try:
            reglages, _ = lire_reglages()
            generer_pdf_document(
                _html_suivi(magasin, annee, reglages["theme"]), tmp,
                reglages["theme"]["marges"], f"Suivi {annee}")
            os.replace(tmp, chemins["pdf"])
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        resultat["chemin_pdf"] = chemins["pdf"]
    resultat["dossier"] = dossier
    return resultat


# ── lot 18-4 B : rapport de la semaine et bilan ─────────────────────────────
# « Rapport hebdomadaire » et « rapport de semaine » : le même document,
# un seul par semaine. Le code rassemble la semaine (lundi–dimanche) et
# ouvre un brouillon ; rien ne se prépare tout seul. Chiffres et lignes
# viennent du code, sans doublon ; SAM reformule seulement sur demande,
# texte montré avant acceptation (mécanisme existant du volet).

def _lundi_de(jour):
    return jour - datetime.timedelta(days=jour.weekday())


def _jour_ligne(jour):
    return f"{JOURS_FR[jour.weekday()].capitalize()} {jour.day}"


def _adapter_titre(modele, type_doc, donnees):
    """Adaptations du modèle selon les données, sans toucher au modèle
    gardé : rapport d'intervention ; fiche avec prochaine visite /
    contrat (sans eux, fiche exactement comme avant) ; contrat :
    titre de la variante, colonnes d'équipements de la variante,
    articles spécifiques insérés, ou articles des données à la place
    des blocs article du modèle."""
    donnees = donnees or {}
    if type_doc == "visite" and donnees.get("nature") == "intervention":
        modele = copy.deepcopy(modele)
        for bloc in modele["blocs"]:
            if bloc.get("genre") == "titre":
                bloc["titre"] = "Rapport d'intervention"
        return modele
    if type_doc == "intervention" and (donnees.get("prochaine_visite")
                                       or donnees.get("contrat")):
        modele = copy.deepcopy(modele)
        for bloc in modele["blocs"]:
            if bloc.get("genre") == "informations":
                cles = [c.get("cle") for c in bloc.get("champs") or []]
                for cle, libelle in (("prochaine_visite",
                                      "Prochaine visite"),
                                     ("contrat", "Contrat")):
                    if donnees.get(cle) and cle not in cles:
                        bloc.setdefault("champs", []).append(
                            {"cle": cle, "libelle": libelle})
                break
        return modele
    if type_doc not in ("contrat_maintenance", "contrat_location"):
        return modele
    modele = copy.deepcopy(modele)
    types = _types_contrat(type_doc, donnees)
    for bloc in modele["blocs"]:
        # Un seul type : numéro au lieu du même nom répété à chaque ligne.
        if bloc.get("id") == "entretien" and len(types) == 1:
            for c in bloc.get("champs") or []:
                if c.get("cle") == "type":
                    c.update(cle="numero", libelle="N°", largeur=8,
                             alignement="centre", format="nombre")
                elif c.get("cle") == "travail":
                    c["largeur"] = 92
        if bloc.get("id") == "annexe-planning" and donnees \
                and not donnees.get("visites"):
            bloc.setdefault("options", {})["texte"] = (
                "Les dates des visites sont dans le document « Planning "
                "annuel » joint au contrat et accepté par les deux parties.")
    if type_doc == "contrat_maintenance" and len(types) == 1:
        for bloc in modele["blocs"]:
            if bloc.get("genre") == "titre" \
                    and bloc.get("titre") == "Contrat de maintenance":
                bloc["titre"] = TYPES_EQUIPEMENTS[types[0]]["titre"]
    # Colonnes d'équipements de la variante (modèle par défaut seul).
    for bloc in modele["blocs"]:
        if bloc.get("id") == "equipements" \
                and bloc.get("genre") == "tableau":
            cles = [c.get("cle") for c in bloc.get("champs") or []]
            if cles == ["numero", "equipement", "serie", "site", "annee"]:
                champs = [{"cle": "numero", "libelle": "N°",
                           "largeur": 6, "alignement": "centre",
                           "format": "nombre"},
                          {"cle": "equipement", "libelle": "Équipement",
                           "largeur": 30, "alignement": "gauche",
                           "format": "texte"},
                          {"cle": "quantite", "libelle": "Qté",
                           "largeur": 7, "alignement": "centre",
                           "format": "nombre"}]
                if len(types) > 1:
                    champs.append({"cle": "type", "libelle": "Type",
                                   "largeur": 16, "alignement": "gauche",
                                   "format": "texte"})
                champs += [
                    {"cle": "serie", "libelle": "N° de série",
                     "largeur": 16, "alignement": "gauche",
                     "format": "texte"},
                    {"cle": "site", "libelle": "Site", "largeur": 16,
                     "alignement": "gauche", "format": "texte"}]
                vus = {c["cle"] for c in champs}
                for type_eq in types:
                    for cle, libelle, largeur in \
                            TYPES_EQUIPEMENTS[type_eq]["colonnes"]:
                        if cle not in vus:
                            champs.append({
                                "cle": cle, "libelle": libelle,
                                "largeur": largeur,
                                "alignement": "gauche", "format": "texte"})
                            vus.add(cle)
                champs.append({"cle": "annee", "libelle": "Année",
                               "largeur": 10, "alignement": "centre",
                               "format": "texte"})
                bloc["champs"] = champs
    # Articles : ceux des données remplacent les blocs article du
    # modèle ; sinon les spécifiques des variantes sont insérés après
    # « pieces_consommables » (communs une seule fois, sans doublon).
    fournis = [] if donnees.get("_articles_generes") else [
        a for a in donnees.get("articles") or [] if isinstance(a, dict)]
    if fournis:
        blocs, pose = [], False
        for bloc in modele["blocs"]:
            if bloc.get("genre") == "article":
                if not pose:
                    blocs += [_bloc(
                        _texte(a.get("id")) or f"article-{i}", "article",
                        titre=_texte(a.get("titre")),
                        options={"texte": _texte(a.get("texte"))})
                        for i, a in enumerate(fournis, 1)]
                    pose = True
                continue
            blocs.append(bloc)
        modele["blocs"] = blocs
    elif type_doc == "contrat_maintenance" and types:
        presents = {b["id"] for b in modele["blocs"]
                    if b.get("genre") == "article"}
        specifiques = []
        for type_eq in types:
            for id_ in TYPES_EQUIPEMENTS[type_eq]["articles"]:
                if id_ not in presents and id_ not in specifiques:
                    specifiques.append(id_)
        if specifiques:
            blocs = []
            for bloc in modele["blocs"]:
                blocs.append(bloc)
                if bloc.get("id") == "pieces_consommables":
                    blocs += _blocs_articles(specifiques)
            modele["blocs"] = blocs
    return modele


def _problemes_renvois_modele(modele):
    """Renvois {article:id}/{annexe:id} des blocs du modèle vers un
    bloc retiré : signalés avec le champ articles."""
    articles = {b["id"] for b in modele["blocs"]
                if b.get("genre") == "article"}
    annexes = {(b["id"][len("annexe-"):] if b["id"].startswith("annexe-")
                else b["id"]) for b in modele["blocs"]
               if b.get("genre") == "annexe"}
    problemes = []
    for bloc in modele["blocs"]:
        texte = (bloc.get("options") or {}).get("texte", "")
        for m in _RE_RENVOI.finditer(texte or ""):
            table = articles if m.group(1) == "article" else annexes
            if m.group(2) not in table:
                problemes.append({
                    "champ": "articles",
                    "message": f"Renvoi vers {m.group(1)} « {m.group(2)} » "
                               "retiré du modèle : corrige le renvoi ou "
                               "remets le bloc."})
    return problemes


def _statut_fiche(donnees):
    resultat = donnees.get("resultat") \
        if isinstance(donnees.get("resultat"), dict) else {}
    etat = _texte(resultat.get("etat") or donnees.get("resultat_etat"))
    couleur = couleur_etat(etat)
    if couleur == "#1e7a34":
        return "Terminé"
    if couleur == "#b3261e":
        return "Bloqué"
    return "En cours"


def _lignes_semaine(lundi):
    """Lignes du rapport de la semaine, sources comprises. Seuls les
    éléments de travail comptent : Intervention, Visite, ou élément
    avec un client — un rendez-vous personnel n'apparaît jamais."""
    import agenda as module_agenda
    dimanche = lundi + datetime.timedelta(days=6)
    dossier = dossier_donnees()
    lignes = {}

    def ajouter(cle, jour, client, travail, statut, source):
        if cle in lignes:
            if source not in lignes[cle]["source"]:
                lignes[cle]["source"] += " + " + source
            return lignes[cle]
        ligne = {"jour": _jour_ligne(jour), "client": client,
                 "travail": travail, "statut": statut,
                 "source": source, "_cle": cle, "_jour": jour.isoformat()}
        lignes[cle] = ligne
        return ligne

    # Rendez-vous de travail et tâches faites (agenda, même lecture).
    occurrences = module_agenda.Agenda(dossier).lister(
        lundi.isoformat(), (dimanche + datetime.timedelta(days=1)).isoformat())
    rdvs = []
    maintenant = module_agenda.maintenant_local()
    clients = [c for c in (_cle_registre(n) for n in
                           module_agenda.Agenda(dossier).clients()) if c]
    for occ in occurrences:
        jour = datetime.date.fromisoformat(occ["debut"][:10])
        if occ.get("source") == "tache":
            # Une tâche n'a pas de client : elle compte si elle en cite un,
            # sinon elle peut être personnelle.
            if occ["statut"] == "fait" and any(
                    c in _cle_registre(occ["titre"]) for c in clients):
                ajouter(f"tache:{occ['id']}", jour, "", occ["titre"],
                        "Terminé", "Tâche faite")
            continue
        if occ["genre"] != "rendez-vous" or occ["statut"] == "annule":
            continue
        if occ.get("type_rdv") not in ("intervention", "visite") \
                and not occ["client"].strip():
            continue    # personnel : jamais dans un rapport
        rdvs.append(occ)
        ajouter(f"rdv:{occ['id']}|{occ['occurrence']}", jour,
                occ["client"], occ["titre"],
                "Terminé" if occ["statut"] == "fait" else
                "En cours" if module_agenda._rdv_passe(occ, maintenant)
                else "À faire",
                "Rendez-vous " + (
                    "intervention" if occ.get("type_rdv") == "intervention"
                    else "visite" if occ.get("type_rdv") == "visite"
                    else "client"))
    # Fiches et visites créées : une intervention et sa fiche = une ligne.
    # Une fiche ne va qu'à un rendez-vous, comme pour les échéances.
    pris = set()
    docs = module_agenda.documents_crees(
        dossier, ("intervention", "visite"), depuis=lundi)
    for doc in docs:
        if doc["agenda"].get("element_id"):
            pris.add((doc["type"], f"rdv:{doc['agenda']['element_id']}|"
                      f"{doc['agenda'].get('occurrence')}"))
    for doc in docs:
        if not doc["date"] or not lundi <= doc["date"] <= dimanche:
            continue
        donnees = doc["donnees"]
        travail = _texte(donnees.get("objet")) or ", ".join(
            _texte(t.get("texte") if isinstance(t, dict) else t)
            for t in donnees.get("travaux") or []) \
            or _texte(donnees.get("probleme")) \
            or ("Fiche d'intervention" if doc["type"] == "intervention"
                else "Rapport de visite")
        statut = _statut_fiche(donnees) \
            if doc["type"] == "intervention" else "Terminé"
        source = ("Fiche d'intervention" if doc["type"] == "intervention"
                  else "Rapport de visite") \
            + f" du {date_fr(doc['date'])}"
        cle = f"doc:{os.path.relpath(doc['chemin'], dossier)}"
        lien = doc["agenda"]
        cle_rdv = f"rdv:{lien.get('element_id')}|{lien.get('occurrence')}"
        if lien.get("element_id") and cle_rdv in lignes:
            ligne = lignes[cle_rdv]
            ligne["travail"] = travail or ligne["travail"]
            ligne["statut"] = statut
            if source not in ligne["source"]:
                ligne["source"] += " + " + source
            lignes[cle] = ligne
            continue
        # Sans lien : même client, fiche datée du rendez-vous ou des
        # 7 jours suivants (même règle que l'échéance) — une seule ligne.
        fusion = None
        for occ in rdvs:
            besoin = {"sorte": "fiche" if doc["type"] == "intervention"
                      else "visite", "rdv": occ,
                      "jour": module_agenda._jour_occurrence(occ)}
            cle_occ = f"rdv:{occ['id']}|{occ['occurrence']}"
            if cle_occ in lignes and not lien.get("element_id") \
                    and (doc["type"], cle_occ) not in pris \
                    and module_agenda._document_regle(besoin, doc):
                fusion = lignes[cle_occ]
                pris.add((doc["type"], cle_occ))
                break
        if fusion is not None:
            fusion["travail"] = travail or fusion["travail"]
            fusion["statut"] = statut
            if source not in fusion["source"]:
                fusion["source"] += " + " + source
            lignes[cle] = fusion
        else:
            ajouter(cle, doc["date"], doc["client"], travail, statut,
                    source)
    # Suivi : travaux datés de la semaine, sans doublon avec la fiche.
    magasin, _ = _lire_suivi()
    for travail in magasin["travaux"]:
        try:
            jour = datetime.date.fromisoformat(
                str(travail.get("date"))[:10])
        except ValueError:
            continue
        if not lundi <= jour <= dimanche:
            continue
        source_doc = _texte(travail.get("source_document"))
        nom_doc = _texte(travail.get("document"))
        fusion = None
        for cle, ligne in lignes.items():
            if cle.startswith("doc:") and (
                    source_doc.endswith(cle[4:].replace(os.sep, "/"))
                    or source_doc == os.path.join(dossier, cle[4:])
                    or (nom_doc and os.path.basename(cle[4:]) == nom_doc)):
                fusion = ligne
                break
        if fusion is None:
            # Même jour, même client, même travail qu'un rendez-vous ou
            # une fiche déjà en ligne : une seule ligne, pas de doublon.
            signature = (jour.isoformat(),
                         _texte(travail.get("client")).lower(),
                         _texte(travail.get("travail")).lower())
            for ligne in lignes.values():
                if (ligne["_jour"], ligne["client"].lower(),
                        ligne["travail"].lower()) == signature:
                    fusion = ligne
                    break
        if fusion is not None:
            if travail.get("statut"):
                fusion["statut"] = travail["statut"]
            if "Suivi" not in fusion["source"]:
                fusion["source"] += " + Suivi"
            continue
        ajouter(f"suivi:{travail.get('id')}", jour,
                _texte(travail.get("client")),
                _texte(travail.get("travail")),
                _texte(travail.get("statut")) or "En cours", "Suivi")
    uniques = []
    vus = set()
    for ligne in lignes.values():
        if id(ligne) in vus:
            continue
        vus.add(id(ligne))
        uniques.append(ligne)
    uniques.sort(key=lambda l: (l["_jour"], l["client"], l["travail"]))
    return uniques, magasin


def rapport_preparer(brut=None):
    """Préparer le rapport de la semaine (bouton ou demande à SAM) :
    brouillon du type rapport existant, lignes du code avec leur
    source. Brouillon déjà commencé : on ajoute ce qui manque, on ne
    remplace jamais ce qui a été écrit à la main. Semaine vide : dit,
    rien d'inventé. Un seul rapport par semaine."""
    brut = brut or {}
    if brut.get("semaine_debut"):
        lundi = _lundi_de(analyser_date(brut["semaine_debut"],
                                        "début de semaine"))
    else:
        lundi = _lundi_de(datetime.date.today())
    dimanche = lundi + datetime.timedelta(days=6)
    assurer_dossiers()
    # Rapport déjà créé pour cette semaine : un seul, on le dit.
    import agenda as module_agenda
    existant = module_agenda._rapport_semaine_existe(
        module_agenda.documents_crees(dossier_donnees(), ("rapport",),
                                      depuis=lundi), lundi)
    if existant:
        return {"existe": True, "semaine_debut": lundi.isoformat(),
                "chemin_json": existant["chemin"],
                "message": "Le rapport de cette semaine existe déjà : "
                           "un seul par semaine."}
    try:
        lignes, magasin = _lignes_semaine(lundi)
    except module_agenda.ErreurAgenda as e:
        raise Erreur(str(e)) from e
    blocages = [{"point": _texte(t.get("travail")) or "Point bloqué",
                 "besoin": _texte(t.get("probleme")),
                 "qui": _texte(t.get("client"))}
                for t in magasin["travaux"]
                if t.get("statut") == "Bloqué"
                and lundi.isoformat() <= str(t.get("date"))[:10]
                <= dimanche.isoformat()]
    # Brouillon de la même semaine déjà commencé ?
    brouillon_id, donnees, version = "", None, None
    dossier_brouillons = _dossier_brouillons()
    for nom in sorted(os.listdir(dossier_brouillons)) \
            if os.path.isdir(dossier_brouillons) else []:
        if not nom.endswith(".json") or nom.startswith("Exemple_"):
            continue
        lu, _ = _lire_json_magasin(
            os.path.join(dossier_brouillons, nom), {}, "du brouillon")
        if lu.get("type") != "rapport":
            continue
        debut = _texte((lu.get("donnees") or {}).get("semaine_debut"))
        try:
            if _lundi_de(datetime.date.fromisoformat(debut[:10])) == lundi:
                brouillon_id = lu["id"]
                donnees = copy.deepcopy(lu.get("donnees") or {})
                version = lu.get("version")
                break
        except ValueError:
            continue
    if donnees is None and not lignes and not blocages:
        return {"brouillon": None, "semaine_debut": lundi.isoformat(),
                "semaine_fin": dimanche.isoformat(), "lignes": [],
                "ajoutees": 0, "vide": True, "avertissements": [],
                "message": "Semaine vide : aucun travail trouvé du "
                           f"{date_fr(lundi)} au {date_fr(dimanche)}. "
                           "Je n'invente rien."}
    if donnees is None:
        donnees = {"semaine_debut": lundi.isoformat(),
                   "semaine_fin": dimanche.isoformat(), "lignes": []}
    donnees.setdefault("semaine_debut", lundi.isoformat())
    donnees.setdefault("semaine_fin", dimanche.isoformat())
    presentes = {_texte(l.get("_cle")) for l in donnees.get("lignes") or []
                 if isinstance(l, dict)}
    presentes |= {(_cle_registre(l.get("jour")), _cle_registre(l.get("client")),
                   _cle_registre(l.get("travail")))
                  for l in donnees.get("lignes") or []
                  if isinstance(l, dict)}
    # Ligne préparée et jamais retouchée : remise à jour (un « En cours »
    # devient « Terminé »). Retouchée à la main : gardée telle quelle.
    a_jour = {l["_cle"]: l for l in lignes}
    champs = ("jour", "client", "travail", "statut")
    for ligne in donnees.get("lignes") or []:
        neuve = a_jour.get(ligne.get("_cle")) \
            if isinstance(ligne, dict) else None
        if neuve and ligne.get("_auto") == [
                _texte(ligne.get(c)) for c in champs]:
            ligne.update({c: neuve[c] for c in champs + ("source",)})
            ligne["_auto"] = [neuve[c] for c in champs]
    ajoutees = 0
    for ligne in lignes:
        signature = (_cle_registre(ligne["jour"]),
                     _cle_registre(ligne["client"]),
                     _cle_registre(ligne["travail"]))
        if ligne["_cle"] in presentes or signature in presentes:
            continue
        donnees.setdefault("lignes", []).append(dict(
            {k: ligne[k] for k in champs + ("source", "_cle")},
            _auto=[ligne[c] for c in champs]))
        ajoutees += 1
    points = {_cle_registre(b.get("point"))
              for b in donnees.get("blocages") or [] if isinstance(b, dict)}
    for blocage in blocages:
        if _cle_registre(blocage["point"]) not in points:
            donnees.setdefault("blocages", []).append(blocage)
    resultat = brouillon_ecrire({
        "id": brouillon_id or None, "type": "rapport",
        "donnees": donnees, "version_connue": version})
    if resultat.get("conflit"):
        raise Erreur("le brouillon du rapport a changé entre-temps : "
                     "rouvre-le puis réessaie")
    vide = not lignes
    return {
        "brouillon": resultat["brouillon"],
        "semaine_debut": lundi.isoformat(),
        "semaine_fin": dimanche.isoformat(),
        "lignes": [{k: l[k] for k in
                    ("jour", "client", "travail", "statut", "source")}
                   for l in lignes],
        "ajoutees": ajoutees, "vide": vide,
        "message": ("Semaine vide : aucun travail trouvé du "
                    f"{date_fr(lundi)} au {date_fr(dimanche)}. "
                    "Je n'invente rien." if vide else
                    f"Rapport de la semaine préparé : {len(lignes)} "
                    f"ligne(s), {ajoutees} ajoutée(s) au brouillon."),
        "avertissements": resultat.get("avertissements") or [],
    }


def _periode_bilan(brut):
    """Mois, trimestre, année ou deux dates → (début, fin, libellé)."""
    periode = _texte(brut.get("periode")) or "mois"
    aujourdhui = datetime.date.today()
    if periode == "dates":
        debut = analyser_date(brut.get("debut"), "début de période")
        fin = analyser_date(brut.get("fin"), "fin de période")
        if fin < debut:
            raise Erreur("la fin de période est avant le début")
        return debut, fin, f"du {date_fr(debut)} au {date_fr(fin)}"
    if brut.get("debut"):
        reference = analyser_date(brut["debut"], "période")
    else:
        reference = aujourdhui
    if periode == "mois":
        debut = reference.replace(day=1)
        fin = debut.replace(day=calendar.monthrange(
            debut.year, debut.month)[1])
        return debut, fin, f"{MOIS_FR[debut.month - 1]} {debut.year}"
    if periode == "trimestre":
        mois = (reference.month - 1) // 3 * 3 + 1
        debut = datetime.date(reference.year, mois, 1)
        fin_mois = mois + 2
        fin = datetime.date(reference.year, fin_mois,
                            calendar.monthrange(reference.year,
                                                fin_mois)[1])
        rang = (mois - 1) // 3 + 1
        return debut, fin, (f"{rang}{'er' if rang == 1 else 'e'} trimestre "
                            f"{debut.year}")
    if periode == "annee":
        annee = int(brut.get("annee") or reference.year)
        return (datetime.date(annee, 1, 1), datetime.date(annee, 12, 31),
                f"année {annee}")
    raise Erreur("période inconnue : mois, trimestre, année ou deux dates")


def _periode_precedente(periode, debut, fin):
    """Le mois, trimestre ou an d'avant en entier ; deux dates : la même
    durée juste avant."""
    veille = debut - datetime.timedelta(days=1)
    if periode == "dates":
        return debut - (fin - debut) - datetime.timedelta(days=1), veille
    recul = {"mois": 0, "trimestre": 2, "annee": 11}[periode]
    return datetime.date(veille.year, veille.month - recul, 1), veille


def bilan(brut=None):
    """Bilan pour la direction, à la demande seulement : une page A4 au
    thème des documents, chiffres de resume_suivi (pas de deuxième
    formule), export Word et PDF. Écraser demande l'accord."""
    brut = brut or {}
    debut, fin, libelle = _periode_bilan(brut)
    magasin, avertissements = _lire_suivi()
    resume = resume_suivi(magasin, debut.year, debut, fin)
    precedent = resume_suivi(magasin, debut.year, *_periode_precedente(
        _texte(brut.get("periode")) or "mois", debut, fin))
    comparaison = None
    if precedent["nombre_travaux"]:
        comparaison = {
            "termines": precedent["par_statut"].get("Terminé", 0),
            "montant_genere": precedent["montant_genere"],
            "taux_reussite": precedent["taux_reussite"],
            "nombre_travaux": precedent["nombre_travaux"],
        }
    bloquants = [t for t in magasin["travaux"]
                 if t.get("statut") == "Bloqué"
                 and debut.isoformat() <= str(t.get("date"))[:10]
                 <= fin.isoformat()]
    # Décisions attendues : celles notées dans les rapports de la période.
    import agenda as module_agenda
    decisions = []
    for doc in module_agenda.documents_crees(dossier_donnees(),
                                             ("rapport",), depuis=debut):
        if doc["date"] and debut <= doc["date"] <= fin:
            decision = _texte(doc["donnees"].get("decision_attendue"))
            if decision and decision not in decisions:
                decisions.append(decision)
            for blocage in doc["donnees"].get("blocages") or []:
                if isinstance(blocage, dict) and _texte(
                        blocage.get("qui")).lower().startswith("direction"):
                    texte = _texte(blocage.get("besoin")) \
                        or _texte(blocage.get("point"))
                    if texte and texte not in decisions:
                        decisions.append(texte)
    reglages, avert = lire_reglages()
    avertissements += avert
    modele, avert_modele = lire_modele("rapport", reglages)
    avertissements += avert_modele
    modele = copy.deepcopy(modele)
    par_statut = resume["par_statut"]
    taux = resume["taux_reussite"]
    lignes_resume = [{
        "termine": par_statut.get("Terminé", 0),
        "en_cours": par_statut.get("En cours", 0),
        "bloque": par_statut.get("Bloqué", 0),
        "decision": decisions[0] if decisions else "—",
    }]
    lignes_chiffres = [
        {"libelle": "Montant généré (travaux terminés)",
         "valeur": f"{formater_montant(resume['montant_genere'])} F CFA"},
        {"libelle": "Montant à venir",
         "valeur": f"{formater_montant(resume['montant_a_venir'])} F CFA"},
        {"libelle": "Taux de réussite",
         "valeur": f"{taux} %" if taux is not None else "—"},
    ]
    if comparaison:
        lignes_chiffres.append({
            "libelle": "Période précédente (terminés / généré / réussite)",
            "valeur": f"{comparaison['termines']} / "
                      f"{formater_montant(comparaison['montant_genere'])}"
                      f" F CFA / "
                      + (f"{comparaison['taux_reussite']} %"
                         if comparaison["taux_reussite"] is not None
                         else "—")})
    blocages = [{"point": _texte(t.get("travail")) or "Point bloqué",
                 "besoin": _texte(t.get("probleme")),
                 "qui": _texte(t.get("client"))}
                for t in bloquants[:8]]
    if len(bloquants) > 8:
        blocages.append({"point": f"… et {len(bloquants) - 8} de plus",
                         "besoin": "", "qui": ""})
    modele["blocs"] = _entete_titre_pied("Bilan") + [
        _infos("informations", [("periode", "Période"),
                                ("service", "Service"),
                                ("redige_par", "Rédigé par")]),
        _tableau("resume", "resume", [
            ("termine", "Terminé", 14, "centre", "nombre"),
            ("en_cours", "En cours", 14, "centre", "nombre"),
            ("bloque", "Bloqué", 14, "centre", "nombre"),
            ("decision", "Décision attendue", 58)]),
        _tableau("chiffres", "chiffres", [
            ("libelle", "Chiffres", 62), ("valeur", "Valeur", 38)]),
        _tableau("blocages", "blocages", [
            ("point", "Point bloqué", 40), ("besoin", "Ce qu'il faut", 38),
            ("qui", "Qui", 22)], options={"cacher_si_vide": True}),
        _bloc("decisions", "liste", titre="Décisions attendues",
              source="decisions", options={"cacher_si_vide": True}),
        _bloc("pied", "pied"),
    ]
    responsable = reglages["responsable"]
    prepare = {
        "valeurs": {
            "sous_titre": libelle.capitalize(),
            "periode": libelle.capitalize(),
            "service": reglages["service"]["nom"],
            "redige_par": responsable["nom"],
        },
        "listes": {"resume": lignes_resume, "chiffres": lignes_chiffres,
                   "blocages": blocages,
                   "decisions": decisions[:5]},
        "calcule": None, "date_doc": fin, "client_nom": "",
    }
    ctx = {"reglages": reglages, "vierge": False, "exemple": False,
           "numero": None, "titre_doc": "Bilan"}
    dossier = os.path.join(dossier_suivi(), "exports")
    os.makedirs(dossier, exist_ok=True)
    nom = "Bilan-" + re.sub(r"[^A-Za-z0-9]+", "-",
                            f"{debut.isoformat()}-{fin.isoformat()}")
    chemin_word = os.path.join(dossier, nom + ".docx")
    chemin_pdf = os.path.join(dossier, nom + ".pdf")
    existants = [c for c in (chemin_word, chemin_pdf)
                 if os.path.exists(c)]
    if existants and not brut.get("confirme"):
        return {"existe": True,
                "fichiers": [os.path.basename(c) for c in existants],
                "resume": resume, "periode": libelle,
                "avertissements": avertissements}
    # Une page A4 : même réduction progressive que les documents.
    compactage, pdf_octets, pdf_erreur = 0, None, None
    try:
        compactage, pdf_octets = _pdf_une_page(
            modele, prepare, ctx, reglages, dossier)
    except Erreur as e:
        pdf_erreur = str(e)
    _ecrire_atomique(chemin_word,
                     generer_docx(modele, prepare, ctx, compactage))
    if pdf_octets:
        _ecrire_atomique(chemin_pdf, pdf_octets)
    else:
        chemin_pdf = None
    html_apercu = generer_html(modele, prepare, ctx, inclure_pied=True,
                               compactage=compactage)
    carte = {"type": "document", "titre": f"Bilan — {libelle}",
             "pdf": chemin_pdf or "", "word": chemin_word,
             "excel": "", "dossier": dossier}
    resultat = {
        "periode": libelle, "debut": debut.isoformat(),
        "fin": fin.isoformat(), "resume": resume,
        "comparaison": comparaison,
        "points_bloques": len(bloquants), "decisions": decisions[:5],
        "chemin_word": chemin_word, "chemin_pdf": chemin_pdf,
        "dossier": dossier, "html": html_apercu,
        "carte": ":::carte " + json.dumps(carte, ensure_ascii=False)
                 + " :::",
        "avertissements": avertissements,
    }
    if pdf_erreur:
        resultat["note"] = pdf_erreur + " Le Word est créé."
    return resultat


def _lignes_depuis_classeur(feuilles):
    """Import : mêmes colonnes que l'export (en-têtes reconnus sans
    accents ni casse). Rend {genre: [lignes]}, erreurs par ligne."""
    resultat = {genre: [] for genre in SUIVI_CHAMPS}
    erreurs = []
    noms_feuilles = {"travaux": "travaux", "formations": "formations",
                     "certifications": "certifications"}
    for feuille in feuilles:
        genre = noms_feuilles.get(_cle_registre(feuille["nom"]))
        if not genre or not feuille["lignes"]:
            continue
        entetes = [_cle_registre(c) for c in feuille["lignes"][0]]
        attendues = [_cle_registre(lib) for lib in SUIVI_LIBELLES[genre]]
        positions = []
        for attendue in attendues:
            positions.append(entetes.index(attendue)
                             if attendue in entetes else None)
        if positions[0] is None and all(p is None for p in positions):
            erreurs.append(f"Feuille {feuille['nom']} : colonnes inconnues")
            continue
        for numero, rangee in enumerate(feuille["lignes"][1:], 2):
            if all(v in (None, "") for v in rangee):
                continue
            brut = {}
            for cle, position in zip(SUIVI_CHAMPS[genre], positions):
                valeur = rangee[position] if position is not None \
                    and position < len(rangee) else ""
                if isinstance(valeur, datetime.date):
                    valeur = valeur.isoformat()
                brut[cle] = valeur
            try:
                resultat[genre].append(_valider_ligne_suivi(genre, brut))
            except Erreur as e:
                erreurs.append(f"{feuille['nom']} ligne {numero} : {e}")
    return resultat, erreurs


def suivi_importer_apercu(chemin):
    """Aperçu avant d'accepter : rien n'est écrit."""
    if ".." in re.split(r"[\\/]", str(chemin or "")):
        raise Erreur("chemin refusé (..)")
    try:
        with open(chemin, "rb") as f:
            octets = f.read(tableur_xlsx.TAILLE_MAX + 1)
    except OSError:
        raise Erreur("fichier Excel introuvable")
    try:
        feuilles = tableur_xlsx.lire_classeur(octets)
    except tableur_xlsx.ErreurXlsx as e:
        raise Erreur(str(e))
    lignes, erreurs = _lignes_depuis_classeur(feuilles)
    return {"lignes": lignes, "erreurs": erreurs,
            "comptes": {g: len(l) for g, l in lignes.items()}}


def suivi_importer_accepter(brut):
    """Fusionne les lignes importées (pas de doublon : même date, client
    et travail / même formation / même certification = mise à jour)."""
    if not isinstance(brut, dict) or not isinstance(brut.get("lignes"), dict):
        raise Erreur("import du suivi : lignes attendues")
    ajoutees = mises_a_jour = 0
    with _VerrouFichier(_chemin_suivi()):
        magasin, _ = _lire_suivi()
        cles_doublon = {
            "travaux": lambda l: (_texte(l.get("date")),
                                  _cle_registre(l.get("client")),
                                  _cle_registre(l.get("travail"))),
            "formations": lambda l: (_texte(l.get("date")),
                                     _cle_registre(l.get("formation"))),
            "certifications": lambda l: (_cle_registre(l.get("nom")),
                                         _texte(l.get("date_obtenue"))),
        }
        for genre in SUIVI_CHAMPS:
            index = {cles_doublon[genre](l): i
                     for i, l in enumerate(magasin[genre])}
            for brut_ligne in brut["lignes"].get(genre) or []:
                ligne = _valider_ligne_suivi(genre, brut_ligne)
                cle = cles_doublon[genre](ligne)
                if cle in index:
                    ancienne = magasin[genre][index[cle]]
                    ligne["id"] = ancienne.get("id") or ligne["id"]
                    # Colonne absente ou vide : l'ancienne valeur reste.
                    for champ in SUIVI_CHAMPS[genre]:
                        if ligne[champ] == "":
                            ligne[champ] = ancienne.get(champ, "")
                    ligne["par_sam"] = bool(ancienne.get("par_sam"))
                    ligne["source_document"] = \
                        ancienne.get("source_document") or ""
                    magasin[genre][index[cle]] = ligne
                    mises_a_jour += 1
                else:
                    index[cle] = len(magasin[genre])
                    magasin[genre].append(ligne)
                    ajoutees += 1
        _ecrire_suivi(magasin)
    return {"ajoutees": ajoutees, "mises_a_jour": mises_a_jour}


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


# ── export / import de thème et modèles (validation avant écriture) ─────────
# Format exporté (lot 18-1 B) : reglages globaux, modeles (ancien
# format, modèle utilisé par type), modeles_par_type (modèles nommés
# dupliqués + utilisé), logo_base64 (logo global) et logos_base64
# (chaque fichier logo référencé, surcharges comprises). Jamais de
# signature ni de cachet. L'import lit aussi l'ancien format
# (modeles seuls, sans logo réglable) : chaque type présent remplace
# les modèles de ce type, les types absents ne bougent pas.
def _exporter_etat(candidat, reglages_base, avertissements):
    reglages = _reglages_candidat(candidat, reglages_base)
    modeles = {}
    for type_doc in TYPES:
        modele = _modele_choisi(candidat, type_doc)
        ancien = {"version": VERSION_MODELE, "type": type_doc,
                  "blocs": modele["blocs"]}
        if modele.get("theme"):
            ancien["theme"] = modele["theme"]
        if modele.get("logo"):
            ancien["logo"] = modele["logo"]
        modeles[type_doc] = ancien
    fichiers = {candidat["logo"]["fichier"]}
    for entree in candidat["types"].values():
        for modele in entree["modeles"]:
            if (modele.get("logo") or {}).get("fichier"):
                fichiers.add(modele["logo"]["fichier"])
    logos_base64 = {}
    for fichier in sorted(f for f in fichiers if f):
        octets, _ext = lire_logo(reglages, fichier)
        if octets:
            logos_base64[fichier] = base64.b64encode(octets).decode()
        else:
            avertissements.append(
                "Un logo référencé est introuvable ou abîmé : "
                "non exporté.")
    # Le logo commun n'est écrit qu'une fois : un export doit toujours
    # pouvoir être réimporté (5 Mo au plus).
    export = {"version": VERSION_MODELE, "reglages": reglages,
              "modeles": modeles,
              "modeles_par_type": candidat["types"],
              "logo_base64": logos_base64.pop(
                  candidat["logo"]["fichier"], ""),
              "logos_base64": logos_base64,
              "avertissements": avertissements}
    if len(json.dumps(export, ensure_ascii=False, indent=2)
           .encode("utf-8")) > TAILLE_THEME_MAX:
        raise Erreur("export trop lourd (5 Mo au plus) : choisis des logos "
                     "plus légers")
    return export


def exporter_theme():
    candidat, reglages, avertissements = _etat_applique()
    return _exporter_etat(candidat, reglages, avertissements)


def modeles_exporter(brut=None):
    """Export de l'éditeur : état appliqué, ou candidat complet
    fourni (exporté sans être appliqué). Réservé à l'appli."""
    _reserve_appli("l'éditeur de modèles")
    assurer_dossiers()
    brut = brut or {}
    if isinstance(brut.get("candidat"), dict) or "types" in brut:
        candidat = _charge_candidat(brut, complet=True)
        _applique, reglages, _avert = _etat_applique()
        return _exporter_etat(candidat, reglages, [])
    return exporter_theme()


def _decoder_logo_exporte(valeur, champ):
    if not isinstance(valeur, str):
        raise Erreur(f"{champ} : texte attendu")
    try:
        octets = base64.b64decode(valeur, validate=True)
    except Exception:
        raise Erreur(f"{champ} illisible")
    ext, _larg, _haut = analyser_logo(octets)
    nom = "logo-" + hashlib.sha256(octets).hexdigest()[:16] + "." + ext
    return nom, octets


def importer_theme(chemin):
    if ".." in re.split(r"[\\/]", str(chemin)):
        raise Erreur("chemin refusé (..)")
    try:
        taille = os.path.getsize(chemin)
    except OSError:
        raise Erreur("fichier de thème introuvable")
    if taille > TAILLE_THEME_MAX:
        raise Erreur("thème trop grand (5 Mo au plus)")
    try:
        with open(chemin, encoding="utf-8") as f:
            brut = json.load(f)
    except Exception:
        raise Erreur("fichier de thème illisible (JSON attendu)")
    if not isinstance(brut, dict) or set(brut) - {
            "version", "reglages", "modeles", "modeles_par_type",
            "logo_base64", "logos_base64", "avertissements"}:
        raise Erreur("thème : structure inconnue")
    if brut.get("version", VERSION_MODELE) != VERSION_MODELE:
        raise Erreur("thème : version non prise en charge")
    # Tout est validé champ par champ AVANT d'écrire quoi que ce
    # soit : en cas d'erreur, rien n'est modifié.
    reglages = valider_reglages(brut.get("reglages") or {},
                                html_interdit=True)
    if brut.get("modeles") is not None \
            and not isinstance(brut["modeles"], dict):
        raise Erreur("thème.modeles : objet attendu")
    anciens = {}
    for type_doc, modele_brut in (brut.get("modeles") or {}).items():
        if type_doc not in TYPES:
            raise Erreur(f"thème : type inconnu « {type_doc} »")
        anciens[type_doc] = valider_modele(modele_brut, type_doc)
    remplaces = {}
    if brut.get("modeles_par_type") is not None:
        remplaces = _valider_types_modeles(brut["modeles_par_type"])
    else:
        for type_doc, ancien in anciens.items():
            modele = {"id": "principal", "nom": "Modèle principal",
                      "blocs": ancien["blocs"]}
            if ancien.get("theme"):
                modele["theme"] = ancien["theme"]
            if ancien.get("logo"):
                modele["logo"] = ancien["logo"]
            remplaces[type_doc] = {"utilise": "principal",
                                   "modeles": [modele]}
    logos = {}                      # nom de fichier -> octets vérifiés
    if brut.get("logos_base64") is not None:
        if not isinstance(brut["logos_base64"], dict) \
                or len(brut["logos_base64"]) > 60:
            raise Erreur("logos_base64 : objet attendu")
        for fichier, valeur in brut["logos_base64"].items():
            nom, octets = _decoder_logo_exporte(valeur, "logos_base64")
            # Le nom référencé doit être celui de l'empreinte, sinon
            # les modèles importés pointeraient un autre fichier.
            if fichier != nom:
                raise Erreur("logos_base64 : nom de fichier incohérent")
            logos[nom] = octets
    if brut.get("logo_base64"):
        nom, octets = _decoder_logo_exporte(brut["logo_base64"],
                                            "logo_base64")
        logos[nom] = octets
        reglages["societe"]["logo"] = nom
    # Candidat complet à appliquer : types importés remplacés, les
    # autres gardent leurs modèles appliqués ; thème/logo globaux de
    # l'import. Validé avant toute écriture.
    applique, _reglages_actuels, _avert = _etat_applique()
    types = copy.deepcopy(applique["types"])
    types.update(remplaces)
    candidat = _candidat_valide({
        "version": VERSION_MODELE, "theme": reglages["theme"],
        "logo": {"fichier": reglages["societe"]["logo"],
                 "taille_mm": reglages["logo"]["taille_mm"],
                 "position": reglages["logo"]["position"]},
        "types": types}, complet=True)
    assurer_dossiers()
    for nom, octets in logos.items():
        cible = os.path.join(dossier_documents(), "logos", nom)
        if not os.path.exists(cible):
            _ecrire_atomique(cible, octets)
    _ecrire_etat_applique(candidat, reglages_base=reglages)
    _supprimer_brouillon_editeur()
    return {"importe": True, "modeles": sorted(remplaces)}


def modeles_importer(chemin):
    """Import de l'éditeur (sélecteur Windows, confirmation à
    l'écran car il remplace les modèles) : réservé à l'appli, rend
    l'état complet après import."""
    _reserve_appli("l'éditeur de modèles")
    resultat = importer_theme(chemin)
    etat = _etat_editeur()
    etat.update(resultat)
    return etat


def reglages_lire():
    assurer_dossiers()
    reglages, avertissements = lire_reglages()
    for type_doc in TYPES:
        _, avert = lire_modele(type_doc, reglages)
        avertissements += avert
    avertissements = list(dict.fromkeys(avertissements))
    annee = datetime.date.today().year
    return {"reglages": reglages, "annee": annee,
            "prochain_numero": prochain_numero_devis(
                annee, reglages["devis"]["prefixe"]),
            "prochains_numeros": {
                cle: prochain_numero(cle, annee,
                                     reglages[cle]["prefixe"])
                for cle in _PREFIXES_DEFAUT},
            "types": [{"type": t, "nom": i["nom"]} for t, i in TYPES.items()],
            "avertissements": avertissements}


def reglages_ecrire(brut):
    if not isinstance(brut, dict):
        raise Erreur("réglages : objet attendu")
    reglages = valider_reglages(brut.get("reglages") or brut)
    prochain = brut.get("prochain_numero")
    annee = brut.get("annee") or datetime.date.today().year
    if prochain not in (None, ""):
        if isinstance(prochain, str) and prochain.isdigit():
            prochain = int(prochain)
        regler_prochain_numero_devis(int(annee), prochain)
    ecrire_reglages(reglages)
    return reglages_lire()


# ── CLI ─────────────────────────────────────────────────────────────────────
def _lire_stdin_json_optionnel():
    brut = sys.stdin.buffer.read(2 * 1024 * 1024 + 1)
    if not brut.strip():
        return {}
    try:
        return json.loads(brut.decode("utf-8"))
    except Exception:
        raise Erreur("données JSON illisibles sur l'entrée standard")


def _lire_stdin_json(maxi=2 * 1024 * 1024):
    brut = sys.stdin.buffer.read(maxi + 1)
    if len(brut) > maxi:
        raise Erreur(f"données trop grandes ({maxi // (1024 * 1024)} Mo "
                     "au plus)")
    try:
        return json.loads(brut.decode("utf-8"))
    except Exception:
        raise Erreur("données JSON illisibles sur l'entrée standard")


def main(argv=None):
    parseur = argparse.ArgumentParser(prog="documents.py")
    sous = parseur.add_subparsers(dest="commande", required=True)
    sous.add_parser("types")
    for nom in ("champs", "creer", "vierge", "exemple", "apercu",
                "formulaire", "apercu-donnees", "valider"):
        p = sous.add_parser(nom)
        p.add_argument("type")
        if nom == "exemple":
            p.add_argument("--dossier", default=None)
    # Lot 18-2 : volet Documents, suivi, nos produits (JSON sur stdin
    # quand la commande prend des données).
    for nom in ("reglages-lire", "reglages-ecrire", "exporter-theme",
                "liste", "brouillon-ecrire", "brouillons-lister",
                "brouillon-supprimer", "clients-lister", "client-ecrire",
                "client-supprimer", "sites-lire", "sites-ecrire",
                "produits-chercher", "produit-ligne", "suivi-lire",
                "suivi-ecrire", "suivi-supprimer", "suivi-reglage",
                "suivi-exporter", "suivi-importer-accepter",
                "rapport-preparer", "bilan",
                # Lot 18-5 B : suivi des contrats. Lecture pour SAM ;
                # actions et préparations réservées à l'écran.
                "contrats-lister", "contrats-lecture", "contrats-action",
                "contrats-preparer-fiche", "contrats-preparer-planning",
                "contrats-preparer-releve", "contrats-releve-info",
                "contrats-devis-depassement",
                "document-ouvrir",
                # Lot 18-2 G : corbeille d'une version, miniature à la
                # demande (écran seulement pour la miniature).
                "document-supprimer", "document-miniature",
                # Lot 18-2 F : page Signature et cachet (appli seulement,
                # interdites au code de SAM par bridge_securite).
                "signature-cachet-lire", "signature-cachet-enregistrer",
                "signature-cachet-supprimer",
                "signature-cachet-largeur",
                # Lot 18-1 B : éditeur de modèles (appli seulement,
                # interdites au code de SAM par bridge_securite).
                "modeles-lire", "modeles-apercu", "modeles-essai",
                "modeles-brouillon-ecrire", "modeles-brouillon-abandonner",
                "modeles-valider", "modeles-dupliquer", "modeles-renommer",
                "modeles-utiliser", "modeles-retablir", "modeles-supprimer",
                "modeles-exporter"):
        sous.add_parser(nom)
    for nom in ("logo", "importer-theme", "brouillon-lire",
                "suivi-importer-apercu",
                # Lot 18-1 B : chemin du sélecteur Windows seulement.
                "modeles-importer", "modeles-logo-choisir"):
        p = sous.add_parser(nom)
        p.add_argument("chemin")
    try:
        args = parseur.parse_args(argv)
    except SystemExit:
        return 2
    try:
        assurer_dossiers(datetime.date.today().year)
        if args.commande == "types":
            sortie = {"types": [{"type": t, "nom": i["nom"]}
                                for t, i in TYPES.items()]}
        elif args.commande == "champs":
            if args.type not in TYPES:
                raise Erreur(f"type inconnu : {args.type}")
            sortie = {"type": args.type, "nom": TYPES[args.type]["nom"],
                      "champs": TYPES[args.type]["champs"]}
        elif args.commande == "creer":
            sortie = creer_document(args.type, _lire_stdin_json())
        elif args.commande == "vierge":
            sortie = creer_document(args.type, vierge=True, avec_json=False)
        elif args.commande == "exemple":
            sortie = creer_document(args.type, exemple=True,
                                    dossier_sortie=args.dossier,
                                    avec_json=args.dossier is None)
        elif args.commande == "apercu":
            print(apercu_html(args.type))
            return 0
        elif args.commande == "reglages-lire":
            sortie = reglages_lire()
        elif args.commande == "reglages-ecrire":
            sortie = reglages_ecrire(_lire_stdin_json())
        elif args.commande == "logo":
            sortie = {**enregistrer_logo(args.chemin), **reglages_lire()}
        elif args.commande == "importer-theme":
            # Lot 18-1 B : l'import remplace les modèles, réservé à
            # l'appli (même preuve que signature-cachet).
            _reserve_appli("l'éditeur de modèles")
            sortie = {**importer_theme(args.chemin), **reglages_lire()}
        elif args.commande == "exporter-theme":
            _reserve_appli("l'éditeur de modèles")
            sortie = exporter_theme()
        elif args.commande == "formulaire":
            sortie = formulaire_document(args.type)
        elif args.commande == "valider":
            # Contrôles du code sans rien créer : erreurs structurées
            # [{champ, message}] + avertissements non bloquants.
            if args.type not in TYPES:
                raise Erreur(f"type inconnu : {args.type}")
            donnees_val = _lire_stdin_json()
            if args.type in ("contrat_maintenance", "contrat_location",
                             "devis_contrat"):
                sortie = valider_contrat(args.type, donnees_val)
            elif args.type == "planning":
                sortie = valider_planning(donnees_val)
            elif args.type in ("releve", "fiche_technique"):
                ctx_val = {"reglages": lire_reglages()[0], "vierge": False,
                           "exemple": False, "apercu": True}
                preparer = _preparer_releve if args.type == "releve" \
                    else _preparer_fiche_technique
                sortie = preparer(
                    normaliser_donnees(donnees_val), ctx_val)["validation"]
            else:
                sortie = {"erreurs": [], "avertissements": []}
        elif args.commande == "apercu-donnees":
            sortie = apercu_donnees(args.type, _lire_stdin_json())
        elif args.commande == "liste":
            sortie = liste_documents(_lire_stdin_json_optionnel())
        elif args.commande == "document-ouvrir":
            sortie = document_ouvrir(
                (_lire_stdin_json_optionnel() or {}).get("chemin_json"))
        elif args.commande == "document-supprimer":
            sortie = document_supprimer(_lire_stdin_json())
        elif args.commande == "document-miniature":
            sortie = document_miniature(_lire_stdin_json())
        elif args.commande == "brouillon-ecrire":
            sortie = brouillon_ecrire(_lire_stdin_json())
        elif args.commande == "brouillon-lire":
            sortie = brouillon_lire(args.chemin)
        elif args.commande == "brouillons-lister":
            sortie = brouillons_lister()
        elif args.commande == "brouillon-supprimer":
            sortie = brouillon_supprimer(_lire_stdin_json())
        elif args.commande == "clients-lister":
            sortie = clients_lister()
        elif args.commande == "client-ecrire":
            sortie = client_ecrire(_lire_stdin_json())
        elif args.commande == "client-supprimer":
            sortie = client_supprimer(_lire_stdin_json())
        elif args.commande == "sites-lire":
            sortie = sites_lire()
        elif args.commande == "sites-ecrire":
            sortie = sites_ecrire(_lire_stdin_json())
        elif args.commande == "produits-chercher":
            sortie = produits_chercher(_lire_stdin_json())
        elif args.commande == "produit-ligne":
            sortie = produit_ligne(_lire_stdin_json())
        elif args.commande == "suivi-lire":
            sortie = suivi_lire((_lire_stdin_json_optionnel() or {}).get("annee"))
        elif args.commande == "suivi-ecrire":
            sortie = suivi_ecrire(_lire_stdin_json())
        elif args.commande == "suivi-supprimer":
            sortie = suivi_supprimer(_lire_stdin_json())
        elif args.commande == "suivi-reglage":
            sortie = suivi_reglage(_lire_stdin_json())
        elif args.commande == "suivi-exporter":
            sortie = suivi_exporter(_lire_stdin_json())
        elif args.commande == "rapport-preparer":
            sortie = rapport_preparer(_lire_stdin_json_optionnel())
        elif args.commande == "bilan":
            sortie = bilan(_lire_stdin_json_optionnel())
        elif args.commande.startswith("contrats-"):
            # Lot 18-5 B : SAM lit la liste ; marquer payé, faite,
            # reportée, renouvelé ou résilié est un clic de
            # l'utilisateur dans l'écran, refusé ici même en Godmode
            # (preuve de l'appli exigée, comme signature-cachet).
            import contrats_suivi
            if args.commande in ("contrats-lister", "contrats-lecture"):
                sortie = contrats_suivi.lecture_sam() \
                    if args.commande == "contrats-lecture" \
                    else contrats_suivi.lister_contrats()
            elif args.commande == "contrats-releve-info":
                sortie = contrats_suivi.releve_info(
                    _lire_stdin_json_optionnel())
            else:
                _reserve_appli("l'onglet Contrats")
                fonctions_contrats = {
                    "contrats-action": contrats_suivi.action_contrat,
                    "contrats-preparer-fiche":
                        contrats_suivi.preparer_fiche,
                    "contrats-preparer-planning":
                        contrats_suivi.preparer_planning,
                    "contrats-preparer-releve":
                        contrats_suivi.preparer_releve,
                    "contrats-devis-depassement":
                        contrats_suivi.devis_depassement,
                }
                sortie = fonctions_contrats[args.commande](
                    _lire_stdin_json_optionnel())
        elif args.commande == "suivi-importer-apercu":
            sortie = suivi_importer_apercu(args.chemin)
        elif args.commande == "suivi-importer-accepter":
            sortie = suivi_importer_accepter(_lire_stdin_json())
        elif args.commande == "signature-cachet-lire":
            sortie = signature_cachet_lire()
        elif args.commande == "signature-cachet-enregistrer":
            sortie = signature_cachet_enregistrer(
                _lire_stdin_json(4 * 1024 * 1024))
        elif args.commande == "signature-cachet-supprimer":
            sortie = signature_cachet_supprimer(_lire_stdin_json())
        elif args.commande == "signature-cachet-largeur":
            sortie = signature_cachet_largeur(_lire_stdin_json())
        elif args.commande.startswith("modeles-"):
            # Lot 18-1 B : toutes réservées à l'appli (vérifié ici
            # avant de lire stdin, et dans chaque fonction),
            # candidat complet jusqu'à 5 Mo.
            _reserve_appli("l'éditeur de modèles")
            fonctions = {
                "modeles-lire": lambda: modeles_lire(),
                "modeles-apercu": lambda: modeles_apercu(
                    _lire_stdin_json(5 * 1024 * 1024)),
                "modeles-essai": lambda: modeles_essai(
                    _lire_stdin_json(5 * 1024 * 1024)),
                "modeles-brouillon-ecrire": lambda:
                    modeles_brouillon_ecrire(
                        _lire_stdin_json(5 * 1024 * 1024)),
                "modeles-brouillon-abandonner": lambda:
                    modeles_brouillon_abandonner(
                        _lire_stdin_json_optionnel()),
                "modeles-valider": lambda: modeles_valider(
                    _lire_stdin_json(5 * 1024 * 1024)),
                "modeles-dupliquer": lambda: modeles_dupliquer(
                    _lire_stdin_json(5 * 1024 * 1024)),
                "modeles-renommer": lambda: modeles_renommer(
                    _lire_stdin_json(5 * 1024 * 1024)),
                "modeles-utiliser": lambda: modeles_utiliser(
                    _lire_stdin_json(5 * 1024 * 1024)),
                "modeles-retablir": lambda: modeles_retablir(
                    _lire_stdin_json(5 * 1024 * 1024)),
                "modeles-supprimer": lambda: modeles_supprimer(
                    _lire_stdin_json(5 * 1024 * 1024)),
                "modeles-exporter": lambda: modeles_exporter(
                    _lire_stdin_json_optionnel()),
                "modeles-importer": lambda: modeles_importer(args.chemin),
                "modeles-logo-choisir": lambda: modeles_logo_choisir(
                    args.chemin),
            }
            sortie = fonctions[args.commande]()
        print(json.dumps(sortie, ensure_ascii=False))
        return 0
    except Erreur as e:
        erreur = {"erreur": str(e)}
        if e.manquants:
            erreur["manquants"] = e.manquants
        if e.erreurs:
            erreur["erreurs"] = e.erreurs
        print(json.dumps(erreur, ensure_ascii=False))
        return 1
    except Exception as e:
        print(json.dumps({"erreur": f"erreur ({type(e).__name__})"},
                         ensure_ascii=False))
        return 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="")
    except Exception:
        pass
    sys.exit(main())
