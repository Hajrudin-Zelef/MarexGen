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
import ecriture  # noqa: E402
import suppression  # noqa: E402  (lot 18-2 G : corbeille partagée)
import tableur_xlsx  # noqa: E402  (lot 18-2 : Excel devis et suivi)

# Lot 19-48 : le reste du moteur vit dans les fichiers documents_*.py
# (un sujet par fichier, code déplacé sans changement). Tous les
# noms restent accessibles par documents.<nom>, même privés :
# prix.py, agenda.py et contrats_suivi.py s'en servent.
# documents_base d'abord : il importe le registre en bas de
# fichier (cycle base <-> registre, voir documents_base.py).
from documents_base import (  # noqa: E402
    CONTRAT_LOCATION_DEFAUT, CONTRAT_MAINTENANCE_DEFAUT, CREATE_NO_WINDOW,
    DEVIS_DEFAUT, DIMENSION_LOGO_MAX, DIMENSION_SIGNATURE_MAX, Erreur,
    FORMATS_COLONNE, GENRES_BLOCS, JOURS_FR, LARGEUR_SIGNATURE_DEFAUT,
    LARGEUR_SIGNATURE_MM, LOGO_DEFAUT, LOGO_TAILLE_MM,
    MODELES_PAR_TYPE_MAX, MOIS_FR, PHOTOS_MAX, PIXELS_SIGNATURE_MAX,
    POLICES, POSITIONS_LOGO, RACINE, RESPONSABLE_DEFAUT, SERVICE_DEFAUT,
    SOCIETE_DEFAUT, TAILLE_LOGO_MAX, TAILLE_PHOTO_MAX,
    TAILLE_SIGNATURE_MAX, TAILLE_THEME_MAX, THEME_DEFAUT, VERSION_MODELE,
    _DIZAINES, _PREFIXES_DEFAUT, _UNITES, _VerrouFichier, _charger_base,
    _cle_registre, _decimal, _eclaircir, _ecrire_atomique,
    _ecrire_json_atomique, _exiger_accord_suppression, _lettres_moins_100,
    _lettres_moins_1000, _lire_json_magasin, _maintenant, _mettre_de_cote,
    _valeur_chemin, ajouter_mois, analyser_date, analyser_heure,
    arrondir_franc, assigner_identifiants, assurer_dossiers,
    calculer_devis, date_fr, dossier_documents, dossier_donnees, duree_fr,
    duree_minutes, duree_mois_texte, echeances, fin_contrat,
    formater_montant, formater_nombre, heure_fr, montant_en_lettres,
    nombre_en_lettres, preavis_limite)
from documents_themes import (  # noqa: E402
    _RE_COULEUR, _RE_PREFIXE, _accord_sam, _cache_signature,
    _chemin_signature_cachet, _copier_logo,
    _ecrire_reglages_signature_cachet, _images_demandees,
    _largeur_mm_signature, _libelle_signature, _lire_image_signature,
    _morceau_png, _placement_signature_cachet, _preuve_appli,
    _reglages_signature_cachet, _reserve_appli, _texte_sans_html_ni_chemin,
    _texte_valide, _valider_champ_bloc, _valider_groupe, analyser_logo,
    analyser_png_propre, chemin_reglages, dossier_signature_cachet,
    ecrire_reglages, enregistrer_logo, lire_logo, lire_reglages,
    reglages_defaut, signature_cachet_enregistrer,
    signature_cachet_largeur, signature_cachet_lire,
    signature_cachet_supprimer, valider_blocs, valider_logo_reglage,
    valider_modele, valider_reglages, valider_theme)
from documents_preparation import (  # noqa: E402
    _analyser_photo, _appareil_nom, _candidats_photo, _caracteristiques,
    _chemin_compteur, _client_nom, _compteur_de, _contact_client,
    _copier_photos_fiche, _date_ou_none, _heure_ou_none, _lire_annees,
    _lire_compteur_brut, _lire_photo, _liste_textes, _photos_declarees,
    _preparer_devis, _preparer_fiche_technique, _preparer_intervention,
    _preparer_rapport, _preparer_reunion, _preparer_visite,
    _prochain_libre, _produit_non_vide, _produit_prepare,
    _produits_prepares, _quantite_texte, _quantites_site, _rotation_exif,
    _texte, normaliser_donnees, prochain_numero, prochain_numero_devis,
    regler_prochain_numero, regler_prochain_numero_devis, reserver_numero,
    reserver_numero_devis, reserver_version, reserver_version_devis,
    retirer_vides)
from documents_contrats import (  # noqa: E402
    ANNEXES_CONTRAT, ETATS_CONTRAT, TYPES_EQUIPEMENTS, _ARTICLES,
    _ARTICLES_LOCATION, _ARTICLES_MAINTENANCE, _CHOIX_TEXTES,
    _LIBELLES_PAIEMENT, _PAS_PAIEMENT, _RE_CHAMP_ARTICLE, _RE_RENVOI,
    _articles_bruts, _choix_texte, _contexte_articles, _entier_champ,
    _equipements_lignes, _genre_paiement, _libelle_paiement, _lignes_prix,
    _partie_texte, _plan_echeances, _resoudre_articles, _texte_renvoi,
    _total_contrat, _types_contrat, _types_equipements)
