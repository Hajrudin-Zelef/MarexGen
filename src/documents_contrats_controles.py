# Lot 19-48 (découpage de documents.py) : contrats : préparation (contrat, devis de
# contrat, planning, relevé) et contrôles avant validation. Code déplacé sans
# changement depuis documents.py ; ne pas importer documents ici (chargement en
# double).

import copy
import datetime
import re
import uuid
from documents_base import (
    Erreur, _cle_registre, analyser_date, calculer_devis, date_fr,
    dossier_donnees, duree_mois_texte, fin_contrat, montant_en_lettres,
    preavis_limite)
from documents_themes import _accord_sam, _preuve_appli
from documents_preparation import (
    _appareil_nom, _client_nom, _contact_client, _date_ou_none,
    _preparer_devis, _quantites_site, _texte, normaliser_donnees)
from documents_contrats import (
    ANNEXES_CONTRAT, ETATS_CONTRAT, TYPES_EQUIPEMENTS, _articles_bruts,
    _choix_texte, _contexte_articles, _entier_champ, _equipements_lignes,
    _libelle_paiement, _lignes_prix, _partie_texte, _plan_echeances,
    _resoudre_articles, _total_contrat, _types_contrat, _types_equipements)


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
