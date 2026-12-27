# Lot 18-5 B : suivi vivant des contrats.
#
# Le contrat validé ou signé reste figé dans son JSON. Tout ce qui vit
# (visite faite ou reportée, échéance payée, renouvellement,
# résiliation, devis de dépassement) est gardé à part, dans
# data/documents/suivi-contrats.json, relié par les identifiants
# stables du contrat, de ses visites et de ses échéances.
# Les dates d'agenda sont calculées ici (et pareil côté Go,
# win/rappels_contrats.go, test commun) : jamais recopiées.

import copy
import datetime
import hashlib
import json
import os
import re

import documents as doc

DOSSIERS = {
    "contrat_maintenance": "contrats-maintenance",
    "contrat_location": "contrats-location",
    "planning": "plannings",
    "releve": "releves",
    "intervention": "interventions",
}
ETATS = {
    "brouillon": "Brouillon", "valide": "Validé", "signe": "Signé",
    "termine": "Terminé", "resilie": "Résilié",
    "question": "Renouvelé ou terminé ?",
}
_cache = {}


def _dossier(dossier=None):
    return os.path.abspath(dossier or doc.dossier_donnees())


def chemin_suivi(dossier=None):
    return os.path.join(_dossier(dossier), "documents",
                        "suivi-contrats.json")


def _date(valeur):
    try:
        return datetime.date.fromisoformat(str(valeur or "")[:10])
    except ValueError:
        return None


def _texte(valeur):
    return doc._texte(valeur)


def _entier(valeur, defaut=None):
    if valeur in (None, "") or isinstance(valeur, bool):
        return defaut
    try:
        return int(float(str(valeur).replace(" ", "").replace(",", ".")))
    except ValueError:
        return defaut


def _id_stable(*morceaux):
    brut = "|".join(str(m) for m in morceaux)
    return hashlib.sha1(brut.encode("utf-8")).hexdigest()[:16]


def _num(numero):
    """Numéro sans sa version : CMT2027-001-V2 reste le contrat
    CMT2027-001, pour ses avenants, plannings, relevés et fiches."""
    return re.sub(r"-V\d+$", "", _texte(numero))


# ── magasin vivant ──────────────────────────────────────────────────────────

def lire_suivi(dossier=None):
    """(magasin, avertissements, illisible). Illisible : rien n'est
    effacé ni mis de côté, l'agenda continue sans le suivi, et les
    écritures sont refusées pour ne rien écraser."""
    chemin = chemin_suivi(dossier)
    if not os.path.exists(chemin):
        return {"version": 1, "contrats": {}}, [], False
    try:
        with open(chemin, encoding="utf-8") as f:
            brut = json.load(f)
        if not isinstance(brut, dict) \
                or not isinstance(brut.get("contrats", {}), dict):
            raise ValueError("structure")
        brut.setdefault("version", 1)
        brut.setdefault("contrats", {})
        return brut, [], False
    except (OSError, ValueError):
        return {"version": 1, "contrats": {}}, [
            "Le suivi des contrats est illisible : il n'a pas été "
            "touché. Les contrats et l'agenda marchent sans lui."], True


def _ecrire_suivi(magasin, dossier=None):
    chemin = chemin_suivi(dossier)
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    doc._ecrire_json_atomique(chemin, magasin)
    _cache.clear()


def _modifier_suivi(dossier, fonction):
    # Lire, changer et écrire sous le même verrou : deux clics proches
    # ne s'effacent pas l'un l'autre.
    with doc._VerrouFichier(chemin_suivi(dossier)):
        magasin, avertissements, illisible = lire_suivi(dossier)
        if illisible:
            raise doc.Erreur(avertissements[0])
        resultat = fonction(magasin)
        _ecrire_suivi(magasin, dossier)
    return resultat


# ── lecture des documents (cache par taille/date : 100 contrats sans
# relire tous les JSON à chaque minute) ────────────────────────────────────

def _fichiers(dossier):
    sortie = []
    for type_doc, nom_dossier in DOSSIERS.items():
        racine = os.path.join(dossier, "documents", nom_dossier)
        for annee in sorted(os.listdir(racine)) \
                if os.path.isdir(racine) else []:
            dossier_annee = os.path.join(racine, annee)
            if not os.path.isdir(dossier_annee):
                continue
            for nom in sorted(os.listdir(dossier_annee)):
                if not nom.endswith(".json") or nom.startswith(
                        ("Exemple_", "Vierge_")):
                    continue
                chemin = os.path.join(dossier_annee, nom)
                try:
                    info = os.stat(chemin)
                except OSError:
                    continue
                sortie.append((type_doc, chemin, info.st_size,
                               info.st_mtime_ns))
    return sortie


def _documents(dossier):
    fichiers = _fichiers(dossier)
    cle = tuple(fichiers)
    if _cache.get("cle") == cle and _cache.get("dossier") == dossier:
        return copy.deepcopy(_cache["documents"])
    documents, remplaces = [], set()
    for type_doc, chemin, _taille, _date_modif in fichiers:
        try:
            with open(chemin, encoding="utf-8") as f:
                stocke = json.load(f)
        except (OSError, ValueError):
            continue            # illisible : ignoré, jamais effacé
        if not isinstance(stocke, dict) or stocke.get("exemple") \
                or stocke.get("vierge") or stocke.get("type") != type_doc:
            continue
        if stocke.get("remplace"):
            remplaces.add(str(stocke["remplace"]))
        donnees = doc.normaliser_donnees(
            copy.deepcopy(stocke.get("donnees") or {}))
        documents.append({
            "type": type_doc, "chemin_json": chemin,
            "numero": _texte(stocke.get("numero")),
            "numero_base": _num(stocke.get("numero_base")
                                or stocke.get("numero")),
            "version_doc": _entier(stocke.get("version_doc"), 1) or 1,
            "cree_le": _texte(stocke.get("cree_le")),
            "agenda": stocke.get("agenda")
            if isinstance(stocke.get("agenda"), dict) else {},
            "calcule": stocke.get("calcule")
            if isinstance(stocke.get("calcule"), dict) else {},
            "donnees": donnees,
        })
    base = os.path.join(dossier, "documents")
    documents = [d for d in documents
                 if os.path.relpath(d["chemin_json"], base)
                 .replace(os.sep, "/") not in remplaces]
    # D'une version refaite, seule la dernière compte.
    derniers = {}
    for d in documents:
        cle_doc = (d["type"], d["numero_base"] or d["chemin_json"])
        ancien = derniers.get(cle_doc)
        if ancien is None or (d["version_doc"], d["cree_le"]) >= \
                (ancien["version_doc"], ancien["cree_le"]):
            derniers[cle_doc] = d
    sortie = sorted(derniers.values(),
                    key=lambda d: (d["cree_le"], d["chemin_json"]))
    _cache.clear()
    _cache.update({"cle": cle, "dossier": dossier,
                   "documents": copy.deepcopy(sortie)})
    return sortie


def _brouillons(dossier):
    racine = os.path.join(dossier, "documents", "brouillons")
    sortie = []
    for nom in sorted(os.listdir(racine)) if os.path.isdir(racine) else []:
        if not nom.endswith(".json") or nom.startswith("Exemple_"):
            continue
        try:
            with open(os.path.join(racine, nom), encoding="utf-8") as f:
                brut = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(brut, dict) and brut.get("type") in doc.TYPES:
            sortie.append(brut)
    return sortie


