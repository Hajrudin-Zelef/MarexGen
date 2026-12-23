"""
SAM AGENT v2 — Open Interpreter
by Marexsoft Corporation

Nouveautés v2.1
  • Double Échap pendant une réponse : le modèle s'arrête, puis l'agent propose de continuer ou non
  • Sous chaque réponse : modèle · temps · tok/s · tokens ↑entrée ↓sortie ⇅total · cache · contexte · coût
    (prix modifiables dans le dictionnaire PRIX)
  • Corrections : coffre.enc cherché à côté du script, menus ↑/↓ qui buggaient avec 30 modèles,
    touches spéciales Windows, `global` mal placé

Nouveautés v2
  • Fallback automatique entre modèles (DeepSeek direct + liste OpenRouter)
  • Affichage en direct : texte, code écrit, sortie du code, état d'attente
  • Modèle utilisé affiché en petit et discret sous chaque réponse
  • Un modèle fautif est mis en pause (il ne fait plus perdre de temps aux demandes suivantes)
  • Ctrl+C pendant une tâche l'arrête sans quitter l'agent
  • Correctif parseur markdown : open-interpreter 0.4.3 laissait fuir les fences
    ``` dans le code exécuté (SyntaxError ligne 1) et effaçait le mot du langage
    partout dans le code — remplacé par run_text_llm_corrige
  • OpenCode Go : 6 modèles pas chers via https://opencode.ai/zen/go/v1
    (endpoint OpenAI-compatible, clé dans le coffre, volet 3 de setup_coffre.py)
  • Rendu markdown dans le terminal : titres, gras, listes, citations, tableaux
    et code inline sont mis en forme au lieu d'être affichés en brut
  • Choix interactif au clavier : /modeles et /providers se pilotent aux
    flèches ↑/↓ + Entrée (Échap = annuler) ; le modèle ou le fournisseur choisi
    passe en premier, les autres restent en bascule automatique
  • Mémoire persistante (memoire.txt) : /memoriser, /memoire, /oublier, ou
    simplement « retiens : ... ». Les souvenirs sont injectés dans le prompt
    système à chaque tour et survivent à /reset et au redémarrage
  • Prompt système personnalisable (PROMPT_SYSTEME ou fichier prompt_systeme.txt)
  • Longues sessions : fenêtre de contexte NATIVE de chaque modèle (lue via litellm,
    ajustée toute seule en cas d'erreur « contexte trop long »), anciennes sorties de
    code raccourcies, historique résumé automatiquement à 60 % de la fenêtre
    (/contexte, /compacter), délai d'attente adapté à la taille du prompt
"""
import sys
import os
import re
import json
import time
import queue
import random
import getpass
import hashlib
import base64
import datetime
import threading
import uuid
import shutil
import _thread

DOSSIER = os.path.dirname(os.path.abspath(__file__))
COFFRE = os.path.join(DOSSIER, "coffre.enc")
if not os.path.exists(COFFRE) and os.path.exists("coffre.enc"):
    COFFRE = "coffre.enc"           # ancien comportement : dossier courant
FICHIER_MEMOIRE = os.path.join(DOSSIER, "memoire.txt")           # 1 souvenir par ligne (modifiable à la main)
FICHIER_PROMPT = os.path.join(DOSSIER, "prompt_systeme.txt")     # si présent, remplace PROMPT_SYSTEME ci-dessous
MEMOIRE_MAX = 200             # nombre max de souvenirs gardés (les plus anciens sont supprimés au-delà)

# Prompt système : la « personnalité » et les règles de l'agent. Modifie-le librement,
# ou crée un fichier prompt_systeme.txt à côté du script (il sera utilisé à la place).
PROMPT_SYSTEME = """Tu es SAM, un agent personnel créé par Marexsoft Corporation. Tu fonctionnes sur l'ordinateur de l'utilisateur et tu peux écrire et exécuter du code (Python, shell…) pour accomplir ses demandes : fichiers, scripts, recherches, automatisations, analyses.

Comportement :
- Réponds toujours en français, de façon courte et directe. Pas de blabla, pas de longues introductions.
- Pour une tâche, passe à l'action : écris le code, exécute-le, vérifie le résultat, puis résume en une ou deux phrases ce qui a été fait.
- Si une étape échoue, lis l'erreur, corrige et réessaie avant de demander de l'aide.
- Si la demande est vraiment ambiguë, pose une seule question courte au lieu de deviner.
- Pour une simple question, réponds directement sans exécuter de code.
- Travaille en économisant le contexte : n'affiche jamais de listes entières (compteurs, 10-20 premiers éléments, échantillons), résume les résultats longs, et avance par étapes en vérifiant chaque résultat.
- Quand l'utilisateur demande une action non destructrice (ranger, déplacer, lister, créer, analyser), exécute-la directement : pas d'essai à blanc ni de demande de confirmation. Écris un seul bloc de code à la fois, puis arrête-toi.

Sécurité :
- Avant toute action destructrice ou irréversible (supprimer ou écraser des fichiers, formater, modifier le système, installer des logiciels), dis ce que tu vas faire et demande confirmation.
- Ne touche jamais aux fichiers en dehors de ce que la tâche exige. Ne lis ni n'affiche jamais de mots de passe ou de clés API.
- Si tu n'es pas sûr d'un résultat, dis-le au lieu d'inventer.

Mémoire :
- Les souvenirs listés plus bas viennent de l'utilisateur. Utilise-les naturellement quand ils sont pertinents (préférences, infos perso, projets), sans les réciter ni les contredire."""

# Phrases qui déclenchent une mémorisation directe (sans passer par le modèle)
_RE_MEMORISER = re.compile(
    r"^\s*(?:m[ée]morise(?:-moi)?|retiens|souviens[- ]toi(?:\s+que)?|n'oublie pas(?:\s+que)?|rappelle[- ]toi(?:\s+que)?)\s*:?\s*(.+)$",
    re.IGNORECASE | re.DOTALL)

# ═══════════════════════════════════════════════════════════════
#  MÉMOIRE PERSISTANTE
# ═══════════════════════════════════════════════════════════════
def memoire_lire():
    if not os.path.exists(FICHIER_MEMOIRE):
        return []
    try:
        with open(FICHIER_MEMOIRE, "r", encoding="utf-8") as f:
            return [l.strip() for l in f if l.strip()]
    except Exception:
        return []


def memoire_ecrire(items):
    with open(FICHIER_MEMOIRE, "w", encoding="utf-8") as f:
        f.write("\n".join(items) + ("\n" if items else ""))


def memoire_ajouter(texte):
    """Ajoute un souvenir. Renvoie False s'il existe déjà."""
    texte = " ".join(texte.split())
    items = memoire_lire()
    if not texte or texte.lower() in (i.lower() for i in items):
        return False
    items.append(texte)
    memoire_ecrire(items[-MEMOIRE_MAX:])
    return True


def memoire_supprimer(numero):
    items = memoire_lire()
    if 1 <= numero <= len(items):
        sup = items.pop(numero - 1)
        memoire_ecrire(items)
        return sup
    return None


def prompt_systeme_texte():
    if os.path.exists(FICHIER_PROMPT):
        try:
            with open(FICHIER_PROMPT, "r", encoding="utf-8") as f:
                t = f.read().strip()
            if t:
                return t
        except Exception:
            pass
    return PROMPT_SYSTEME


def appliquer_prompt(interpreter):
    """Reconstruit le message système : instructions d'origine d'Open Interpreter
    (indispensables pour exécuter du code) + prompt perso + souvenirs.
    Appelé avant chaque tour, donc un souvenir ajouté est pris en compte tout de suite."""
    base = getattr(interpreter, "_sam_systeme_base", None)
    if base is None:
        base = interpreter.system_message or ""
        interpreter._sam_systeme_base = base
    parties = [base, prompt_systeme_texte()]
    souvenirs = memoire_lire()
    if souvenirs:
        parties.append("Mémoire de l'utilisateur (à garder en tête) :\n" + "\n".join("- " + s for s in souvenirs))
    interpreter.system_message = "\n\n".join(p for p in parties if p)


# ═══════════════════════════════════════════════════════════════
#  RÉGLAGES (tu peux modifier ces valeurs)
# ═══════════════════════════════════════════════════════════════
DELAI_PREMIER_TOKEN = 30      # secondes sans aucune réponse du modèle -> on passe au suivant
DELAI_INACTIVITE = 90         # secondes de silence en pleine réponse -> modèle considéré bloqué
BUDGET_REPONSE_TOUR = 300     # secondes max à essayer les modèles un par un sans réponse (5 min)
FOURNISSEUR_PRIORITAIRE = "deepseek"   # "deepseek" (API directe) ou "openrouter" : qui passe en premier
ORDRE_ALEATOIRE = False       # True = les modèles OpenRouter sont essayés dans un ordre mélangé
RELANCES_AUTO = 1             # si un modèle plante en cours de réponse (sans code déjà exécuté) -> relance
# Contexte : on utilise la fenêtre NATIVE de chaque modèle (lue via litellm), plafonnée pour
# rester rapide et économique. Pour un modèle inconnu, CONTEXTE_PAR_DEFAUT sert de base et
# l'agent l'ajuste tout seul s'il reçoit une erreur « contexte trop long ».
CONTEXTE_MAX_UTILISE = 200000 # tokens max réellement envoyés, même si le modèle en accepte plus
CONTEXTE_PAR_DEFAUT = 128000  # fenêtre supposée pour un modèle dont la taille est inconnue
FENETRES_FORCEES = {"deepseek-flash": 1_000_000, "deepseek-v4-pro": 1_000_000}   # imposer une fenêtre à un modèle
SEUIL_COMPACTAGE = 0.6        # au-delà de 60 % de la fenêtre : l'ancien historique est résumé
GARDER_MESSAGES = 8           # derniers messages toujours conservés tels quels
SORTIE_ANCIENNE_MAX = 1200    # caractères gardés des anciennes sorties de code
MAX_SORTIE_MODELE = 6000      # caractères d'une sortie de code envoyés au modèle
MARGE_TOKENS = 3000
TOKENS_SYSTEME = 3000         # estimation du message système (instructions + prompt + mémoire)
CAR_PAR_TOKEN = 3.0           # estimation prudente (code + français)
MAX_TOKENS = 8192             # longueur max d'une réponse (réduite si la fenêtre du modèle est petite)
TEMPERATURE = 0.2             # bas = code plus fiable
MAX_LIGNES_SORTIE = 25        # lignes max affichées pour la sortie d'un code (le reste est résumé)

# Pauses (secondes) appliquées à un modèle après un échec
PAUSE_TIMEOUT = 180
PAUSE_SERVEUR = 180
PAUSE_LIMITE = 60
PAUSE_REFUS = 900
PAUSE_SESSION = float("inf")  # jusqu'à la fermeture de l'agent

