# Lot 19-48 (découpage de documents.py) : volet Documents : formulaire, brouillons,
# liste, clients. Code déplacé sans changement depuis documents.py ; ne pas importer
# documents ici (chargement en double).

import copy
import datetime
import json
import os
import re
import uuid
import suppression
from documents_base import (
    Erreur, _VerrouFichier, _charger_base, _cle_registre,
    _ecrire_json_atomique, _exiger_accord_suppression, _lire_json_magasin,
    _maintenant, _valeur_chemin, analyser_date, assurer_dossiers,
    dossier_documents)
from documents_themes import _images_demandees, _preuve_appli, lire_reglages
from documents_preparation import (
    _chemin_compteur, _client_nom, _lire_compteur_brut, _texte,
    normaliser_donnees, retirer_vides)
from documents_contrats import TYPES_EQUIPEMENTS
from documents_types import TYPES
from documents_rendu import generer_html
from documents_modeles import (
    _adapter_titre, _problemes_renvois_modele, lire_modele)
from documents_suivi import _chemin_suivi, _ecrire_suivi, _lire_suivi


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
