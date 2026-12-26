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

Un modèle est un JSON versionné : thème, société/service/responsable et une
liste ordonnée de BLOCS génériques (en-tête, titre, informations, encadré,
texte, liste, cases, tableau, totaux, montant en lettres, signatures, pied).
Le même JSON produit l'aperçu HTML, le PDF (Chromium via src/pdf.py) et le
Word .docx (bibliothèque standard). Aucune présentation codée à part.

Les types de documents vivent dans le registre TYPES : ajouter un type
(contrat, planning, relevé…) = une entrée du registre (champs, blocs,
préparation des valeurs), sans toucher au moteur de rendu.

Données (jamais dans le dépôt) : <données>/documents/{modeles,logos,
brouillons,devis/AAAA,interventions/AAAA,rapports/AAAA,reunions/AAAA,
visites/AAAA}. Le dépôt ne contient que les modèles neutres ci-dessous.
"""

import argparse
import base64
import copy
import datetime
import decimal
import hashlib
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
import uuid
import zipfile

RACINE = os.path.dirname(os.path.abspath(__file__))
VERSION_MODELE = 1
CREATE_NO_WINDOW = 0x08000000

POLICES = ("Arial", "Calibri", "Times New Roman", "Georgia")
GENRES_BLOCS = (
    "entete", "titre", "informations", "encadre", "texte", "liste", "cases",
    "tableau", "totaux", "montant_lettres", "signatures", "pied",
)
FORMATS_COLONNE = ("texte", "nombre", "montant", "etat", "case", "numero")
TAILLE_LOGO_MAX = 2 * 1024 * 1024
DIMENSION_LOGO_MAX = 4000
TAILLE_THEME_MAX = 5 * 1024 * 1024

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


class Erreur(Exception):
    """Erreur courte en français (jamais de traceback vers SAM)."""

    def __init__(self, message, manquants=None):
        super().__init__(message)
        self.manquants = manquants or []


# ── dossiers de données ─────────────────────────────────────────────────────
def dossier_donnees():
    """Même fonction que fichiers.py / bridge.py : MAREXGEN_APP, sinon
    MAREXGEN_DATA, sinon ./data. Jamais de chemin fixe."""
    base = os.environ.get("MAREXGEN_APP", "").strip() \
        or os.environ.get("MAREXGEN_DATA", "").strip() or "data"
    return os.path.abspath(base)


def dossier_documents():
    return os.path.join(dossier_donnees(), "documents")


def assurer_dossiers(annee=None):
    """Crée l'arborescence documents/ si elle manque. Ne déplace, ne
    renomme et ne supprime jamais rien d'existant."""
    base = dossier_documents()
    for sous in ("modeles", "logos", "brouillons"):
        os.makedirs(os.path.join(base, sous), exist_ok=True)
    for info in TYPES.values():
        os.makedirs(os.path.join(base, info["dossier"]), exist_ok=True)
        if annee:
            os.makedirs(os.path.join(base, info["dossier"], str(annee)),
                        exist_ok=True)
    return base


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
        os.replace(tmp, chemin)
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
    return texte[0].upper() + texte[1:] + de + " francs CFA TTC"


