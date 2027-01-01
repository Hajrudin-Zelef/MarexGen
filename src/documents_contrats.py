# Lot 19-48 (découpage de documents.py) : contrats : types d'équipements, articles,
# contexte et résolution des articles. Code déplacé sans changement depuis
# documents.py ; ne pas importer documents ici (chargement en double).

import decimal
import re
from documents_base import (
    Erreur, _cle_registre, _decimal, ajouter_mois, arrondir_franc,
    calculer_devis, date_fr, duree_mois_texte, echeances, fin_contrat,
    formater_montant, montant_en_lettres, nombre_en_lettres,
    preavis_limite)
from documents_preparation import _appareil_nom, _client_nom, _texte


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
