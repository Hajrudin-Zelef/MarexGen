# Lot 19-48 (découpage de documents.py) : Excel du devis et suivi annuel. Code déplacé
# sans changement depuis documents.py ; ne pas importer documents ici (chargement en
# double).

import base64
import datetime
import html
import os
import tempfile
import uuid
import tableur_xlsx
from documents_base import (
    Erreur, MOIS_FR, THEME_DEFAUT, _VerrouFichier, _cle_registre, _decimal,
    _ecrire_atomique, _ecrire_json_atomique, _exiger_accord_suppression,
    _lire_json_magasin, analyser_date, dossier_donnees, formater_montant,
    formater_nombre)
from documents_themes import _placement_signature_cachet, lire_reglages
from documents_preparation import _client_nom, _texte
from documents_contrats_controles import _MOIS_COURTS
from documents_rendu import couleur_etat
from documents_word import generer_pdf_document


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
