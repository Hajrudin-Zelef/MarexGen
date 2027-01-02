# Classe mère de Pont : les agents de SAM (lot 19-51, partie B).
# SAM est le chef, il seul parle à l'utilisateur. Ce fichier tient le
# pont entre SAM et le moteur (agents_moteur) : l'appel agents_lancer
# reconnu dans la garde (jamais exécuté), l'attente en mode Chat, le
# travail en arrière-plan en mode Agent, le tour qui annonce le
# résultat, le contrôle des chiffres, les messages non lus et les
# réglages. Les limites (places, délais, 4 par demande…) sont tenues
# par le moteur ; ici on tient les discussions : un résumé ne va
# jamais dans une autre discussion que la sienne, vérifié à chaque
# envoi.
#
# Interface pour l'écran (partie C) :
#   événements : agents_etat {groupe_id, session, titre, etat,
#     lignes[{agent, nom, titre, etat, duree_s, modele, fournisseur,
#     resume, sources, cout, raison}], ligne_forfait,
#     apres_messages, lance_le} (apres_messages = nombre de messages
#     de la discussion au lancement : le bloc reste à sa place),
#     agents_resultat_pret {session, groupe_id, titre, texte},
#     agents_info {session, groupe_id, genre, texte},
#     non_lus {session, nombre},
#     agents_correction {session, raison} (retirer la dernière
#     réponse affichée : la corrigée la remplace, jamais deux),
#     session_chargee.agents_blocs (blocs de la discussion, après
#     redémarrage aussi), tour_fin.meta.agents + agents_cout_total +
#     agents_cout_inconnu, tour_fin.notification_titre (notification
#     une fois, fenêtre pas au premier plan : Go décide),
#     list_sessions : chaque entrée porte non_lus.
#   commandes : agents_repondre_maintenant {groupe_id?},
#     agents_arreter {groupe_id?} (toujours permis, licence finie
#     comprise), agents_etat {session?} (blocs + groupe en cours),
#     fenetre_etat {premier_plan, page, discussion} et
#     discussion_lue {session} : l'écran signale fenêtre au premier
#     plan, page affichée (« chat » ou autre) et discussion ouverte ;
#     sans signal, on suppose fenêtre visible sur la discussion
#     active. settings_get rend en plus agents_defauts,
#     agents_limites et agents_monnaies (parametres.agents ne garde
#     que les changements de l'utilisateur).

import ast
import copy
import json
import os
import re
import sys
import threading
import time
import unicodedata
from decimal import Decimal, InvalidOperation

import agents_consignes
import agents_moteur
import agents_outils
import agents_reglages
from bridge_pont_commun import (agent_chat, bridge_joints, ecriture,
    identifiant_valide, masquer)

# Marque fixe du message interne qui annonce un résultat : l'écran
# n'en montre que « Résultat : titre » (libelleMessageUtilisateur),
# à la réouverture, dans l'historique et sur le téléphone aussi.
MARQUE_RESULTAT = "[RÉSULTAT AGENTS — "

_CHAMPS_APPEL = ("agent", "titre", "mission", "fichier",
                 "reponse_prevue", "preuves")


def _sans_accents(texte):
    decompose = unicodedata.normalize(
        "NFKD", str(texte or "").replace("’", "'").lower())
    return "".join(c for c in decompose
                   if not unicodedata.combining(c))


# ── demande claire de l'utilisateur (fonction pure) ─────────────────────────
# « utilise les agents », « lance l'agent prix », « fais vérifier » :
# oui. « agent commercial », « agent de sécurité », « agent
# antivirus » : non, ce ne sont pas les agents de SAM.
_PAS_NOS_AGENTS = (
    r"(?:commercial\w*|de securite|antivirus|immobilier\w*|"
    r"d'assurance|d'entretien|de nettoyage|de voyage|de transit|"
    r"economique|de police|secret|double|de change|de recouvrement)")
_NOMS_AGENTS = (
    r"(?:prix|acheteur|web|corpus|documents?|lecteur|logs?|reseau|"
    r"energie|copieurs?|scanners?|appels? d'offres|verificateur|"
    r"chercheur|analyste|ingenieur|technicien|specialiste)")
_RE_DEMANDE_AGENTS = re.compile(
    r"(?:utilise[rz]?|lance[rz]?|demande[rz]? a|fais travailler|"
    r"appelle[rz]?|active[rz]?)\s+"
    r"(?:moi\s+|nous\s+)?(?:les|des|tes|vos|un|une|l'|le|la|ton|votre)?\s*"
    r"agents?\b(?!\s+" + _PAS_NOS_AGENTS + r")"
    r"|lance[rz]?\s+l'agent\s+" + _NOMS_AGENTS + r"\b"
    r"|(?:avec|par|en utilisant)\s+(?:les|tes|vos)\s+agents\b"
    r"|agents?\s+en parallele\b"
    r"|plusieurs agents\b"
    r"|fais(?:-le|-la)?\s+verifier\b(?!.*\bpar\b)"
    r"|demande[rz]?\s+au\s+verificateur\b"
    r"|verifie[rz]?\s+avec\s+le\s+verificateur\b")


def demande_claire_agents(texte):
    """L'utilisateur demande-t-il clairement les agents de SAM ?"""
    return bool(_RE_DEMANDE_AGENTS.search(_sans_accents(texte)))


def controle_auto_requis(texte):
    """Devis, calcul d'énergie, appel d'offres, configuration réseau :
    le Vérificateur doit relire avant la réponse (partie 6). Fonction
    pure, prudente : dans le doute, rien."""
    t = _sans_accents(texte)
    if re.search(r"\b(?:devis|proforma|pro-forma)\b", t):
        return True
    if re.search(r"appel d'offres|dossier d'appel|repondre a l'appel", t):
        return True
    if re.search(r"configuration reseau|configur\w+\s+(?:le|un|du|des)?\s*"
                 r"(?:reseau|routeur|pare-feu|switch|mikrotik|cisco|"
                 r"ubiquiti|huawei)", t):
        return True
    if re.search(r"calcul\w*\s+(?:d'energie|d'autonomie|de puissance)|"
                 r"dimensionn\w+\s+(?:l'onduleur|le groupe|les batteries|"
                 r"l'installation|le solaire)|autonomie\s+(?:de\s+)?"
                 r"(?:l'onduleur|des batteries)", t):
        return True
    return False


# ── l'appel de SAM : un bloc, une seule chose, jamais exécuté ────────────────
def analyser_appel_agents(code, langage="python"):
    """None si le bloc ne parle pas des agents. Sinon
    {"demandes": [...]} ou {"erreur": phrase pour SAM}. Lecture par
    ast + literal_eval seulement : aucun code du modèle ne tourne,
    une liste piégée (variable, appel, f-string…) est refusée."""
    code = str(code or "")
    if "agents_lancer" not in code:
        return None
    if langage not in ("python", "py", ""):
        if re.search(r"(?m)^\s*agents_lancer\s*\(", code):
            return {"erreur": "Mets cet appel seul dans un bloc Python."}
        return None
    if len(code) > 200_000:
        return {"erreur": "Appel d'agents illisible : bloc trop long."}
    try:
        arbre = ast.parse(code)
    except SyntaxError:
        if re.search(r"agents_lancer\s*\(", code):
            return {"erreur": "Appel d'agents illisible : écris la forme "
                              "exacte agents_lancer([{...}])."}
        return None

    def est_appel(noeud):
        return (isinstance(noeud, ast.Call)
                and isinstance(noeud.func, ast.Name)
                and noeud.func.id == "agents_lancer")

    appels = [n for n in ast.walk(arbre) if est_appel(n)]
    if not appels:
        return None                     # le mot seul, pas un appel
    if len(arbre.body) != 1 or not isinstance(arbre.body[0], ast.Expr) \
            or not est_appel(arbre.body[0].value) or len(appels) != 1:
        return {"erreur": "Mets cet appel seul dans son bloc."}
    appel = arbre.body[0].value
    if len(appel.args) != 1 or appel.keywords:
        return {"erreur": "agents_lancer prend une seule liste de "
                          "demandes, rien d'autre."}
    if not isinstance(appel.args[0], ast.List):
        return {"erreur": "agents_lancer prend une liste : "
                          "agents_lancer([{...}, {...}])."}
    try:
        brut = ast.literal_eval(appel.args[0])
    except (ValueError, SyntaxError, MemoryError, RecursionError):
        return {"erreur": "Appel d'agents illisible : seulement des "
                          "textes entre guillemets dans la liste, "
                          "aucune variable ni calcul."}
    if not isinstance(brut, list) or not brut:
        return {"erreur": "Aucun agent à lancer : la liste est vide."}
    demandes = []
    verificateurs = 0
    for demande in brut:
        if not isinstance(demande, dict):
            return {"erreur": "Chaque demande d'agent est un dictionnaire "
                              "{\"agent\": ..., \"titre\": ..., "
                              "\"mission\": ...}."}
        inconnus = [c for c in demande if c not in _CHAMPS_APPEL]
        if inconnus:
            return {"erreur": "Champ inconnu dans l'appel d'agents : "
                              f"« {str(inconnus[0])[:40]} ». Champs permis : "
                              + ", ".join(_CHAMPS_APPEL) + "."}
        propre = {}
        for champ, valeur in demande.items():
            if not isinstance(valeur, str):
                return {"erreur": f"« {champ} » doit être un texte entre "
                                  "guillemets."}
            propre[champ] = valeur
        if not propre.get("agent", "").strip() \
                or not propre.get("mission", "").strip():
            return {"erreur": "Chaque demande d'agent porte « agent » et "
                              "« mission »."}
        if len(propre.get("titre", "")) > agents_moteur.TITRE_MAX:
            return {"erreur": f"Titre trop long : "
                              f"{agents_moteur.TITRE_MAX} caractères au plus."}
        if len(propre["mission"]) > agents_moteur.MISSION_MAX:
            return {"erreur": f"Mission trop longue : "
                              f"{agents_moteur.MISSION_MAX} caractères "
                              "au plus."}
        if len(propre.get("fichier", "")) > 1000:
            return {"erreur": "Chemin de fichier illisible."}
        for champ in ("reponse_prevue", "preuves"):
            if len(propre.get(champ, "")) > agents_moteur.PREUVES_MAX:
                return {"erreur": f"« {champ} » trop long : "
                                  f"{agents_moteur.PREUVES_MAX} caractères "
                                  "au plus."}
        if propre["agent"] == "verificateur":
            verificateurs += 1
            if not propre.get("reponse_prevue", "").strip() \
                    or not propre.get("preuves", "").strip():
                return {"erreur": "Pour le Vérificateur, donne "
                                  "« reponse_prevue » (ton brouillon "
                                  "complet) et « preuves » (les résumés "
                                  "et sources)."}
        elif propre.get("reponse_prevue") or propre.get("preuves"):
            return {"erreur": "« reponse_prevue » et « preuves » sont "
                              "pour le Vérificateur seulement."}
        demandes.append(propre)
    if verificateurs > 1:
        return {"erreur": "Un seul Vérificateur par appel."}
    return {"demandes": demandes}


