# Lot 19-48 (découpage de documents.py) : modèles nommés de l'éditeur, candidat,
# brouillon, adaptation du titre. Code déplacé sans changement depuis documents.py ;
# ne pas importer documents ici (chargement en double).

import copy
import datetime
import json
import os
import re
from documents_base import (
    Erreur, GENRES_BLOCS, LOGO_TAILLE_MM, MODELES_PAR_TYPE_MAX, POLICES,
    POSITIONS_LOGO, VERSION_MODELE, _VerrouFichier, _ecrire_json_atomique,
    _mettre_de_cote, assurer_dossiers, dossier_documents)
from documents_themes import (
    _copier_logo, _reserve_appli, _texte_sans_html_ni_chemin,
    ecrire_reglages, lire_reglages, valider_blocs, valider_logo_reglage,
    valider_modele, valider_reglages, valider_theme)
from documents_preparation import _texte
from documents_contrats import TYPES_EQUIPEMENTS, _RE_RENVOI, _types_contrat
from documents_types import TYPES, _bloc, _blocs_articles
from documents_rendu import generer_html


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