def _elements_agenda(dossier, elements=None):
    if elements is not None:
        return elements
    try:
        with open(os.path.join(dossier, "agenda", "agenda.json"),
                  encoding="utf-8") as f:
            brut = json.load(f)
    except (OSError, ValueError):
        return []
    sortie = []
    for element in brut.get("elements") or [] \
            if isinstance(brut, dict) else []:
        if isinstance(element, dict):
            sortie.append(element)
    return sortie


# ── regroupement contrat + avenants ─────────────────────────────────────────

def _racine(document, par_numero):
    vu = set()
    courant = document
    while True:
        parent = _num(courant["donnees"].get("avenant_de"))
        if not parent or parent in vu or parent not in par_numero:
            return parent or courant["numero_base"]
        vu.add(parent)
        courant = par_numero[parent]


def _groupes(documents):
    contrats = [d for d in documents
                if d["type"] in ("contrat_maintenance",
                                 "contrat_location")]
    par_numero = {d["numero_base"]: d for d in contrats
                  if d["numero_base"]}
    groupes = {}
    for d in contrats:
        groupes.setdefault(_racine(d, par_numero), []).append(d)
    sortie = []
    for racine, docs in groupes.items():
        docs.sort(key=lambda d: (d["cree_le"], d["numero"]))
        origine = par_numero.get(racine) or next(
            (d for d in docs
             if not _texte(d["donnees"].get("avenant_de"))), docs[0])
        signes = [d for d in docs if d is not origine
                  and doc._etat_contrat(d["donnees"]) == "signe"]
        # Avenant signé : il remplace dates, visites et échéances.
        # Avenant en brouillon : il ne change rien.
        effectif = signes[-1] if signes else origine
        sortie.append({
            "id": racine, "origine": origine, "effectif": effectif,
            "documents": docs,
            "avenants": [d for d in docs if d is not origine],
            "chaine": [origine] + signes,
            "numeros": {d["numero_base"] for d in docs if d["numero_base"]}
            | {racine},
        })
    return sortie


def _sites(donnees):
    sites = []
    for site in donnees.get("sites") or []:
        nom = _texte(site.get("nom") or site.get("site")) \
            if isinstance(site, dict) else _texte(site)
        if nom and nom not in sites:
            sites.append(nom)
    if not sites:
        equipement = donnees.get("equipement") \
            if isinstance(donnees.get("equipement"), dict) else {}
        if _texte(equipement.get("site")):
            sites.append(_texte(equipement["site"]))
    return sites


def _visite_brute(identifiant, jour, site, periode="", objet="",
                  a_programmer=False, source="contrat"):
    return {
        "id": identifiant, "date": jour.isoformat() if jour else "",
        "date_prevue": jour.isoformat() if jour else "",
        "site": site, "periode": periode, "objet": objet,
        "a_programmer": bool(a_programmer), "source": source,
        "etat": "a_faire", "fiche": "", "rdv_id": "",
    }


def _visites_cellule(cellule, annee, mois, site, prefixe, source):
    """« 4 » une visite, « 8-12 » période au premier jour, « 3, 17 »
    deux visites, texte sans jour : mois à programmer, sans alerte."""
    sortie = []
    morceaux = [m.strip() for m in re.split(r"[,;]", cellule or "")
                if m.strip()]
    for rang, morceau in enumerate(morceaux):
        identifiant = _id_stable(prefixe, site, annee, mois, rang)
        nombres = [int(n) for n in re.findall(r"\d{1,2}", morceau)]
        if not nombres:
            sortie.append(_visite_brute(
                identifiant, datetime.date(annee, mois, 1), site,
                periode=morceau, a_programmer=True, source=source))
            continue
        try:
            jour = datetime.date(annee, mois, nombres[0])
        except ValueError:
            continue
        periode = morceau if len(nombres) > 1 or "-" in morceau else ""
        sortie.append(_visite_brute(
            identifiant, jour, site, periode=periode, source=source))
    return sortie


def _visites_planning(groupe, documents):
    plannings = [d for d in documents if d["type"] == "planning"
                 and _num(d["donnees"].get("contrat"))
                 in groupe["numeros"]]
    par_annee = {}
    for planning in plannings:
        donnees = planning["donnees"]
        annee = _entier(donnees.get("annee")) or (
            _date(donnees.get("date")).year
            if _date(donnees.get("date")) else None)
        if annee:
            par_annee[annee] = planning     # le plus récent de l'année
    visites = []
    for annee, planning in sorted(par_annee.items()):
        for site in planning["donnees"].get("sites") or []:
            if not isinstance(site, dict):
                continue
            nom = _texte(site.get("nom") or site.get("site"))
            for mois, cellule in enumerate(doc._site_mois(site), 1):
                if cellule:
                    visites.extend(_visites_cellule(
                        cellule, annee, mois, nom,
                        "planning:" + groupe["id"], "planning"))
    return visites, set(par_annee)


def _visites_contrat(groupe, debut, duree):
    donnees = groupe["effectif"]["donnees"]
    visites = []
    explicites = [v for v in donnees.get("visites") or []
                  if isinstance(v, dict)]
    if explicites:
        for rang, v in enumerate(explicites):
            site = _texte(v.get("site"))
            jour = _date(v.get("date"))
            periode = _texte(v.get("periode"))
            a_programmer = False
            if jour is None and v.get("mois"):
                mois = _entier(v.get("mois"))
                annee = _entier(v.get("annee")) or (
                    debut.year if debut else datetime.date.today().year)
                if mois and 1 <= mois <= 12:
                    nombres = [int(n) for n in
                               re.findall(r"\d{1,2}", periode)]
                    if nombres:
                        try:
                            jour = datetime.date(annee, mois, nombres[0])
                        except ValueError:
                            jour = None
                    else:
                        jour = datetime.date(annee, mois, 1)
                        a_programmer = True
            if jour is None:
                continue
            identifiant = _texte(v.get("id")) or _id_stable(
                "contrat", groupe["id"], site, rang)
            visites.append(_visite_brute(
                identifiant, jour, site, periode=periode,
                objet=_texte(v.get("objet")),
                a_programmer=a_programmer))
        return visites
    # Pas de dates écrites : le rythme du contrat, réparti depuis le
    # début. Personne n'a choisi ces jours : « à programmer », sans alerte.
    par_an = _entier(donnees.get("visites_par_an")) or 0
    if not debut or not duree or par_an < 1:
        return []
    sites = _sites(donnees) or [""]
    pas = max(1, round(12 / par_an))
    for site in sites:
        rang = 0
        mois = 0
        while mois < duree:
            jour = doc.ajouter_mois(debut, mois)
            visites.append(_visite_brute(
                _id_stable("contrat", groupe["id"], site, rang),
                jour, site, a_programmer=True))
            rang += 1
            mois += pas
    return visites