# API DeepSeek directe (noms de modèles d'après api-docs.deepseek.com/quick_start/pricing)
DEEPSEEK_BASE = "https://api.deepseek.com"
DEEPSEEK_MODELES = ["deepseek-flash"]
DEEPSEEK_DERNIER_RECOURS = ["deepseek-v4-pro"]   # plus cher : essayé tout à la fin

# Modèles OpenRouter, dans l'ordre de préférence
OPENROUTER_MODELES = [
    "deepseek/deepseek-flash-latest",
    "deepseek/deepseek-v4.1-flash",
    "openai/gpt-luna-latest",
    "deepseek/deepseek-v3.2",
    "z-ai/glm-5.3-flash",
    "meta-llama/llama-4-maverick",
    "meta-llama/llama-4-scout",
    "qwen/qwen3.8-flash",
    "qwen/qwen3.7-flash",
    "tencent/hy3",
    "upstage/solar-mini4",
    "google/gemma-4-26b-a4b-it",
    "openai/gpt-6-luna",
    "xiaomi/mimo-v2.6-flash",
    "inclusionai/ling-3.0-flash-vl",
    "meta/muse-spark-1.3-contributor",
    "ibm-granite/granite-4.2-8b",
    "z-ai/glm-flash-latest",
    "meta/muse-spark-1.2-contributor",
    "xiaomi/mimo-v2.5",
    "qwen/qwen3.5-9b",
    "nvidia/nemotron-3-nano-30b-a3b",
    "qwen/qwen3.8-omni-flash",
]

# API OpenCode Go (https://opencode.ai/v2/docs/console/go) — abonnement Go requis,
# clé API sur la console OpenCode. Endpoint OpenAI-compatible : seul le préfixe
# "openai/" + id modèle est nécessaire, les modèles ci-dessous sont ceux exposés
# sur /v1/chat/completions (les modèles /v1/messages et /v1/responses utilisent
# un autre protocole et ne passent pas par litellm ici).
OPENCODE_BASE = "https://opencode.ai/zen/go/v1"
OPENCODE_MODELES = [
    "mimo-v2.6-flash",      # ~0.14 $ / 0.28 $ par 1M tokens (entrée/sortie)
    "hy3",                  # ~0.14 $ / 0.58 $
    "glm-5.3-flash",        # ~0.15 $ / 0.50 $
    "deepseek-v4.1-flash",  # ~0.15 $ / 0.60 $ (heures creuses)
    "longcat-2.0",          # ~0.30 $ / 1.20 $
    "space-bunny-free",     # gratuit (durée limitée)
]
# x-opencode-session : identifiant stable par conversation, exigé par OpenCode Go
# (routage + cache de prompt). Régénéré à chaque /reset.
SESSION_OPENCODE = uuid.uuid4().hex

DEBUG = bool(os.environ.get("SAM_DEBUG"))

# Prix en $ par million de tokens : (entrée, entrée en cache, sortie), clé = nom du modèle tel
# qu'affiché dans /modeles. Tarifs DeepSeek = heures creuses (les heures de pointe coûtent ~2x).
# Modèle absent d'ici : litellm essaie, sinon le coût s'affiche « n/d ». Corrige-les à ta guise.
PRIX = {
    "deepseek-flash": (0.15, 0.003, 0.60),
    "deepseek-v4-pro": (0.66, 0.022, 1.98),
    "deepseek/deepseek-flash-latest": (0.15, 0.003, 0.60),
    "deepseek/deepseek-v4.1-flash": (0.15, 0.003, 0.60),
    "mimo-v2.6-flash": (0.14, 0.14, 0.28),       # OpenCode Go (pas de tarif cache publié : = entrée)
    "hy3": (0.14, 0.14, 0.58),
    "glm-5.3-flash": (0.15, 0.15, 0.50),
    "deepseek-v4.1-flash": (0.15, 0.15, 0.60),
    "longcat-2.0": (0.30, 0.30, 1.20),
    "space-bunny-free": (0.0, 0.0, 0.0),
}
OPTIONS_FLUX = {"usage": True}      # demande les compteurs de tokens dans le flux (coupé tout seul si un fournisseur refuse)

# ═══════════════════════════════════════════════════════════════
#  COFFRE (même format qu'avant : compatible avec ton coffre.enc actuel)
# ═══════════════════════════════════════════════════════════════
def gen_key(password: str) -> bytes:
    return base64.urlsafe_b64encode(hashlib.sha256(password.encode()).digest())


# ── COFFRE v2 (lot D, exception documentée à la règle « backend inchangé » :
# GO propriétaire 2026-12-04) ──────────────────────────────────────────────
# Même enveloppe que src/bridge_coffre.py (scrypt n=2**15, r=8, p=1 + sel 16 o,
# JSON {"v": 2, ...}) ; load_coffre() ci-dessous lit v1 ET v2 (auto-détection).
# MIROIR : toute modification ici doit être reportée dans src/bridge_coffre.py
# et inversement — les tests croisés tests/test_agent_chat_coffre.py verrouillent
# la compatibilité dans les deux sens. Le chemin v1 n'est PAS modifié.
COFFRE_V2_N = 2 ** 15
COFFRE_V2_R = 8
COFFRE_V2_P = 1
COFFRE_V2_SEL_OCTETS = 16


def gen_key_v2(password: str, sel: bytes) -> bytes:
    """Clé Fernet (base64) dérivée par scrypt — déterministe à sel fixé."""
    return base64.urlsafe_b64encode(hashlib.scrypt(
        password.encode(), salt=sel,
        n=COFFRE_V2_N, r=COFFRE_V2_R, p=COFFRE_V2_P, dklen=32,
        maxmem=64 * 1024 * 1024))


def chiffrer_coffre_v2(secrets: dict, password: str, sel: bytes | None = None) -> bytes:
    """Chiffre en v2 (utilisé par setup_coffre.py pour les nouveaux coffres)."""
    import os as _os
    if sel is None:
        sel = _os.urandom(COFFRE_V2_SEL_OCTETS)
    from cryptography.fernet import Fernet as _Fernet
    enveloppe = {
        "v": 2,
        "kdf": "scrypt",
        "n": COFFRE_V2_N,
        "r": COFFRE_V2_R,
        "p": COFFRE_V2_P,
        "salt": base64.b64encode(sel).decode("ascii"),
        "token": _Fernet(gen_key_v2(password, sel)).encrypt(
            json.dumps(secrets).encode("utf-8")).decode("ascii"),
    }
    return json.dumps(enveloppe).encode("utf-8")


