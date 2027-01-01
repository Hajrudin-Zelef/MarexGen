# Partagé par bridge.py et les classes mères bridge_pont_*.py
# (lot 19-48 : déplacé de bridge.py sans changement). Un nouveau
# fichier n'importe jamais bridge : lancé comme programme, il
# s'appelle __main__ et serait chargé une deuxième fois.

import os
import shutil
import sys


# ``python src/bridge.py`` : agent_chat est à la racine du dépôt, pas dans src/.
RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

if RACINE not in sys.path:
    sys.path.insert(0, RACINE)

from cryptography.fernet import InvalidToken

import activation
import licence as module_licence
import agent_chat
import bridge_alias
import bridge_autorisations
import ecriture
from bridge_autorisations import (
    RAISON_ARTICLES, RAISON_MODIFICATION_FICHIER, RAISON_SIGNATURE, RAISON_SUPPRESSION_LISTE,
    analyser_action_sensible, commande_pc, demande_souris, geste_souris, phrase_souris, proposition_office, semble_ecriture)
from bridge_browse import consignes_browse as consignes_browse_navigateur
import bridge_fournisseurs
import bridge_joints
import bridge_raisonnement
from bridge_browse import statut_browse
from contenu_interdit import code_vers_contenu_interdit
from bridge_coffre import chiffrer_coffre
from bridge_events import SortieEvenements
from bridge_memoires import Memoires
from bridge_patches import appliquer_patches, fixer_garde, fixer_suivi_sortie
from bridge_securite import (code_touche_fichier_protege, detecter_secrets,
                             enregistrer_secret_connu,
                             hacher_mot_de_passe, masquer, masquer_profond,
                             verifier_mot_de_passe)
from bridge_protocol import decoder_ligne, encoder_ligne
from bridge_sessions import Sessions, _maintenant_iso, identifiant_valide, est_resume
from bridge_settings import CLES as CLES_PARAMETRES, MOTEURS_CONNUS
from bridge_settings import Parametres
from bridge_taches import Taches
import bridge_resume
import classeur
import corpus
import modules as modules_app
import outils
import page_securite
import souris
import recherche_spontanee
from fichiers import contient_carte_voix, extraire_chemins_cartes
from rappels import Rappels

# Lot 19-33 : valeurs d'origine d'agent_chat, reprises quand un réglage avancé
# revient à « automatique ». Un seuil jamais atteint = pas de compactage seul.
CONTEXTE_MAX_ORIGINE = agent_chat.CONTEXTE_MAX_UTILISE
TEMPERATURE_ORIGINE = agent_chat.TEMPERATURE
SEUIL_JAMAIS = 1e9

# ── portable (Task 2) : redirection AppData via env, backend inchangé ──
# MAREXGEN_DATA : racine des données (sessions/mémoires/paramètres/mémoire).
# MAREXGEN_COFFRE : chemin du coffre explicite (prioritaire sur la base).
# Absents ou vides → défauts CWD historiques (dev). Le patch de
# agent_chat.COFFRE/FICHIER_MEMOIRE se fait à l'exécution (même pattern que
# bridge_patches), jamais dans agent_chat.py.
ENV_DONNEES = "MAREXGEN_DATA"
ENV_COFFRE = "MAREXGEN_COFFRE"


def base_donnees():
    """Racine des données (env) ou None (défauts CWD, dev)."""
    base = os.environ.get(ENV_DONNEES, "").strip()
    return base or None


ENV_APP = "MAREXGEN_APP"


def dossier_app():
    """Dossier des données des lots 8 à 12 (systeme/, taches.json, corpus,
    rappels…) : posé par l'app Go (MAREXGEN_APP, absolu) ; repli = base
    portable, sinon ``data`` du répertoire de travail (dev), en absolu."""
    dossier = os.environ.get(ENV_APP, "").strip()
    return os.path.abspath(dossier or base_donnees() or "data")


# Mode Chat : au-delà, SAM répond sans le corpus plutôt que faire attendre.
DELAI_CORPUS_CHAT = 5.0
MOTS_SANS_RECHERCHE = frozenset(
    "bonjour bonsoir salut coucou merci beaucoup bien pour avec dans que qui "
    "quoi est-ce les des une mon mes ton tes son ses toi moi vous nous sam "
    "oui non aller vas ça cela cette ces peux veux fais faire dis donne "
    "comment pourquoi quand sur pas plus très aussi alors donc continue "
    "explique encore suite cordialement journée soirée nuit bonne".split())


def noter_accord_signature(nom="accord"):
    """Lot 18-2 F : preuve de l'accord donné sur la carte, consommée par
    documents.py pour UN document. Sans elle, le document sort non signé,
    quelle que soit la façon dont le code est écrit."""
    dossier = os.path.join(dossier_app(), "documents", "signature-cachet")
    try:
        os.makedirs(dossier, exist_ok=True)
        with open(os.path.join(dossier, nom), "w", encoding="ascii") as f:
            f.write("1")
    except OSError:
        pass                            # pas de preuve : pas de signature


def noter_accord_suppression():
    """Lot 18-2 G : preuve de l'accord donné sur la carte, consommée par
    suppression.py pour UNE suppression. Sans elle, rien n'est supprimé,
    quelle que soit la façon dont le code est écrit."""
    dossier = os.path.join(dossier_app(), "documents")
    try:
        os.makedirs(dossier, exist_ok=True)
        with open(os.path.join(dossier, "accord-suppression"), "w",
                  encoding="ascii") as f:
            f.write("1")
    except OSError:
        pass                            # pas de preuve : pas de suppression