def _echeances_base(groupe, debut):
    effectif = groupe["effectif"]
    donnees = effectif["donnees"]
    fournies = [e for e in donnees.get("echeances") or []
                if isinstance(e, dict) and e.get("date")]
    if not fournies:
        calcule = effectif["calcule"]
        if not calcule.get("total_ttc"):
            try:
                calcule = doc.calculer_devis(
                    donnees.get("lignes") or [],
                    donnees.get("tva_pct", 18))
            except doc.Erreur:
                calcule = {}
        fournies = doc._plan_echeances(
            effectif["type"], donnees, calcule, debut)
    sortie = []
    for rang, e in enumerate(fournies, 1):
        jour = _date(e.get("date"))
        if jour is None:
            continue
        sortie.append({
            "id": _texte(e.get("id")) or _id_stable(
                "echeance", groupe["id"], rang, jour.isoformat()),
            "numero": _entier(e.get("numero"), rang) or rang,
            "date": jour.isoformat(),
            "montant": _entier(e.get("montant"), 0) or 0,
            "payee_le": "", "en_retard": False,
        })
    return sortie


def _echeances_renouvellement(groupe, debut, duree, base, nombre):
    """Échéances de chaque année renouvelée, au même rythme."""
    if nombre < 1 or not debut or not base:
        return []
    donnees = copy.deepcopy(groupe["effectif"]["donnees"])
    total_base = sum(e["montant"] for e in base)
    annuel = round(total_base * 12 / max(1, duree))
    sortie = []
    for rang_annee in range(1, nombre + 1):
        debut_annee = doc.ajouter_mois(debut, duree + 12 * (rang_annee - 1))
        donnees["duree_mois"] = 12
        if doc._genre_paiement(donnees) == "echeances":
            nombre_base = _entier(donnees.get("nombre_echeances"), 1) or 1
            donnees["nombre_echeances"] = max(
                1, round(nombre_base * 12 / max(1, duree)))
        plan = doc._plan_echeances(
            groupe["effectif"]["type"], donnees,
            {"total_ttc": annuel}, debut_annee)
        for e in plan:
            jour = _date(e.get("date"))
            if jour is None:
                continue
            sortie.append({
                "id": _id_stable("echeance", groupe["id"],
                                 "renouv", rang_annee, e["numero"]),
                "numero": e["numero"], "date": jour.isoformat(),
                "montant": _entier(e.get("montant"), 0) or 0,
                "payee_le": "", "en_retard": False,
                "renouvellement": rang_annee,
            })
    return sortie


def _debut_duree(donnees):
    return (_date(donnees.get("debut") or donnees.get("date")),
            max(1, _entier(donnees.get("duree_mois")) or 12))


def _suite_avenants(groupe, calculer):
    """Un avenant signé remplace à partir de son début : ce qui était
    dû avant reste dû. Un avenant qui garde le même début remplace
    tout et garde les identifiants (échéances déjà payées). Un autre
    début donne d'autres échéances : identifiants à part."""
    chaine, sortie, prefixe = groupe["chaine"], [], ""
    for i, document in enumerate(chaine):
        debut, duree = _debut_duree(document["donnees"])
        if i and debut != _debut_duree(chaine[i - 1]["donnees"])[0]:
            prefixe = document["numero_base"] + ":"
        elements = calculer({**groupe, "effectif": document}, debut, duree)
        if i + 1 < len(chaine):
            limite = _debut_duree(chaine[i + 1]["donnees"])[0]
            if not debut or not limite or limite <= debut:
                continue
            elements = [e for e in elements
                        if e["date"] < limite.isoformat()]
        for element in elements:
            element["id"] = prefixe + element["id"]
        sortie.extend(elements)
    return sortie


def _frequence_mois(texte):
    cle = doc._cle_registre(texte or "mois")
    if "trimestre" in cle:
        return 3
    if "semestre" in cle:
        return 6
    if "annee" in cle or cle == "an":
        return 12
    nombre = _entier(re.search(r"\d+", cle).group(0)) \
        if re.search(r"\d+", cle) else None
    return nombre or 1


def _compteurs_releve(donnees):
    sortie = []
    for c in donnees.get("compteurs") or []:
        if not isinstance(c, dict):
            continue
        ancien, nouveau = _entier(c.get("ancien")), _entier(c.get("nouveau"))
        copies = None
        if ancien is not None and nouveau is not None:
            choix = doc._cle_registre(
                c.get("choix_compteur") or c.get("choix") or "")
            copies = nouveau if nouveau < ancien and choix else \
                max(0, nouveau - ancien)
        sortie.append({
            "compteur": _texte(c.get("compteur") or c.get("nom")),
            "ancien": ancien, "nouveau": nouveau, "copies": copies,
        })
    return sortie


FORMATS_COPIES = ("noir_a4", "couleur_a4", "noir_a3", "couleur_a3")


def _format_compteur(nom):
    """« Noir A4 » → noir_a4 ; « Total » ou « Compteur 1 » → "" : le
    format n'est pas deviné, la répartition est demandée."""
    mots = doc._cle_registre(nom).split()
    couleur = "couleur" if {"couleur", "color", "couleurs"} & set(mots) \
        else "noir" if {"noir", "nb", "mono", "noirs"} & set(mots) else ""
    format_ = "a3" if "a3" in mots else "a4" if "a4" in mots else ""
    return f"{couleur}_{format_}" if couleur and format_ else ""


def _formats_releve(releve):
    """{format: copies faites} ; un compteur au nom flou ouvre les
    quatre formats (borne : toutes les copies du relevé)."""
    formats = {}
    for compteur in releve["compteurs"]:
        if compteur["copies"]:
            cle = _format_compteur(compteur["compteur"])
            if not cle:
                return {f: releve["copies"] for f in FORMATS_COPIES}
            formats[cle] = formats.get(cle, 0) + compteur["copies"]
    return formats


def _devis_depassement_crees(dossier):
    """{relevé: numéro du devis créé} : un relevé n'en donne qu'un."""
    sortie, racine = {}, os.path.join(dossier, "documents", "devis")
    for annee in sorted(os.listdir(racine)) if os.path.isdir(racine) else []:
        dossier_annee = os.path.join(racine, annee)
        for nom in sorted(os.listdir(dossier_annee)) \
                if os.path.isdir(dossier_annee) else []:
            if not nom.endswith(".json"):
                continue
            try:
                with open(os.path.join(dossier_annee, nom),
                          encoding="utf-8") as f:
                    texte = f.read()
                if "_releve_id" not in texte:
                    continue
                stocke = json.loads(texte)
                sortie[stocke["donnees"]["_releve_id"]] = \
                    _texte(stocke.get("numero"))
            except (OSError, ValueError, KeyError, TypeError):
                continue
    return sortie