# ── contrôle des chiffres (fonction pure, partie 8) ──────────────────────────
_MONNAIES = {
    "fcfa": "XOF", "f cfa": "XOF", "xof": "XOF", "francs cfa": "XOF",
    "eur": "EUR", "€": "EUR", "euros": "EUR", "euro": "EUR",
    "usd": "USD", "$": "USD", "dollars": "USD", "dollar": "USD",
    "gbp": "GBP", "£": "GBP", "chf": "CHF",
}
_EUR_XOF = Decimal("655.957")
# Nombre français : 1 250 000 / 1.250.000 / 1250000 / 1 250,50.
# Espaces insécables comprises (\s les couvre en Unicode).
_RE_NOMBRE = (r"\d{1,3}(?:[ \u00a0\u202f.]\d{3})+(?:,\d{1,2})?"
              r"|\d+(?:[.,]\d{1,2})?")
_RE_MONTANT = re.compile(
    r"(?P<nombre>" + _RE_NOMBRE + r")"
    r"(?P<mult>\s*(?:millions?|milliards?|milliers?)(?:\s+de)?)?"
    r"\s*(?P<monnaie>FCFA|F\s*CFA|XOF|francs?\s+CFA|EUR|€|euros?|"
    r"USD|\$|dollars?|GBP|£|CHF)(?!\w)",
    re.IGNORECASE)
_RE_MONTANT_AVANT = re.compile(
    r"(?P<monnaie>€|\$|£)\s*(?P<nombre>" + _RE_NOMBRE + r")")
_MOIS_NUM = {nom: i + 1 for i, nom in enumerate((
    "janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet",
    "aout", "septembre", "octobre", "novembre", "decembre"))}