from documents_contrats_controles import (  # noqa: E402
    _MOIS_COURTS, _avertissements_visites, _contrat_reserve,
    _dates_visites, _enrichir_donnees, _etat_contrat, _feries_agenda,
    _nombre_visites, _preparer_contrat, _preparer_contrat_location,
    _preparer_contrat_maintenance, _preparer_devis_contrat,
    _preparer_planning, _preparer_releve, _problemes_crochets, _sans_ids,
    _site_mois, valider_contrat, valider_planning)
from documents_types import (  # noqa: E402
    TYPES, _ACTIONS, _bloc, _bloc_annexe, _blocs_articles,
    _entete_titre_pied, _infos, _signatures, _tableau)
from documents_rendu import (  # noqa: E402
    _RE_CASE_AUTRE, _accessoires_resolus, _bloc_fiche, _cellule,
    _cellule_photo, _cellule_valeur, _images_html, _logo_effectif,
    _notre_case, _options_resolues, _paragraphe, _produits_resolus,
    _resoudre_gabarit, _sections_resolues, _segments_html, _table_html,
    couleur_etat, generer_html, grouper_rangees, ligne_entete, ligne_pied,
    lignes_entete, resoudre_blocs)
from documents_word import (  # noqa: E402
    _Docx, _hex, _pdf_une_page, _x, compter_pages_pdf, generer_docx,
    generer_pdf_document)
from documents_modeles import (  # noqa: E402
    _adapter_titre, _avertissements_candidat, _avertissements_modele,
    _avertissements_theme, _candidat_valide, _charge_candidat,
    _chemin_brouillon_editeur, _chemin_modele_ancien,
    _chemin_registre_modeles, _contraste, _ecrire_etat_applique,
    _elaguer_surcharges, _entree_appliquee, _etat_applique, _etat_editeur,
    _lire_brouillon_editeur, _lire_modele_ancien, _lire_registre_modeles,
    _modele_choisi, _modele_effectif, _modele_original,
    _problemes_renvois_modele, _reglages_candidat,
    _supprimer_brouillon_editeur, _transformation, _valider_entree_type,
    _valider_modele_nomme, _valider_types_modeles, lire_modele,
    modeles_apercu, modeles_brouillon_abandonner, modeles_brouillon_ecrire,
    modeles_dupliquer, modeles_lire, modeles_logo_choisir,
    modeles_renommer, modeles_retablir, modeles_supprimer,
    modeles_utiliser, modeles_valider)
from documents_suivi import (  # noqa: E402
    REUSSITES, STATUTS_CERTIFICATION, STATUTS_FORMATION, STATUTS_TRAVAIL,
    SUIVI_CHAMPS, SUIVI_DEFAUT, SUIVI_LIBELLES, _annee_ligne,
    _chemin_suivi, _ecrire_suivi, _html_suivi, _lignes_export_suivi,
    _lire_suivi, _valider_ligne_suivi, dossier_suivi, generer_excel_devis,
    generer_excel_planning, proposition_suivi, resume_suivi,
    suivi_apres_document, suivi_ecrire, suivi_exporter, suivi_lire,
    suivi_reglage, suivi_supprimer)
from documents_volet import (  # noqa: E402
    _CLES_TABLEAU_RENOMMEES, _COLONNES_CHOIX, _COLONNES_DATE,
    _COLONNES_SUPPLEMENTAIRES, _GENRES_CHAMP, _LISTES_TEXTE,
    _OPTIONS_TYPES_EQUIPEMENTS, _SOURCES_NON_SAISIES, _chemin_brouillon,
    _chemin_clients, _document_cree_chemin, _dossier_brouillons,
    _garder_numero_devis_supprime, _suivi_apres_suppression_document,
    _valider_client, apercu_donnees, brouillon_ecrire, brouillon_lire,
    brouillon_supprimer, brouillons_lister, client_ecrire,
    client_supprimer, clients_lister, document_miniature, document_ouvrir,
    document_supprimer, formulaire_document, liste_documents,
    memoriser_client, prix_a_verifier)
from documents_rapport import (  # noqa: E402
    _jour_ligne, _lignes_depuis_classeur, _lignes_semaine, _lundi_de,
    _periode_bilan, _periode_precedente, _statut_fiche, bilan,
    rapport_preparer, suivi_importer_accepter, suivi_importer_apercu)
from documents_produits import (  # noqa: E402
    PRIX_SITE, USAGES_SITE, _AnalyseurProduits, _MemeSite, _analyser_prix,
    _chemin_sites, _chercher_sur_site, _correspond, _hote, _lire_page,
    _valider_site, produit_ligne, produits_chercher, sites_ecrire,
    sites_lire)


# ── création d'un document (Word + PDF + JSON, même nom) ────────────────────
_CLES_INTERDITES = {"signature", "signatures", "cachet", "bon_pour_accord",
                    "bon_pour_accord_client"}
_CLES_TOTAUX_IA = {"total", "total_ht", "total_ttc", "montant_tva", "ttc",
                   "ht", "montant_en_lettres"}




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