def _releves(groupe, documents, debut, suivi, dossier):
    if groupe["effectif"]["type"] != "contrat_location":
        return []
    donnees = groupe["effectif"]["donnees"]
    forfait = _entier(donnees.get("forfait_copies_mois"), 0) or 0
    devis = _devis_depassement_crees(dossier)
    pas = _frequence_mois(donnees.get("frequence_releve"))
    releves = []
    for d in documents:
        if d["type"] != "releve" or _num(
                d["donnees"].get("contrat")) not in groupe["numeros"]:
            continue
        jour = _date(d["donnees"].get("date")
                     or d["donnees"].get("date_releve"))
        compteurs = _compteurs_releve(d["donnees"])
        copies = sum(c["copies"] or 0 for c in compteurs)
        # Même relevé corrigé (nouvelle version) : même identifiant.
        identifiant = _id_stable("releve", groupe["id"],
                                 jour.isoformat() if jour
                                 else os.path.basename(d["chemin_json"]))
        noter = suivi.get("releves") \
            if isinstance(suivi.get("releves"), dict) else {}
        releves.append({
            "id": identifiant,
            "date": jour.isoformat() if jour else "",
            "chemin_json": d["chemin_json"],
            "compteurs": compteurs, "copies": copies,
            "depassement": 0, "report_avant": 0,
            "devis_brouillon_id": _texte(
                (noter.get(identifiant) or {}).get("devis_brouillon_id")),
            "devis": devis.get(identifiant, ""),
        })
        releves[-1]["formats"] = list(_formats_releve(releves[-1]))
    releves.sort(key=lambda r: (r["date"], r["chemin_json"]))
    report = 0
    precedent = debut
    for releve in releves:
        jour = _date(releve["date"])
        mois = pas
        if jour and precedent:
            # 31 janvier → 1er mars = un mois, pas deux.
            mois = max(1, round((jour - precedent).days / 30.44))
        droit = forfait * mois + report
        releve["forfait"] = forfait * mois
        releve["report_avant"] = report
        releve["depassement"] = max(0, releve["copies"] - droit)
        report = max(0, droit - releve["copies"]) \
            if donnees.get("report_copies") else 0
        releve["report_apres"] = report
        if jour:
            precedent = jour
    return releves


def _dates_releve(groupe, debut, fin, releves):
    if groupe["effectif"]["type"] != "contrat_location" \
            or not debut or not fin:
        return []
    pas = _frequence_mois(
        groupe["effectif"]["donnees"].get("frequence_releve"))
    faites = [_date(r["date"]) for r in releves if r["date"]]
    sortie, rang = [], 1
    while rang <= 600:
        jour = doc.fin_contrat(debut, pas * rang)
        if jour > fin:
            break
        debut_periode = doc.ajouter_mois(debut, pas * (rang - 1))
        if not any(f and debut_periode <= f <= jour
                   + datetime.timedelta(days=15) for f in faites):
            sortie.append({
                "id": _id_stable("releve-date", groupe["id"], rang),
                "date": jour.isoformat(),
            })
        rang += 1
    return sortie


def _rdv_lies(elements):
    """{ (contrat, visite): rendez-vous actif } ; annulé ou supprimé :
    la visite automatique revient."""
    sortie = {}
    for element in elements:
        contrat = _texte(element.get("contrat_id"))
        visite = _texte(element.get("visite_id"))
        if not contrat or not visite or element.get("genre") != "rendez-vous":
            continue
        exceptions = element.get("exceptions") \
            if isinstance(element.get("exceptions"), dict) else {}
        occurrences = {str(element.get("debut") or "")[:10]: {}}
        occurrences.update({j: x for j, x in exceptions.items()
                            if isinstance(x, dict)})
        for jour, exception in occurrences.items():
            if exception.get("annule") \
                    or exception.get("statut") == "annule" \
                    or (not exception and element.get("statut") == "annule"):
                continue
            debut = _texte(exception.get("debut")
                           or element.get("debut"))
            candidat = {
                "id": _texte(element.get("id")),
                "occurrence": jour, "debut": debut,
                "date": debut[:10],
                "titre": _texte(exception.get("titre")
                                or element.get("titre")),
            }
            cle = (contrat, visite)
            ancien = sortie.get(cle)
            if ancien is None or candidat["date"] < ancien["date"]:
                sortie[cle] = candidat
    return sortie


def _fiche_du_contrat(fiche, groupe, visite):
    """Fiche faite à la main, sans passer par la visite : même contrat,
    même site, de 3 jours avant à 7 jours après."""
    donnees = fiche["donnees"]
    if donnees.get("_visite_id") or fiche["agenda"].get("element_id") \
            or _num(donnees.get("contrat")) not in groupe["numeros"]:
        return False
    jour, prevue = _date(donnees.get("date")), _date(visite["date"])
    site = doc._cle_registre(donnees.get("site"))
    return bool(
        jour and prevue and not visite["a_programmer"]
        and prevue - datetime.timedelta(days=3) <= jour
        <= prevue + datetime.timedelta(days=7)
        and (not site or not visite["site"]
             or site == doc._cle_registre(visite["site"])))


