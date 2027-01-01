# Lot 19-48 (découpage de documents.py) : compteurs de numéros et préparation des
# valeurs (dont la fiche technique). Code déplacé sans changement depuis documents.py
# ; ne pas importer documents ici (chargement en double).

import datetime
import hashlib
import json
import os
import re
import struct
from documents_base import (
    Erreur, JOURS_FR, PHOTOS_MAX, TAILLE_PHOTO_MAX, VERSION_MODELE,
    _VerrouFichier, _cle_registre, _ecrire_atomique, _ecrire_json_atomique,
    analyser_date, analyser_heure, assurer_dossiers, calculer_devis,
    date_fr, dossier_documents, dossier_donnees, duree_fr, duree_minutes,
    formater_nombre, heure_fr)
from documents_themes import dossier_signature_cachet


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