_RE_DATE_NUM = re.compile(
    r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\b|\b(\d{4})-(\d{2})-(\d{2})\b")
_RE_DATE_TEXTE = re.compile(
    r"\b(\d{1,2})(?:er)?\s+(" + "|".join(_MOIS_NUM) + r")\s+(\d{4})\b")


def _valeur_nombre(texte):
    """« 1 250 000 » / « 1.250.000 » / « 1 250,50 » -> Decimal, ou None."""
    propre = re.sub(r"[\s\u00a0\u202f]", "", str(texte))
    if "," in propre:
        propre = propre.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+", propre):
        propre = propre.replace(".", "")
    try:
        return Decimal(propre)
    except InvalidOperation:
        return None


def _montants(texte):
    """[(valeur Decimal, monnaie, texte affiché)] d'un texte."""
    trouves = []
    for m in _RE_MONTANT.finditer(str(texte or "")):
        valeur = _valeur_nombre(m.group("nombre"))
        if valeur is None:
            continue
        mult = _sans_accents(m.group("mult") or "")
        if "milliard" in mult:
            valeur *= Decimal(1_000_000_000)
        elif "million" in mult:
            valeur *= Decimal(1_000_000)
        elif "millier" in mult:
            valeur *= Decimal(1_000)
        monnaie = _MONNAIES.get(
            re.sub(r"\s+", " ", _sans_accents(m.group("monnaie"))).strip())
        if monnaie:
            trouves.append((valeur, monnaie, m.group(0).strip()))
    for m in _RE_MONTANT_AVANT.finditer(str(texte or "")):
        valeur = _valeur_nombre(m.group("nombre"))
        if valeur is not None:
            trouves.append((valeur, _MONNAIES[m.group("monnaie")],
                            m.group(0).strip()))
    return trouves


def _dates(texte):
    """[(aaaa-mm-jj, texte affiché)] ; dates impossibles ignorées."""
    trouves = []
    for m in _RE_DATE_NUM.finditer(str(texte or "")):
        if m.group(1):
            jour, mois, annee = int(m.group(1)), int(m.group(2)), int(m.group(3))
        else:
            annee, mois, jour = int(m.group(4)), int(m.group(5)), int(m.group(6))
        if 1 <= jour <= 31 and 1 <= mois <= 12:
            trouves.append((f"{annee:04d}-{mois:02d}-{jour:02d}",
                            m.group(0)))
    for m in _RE_DATE_TEXTE.finditer(_sans_accents(texte)):
        jour, mois, annee = int(m.group(1)), _MOIS_NUM[m.group(2)], int(m.group(3))
        if 1 <= jour <= 31:
            trouves.append((f"{annee:04d}-{mois:02d}-{jour:02d}",
                            m.group(0)))
    return trouves


def ecarts_chiffres(reponse, preuves):
    """Montants (avec monnaie) et dates de la réponse absents des
    preuves et qui ne sont pas un total simple (somme, quantité ×
    prix) de montants connus. Dans le doute, rien n'est signalé :
    une fausse alerte coûte plus cher qu'un oubli."""
    connus = {}

    def noter(valeur, monnaie):
        connus.setdefault(monnaie, []).append(valeur)
        # Parité fixe : le même prix écrit dans l'autre monnaie est connu.
        if monnaie == "EUR":
            connus.setdefault("XOF", []).append(valeur * _EUR_XOF)
        elif monnaie == "XOF":
            connus.setdefault("EUR", []).append(valeur / _EUR_XOF)

    for texte in preuves or ():
        for valeur, monnaie, _ in _montants(texte):
            noter(valeur, monnaie)
    dates_connues = set()
    for texte in preuves or ():
        dates_connues.update(d for d, _ in _dates(texte))
    # Quantités connues : entiers des preuves et de la réponse.
    quantites = set()
    for texte in list(preuves or ()) + [reponse]:
        for brut in re.findall(r"(?<![\d.,])\d{1,6}(?![\d.,])",
                               str(texte or "")):
            quantites.add(int(brut))
    taux = {Decimal(t.replace(",", ".")) / 100 for texte in
            list(preuves or ()) + [reponse]
            for t in re.findall(r"(\d{1,2}(?:[.,]\d{1,2})?)\s*%", str(texte or ""))}
    a_voir = {}
    for valeur, monnaie, affiche in _montants(reponse):
        a_voir.setdefault((valeur, monnaie), affiche)
    # Une ligne expliquée (quantité × prix) sert à expliquer le total, même
    # écrit avant elle : on repasse tant qu'un montant s'explique.
    avance = True
    while a_voir and avance:
        avance = False
        for valeur, monnaie in list(a_voir):
            if _montant_explique(valeur, connus.get(monnaie, []),
                                 quantites, taux):
                del a_voir[(valeur, monnaie)]
                noter(valeur, monnaie)
                avance = True
    ecarts = list(a_voir.values())
    for date_iso, affiche in _dates(reponse):
        if date_iso not in dates_connues and affiche not in ecarts:
            ecarts.append(affiche)
    return ecarts[:8]


def _montant_explique(valeur, valeurs, quantites, taux=()):
    if not valeurs:
        return False
    # Taxe, remise ou marge dont le pourcentage est écrit.
    for t in taux:
        for connue in valeurs:
            for attendue in (connue * t, connue * (1 + t), connue * (1 - t)):
                if attendue and abs(valeur - attendue) <= abs(attendue) * Decimal("0.005"):
                    return True
    # Connu, ou arrondi proche d'un connu (doute : rien signaler).
    for connue in valeurs:
        if valeur == connue:
            return True
        if connue and abs(valeur - connue) <= abs(connue) * Decimal("0.005"):
            return True
    # Quantité × prix connu.
    for prix in valeurs:
        if prix > 0:
            quotient = valeur / prix
            if quotient == quotient.to_integral_value() \
                    and 2 <= quotient <= 100000 \
                    and int(quotient) in quantites:
                return True
    # Somme de montants connus (totaux de lignes) : sommes partielles
    # bornées, chaque montant compté autant de fois qu'il apparaît.
    sommes = {Decimal(0)}
    for connue in valeurs[:40]:
        nouvelles = {s + connue for s in sommes
                     if s + connue <= valeur * Decimal("1.005")}
        sommes |= nouvelles
        if len(sommes) > 20000:
            break
        if any(abs(valeur - s) <= abs(s) * Decimal("0.005")
               for s in sommes if s):
            return True
    return False


class PontAgents:
    """Le pont des agents. État en RAM sauf trois petits fichiers
    dans les données : agents_blocs.json (le bloc de chaque
    discussion, après redémarrage), agents_en_cours.json (le groupe
    en cours, pour le dire au retour si l'appli ferme),
    non_lus.json (pastilles ; jamais dans le fichier de la
    discussion, sauver change sa date et la lecture ferait remonter
    la discussion dans la liste)."""

    BLOCS_PAR_DISCUSSION = 30     # blocs gardés par discussion

    # ── état ────────────────────────────────────────────────────────────────
    def _agents_init(self):
        self.agents_verrou = threading.RLock()
        self.agents_groupes = {}          # groupe_id -> contexte
        self.agents_groupe_courant = None  # contexte du groupe en cours
        self.agents_en_attente = {}       # discussion -> [notes prêtes]
        self.agents_tour = None           # contexte du tour de SAM
        self.agents_attente = None        # groupe attendu sur place
        self.agents_tour_discret = False  # tour résultat autre discussion
        self.agents_discussion_ouverte = None  # vue à l'écran (discrèt)
        self.agents_fenetre = {"premier_plan": None, "page": None,
                               "discussion": None}
        self._non_lus = None              # chargé à la première lecture
        self._agents_blocs = None         # idem
        self._agents_disque = threading.Lock()  # agents et lecteur écrivent
        self._agents_couts = {}           # discussion -> coût à ajouter
        self._agents_notes_tour = []      # (texte injecté, note) de ce tour
        self._agents_retour = None        # groupe arrêté par fermeture
        moteur = self.injection.get("agents_moteur")
        if moteur is None:
            moteur = agents_moteur.MoteurAgents(
                appel_modele=self.injection.get("agents_appel_modele"),
                horloge=self.injection.get("agents_horloge")
                or time.monotonic,
                sur_evenement=self._agents_evenement_moteur)
        else:
            moteur.sur_evenement = self._agents_evenement_moteur
        self.agents_moteur = moteur
        # Groupe arrêté avec l'appli la fois d'avant : noté, dit au
        # retour (restaurer_session_ouverte), jamais relancé seul.
        try:
            with open(self._agents_fichier("agents_en_cours.json"),
                      encoding="utf-8") as f:
                retour = json.load(f)
            if isinstance(retour, dict) and retour.get("discussion_id"):
                self._agents_retour = retour
        except (OSError, ValueError):
            pass

    def _agents_preparer(self):
        if not hasattr(self, "agents_moteur"):
            self._agents_init()

    def _agents_fichier(self, nom):
        return os.path.join(self.dossier_app, nom)

    def _agents_ecrire_fichier(self, nom, objet):
        try:
            ecriture.ecrire_json(self._agents_fichier(nom), objet)
        except OSError as e:
            print(f"agents : {nom} non écrit ({type(e).__name__})",
                  file=sys.stderr)

    def _agents_effacer_fichier(self, nom):
        try:
            os.remove(self._agents_fichier(nom))
        except OSError:
            pass

    # ── réglages et consigne du chef ────────────────────────────────────────
    def agents_reglages_resolus(self):
        return agents_reglages.resoudre(self.parametres.get("agents"))

    def _agents_allumes(self, reglages=None):
        reglages = reglages or self.agents_reglages_resolus()
        if not reglages.get("actifs", True):
            return []
        return [reglages["agents"][a["id"]]
                for a in agents_consignes.AGENTS
                if reglages["agents"][a["id"]].get("actif", True)]

    def _agents_consigne_chef(self):
        """La consigne du chef, au même endroit à chaque tour. Absente
        si les agents sont éteints, pendant le résumé du matin ou une
        tâche à la souris, et en mode Chat « Seulement si je le
        demande » sans demande claire dans ce tour."""
        self._agents_preparer()
        if getattr(self, "tour_resume", False) \
                or getattr(self, "souris_tour", False) \
                or getattr(self, "synthese_en_cours", False):
            return ""
        reglages = self.agents_reglages_resolus()
        allumes = self._agents_allumes(reglages)
        if not allumes:
            return ""
        mode = (getattr(self, "mode_tour", None)
                or self.parametres.get("mode_agent") or "agent")
        if mode == "chat" and reglages.get("mode_chat") == "demande":
            tour = getattr(self, "agents_tour", None) or {}
            if not tour.get("demande_claire"):
                return ""
        # Une seule ligne, comme les autres consignes : le mode Chat
        # allégé la retire entière par son début « AGENTS : ».
        return agents_consignes.consigne_chef(allumes).replace("\n", " ")

    # ── contexte du tour de SAM ─────────────────────────────────────────────
    def _agents_tour_debut(self, texte, resume=False, contexte=None):
        """Prépare le contexte agents du tour ; rend le suffixe à
        ajouter au message envoyé au modèle (résumés déjà prêts pour
        cette discussion, donnés avec ce message), ou ""."""
        self._agents_preparer()
        contexte = dict(contexte or {})
        discussion = (self.session_active or {}).get("id", "")
        tour = {
            "discussion_id": contexte.get("discussion_id") or discussion,
            "demande": contexte.get("demande") or texte,
            "demande_claire": bool(contexte.get("demande_claire"))
            or demande_claire_agents(texte),
            "tour_resultat": bool(contexte.get("tour_resultat")),
            "deja_lances": int(contexte.get("deja_lances") or 0),
            "lances_ce_tour": 0,
            "blocs_agents": 0,
            "groupes": [],
            "resultats": list(contexte.get("resultats") or []),
            "preuves": list(contexte.get("preuves") or []),
            "controle_requis": bool(contexte.get("controle_requis")),
            "titre_resultat": contexte.get("titre_resultat") or "",
            "groupe_resultat_id": contexte.get("groupe_resultat_id"),
            "pending_consomme": [],
            "correction_chiffres": False,
            "correction_invente": False,
        }
        self.agents_tour = tour
        self._agents_reprendre_restes(tour["discussion_id"])
        if resume or tour["tour_resultat"]:
            return ""
        with self.agents_verrou:
            notes = self.agents_en_attente.pop(tour["discussion_id"], [])
        if not notes:
            return ""
        tour["pending_consomme"] = notes
        for note in notes:
            tour["resultats"].extend(note.get("resultats") or [])
            tour["preuves"].extend(note.get("preuves") or [])
            if note.get("controle_requis"):
                tour["controle_requis"] = True
        return ("\n\n[Pont — travail des agents déjà prêt pour cette "
                "discussion, tiens-en compte dans ta réponse :\n"
                + "\n".join(note["texte"] for note in notes) + "]")

    def _agents_reprendre_restes(self, discussion):
        """Ce que le tour d'avant a laissé : coût à ajouter, résumé jamais
        lu faute d'étape, attente abandonnée par un arrêt."""
        cout = self._agents_couts.pop(discussion, 0)
        session = self.session_active
        if cout and session is not None and session.get("id") == discussion:
            avant = session.get("compteur")
            avant = avant if isinstance(avant, dict) else {}
            session["compteur"] = {
                "tokens": int(avant.get("tokens") or 0),
                "cout": float(avant.get("cout") or 0) + cout}
        restes, self._agents_notes_tour = self._agents_notes_tour, []
        for texte, note in restes:
            if texte not in self.notes_en_attente:
                continue
            self.notes_en_attente.remove(texte)
            groupe = self.agents_groupes.get(note["groupe_id"])
            if groupe is not None and not groupe["fini"]:
                with self.agents_verrou:
                    self.agents_en_attente.setdefault(
                        groupe["discussion_id"], []).append(note)
        contexte, self.agents_attente = self.agents_attente, None
        if contexte is not None:        # sinon le prochain bloc la lirait
            self._agents_detacher(contexte)

    def _agents_detacher(self, contexte):
        """Plus personne n'attend sur place : le résultat s'annoncera."""
        with self.agents_verrou:
            contexte["attente"], contexte["detache"] = False, True
            contexte["annonce_file"] = False
            fini = contexte["fini"]
        if fini and contexte["etat"] != "arrete":
            self._agents_mettre_en_file(contexte)

    def _agents_retirer_suffixe(self, texte, suffixe):
        """Le suffixe interne ne reste ni à l'écran ni dans la
        discussion enregistrée (comme le contrôle d'action)."""
        if not suffixe or self.interpreter is None:
            return
        for m in getattr(self.interpreter, "messages", []) or []:
            if isinstance(m, dict) and m.get("role") == "user" \
                    and suffixe in str(m.get("content") or ""):
                m["content"] = str(m["content"]).replace(suffixe, "")
        if self.historique and isinstance(self.historique[-1], dict):
            self.historique[-1]["user"] = texte

    def _agents_discussion_existe(self, discussion_id):
        if not discussion_id:
            return False
        if (self.session_active or {}).get("id") == discussion_id:
            return True
        try:
            return self.sessions.lire(discussion_id) is not None
        except Exception:
            return False

    def _agents_fichiers_discussion(self):
        """Fichiers joints à la discussion + textes de l'utilisateur
        (pour vérifier un « fichier » de mission : joint, ou chemin
        déjà cité par l'utilisateur dans cette discussion)."""
        joints, textes = [], []
        messages = []
        if self.interpreter is not None:
            messages = getattr(self.interpreter, "messages", []) or []
        if not messages and self.session_active:
            messages = self.session_active.get("messages") or []
        for m in messages:
            if not isinstance(m, dict) or m.get("role") != "user":
                continue
            contenu = agent_chat.contenu_texte(m)
            if contenu.startswith(MARQUE_RESULTAT):
                continue                # écrit par l'appli, pas par lui
            textes.append(contenu)
            for chemin, dossier in bridge_joints.separer(contenu)[1]:
                if not dossier and chemin not in joints:
                    joints.append(chemin)
        return joints, textes

    @staticmethod
    def _agents_chemin_cite(chemin, textes):
        cible = str(chemin).replace("\\", "/").strip().strip("\"'")
        for texte in textes:
            if cible and cible in str(texte).replace("\\", "/"):
                return True
        return False

    # ── l'appel dans la garde ───────────────────────────────────────────────
    def _agents_garde(self, code, langage):
        """True si le bloc est pris en charge (appel d'agents, ou code
        pendant le tour discret) : substitution posée, jamais
        d'exécution, aucune carte. Appelé par garde_ecriture après
        les refus de sécurité, avant le calcul des effets."""
        self._agents_preparer()
        analyse = analyser_appel_agents(code, langage)
        if analyse is None:
            if self.agents_tour_discret:
                # Tour qui annonce un résultat dans une autre
                # discussion : aucun code, aucune carte. Si une action
                # est nécessaire, SAM la propose dans sa réponse.
                self._substituer(code, (
                    "Non exécuté : pendant ce tour, aucun code n'est "
                    "exécuté et aucune carte ne s'ouvre. Propose "
                    "l'action dans ta réponse si elle est nécessaire."))
                self._compter_execution()
                return True
            return False
        if self.agents_tour:
            self.agents_tour["blocs_agents"] += 1
        if "erreur" in analyse:
            self._substituer(code, analyse["erreur"]
                             + " Rien n'a été lancé.")
            self._compter_execution()
            return True
        demandes = analyse["demandes"]
        refus = self._agents_refus_lancement(demandes)
        if refus:
            self._substituer(code, refus)
            self._compter_execution()
            return True
        self._compter_execution()
        sortie = self._agents_lancer(demandes, code)
        self._substituer(code, sortie)
        return True

    def _agents_refus_lancement(self, demandes):
        """Refus avant tout effet, phrase claire pour SAM, ou ""."""
        if getattr(self, "tour_resume", False):
            return ("Aucun agent pendant le résumé du matin. "
                    "Réponds directement.")
        if getattr(self, "synthese_en_cours", False):
            return "Aucun agent pendant la synthèse d'arrêt."
        if getattr(self, "souris_tour", False):
            return ("Aucun agent pendant une tâche à la souris. "
                    "Fais-la toi-même.")
        refus = self.refus_licence("travail")
        if refus:
            return ("Aucun agent sans licence valable : " + refus
                    + " Dis-le simplement, n'invente pas de résultat.")
        tour = getattr(self, "agents_tour", None)
        if tour is None or not tour.get("discussion_id"):
            return ("Les agents ne se lancent que pendant un tour de "
                    "discussion. Rien n'a été lancé.")
        if self.agents_tour_discret and any(
                d["agent"] != "verificateur" for d in demandes):
            return ("Pendant ce tour, seul le Vérificateur peut être "
                    "appelé. Rien d'autre n'a été lancé.")
        # Fichier de mission : joint à la discussion, ou chemin déjà
        # cité par l'utilisateur dans cette discussion. Jamais un
        # chemin inventé, vérifié avant le moteur.
        joints, textes = self._agents_fichiers_discussion()
        for demande in demandes:
            fichier = demande.get("fichier")
            if fichier and fichier not in joints \
                    and not self._agents_chemin_cite(fichier, textes):
                return ("Fichier refusé : « " + masquer(fichier)[:200]
                        + " » n'est ni joint à cette discussion ni déjà "
                        "cité par l'utilisateur ici. Rien n'a été "
                        "lancé ; demande le fichier ou relance sans.")
        return ""

    def _agents_slots(self):
        etat = getattr(self, "etat", None)
        slots = list(getattr(etat, "slots", None)
                     or self.injection.get("slots") or ())
        fournisseur_sam = None
        chaine = getattr(etat, "chaine", None)
        try:
            vivants = list(chaine()) if callable(chaine) else slots
        except Exception:
            vivants = slots
        if vivants:
            fournisseur_sam = getattr(vivants[0], "fournisseur", None)
        fournisseurs_off = tuple(
            getattr(etat, "fournisseurs_off", None) or ())
        return slots, fournisseur_sam, fournisseurs_off

    def _agents_lancer(self, demandes, code):
        """Lance le groupe par le moteur ; rend la sortie lue par SAM
        tout de suite (arrière-plan), ou la sortie d'attente posée
        pour run_enveloppe (mode Chat, Vérificateur)."""
        tour = self.agents_tour
        mode = (getattr(self, "mode_tour", None)
                or self.parametres.get("mode_agent") or "agent")
        reglages = self.agents_reglages_resolus()
        slots, fournisseur_sam, fournisseurs_off = self._agents_slots()
        joints, _ = self._agents_fichiers_discussion()
        titre = demandes[0].get("titre") or reglages["agents"].get(
            demandes[0]["agent"], {}).get("nom", "Agents")
        if len(demandes) > 1:
            titre = (f"{len(demandes)} agents : " + ", ".join(
                d.get("titre") or d["agent"] for d in demandes))[:60]
        # Le titre est entre crochets dans la marque du message interne.
        titre = re.sub(r"\s+", " ", titre.replace("[", "(").replace("]", ")"))
        controle = controle_auto_requis(
            tour["demande"] + " " + " ".join(
                (d.get("titre") or "") + " " + d.get("mission", "")
                for d in demandes))
        noms_clients = self._noms_clients()

        def contexte_par_agent(demande, reglage):
            autorises = list(joints)
            if demande.get("fichier"):
                autorises.append(demande["fichier"])
            return agents_outils.ContexteOutils(
                demande["agent"], reglage["sources"],
                monnaie=reglages["monnaie"],
                fichiers_autorises=autorises,
                noms_clients=noms_clients,
                collectes_base=self.collectes_base(),
                corpus_base=self.corpus_base,
                dossier_documents=self.corpus_dossier(),
                dossier_collectes=self.collectes_dossier())

        self.agents_moteur.catalogue = getattr(
            self, "catalogue_openrouter", None)
        try:
            groupe = self.agents_moteur.lancer(
                demandes, reglages, slots,
                mode="chat" if mode == "chat" else "agent",
                fournisseur_sam=fournisseur_sam if mode != "chat" else None,
                fournisseurs_off=fournisseurs_off,
                discussion_id=tour["discussion_id"],
                titre_groupe=titre,
                demande_claire=tour["demande_claire"]
                or tour["tour_resultat"],
                tour_resultat=tour["tour_resultat"],
                deja_lances=tour["deja_lances"] + tour["lances_ce_tour"],
                fichiers_joints=joints,
                noms_clients=noms_clients,
                collectes_base=self.collectes_base(),
                corpus_base=self.corpus_base,
                contexte_par_agent=contexte_par_agent)
        except agents_moteur.ErreurAgents as e:
            return str(e) + " Rien n'a été lancé."
        except Exception as e:      # un plantage reste dans les agents
            print(f"agents : lancement impossible ({type(e).__name__})",
                  file=sys.stderr)
            return ("Les agents n'ont pas pu partir. Dis-le simplement "
                    "et continue sans eux, sans inventer de résultat.")
        attente = mode == "chat" or any(
            d["agent"] == "verificateur" for d in demandes)
        contexte = {
            "id": groupe.id, "groupe": groupe,
            "discussion_id": tour["discussion_id"], "titre": titre,
            "demande": tour["demande"],
            "demande_claire": tour["demande_claire"],
            "mode": mode, "attente": attente, "detache": False,
            "deja_avant": tour["deja_lances"] + tour["lances_ce_tour"],
            "total_apres": tour["deja_lances"]
            + tour["lances_ce_tour"] + len(demandes),
            "resultats": {}, "agents": [d["agent"] for d in demandes],
            "ordre": [f"{d['agent']}-{i}" for i, d in enumerate(demandes)],
            "ligne_forfait": None, "etat": "en_cours", "fini": False,
            # True tant que le lancement n'a pas décidé : SAM lit
            # sur place (attente, fini rapide) ou annonce en file.
            "annonce_file": True, "resultat_pret_emis": False,
            "supprimee": False, "arret_bouton": False, "epoche": 0,
            "controle_requis": controle, "cout_comptes": set(),
            "lance_le": time.time(),
            # Ancre dans la discussion : nombre de messages au
            # lancement, pour que le bloc reste à sa place.
            "apres_messages": len(
                getattr(self.interpreter, "messages", None) or []),
        }
        with self.agents_verrou:
            self.agents_groupes[groupe.id] = contexte
            self.agents_groupe_courant = contexte
            # Décision sous verrou : fini déjà (SAM lit ici) ou
            # attente = pas d'annonce en file ; sinon arrière-plan.
            contexte["annonce_file"] = attente or groupe.termine
        # Hors verrou : le moteur émet ses événements depuis ses fils,
        # qui prennent ce même verrou — émettre/persister dessous
        # interbloquerait avec l'état du groupe.
        # Le groupe a pu finir avant même ce rangement (agent très
        # rapide) : ses événements sont relus depuis le moteur.
        if groupe.termine:
            resultat = groupe.attendre(0)
            if resultat:
                # SAM lit les résultats dans la sortie de ce bloc :
                # pas de tour d'annonce en plus.
                contexte["annonce_file"] = True
                self._agents_groupe_fini(contexte, resultat)
        if not contexte["fini"]:
            # Les premiers événements du moteur ont pu arriver
            # avant ce rangement : bloc, fichier « en cours » et
            # premier état sont posés ici, quoi qu'il arrive.
            self._agents_persister_bloc(contexte)
            self._agents_ecrire_en_cours(contexte)
            self._agents_emettre_etat(contexte)
        tour["lances_ce_tour"] += len(demandes)
        tour["groupes"].append(groupe.id)
        if attente and not contexte["fini"]:
            self.agents_attente = contexte
            return ("[Pont : agents en cours, leur résultat arrive "
                    "dans cette sortie.]")
        if contexte["fini"]:
            # Fini avant même la sortie : SAM lit les résultats ici,
            # aucun tour d'annonce en plus.
            contexte["annonce_file"] = True
            return (self._agents_sortie_resultats(contexte)
                    + self._prendre_notes())
        noms = ", ".join(
            f"{reglages['agents'][d['agent']]['nom']} "
            f"({d.get('titre') or d['agent']})" for d in demandes)
        return (f"Agents lancés : {noms}. Dis-le en une phrase et "
                "continue. Leurs résultats arriveront tout seuls.")

    # ── attente sur place (mode Chat, Vérificateur) ─────────────────────────
    def _agents_attendre_sortie(self):
        """Appelé par run_enveloppe à la place de l'exécution : attend
        le groupe en regardant l'annulation, rend la sortie + les
        notes (message écrit pendant l'attente lu à la fin), ou None
        si aucun groupe n'est attendu."""
        contexte = getattr(self, "agents_attente", None)
        if contexte is None:
            return None
        self.agents_attente = None
        groupe = contexte["groupe"]
        annule = getattr(getattr(self, "etat", None), "annule", None)
        while not groupe.termine:
            if annule is not None and annule.is_set():
                if contexte["mode"] == "chat" \
                        or contexte["agents"] == ["verificateur"]:
                    # Un avis sur un brouillon abandonné ne sert à rien.
                    # Arrêter habituel en mode Chat : SAM et les
                    # agents qu'il attend.
                    groupe.arreter()
                else:
                    # Mode Agent : le tour de SAM seul s'arrête, le
                    # groupe continue et annoncera son résultat.
                    self._agents_detacher(contexte)
                    return ("Arrêt demandé : les agents continuent en "
                            "arrière-plan, leur résultat arrivera "
                            "tout seul." + self._prendre_notes())
            groupe.attendre(0.05)
        resultat = groupe.attendre(0) or {}
        self._agents_groupe_fini(contexte, resultat)
        contexte["annonce_file"] = True     # SAM lit ici, pas de tour en plus
        if resultat.get("etat") == "arrete":
            sortie = ("Agents arrêtés : aucun résultat. Dis-le "
                      "simplement et réponds avec ce que tu sais, "
                      "sans inventer.")
        else:
            sortie = self._agents_sortie_resultats(contexte)
        return sortie + self._prendre_notes()

    def _agents_sortie_resultats(self, contexte):
        # Résultats lus par SAM dans ce tour : méta, sources et
        # contrôle des chiffres les retrouvent ici.
        tour = getattr(self, "agents_tour", None)
        if tour and tour.get("discussion_id") \
                == contexte["discussion_id"]:
            connus = {(r.get("groupe_id"), r.get("cle"))
                      for r in tour["resultats"]}
            for agent_id in contexte["ordre"]:
                r = contexte["resultats"].get(agent_id)
                if r and (contexte["id"], agent_id) not in connus:
                    tour["resultats"].append(
                        {**r, "groupe_id": contexte["id"]})
                    tour["preuves"].append(r.get("resume") or "")
        lignes = ["[Résultats des agents — lis-les tous avant de "
                  "conclure, garde exactement les chiffres, prix, "
                  "dates et références, une information sans preuve "
                  "n'est pas un fait]"]
        if contexte.get("ligne_forfait"):
            lignes.append(contexte["ligne_forfait"])
        for agent_id in contexte["ordre"]:
            r = contexte["resultats"].get(agent_id)
            if r is None:
                continue
            lignes.append(self._agents_ligne_resultat(r))
        if "verificateur" in contexte["agents"]:
            lignes.append(
                "Fais les corrections GRAVES du Vérificateur avant ta "
                "réponse. Les mineures si c'est simple. Ce qui est "
                "« non vérifié », dis-le. Ne montre pas ton brouillon.")
        if contexte.get("etat") == "repondre_maintenant":
            lignes.append(
                "Réponds maintenant avec ce qui est prêt, et dis "
                "clairement ce qui manque.")
        return "\n".join(lignes)

    @staticmethod
    def _agents_ligne_resultat(r):
        etats = {"fini": "a fini", "pas_fini": "pas fini",
                 "echoue": "a échoué", "arrete": "arrêté"}
        tete = (f"- {r.get('nom') or r.get('agent')} — "
                f"{r.get('titre') or ''} "
                f"({etats.get(r.get('etat'), r.get('etat'))}, "
                f"{r.get('duree_s', 0):.0f} s)")
        corps = (r.get("resume") or "").strip()
        if r.get("etat") == "echoue" and r.get("raison"):
            corps = (corps + "\n" if corps else "") + r["raison"]
        sources = [s for s in r.get("sources") or []
                   if isinstance(s, dict) and s.get("url")]
        if sources:
            corps += "\nSources : " + " ; ".join(
                f"{s.get('titre') or s['url']} ({s['url']})"
                for s in sources[:6])
        return tete + (":\n" + corps if corps else "")

    # ── événements du moteur ────────────────────────────────────────────────
    def _agents_evenement_moteur(self, evenement):
        """Fil des agents : jamais de plantage du pont, jamais un
        résumé dans une autre discussion que la sienne."""
        try:
            self._agents_preparer()
            genre = evenement.get("type")
            groupe_id = evenement.get("groupe_id")
            discussion = evenement.get("discussion_id")
            with self.agents_verrou:
                contexte = self.agents_groupes.get(groupe_id)
            if contexte is None:
                # Groupe pas encore rangé (lancement en cours) ou
                # inconnu : l'état sera relu au rangement.
                return
            if discussion != contexte["discussion_id"]:
                return                  # jamais dans une autre discussion
            if contexte["supprimee"]:
                return                  # discussion supprimée : jeté
            if genre == "groupe_debut":
                self._agents_persister_bloc(contexte)
                self._agents_ecrire_en_cours(contexte)
                self._agents_emettre_etat(contexte)
            elif genre == "agent_etat":
                self._agents_emettre_etat(contexte)
            elif genre == "agent_resultat":
                resultat = evenement.get("resultat") or {}
                self._agents_noter_resultat(contexte, resultat)
            elif genre == "ligne_forfait":
                texte = str(evenement.get("texte") or "")
                if texte and not contexte.get("ligne_forfait"):
                    contexte["ligne_forfait"] = texte
                    self._agents_persister_bloc(contexte)
                    self.emettre({"name": "agents_info",
                                  "session": discussion,
                                  "groupe_id": groupe_id,
                                  "genre": "forfait", "texte": texte})
                    self._agents_emettre_etat(contexte)
            elif genre == "groupe_fin":
                self._agents_groupe_fini(
                    contexte, evenement.get("resultat") or {})
        except Exception as e:          # le pont ne casse pas l'agent
            print(f"agents : événement perdu ({type(e).__name__})",
                  file=sys.stderr)

    def _agents_noter_resultat(self, contexte, resultat):
        agent_id = resultat.get("cle")
        with self.agents_verrou:
            if not agent_id or agent_id in contexte["resultats"]:
                return
            contexte["resultats"][agent_id] = resultat
        if resultat.get("etat") == "echoue":
            # Trace au journal : nom et durée, jamais la mission ni
            # le résultat. Le plantage reste dans cet agent.
            print(f"agents : {resultat.get('nom') or agent_id} a "
                  f"échoué en {resultat.get('duree_s', 0):.0f} s",
                  file=sys.stderr, flush=True)
        self._agents_comptabiliser_cout(contexte, resultat)
        self._agents_persister_bloc(contexte)
        self._agents_emettre_etat(contexte)
        if contexte["fini"] or contexte["attente"]:
            return
        # Résumé prêt en arrière-plan : pendant un tour de SAM dans
        # la même discussion, il le lit à l'étape suivante ; sinon
        # aucun tour pour un résumé seul, il vient avec le prochain
        # message de l'utilisateur dans cette discussion.
        note = {"genre": "resume", "groupe_id": contexte["id"],
                "texte": self._agents_ligne_resultat(resultat),
                "resultats": [resultat],
                "preuves": [resultat.get("resume") or ""],
                "controle_requis": contexte["controle_requis"]}
        if self.tour_actif and not self.agents_tour_discret \
                and (self.session_active or {}).get("id") \
                == contexte["discussion_id"]:
            texte = ("\n[Pont — résumé d'agent prêt :\n" + note["texte"]
                     + "\nTiens-en compte à l'étape suivante.]")
            self._agents_notes_tour.append((texte, note))
            self.notes_en_attente.append(texte)
        else:
            with self.agents_verrou:
                self.agents_en_attente.setdefault(
                    contexte["discussion_id"], []).append(note)

    def _agents_groupe_fini(self, contexte, resultat):
        """Fin de groupe (une seule fois) : bloc, coût, annonce."""
        with self.agents_verrou:
            if contexte["fini"]:
                return
            # Résultats posés avant « fini » : le fil de SAM lit dès que
            # « fini » est vrai, le dernier résumé manquait sinon.
            for r in resultat.get("resultats") or []:
                contexte["resultats"].setdefault(r.get("cle"), r)
            contexte["etat"] = resultat.get("etat") or "fini"
            if resultat.get("ligne_forfait"):
                contexte["ligne_forfait"] = resultat["ligne_forfait"]
            contexte["fini"] = True
        for r in list(contexte["resultats"].values()):
            self._agents_comptabiliser_cout(contexte, r)
        if self.agents_groupe_courant is contexte:
            self.agents_groupe_courant = None
        self._agents_effacer_fichier("agents_en_cours.json")
        if contexte["supprimee"]:
            return                      # jeté, discussion non recréée
        self._agents_persister_bloc(contexte)
        self._agents_emettre_etat(contexte)
        # Les résumés seuls en attente de ce groupe sont remplacés
        # par le tour d'annonce (tous les résumés, même déjà lus).
        with self.agents_verrou:
            notes = self.agents_en_attente.get(
                contexte["discussion_id"], [])
            self.agents_en_attente[contexte["discussion_id"]] = [
                n for n in notes if n.get("groupe_id") != contexte["id"]]
        if contexte["etat"] == "arrete":
            if contexte["arret_bouton"]:
                self.emettre({"name": "agents_info",
                              "session": contexte["discussion_id"],
                              "groupe_id": contexte["id"],
                              "genre": "arretes",
                              "texte": "Agents arrêtés"})
                self._agents_note_sam(contexte, (
                    "les agents ont été arrêtés par l'utilisateur, "
                    "aucun résultat ne viendra."))
            return                      # aucun résultat annoncé
        if contexte["attente"] and not contexte["detache"]:
            return                      # SAM lit dans la sortie d'attente
        self._agents_mettre_en_file(contexte)

    def _agents_note_sam(self, contexte, texte):
        note = {"genre": "info", "groupe_id": contexte["id"],
                "texte": "[Pont : " + texte + "]",
                "resultats": [], "preuves": [],
                "controle_requis": False}
        if self.tour_actif and not self.agents_tour_discret \
                and (self.session_active or {}).get("id") \
                == contexte["discussion_id"]:
            self.notes_en_attente.append("\n" + note["texte"])
        elif self._agents_discussion_existe(contexte["discussion_id"]):
            with self.agents_verrou:
                self.agents_en_attente.setdefault(
                    contexte["discussion_id"], []).append(note)

    def _agents_mettre_en_file(self, contexte):
        """Groupe fini : tour d'annonce après le tour en cours et les
        messages déjà en attente. Il n'interrompt jamais."""
        with self.agents_verrou:
            if contexte["annonce_file"] or contexte["supprimee"]:
                return
            contexte["annonce_file"] = True
        if not self._agents_discussion_existe(
                contexte["discussion_id"]):
            return                      # supprimée : jeté
        with self.verrou_file:
            self.en_attente += 1
            self.file_tours.put(("agents_resultat", contexte["id"], None))

    # ── tour qui annonce le résultat ────────────────────────────────────────
    def faire_agents_resultat(self, groupe_id):
        contexte = self.agents_groupes.get(groupe_id)
        if contexte is None or contexte["supprimee"]:
            return
        discussion = contexte["discussion_id"]
        if not self._agents_discussion_existe(discussion):
            return                      # supprimée : pas recréée
        session = self.session_active
        if session is None or session.get("id") != discussion:
            session = self.sessions.lire(discussion)
            if session is None:
                return
        avant = self.session_active
        discret = avant is None or avant.get("id") != discussion
        # État du travail de la discussion ouverte : gardé et rendu
        # tel quel après le tour discret (accords compris).
        garde = {nom: getattr(self, nom) for nom in (
            "autorisation_session", "accords_travail", "refus_travail",
            "codes_refuses", "fichiers_crees", "creations_attendues",
            "etapes_reportees", "preaccords", "notes_en_attente",
            "messages_pendant_travail", "executions_suivi")}
        reglages = self.agents_reglages_resolus()
        verificateur = reglages["agents"].get("verificateur") or {}
        controle = bool(contexte["controle_requis"]
                        and contexte["mode"] == "agent"
                        and reglages.get("actifs", True)
                        and verificateur.get("actif", True)
                        and contexte["total_apres"]
                        < agents_moteur.AGENTS_PAR_DEMANDE_MAX
                        and "verificateur" not in contexte["agents"])
        preuves = [contexte["demande"]] + [
            (contexte["resultats"].get(a) or {}).get("resume") or ""
            for a in contexte["ordre"]]
        message = self._agents_message_resultat(contexte, controle)
        repondu = False
        self.agents_tour_discret = discret
        self.agents_discussion_ouverte = avant.get("id") if avant else None
        try:
            if discret or session is not self.session_active:
                self.activer_session(session)
            repondu = bool(self.faire_tour(message, None, agents_contexte={
                "discussion_id": discussion,
                "demande": contexte["demande"],
                "demande_claire": True,
                "tour_resultat": True,
                "deja_lances": contexte["total_apres"],
                "resultats": [contexte["resultats"][a]
                              for a in contexte["ordre"]
                              if a in contexte["resultats"]],
                "preuves": preuves,
                "controle_requis": controle,
                "titre_resultat": contexte["titre"],
                "groupe_resultat_id": contexte["id"],
            }))
        finally:
            if discret:
                # Retour à la discussion ouverte, avec ses accords ;
                # ses événements de session restent coupés (l'écran
                # la montre déjà).
                self.activer_session(avant or self.sessions.creer())
                for nom, valeur in garde.items():
                    setattr(self, nom, valeur)
            self.agents_tour_discret = False
            self.agents_discussion_ouverte = None
        if repondu and not contexte["resultat_pret_emis"]:
            contexte["resultat_pret_emis"] = True
            self.emettre({
                "name": "agents_resultat_pret", "session": discussion,
                "groupe_id": contexte["id"], "titre": contexte["titre"],
                "texte": f"Résultat prêt : {contexte['titre']}"})
        elif not repondu:
            # Tour arrêté ou en échec : les résumés attendent le
            # prochain message dans la discussion d'origine.
            self._agents_note_sam(contexte, (
                "le travail des agents « " + contexte["titre"]
                + " » est prêt mais n'a pas été annoncé :\n"
                + self._agents_sortie_resultats(contexte)))

    def _agents_message_resultat(self, contexte, controle):
        lignes = [
            f"{MARQUE_RESULTAT}{contexte['titre']}]",
            "Le travail des agents que tu as lancé est fini. "
            "Demande de départ de l'utilisateur :",
            contexte["demande"],
            "",
            "Tous les résumés, même ceux que tu as déjà lus :",
        ]
        if contexte.get("ligne_forfait"):
            lignes.append(contexte["ligne_forfait"])
        for agent_id in contexte["ordre"]:
            r = contexte["resultats"].get(agent_id)
            if r is not None:
                lignes.append(self._agents_ligne_resultat(r))
        lignes.append("")
        if contexte["etat"] == "repondre_maintenant":
            lignes.append(
                "L'utilisateur a demandé de répondre maintenant : "
                "réponds avec ce qui est prêt et dis clairement ce "
                "qui manque.")
        if controle:
            lignes.append(
                "Contrôle automatique : avant de répondre, appelle "
                "le Vérificateur seul, avec « reponse_prevue » (ton "
                "brouillon complet) et « preuves » (les résumés "
                "ci-dessus). Fais ses corrections GRAVES avant ta "
                "réponse finale. Ne montre pas le brouillon.")
        lignes.append(
            f"Réponds maintenant à l'utilisateur, en commençant par "
            f"« Résultat : {contexte['titre']} ». Tiens compte de ce "
            "qu'il a dit pendant ce temps. Une seule réponse, dans "
            "tes mots, la conclusion d'abord ; ne colle pas les "
            "résumés. Un agent pas fini ou en échec : dis-le "
            "simplement, sans inventer ce qui manque.")
        return "\n".join(lignes)

    # ── boutons ─────────────────────────────────────────────────────────────
    def _agents_groupe_bouton(self, commande):
        groupe_id = commande.get("groupe_id")
        with self.agents_verrou:
            if groupe_id:
                contexte = self.agents_groupes.get(str(groupe_id))
            else:
                contexte = self.agents_groupe_courant
        if contexte is None or contexte["fini"]:
            return None                 # tard : rien ne se passe
        return contexte

    def commande_agents_repondre_maintenant(self, commande):
        self._agents_preparer()
        contexte = self._agents_groupe_bouton(commande)
        if contexte is None:
            self.repondre(commande, deja_fini=True)
            return
        contexte["groupe"].repondre_maintenant()
        self.repondre(commande, groupe_id=contexte["id"],
                      session=contexte["discussion_id"])

    def commande_agents_arreter(self, commande):
        self._agents_preparer()
        contexte = self._agents_groupe_bouton(commande)
        if contexte is None:
            self.repondre(commande, deja_fini=True)
            return
        contexte["arret_bouton"] = True
        contexte["epoche"] += 1         # toute réponse tardive est jetée
        contexte["groupe"].arreter()
        self.repondre(commande, groupe_id=contexte["id"],
                      session=contexte["discussion_id"])

    def commande_agents_etat(self, commande):
        self._agents_preparer()
        session = str(commande.get("session")
                      or (self.session_active or {}).get("id") or "")
        courant = self.agents_groupe_courant
        self.repondre(
            commande, session=session,
            blocs=self._agents_blocs_discussion(session),
            groupe=(self._agents_bloc(courant)
                    if courant is not None
                    and courant["discussion_id"] == session else None))

    def _agents_stop(self):
        """Arrêter habituel : en mode Chat, les agents attendus
        s'arrêtent avec SAM ; en mode Agent, le groupe en
        arrière-plan a son propre bouton et continue."""
        self._agents_preparer()
        contexte = getattr(self, "agents_attente", None)
        if contexte is not None and contexte.get("mode") == "chat" \
                and not contexte["fini"]:
            contexte["groupe"].arreter()

    def _agents_discussion_supprimee(self, session_id):
        """Discussion supprimée pendant le travail : groupe arrêté,
        résultat jeté, pastille et blocs effacés. Pas recréée."""
        self._agents_preparer()
        with self.agents_verrou:
            contexte = self.agents_groupe_courant
            self.agents_en_attente.pop(session_id, None)
        if contexte is not None \
                and contexte["discussion_id"] == session_id \
                and not contexte["fini"]:
            contexte["supprimee"] = True
            contexte["epoche"] += 1
            contexte["groupe"].arreter()
            self._agents_effacer_fichier("agents_en_cours.json")
        self._non_lus_effacer(session_id)
        with self._agents_disque:
            blocs = self._agents_charger_blocs()
            if blocs.pop(session_id, None) is not None:
                self._agents_ecrire_fichier("agents_blocs.json", blocs)

    # ── bloc persistant et événement d'état ─────────────────────────────────
    def _agents_bloc(self, contexte):
        groupe = contexte["groupe"]
        etat_groupe = groupe.etat()
        lignes = []
        for ligne in etat_groupe["lignes"]:
            r = contexte["resultats"].get(ligne["cle"]) or {}
            lignes.append({
                **ligne,
                "resume": r.get("resume") or "",
                "sources": r.get("sources") or [],
                "cout": r.get("cout"),
                "raison": r.get("raison") or "",
            })
        return {"groupe_id": contexte["id"],
                "session": contexte["discussion_id"],
                "titre": contexte["titre"],
                "etat": contexte["etat"] if contexte["fini"]
                else "en_cours",
                "lignes": lignes,
                "ligne_forfait": contexte.get("ligne_forfait"),
                "apres_messages": contexte.get("apres_messages"),
                "lance_le": contexte.get("lance_le")}

    def _agents_ecrire_en_cours(self, contexte):
        self._agents_ecrire_fichier("agents_en_cours.json", {
            "groupe_id": contexte["id"],
            "discussion_id": contexte["discussion_id"],
            "titre": contexte["titre"],
            "agents": [{"agent": a} for a in contexte["agents"]]})

    def _agents_emettre_etat(self, contexte):
        if contexte["supprimee"]:
            return
        self.emettre({"name": "agents_etat",
                      **self._agents_bloc(contexte)})

    def _agents_charger_blocs(self):
        if self._agents_blocs is None:
            try:
                with open(self._agents_fichier("agents_blocs.json"),
                          encoding="utf-8") as f:
                    brut = json.load(f)
                self._agents_blocs = brut if isinstance(brut, dict) else {}
            except (OSError, ValueError):
                self._agents_blocs = {}
        return self._agents_blocs

    def _agents_blocs_discussion(self, session_id):
        with self._agents_disque:
            blocs = copy.deepcopy(self._agents_charger_blocs().get(session_id))
        blocs = [b for b in blocs if isinstance(b, dict)] \
            if isinstance(blocs, list) else []
        for bloc in blocs:
            # Appli fermée pendant le travail : sinon « travaille » et son
            # temps qui court resteraient pour toujours.
            if bloc.get("etat") == "en_cours" \
                    and bloc.get("groupe_id") not in self.agents_groupes:
                bloc["etat"] = "arrete"
                for ligne in bloc.get("lignes") or []:
                    if ligne.get("etat") in ("en_attente", "travaille"):
                        ligne["etat"] = "arrete"
        return blocs

    def _agents_persister_bloc(self, contexte):
        if contexte["supprimee"]:
            return
        # Le bloc prend le verrou du groupe : lu avant celui du disque.
        bloc = self._agents_bloc(contexte)
        with self._agents_disque:
            blocs = self._agents_charger_blocs()
            liste = [b for b in blocs.get(contexte["discussion_id"], [])
                     if isinstance(b, dict)
                     and b.get("groupe_id") != contexte["id"]]
            liste.append(bloc)
            blocs[contexte["discussion_id"]] = \
                liste[-self.BLOCS_PAR_DISCUSSION:]
            self._agents_ecrire_fichier("agents_blocs.json", blocs)

    # ── coût : discussion d'origine, jamais celle ouverte ───────────────────
    def _agents_comptabiliser_cout(self, contexte, resultat):
        agent_id = resultat.get("cle")
        with self.agents_verrou:
            if agent_id in contexte["cout_comptes"]:
                return
            contexte["cout_comptes"].add(agent_id)
        cout = resultat.get("cout")
        if not isinstance(cout, (int, float)) \
                or isinstance(cout, bool) or cout == 0:
            return                      # inconnu : jamais zéro inventé
        discussion = contexte["discussion_id"]
        self.depenses_total += cout
        self.depenses_sessions[discussion] = \
            self.depenses_sessions.get(discussion, 0.0) + cout
        # Ajouté au compteur au prochain tour de cette discussion, par le fil
        # des tours : écrire son fichier d'ici pourrait effacer une réponse.
        with self.agents_verrou:
            self._agents_couts[discussion] = \
                self._agents_couts.get(discussion, 0.0) + cout

    # ── retour après fermeture ──────────────────────────────────────────────
    def _agents_retour_fermeture(self):
        """Au retour : une ligne dans la discussion d'origine, SAM le
        sait au message suivant, rien n'est relancé tout seul."""
        self._agents_preparer()
        retour, self._agents_retour = self._agents_retour, None
        if not retour:
            return
        self._agents_effacer_fichier("agents_en_cours.json")
        discussion = retour.get("discussion_id")
        titre = str(retour.get("titre") or "travail des agents")[:60]
        if not self._agents_discussion_existe(discussion):
            return
        texte = (f"Les agents ont été arrêtés avec MarexGen : {titre}.")
        try:
            if (self.session_active or {}).get("id") == discussion:
                session = self.session_active
                ligne = {"role": "computer", "type": "console",
                         "format": "output", "content": texte}
                session.setdefault("messages", []).append(ligne)
                if self.interpreter is not None:
                    self.interpreter.messages.append(dict(ligne))
                self.sessions.sauver(session)
            else:
                session = self.sessions.lire(discussion)
                if session is not None:
                    session.setdefault("messages", []).append(
                        {"role": "computer", "type": "console",
                         "format": "output", "content": texte})
                    self.sessions.sauver(session)
        except Exception:
            pass
        self.emettre({"name": "agents_info", "session": discussion,
                      "groupe_id": retour.get("groupe_id"),
                      "genre": "fermeture", "texte": texte})
        with self.agents_verrou:
            self.agents_en_attente.setdefault(discussion, []).append({
                "genre": "fermeture", "groupe_id": retour.get("groupe_id"),
                "texte": "[Pont : " + texte + " Ne relance rien tout "
                         "seul ; dis-le si l'utilisateur en parle.]",
                "resultats": [], "preuves": [],
                "controle_requis": False})

    # ── méta du tour, sources, contrôle des chiffres ────────────────────────
    def _agents_preparer_meta(self, meta, reponse):
        """Temps, modèle et coût de chaque agent dans le volet
        « Données », total, inconnu dit inconnu ; liens des agents
        repris dans la réponse dans la ligne « Sources »."""
        tour = getattr(self, "agents_tour", None)
        if not tour or not tour.get("resultats"):
            return
        lignes, total, inconnu = [], 0.0, False
        for r in tour["resultats"]:
            cout = r.get("cout")
            if isinstance(cout, (int, float)) \
                    and not isinstance(cout, bool):
                total += cout
            else:
                inconnu = True
            lignes.append({
                "agent": r.get("agent"), "nom": r.get("nom"),
                "titre": r.get("titre"), "etat": r.get("etat"),
                "duree_s": r.get("duree_s"), "modele": r.get("modele"),
                "fournisseur": r.get("fournisseur"), "cout": cout})
        meta["agents"] = lignes
        meta["agents_cout_total"] = round(total, 5)
        meta["agents_cout_inconnu"] = inconnu
        sources = list(meta.get("sources") or [])
        connues = {s.get("url") for s in sources}
        for r in tour["resultats"]:
            # Liens cités dans le résumé de l'agent, en plus des
            # sources vues par ses outils.
            candidates = list(r.get("sources") or []) + [
                {"titre": "", "url": url.rstrip(").,;")}
                for url in re.findall(
                    r"https?://[^\s)>\]]+", r.get("resume") or "")]
            for s in candidates:
                if not isinstance(s, dict) or not s.get("url"):
                    continue
                reprise = s["url"] in (reponse or "") or (
                    s.get("titre") and s["titre"] in (reponse or ""))
                if reprise and s["url"] not in connues:
                    sources.append({"titre": str(s.get("titre") or "")[:200],
                                    "url": str(s["url"])[:600]})
                    connues.add(s["url"])
        if sources:
            meta["sources"] = sources[:6]

    def _agents_dit_lance_sans_fait(self, reponse):
        tour = getattr(self, "agents_tour", None)
        if not tour or tour.get("lances_ce_tour") \
                or tour.get("resultats") or tour.get("tour_resultat"):
            return False
        t = _sans_accents(reponse)
        return bool(re.search(
            r"agents?\s+(?:sont\s+)?(?:lances|en cours|au travail|"
            r"partis)|j'ai lance\s+(?:les|des|un|une|l')\s*agents?|"
            r"je lance\s+(?:les|des)\s+agents?\s*[.!]|"
            r"l'agent\s+\w+\s+(?:cherche|travaille|est lance)",
            t))

    def _agents_refaire_si_invente(self, texte, avant, messages_avant,
                                   epoque):
        """SAM dit qu'il a lancé des agents sans l'avoir fait : une
        seule reprise, l'ancienne réponse retirée de la mémoire et
        de l'écran (agents_correction), comme _refaire_si_invente."""
        tour = getattr(self, "agents_tour", None)
        if not tour or tour["correction_invente"] \
                or self.arret_raison is not None \
                or len(self.historique) != avant + 1 \
                or not self._agents_dit_lance_sans_fait(
                    self.historique[-1].get("agent")):
            return
        messages = self.interpreter.messages
        if len(messages) < messages_avant:
            return
        tour["correction_invente"] = True
        del messages[messages_avant:]
        self.historique.pop()
        self.emettre({"name": "agents_correction",
                      "session": tour["discussion_id"],
                      "raison": "agents_inventes"})
        if self.sortie is not None:
            self.sortie.ligne_propre(
                "  ↻ Aucun agent n'avait été lancé : je le fais "
                "vraiment, ou je le dis.")
        agent_chat.executer_tour(
            self.interpreter,
            texte + "\n\n[Contrôle de l'appli] Tu as dit que des "
            "agents étaient lancés, mais aucun appel agents_lancer "
            "n'a été fait. Écris maintenant le bloc agents_lancer "
            "si c'est nécessaire, sinon réponds sans prétendre "
            "qu'ils travaillent.",
            self.etat, self.sortie, self.voyant, self.historique)
        if self.epoque_tour != epoque:
            return
        self._agents_nettoyer_controle(messages_avant, texte)

    def _agents_controler_chiffres(self, texte, avant, messages_avant,
                                   epoque):
        """Prix, totaux, dates de la réponse contre les preuves :
        une seule demande de correction, pas de boucle."""
        tour = getattr(self, "agents_tour", None)
        if not tour or tour["correction_chiffres"] \
                or not tour.get("resultats") \
                or self.arret_raison is not None \
                or len(self.historique) != avant + 1:
            return
        reponse = str(self.historique[-1].get("agent") or "")
        preuves = [tour["demande"]] + list(tour["preuves"])
        for r in tour["resultats"]:
            preuves.append(r.get("resume") or "")
            for s in r.get("sources") or []:
                preuves.append(f"{s.get('titre') or ''} "
                               f"{s.get('url') or ''} "
                               f"{s.get('date') or ''}")
        # Sorties des outils du tour + date du jour : connus.
        messages = getattr(self.interpreter, "messages", []) or []
        for m in messages[messages_avant:]:
            if isinstance(m, dict) and (m.get("role") == "computer"
                                        or m.get("type") == "console"):
                preuves.append(agent_chat.contenu_texte(m))
        import datetime as _dt
        preuves.append(_dt.date.today().strftime("%d/%m/%Y"))
        ecarts = ecarts_chiffres(reponse, preuves)
        if not ecarts:
            return
        if self.executions_tour > tour["blocs_agents"]:
            # SAM a aussi agi (fichier, devis…) : refaire le tour le
            # referait. On prévient seulement.
            tour["correction_chiffres"] = True
            if self.sortie is not None:
                self.sortie.ligne_propre(
                    "  ⚠ À vérifier : pas trouvé dans les preuves : "
                    + ", ".join(ecarts) + ".")
            return
        if len(messages) < messages_avant:
            return
        tour["correction_chiffres"] = True
        del messages[messages_avant:]
        self.historique.pop()
        self.emettre({"name": "agents_correction",
                      "session": tour["discussion_id"],
                      "raison": "chiffres"})
        if self.sortie is not None:
            self.sortie.ligne_propre(
                "  ↻ Des valeurs n'étaient pas dans les preuves : "
                "je corrige.")
        agent_chat.executer_tour(
            self.interpreter,
            texte + "\n\n[Contrôle de l'appli] Ces valeurs ne sont "
            "pas dans les preuves : " + ", ".join(ecarts)
            + ". Corrige, ou dis comment tu les as calculées. "
            "Garde exactement les chiffres des résumés. N'appelle "
            "aucun agent. Résumés :\n" + "\n".join(
                self._agents_ligne_resultat(r)
                for r in tour["resultats"]),
            self.etat, self.sortie, self.voyant, self.historique)
        if self.epoque_tour != epoque:
            return
        self._agents_nettoyer_controle(messages_avant, texte)
        if len(self.historique) > avant:
            reste = ecarts_chiffres(
                str(self.historique[-1].get("agent") or ""), preuves)
            if reste and self.sortie is not None:
                self.sortie.ligne_propre(
                    "  ⚠ Attention : certaines valeurs ne sont "
                    "toujours pas dans les preuves : "
                    + ", ".join(reste) + ".")

    def _agents_nettoyer_controle(self, messages_avant, texte):
        messages = getattr(self.interpreter, "messages", []) or []
        for m in messages[messages_avant:]:
            if isinstance(m, dict) and m.get("role") == "user" \
                    and "[Contrôle de l'appli]" in str(
                        m.get("content") or ""):
                m["content"] = str(m["content"]).split(
                    "\n\n[Contrôle de l'appli]")[0]
        if self.historique and isinstance(self.historique[-1], dict):
            self.historique[-1]["user"] = texte

    def _agents_tour_fin(self, repondu):
        """Fin de tour : pastille non lu, notes non lues rendues si
        le tour n'a pas répondu, groupe attendu jamais lu annoncé."""
        tour = getattr(self, "agents_tour", None)
        if tour is None:
            return
        discussion = tour["discussion_id"]
        if repondu and discussion:
            self._non_lus_apres_reponse(discussion)
        elif tour.get("pending_consomme"):
            with self.agents_verrou:
                self.agents_en_attente.setdefault(discussion, [])[:0] = \
                    tour["pending_consomme"]
        # Groupe attendu sur place mais jamais lu (le bloc n'est pas
        # repassé par l'exécution) : il annonce son résultat comme
        # un groupe d'arrière-plan, rien n'est perdu.
        contexte, self.agents_attente = self.agents_attente, None
        if contexte is not None:
            self._agents_detacher(contexte)

    # ── messages non lus ────────────────────────────────────────────────────
    def _non_lus_charger(self):
        if self._non_lus is None:
            self._non_lus = {}
            try:
                with open(self._agents_fichier("non_lus.json"),
                          encoding="utf-8") as f:
                    brut = json.load(f)
                if isinstance(brut, dict):
                    for sid, nombre in brut.items():
                        if identifiant_valide(sid) \
                                and isinstance(nombre, int) \
                                and not isinstance(nombre, bool) \
                                and nombre > 0:
                            self._non_lus[sid] = min(nombre, 10000)
            except (OSError, ValueError):
                self._non_lus = {}      # abîmé ou absent : zéro partout
        return self._non_lus

    def _non_lus_ecrire(self):
        self._agents_ecrire_fichier(
            "non_lus.json",
            {sid: n for sid, n in self._non_lus_charger().items()
             if n > 0})

    def non_lus_nombre(self, session_id):
        self._agents_preparer()
        return self._non_lus_charger().get(session_id, 0)

    def _non_lus_poser(self, session_id, nombre):
        compteurs = self._non_lus_charger()
        avant = compteurs.get(session_id, 0)
        if nombre > 0:
            compteurs[session_id] = nombre
        else:
            compteurs.pop(session_id, None)
        if avant != nombre:
            self._non_lus_ecrire()
            self.emettre({"name": "non_lus", "session": session_id,
                          "nombre": nombre})

    def _non_lus_effacer(self, session_id):
        self._agents_preparer()
        self._non_lus_poser(session_id, 0)

    def _agents_est_lu(self, discussion_id):
        """Lu : discussion ouverte à l'écran, MarexGen au premier
        plan, page de discussion affichée. Sans signal de l'écran,
        on suppose la fenêtre visible sur la discussion active."""
        fenetre = self.agents_fenetre
        if fenetre.get("premier_plan") is False:
            return False
        if fenetre.get("page") not in (None, "", "chat", "discussion"):
            return False
        ouverte = fenetre.get("discussion")
        if ouverte is None:
            ouverte = self.agents_discussion_ouverte \
                if self.agents_tour_discret else \
                (self.session_active or {}).get("id")
        return ouverte == discussion_id

    def _non_lus_apres_reponse(self, discussion_id):
        """Toute réponse complète de SAM compte pour 1 si elle n'est
        pas lue ; lue, la pastille disparaît tout de suite."""
        if self._agents_est_lu(discussion_id):
            self._non_lus_poser(discussion_id, 0)
        else:
            self._non_lus_poser(
                discussion_id, self.non_lus_nombre(discussion_id) + 1)

    def commande_fenetre_etat(self, commande):
        """L'écran signale : premier_plan (bool), page (« chat » ou
        autre), discussion (id ouverte). Conditions de lecture
        remplies : la pastille de cette discussion disparaît."""
        self._agents_preparer()
        if isinstance(commande.get("premier_plan"), bool):
            self.agents_fenetre["premier_plan"] = \
                commande["premier_plan"]
        if isinstance(commande.get("page"), str):
            self.agents_fenetre["page"] = commande["page"]
        discussion = commande.get("discussion", commande.get("session"))
        if isinstance(discussion, str):
            # Vide (page neuve) : on se fie à la discussion du pont, pas à
            # celle d'avant, qui passerait pour lue.
            self.agents_fenetre["discussion"] = discussion or None
        ouverte = self.agents_fenetre.get("discussion")
        if ouverte and self._agents_est_lu(ouverte):
            self._non_lus_poser(ouverte, 0)
        self.repondre(commande)

    def commande_discussion_lue(self, commande):
        self._agents_preparer()
        session = str(commande.get("session")
                      or commande.get("discussion") or "")
        if identifiant_valide(session):
            self.agents_fenetre["discussion"] = session
            self._non_lus_poser(session, 0)
        self.repondre(commande, session=session, nombre=0)

    def _agents_discussion_ouverte(self, session_id):
        """Ouverture par l'utilisateur : lue, sauf fenêtre connue
        pas au premier plan (l'écran le signalera ensuite)."""
        self._agents_preparer()
        self.agents_fenetre["discussion"] = session_id
        if self.agents_fenetre.get("premier_plan") is not False \
                and self.agents_fenetre.get("page") in (
                    None, "", "chat", "discussion"):
            self._non_lus_poser(session_id, 0)

    def _agents_liste_sessions(self, entrees):
        """list_sessions : le nombre non lu avec chaque discussion,
        ordre inchangé."""
        self._agents_preparer()
        for entree in entrees:
            if isinstance(entree, dict):
                entree["non_lus"] = self.non_lus_nombre(
                    entree.get("id"))
        return entrees