def _construire(dossier, maintenant=None, elements=None):
    maintenant = maintenant or datetime.datetime.now().astimezone()
    aujourdhui = maintenant.date()
    documents = _documents(dossier)
    magasin, avertissements, illisible = lire_suivi(dossier)
    rdv = _rdv_lies(_elements_agenda(dossier, elements))
    fiches = [d for d in documents if d["type"] == "intervention"]
    brouillons = _brouillons(dossier)
    contrats = []
    for groupe in _groupes(documents):
        effectif = groupe["effectif"]
        donnees = effectif["donnees"]
        suivi = magasin["contrats"].get(groupe["id"]) or {}
        if not isinstance(suivi, dict):
            suivi = {}
        debut, duree = _debut_duree(donnees)
        duree_max = _entier(donnees.get("duree_max_mois"))
        preavis = _entier(donnees.get("preavis_mois")) or 0
        renouvellements = suivi.get("renouvellements") or []
        nombre_renouv = len(renouvellements) \
            if isinstance(renouvellements, list) else \
            _entier(renouvellements, 0) or 0
        duree_effective = duree + 12 * nombre_renouv
        if duree_max:
            duree_effective = min(duree_effective, duree_max)
        fin = doc.fin_contrat(debut, duree_effective) if debut else None
        limite_preavis = doc.preavis_limite(
            debut, duree_effective, preavis) if debut else None
        etat_base = doc._etat_contrat(donnees)
        resilie = suivi.get("resilie") \
            if isinstance(suivi.get("resilie"), dict) else None
        termine = suivi.get("termine") \
            if isinstance(suivi.get("termine"), dict) else None
        question = bool(
            etat_base == "signe" and fin and aujourdhui > fin
            and not resilie and not termine
            and (not duree_max or duree_effective < duree_max))
        termine_max = bool(
            etat_base == "signe" and fin and aujourdhui > fin
            and duree_max and duree_effective >= duree_max
            and not resilie)
        if resilie:
            etat = "resilie"
        elif termine or termine_max:
            etat = "termine"
        elif question:
            etat = "question"
        else:
            etat = etat_base
        # Visites : planning devant, jamais les deux séries.
        visites_planning, annees_planning = _visites_planning(
            groupe, documents)
        visites = [v for v in _suite_avenants(groupe, _visites_contrat)
                   if _date(v["date"])
                   and _date(v["date"]).year not in annees_planning]
        visites.extend(visites_planning)
        # Année renouvelée : le rythme de la dernière année, dates à
        # confirmer. Une année qui a son planning n'est pas complétée.
        if debut and nombre_renouv:
            fin_base = doc.ajouter_mois(debut, duree)
            modele = [v for v in visites if doc.ajouter_mois(
                fin_base, -min(12, duree)) <= _date(v["date"]) < fin_base]
            for rang_annee in range(1, nombre_renouv + 1):
                for visite in modele:
                    jour = doc.ajouter_mois(
                        _date(visite["date"]),
                        min(12, duree) + 12 * (rang_annee - 1))
                    if jour > fin or jour.year in annees_planning:
                        continue
                    visites.append({
                        **visite, "id": visite["id"] + f":r{rang_annee}",
                        "date": jour.isoformat(), "periode": "",
                        "date_prevue": jour.isoformat(),
                        "a_programmer": True, "source": "contrat"})
        visites.sort(key=lambda v: (v["date"], v["site"], v["id"]))
        fiches_prises = set()
        etats_visites = suivi.get("visites") \
            if isinstance(suivi.get("visites"), dict) else {}
        for visite in visites:
            etat_visite = etats_visites.get(visite["id"]) or {}
            if isinstance(etat_visite, dict):
                if etat_visite.get("reportee_le"):
                    visite["date"] = _texte(etat_visite["reportee_le"])
                    visite["a_programmer"] = False
                    visite["etat"] = "reportee"
                if etat_visite.get("faite_le"):
                    visite["etat"] = "faite"
                    visite["faite_le"] = _texte(etat_visite["faite_le"])
            lie = rdv.get((groupe["id"], visite["id"]))
            if lie:
                visite["rdv_id"] = lie["id"]
                visite["rdv_occurrence"] = lie["occurrence"]
                visite["rdv_date"] = lie["date"]
                visite["date"] = lie["date"]       # la visite suit
                visite["a_programmer"] = False
            fiche = next((f for f in fiches
                          if _texte(f["donnees"].get("_contrat_id"))
                          == groupe["id"]
                          and _texte(f["donnees"].get("_visite_id"))
                          == visite["id"]), None)
            if fiche is None and lie:
                fiche = next((f for f in fiches
                              if f["agenda"].get("element_id") == lie["id"]
                              and f["agenda"].get("occurrence")
                              == lie["occurrence"]), None)
            if fiche is None and visite["etat"] != "faite":
                fiche = next((f for f in fiches if _fiche_du_contrat(
                    f, groupe, visite)
                    and f["chemin_json"] not in fiches_prises), None)
            if fiche is not None:
                fiches_prises.add(fiche["chemin_json"])
                visite["etat"] = "faite"
                visite["fiche"] = fiche["chemin_json"]
                visite["fiche_titre"] = "Fiche d'intervention " + _texte(
                    fiche["donnees"].get("date"))
            brouillon = next((b for b in brouillons
                              if b.get("type") == "intervention"
                              and _texte((b.get("donnees") or {}).get(
                                  "_contrat_id")) == groupe["id"]
                              and _texte((b.get("donnees") or {}).get(
                                  "_visite_id")) == visite["id"]), None)
            visite["brouillon_id"] = _texte(brouillon.get("id")) \
                if brouillon else ""
        base = _echeances_base(groupe, debut)
        echeances = _suite_avenants(
            groupe, lambda g, d, _duree: _echeances_base(g, d))
        echeances.extend(
            e for e in _echeances_renouvellement(
                groupe, debut, duree, base, nombre_renouv)
            if fin and e["date"] <= fin.isoformat())
        payees = suivi.get("echeances") \
            if isinstance(suivi.get("echeances"), dict) else {}
        for echeance in echeances:
            etat_e = payees.get(echeance["id"]) or {}
            if isinstance(etat_e, dict) and etat_e.get("payee_le"):
                echeance["payee_le"] = _texte(etat_e["payee_le"])
                # Montant payé ce jour-là, même si un avenant le change.
                echeance["paye"] = _entier(
                    etat_e.get("montant"), echeance["montant"])
            echeance["en_retard"] = bool(
                not echeance["payee_le"]
                and _date(echeance["date"])
                and _date(echeance["date"]) < aujourdhui)
        echeances.sort(key=lambda e: (e["date"], e["id"]))
        releves = _releves(groupe, documents, debut, suivi, dossier)
        dates_releve = _dates_releve(groupe, debut, fin, releves)
        prochaine_visite = next(
            (v for v in visites if v["etat"] != "faite"
             and _date(v["date"]) and _date(v["date"]) >= aujourdhui),
            None)
        prochaine_echeance = next(
            (e for e in echeances if not e["payee_le"]
             and _date(e["date"]) and _date(e["date"]) >= aujourdhui),
            None)
        en_retard = [e for e in echeances if e["en_retard"]]
        dates_proches = [
            _date(v["date"]) for v in visites if v["etat"] != "faite"]
        dates_proches += [_date(e["date"]) for e in echeances
                          if not e["payee_le"]]
        dates_proches += [d for d in [limite_preavis] + [
            _date(r["date"]) for r in dates_releve]
            if d and d >= aujourdhui]
        dates_proches = [d for d in dates_proches if d]
        prochaine_date = min(dates_proches) if dates_proches \
            and etat in ("signe", "question") else None
        total = sum(e["montant"] for e in echeances) \
            or _entier(effectif["calcule"].get("total_ttc"), 0) or 0
        a_faire_bientot = etat in ("signe", "question") and bool(
            question or en_retard
            or (prochaine_date and prochaine_date
                <= aujourdhui + datetime.timedelta(days=30)))
        contrats.append({
            "id": groupe["id"], "numero": groupe["id"],
            "type": effectif["type"],
            "type_libelle": doc.TYPES[effectif["type"]]["nom"],
            "client": doc._client_nom(donnees),
            "debut": debut.isoformat() if debut else "",
            "fin": fin.isoformat() if fin else "",
            "preavis_limite": limite_preavis.isoformat()
            if limite_preavis else "",
            "montant_ttc": total,
            "reste_a_payer": max(0, total - sum(
                e.get("paye", 0) for e in echeances)),
            "etat": etat, "etat_libelle": ETATS.get(etat, etat),
            "etat_base": etat_base,
            "question_renouvellement": question,
            "renouvellements": nombre_renouv,
            "resilie_le": _texte(resilie.get("date")) if resilie else "",
            "termine_le": _texte(termine.get("date")) if termine else "",
            "prochaine_visite": prochaine_visite,
            "prochaine_echeance": prochaine_echeance,
            "echeances_en_retard": len(en_retard),
            "prochaine_date": prochaine_date.isoformat()
            if prochaine_date else "",
            "a_faire_bientot": a_faire_bientot,
            "chemin_json": effectif["chemin_json"],
            "cree_le": effectif["cree_le"],
            "avenants": [{
                "numero": d["numero"], "type": d["type"],
                "etat": doc._etat_contrat(d["donnees"]),
                "etat_libelle": ETATS.get(
                    doc._etat_contrat(d["donnees"]), ""),
                "chemin_json": d["chemin_json"],
                "cree_le": d["cree_le"],
            } for d in groupe["avenants"]],
            "visites": visites, "echeances": echeances,
            "releves": releves, "dates_releve": dates_releve,
            "_groupe": groupe,
        })
    contrats.sort(key=lambda c: (
        c["prochaine_date"] or "9999-12-31", c["client"], c["id"]))
    return contrats, avertissements, illisible


def _public(contrat):
    return {k: v for k, v in contrat.items() if not k.startswith("_")}


def lister_contrats(dossier=None, maintenant=None, elements=None):
    dossier = _dossier(dossier)
    contrats, avertissements, illisible = _construire(
        dossier, maintenant, elements)
    return {
        "contrats": [_public(c) for c in contrats],
        "clients": sorted({c["client"] for c in contrats if c["client"]}),
        "avertissements": avertissements, "suivi_illisible": illisible,
    }


