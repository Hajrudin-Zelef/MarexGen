# Lot 19-48 (découpage de documents.py) : thème et modèles : validation, logo,
# signature et cachet, réglages. Code déplacé sans changement depuis documents.py ; ne
# pas importer documents ici (chargement en double).

import base64
import binascii
import hashlib
import hmac
import json
import os
import re
import struct
import time
import zlib
from documents_base import (
    DIMENSION_LOGO_MAX, DIMENSION_SIGNATURE_MAX, Erreur, FORMATS_COLONNE,
    GENRES_BLOCS, LARGEUR_SIGNATURE_DEFAUT, LARGEUR_SIGNATURE_MM,
    LOGO_DEFAUT, LOGO_TAILLE_MM, PIXELS_SIGNATURE_MAX, POLICES,
    POSITIONS_LOGO, RESPONSABLE_DEFAUT, SERVICE_DEFAUT, SOCIETE_DEFAUT,
    TAILLE_LOGO_MAX, TAILLE_SIGNATURE_MAX, THEME_DEFAUT, VERSION_MODELE,
    _PREFIXES_DEFAUT, _ecrire_atomique, _ecrire_json_atomique,
    _mettre_de_cote, assurer_dossiers, dossier_documents)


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




def ecrire_reglages(reglages):
    assurer_dossiers()
    propres = valider_reglages(reglages)
    if lire_reglages()[1]:
        _mettre_de_cote(chemin_reglages())
    _ecrire_json_atomique(chemin_reglages(), propres)