def calculer_devis(lignes, tva_pct):
    """Totaux faits par le code : un total fourni par l'IA est ignoré.
    Remise facultative par ligne : remise_pct (%) ou remise (francs)."""
    calculees = []
    total_ht = 0
    total_brut = 0
    for i, ligne in enumerate(lignes, 1):
        qte = _decimal(ligne.get("quantite", 1), f"quantité ligne {i}")
        # Arrondi d'abord : le prix affiché × la quantité donne le total.
        pu = decimal.Decimal(arrondir_franc(_decimal(
            ligne.get("prix_unitaire"), f"prix unitaire ligne {i}")))
        if qte <= 0:
            raise Erreur(f"quantité ligne {i} : doit être positive")
        if pu < 0:
            raise Erreur(f"prix unitaire ligne {i} : doit être positif ou nul")
        brut = qte * pu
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
        calculees.append({**ligne, "quantite": float(qte)
                          if qte != qte.to_integral_value() else int(qte),
                          "prix_unitaire": arrondir_franc(pu),
                          "total_ht": total})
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
                             "responsable", "devis"}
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
        "devis": dict(DEVIS_DEFAUT),
    }
    logo = reglages["societe"]["logo"]
    if logo and (logo != os.path.basename(logo) or ".." in logo
                 or "/" in logo or "\\" in logo
                 or not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", logo)):
        raise Erreur("societe.logo : nom de fichier simple attendu")
    devis = brut.get("devis") or {}
    if not isinstance(devis, dict) or set(devis) - {"prefixe"}:
        raise Erreur("devis : seul le préfixe est réglable ici")
    if "prefixe" in devis:
        prefixe = devis["prefixe"]
        if not isinstance(prefixe, str) or not _RE_PREFIXE.match(prefixe):
            raise Erreur("devis.prefixe : 6 lettres au plus")
        reglages["devis"]["prefixe"] = prefixe.upper()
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
    if set(brut) - {"version", "type", "theme", "blocs"}:
        raise Erreur("modèle : champ inconnu")
    if brut.get("version", VERSION_MODELE) != VERSION_MODELE:
        raise Erreur("modèle : version non prise en charge")
    if brut.get("type", type_doc) != type_doc:
        raise Erreur("modèle : type différent")
    modele = {"version": VERSION_MODELE, "type": type_doc,
              "blocs": valider_blocs(brut.get("blocs"))}
    if "theme" in brut:
        modele["theme"] = valider_theme(brut["theme"], partiel=True)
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


def enregistrer_logo(chemin_source):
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
    reglages, _ = lire_reglages()
    reglages["societe"]["logo"] = nom
    ecrire_reglages(reglages)
    return {"logo": nom, "largeur": largeur, "hauteur": hauteur}


def lire_logo(reglages):
    """(octets, extension) du logo réglé, ou (None, None). Un logo abîmé ou
    absent retombe sur le placeholder, sans casser le document."""
    nom = (reglages.get("societe") or {}).get("logo") or ""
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


def lire_modele(type_doc, reglages):
    """Modèle effectif : blocs d'origine du registre, remplacés par le
    modèle stocké s'il existe et est valide. Abîmé : original + avertissement."""
    info = TYPES[type_doc]
    modele = {"version": VERSION_MODELE, "type": type_doc,
              "theme": dict(reglages["theme"]),
              "societe": reglages["societe"], "service": reglages["service"],
              "responsable": reglages["responsable"],
              "blocs": copy.deepcopy(info["blocs"])}
    chemin = os.path.join(dossier_documents(), "modeles", type_doc + ".json")
    avertissements = []
    if os.path.exists(chemin):
        try:
            with open(chemin, encoding="utf-8") as f:
                stocke = valider_modele(json.load(f), type_doc)
            modele["blocs"] = stocke["blocs"]
            if stocke.get("theme"):
                modele["theme"].update(stocke["theme"])
        except Exception:
            avertissements.append(
                f"Le modèle « {info['nom']} » est abîmé : le modèle "
                "d'origine est utilisé.")
    return modele, avertissements


# ── compteur de devis : jamais deux fois le même numéro ─────────────────────
def _chemin_compteur():
    return os.path.join(dossier_documents(), "modeles", "compteur-devis.json")


def _lire_compteur_brut():
    chemin = _chemin_compteur()
    if not os.path.exists(chemin):
        return {"version": VERSION_MODELE, "annees": {}, "versions": {}}
    try:
        with open(chemin, encoding="utf-8") as f:
            brut = json.load(f)
        annees = {}
        for annee, info in (brut.get("annees") or {}).items():
            pris = sorted({int(n) for n in info.get("pris", []) if int(n) >= 1})
            annees[str(int(annee))] = {
                "prochain": max(1, int(info.get("prochain", 1))), "pris": pris}
        versions = {str(k): max(1, int(v))
                    for k, v in (brut.get("versions") or {}).items()}
        return {"version": VERSION_MODELE, "annees": annees,
                "versions": versions}
    except Exception:
        raise Erreur("compteur de devis illisible : aucun numéro donné "
                     "pour ne pas risquer un doublon")


def _prochain_libre(info):
    n = info["prochain"]
    pris = set(info["pris"])
    while n in pris:
        n += 1
    return n


def prochain_numero_devis(annee, prefixe):
    """Prochain numéro (lecture seule, pour Paramètres)."""
    compteur = _lire_compteur_brut()
    info = compteur["annees"].get(str(annee), {"prochain": 1, "pris": []})
    return f"{prefixe}{annee}-{_prochain_libre(info):03d}"


def reserver_numero_devis(annee, prefixe):
    """Réserve et persiste le numéro AVANT de générer les fichiers, sous
    verrou : deux créations rapprochées ou un arrêt de l'appli ne donnent
    jamais deux fois le même numéro, et un numéro pris n'est jamais redonné
    (même si le devis est ensuite supprimé)."""
    assurer_dossiers()
    with _VerrouFichier(_chemin_compteur()):
        compteur = _lire_compteur_brut()
        info = compteur["annees"].setdefault(
            str(annee), {"prochain": 1, "pris": []})
        n = _prochain_libre(info)
        info["pris"] = sorted(set(info["pris"]) | {n})
        info["prochain"] = n + 1
        _ecrire_json_atomique(_chemin_compteur(), compteur)
    return f"{prefixe}{annee}-{n:03d}"


def reserver_version_devis(numero_base, version_connue):
    """Version suivante d'un devis, réservée sous verrou : modifier deux
    fois le même devis donne -V2 puis -V3, jamais deux -V2."""
    with _VerrouFichier(_chemin_compteur()):
        compteur = _lire_compteur_brut()
        version = max(compteur["versions"].get(numero_base, 1),
                      version_connue) + 1
        compteur["versions"][numero_base] = version
        _ecrire_json_atomique(_chemin_compteur(), compteur)
    return version


def regler_prochain_numero_devis(annee, numero):
    """Reprendre une numérotation existante. Un numéro déjà pris est refusé."""
    if isinstance(numero, bool) or not isinstance(numero, int) or numero < 1:
        raise Erreur("prochain numéro : nombre positif attendu")
    assurer_dossiers()
    with _VerrouFichier(_chemin_compteur()):
        compteur = _lire_compteur_brut()
        info = compteur["annees"].setdefault(
            str(annee), {"prochain": 1, "pris": []})
        if numero in info["pris"]:
            raise Erreur(f"numéro {numero} déjà pris pour {annee}")
        info["prochain"] = numero
        _ecrire_json_atomique(_chemin_compteur(), compteur)
    return numero


# ── identifiants stables client / appareil ──────────────────────────────────
def _cle_registre(texte):
    texte = unicodedata.normalize("NFKD", str(texte or ""))
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", texte.strip().lower())


def assigner_identifiants(donnees):
    """Un identifiant stable par client et par appareil, gardé dans les
    données (servira à l'historique par machine)."""
    chemin = os.path.join(dossier_documents(), "modeles",
                          "identifiants.json")
    assurer_dossiers()
    with _VerrouFichier(chemin):
        try:
            with open(chemin, encoding="utf-8") as f:
                registre = json.load(f)
            clients = registre.setdefault("clients", {})
            appareils = registre.setdefault("appareils", {})
        except Exception:
            _mettre_de_cote(chemin)
            clients, appareils = {}, {}
            registre = {"clients": clients, "appareils": appareils}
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
    if type_doc == "devis":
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
    if version > 1 and type_doc != "devis":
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


def _appareil_nom(a):
    if _texte(a.get("nom")):
        return _texte(a["nom"])
    return " ".join(x for x in (_texte(a.get("marque")),
                                _texte(a.get("modele"))) if x)


def _preparer_devis(d, ctx):
    vierge = ctx["vierge"]
    date_doc = None if vierge else analyser_date(d.get("date"), "date du devis")
    validite = d.get("validite_jours", 15)
    if isinstance(validite, bool) or not isinstance(validite, (int, float)) \
            or not 0 <= validite <= 3650:
        raise Erreur("validite_jours : entre 0 et 3650")
    calcule = None
    lignes = []
    if vierge:
        lignes = [{"designation": "", "quantite": "", "prix_unitaire": "",
                   "total_ht": ""} for _ in range(8)]
        conditions = [{"libelle": lib, "detail": ""} for lib in
                      ("Livraison", "Paiement", "Garantie")]
    else:
        calcule = calculer_devis(d["lignes"], d.get("tva_pct", 18))
        for ligne in calcule["lignes"]:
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
                           "quantite": ligne["quantite"],
                           "prix_unitaire": ligne["prix_unitaire"],
                           "total_ht": ligne["total_ht"]})
        conditions = [{"libelle": _texte(c.get("libelle")),
                       "detail": _texte(c.get("detail"))}
                      for c in d.get("conditions") or [] if isinstance(c, dict)]
    client = d.get("client") if isinstance(d.get("client"), dict) else {}
    valeurs = {
        "sous_titre": _texte(d.get("objet")),
        "client": _client_nom(d),
        "contact": _texte(client.get("contact") or d.get("contact")),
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
    date_doc = None if vierge else analyser_date(d.get("date"), "date")
    horaires = ""
    if not vierge and d.get("heure_debut") and d.get("heure_fin"):
        debut = analyser_heure(d["heure_debut"], "heure de début")
        fin = analyser_heure(d["heure_fin"], "heure de fin")
        horaires = (f"{heure_fr(debut)} à {heure_fr(fin)} "
                    f"({duree_fr(duree_minutes(debut, fin))})")
    elif not vierge and d.get("heure_debut"):
        horaires = heure_fr(analyser_heure(d["heure_debut"], "heure de début"))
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
        debut = analyser_date(d.get("semaine_debut") or d.get("date_debut"),
                              "début de semaine")
        fin = analyser_date(d["semaine_fin"], "fin de semaine") \
            if d.get("semaine_fin") else debut + datetime.timedelta(days=5)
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
    date_doc = None if vierge else analyser_date(d.get("date"), "date")
    date_valeur = date_fr(date_doc, jour_semaine=True)
    if not vierge and d.get("heure_debut"):
        debut = analyser_heure(d["heure_debut"], "heure de début")
        date_valeur += f", {heure_fr(debut)}"
        if d.get("heure_fin"):
            date_valeur += f" à {heure_fr(analyser_heure(d['heure_fin'], 'heure de fin'))}"
    prochaine = []
    if vierge:
        prochaine = [{"date": "", "heure": "", "lieu": ""}]
    elif isinstance(d.get("prochaine"), dict) and d["prochaine"]:
        p = d["prochaine"]
        prochaine = [{
            "date": date_fr(analyser_date(p["date"], "prochaine réunion"),
                            jour_semaine=True) if p.get("date") else "",
            "heure": heure_fr(analyser_heure(p["heure"], "heure"))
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
    date_doc = None if vierge else analyser_date(d.get("date"), "date")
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


_ACTIONS = (("action", "Action à faire", 52), ("responsable", "Responsable", 26),
            ("pour_le", "Pour le", 22))

TYPES = {
    "devis": {
        "nom": "Devis", "dossier": "devis", "preparer": _preparer_devis,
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


def resoudre_blocs(modele, prepare, ctx):
    """Structure commune : le HTML et le Word lisent exactement ceci."""
    reglages = ctx["reglages"]
    valeurs, listes = prepare["valeurs"], prepare["listes"]
    resolus = []
    for bloc in modele["blocs"]:
        if not bloc.get("visible", True):
            continue
        genre, options = bloc["genre"], bloc.get("options") or {}
        source = bloc.get("source")
        if options.get("cacher_si_vide") and not ctx["vierge"]:
            contenu = listes.get(source, valeurs.get(source)) if source else None
            if not contenu:
                continue
        resolu = {"id": bloc["id"], "genre": genre,
                  "largeur": bloc.get("largeur", "pleine"),
                  "alignement": bloc.get("alignement", "gauche"),
                  "titre": bloc.get("titre", "")}
        if genre == "entete":
            resolu["entete"] = True
        elif genre == "titre":
            resolu["sous_titre"] = valeurs.get("sous_titre", "")
        elif genre == "pied":
            resolu["pied"] = ligne_pied(reglages)
        elif genre == "informations":
            champs = bloc.get("champs") or []
            if not ctx["vierge"]:
                champs = [c for c in champs
                          if _texte(valeurs.get(c.get("cle")))]
            lignes = []
            for i in range(0, len(champs), 2):
                paire = champs[i:i + 2]
                cellules = []
                for champ in paire:
                    cellules.append(_cellule(champ["libelle"], fond="libelle"))
                    cellules.append(_cellule(
                        _texte(valeurs.get(champ.get("cle"))),
                        span=3 if len(paire) == 1 and len(champs) > 1 else 1))
                lignes.append({"cellules": cellules})
            resolu["table"] = {"colonnes": [17, 33, 17, 33], "lignes": lignes}
        elif genre in ("texte", "encadre"):
            contenu = _texte(valeurs.get(source))
            resolu["table"] = {"colonnes": [100], "lignes": [
                {"cellules": [_cellule(bloc.get("titre", ""), fond="bandeau")],
                 "entete": True},
                {"cellules": [_cellule(
                    contenu, fond="encadre" if genre == "encadre" else None)],
                 "hauteur_mm": 10 if not contenu else None},
            ]}
        elif genre in ("liste", "cases"):
            elements = listes.get(source) or []
            if genre == "liste":
                colonnes, entetes = [7, 93], ["N°", bloc.get("titre", "")]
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
            resolu["table"] = {
                "colonnes": [c.get("largeur", 10) for c in champs],
                "lignes": lignes}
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
            resolu["table"] = {
                "colonnes": colonnes,
                "lignes": [{"cellules": cellules, "hauteur_mm": 29,
                            "sans_coupure": True}],
                "signatures": True}
        resolus.append(resolu)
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


def _table_html(bloc):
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
            attributs = f' class="{" ".join(classes)}"' if classes else ""
            if cellule["span"] > 1:
                attributs += f' colspan="{cellule["span"]}"'
            contenu = _segments_html(cellule)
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
    return (f'<table class="bloc-table"><colgroup>{cols}</colgroup>{thead}'
            f"<tbody>{''.join(corps)}</tbody></table>")


def generer_html(modele, prepare, ctx, inclure_pied=True):
    """HTML A4 complet, sans script ni réseau (CSP fermée, logo en data:).
    Sert à l'aperçu (cadre isolé) et au PDF."""
    theme = modele["theme"]
    reglages = ctx["reglages"]
    societe, service = reglages["societe"], reglages["service"]
    logo_octets, logo_ext = lire_logo(reglages)
    if logo_octets:
        mime = "image/png" if logo_ext == "png" else "image/jpeg"
        logo_html = (f'<img class="logo" alt="Logo" src="data:{mime};base64,'
                     + base64.b64encode(logo_octets).decode() + '">')
    else:
        logo_html = '<div class="logo-vide">VOTRE LOGO</div>'
    marges = theme["marges"]
    taille = theme["taille"]
    css = f"""
@page {{ size: A4; margin: {marges}mm; }}
* {{ box-sizing: border-box; }}
body {{ font-family: "{theme['police']}", Arial, sans-serif;
  font-size: {taille}pt; line-height: 1.35; color: {theme['couleur_texte']};
  margin: 0; }}
.rangee {{ display: flex; gap: 4mm; align-items: flex-start; }}
.bloc {{ margin-bottom: 4mm; }}
.bloc.demi {{ width: calc(50% - 2mm); flex: none; }}
.bloc.demi.droite-seul {{ margin-left: auto; }}
.entete {{ display: flex; justify-content: space-between; align-items: flex-start; }}
.logo {{ max-width: 52mm; max-height: 19mm; object-fit: contain; }}
.logo-vide {{ width: 42mm; height: 18mm; background: {theme['fond_encadre']};
  color: #66757d; display: flex; align-items: center; justify-content: center;
  letter-spacing: 1px; font-size: 10pt; }}
.entete-droite {{ text-align: right; }}
.entete-societe {{ font-weight: 700; font-size: 13pt; }}
.entete-service {{ font-weight: 700; font-size: 12pt;
  color: {theme['couleur_principale']}; }}
.entete-ligne {{ color: #66757d; font-size: 9.5pt; }}
h1.titre-doc {{ font-size: 26pt; line-height: 1.1; margin: 2mm 0 0;
  color: {theme['couleur_principale']}; font-weight: 700; }}
.sous-titre {{ color: #66757d; font-size: 12pt; margin-top: 0.5mm; }}
table.bloc-table {{ width: calc(100% - 1px); border-collapse: collapse;
  table-layout: fixed; }}
.bloc-table th, .bloc-table td {{ border: 0.6pt solid {theme['couleur_vive']};
  padding: 1.5mm 2mm; text-align: left; vertical-align: top;
  overflow-wrap: anywhere; }}
.bloc-table thead {{ display: table-header-group; }}
.bloc-table tr {{ break-inside: avoid; }}
.bloc-table tr.sans-coupure {{ break-inside: avoid; page-break-inside: avoid; }}
.fond-bandeau {{ background: {theme['couleur_principale']}; color: #ffffff;
  font-weight: 700; }}
.fond-libelle {{ background: {theme['fond_encadre']};
  color: {theme['couleur_principale']}; font-weight: 700; }}
.fond-encadre {{ background: {theme['fond_encadre']}; }}
.bloc-table td.sans-bordure {{ border: none; padding: 0; }}
.al-centre {{ text-align: center !important; }}
.al-droite {{ text-align: right !important; }}
.gris {{ color: #66757d; }}
.etat {{ font-weight: 700; }}
.case {{ color: {theme['couleur_principale']}; font-size: 12pt; }}
.signature-titre {{ color: {theme['couleur_principale']}; font-weight: 700; }}
.pied {{ border-top: 0.6pt solid {theme['couleur_vive']}; padding-top: 2mm;
  display: flex; justify-content: space-between; color: #66757d;
  font-size: 8.5pt; }}
"""
    morceaux = []
    for rangee in grouper_rangees(resoudre_blocs(modele, prepare, ctx)):
        rendus = []
        for bloc in rangee:
            classes = "bloc" + (" demi" if bloc["largeur"] == "demi" else "")
            if bloc["largeur"] == "demi" and len(rangee) == 1 \
                    and bloc["alignement"] == "droite":
                classes += " droite-seul"
            if bloc["genre"] == "entete":
                droite = [f'<div class="entete-societe">'
                          f'{html.escape(societe["nom"])}</div>']
                if service["nom"]:
                    droite.append(f'<div class="entete-service">'
                                  f'{html.escape(service["nom"])}</div>')
                for ligne in lignes_entete(reglages):
                    droite.append(f'<div class="entete-ligne">'
                                  f'{html.escape(ligne)}</div>')
                contenu = (f'<div class="entete">{logo_html}'
                           f'<div class="entete-droite">{"".join(droite)}'
                           f"</div></div>")
            elif bloc["genre"] == "titre":
                contenu = f'<h1 class="titre-doc">{html.escape(bloc["titre"])}</h1>'
                if bloc.get("sous_titre"):
                    contenu += (f'<div class="sous-titre">'
                                f'{html.escape(bloc["sous_titre"])}</div>')
            elif bloc["genre"] == "pied":
                if not inclure_pied:
                    continue
                contenu = (f'<div class="pied"><span>'
                           f'{html.escape(bloc["pied"])}</span>'
                           f"<span>Page 1 / 1</span></div>")
            else:
                contenu = _table_html(bloc)
            rendus.append(f'<div class="{classes}" '
                          f'data-bloc="{html.escape(bloc["id"], quote=True)}">'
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
    def __init__(self, modele, reglages):
        self.theme = modele["theme"]
        self.reglages = reglages
        self.marges_twips = int(self.theme["marges"] * 56.7)
        self.largeur_contenu = 11906 - 2 * self.marges_twips
        self.logo_octets, self.logo_ext = lire_logo(reglages)
        self.numerotations = 0
        self.corps = []

    def _run(self, texte, gras=False, couleur=None, taille=None, italique=False):
        police = _x(self.theme["police"])
        sz = int((taille or self.theme["taille"]) * 2)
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
                    numerotation=None, garder_suivant=False):
        props = []
        if style:
            props.append(f'<w:pStyle w:val="{style}"/>')
        if numerotation:
            props.append(
                f"<w:numPr><w:ilvl w:val=\"0\"/>"
                f'<w:numId w:val="{numerotation}"/></w:numPr>')
        if garder_suivant:
            props.append("<w:keepNext/>")
        props.append(f'<w:spacing w:before="{avant}" w:after="{apres}" '
                     f'w:line="276" w:lineRule="auto"/>')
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
                runs.append(self._run(texte, gras=True))
            elif style == "gris":
                runs.append(self._run(texte, couleur="#66757d"))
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
                    couleur = "#ffffff"
                elif cellule["fond"] == "libelle":
                    couleur = self.theme["couleur_principale"]
                runs.append(self._run(texte, gras=gras, couleur=couleur))
        return runs

    def _table(self, bloc, largeur_dxa):
        table = bloc["table"]
        total = sum(table["colonnes"]) or 100
        largeurs = [max(200, int(largeur_dxa * c / total))
                    for c in table["colonnes"]]
        bordure = (f'<w:tblBorders>'
                   + "".join(
                       f'<w:{cote} w:val="single" w:sz="4" w:space="0" '
                       f'w:color="{_hex(self.theme["couleur_vive"])}"/>'
                       for cote in ("top", "left", "bottom", "right",
                                    "insideH", "insideV"))
                   + "</w:tblBorders>")
        align_table = {"droite": "right", "centre": "center"}.get(
            bloc["alignement"], "left")
        props = (f'<w:tblPr><w:tblW w:w="{largeur_dxa}" w:type="dxa"/>'
                 f'<w:jc w:val="{align_table}"/>'
                 f'{bordure}<w:tblLayout w:type="fixed"/>'
                 f'<w:tblCellMar><w:top w:w="60" w:type="dxa"/>'
                 f'<w:left w:w="110" w:type="dxa"/>'
                 f'<w:bottom w:w="60" w:type="dxa"/>'
                 f'<w:right w:w="110" w:type="dxa"/></w:tblCellMar></w:tblPr>')
        grille = ("<w:tblGrid>" + "".join(
            f'<w:gridCol w:w="{w}"/>' for w in largeurs) + "</w:tblGrid>")
        numerotation = None
        if bloc["genre"] == "liste":
            self.numerotations += 1
            numerotation = self.numerotations
        lignes = []
        for ligne in table["lignes"]:
            row_props = ["<w:cantSplit/>"]
            if ligne.get("entete"):
                row_props.append("<w:tblHeader/>")
            if ligne.get("hauteur_mm"):
                row_props.append(
                    f'<w:trHeight w:val="{int(ligne["hauteur_mm"] * 56.7)}" '
                    f'w:hRule="atLeast"/>')
            cellules = []
            for j, cellule in enumerate(ligne["cellules"]):
                span = cellule["span"]
                largeur_cellule = sum(largeurs[j:j + span])
                cell_props = [f'<w:tcW w:w="{largeur_cellule}" w:type="dxa"/>']
                if span > 1:
                    cell_props.append(f'<w:gridSpan w:val="{span}"/>')
                if cellule["fond"] == "bandeau":
                    cell_props.append(
                        f'<w:shd w:val="clear" w:fill="'
                        f'{_hex(self.theme["couleur_principale"])}"/>')
                elif cellule["fond"] in ("libelle", "encadre"):
                    cell_props.append(
                        f'<w:shd w:val="clear" w:fill="'
                        f'{_hex(self.theme["fond_encadre"])}"/>')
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
                    paragraphe = self._paragraphe(
                        self._runs_cellule(cellule), align=align)
                cellules.append(
                    f"<w:tc><w:tcPr>{''.join(cell_props)}</w:tcPr>"
                    f"{paragraphe}</w:tc>")
            lignes.append(f"<w:tr><w:trPr>{''.join(row_props)}</w:trPr>"
                          f"{''.join(cellules)}</w:tr>")
        return f"<w:tbl>{props}{grille}{''.join(lignes)}</w:tbl>"

    def _entete(self):
        societe, service = self.reglages["societe"], self.reglages["service"]
        if self.logo_octets:
            _, larg_px, haut_px = analyser_logo(self.logo_octets)
            ratio = larg_px / haut_px
            larg_mm = min(52.0, 19.0 * ratio)
            haut_mm = larg_mm / ratio
            cx, cy = int(larg_mm * 36000), int(haut_mm * 36000)
            gauche = (
                '<w:p><w:r><w:drawing>'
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
        else:
            gauche = self._paragraphe(
                [self._run("VOTRE LOGO", couleur="#66757d")], align="center",
                avant=260, apres=260)
        droite = [self._paragraphe(
            [self._run(societe["nom"], gras=True, taille=13)], align="right")]
        if service["nom"]:
            droite.append(self._paragraphe(
                [self._run(service["nom"], gras=True, taille=12,
                           couleur=self.theme["couleur_principale"])],
                align="right"))
        for ligne in lignes_entete(self.reglages):
            droite.append(self._paragraphe(
                [self._run(ligne, couleur="#66757d", taille=9.5)],
                align="right"))
        demi = int((52 if self.logo_octets else 42) * 56.7)
        reste = self.largeur_contenu - demi
        fond = (f'<w:shd w:val="clear" '
                f'w:fill="{_hex(self.theme["fond_encadre"])}"/>'
                if not self.logo_octets else "")
        return (
            '<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/>'
            '<w:tblBorders>'
            + "".join(f'<w:{c} w:val="nil" w:sz="0" w:space="0" '
                      f'w:color="auto"/>' for c in
                      ("top", "left", "bottom", "right", "insideH",
                       "insideV"))
            + f'</w:tblBorders><w:tblLayout w:type="fixed"/>'
              '<w:tblCellMar><w:left w:w="0" w:type="dxa"/>'
              '<w:right w:w="0" w:type="dxa"/></w:tblCellMar>'
              '</w:tblPr><w:tblGrid>'
              f'<w:gridCol w:w="{demi}"/><w:gridCol w:w="{reste}"/></w:tblGrid>'
              f'<w:tr><w:tc><w:tcPr><w:tcW w:w="{demi}" w:type="dxa"/>{fond}'
              f'<w:vAlign w:val="center"/></w:tcPr>{gauche}</w:tc>'
              f'<w:tc><w:tcPr><w:tcW w:w="{reste}" w:type="dxa"/>'
              f'<w:vAlign w:val="top"/></w:tcPr>{"".join(droite)}</w:tc>'
              f'</w:tr></w:tbl>')

    def _bloc(self, bloc, largeur_dxa):
        if bloc["genre"] == "entete":
            return self._entete()
        if bloc["genre"] == "titre":
            morceaux = [self._paragraphe(
                [self._run(bloc["titre"], gras=True, taille=26,
                           couleur=self.theme["couleur_principale"])],
                style="Heading1", avant=140, garder_suivant=True)]
            if bloc.get("sous_titre"):
                morceaux.append(self._paragraphe(
                    [self._run(bloc["sous_titre"], couleur="#66757d",
                               taille=12)], apres=160, garder_suivant=True))
            return "".join(morceaux)
        if bloc["genre"] == "pied":
            return ""           # pied de page Word (footer), avec numéros
        return self._table(bloc, largeur_dxa)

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
                    '<w:tbl><w:tblPr>'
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
                    [self._run("", taille=4)], apres=60))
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
        sz = int(self.theme["taille"] * 2)
        section = (
            f'<w:sectPr><w:footerReference w:type="default" r:id="rIdFooter"/>'
            f'<w:pgSz w:w="11906" w:h="16838"/>'
            f'<w:pgMar w:top="{self.marges_twips}" '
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
        rels_doc = [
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
        content_types = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/'
            'content-types">'
            + "".join(f'<Default Extension="{e}" ContentType="{t}"/>'
                      for e, t in types_contenu)
            + '<Override PartName="/word/document.xml" ContentType="'
              'application/vnd.openxmlformats-officedocument.'
              'wordprocessingml.document.main+xml"/>'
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
            z.writestr("word/styles.xml", styles)
            z.writestr("word/numbering.xml", numbering)
            z.writestr("word/footer1.xml", self._pied_xml())
            z.writestr("word/_rels/document.xml.rels", rels_xml)
            z.writestr("docProps/core.xml", core)
            if self.logo_octets:
                z.writestr(f"word/media/logo.{self.logo_ext}",
                           self.logo_octets)
        return tampon.getvalue()


def generer_docx(modele, prepare, ctx):
    resolus = resoudre_blocs(modele, prepare, ctx)
    return _Docx(modele, ctx["reglages"]).construire(
        resolus, ctx.get("titre_doc") or "Document")


# ── PDF : Chromium de Playwright via src/pdf.py (mêmes protections) ─────────
def generer_pdf_document(page_html, sortie, marges_mm, pied):
    script = os.path.join(RACINE, "pdf.py")
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    kwargs = {}
    if os.name == "nt":
        kwargs["creationflags"] = CREATE_NO_WINDOW
    try:
        res = subprocess.run(
            [sys.executable, script, "--html", "--marge", str(marges_mm),
             f"--pied={pied}", sortie],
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
    manquants = []
    for champ in TYPES[type_doc]["champs"]:
        if not champ.get("obligatoire"):
            continue
        valeur = _valeur_chemin(donnees, champ["cle"])
        if valeur is None or (isinstance(valeur, str) and not valeur.strip()) \
                or (isinstance(valeur, list) and not valeur):
            manquants.append(champ["libelle"])
    if type_doc == "devis" and isinstance(donnees.get("lignes"), list):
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
                   dossier_sortie=None, avec_json=True):
    if type_doc not in TYPES:
        raise Erreur(f"type inconnu : {type_doc} "
                     f"({', '.join(TYPES)})")
    assurer_dossiers()
    reglages, avertissements = lire_reglages()
    modele, avert_modele = lire_modele(type_doc, reglages)
    avertissements += avert_modele
    info = TYPES[type_doc]
    version_doc, numero_base = 1, None
    notes = []
    if vierge:
        donnees = {}
    elif exemple:
        donnees = copy.deepcopy(info["exemple"])
    else:
        donnees = copy.deepcopy(donnees or {})
        base_ref = donnees.pop("_base", None) or donnees.pop("base", None)
        if base_ref:
            stocke = _charger_base(base_ref, type_doc)
            ancien, nouveau = stocke["donnees"], donnees
            if _client_nom(nouveau) and _cle_registre(_client_nom(nouveau)) \
                    != _cle_registre(_client_nom(ancien)):
                # Autre client : rien de l'ancien (identifiant, contact,
                # adresse) ne doit rester sur le document.
                ancien = {k: v for k, v in ancien.items()
                          if k not in ("client", "contact", "adresse")}
            donnees = _fusionner(ancien, nouveau)
            version_doc = int(stocke.get("version_doc") or 1) + 1
            numero_base = stocke.get("numero_base") or stocke.get("numero")
            if numero_base:
                numero_base = re.sub(r"-V\d+$", "", str(numero_base))
        for cle in list(donnees):
            if cle in _CLES_INTERDITES:
                donnees.pop(cle)
                notes.append("Signature/cachet non remplis par SAM.")
            elif cle in _CLES_TOTAUX_IA:
                donnees.pop(cle)
                notes.append("Total fourni ignoré : recalculé par le code.")
        valider_donnees(type_doc, donnees)
        assigner_identifiants(donnees)
        if reglages["societe"]["nom"] == SOCIETE_DEFAUT["nom"]:
            avertissements.append(
                "La société n'est pas renseignée (Paramètres > Documents).")
    ctx = {"reglages": reglages, "vierge": vierge, "exemple": exemple,
           "numero": None, "titre_doc": info["nom"]}
    prepare = info["preparer"](donnees, ctx)
    numero = None
    if type_doc == "devis" and not vierge:
        if exemple:
            numero = f"{reglages['devis']['prefixe']}2027-001"
        elif numero_base:
            version_doc = reserver_version_devis(numero_base, version_doc - 1)
            numero = f"{numero_base}-V{version_doc}"
        else:
            numero = reserver_numero_devis(
                prepare["date_doc"].year, reglages["devis"]["prefixe"])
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
    extensions = [".docx", ".pdf"] + ([".json"] if avec_json else [])
    base_nom = _nom_libre(dossier, base_nom, extensions)
    chemin_word = os.path.join(dossier, base_nom + ".docx")
    chemin_pdf = os.path.join(dossier, base_nom + ".pdf")
    chemin_json = os.path.join(dossier, base_nom + ".json") if avec_json \
        else None
    _ecrire_atomique(chemin_word, generer_docx(modele, prepare, ctx))
    if chemin_json:
        _ecrire_json_atomique(chemin_json, {
            "version": VERSION_MODELE, "type": type_doc,
            "numero": numero, "numero_base": numero_base or numero,
            "version_doc": version_doc,
            "cree_le": datetime.datetime.now().isoformat(timespec="seconds"),
            "exemple": exemple, "vierge": vierge,
            "donnees": donnees, "calcule": prepare.get("calcule"),
            "reglages": {k: reglages[k] for k in
                         ("theme", "societe", "service", "responsable")},
            "avertissements": avertissements,
        })
    pdf_erreur = None
    try:
        page_html = generer_html(modele, prepare, ctx, inclure_pied=False)
        fd, tmp_pdf = tempfile.mkstemp(prefix=".marexgen-doc-",
                                       suffix=".pdf", dir=dossier)
        os.close(fd)
        try:
            generer_pdf_document(page_html, tmp_pdf,
                                 modele["theme"]["marges"],
                                 ligne_pied(reglages))
            os.replace(tmp_pdf, chemin_pdf)
        finally:
            if os.path.exists(tmp_pdf):
                os.unlink(tmp_pdf)
    except Erreur as e:
        pdf_erreur = str(e)
        chemin_pdf = None
    titre = info["nom"] + (f" {numero}" if numero else "")
    if prepare.get("client_nom"):
        titre += f" — {prepare['client_nom']}"
    carte = {"type": "document", "titre": titre,
             "pdf": chemin_pdf or "", "word": chemin_word,
             "dossier": dossier}
    resultat = {
        "type": type_doc, "titre": titre, "numero": numero,
        "version_doc": version_doc,
        "chemin_word": chemin_word, "chemin_pdf": chemin_pdf,
        "chemin_json": chemin_json, "dossier": dossier,
        "carte": ":::carte " + json.dumps(carte, ensure_ascii=False) + " :::",
        "avertissements": avertissements, "notes": notes,
    }
    if prepare.get("calcule"):
        resultat["calcule"] = {k: v for k, v in prepare["calcule"].items()
                               if k != "lignes"}
    if pdf_erreur:
        resultat["note"] = pdf_erreur + " Le Word est créé."
    return resultat


def apercu_html(type_doc):
    """Aperçu HTML avec les données d'exemple (jamais un vrai document)."""
    if type_doc not in TYPES:
        raise Erreur(f"type inconnu : {type_doc}")
    assurer_dossiers()
    reglages, _ = lire_reglages()
    modele, _ = lire_modele(type_doc, reglages)
    ctx = {"reglages": reglages, "vierge": False, "exemple": True,
           "numero": f"{reglages['devis']['prefixe']}2027-001"
           if type_doc == "devis" else None,
           "titre_doc": TYPES[type_doc]["nom"]}
    prepare = TYPES[type_doc]["preparer"](
        copy.deepcopy(TYPES[type_doc]["exemple"]), ctx)
    return generer_html(modele, prepare, ctx, inclure_pied=True)


# ── export / import de thème (validation complète avant toute écriture) ─────
def exporter_theme():
    reglages, avertissements = lire_reglages()
    modeles = {}
    for type_doc in TYPES:
        chemin = os.path.join(dossier_documents(), "modeles",
                              type_doc + ".json")
        if os.path.exists(chemin):
            try:
                with open(chemin, encoding="utf-8") as f:
                    modeles[type_doc] = valider_modele(json.load(f), type_doc)
            except Exception:
                avertissements.append(
                    f"Modèle « {TYPES[type_doc]['nom']} » abîmé : non exporté.")
    logo_octets, _ = lire_logo(reglages)
    return {"version": VERSION_MODELE, "reglages": reglages,
            "modeles": modeles,
            "logo_base64": base64.b64encode(logo_octets).decode()
            if logo_octets else "",
            "avertissements": avertissements}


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
            "version", "reglages", "modeles", "logo_base64",
            "avertissements"}:
        raise Erreur("thème : structure inconnue")
    if brut.get("version", VERSION_MODELE) != VERSION_MODELE:
        raise Erreur("thème : version non prise en charge")
    # Tout est validé champ par champ AVANT d'écrire quoi que ce soit.
    reglages = valider_reglages(brut.get("reglages") or {},
                                html_interdit=True)
    modeles = {}
    for type_doc, modele_brut in (brut.get("modeles") or {}).items():
        if type_doc not in TYPES:
            raise Erreur(f"thème : type inconnu « {type_doc} »")
        modeles[type_doc] = valider_modele(modele_brut, type_doc)
    logo_octets = None
    if brut.get("logo_base64"):
        if not isinstance(brut["logo_base64"], str):
            raise Erreur("logo_base64 : texte attendu")
        try:
            logo_octets = base64.b64decode(brut["logo_base64"],
                                           validate=True)
        except Exception:
            raise Erreur("logo_base64 illisible")
        ext, _, _ = analyser_logo(logo_octets)
        nom_logo = "logo-" + hashlib.sha256(logo_octets).hexdigest()[:16] \
            + "." + ext
        reglages["societe"]["logo"] = nom_logo
    assurer_dossiers()
    if logo_octets:
        cible = os.path.join(dossier_documents(), "logos",
                             reglages["societe"]["logo"])
        if not os.path.exists(cible):
            _ecrire_atomique(cible, logo_octets)
    for type_doc, modele in modeles.items():
        _ecrire_json_atomique(
            os.path.join(dossier_documents(), "modeles", type_doc + ".json"),
            modele)
    ecrire_reglages(reglages)
    return {"importe": True, "modeles": sorted(modeles)}


def reglages_lire():
    assurer_dossiers()
    reglages, avertissements = lire_reglages()
    for type_doc in TYPES:
        _, avert = lire_modele(type_doc, reglages)
        avertissements += avert
    annee = datetime.date.today().year
    return {"reglages": reglages, "annee": annee,
            "prochain_numero": prochain_numero_devis(
                annee, reglages["devis"]["prefixe"]),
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
def _lire_stdin_json():
    brut = sys.stdin.buffer.read(2 * 1024 * 1024 + 1)
    if len(brut) > 2 * 1024 * 1024:
        raise Erreur("données trop grandes (2 Mo au plus)")
    try:
        return json.loads(brut.decode("utf-8"))
    except Exception:
        raise Erreur("données JSON illisibles sur l'entrée standard")


def main(argv=None):
    parseur = argparse.ArgumentParser(prog="documents.py")
    sous = parseur.add_subparsers(dest="commande", required=True)
    sous.add_parser("types")
    for nom in ("champs", "creer", "vierge", "exemple", "apercu"):
        p = sous.add_parser(nom)
        p.add_argument("type")
        if nom == "exemple":
            p.add_argument("--dossier", default=None)
    sous.add_parser("reglages-lire")
    sous.add_parser("reglages-ecrire")
    sous.add_parser("exporter-theme")
    for nom in ("logo", "importer-theme"):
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
            sortie = {**importer_theme(args.chemin), **reglages_lire()}
        elif args.commande == "exporter-theme":
            sortie = exporter_theme()
        print(json.dumps(sortie, ensure_ascii=False))
        return 0
    except Erreur as e:
        erreur = {"erreur": str(e)}
        if e.manquants:
            erreur["manquants"] = e.manquants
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