def _trouver(contrats, identifiant):
    contrat = next((c for c in contrats if c["id"] == identifiant), None)
    if contrat is None:
        raise doc.Erreur("contrat introuvable")
    return contrat


# ── dates d'agenda ──────────────────────────────────────────────────────────

def _occurrence(identifiant, source, titre, jour, contrat, rappels,
                aujourdhui, **plus):
    sortie = {
        "id": identifiant, "genre": "echeance", "source": source,
        "titre": titre, "debut": jour.isoformat(),
        "journee_entiere": True, "duree_minutes": 0,
        "lieu": plus.pop("lieu", ""), "client": contrat["client"],
        "priorite": "normale", "important": False, "note": "",
        "document": contrat["numero"], "rappels": rappels,
        "repetition": None, "statut": "a_faire",
        "origine": "automatique", "occurrence": jour.isoformat(),
        "repete": False, "conflit": False,
        "en_retard": jour < aujourdhui,
        "contrat_id": contrat["id"],
        "cree_le": contrat["cree_le"],
    }
    sortie.update(plus)
    return sortie


def dates_agenda(dossier, maintenant, reglages, elements=None):
    """Dates calculées des contrats signés, ni résiliés ni terminés.
    Même calcul côté Go. Aucune date passée ne sonne. Un rappel
    manqué (PC éteint ce jour-là) est dit à l'ouverture suivante, par
    la mécanique de l'agenda, tant que la date n'est pas passée."""
    if not reglages.get("auto_contrats", True):
        return []
    aujourdhui = maintenant.date()
    jours = {
        "visite": _entier(reglages.get("contrats_visite_jours"), 7),
        "preavis": _entier(reglages.get("contrats_preavis_jours"), 30),
        "echeance": _entier(reglages.get("contrats_echeance_jours"), 30),
        "releve": _entier(reglages.get("contrats_releve_jours"), 0),
    }
    contrats, _avert, _illisible = _construire(
        dossier, maintenant, elements)
    sortie = []
    for contrat in contrats:
        if contrat["etat_base"] != "signe" or contrat["etat"] in (
                "resilie", "termine"):
            continue
        question = contrat["etat"] == "question"
        for visite in contrat["visites"]:
            jour = _date(visite["date"])
            if jour is None or visite["etat"] == "faite":
                continue
            if visite["rdv_id"]:
                # Le rendez-vous seul sonne ; après lui, le besoin
                # 18-4 B est la même fiche, pas une deuxième.
                continue
            if jour < aujourdhui - datetime.timedelta(days=30):
                continue        # comme les fiches 18-4 B : plus signalé
            if jour < aujourdhui and not visite["a_programmer"]:
                sortie.append(_occurrence(
                    f"auto-contrat-fiche-{contrat['id']}-{visite['id']}",
                    "contrat-fiche", "Fiche d'intervention à faire",
                    jour, contrat, [], aujourdhui,
                    lieu=visite["site"], visite_id=visite["id"],
                    type_document="intervention", sorte="fiche",
                    brouillon_id=visite["brouillon_id"]))
                continue
            if question:
                continue
            rappels = []
            if not visite["a_programmer"]:
                rappels = [
                    {"genre": "jours", "jours": avance, "heure": "09:00"}
                    for avance in sorted({jours["visite"], 1}, reverse=True)]
            titre = "Visite de contrat"
            if visite["periode"]:
                titre += f" ({visite['periode']})"
            if visite["a_programmer"]:
                titre += " à programmer"
            if visite["site"]:
                titre += f" — {visite['site']}"
            sortie.append(_occurrence(
                f"auto-contrat-visite-{contrat['id']}-{visite['id']}",
                "contrat-visite", titre, jour, contrat, rappels,
                aujourdhui, lieu=visite["site"],
                visite_id=visite["id"],
                a_programmer=visite["a_programmer"],
                # Un mois à programmer n'est en retard qu'une fois fini.
                en_retard=jour < aujourdhui.replace(day=1),
                periode=visite["periode"]))
        limite = _date(contrat["preavis_limite"])
        if limite and not question and limite >= aujourdhui:
            rappels = [{"genre": "jours", "jours": jours["preavis"],
                        "heure": "09:00"}]
            sortie.append(_occurrence(
                f"auto-contrat-preavis-{contrat['id']}",
                "contrat-preavis",
                f"Limite de préavis du contrat {contrat['numero']}",
                limite, contrat, rappels, aujourdhui))
        for echeance in contrat["echeances"]:
            jour = _date(echeance["date"])
            if jour is None or echeance["payee_le"]:
                continue
            if jour < aujourdhui - datetime.timedelta(days=370):
                continue
            rappels = []
            if jour >= aujourdhui:
                rappels = [{"genre": "jours",
                            "jours": jours["echeance"], "heure": "09:00"}]
            sortie.append(_occurrence(
                f"auto-contrat-echeance-{contrat['id']}-{echeance['id']}",
                "contrat-echeance",
                f"Échéance du contrat {contrat['numero']}"
                + (" en retard" if echeance["en_retard"] else ""),
                jour, contrat, rappels, aujourdhui,
                echeance_id=echeance["id"]))
        if not question:
            for releve in contrat["dates_releve"]:
                jour = _date(releve["date"])
                if jour is None or jour < aujourdhui:
                    continue
                rappels = [{"genre": "jours", "jours": jours["releve"],
                            "heure": "09:00"}]
                sortie.append(_occurrence(
                    f"auto-contrat-releve-{contrat['id']}-{releve['id']}",
                    "contrat-releve",
                    f"Relevé de compteur du contrat {contrat['numero']}",
                    jour, contrat, rappels, aujourdhui,
                    releve_id=releve["id"]))
    sortie.sort(key=lambda o: (o["debut"], o["id"]))
    return sortie


# ── actions de l'utilisateur (écran seulement, voir documents.py) ──────────