def noter_accord_modification(proposition, hash_):
    """Lot 18-3 A : preuve de l'accord (carte « Modifier ce fichier ? »
    cliquée dans l'appli, ou volet accepté ici), consommée par
    fichiers_office.py pour UNE modification. Sans elle, rien n'est
    modifié, Godmode compris."""
    import json as _json
    dossier = os.path.join(dossier_app(), "documents")
    if not hash_:                       # SAM n'envoie que le numéro
        try:
            with open(os.path.join(dossier, "propositions-fichiers",
                                   f"{proposition}.json"),
                      encoding="utf-8") as f:
                hash_ = str(_json.load(f)["hash"])
        except (OSError, ValueError, KeyError, TypeError):
            return
    try:
        os.makedirs(dossier, exist_ok=True)
        with open(os.path.join(
                dossier, f"accord-modification-{proposition}.json"),
                "w", encoding="utf-8") as f:
            _json.dump({"hash": hash_}, f)
    except OSError:
        pass                            # pas de preuve : pas de modification


def noter_accord_page_valider(cible, dossier=None):
    """Lot 19-5 : preuve de l'accord donné sur la carte pour UN bouton
    (payer, commander, envoyer…), lue et effacée par le service page."""
    try:
        page_securite.ecrire_preuve_valider(cible, donnees=dossier or dossier_app())
    except OSError:
        pass                            # pas de preuve : pas de validation


def accord_modification_present(proposition):
    """La carte a déjà été acceptée dans l'appli : pas de deuxième volet."""
    chemin = os.path.join(dossier_app(), "documents",
                          f"accord-modification-{proposition}.json")
    return os.path.isfile(chemin)


def chemin_coffre_explicite():
    """Chemin du coffre (env) ou None."""
    chemin = os.environ.get(ENV_COFFRE, "").strip()
    return chemin or None


DOSSIER_SKILLS = os.path.join(RACINE, ".agent", "skills")


def skills_disponibles():
    """Noms des skills réels (dossier avec un SKILL.md) — liste blanche de
    ``skills_actifs``. ``None`` si le dossier est INCONNU (OSError : verrou
    transitoire Windows) : ne jamais confondre avec ``[]`` (dossier vide), sous
    peine d'effacer les skills actifs à la première écriture d'une autre clé."""
    try:
        noms = os.listdir(DOSSIER_SKILLS)
    except OSError:
        return None
    return sorted(
        nom for nom in noms
        if os.path.isfile(os.path.join(DOSSIER_SKILLS, nom, "SKILL.md"))
    )


def lire_competences():
    """T11 : [{nom, description}] depuis ``.agent/skills/*/SKILL.md`` — la
    description vient du frontmatter ``description:`` (repli : première ligne
    non vide). Dossier illisible → []."""
    try:
        noms = os.listdir(DOSSIER_SKILLS)
    except OSError:
        return []
    competences = []
    for nom in sorted(noms):
        chemin = os.path.join(DOSSIER_SKILLS, nom, "SKILL.md")
        if not os.path.isfile(chemin):
            continue
        try:
            with open(chemin, encoding="utf-8") as f:
                contenu = f.read()
        except (OSError, ValueError):
            continue
        competences.append({"nom": nom, "description": _description_skill(contenu)})
    return competences


def _description_skill(contenu):
    """Frontmatter ``description:`` (indenté ou non, guillemets retirés) sinon
    première ligne."""
    import re
    lignes = contenu.splitlines()
    if lignes and lignes[0].strip() == "---":
        for ligne in lignes[1:]:
            if ligne.strip() == "---":
                break
            m = re.match(r"\s*description\s*:\s*(.*)", ligne)
            if m:
                return m.group(1).strip().strip("\"'")
    for ligne in lignes:
        texte = ligne.strip()
        if texte and texte != "---":
            return texte
    return ""


# Budget souvenirs en mode compact (T19) : ~250 tokens, souvenirs récents gardés.
SOUVENIRS_MAX_CHARS = 800

# Navigateurs cibles (T18) : chromium = Chromium embarqué de Playwright via
# navigateur.py (comportement actuel, déjà visible headless=False) ;
# chrome/edge = navigateur installé, piloté en headless=False pour que
# l'utilisateur voie la recherche (SAM ne scrape jamais en code aveugle).
# Les canaux exacts vivent dans bridge_browse.CANAUX (consigne Browse-1).
NAVIGATEURS = ("chromium", "chrome", "edge")


def navigateurs_disponibles():
    """T18 : navigateurs réellement lançables — chromium seulement si le
    module est allumé et Chromium téléchargé (lot 19-6) ; chrome/edge si
    installés (Windows : chemins standards, sinon PATH)."""
    dispos = ["chromium"] if modules_app.chromium_utilisable() else []
    if os.name == "nt":
        programmes = os.environ.get("ProgramFiles", "C:\\Program Files")
        chemins = {
            "chrome": [os.path.join(programmes, "Google", "Chrome", "Application", "chrome.exe")],
            "edge": [os.path.join(programmes, "Microsoft", "Edge", "Application", "msedge.exe"),
                     os.path.join(os.environ.get("ProgramFiles(x86)", "C:\\Program Files (x86)"),
                                        "Microsoft", "Edge", "Application", "msedge.exe")],
        }
        for nom, candidats in chemins.items():
            if any(os.path.isfile(c) for c in candidats) or shutil.which(
                    "chrome" if nom == "chrome" else "msedge"):
                dispos.append(nom)
    else:
        if shutil.which("google-chrome") or shutil.which("chrome"):
            dispos.append("chrome")
        if shutil.which("microsoft-edge") or shutil.which("msedge"):
            dispos.append("edge")
    return sorted(dispos, key=NAVIGATEURS.index)