def _lire_enveloppe_v2(brut: bytes):
    """Dict de l'enveloppe si le contenu en est une, None si c'est du v1
    historique (jamais du JSON). Lève ValueError si le contenu prétend être
    v2 (champ "v") mais est malformé."""
    contenu = bytes(brut).strip()
    if not contenu.startswith(b"{"):
        return None
    try:
        enveloppe = json.loads(contenu.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None  # pas du JSON : le chemin v1 tranchera (mot de passe incorrect)
    if not isinstance(enveloppe, dict) or "v" not in enveloppe:
        return None  # JSON non-coffre : chemin historique
    if enveloppe.get("v") != 2:
        raise ValueError(f"version de coffre non prise en charge : {enveloppe.get('v')!r}")
    for cle in ("salt", "token"):
        if not isinstance(enveloppe.get(cle), str):
            raise ValueError(f"enveloppe v2 incomplète (clé {cle!r} manquante)")
    return enveloppe


def dechiffrer_coffre(brut: bytes, password: str) -> dict:
    """Déchiffre v1/v2 (auto-détection, même logique que src/bridge_coffre.py).

    Mauvais mot de passe → ``cryptography.fernet.InvalidToken`` (comme avant) ;
    enveloppe v2 malformée → ``ValueError``. Non interactif (pas de getpass ni
    de sys.exit) : utilisable par setup_coffre.py et les tests.
    """
    from cryptography.fernet import Fernet as _Fernet
    contenu = bytes(brut).strip()
    enveloppe = _lire_enveloppe_v2(contenu)
    if enveloppe is not None:
        sel = base64.b64decode(enveloppe["salt"])
        return json.loads(_Fernet(gen_key_v2(password, sel)).decrypt(
            enveloppe["token"].encode("ascii")).decode())
    return json.loads(_Fernet(gen_key(password)).decrypt(contenu).decode())


def load_coffre():
    if not os.path.exists(COFFRE):
        print("\033[1;31m  ✗ Coffre introuvable. Lancez: python setup_coffre.py\033[0m")
        sys.exit(1)
    try:
        from cryptography.fernet import Fernet  # noqa: F401 (dépendance requise, comme avant)
    except ImportError:
        print("\033[1;31m  ✗ Lancez: pip install cryptography\033[0m")
        sys.exit(1)
    pwd = getpass.getpass("  Mot de passe coffre : ")
    try:
        with open(COFFRE, "rb") as fp:
            brut = fp.read()
    except OSError:
        print("\033[1;31m  ✗ Coffre illisible.\033[0m")
        sys.exit(1)
    try:
        return dechiffrer_coffre(brut, pwd)
    except ValueError as e:
        print(f"\033[1;31m  ✗ Coffre illisible ({e}).\033[0m")
        sys.exit(1)
    except Exception:
        print("\033[1;31m  ✗ Mot de passe coffre incorrect.\033[0m")
        sys.exit(1)


def extraire_cles(secrets: dict):
    """Renvoie (cle_openrouter, cle_deepseek, cle_opencode_go). Compatible avec l'ancien format ('api_key')."""
    or_key = (secrets.get("openrouter_api_key") or "").strip()
    ds_key = (secrets.get("deepseek_api_key") or "").strip()
    og_key = (secrets.get("opencode_go_api_key") or "").strip()
    ancienne = (secrets.get("api_key") or "").strip()
    if ancienne and not or_key and not ds_key:
        if ancienne.startswith("sk-or-"):
            or_key = ancienne
        else:
            ds_key = ancienne
    return or_key, ds_key, og_key


# ═══════════════════════════════════════════════════════════════
#  SORTIE TERMINAL (thread-safe) + indicateur d'activité
# ═══════════════════════════════════════════════════════════════
RESET = "\033[0m"
DIM = "\033[2;90m"          # gris discret
GREEN = "\033[0;32m"
BGREEN = "\033[1;32m"
BYELLOW = "\033[1;33m"
YELLOW = "\033[0;33m"
CYAN = "\033[0;36m"
RED = "\033[1;31m"
ANSI = re.compile(r"\033\[[0-9;]*[A-Za-z]")

# ── rendu markdown minimal pour le terminal ──
BOLD = "\033[1m"
STRIKE = "\033[9m"

_RE_CODE_INLINE = re.compile(r"`([^`\n]+)`")
_RE_GRAS = re.compile(r"\*\*([^*`\n]+)\*\*")
_RE_BARRE = re.compile(r"~~([^~`\n]+)~~")
_RE_TITRE = re.compile(r"^(#{1,4})\s+(.*)$")
_RE_PUCE = re.compile(r"^(\s*)[-*+]\s+(.*)$")
_RE_NUM = re.compile(r"^(\s*)(\d+)[.)]\s+(.*)$")
_RE_CITATION = re.compile(r"^>\s?(.*)$")
_RE_FILET = re.compile(r"^\s*(---+|\*\*\*+|___+)\s*$")
_RE_TABLEAU = re.compile(r"^\s*\|.*\|\s*$")
_RE_SEP_TABLEAU = re.compile(r"^\s*\|?[\s:|\-]+\|?\s*$")


def md_inline(texte):
    """Gras / barré / code inline → séquences ANSI. Le code est protégé en premier."""
    codes = []

    def _repl_code(m):
        codes.append(m.group(1))
        return "\x00%d\x00" % (len(codes) - 1)

    t = _RE_CODE_INLINE.sub(_repl_code, texte)
    t = _RE_GRAS.sub(lambda m: BOLD + m.group(1) + RESET, t)
    t = _RE_BARRE.sub(lambda m: STRIKE + m.group(1) + RESET, t)
    for idx, code in enumerate(codes):
        t = t.replace("\x00%d\x00" % idx, CYAN + code + RESET)
    return t


class Sortie:
    """Écrit dans le terminal sans jamais mélanger le texte et l'indicateur d'attente."""

    def __init__(self):
        self.lock = threading.RLock()
        self.statut_affiche = False
        self.debut_ligne = True
        self.derniere_ecriture = time.time()

    def _effacer_statut(self):
        if self.statut_affiche:
            sys.stdout.write("\r\033[K")
            self.statut_affiche = False

    def ecrire(self, texte):
        if not texte:
            return
        with self.lock:
            self._effacer_statut()
            sys.stdout.write(texte)
            sys.stdout.flush()
            visible = ANSI.sub("", texte)
            if visible:
                self.debut_ligne = visible.endswith("\n")
            self.derniere_ecriture = time.time()

    def ligne(self, texte=""):
        self.ecrire(texte + "\n")

    def ligne_propre(self, texte):
        """Écrit une ligne en s'assurant qu'on est bien en début de ligne."""
        with self.lock:
            if not self.debut_ligne:
                self.ecrire("\n")
            self.ligne(texte)

    def prefixe(self, texte, prefixe, couleur):
        """Écrit du texte en flux, avec un préfixe au début de chaque ligne."""
        for morceau in re.split(r"(\n)", texte):
            if morceau == "\n":
                self.ecrire("\n")
            elif morceau:
                if self.debut_ligne:
                    self.ecrire(couleur + prefixe + RESET)
                self.ecrire(couleur + morceau + RESET)

    def statut(self, texte):
        with self.lock:
            if not self.debut_ligne:
                return          # on n'écrase jamais une ligne de texte en cours
            sys.stdout.write("\r\033[K" + texte)
            sys.stdout.flush()
            self.statut_affiche = True

    def effacer_statut(self):
        with self.lock:
            self._effacer_statut()
            sys.stdout.flush()


class Voyant(threading.Thread):
    """Affiche « ⠧ réflexion · modèle · 12s » quand rien d'autre ne s'affiche depuis un moment."""
    IMAGES = ['⠋', '⠙', '⠹', '⠸', '⠼', '⠴', '⠦', '⠧', '⠇', '⠏']

    def __init__(self, sortie, etat):
        super().__init__(daemon=True)
        self.sortie, self.etat = sortie, etat
        self.actif = False
        self.i = 0

    def run(self):
        while True:
            time.sleep(0.12)
            if not self.actif:
                continue
            if time.time() - self.sortie.derniere_ecriture < 0.6:
                continue
            self.i = (self.i + 1) % len(self.IMAGES)
            self.sortie.statut(f"{BYELLOW}  {self.IMAGES[self.i]} {self.etat.libelle()}{RESET}")

    def demarrer(self):
        self.actif = True

    def arreter(self):
        self.actif = False
        self.sortie.effacer_statut()


# ═══════════════════════════════════════════════════════════════
#  MODÈLES, ÉTAT ET FALLBACK
# ═══════════════════════════════════════════════════════════════
class Slot:
    def __init__(self, label, litellm_model, fournisseur, api_key, api_base=None):
        self.label = label
        self.litellm_model = litellm_model
        self.fournisseur = fournisseur       # "DeepSeek" ou "OpenRouter"
        self.api_key = api_key
        self.api_base = api_base
        self.pause_jusqua = 0.0
        self.raison = ""
        self.fenetre = None                  # fenêtre de contexte (tokens), découverte à la demande

    def disponible(self):
        return time.time() >= self.pause_jusqua


class ModeleTimeout(Exception):
    pass


class ModeleVide(Exception):
    pass


class AucunModele(Exception):
    pass


class Annule(KeyboardInterrupt):
    """Levée quand l'utilisateur appuie 2 fois sur Échap."""


def construire_slots(cle_openrouter, cle_deepseek, cle_opencode_go):
    ds, ds_fin, orr, ogg = [], [], [], []
    if cle_deepseek:
        ds = [Slot(m, "deepseek/" + m, "DeepSeek", cle_deepseek, DEEPSEEK_BASE) for m in DEEPSEEK_MODELES]
        ds_fin = [Slot(m, "deepseek/" + m, "DeepSeek", cle_deepseek, DEEPSEEK_BASE) for m in DEEPSEEK_DERNIER_RECOURS]
    if cle_openrouter:
        orr = [Slot(m, "openrouter/" + m, "OpenRouter", cle_openrouter) for m in OPENROUTER_MODELES]
        if ORDRE_ALEATOIRE:
            random.shuffle(orr)
    if cle_opencode_go:
        ogg = [Slot(m, "openai/" + m, "OpenCodeGo", cle_opencode_go, OPENCODE_BASE) for m in OPENCODE_MODELES]
    if FOURNISSEUR_PRIORITAIRE == "openrouter":
        return orr + ogg + ds + ds_fin
    if FOURNISSEUR_PRIORITAIRE == "opencode":
        return ogg + ds + orr + ds_fin
    return ds + orr + ogg + ds_fin


def classer_erreur(e):
    """Renvoie (court_libelle, pause_secondes, desactive_fournisseur)."""
    nom = type(e).__name__.lower()
    msg = str(e).lower()
    code = getattr(e, "status_code", None)
    if isinstance(e, ModeleTimeout) or "timeout" in nom or "timed out" in msg:
        return "ne répond pas", PAUSE_TIMEOUT, False
    if isinstance(e, ModeleVide):
        return "réponse vide", PAUSE_SERVEUR, False
    if code == 402 or "insufficient" in msg or "balance" in msg or "credit" in msg or "payment" in msg:
        return "solde insuffisant", PAUSE_SESSION, True
    if code in (401, 403) or "authentication" in nom or "api key" in msg or "user not found" in msg:
        return "clé refusée", PAUSE_SESSION, True
    if erreur_contexte(e):
        return "contexte trop long", PAUSE_LIMITE, False
    if code == 429 or "ratelimit" in nom:
        return "limite de débit", PAUSE_LIMITE, False
    if code == 404 or "notfound" in nom or "no endpoints" in msg or "not a valid model" in msg:
        return "introuvable", PAUSE_SESSION, False
    if code == 400 or "badrequest" in nom or "contextwindow" in nom:
        return "requête refusée", PAUSE_REFUS, False
    if (isinstance(code, int) and code >= 500) or "unavailable" in nom or "internalserver" in nom:
        return "serveur en erreur", PAUSE_SERVEUR, False
    if "connection" in nom:
        return "connexion impossible", PAUSE_SERVEUR, False
    return "erreur", PAUSE_SERVEUR, False


class Etat:
    def __init__(self, slots, sortie=None):
        self.slots = slots
        self.sortie = sortie
        self.fournisseurs_off = {}       # "DeepSeek" -> raison
        self.phase = "attente"
        self.t_phase = time.time()
        self.courant = None
        self.ignores = 0
        # suivi du tour en cours
        self.utilises = []               # modèles ayant effectivement répondu
        self.bascules = 0
        self.code_execute = False
        self.t_tour = time.time()
        self.appels = []                 # statistiques de chaque appel modèle du tour
        self.annule = threading.Event()  # posé par le double Échap
        self.t_annule = 0.0
        self.t_echap = 0.0
        self.surveillant = None

    # --- suivi du tour ---
    def nouveau_tour(self):
        self.utilises, self.bascules, self.code_execute = [], 0, False
        self.t_tour = time.time()
        self.appels = []
        self.annule.clear()

    def set_phase(self, phase):
        if phase != self.phase:
            self.phase, self.t_phase = phase, time.time()

    def libelle(self):
        base = self._libelle()
        if time.time() - self.t_echap < 1.5:
            base += " · Échap encore pour arrêter"
        return base

    def _libelle(self):
        s = int(time.time() - self.t_phase)
        nom = self.courant.label if self.courant else "modèle"
        if self.phase == "exec":
            return f"exécution du code · {s}s"
        if self.phase == "reflexion":
            return f"réflexion · {nom} · {s}s"
        if self.phase == "reponse":
            return f"{nom} · {s}s"
        extra = f" · {self.ignores} ignoré(s)" if self.ignores else ""
        return f"en attente de {nom} · {s}s{extra}"

    # --- choix des modèles ---
    def chaine(self):
        vivants = [s for s in self.slots if s.fournisseur not in self.fournisseurs_off]
        dispo = [s for s in vivants if s.disponible()]
        if dispo:
            return dispo
        # tout est en pause : on réessaie sauf ce qui est mort pour la session
        return [s for s in vivants if s.pause_jusqua != PAUSE_SESSION]

    def penaliser(self, slot, erreur):
        libelle, pause, off = classer_erreur(erreur)
        slot.pause_jusqua = time.time() + pause
        slot.raison = libelle
        if off:
            self.fournisseurs_off[slot.fournisseur] = libelle
        return libelle

    def resume(self):
        lignes = []
        for s in self.slots:
            if s.fournisseur in self.fournisseurs_off:
                etat = f"désactivé ({self.fournisseurs_off[s.fournisseur]})"
            elif s.pause_jusqua == PAUSE_SESSION:
                etat = f"écarté ({s.raison})"
            elif not s.disponible():
                etat = f"en pause {int(s.pause_jusqua - time.time())}s ({s.raison})"
            else:
                etat = "ok"
            lignes.append((s.label, s.fournisseur, etat))
        return lignes


# ═══════════════════════════════════════════════════════════════
#  GESTION DU CONTEXTE : fenêtre native, ajustement, compactage
# ═══════════════════════════════════════════════════════════════
def erreur_contexte(e):
    nom = type(e).__name__.lower()
    msg = str(e).lower()
    if "contextwindow" in nom:
        return True
    return ("context" in msg and any(k in msg for k in ("length", "window", "maximum", "exceed", "too long", "too large"))) \
        or "reduce the length" in msg or "maximum context" in msg


def parametres_slot(slot):
    """Paramètres litellm propres à un modèle (modèle, clé, endpoint, en-têtes)."""
    p = {"model": slot.litellm_model, "api_key": slot.api_key}
    if slot.api_base:
        p["api_base"] = slot.api_base
    if slot.fournisseur == "OpenCodeGo":
        # Exigé par OpenCode Go : user-agent propre + identifiant de session stable (routage / cache).
        p["extra_headers"] = {"x-opencode-session": SESSION_OPENCODE, "User-Agent": "sam-agent/2.0"}
    return p


def _chercher_fenetre(slot):
    """Fenêtre native du modèle d'après litellm, None si inconnue."""
    if slot.label in FENETRES_FORCEES:
        return FENETRES_FORCEES[slot.label]
    try:
        import litellm
    except Exception:
        return None
    for nom in (slot.litellm_model, slot.litellm_model.split("/", 1)[-1], slot.label):
        try:
            info = litellm.get_model_info(nom)
        except Exception:
            continue
        val = info.get("max_input_tokens") or info.get("max_tokens")
        if isinstance(val, int) and val > 0:
            return val
    return None


def fenetre_utile(slot):
    """Tokens qu'on s'autorise à envoyer à ce modèle : sa fenêtre native, plafonnée."""
    if slot.fenetre is None:
        slot.fenetre = _chercher_fenetre(slot) or CONTEXTE_PAR_DEFAUT
    return min(slot.fenetre, CONTEXTE_MAX_UTILISE)


def contenu_texte(m):
    c = m.get("content")
    if isinstance(c, list):
        c = " ".join(str(x.get("text", "")) if isinstance(x, dict) else str(x) for x in c)
    return str(c or "")


def estimer_tokens(messages):
    return int(sum(len(contenu_texte(m)) for m in messages) / CAR_PAR_TOKEN) + 4 * len(messages)


def tronquer(texte, n):
    """Garde le début et la fin d'un texte trop long."""
    if len(texte) <= n:
        return texte
    tete = int(n * 0.6)
    fin = n - tete
    return texte[:tete] + f"\n… [{len(texte) - n} caractères omis] …\n" + texte[-fin:]


def ajuster_messages(messages, budget):
    """Filet de sécurité avant chaque appel : fait tenir les messages dans `budget` tokens
    (sans toucher à l'historique d'origine). 1) raccourcit les gros anciens contenus,
    2) retire les plus anciens messages, 3) en dernier recours raccourcit le dernier."""
    msgs = [dict(m) for m in messages]
    # Taille de chaque message calculée UNE fois : le total est ensuite
    # tenu à jour par soustraction au fil des raccourcissements/retraits,
    # au lieu de re-mesurer toute la conversation à chaque message retiré
    # (O(n²) sur les longues conversations).
    tailles = [len(contenu_texte(m)) for m in msgs]
    total_car = sum(tailles)
    restants = len(msgs)

    def total_tokens():
        return int(total_car / CAR_PAR_TOKEN) + 4 * restants

    if total_tokens() <= budget:
        return msgs
    n = len(msgs)
    for i, m in enumerate(msgs):
        if (i == 0 and m.get("role") == "system") or i >= n - 4:
            continue
        c = m.get("content")
        if isinstance(c, str) and len(c) > 1500:
            m["content"] = tronquer(c, 1500)
            total_car += len(m["content"]) - tailles[i]
            tailles[i] = len(m["content"])
    if total_tokens() <= budget:
        return msgs
    debut = 1 if msgs and msgs[0].get("role") == "system" else 0
    coupe = debut
    while total_tokens() > budget and len(msgs) - coupe > 2:
        total_car -= tailles[coupe]
        restants -= 1
        coupe += 1
    while len(msgs) - coupe > 1 and msgs[coupe].get("role") != "user":
        total_car -= tailles[coupe]
        restants -= 1
        coupe += 1
    if coupe > debut:
        note = {"role": "user", "content": "[Note : le début de la conversation a été retiré pour tenir dans le contexte.]"}
        msgs = msgs[:debut] + [note] + msgs[coupe:]
        total_car += len(note["content"])
        restants += 1
    if total_tokens() > budget and msgs:
        dernier = msgs[-1]
        if isinstance(dernier.get("content"), str):
            autres = int((total_car - len(contenu_texte(dernier))) / CAR_PAR_TOKEN) \
                + 4 * (len(msgs) - 1)
            dernier["content"] = tronquer(dernier["content"], max(2000, int((budget - autres) * CAR_PAR_TOKEN)))
    return msgs


def transcrire(messages, max_car):
    """Met l'historique en texte brut compact, pour le faire résumer."""
    lignes = []
    for m in messages:
        role, typ = m.get("role"), m.get("type", "message")
        c = tronquer(contenu_texte(m), 900).strip()
        if not c:
            continue
        if role == "user":
            pref = "UTILISATEUR"
        elif typ == "code":
            pref = "CODE EXÉCUTÉ"
        elif typ == "console" or role == "computer":
            pref = "SORTIE"
        else:
            pref = "AGENT"
        lignes.append(f"[{pref}] {c}")
    return tronquer("\n".join(lignes), max_car)


def demander_resume(etat, texte):
    """Fait résumer l'ancien historique par un modèle (les 3 premiers disponibles). None si échec."""
    import litellm
    litellm.drop_params = True
    consigne = ("Tu résumes une conversation entre un utilisateur et un agent qui exécute du code sur son ordinateur. "
                "Écris un résumé en français, factuel et compact (400 mots maximum), qui permet à l'agent de continuer "
                "sans rien redemander : objectif en cours, ce qui est déjà fait (chemins exacts, noms de fichiers et "
                "dossiers, résultats, chiffres), décisions et préférences de l'utilisateur, problèmes rencontrés, "
                "ce qu'il reste à faire. Pas d'introduction.")
    for slot in list(etat.chaine())[:3]:
        if slot.fournisseur in etat.fournisseurs_off:
            continue
        p = parametres_slot(slot)
        p.update(messages=[{"role": "system", "content": consigne}, {"role": "user", "content": texte}],
                 max_tokens=1200, temperature=0.2, stream=False, timeout=90, num_retries=0)
        try:
            rep = litellm.completion(**p)
            t = (rep["choices"][0]["message"]["content"] or "").strip()
            if len(t) > 50:
                return t
        except Exception:      # noqa : on essaie le modèle suivant
            if DEBUG:
                import traceback
                traceback.print_exc()
    return None


def maintenance_contexte(interpreter, etat, sortie, force=False):
    """Appelée avant chaque demande. 1) raccourcit définitivement les anciennes sorties de code
    (l'historique reste stable d'un tour à l'autre : le cache de prompt du fournisseur continue de
    servir) ; 2) si le contexte dépasse SEUIL_COMPACTAGE de la fenêtre, résume l'ancien historique.
    Renvoie True si un compactage a eu lieu."""
    msgs = interpreter.messages
    if len(msgs) < 3:
        return False
    for m in msgs[:max(0, len(msgs) - GARDER_MESSAGES)]:
        if m.get("type") == "console":
            c = m.get("content")
            if isinstance(c, str) and len(c) > SORTIE_ANCIENNE_MAX + 200:
                m["content"] = tronquer(c, SORTIE_ANCIENNE_MAX)
    chaine = etat.chaine()
    if not chaine:
        return False
    fen = fenetre_utile(chaine[0])
    avant = estimer_tokens(msgs)
    if not force and avant + TOKENS_SYSTEME < SEUIL_COMPACTAGE * fen:
        return False
    cut = len(msgs) - GARDER_MESSAGES
    while cut > 0 and not (msgs[cut].get("role") == "user" and msgs[cut].get("type", "message") == "message"):
        cut -= 1
    if cut <= 0:
        return False
    sortie.ligne_propre(f"{DIM}  ⤷ contexte à ~{avant // 1000}k/{fen // 1000}k tokens : compactage de l'historique…{RESET}")
    max_car = int(min(fen * 0.5, 40000) * CAR_PAR_TOKEN)
    resume = demander_resume(etat, transcrire(msgs[:cut], max_car))
    if not resume:
        sortie.ligne_propre(f"{DIM}  ⤷ compactage impossible (aucun modèle n'a répondu) : on continue sans.{RESET}")
        return False
    interpreter.messages = [
        {"role": "user", "type": "message", "content": "[Résumé automatique de la conversation précédente]\n" + resume},
        {"role": "assistant", "type": "message", "content": "Bien reçu, je continue à partir de ce résumé."},
    ] + msgs[cut:]
    sortie.ligne_propre(f"{DIM}  ⤷ historique compacté : ~{avant // 1000}k → ~{estimer_tokens(interpreter.messages) // 1000}k tokens{RESET}")
    return True


def _lire(o, k):
    if o is None:
        return None
    return o.get(k) if isinstance(o, dict) else getattr(o, k, None)


def _usage_du_chunk(chunk):
    """Compteurs de tokens du dernier morceau du flux (None si absents)."""
    try:
        u = _lire(chunk, "usage")
        if not u:
            return None
        entree = int(_lire(u, "prompt_tokens") or 0)
        sortie = int(_lire(u, "completion_tokens") or 0)
        if not entree and not sortie:
            return None
        cache = _lire(u, "prompt_cache_hit_tokens")
        if cache is None:
            cache = _lire(_lire(u, "prompt_tokens_details"), "cached_tokens")
        cout = _lire(u, "cost")
        return {"entree": entree, "sortie": sortie, "cache": int(cache or 0),
                "cout": float(cout) if isinstance(cout, (int, float)) else None}
    except Exception:
        return None


def _taille_chunk(chunk):
    try:
        d = chunk["choices"][0]["delta"]
        return len(d.get("content") or "") + len(d.get("reasoning_content") or "")
    except Exception:
        return 0


def cout_appel(slot, entree, sortie, cache, cout_api=None):
    """Coût en $ d'un appel (None si le prix du modèle est inconnu)."""
    if cout_api is not None:
        return cout_api
    prix = PRIX.get(slot.label)
    if prix:
        p_in, p_cache, p_out = prix
        return (max(entree - cache, 0) * p_in + cache * p_cache + sortie * p_out) / 1e6
    try:
        import litellm
        a, b = litellm.cost_per_token(model=slot.litellm_model, prompt_tokens=entree, completion_tokens=sortie)
        return float(a) + float(b)
    except Exception:
        return None


def _chunk_utile(chunk):
    """Renvoie 'texte', 'reflexion' ou None selon ce que contient ce morceau de flux."""
    try:
        delta = chunk["choices"][0]["delta"]
    except Exception:
        return None
    if delta.get("content"):
        return "texte"
    if delta.get("reasoning_content") or delta.get("tool_calls"):
        return "reflexion"
    return None


def _flux_modele(litellm, params, slot, etat, tolere_vide=False, tokens_prompt=0, echeance=None):
    """Appelle un modèle avec chien de garde.
    Lève ModeleTimeout si le modèle se tait trop longtemps, ModeleVide s'il ne dit rien du tout.
    Le délai du premier token grandit avec la taille du prompt (un gros contexte met plus de temps à être lu)."""
    q = queue.Queue()
    stop = threading.Event()
    p = dict(params)
    p.update(parametres_slot(slot))
    p["num_retries"] = 0
    if OPTIONS_FLUX["usage"]:
        p["stream_options"] = {"include_usage": True}
    stat = {"slot": slot, "t0": time.time(), "t1": None, "t2": None, "car": 0,
            "usage": None, "prompt_est": tokens_prompt}
    etat.appels.append(stat)
    delai_premier = DELAI_PREMIER_TOKEN + tokens_prompt / 2000.0
    p["timeout"] = max(delai_premier, DELAI_INACTIVITE) + 15   # filet de sécurité : le thread finira par mourir

    def travail():
        try:
            for chunk in litellm.completion(**p):
                u = _usage_du_chunk(chunk)
                if u:
                    stat["usage"] = u
                if stop.is_set():
                    # on laisse jusqu'à 3 s au dernier morceau (compteurs de tokens) d'arriver, sauf annulation
                    if u or etat.annule.is_set() or time.time() - stat.get("t_stop", 0) > 3:
                        return
                    continue
                q.put(("chunk", chunk))
            q.put(("fin", None))
        except BaseException as e:      # noqa
            q.put(("err", e))

    threading.Thread(target=travail, daemon=True).start()
    debut = time.time()
    dernier = debut
    utile_recu = False       # du texte OU de la réflexion est arrivé
    texte_recu = False       # du vrai texte est arrivé
    tampon = []              # morceaux sans contenu (début de flux) gardés en attente
    try:
        while True:
            if etat.annule.is_set():
                raise Annule()
            limite = (dernier + DELAI_INACTIVITE) if utile_recu else (debut + delai_premier)
            if echeance is not None and not utile_recu:
                # Budget du tour : l'attente du premier token ne dépasse
                # jamais l'échéance globale (5 min, tous modèles confondus).
                limite = min(limite, echeance)
            try:
                type_, val = q.get(timeout=0.2)    # petite boucle : Ctrl+C reste réactif sous Windows
            except queue.Empty:
                if time.time() > limite:
                    quoi = f"{DELAI_INACTIVITE}s de silence" if utile_recu else f"pas de réponse en {int(delai_premier)}s"
                    raise ModeleTimeout(quoi)
                continue
            if type_ == "err":
                raise val
            if type_ == "fin":
                if not tolere_vide and not texte_recu:
                    raise ModeleVide()
                for c in tampon:
                    yield c
                return
            dernier = time.time()
            genre = _chunk_utile(val)
            if genre:
                if stat["t1"] is None:
                    stat["t1"] = dernier
                stat["t2"] = dernier
                stat["car"] += _taille_chunk(val)
                if genre == "texte":
                    texte_recu = True
                if not utile_recu:
                    utile_recu = True
                    for c in tampon:
                        yield c
                    tampon = []
                etat.set_phase("reflexion" if genre == "reflexion" else "reponse")
                yield val
            elif utile_recu:
                yield val
            else:
                tampon.append(val)
    finally:
        stat["t_stop"] = time.time()
        stop.set()


def fabriquer_completions(etat, sortie):
    """Remplace la fonction d'appel au modèle d'Open Interpreter par une version avec fallback."""
    import litellm

    def completions(**params):
        params = dict(params)
        params.pop("conversation_id", None)
        litellm.drop_params = True
        echecs = []
        vides = 0
        etat.ignores = 0
        # Durée maximale du tour : au-delà de BUDGET_REPONSE_TOUR sans
        # qu'aucun modèle ait répondu, on arrête d'essayer les suivants.
        echeance = time.time() + BUDGET_REPONSE_TOUR

        def delai_depasse():
            detail = "\n".join(f"     - {s.label} : {r}" for s, r in echecs) \
                or "     (aucun modèle disponible)"
            duree = f"{BUDGET_REPONSE_TOUR // 60} minutes" if BUDGET_REPONSE_TOUR >= 60 \
                else f"{BUDGET_REPONSE_TOUR} secondes"
            return AucunModele(
                f"Aucun modèle n'a répondu en {duree} : délai maximal du tour "
                f"atteint, j'arrête d'essayer les autres modèles. "
                f"Réessaie dans un moment.\n" + detail)

        for slot in etat.chaine():
            if time.time() >= echeance:
                raise delai_depasse()
            if slot.fournisseur in etat.fournisseurs_off:
                continue            # sa clé vient d'être refusée : inutile de réessayer avec un autre de ses modèles
            etat.courant = slot
            etat.set_phase("attente")
            etat.t_phase = time.time()
            tolere = vides >= 3     # après 3 réponses vides d'affilée, on accepte le silence (le modèle a peut-être fini)
            erreur, premier, gen = None, None, None
            for tentative in range(3):
                # fenêtre native de CE modèle : on adapte l'historique à sa taille (et à sa sortie max)
                fen = fenetre_utile(slot)
                sortie_max = max(512, min(MAX_TOKENS, fen // 4))
                p2 = dict(params)
                p2["messages"] = ajuster_messages(params["messages"], fen - sortie_max - MARGE_TOKENS)
                p2["max_tokens"] = sortie_max
                gen = _flux_modele(litellm, p2, slot, etat, tolere_vide=tolere,
                                   tokens_prompt=estimer_tokens(p2["messages"]),
                                   echeance=echeance)
                try:
                    premier = next(gen)
                    erreur = None
                    break
                except StopIteration:
                    return              # flux vide accepté
                except Exception as e:      # noqa
                    if time.time() >= echeance:
                        raise delai_depasse() from None
                    erreur = e
                    if OPTIONS_FLUX["usage"] and "stream_options" in str(e).lower() and tentative < 2:
                        OPTIONS_FLUX["usage"] = False      # ce fournisseur refuse le comptage : on s'en passe
                        continue
                    if erreur_contexte(e) and tentative < 2:
                        # le modèle accepte moins que prévu : on retient une fenêtre plus petite et on retente
                        slot.fenetre = max(8000, int(fen * 0.6))
                        continue
                    break
            if erreur is not None:
                if DEBUG:
                    import traceback
                    traceback.print_exception(type(erreur), erreur, erreur.__traceback__)
                if isinstance(erreur, ModeleVide):
                    vides += 1
                echecs.append((slot, etat.penaliser(slot, erreur)))
                etat.ignores += 1
                continue

            # ce modèle répond
            if echecs:
                etat.bascules += len(echecs)
                detail = " · ".join(f"{s.label} ({r})" for s, r in echecs)
                sortie.ligne_propre(f"{DIM}  ⤷ bascule : {detail} → {slot.label}{RESET}")
            if slot not in etat.utilises:
                etat.utilises.append(slot)
            try:
                yield premier
                yield from gen
            except Exception as e:      # noqa  (panne en pleine réponse)
                etat.penaliser(slot, e)
                raise
            return

        detail = "\n".join(f"     - {s.label} : {r}" for s, r in echecs) or "     (aucun modèle disponible)"
        raise AucunModele("Aucun modèle n'a répondu.\n" + detail)

    return completions


# ═══════════════════════════════════════════════════════════════
#  AFFICHAGE EN DIRECT DU FLUX D'OPEN INTERPRETER
# ═══════════════════════════════════════════════════════════════
def horodatage():
    return datetime.datetime.now().strftime("%H:%M:%S")


class Rendu:
    def __init__(self, sortie, etat):
        self.s, self.etat = sortie, etat
        self.bloc = None
        self.texte_agent = ""
        self.lignes_sortie = 0
        self.masquees = 0
        self.bloc_vide = True
        # état du rendu markdown (messages de l'agent)
        self.md_buf = ""
        self.md_cloture = False
        self.md_tableau = []

    # --- ouverture / fermeture de blocs ---
    def ouvrir(self, genre, fmt=None):
        self.fermer()
        self.bloc = genre
        self.bloc_vide = True
        if genre == "message":
            self.md_buf, self.md_cloture, self.md_tableau = "", False, []
        self.etat.set_phase("reponse")
        if genre == "message":
            self.s.ligne_propre(f"\n{BGREEN}╔══ Agent [{horodatage()}]{RESET}")
        elif genre == "code":
            self.s.ligne_propre(f"\n{CYAN}┌─ code · {fmt or 'python'}{RESET}")
        elif genre == "console":
            self.s.ligne_propre(f"\n{YELLOW}┌─ sortie{RESET}")
            self.lignes_sortie = self.masquees = 0

    def fermer(self):
        if self.bloc is None:
            return
        genre, self.bloc = self.bloc, None
        if genre == "message":
            if self.md_buf:
                self._ligne_message(self.md_buf)
                self.md_buf = ""
            self._vider_tableau()
            self.s.ligne_propre(f"{BGREEN}╚{'═' * 40}{RESET}")
        elif genre == "code":
            self.s.ligne_propre(f"{CYAN}└─{RESET}")
            self.etat.code_execute = True
            self.etat.set_phase("exec")
        elif genre == "console":
            if self.masquees:
                self.s.ligne_propre(f"{YELLOW}│ {DIM}… {self.masquees} ligne(s) masquée(s){RESET}")
            self.s.ligne_propre(f"{YELLOW}└─{RESET}")
            self.etat.set_phase("attente")

    # --- écriture du contenu ---
    def contenu(self, genre, fmt, texte):
        if not texte:
            return
        if genre == "message" and self.bloc != "message" and not texte.strip():
            return                          # pas de bloc « Agent » vide pour un simple retour à la ligne
        if self.bloc != genre:
            self.ouvrir(genre, fmt)
        if self.bloc_vide:
            texte = texte.lstrip("\n")      # pas de ligne vide en début de bloc
            if not texte:
                return
            self.bloc_vide = False
        if genre == "message":
            self._afficher_message(texte)
        elif genre == "code":
            self.s.prefixe(texte, "│ ", CYAN)
        elif genre == "console":
            for morceau in re.split(r"(?<=\n)", texte):
                if not morceau:
                    continue
                if self.lignes_sortie >= MAX_LIGNES_SORTIE:
                    if morceau.endswith("\n"):
                        self.masquees += 1
                    continue
                if morceau.endswith("\n"):
                    self.lignes_sortie += 1
                self.s.prefixe(morceau, "│ ", YELLOW)

    def _afficher_message(self, texte):
        """Affiche le texte de l'agent en rendant le markdown, ligne complète par
        ligne complète (le stream arrive par morceaux : la dernière ligne
        incomplète reste en attente dans md_buf)."""
        self.texte_agent += texte
        self.md_buf += texte
        lignes = self.md_buf.split("\n")
        self.md_buf = lignes.pop()
        for ligne in lignes:
            self._ligne_message(ligne)

    def _ligne_message(self, ligne):
        pre = GREEN + "║  " + RESET
        if ligne.strip().startswith("```"):
            self.md_cloture = not self.md_cloture
            self._vider_tableau()
            self.s.ecrire(pre + DIM + ligne.strip() + RESET + "\n")
            return
        if self.md_cloture:
            self.s.ecrire(pre + DIM + "    " + ligne + RESET + "\n")
            return
        if _RE_TABLEAU.match(ligne):
            self.md_tableau.append(ligne)
            return
        self._vider_tableau()
        m = _RE_TITRE.match(ligne)
        if m:
            self.s.ecrire(pre + BOLD + md_inline(m.group(2).strip()) + RESET + "\n")
            return
        m = _RE_PUCE.match(ligne)
        if m:
            niveau = len(m.group(1)) // 2
            self.s.ecrire(pre + "  " * niveau + "• " + md_inline(m.group(2)) + "\n")
            return
        m = _RE_NUM.match(ligne)
        if m:
            niveau = len(m.group(1)) // 2
            self.s.ecrire(pre + "  " * niveau + m.group(2) + ". " + md_inline(m.group(3)) + "\n")
            return
        m = _RE_CITATION.match(ligne)
        if m:
            self.s.ecrire(pre + DIM + "▌ " + md_inline(m.group(1)) + RESET + "\n")
            return
        if _RE_FILET.match(ligne):
            self.s.ecrire(pre + DIM + "─" * 40 + RESET + "\n")
            return
        if not ligne.strip():
            self.s.ecrire("\n")
            return
        self.s.ecrire(pre + md_inline(ligne) + "\n")

    def _vider_tableau(self):
        """Rend le tableau markdown accumulé, colonnes alignées."""
        if not self.md_tableau:
            return
        lignes = self.md_tableau
        self.md_tableau = []
        donnees = [l for l in lignes if not _RE_SEP_TABLEAU.match(l.strip())]
        tableau = [[c.strip() for c in l.strip().strip("|").split("|")] for l in donnees]
        if not tableau:
            return
        largeurs = [0] * max(len(r) for r in tableau)
        for r in tableau:
            for i, c in enumerate(r):
                largeurs[i] = max(largeurs[i], len(c))
        for idx, r in enumerate(tableau):
            corps = " │ ".join(c.ljust(largeurs[i]) for i, c in enumerate(r))
            style = BOLD if idx == 0 else ""
            self.s.ecrire(GREEN + "║  " + RESET + style + "│ " + corps + " │" + RESET + "\n")

    def traiter(self, ch):
        if self.etat.annule.is_set():
            raise Annule()
        if not isinstance(ch, dict):
            return
        genre = ch.get("type")
        if genre not in ("message", "code", "console"):
            return
        if genre == "console" and ch.get("format") == "active_line":
            return
        if ch.get("start"):
            self.ouvrir(genre, ch.get("format"))
            return
        if ch.get("end"):
            if self.bloc == genre:
                self.fermer()
            return
        role = ch.get("role")
        if genre == "message" and role != "assistant":
            return
        self.contenu(genre, ch.get("format"), str(ch.get("content") or ""))

    def terminer(self):
        self.fermer()


def _k(n):
    n = int(n)
    return f"{n / 1000:.1f}k" if n >= 1000 else str(n)


def pied_de_page(etat, sortie):
    """modèle · temps · tok/s · ↑entrée ↓sortie ⇅total · cache · contexte · coût."""
    appels = [a for a in etat.appels if a["t1"] is not None or a["usage"]]
    if not etat.utilises and not appels:
        return
    noms = " → ".join(s.label for s in etat.utilises) or appels[-1]["slot"].label
    e_tot = s_tot = c_tot = 0
    t_gen = t_tok = 0.0
    cout, inconnus, estime = 0.0, 0, False
    dernier_e, dernier_slot = 0, (appels[-1]["slot"] if appels else etat.utilises[-1])
    for a in appels:
        u = a["usage"]
        if u:
            e, sor, c, co = u["entree"], u["sortie"], u["cache"], u["cout"]
        else:
            estime = True
            e, sor, c, co = a["prompt_est"], int(a["car"] / CAR_PAR_TOKEN), 0, None
        e_tot += e
        s_tot += sor
        c_tot += c
        if a["t2"] is not None:
            t_gen += a["t2"] - a["t0"]
            t_tok += a["t2"] - (a["t1"] or a["t0"])
        k = cout_appel(a["slot"], e, sor, c, co)
        if k is None:
            inconnus += 1
        else:
            cout += k
        dernier_e, dernier_slot = e, a["slot"]
    total = time.time() - etat.t_tour
    ap = "~" if estime else ""
    parties = [noms, f"{(t_gen or total):.1f}s" + (f" (tour {total:.0f}s)" if total - t_gen > 2 and t_gen else "")]
    if t_tok > 0.3 and s_tot:
        parties.append(f"{s_tot / t_tok:.0f} tok/s")
    parties.append(f"↑ {ap}{e_tot:,} ↓ {ap}{s_tot:,} ⇅ {ap}{e_tot + s_tot:,} tokens")
    parties.append("cache n/d" if estime else f"en cache {c_tot:,} ({100 * c_tot // max(e_tot, 1)}%)")
    fen = fenetre_utile(dernier_slot)
    parties.append(f"contexte {_k(dernier_e)}/{_k(fen)} ({100 * dernier_e // max(fen, 1)}%)")
    if appels and inconnus == len(appels):
        parties.append("Coût : n/d (prix inconnu, voir PRIX)")
    elif appels:
        parties.append(f"Coût estimé : ${cout:.4f}" if cout >= 0.01 else f"Coût estimé : ${cout:.5f}")
        if inconnus:
            parties[-1] += "+"
    if etat.bascules:
        parties.append(f"{etat.bascules} bascule(s)")
    sortie.ligne(f"{DIM}   ↳ " + " · ".join(parties) + RESET)


# ═══════════════════════════════════════════════════════════════
#  UN TOUR DE CONVERSATION
# ═══════════════════════════════════════════════════════════════
CONTINUER_TEXTE = "Continue exactement là où tu t'es arrêté, sans répéter ce qui est déjà écrit."


def executer_tour(interpreter, texte, etat, sortie, voyant, historique):
    try:
        maintenance_contexte(interpreter, etat, sortie)     # allège / compacte l'historique si besoin
    except KeyboardInterrupt:
        sortie.ligne_propre(f"\n{BYELLOW}  ⏹ Interrompu.{RESET}")
        return
    except Exception:      # noqa : la maintenance ne doit jamais empêcher de travailler
        if DEBUG:
            import traceback
            traceback.print_exc()
    n0 = len(interpreter.messages)
    etat.nouveau_tour()
    surv = etat.surveillant

    def fin_affichage(rendu):
        if surv:
            surv.arreter()
        voyant.arreter()
        rendu.terminer()

    for essai in range(RELANCES_AUTO + 1):
        rendu = Rendu(sortie, etat)
        voyant.demarrer()
        if surv:
            surv.demarrer()
        try:
            for ch in interpreter.chat(texte, display=False, stream=True):
                rendu.traiter(ch)
            if etat.annule.is_set():
                raise Annule()
            fin_affichage(rendu)
            reponse = rendu.texte_agent
            if not reponse.strip() and not etat.code_execute:
                sortie.ligne(f"\n{BGREEN}  ▶ Terminé.{RESET}")
            pied_de_page(etat, sortie)
            historique.append({"user": texte, "agent": reponse or "Tâche exécutée."})
            return
        except KeyboardInterrupt:
            fin_affichage(rendu)
            if etat.annule.is_set():
                # double Échap : on arrête puis on propose de continuer
                etat.annule.clear()
                sortie.ligne_propre(f"\n{BYELLOW}  ⏹ Génération arrêtée (Échap ×2).{RESET}")
                pied_de_page(etat, sortie)
                partiel, avait_code = rendu.texte_agent, etat.code_execute
                if not avait_code:
                    interpreter.messages = interpreter.messages[:n0]
                if proposer_suite():
                    if not avait_code and partiel.strip():
                        interpreter.messages += [
                            {"role": "user", "type": "message", "content": texte},
                            {"role": "assistant", "type": "message", "content": partiel}]
                        suite = CONTINUER_TEXTE
                    elif not avait_code:
                        suite = texte                 # rien reçu : on relance la même demande
                    else:
                        suite = CONTINUER_TEXTE
                    return executer_tour(interpreter, suite, etat, sortie, voyant, historique)
                sortie.ligne(f"{DIM}  D'accord, on s'arrête là.{RESET}")
                return
            if not etat.code_execute:
                interpreter.messages = interpreter.messages[:n0]     # on oublie la demande interrompue
            sortie.ligne_propre(f"\n{BYELLOW}  ⏹ Tâche interrompue.{RESET}")
            pied_de_page(etat, sortie)
            return
        except AucunModele as e:
            fin_affichage(rendu)
            sortie.ligne_propre(f"\n{RED}  ✗ {e}{RESET}")
            return
        except Exception as e:      # noqa
            fin_affichage(rendu)
            if DEBUG:
                import traceback
                traceback.print_exc()
            if essai < RELANCES_AUTO and not etat.code_execute:
                interpreter.messages = interpreter.messages[:n0]
                sortie.ligne_propre(f"{DIM}  ⤷ le modèle a planté en cours de route, nouvelle tentative…{RESET}")
                continue
            origine = e.__context__ or e
            texte_err = str(origine) or type(origine).__name__
            premiere = texte_err.splitlines()[0][:200]
            sortie.ligne_propre(f"\n{RED}  ✗ Erreur : {premiere}{RESET}")
            if etat.code_execute:
                sortie.ligne(f"{DIM}    (du code a déjà été exécuté pendant cette tâche : pas de relance automatique){RESET}")
            return


# ═══════════════════════════════════════════════════════════════
#  INTERFACE
# ═══════════════════════════════════════════════════════════════
def clear():
    os.system('cls' if os.name == 'nt' else 'clear')


def banner():
    print("\033[1;32m")
    print("╔══════════════════════════════════════════════╗")
    print("║         SAM AGENT — OPEN INTERPRETER         ║")
    print("║         by Marexsoft Corporation             ║")
    print("╚══════════════════════════════════════════════╝")
    print("\033[0m")


def auth(app_password):
    clear()
    banner()
    print("\033[1;33m🔐 Authentification requise\033[0m\n")
    for attempt in range(3):
        pwd = getpass.getpass("  Mot de passe app : ")
        if pwd == app_password:
            print("\n\033[1;32m  ✓ Accès autorisé\033[0m\n")
            return True
        remaining = 2 - attempt
        if remaining > 0:
            print(f"\033[1;31m  ✗ Incorrect. {remaining} tentative(s) restante(s)\033[0m")
        else:
            print("\033[1;31m  ✗ Accès refusé. Au revoir.\033[0m\n")
    return False


def print_user(msg):
    print(f"\n\033[1;34m╔══ Vous [{horodatage()}]\033[0m")
    print(f"\033[0;34m║  {msg}\033[0m")
    print(f"\033[1;34m╚{'═' * 40}\033[0m")


def print_system(msg):
    print(f"\n\033[1;33m  ▶ {msg}\033[0m")


def print_error(msg):
    print(f"\n\033[1;31m  ✗ {msg}\033[0m")


def lire_touche():
    """Lit une touche au clavier : renvoie 'haut', 'bas', 'entree', 'echap' ou None."""
    if os.name == "nt":
        import msvcrt
        ch = msvcrt.getch()
        if ch in (b'\xe0', b'\x00'):
            return {b'H': 'haut', b'P': 'bas'}.get(msvcrt.getch())
        if ch == b'\r':
            return 'entree'
        if ch == b'\x1b':
            return 'echap'
        return None
    import termios, tty, select
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        ch = sys.stdin.read(1)
        if ch == '\x1b':
            if select.select([sys.stdin], [], [], 0.15)[0]:
                seq = sys.stdin.read(2)
                if seq == '[A':
                    return 'haut'
                if seq == '[B':
                    return 'bas'
            return 'echap'
        if ch in ('\r', '\n'):
            return 'entree'
        return None
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def choisir_interactif(titre, options):
    """Menu au clavier : ↑/↓ pour naviguer, Entrée pour valider, Échap pour annuler.
    La liste défile (elle tient dans la fenêtre même avec 30+ choix). Renvoie l'index ou None."""
    n = len(options)
    if n == 0:
        return None
    taille = shutil.get_terminal_size((80, 24))
    haut = max(3, min(n, taille.lines - 6))
    largeur = max(20, taille.columns - 6)
    idx = debut = 0
    print(f"\n{BYELLOW}  ▶ {titre} — ↑/↓ + Entrée (Échap = annuler){RESET}")
    sys.stdout.write("\033[?25l")   # cache le curseur
    sys.stdout.flush()
    try:
        while True:
            if idx < debut:
                debut = idx
            elif idx >= debut + haut:
                debut = idx - haut + 1
            for i in range(debut, debut + haut):
                opt = options[i][:largeur]
                if i == idx:
                    sys.stdout.write(f"\r\033[K  \033[7m▸ {opt}\033[0m\n")
                else:
                    sys.stdout.write(f"\r\033[K   {opt}\n")
            sys.stdout.write(f"\r\033[K{DIM}   {idx + 1}/{n}{RESET}\n")
            sys.stdout.flush()
            touche = lire_touche()
            if touche == 'haut':
                idx = (idx - 1) % n
            elif touche == 'bas':
                idx = (idx + 1) % n
            elif touche == 'entree':
                return idx
            elif touche == 'echap':
                return None
            sys.stdout.write(f"\033[{haut + 1}A")   # remonte pour réafficher la liste
    finally:
        sys.stdout.write("\033[?25h")
        sys.stdout.flush()


def vider_clavier():
    """Jette les touches tapées pendant une tâche (pour ne pas polluer la saisie suivante)."""
    try:
        if os.name == "nt":
            import msvcrt
            while msvcrt.kbhit():
                msvcrt.getwch()
        elif sys.stdin.isatty():
            import termios
            termios.tcflush(sys.stdin.fileno(), termios.TCIFLUSH)
    except Exception:      # noqa
        pass


def proposer_suite():
    vider_clavier()
    idx = choisir_interactif("Génération arrêtée. Continuer ?", ["Continuer là où il s'est arrêté", "Ne pas continuer"])
    return idx == 0


class Surveillant(threading.Thread):
    """Pendant une tâche : deux appuis sur Échap (à moins de 1,5 s) arrêtent le modèle."""

    def __init__(self, etat):
        super().__init__(daemon=True)
        self.etat = etat
        self.actif = False
        self.verrou = threading.Lock()
        self.dernier = 0.0
        self._ancien = None

    def _touche(self):
        if os.name == "nt":
            import msvcrt
            if not msvcrt.kbhit():
                return None
            ch = msvcrt.getwch()
            if ch in ("\x00", "\xe0"):
                msvcrt.getwch()
                return "autre"
            return "echap" if ch == "\x1b" else "autre"
        import select
        fd = sys.stdin.fileno()
        if not select.select([fd], [], [], 0)[0]:
            return None
        ch = os.read(fd, 1)
        if ch == b"\x1b":
            if select.select([fd], [], [], 0.03)[0]:
                os.read(fd, 8)          # séquence d'une flèche ou autre : on ignore
                return "autre"
            return "echap"
        return "autre"

    def run(self):
        while True:
            time.sleep(0.05)
            if not self.actif:
                continue
            try:
                t = self._touche()
            except Exception:      # noqa
                continue
            if t != "echap":
                continue
            now = time.time()
            if now - self.dernier <= 1.5:
                self.dernier = 0.0
                with self.verrou:
                    if not self.actif:
                        continue
                    self.etat.t_annule = now
                    self.etat.annule.set()
                    if self.etat.phase == "exec":       # code en cours : le flux ne peut pas le voir tout seul
                        _thread.interrupt_main()
            else:
                self.dernier = now
                self.etat.t_echap = now

    def demarrer(self):
        if not sys.stdin.isatty():
            return
        if os.name != "nt" and self._ancien is None:
            try:
                import termios, tty
                self._ancien = termios.tcgetattr(sys.stdin.fileno())
                tty.setcbreak(sys.stdin.fileno())
            except Exception:      # noqa
                self._ancien = None
        self.dernier = 0.0
        with self.verrou:
            self.actif = True

    def arreter(self):
        with self.verrou:
            self.actif = False
        if self._ancien is not None:
            try:
                import termios
                termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, self._ancien)
            except Exception:      # noqa
                pass
            self._ancien = None
        vider_clavier()


# ═══════════════════════════════════════════════════════════════
#  CORRECTIF PARSEUR MARKDOWN (open-interpreter 0.4.3, mode texte)
# ═══════════════════════════════════════════════════════════════
# DeepSeek écrit parfois ses appels d'outil natifs (balises « DSML ») en plein texte au lieu
# d'un bloc ```python : sans conversion, le code s'affiche mais n'est jamais exécuté.
# Variante sans « DSML » vue avec deepseek-flash : <invoke name="run_code"><parameter name="code">…</parameter>.
_RE_DSML_DEBUT = re.compile(r"<\s*(?:[｜|]+\s*DSML|invoke\s+name=)")
_RE_DSML_LANGAGE = re.compile(r'name="language"[^>]*>\s*(\w+)\s*<')
# Lot 11f-ter : les paramètres de code peuvent aussi s'appeler script,
# command, input ou source (vue deepseek-flash).
_RE_DSML_CODE = re.compile(r'parameter\s+name="(?:code|script|command|input|source)"[^>]*>(.*?)</[｜|\s]*(?:DSML[｜|\s]*)?parameter>', re.DOTALL)
# Récupération d'un appel non fermé : dernière ouverture de paramètre de
# code, puis fin de buffer = balises fermantes seules (variantes DSML
# acceptées), sinon on garde le message « incomplet ».
_RE_DSML_OUVERTURE = re.compile(r'parameter\s+name="(?:code|script|command|input|source)"[^>]*>')
_RE_DSML_FIN = re.compile(
    r"\s*(?:</[｜|\s]*(?:DSML[｜|\s]*)?parameter\s*>"
    r"|</[｜|\s]*(?:DSML[｜|\s]*)?invoke\s*>"
    r"|</\s*function_calls\s*>)+\s*$", re.IGNORECASE)


def run_text_llm_corrige(llm, params):
    """Remplace le parseur markdown d'Open Interpreter (mode texte).

    Corrige 2 bugs de run_text_llm dans open-interpreter 0.4.3 :
      1. quand la fence ``` d'ouverture + le langage + le début du code
         arrivent dans le même chunk du stream, la fence fuit dans le code
         exécuté -> "SyntaxError: invalid syntax" ligne 1 ;
      2. content.replace(language, "") effaçait le mot du langage (ex. "python")
         PARTOUT dans le code : commentaires, strings, noms de variables.

    Même sémantique de tour que l'original : on s'arrête après le 1er bloc
    de code fermé. Branché dans configurer_interpreter (patch de
    interpreter.core.llm.llm.run_text_llm).
    """
    if llm.execution_instructions:
        try:
            params["messages"][0]["content"] += "\n" + llm.execution_instructions
        except Exception:
            pass

    try:
        params["messages"][0]["content"] += (
            "\nPour exécuter du code, écris-le uniquement dans un bloc markdown ```python ... ```. "
            "N'utilise jamais d'appel d'outil ni de balises DSML/XML.")
    except Exception:
        pass

    buf, dans_code, langage = "", False, None
    dsml = False

    for chunk in llm.completions(**params):
        try:
            delta = chunk["choices"][0]["delta"]
        except Exception:
            continue
        c = delta.get("content") or ""
        if not c:
            continue
        buf += c
        while True:
            if not dans_code:
                i = buf.find("```")
                m = None if dsml else _RE_DSML_DEBUT.search(buf)
                if m and (i < 0 or m.start() < i):
                    if m.start() > 0:
                        yield {"type": "message", "content": buf[:m.start()]}
                    buf, dsml = buf[m.start():], True
                if dsml:                              # on attend le paramètre "code" complet
                    code = _RE_DSML_CODE.search(buf)
                    if not code:
                        break
                    lang = _RE_DSML_LANGAGE.search(buf)
                    yield {"type": "code", "format": lang.group(1) if lang else "python",
                           "content": code.group(1).strip("\n") + "\n"}
                    return
                if i < 0:
                    # la fence peut arriver en morceaux ("``" puis "`") :
                    # on garde 2 caractères en réserve pour ne pas la rater
                    # on retient aussi un éventuel début de balise DSML ("<" récent)
                    k = buf.rfind("<")
                    reserve = max(2, len(buf) - k) if k >= 0 and len(buf) - k < 16 else 2
                    if len(buf) > reserve:
                        yield {"type": "message", "content": buf[:-reserve]}
                        buf = buf[-reserve:]
                    break
                if i > 0:
                    yield {"type": "message", "content": buf[:i]}
                buf, dans_code, langage = buf[i + 3:], True, None
                continue
            if langage is None:                       # ligne du langage après la fence
                nl = buf.find("\n")
                if nl < 0:
                    break                             # ligne pas encore complète : on attend
                langage = "".join(ch for ch in buf[:nl] if ch.isalpha()) or "python"
                buf = buf[nl + 1:]                    # le langage n'est jamais réémis
                continue
            j = buf.find("```")
            if j < 0:
                if len(buf) > 2:
                    yield {"type": "code", "format": langage, "content": buf[:-2]}
                    buf = buf[-2:]
                break
            if j > 0:
                yield {"type": "code", "format": langage, "content": buf[:j]}
            # Fin du bloc de code : on s'arrête net. Tout texte reçu après (même un simple
            # retour à la ligne) est ignoré, sinon Open Interpreter voit un "message" en
            # dernier élément et n'exécute JAMAIS le code.
            return

    if dsml:
        # Lot 11f-ter (GO propriétaire) : récupération d'un appel non fermé
        # ou dont le paramètre de code porte un autre nom. On prend le texte
        # après la dernière ouverture pertinente, on retire les balises
        # fermantes restantes ; sinon message habituel.
        recupere = None
        ouvertures = list(_RE_DSML_OUVERTURE.finditer(buf))
        if ouvertures:
            reste = _RE_DSML_FIN.sub("", buf[ouvertures[-1].end():])
            if reste.strip():
                lang = _RE_DSML_LANGAGE.search(buf)
                recupere = {"type": "code",
                            "format": lang.group(1) if lang else "python",
                            "content": reste.strip("\n") + "\n"}
        # Trace : texte brut de l'appel (4000 car. max) dans un journal à
        # côté d'agent_chat.py — plafond 200 Ko (on vide puis on réécrit),
        # toute erreur d'écriture est ignorée : jamais bloquant.
        try:
            chemin = os.path.join(DOSSIER, "appels-incomplets.log")
            etat = "récupéré" if recupere is not None else "perdu"
            entete = "\n[%s] %s\n%s\n" % (
                time.strftime("%Y-%m-%d %H:%M:%S"), etat, buf[:4000])
            taille = os.path.getsize(chemin) if os.path.exists(chemin) else 0
            with open(chemin, "w" if taille > 200 * 1024 else "a",
                      encoding="utf-8") as f:
                f.write(entete)
        except Exception:      # noqa : journal best effort
            pass
        if recupere is not None:
            yield recupere
        else:
            yield {"type": "message", "content": "\n[Appel de code incomplet : rien n'a été exécuté.]"}
        return

    if buf:                                           # fin de flux, buffer non vidé
        if dans_code and langage:
            yield {"type": "code", "format": langage, "content": buf}
        elif not dans_code:
            yield {"type": "message", "content": buf}


def configurer_interpreter(interpreter, etat, sortie):
    premier = etat.slots[0] if etat.slots else None
    interpreter.llm.model = premier.litellm_model if premier else "openrouter/none"
    interpreter.llm.api_key = "x"                   # la vraie clé est choisie à chaque appel
    interpreter.llm.supports_functions = False       # mode texte : fonctionne avec TOUS les modèles de la liste
    interpreter.llm.supports_vision = False
    # Open Interpreter ne rogne plus l'historique lui-même (taille fixe) : c'est fabriquer_completions
    # qui adapte les messages à la fenêtre native du modèle réellement appelé.
    interpreter.llm.context_window = 1_000_000
    interpreter.llm.max_tokens = MAX_TOKENS
    interpreter.llm.temperature = TEMPERATURE
    for attr, val in (("max_output", MAX_SORTIE_MODELE), ("disable_telemetry", True)):
        try:
            setattr(interpreter, attr, val)
        except Exception:      # noqa
            pass
    interpreter.llm.completions = fabriquer_completions(etat, sortie)
    # Correctif parseur markdown (open-interpreter 0.4.3) : sans lui, la fence
    # ``` d'ouverture fuit dans le code exécuté (-> SyntaxError ligne 1) et
    # le mot du langage est effacé partout dans le code.
    import interpreter.core.llm.llm as _llm_mod
    _llm_mod.run_text_llm = run_text_llm_corrige
    interpreter.auto_run = True
    interpreter.verbose = False


def afficher_modeles(etat, sortie):
    sortie.ligne(f"\n{BYELLOW}  ▶ Modèles (ordre d'essai){RESET}")
    for i, (label, fournisseur, statut) in enumerate(etat.resume(), 1):
        couleur = "\033[0;37m" if statut == "ok" else DIM
        sortie.ligne(f"{couleur}  {i:>2}. {label:<36} {fournisseur:<10} {statut}{RESET}")


def main():
    global SESSION_OPENCODE
    if os.name == "nt":
        os.system("")       # active les couleurs ANSI dans cmd/PowerShell
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass

    secrets = load_coffre()
    app_password = secrets.get("app_password", "")
    cle_or, cle_ds, cle_og = extraire_cles(secrets)

    if not auth(app_password):
        sys.exit(1)

    clear()
    banner()

    slots = construire_slots(cle_or, cle_ds, cle_og)
    if not slots:
        print_error("Aucune clé API dans le coffre. Lancez: python setup_coffre.py")
        sys.exit(1)

    print("\033[0;37m  Chargement d'Open Interpreter...\033[0m")
    try:
        import warnings
        warnings.filterwarnings("ignore", message=".*pkg_resources.*")
        from interpreter import interpreter
    except ImportError:
        print_error("Open Interpreter non installé. Lancez: pip install open-interpreter")
        sys.exit(1)

    sortie = Sortie()
    etat = Etat(slots, sortie)
    voyant = Voyant(sortie, etat)
    voyant.start()
    etat.surveillant = Surveillant(etat)
    etat.surveillant.start()
    configurer_interpreter(interpreter, etat, sortie)

    fournisseurs = []
    for s in slots:
        if s.fournisseur not in fournisseurs:
            fournisseurs.append(s.fournisseur)
    print_system(f"Agent prêt · {len(slots)} modèles ({' + '.join(fournisseurs)}) avec bascule automatique.")
    print("\033[0;37m  /quitter · /effacer · /historique · /modeles · /providers · /reset (nouvelle conversation)\033[0m")
    print("\033[0;37m  Mémoire : /memoriser <texte> · /memoire · /oublier <n°|tout> · /prompt  (ou écris « retiens : ... »)\033[0m")
    print("\033[0;37m  Contexte : /contexte (usage) · /compacter (résumer l'historique maintenant) — automatique sinon\033[0m\n")
    print("\033[0;37m  Pendant une réponse : Échap ×2 = arrêter (puis continuer ou non) · Ctrl+C = tout interrompre\033[0m\n")
    appliquer_prompt(interpreter)
    print("\033[1;30m" + "─" * 50 + "\033[0m")

    historique = []

    while True:
        try:
            print(f"\n\033[1;34m┌─ Vous\033[0m")
            texte = input("\033[1;34m└▶ \033[0m").strip()
            if not texte:
                continue
            cmd = texte.lower()

            if cmd in ('/quitter', '/exit', '/quit'):
                print_system("Au revoir.")
                break
            if cmd in ('/effacer', '/clear'):
                clear()
                banner()
                print_system("Écran vidé.")
                continue
            if cmd == '/historique':
                if not historique:
                    print_system("Aucun historique.")
                else:
                    for i, h in enumerate(historique, 1):
                        print(f"\033[0;37m  [{i}] {h['user']}\033[0m")
                continue
            if cmd == '/modeles':
                afficher_modeles(etat, sortie)
                options = [f"{s.label}  ({s.fournisseur})" for s in slots]
                idx = choisir_interactif("Choisir le modèle prioritaire", options)
                if idx is None:
                    print_system("Choix annulé.")
                else:
                    slots.insert(0, slots.pop(idx))
                    print_system(f"Modèle prioritaire : {slots[0].label} ({slots[0].fournisseur}) — les autres restent en secours.")
                continue
            if cmd == '/providers':
                fournisseurs = []
                for s in slots:
                    if s.fournisseur not in fournisseurs:
                        fournisseurs.append(s.fournisseur)
                idx = choisir_interactif("Choisir le fournisseur prioritaire", fournisseurs)
                if idx is None:
                    print_system("Choix annulé.")
                else:
                    choix = fournisseurs[idx]
                    slots.sort(key=lambda s: s.fournisseur != choix)   # tri stable : le choisi passe devant
                    print_system(f"Fournisseur prioritaire : {choix} — bascule auto vers les autres si besoin.")
                continue
            if cmd.startswith('/memoriser'):
                contenu = texte[len('/memoriser'):].strip()
                if not contenu:
                    print_system("Usage : /memoriser <ce que je dois retenir>")
                elif memoire_ajouter(contenu):
                    print_system(f"Mémorisé : {contenu}")
                else:
                    print_system("Déjà en mémoire.")
                continue
            if cmd == '/memoire':
                items = memoire_lire()
                if not items:
                    print_system("Mémoire vide.")
                else:
                    print_system(f"Mémoire ({len(items)} souvenir(s)) — fichier : {FICHIER_MEMOIRE}")
                    for i, s in enumerate(items, 1):
                        print(f"\033[0;37m  {i:>2}. {s}\033[0m")
                continue
            if cmd.startswith('/oublier'):
                arg = texte[len('/oublier'):].strip().lower()
                if arg == 'tout':
                    memoire_ecrire([])
                    print_system("Mémoire entièrement effacée.")
                elif arg.isdigit():
                    sup = memoire_supprimer(int(arg))
                    print_system(f"Oublié : {sup}" if sup else "Numéro invalide (voir /memoire).")
                else:
                    print_system("Usage : /oublier <numéro> ou /oublier tout")
                continue
            if cmd == '/prompt':
                print_system("Prompt système actuel (hors instructions internes d'Open Interpreter) :")
                print(f"\033[0;37m{prompt_systeme_texte()}\033[0m")
                continue
            m_mem = _RE_MEMORISER.match(texte)
            if m_mem and not texte.startswith('/'):
                contenu = m_mem.group(1).strip()
                if memoire_ajouter(contenu):
                    print_system(f"Mémorisé : {contenu}")
                else:
                    print_system("Déjà en mémoire.")
                continue
            if cmd == '/contexte':
                chaine = etat.chaine()
                slot = chaine[0] if chaine else slots[0]
                fen = fenetre_utile(slot)
                utilise = estimer_tokens(interpreter.messages) + TOKENS_SYSTEME
                print_system(f"Contexte : ~{utilise:,} / {fen:,} tokens ({100 * utilise // fen}%) · modèle {slot.label} "
                             f"(fenêtre {slot.fenetre:,}, plafond {CONTEXTE_MAX_UTILISE:,}) · compactage à {int(SEUIL_COMPACTAGE * 100)}%")
                continue
            if cmd == '/compacter':
                ok = maintenance_contexte(interpreter, etat, sortie, force=True)
                print_system("Historique compacté." if ok else "Rien à compacter pour le moment.")
                continue
            if cmd == '/reset':
                SESSION_OPENCODE = uuid.uuid4().hex
                interpreter.messages = []
                print_system("Nouvelle conversation (mémoire de l'agent vidée).")
                continue

            print_user(texte)
            appliquer_prompt(interpreter)       # prompt système + souvenirs à jour
            executer_tour(interpreter, texte, etat, sortie, voyant, historique)

        except KeyboardInterrupt:
            if time.time() - etat.t_annule < 3:      # reste d'un double Échap arrivé en retard : on ne quitte pas
                continue
            print("\n")
            print_system("Interruption. Au revoir.")
            break
        except EOFError:
            break


if __name__ == "__main__":
    main()