def action_contrat(brut, dossier=None, maintenant=None):
    doc._reserve_appli("l'onglet Contrats")
    dossier = _dossier(dossier)
    if not isinstance(brut, dict):
        raise doc.Erreur("action illisible")
    action = _texte(brut.get("action"))
    contrats, _avert, _illisible = _construire(dossier, maintenant)
    contrat = _trouver(contrats, _texte(brut.get("contrat_id")))
    jour = _date(brut.get("date")) or datetime.date.today()
    if contrat["etat_base"] != "signe":
        raise doc.Erreur("seulement pour un contrat signé")

    def modifier(magasin):
        entree = magasin["contrats"].setdefault(contrat["id"], {})
        if action == "payee":
            identifiant = _texte(brut.get("echeance_id"))
            echeance = next((e for e in contrat["echeances"]
                             if e["id"] == identifiant), None)
            if echeance is None:
                raise doc.Erreur("échéance introuvable")
            entree.setdefault("echeances", {})[identifiant] = {
                "payee_le": jour.isoformat(),
                "montant": echeance["montant"]}
        elif action == "payee-annuler":
            entree.setdefault("echeances", {}).pop(
                _texte(brut.get("echeance_id")), None)
        elif action in ("visite-faite", "visite-reportee",
                        "visite-a-faire"):
            identifiant = _texte(brut.get("visite_id"))
            if identifiant not in {v["id"] for v in contrat["visites"]}:
                raise doc.Erreur("visite introuvable")
            visites = entree.setdefault("visites", {})
            if action == "visite-a-faire":
                visites.pop(identifiant, None)
            elif action == "visite-faite":
                visites[identifiant] = {"faite_le": jour.isoformat()}
            else:
                nouvelle = _date(brut.get("nouvelle_date"))
                if nouvelle is None:
                    raise doc.Erreur("choisis la nouvelle date")
                visites[identifiant] = {
                    "reportee_le": nouvelle.isoformat()}
        elif action == "renouveler":
            if not contrat["question_renouvellement"]:
                raise doc.Erreur("ce contrat n'attend pas de renouvellement")
            entree.setdefault("renouvellements", []).append(
                {"date": jour.isoformat()})
        elif action == "terminer":
            if not contrat["question_renouvellement"]:
                raise doc.Erreur("ce contrat n'attend pas cette réponse")
            entree["termine"] = {"date": jour.isoformat()}
        elif action == "resilier":
            if contrat["etat"] == "resilie":
                raise doc.Erreur("contrat déjà résilié")
            entree["resilie"] = {"date": jour.isoformat()}
        elif action == "resiliation-annuler":
            entree.pop("resilie", None)
            entree.pop("termine", None)
        else:
            raise doc.Erreur("action inconnue")

    _modifier_suivi(dossier, modifier)
    return lister_contrats(dossier)


# ── écrans existants préremplis ─────────────────────────────────────────────

def _contact(donnees):
    client = donnees.get("client") \
        if isinstance(donnees.get("client"), dict) else {}
    if _texte(client.get("contact")):
        return _texte(client["contact"])
    for contact in donnees.get("contacts") or []:
        if isinstance(contact, dict) and _texte(contact.get("contact")):
            return _texte(contact["contact"])
    return _texte(client.get("representant"))


def preparer_fiche(brut, dossier=None):
    """Brouillon de fiche d'intervention d'une visite : points
    d'entretien à cocher, aucun coché, travail fait vide. Un
    brouillon commencé est rouvert, pas doublé."""
    doc._reserve_appli("l'onglet Contrats")
    dossier = _dossier(dossier)
    contrats, _a, _i = _construire(dossier)
    contrat = _trouver(contrats, _texte((brut or {}).get("contrat_id")))
    visite = next((v for v in contrat["visites"]
                   if v["id"] == _texte((brut or {}).get("visite_id"))),
                  None)
    if visite is None:
        raise doc.Erreur("visite introuvable")
    if visite["brouillon_id"]:
        return {"brouillon_id": visite["brouillon_id"], "existe": True}
    donnees = contrat["_groupe"]["effectif"]["donnees"]
    types = doc._types_contrat(contrat["type"], donnees)
    if contrat["type"] == "contrat_location":
        types = ["photocopieurs"]
    points = []
    for type_eq in types or ["autre"]:
        for travail in doc.TYPES_EQUIPEMENTS[type_eq]["entretien"]:
            if travail not in points:
                points.append(travail)
    equipements = []
    for e in donnees.get("equipements") or []:
        if not isinstance(e, dict):
            continue
        if visite["site"] and _texte(e.get("site")) \
                and _texte(e.get("site")) != visite["site"]:
            continue
        equipements.append({
            "nom": doc._appareil_nom(e), "serie": _texte(e.get("serie")),
            "etat": ""})
    if not equipements and isinstance(donnees.get("equipement"), dict):
        equipement = donnees["equipement"]
        equipements.append({
            "nom": _texte(equipement.get("nom")),
            "serie": _texte(equipement.get("serie")), "etat": ""})
    suivantes = [v for v in contrat["visites"]
                 if v["etat"] != "faite" and v["date"] > visite["date"]]
    fiche = {
        "client": copy.deepcopy(donnees.get("client") or {}),
        "date": visite["date"], "site": visite["site"],
        "demande_par": _contact(donnees),
        "objet": "Visite d'entretien du contrat " + contrat["numero"],
        "contrat": contrat["numero"],
        "prochaine_visite": suivantes[0]["date"] if suivantes else "",
        "appareils": equipements,
        "travaux": [{"texte": point, "fait": False} for point in points],
        "probleme": "", "suggestions": "",
        "_contrat_id": contrat["id"], "_visite_id": visite["id"],
    }
    if visite["rdv_id"]:
        fiche["_agenda_element_id"] = visite["rdv_id"]
        fiche["_agenda_occurrence"] = visite.get("rdv_occurrence", "")
    # Le brouillon vit dans les documents de l'appli : même dossier.
    ancien = os.environ.get("MAREXGEN_APP")
    try:
        os.environ["MAREXGEN_APP"] = dossier
        resultat = doc.brouillon_ecrire(
            {"type": "intervention", "donnees": fiche})
    finally:
        if ancien is None:
            os.environ.pop("MAREXGEN_APP", None)
        else:
            os.environ["MAREXGEN_APP"] = ancien
    return {"brouillon": resultat["brouillon"], "existe": False}


def preparer_planning(brut, dossier=None):
    dossier = _dossier(dossier)
    contrats, _a, _i = _construire(dossier)
    contrat = _trouver(contrats, _texte((brut or {}).get("contrat_id")))
    donnees = contrat["_groupe"]["effectif"]["donnees"]
    annee = _entier((brut or {}).get("annee")) \
        or datetime.date.today().year
    sites = []
    for site in donnees.get("sites") or []:
        if isinstance(site, dict):
            sites.append({
                "zone": _texte(site.get("zone")),
                "nom": _texte(site.get("nom") or site.get("site")),
                "quantites": _texte(site.get("quantites"))})
    if not sites:
        sites = [{"zone": "", "nom": nom, "quantites": ""}
                 for nom in _sites(donnees)]
    return {"type": "planning", "donnees": {
        "client": copy.deepcopy(donnees.get("client") or {}),
        "contrat": contrat["numero"], "annee": annee,
        "visites_par_an": donnees.get("visites_par_an", ""),
        "sites": sites,
    }}


def _donnees_releve(contrat):
    donnees = contrat["_groupe"]["effectif"]["donnees"]
    dernier = contrat["releves"][-1] if contrat["releves"] else None
    compteurs = []
    if dernier:
        compteurs = [{
            "compteur": c["compteur"], "ancien": c["nouveau"],
            "nouveau": ""} for c in dernier["compteurs"]]
    if not compteurs:
        compteurs = [{"compteur": nom, "ancien": "", "nouveau": ""}
                     for nom in ("Noir A4", "Couleur A4",
                                 "Noir A3", "Couleur A3")]
    equipement = donnees.get("equipement") \
        if isinstance(donnees.get("equipement"), dict) else {}
    aujourdhui = datetime.date.today()
    return {
        "client": copy.deepcopy(donnees.get("client") or {}),
        "site": _texte(equipement.get("site"))
        or (_sites(donnees)[0] if _sites(donnees) else ""),
        "date": aujourdhui.isoformat(),
        "periode": f"{doc.MOIS_FR[aujourdhui.month - 1]} {aujourdhui.year}",
        "contrat": contrat["numero"],
        "equipement": {"nom": _texte(equipement.get("nom")),
                       "serie": _texte(equipement.get("serie"))},
        "compteurs": compteurs,
        "forfait_copies_mois": donnees.get("forfait_copies_mois", ""),
    }


def preparer_releve(brut, dossier=None):
    dossier = _dossier(dossier)
    contrats, _a, _i = _construire(dossier)
    contrat = _trouver(contrats, _texte((brut or {}).get("contrat_id")))
    if contrat["type"] != "contrat_location":
        raise doc.Erreur("relevé : seulement pour une location")
    return {"type": "releve", "donnees": _donnees_releve(contrat)}


def releve_info(brut, dossier=None):
    """Référence portée par un relevé : ancien relevé, forfait,
    appareil et client repris tout seuls (à vérifier)."""
    dossier = _dossier(dossier)
    reference = _num((brut or {}).get("contrat"))
    contrats, _a, _i = _construire(dossier)
    contrat = next((c for c in contrats
                    if reference in c["_groupe"]["numeros"]), None)
    if contrat is None or contrat["type"] != "contrat_location":
        return {"trouve": False}
    return {"trouve": True, "donnees": _donnees_releve(contrat)}


def _prix_copies(donnees):
    prix = {}
    brut = donnees.get("prix_copies") or []
    lignes = []
    if isinstance(brut, dict):
        lignes = [{"format": k, **(v if isinstance(v, dict) else {})}
                  for k, v in brut.items()]
    elif isinstance(brut, list):
        lignes = [x for x in brut if isinstance(x, dict)]
    for ligne in lignes:
        format_ = "a3" if "a3" in doc._cle_registre(
            ligne.get("format")) else "a4"
        for couleur in ("noir", "couleur"):
            valeur = _entier(ligne.get(couleur))
            if valeur is not None:
                prix[f"{couleur}_{format_}"] = valeur
    return prix


def devis_depassement(brut, dossier=None):
    """Devis en brouillon du dépassement, au clic seulement. Plusieurs
    formats : la répartition est demandée et sa somme vérifiée.
    Un relevé ne donne qu'un seul devis."""
    doc._reserve_appli("l'onglet Contrats")
    dossier = _dossier(dossier)
    brut = brut or {}
    contrats, _a, _i = _construire(dossier)
    contrat = _trouver(contrats, _texte(brut.get("contrat_id")))
    releve = next((r for r in contrat["releves"]
                   if r["id"] == _texte(brut.get("releve_id"))), None)
    if releve is None:
        raise doc.Erreur("relevé introuvable")
    if releve["depassement"] < 1:
        raise doc.Erreur("aucun dépassement sur ce relevé")
    if releve["devis_brouillon_id"] and any(
            b.get("id") == releve["devis_brouillon_id"]
            for b in _brouillons(dossier)):
        return {"brouillon_id": releve["devis_brouillon_id"],
                "existe": True}
    if releve["devis"]:
        raise doc.Erreur(f"Le devis {releve['devis']} existe déjà pour "
                         "ce relevé.")
    formats = _formats_releve(releve)
    repartition = brut.get("repartition") \
        if isinstance(brut.get("repartition"), dict) else {}
    if len(formats) > 1:
        repartition = {cle: _entier(repartition.get(cle), 0) or 0
                       for cle in formats}
        if sum(repartition.values()) != releve["depassement"] \
                or any(v < 0 or v > formats[cle]
                       for cle, v in repartition.items()):
            raise doc.Erreur(
                "La répartition doit faire exactement "
                f"{releve['depassement']} copies.")
    else:
        repartition = {next(iter(formats)): releve["depassement"]} \
            if formats else {}
    prix = _prix_copies(contrat["_groupe"]["effectif"]["donnees"])
    libelles = {"noir_a4": "Copies noir A4 au-delà du forfait",
                "couleur_a4": "Copies couleur A4 au-delà du forfait",
                "noir_a3": "Copies noir A3 au-delà du forfait",
                "couleur_a3": "Copies couleur A3 au-delà du forfait"}
    lignes = []
    for cle, quantite in sorted(repartition.items()):
        if quantite < 1:
            continue
        if cle not in prix:
            raise doc.Erreur(
                "Prix des copies manquant dans le contrat pour "
                + libelles[cle].lower() + ".")
        lignes.append({"designation": libelles[cle],
                       "quantite": quantite,
                       "prix_unitaire": prix[cle]})
    donnees_contrat = contrat["_groupe"]["effectif"]["donnees"]
    devis = {
        "client": copy.deepcopy(donnees_contrat.get("client") or {}),
        "date": datetime.date.today().isoformat(),
        "objet": "Copies au-delà du forfait — contrat "
                 + contrat["numero"],
        "lignes": lignes,
        "tva_pct": donnees_contrat.get("tva_pct", 18),
        "_contrat_id": contrat["id"], "_releve_id": releve["id"],
    }
    ancien = os.environ.get("MAREXGEN_APP")
    try:
        os.environ["MAREXGEN_APP"] = dossier
        resultat = doc.brouillon_ecrire(
            {"type": "devis", "donnees": devis})
    finally:
        if ancien is None:
            os.environ.pop("MAREXGEN_APP", None)
        else:
            os.environ["MAREXGEN_APP"] = ancien
    brouillon_id = resultat["brouillon"]["id"]

    def noter(magasin):
        entree = magasin["contrats"].setdefault(contrat["id"], {})
        entree.setdefault("releves", {})[releve["id"]] = {
            "devis_brouillon_id": brouillon_id}

    _modifier_suivi(dossier, noter)
    return {"brouillon": resultat["brouillon"], "existe": False}


# ── lecture pour SAM ────────────────────────────────────────────────────────

def lecture_sam(brut=None, dossier=None):
    """Lecture seule : fins proches, prochaines visites, impayés.
    Marquer payé/faite/reportée/renouvelé/résilié reste un clic de
    l'utilisateur dans l'écran (refusé par le code, voir
    documents.py)."""
    dossier = _dossier(dossier)
    aujourdhui = datetime.date.today()
    contrats, avertissements, _i = _construire(dossier)
    sortie = []
    for contrat in contrats:
        impayes = [e for e in contrat["echeances"] if e["en_retard"]]
        sortie.append({
            "numero": contrat["numero"], "client": contrat["client"],
            "type": contrat["type_libelle"], "etat": contrat["etat_libelle"],
            "debut": contrat["debut"], "fin": contrat["fin"],
            "preavis_limite": contrat["preavis_limite"],
            "prochaine_visite": contrat["prochaine_visite"]["date"]
            if contrat["prochaine_visite"] else "",
            "prochaine_echeance": contrat["prochaine_echeance"]["date"]
            if contrat["prochaine_echeance"] else "",
            "reste_a_payer": contrat["reste_a_payer"],
            "echeances_en_retard": [
                {"date": e["date"], "montant": e["montant"]}
                for e in impayes],
        })
    return {
        "contrats": sortie,
        "fins_bientot": [c for c in sortie if c["fin"]
                         and aujourdhui.isoformat() <= c["fin"]
                         <= (aujourdhui
                             + datetime.timedelta(days=90)).isoformat()],
        "qui_na_pas_paye": [c for c in sortie
                            if c["echeances_en_retard"]],
        "avertissements": avertissements,
    }
