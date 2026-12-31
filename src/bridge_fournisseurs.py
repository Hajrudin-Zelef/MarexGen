"""Fournisseurs et modèles d'IA du pont MarexGen (lot 15).

Le backend ``agent_chat.py`` reste inchangé : ce module construit les slots
(2 modèles par fournisseur, dans l'ordre de relais), fournit un ``Etat``
sous-classé (relais visible, mode arrêt, IA locales jamais en relais
automatique) et le client « Tester » (catalogue + une très courte demande,
aucune redirection vers un autre hôte avec la clé).

Clés : celles du coffre (deepseek/openrouter/opencode seulement, via
``extraire_cles``) et celles saisies dans l'appli (mémoire seulement,
prioritaires). Une clé ne part que vers l'URL de son fournisseur et
n'apparaît jamais dans un événement, un message ou un journal.
"""

import copy
import ipaddress
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

# ── Catalogue des fournisseurs (ordre de relais) ─────────────────────────────
# groupe : "ligne" (en ligne) ou "pc" (IA locale). Les locales sont éteintes
# par défaut et n'entrent jamais dans le relais automatique.
FOURNISSEURS = (
    "deepseek", "openrouter", "opencode", "freeai", "freellmapi",
    "llamacpp", "ollama", "lmstudio", "strata", "basalt",
)

_CATALOGUE = {
    "deepseek": {
        "nom": "DeepSeek", "groupe": "ligne", "nom_slot": "DeepSeek",
        "url": "https://api.deepseek.com",
        "modeles": ["deepseek-flash", "deepseek-v4-pro"],
    },
    "openrouter": {
        "nom": "OpenRouter", "groupe": "ligne", "nom_slot": "OpenRouter",
        "url": "https://openrouter.ai/api/v1",
        "modeles": ["~deepseek/deepseek-flash-latest", "z-ai/glm-5.3-flash"],
    },
    "opencode": {
        "nom": "OpenCode Go", "groupe": "ligne", "nom_slot": "OpenCodeGo",
        "url": "https://opencode.ai/zen/go/v1",
        "modeles": ["mimo-v2.6-flash", "glm-5.3-flash"],
    },
    "freeai": {
        "nom": "FreeAI", "groupe": "ligne", "nom_slot": "FreeAI",
        "url": "https://www.freeai.com/api/v1",
        "modeles": ["auto/chat:free", "auto/coding:free"],
    },
    "freellmapi": {
        "nom": "FreeLLMAPI", "groupe": "ligne", "nom_slot": "FreeLLMAPI",
        "url": "https://nevallm.neva-ci.pro/v1",
        "modeles": ["auto", ""],
    },
    "llamacpp": {
        "nom": "llama.cpp", "groupe": "pc", "nom_slot": "llama.cpp",
        "url": "http://127.0.0.1:8080/v1", "modeles": ["", ""],
    },
    "ollama": {
        "nom": "Ollama", "groupe": "pc", "nom_slot": "Ollama",
        "url": "http://127.0.0.1:11434/v1", "modeles": ["llama3.2:3b", ""],
    },
    "lmstudio": {
        "nom": "LM Studio", "groupe": "pc", "nom_slot": "LM Studio",
        "url": "http://127.0.0.1:1234/v1", "modeles": ["", ""],
    },
    "strata": {
        "nom": "Strata", "groupe": "pc", "nom_slot": "Strata",
        "url": "http://127.0.0.1:8080/v1", "modeles": ["strata", ""],
    },
    "basalt": {
        "nom": "Basalt", "groupe": "pc", "nom_slot": "Basalt",
        "url": "http://127.0.0.1:8080/v1", "modeles": ["", ""],
    },
}

# Fournisseurs dont la clé peut venir du coffre actuel (jamais réécrit).
CLES_COFFRE = ("deepseek", "openrouter", "opencode")

# Anciens catalogues (avant lot 15) : servent à la migration sans perte du
# modèle prioritaire — s'il n'est pas dans les 2 modèles configurés de son
# fournisseur, il remplace le 2e (quand celui-ci est encore le défaut).
_ANCIENS_MODELES = {
    "deepseek": ("deepseek-flash", "deepseek-v4-pro"),
    "openrouter": (
        "~deepseek/deepseek-flash-latest", "deepseek/deepseek-v4.1-flash-1214",
        "deepseek/deepseek-v4.1-flash", "openai/gpt-luna-latest",
        "deepseek/deepseek-v3.2", "z-ai/glm-5.3-flash",
        "meta-llama/llama-4-maverick", "meta-llama/llama-4-scout",
        "qwen/qwen3.8-flash", "qwen/qwen3.7-flash", "tencent/hy3",
        "upstage/solar-mini4", "google/gemma-4-26b-a4b-it",
        "openai/gpt-6-luna", "xiaomi/mimo-v2.6-flash",
        "inclusionai/ling-3.0-flash-vl", "meta/muse-spark-1.3-contributor",
        "ibm-granite/granite-4.2-8b", "~z-ai/glm-flash-latest",
        "meta/muse-spark-1.2-contributor", "xiaomi/mimo-v2.5",
        "qwen/qwen3.5-9b", "nvidia/nemotron-3-nano-30b-a3b",
        "qwen/qwen3.8-omni-flash",
    ),
    "opencode": (
        "mimo-v2.6-flash", "hy3", "glm-5.3-flash", "deepseek-v4.1-flash",
        "longcat-2.0", "space-bunny-free",
    ),
}

CONTEXTE_LOCAL_DEFAUT = 8192
DELAI_LOCAL_DEFAUT = 180
LONGUEUR_MAX_MODELE = 200
LONGUEUR_MAX_URL = 500


def est_local(fournisseur_id):
    return _CATALOGUE.get(fournisseur_id, {}).get("groupe") == "pc"


def nom_fournisseur(fournisseur_id):
    return _CATALOGUE.get(fournisseur_id, {}).get("nom", fournisseur_id or "")


def fournisseurs_defaut():
    """Configuration par défaut complète (dict neuf à chaque appel)."""
    sortie = {}
    for fid in FOURNISSEURS:
        meta = _CATALOGUE[fid]
        local = meta["groupe"] == "pc"
        sortie[fid] = {
            "actif": not local,
            "url": meta["url"],
            "modeles": list(meta["modeles"]),
            "contexte": CONTEXTE_LOCAL_DEFAUT if local else 0,
            "delai": DELAI_LOCAL_DEFAUT if local else 0,
        }
    return sortie


# ── URL : nettoyage et validation ────────────────────────────────────────────
def _hote_prive(hote):
    """Vrai si l'hôte est ce PC ou une adresse privée du réseau local."""
    hote = (hote or "").strip().lower().rstrip(".")
    if not hote:
        return False
    try:        # l'IP d'abord : une IPv6 publique n'a pas de point non plus
        ip = ipaddress.ip_address(hote)
    except ValueError:
        return hote == "localhost" or hote.endswith(".local") or "." not in hote
    return bool(ip.is_loopback or ip.is_private or ip.is_link_local
                or not ip.is_global)


def nettoyer_url(brut, fournisseur_id=None):
    """URL de base nettoyée, ou "" si inutilisable.

    Retire ``/chat/completions`` et le ``/`` final, ajoute ``/v1`` s'il
    manque (sauf DeepSeek, dont la base historique n'en a pas), retire le
    point final de l'hôte. ``http://`` seulement vers ce PC / réseau privé,
    sinon ``https://`` obligatoire. Identifiants dans l'URL refusés.
    """
    if not isinstance(brut, str):
        return ""
    texte = brut.strip()[:LONGUEUR_MAX_URL]
    if not texte or any(c in texte for c in " \t\r\n\x00"):
        return ""
    if "://" not in texte:
        try:
            prive = _hote_prive(urllib.parse.urlsplit("//" + texte).hostname)
        except ValueError:
            return ""
        texte = ("http://" if prive else "https://") + texte
    try:
        parties = urllib.parse.urlsplit(texte)
        port = parties.port
    except ValueError:
        return ""
    if parties.scheme not in ("http", "https") or not parties.hostname:
        return ""
    if parties.username or parties.password:
        return ""
    hote = parties.hostname.lower().rstrip(".")
    if parties.scheme == "http" and not _hote_prive(hote):
        return ""
    chemin = (parties.path or "").rstrip("/")
    for suffixe in ("/chat/completions", "/models"):
        if chemin.endswith(suffixe):
            chemin = chemin[: -len(suffixe)]
            break
    chemin = chemin.rstrip("/")
    if fournisseur_id != "deepseek" and not chemin.endswith("/v1"):
        chemin += "/v1"
    netloc = hote
    if ":" in hote and not hote.startswith("["):
        netloc = f"[{hote}]"
    if port:
        netloc += f":{port}"
    return urllib.parse.urlunsplit((parties.scheme, netloc, chemin, "", ""))


def hote_de(url):
    try:
        return (urllib.parse.urlsplit(url or "").hostname or "").lower().rstrip(".")
    except ValueError:
        return ""


def hote_port_de(url):
    """« 127.0.0.1:11434 » pour les messages de serveur local éteint."""
    try:
        parties = urllib.parse.urlsplit(url or "")
        hote = parties.hostname or ""
        if parties.port:
            return f"{hote}:{parties.port}"
        return hote
    except ValueError:
        return ""


# ── Validation de la configuration (réglages) ────────────────────────────────
def _entier_borne(valeur, mini, maxi, defaut):
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
        return defaut
    return max(mini, min(maxi, int(valeur)))


# Le « ~ » fait partie du nom des alias « latest » d'OpenRouter. Sans lui, le
# modèle est absent du catalogue : raisonnement impossible à couper.
_ALIAS_OPENROUTER = {
    "deepseek/deepseek-flash-latest": "~deepseek/deepseek-flash-latest",
    "z-ai/glm-flash-latest": "~z-ai/glm-flash-latest",
}


def nom_openrouter(modele):
    """Nom exact chez OpenRouter, anciens réglages compris."""
    return _ALIAS_OPENROUTER.get(modele, modele)


def valider_fournisseurs(brut):
    """Configuration complète et valide : les 10 fournisseurs, toujours.

    Toute valeur hors bornes retombe sur son défaut ; une URL vide ou
    invalide
    (schéma, hôte public en http, identifiants…) retombe sur l'URL par
    défaut du fournisseur — les paramètres renvoyés à l'appli montrent
    donc la vérité retenue.
    """
    brut = brut if isinstance(brut, dict) else {}
    defauts = fournisseurs_defaut()
    sortie = {}
    for fid in FOURNISSEURS:
        entree = brut.get(fid)
        entree = entree if isinstance(entree, dict) else {}
        defaut = defauts[fid]
        local = est_local(fid)
        actif = entree.get("actif")
        if not isinstance(actif, bool):
            actif = defaut["actif"]
        url = nettoyer_url(entree.get("url"), fid) or defaut["url"]
        modeles_bruts = entree.get("modeles")
        if isinstance(modeles_bruts, list):
            modeles = []
            for m in modeles_bruts[:2]:
                modeles.append(m.strip()[:LONGUEUR_MAX_MODELE]
                               if isinstance(m, str) else "")
            while len(modeles) < 2:
                modeles.append("")
            # Contrat front : deepseek/openrouter/opencode persistés avec
            # url "" et modeles ["", ""] = inchangés → valeurs effectives
            # du brief (jamais de vides réécrits par Enregistrer).
            if fid in CLES_COFFRE and not any(modeles):
                modeles = list(defaut["modeles"])
            if fid == "openrouter":
                modeles = [nom_openrouter(m) for m in modeles]
        else:
            modeles = list(defaut["modeles"])
        if local:
            contexte = _entier_borne(entree.get("contexte"), 1024, 1_000_000,
                                     CONTEXTE_LOCAL_DEFAUT)
            delai = _entier_borne(entree.get("delai"), 10, 3600,
                                  DELAI_LOCAL_DEFAUT)
        else:
            contexte = _entier_borne(entree.get("contexte"), 0, 2_000_000, 0)
            delai = _entier_borne(entree.get("delai"), 0, 600, 0)
        sortie[fid] = {"actif": actif, "url": url, "modeles": modeles,
                       "contexte": contexte, "delai": delai}
    return sortie


# ── Clés ─────────────────────────────────────────────────────────────────────
def cles_depuis_coffre(secrets, extraire_cles):
    """Clés du coffre par fournisseur (deepseek/openrouter/opencode).

    Lecture seule : le coffre n'est jamais réécrit par le pont."""
    try:
        cle_or, cle_ds, cle_og = extraire_cles(secrets or {})
    except Exception:
        return {}
    sortie = {}
    for fid, cle in (("openrouter", cle_or), ("deepseek", cle_ds),
                     ("opencode", cle_og)):
        if cle:
            sortie[fid] = cle
    return sortie


class CleLiee(str):
    """Clé de l'appli liée à l'hôte pour lequel elle a été saisie."""
    hote = ""

    def __new__(cls, cle, hote=""):
        objet = super().__new__(cls, cle)
        objet.hote = str(hote or "").strip().lower().rstrip(".")
        return objet


def cle_effective(fournisseur_id, cles_coffre, cles_appli, url):
    """(clé, source) : l'appli passe avant le coffre ; freeai/freellmapi et
    les locales n'ont que la clé de l'appli (jamais celle d'un autre).

    Une clé ne sort que vers SON hôte : celui de la saisie pour l'appli,
    l'hôte officiel pour le coffre. URL déplacée ailleurs : aucune clé."""
    hote = hote_de(url)
    cle = (cles_appli or {}).get(fournisseur_id) or ""
    if cle and getattr(cle, "hote", "") in ("", hote):
        return cle, "appli"
    if fournisseur_id in CLES_COFFRE \
            and hote == hote_de(_CATALOGUE[fournisseur_id]["url"]):
        cle = (cles_coffre or {}).get(fournisseur_id) or ""
        if cle:
            return cle, "coffre"
    return "", ""


# ── Noms affichés ────────────────────────────────────────────────────────────
_NOMS_MODELES = {
    "deepseek-flash": "DeepSeek Flash",
    "deepseek-v4-pro": "DeepSeek V4 Pro",
    "~deepseek/deepseek-flash-latest": "DeepSeek Flash",
    "z-ai/glm-5.3-flash": "GLM 5.3 Flash",
    "glm-5.3-flash": "GLM 5.3 Flash",
    "mimo-v2.6-flash": "MiMo V2.6 Flash",
    "auto": "auto",
}
_MOTS_MODELE = {
    "glm": "GLM", "deepseek": "DeepSeek", "qwen": "Qwen", "llama": "Llama",
    "mimo": "MiMo", "gpt": "GPT", "hy": "Hy", "flash": "Flash",
    "pro": "Pro", "mini": "Mini", "latest": "Latest", "free": "Free",
}


def nom_affiche_modele(label):
    """Nom lisible d'un modèle pour le chat (« GLM 5.3 Flash »)."""
    label = str(label or "").strip()
    if not label:
        return "modèle"
    if label in _NOMS_MODELES:
        return _NOMS_MODELES[label]
    if label.startswith("auto"):
        return label
    queue = label.rsplit("/", 1)[-1]
    queue = re.sub(r":free$", "", queue)
    morceaux = []
    for mot in re.split(r"[-_]", queue):
        if not mot:
            continue
        bas = mot.lower()
        if bas in _MOTS_MODELE:
            morceaux.append(_MOTS_MODELE[bas])
        elif re.fullmatch(r"v\d+(\.\d+)?", bas):
            morceaux.append(bas.upper())
        elif re.fullmatch(r"\d+(\.\d+)?[a-z]?", bas):
            morceaux.append(bas)
        else:
            morceaux.append(mot[:1].upper() + mot[1:])
    return " ".join(morceaux) or label


def nom_affiche_slot(slot):
    """« auto » seul ne dit pas qui répond : le fournisseur le dit."""
    if slot.label.startswith("auto"):
        return f"{nom_fournisseur(getattr(slot, 'fournisseur_id', '')) or slot.fournisseur} ({slot.label})"
    return nom_affiche_modele(slot.label)


_RAISONS = {
    "limite de débit": "limite de débit",
    "clé refusée": "clé refusée",
    "solde insuffisant": "solde insuffisant",
    "introuvable": "modèle introuvable",
    "ne répond pas": "délai dépassé",
    "connexion impossible": "injoignable",
    "serveur en erreur": "serveur en erreur",
    "réponse vide": "réponse vide",
    "contexte trop long": "contexte trop long",
    "requête refusée": "requête refusée",
}


def raison_courte(libelle):
    return _RAISONS.get(libelle, "erreur")


_ETAT_PAR_RAISON = {
    "clé refusée": "Clé refusée",
    "solde insuffisant": "Solde insuffisant",
    "limite de débit": "Limite atteinte",
    "connexion impossible": "Injoignable",
    "ne répond pas": "Injoignable",
    "serveur en erreur": "Injoignable",
    "introuvable": "Injoignable",
}


def message_local_eteint(nom, url):
    return (f"{nom} ne répond pas sur {hote_port_de(url)}. "
            "Démarre-le, puis réessaie.")


class ContexteLocalTropLong(Exception):
    """La consigne ne tient pas dans la fenêtre réglée du modèle local :
    on refuse avant l'envoi plutôt que d'envoyer une demande coupée."""


# ── Construction des slots ───────────────────────────────────────────────────
def _litellm_model(fournisseur_id, modele, url):
    """(litellm_model, api_base) : l'identifiant complet arrive intact."""
    if fournisseur_id == "deepseek":
        return "deepseek/" + modele, url
    if fournisseur_id == "openrouter":
        defaut = _CATALOGUE["openrouter"]["url"]
        return "openrouter/" + modele, (url if url != defaut else None)
    return "openai/" + modele, url


def migrer_modele_prioritaire(config, modele_prioritaire):
    """Migration sans perte : un modèle prioritaire d'avant le lot 15 absent
    des 2 modèles de son fournisseur remplace le 2e (si celui-ci est encore
    le défaut ou vide). Renvoie (config_effective, migre)."""
    config = copy.deepcopy(config)
    label = nom_openrouter(str(modele_prioritaire or "").strip())
    if not label:
        return config, False
    for fid in FOURNISSEURS:
        if label in config[fid]["modeles"]:
            return config, False
    for fid, anciens in _ANCIENS_MODELES.items():
        if label in anciens:
            defaut2 = _CATALOGUE[fid]["modeles"][1]
            actuel2 = config[fid]["modeles"][1]
            if actuel2 in ("", defaut2):
                config[fid]["modeles"][1] = label
                return config, True
            return config, False
    return config, False


def construire_slots(config, cles_coffre, cles_appli, modele_prioritaire=""):
    """Slots dans l'ordre de relais (fournisseurs, puis leurs 2 modèles).

    Seuls les fournisseurs actifs avec une clé (en ligne) ou activés
    (locales, clé facultative factice « locale ») donnent des slots.
    Aucun appel réseau : une IA locale éteinte ne coûte rien au démarrage.
    Renvoie (slots, config_effective, migre)."""
    import agent_chat

    config = valider_fournisseurs(config)
    config, migre = migrer_modele_prioritaire(config, modele_prioritaire)
    slots = []
    for fid in FOURNISSEURS:
        entree = config[fid]
        if not entree["actif"]:
            continue
        local = est_local(fid)
        cle, _source = cle_effective(fid, cles_coffre, cles_appli, entree["url"])
        if not local and not cle:
            continue
        if local and not cle:
            cle = "locale"      # valeur factice pour litellm, jamais une vraie
        vus = set()
        for modele in entree["modeles"]:
            if not modele or modele in vus:
                continue
            vus.add(modele)
            litellm_model, api_base = _litellm_model(fid, modele, entree["url"])
            slot = agent_chat.Slot(modele, litellm_model,
                                   _CATALOGUE[fid]["nom_slot"], cle, api_base)
            slot.fournisseur_id = fid
            slot.local = local
            slot.contexte_regle = entree["contexte"]
            slot.delai_regle = entree["delai"]
            slot.url_base = entree["url"]
            slot.modele_reel = ""
            if local:
                slot.fenetre = entree["contexte"]
            elif entree["contexte"]:
                slot.fenetre = entree["contexte"]
            slots.append(slot)
    return slots, config, migre


def annoter_slot(slot):
    """Attributs lot 15 par défaut sur un slot venu d'ailleurs (injection)."""
    if not hasattr(slot, "fournisseur_id"):
        slot.fournisseur_id = ""
    if not hasattr(slot, "local"):
        slot.local = False
    if not hasattr(slot, "contexte_regle"):
        slot.contexte_regle = 0
    if not hasattr(slot, "delai_regle"):
        slot.delai_regle = 0
    if not hasattr(slot, "url_base"):
        slot.url_base = getattr(slot, "api_base", "") or ""
    if not hasattr(slot, "modele_reel"):
        slot.modele_reel = ""
    return slot


# ── Etat du pont : relais visible, arrêt, locales hors relais ────────────────
_ETAT_PONT_CLASSE = None


def classe_etat_pont(agent_chat):
    global _ETAT_PONT_CLASSE
    if _ETAT_PONT_CLASSE is not None:
        return _ETAT_PONT_CLASSE

    class EtatPont(agent_chat.Etat):
        """``Etat`` du pont (lot 15) :

        - la tête est le modèle choisi ; en mode « arret » ou si la tête est
          une IA locale, elle seule est essayée ;
        - les IA locales non choisies n'entrent jamais dans la chaîne ;
        - un échec suivi d'un relais émet ``modele_relais`` (visible dans le
          chat) ; la sélection affichée ne change pas après un échec.
        """

        def __init__(self, slots, sortie=None, relais_mode="relais",
                     emettre=None, derniers_etats=None):
            super().__init__(slots, sortie)
            self.relais_mode = "arret" if relais_mode == "arret" else "relais"
            self.emettre_relais = emettre
            self.derniers_etats = derniers_etats if derniers_etats is not None else {}
            self.modele_reel = ""
            self.fournisseur_reel = ""
            self._echecs_en_attente = []   # [(slot, raison, message)]
            self._relais_annonce = False

        def nouveau_tour(self):
            super().nouveau_tour()
            self.modele_reel = ""
            self.fournisseur_reel = ""
            self._echecs_en_attente = []
            self._relais_annonce = False

        def redonner_sa_chance(self, slots):
            """Choix explicite ou test réussi : fini la pause."""
            for slot in slots:
                slot.pause_jusqua, slot.raison = 0.0, ""
                self.fournisseurs_off.pop(slot.fournisseur, None)

        def _candidats(self):
            if not self.slots:
                return []
            tete = self.slots[0]
            if getattr(tete, "local", False) or self.relais_mode == "arret":
                return [tete]
            return [s for s in self.slots if not getattr(s, "local", False)]

        def chaine(self):
            candidats = self._candidats()
            vivants = [s for s in candidats
                       if s.fournisseur not in self.fournisseurs_off]
            dispo = [s for s in vivants if s.disponible()]
            chaine = dispo or [s for s in vivants
                               if s.pause_jusqua != agent_chat.PAUSE_SESSION]
            # Tête écartée (pause / fournisseur coupé) : le relais qui va
            # répondre doit être annoncé, pas silencieux.
            if (chaine and candidats and chaine[0] is not candidats[0]
                    and not self._echecs_en_attente
                    and not self._relais_annonce):
                tete = candidats[0]
                raison = (self.fournisseurs_off.get(tete.fournisseur)
                          or getattr(tete, "raison", "") or "erreur")
                self._echecs_en_attente.append((tete, raison, ""))
            return chaine

        def penaliser(self, slot, erreur):
            libelle = super().penaliser(slot, erreur)
            fid = getattr(slot, "fournisseur_id", "")
            if fid:
                etat = _ETAT_PAR_RAISON.get(libelle)
                if etat:
                    self.derniers_etats[fid] = {
                        "etat": etat,
                        "message": f"{nom_affiche_slot(slot)} : "
                                   f"{raison_courte(libelle)}.",
                    }
            message = ""
            if isinstance(erreur, ContexteLocalTropLong):
                message = str(erreur)
            elif getattr(slot, "local", False) and (
                    libelle in ("connexion impossible", "ne répond pas")
                    or "connection" in type(erreur).__name__.lower()
                    or "connection refused" in str(erreur).lower()
                    or "connexion refusée" in str(erreur).lower()):
                message = message_local_eteint(
                    nom_fournisseur(fid) or slot.fournisseur,
                    getattr(slot, "url_base", "") or slot.api_base or "")
            self._echecs_en_attente.append((slot, libelle, message))
            # Mode arrêt (ou IA locale choisie seule) : dire tout de suite
            # qu'on s'arrête — aucun autre modèle ne sera appelé.
            candidats = self._candidats()
            if len(candidats) == 1 and candidats[0] is slot:
                self._annoncer_arret(slot, libelle, message)
            return libelle

        def _emettre(self, texte):
            if self.emettre_relais is not None and texte:
                try:
                    self.emettre_relais({"name": "modele_relais", "texte": texte})
                except Exception:
                    pass

        def _annoncer_arret(self, slot, libelle, message):
            if self._relais_annonce:
                return
            self._relais_annonce = True
            if message:
                texte = message
                if not getattr(slot, "local", False):
                    texte += " Je m'arrête, comme demandé."
            else:
                texte = (f"{nom_affiche_slot(slot)} n'a pas répondu "
                         f"({raison_courte(libelle)}). "
                         "Je m'arrête, comme demandé.")
            self._emettre(texte)

        def noter_succes(self, slot, modele_reel=""):
            """Un modèle répond : annonce le relais s'il y a eu échec avant,
            et retient qui a vraiment répondu (pied de la réponse)."""
            fid = getattr(slot, "fournisseur_id", "")
            self.fournisseur_reel = nom_fournisseur(fid) or slot.fournisseur
            reel = (modele_reel or getattr(slot, "modele_reel", "") or "").strip()
            if not reel:
                reel = "auto" if (fid in ("freeai", "freellmapi")
                                  or slot.label.startswith("auto")) else slot.label
            self.modele_reel = reel
            if fid:
                self.derniers_etats.pop(fid, None)
            if self._relais_annonce or not self._echecs_en_attente:
                self._echecs_en_attente = []
                return
            echecs = [e for e in self._echecs_en_attente if e[0] is not slot]
            self._echecs_en_attente = []
            if not echecs:
                return
            self._relais_annonce = True
            premier, libelle, message = echecs[0]
            if message and getattr(premier, "local", False):
                texte = message
            else:
                texte = (f"{nom_affiche_slot(premier)} n'a pas répondu "
                         f"({raison_courte(libelle)}). "
                         f"{nom_affiche_slot(slot)} prend le relais.")
            self._emettre(texte)

        def noter_aucun_modele(self):
            """Tous les candidats ont échoué : le dire dans le chat."""
            if self._relais_annonce:
                return
            if not self._echecs_en_attente:
                # Rien d'essayé : le modèle choisi est déjà écarté pour la
                # session (clé, solde…). Le dire au lieu de se taire.
                tete = self.slots[0] if self.slots else None
                self._relais_annonce = True
                if tete is None:
                    self._emettre("Aucun modèle disponible : vérifie les clés "
                                  "dans Paramètres > API et Modèles.")
                else:
                    raison = (self.fournisseurs_off.get(tete.fournisseur)
                              or getattr(tete, "raison", ""))
                    self._emettre(
                        f"{nom_affiche_slot(tete)} est écarté "
                        f"({raison_courte(raison)}). Corrige-le dans Paramètres > "
                        "API et Modèles, puis Tester, ou choisis un autre modèle.")
                return
            self._relais_annonce = True
            premier, libelle, message = self._echecs_en_attente[0]
            if message:
                texte = message
            elif len(self._echecs_en_attente) == 1:
                texte = (f"{nom_affiche_slot(premier)} n'a pas répondu "
                         f"({raison_courte(libelle)}).")
            else:
                texte = (f"{nom_affiche_slot(premier)} n'a pas répondu "
                         f"({raison_courte(libelle)}), et aucun autre modèle "
                         "n'a pu prendre le relais.")
            self._emettre(texte)

    _ETAT_PONT_CLASSE = EtatPont
    return EtatPont


# ── État des fournisseurs (volet « API et Modèles ») ─────────────────────────
def etat_fournisseurs(config, cles_coffre, cles_appli, derniers_etats=None):
    config = valider_fournisseurs(config)
    derniers_etats = derniers_etats or {}
    urls_actives = {}
    for fid in FOURNISSEURS:
        if config[fid]["actif"]:
            urls_actives.setdefault(config[fid]["url"], []).append(fid)
    sortie = []
    for fid in FOURNISSEURS:
        entree = config[fid]
        local = est_local(fid)
        cle, source = cle_effective(fid, cles_coffre, cles_appli, entree["url"])
        dernier = derniers_etats.get(fid) or {}
        if not entree["actif"]:
            etat, message = "Éteint", ""
        elif not local and not cle:
            etat = "Clé absente"
            if (cles_coffre or {}).get(fid) or (cles_appli or {}).get(fid):
                message = ("L'adresse a changé : ta clé n'y est pas envoyée. "
                           "Colle la clé de cette adresse.")
            else:
                message = ("Aucune clé : saisis-en une dans l'appli"
                           + (" ou utilise celle du coffre."
                              if fid in CLES_COFFRE else "."))
        elif dernier.get("etat"):
            etat, message = dernier["etat"], dernier.get("message", "")
        else:
            etat, message = "Prêt", ""
        sortie.append({
            "id": fid,
            "nom": nom_fournisseur(fid),
            "groupe": "pc" if local else "ligne",
            "url": entree["url"],
            "modeles": list(entree["modeles"]),
            "actif": entree["actif"],
            "etat": etat,
            "indice_cle": (cle[-4:] if len(cle) >= 12 else "••••") if cle else "",
            "source_cle": source,
            "meme_url": len(urls_actives.get(entree["url"], [])) > 1
                        and entree["actif"],
            "contexte": entree["contexte"],
            "delai": entree["delai"],
            "message": message,
        })
    return sortie


# ── Tester un fournisseur ────────────────────────────────────────────────────
class _RedirectionRefusee(Exception):
    pass


class _GestionnaireRedirection(urllib.request.HTTPRedirectHandler):
    """Redirections suivies seulement vers le même hôte (et sans repasser
    en http) : la clé ne part jamais vers un autre hôte."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        ancien = urllib.parse.urlsplit(req.full_url)
        nouveau = urllib.parse.urlsplit(newurl)
        # Même origine exigée (hôte ET port) : un autre port local est un
        # autre service, la clé ne doit pas y partir.
        if ((nouveau.hostname or "").lower().rstrip(".")
                != (ancien.hostname or "").lower().rstrip(".")
                or nouveau.port != ancien.port
                or (ancien.scheme == "https" and nouveau.scheme != "https")):
            raise _RedirectionRefusee(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _classer_code_http(code):
    if code in (401, 403):
        return "Clé refusée", "clé refusée"
    if code == 402:
        return "Solde insuffisant", "solde insuffisant"
    if code == 429:
        return "Limite atteinte", "limite de débit"
    if code == 404:
        return "Injoignable", "modèle introuvable"
    if code >= 500:
        return "Injoignable", "serveur en erreur"
    return "Injoignable", "requête refusée"


def _message_sans_cle(texte, cle):
    texte = str(texte or "")
    if cle:
        texte = texte.replace(cle, "•••")
    texte = re.sub(r"(?i)bearer\s+\S+", "•••", texte)
    return texte[:200]


def _requete(url, cle, delai, corps=None):
    """GET (corps None) ou POST JSON. Renvoie (code, en_tetes, json|None).
    Lève _RedirectionRefusee / urllib.error.URLError / TimeoutError."""
    donnees = None
    entetes = {"Accept": "application/json", "User-Agent": "sam-agent/2.0"}
    if cle:
        entetes["Authorization"] = "Bearer " + cle
    if corps is not None:
        donnees = json.dumps(corps).encode("utf-8")
        entetes["Content-Type"] = "application/json"
    requete = urllib.request.Request(
        url, data=donnees, headers=entetes,
        method="POST" if corps is not None else "GET")
    ouvre = urllib.request.build_opener(_GestionnaireRedirection())
    try:
        with ouvre.open(requete, timeout=delai) as reponse:
            brut = reponse.read(2_000_000)
            try:
                charge = json.loads(brut.decode("utf-8", "replace"))
            except ValueError:
                charge = None
            return reponse.status, reponse.headers, charge
    except urllib.error.HTTPError as e:
        brut = b""
        try:
            brut = e.read(65536)
        except Exception:
            pass
        try:
            charge = json.loads(brut.decode("utf-8", "replace"))
        except ValueError:
            charge = None
        return e.code, e.headers, charge


def tester_fournisseur(fournisseur_id, entree_config, cle, delai_test=None):
    """Catalogue puis UNE très courte demande au 1er modèle non vide.

    Renvoie {fournisseur, etat, message, modele, duree_ms, catalogue}.
    Aucun test automatique : appelé seulement sur le bouton Tester."""
    debut = time.monotonic()
    nom = nom_fournisseur(fournisseur_id)
    local = est_local(fournisseur_id)
    url = nettoyer_url((entree_config or {}).get("url"), fournisseur_id) \
        or _CATALOGUE[fournisseur_id]["url"]
    modeles = [m for m in ((entree_config or {}).get("modeles") or [])
               if isinstance(m, str) and m.strip()]
    modele_demande = modeles[0].strip() if modeles else ""
    if delai_test is None:
        delai_test = min(int((entree_config or {}).get("delai") or DELAI_LOCAL_DEFAUT), 60) \
            if local else 30
    delai_test = max(0.05, float(delai_test))

    def resultat(etat, message, modele="", catalogue=None):
        return {
            "fournisseur": fournisseur_id,
            "etat": etat,
            "message": _message_sans_cle(message, cle),
            "modele": modele or "",
            "duree_ms": int((time.monotonic() - debut) * 1000),
            "catalogue": catalogue or [],
        }

    def reste():
        return max(0.05, delai_test - (time.monotonic() - debut))

    if not local and not cle:
        return resultat("Clé absente",
                        "Aucune clé : saisis-en une dans l'appli"
                        + (" ou utilise celle du coffre."
                           if fournisseur_id in CLES_COFFRE else "."))
    if not modele_demande:
        return resultat("Injoignable",
                        "Aucun modèle choisi : saisis un identifiant de modèle.")

    catalogue = []
    try:
        code, _entetes, charge = _requete(url + "/models", cle, reste())
    except _RedirectionRefusee:
        return resultat("Injoignable",
                        "Redirection vers un autre hôte refusée : "
                        "la clé n'a pas été envoyée.")
    except Exception:
        if local:
            return resultat("Injoignable", message_local_eteint(nom, url))
        return resultat("Injoignable",
                        f"{nom} injoignable ou délai dépassé.")
    if code == 200 and isinstance(charge, dict):
        for item in (charge.get("data") or [])[:500]:
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                catalogue.append(item["id"][:LONGUEUR_MAX_MODELE])
    elif code in (401, 402, 403, 429):
        etat, raison = _classer_code_http(code)
        return resultat(etat, f"{nom} : {raison} ({code}).", catalogue=catalogue)
    # 404 (Basalt : /models non documenté) ou autre : catalogue vide,
    # on teste quand même le modèle saisi.

    corps = {
        "model": modele_demande,
        "messages": [{"role": "user", "content": "Dis « ok »."}],
        "max_tokens": 8,
        "stream": False,
    }
    try:
        code, entetes, charge = _requete(
            url + "/chat/completions", cle, reste(), corps=corps)
    except _RedirectionRefusee:
        return resultat("Injoignable",
                        "Redirection vers un autre hôte refusée : "
                        "la clé n'a pas été envoyée.", catalogue=catalogue)
    except Exception:
        if local:
            return resultat("Injoignable", message_local_eteint(nom, url),
                            catalogue=catalogue)
        return resultat("Injoignable",
                        f"{nom} injoignable ou délai dépassé.",
                        catalogue=catalogue)
    if code != 200:
        etat, raison = _classer_code_http(code)
        detail = ""
        if isinstance(charge, dict):
            erreur = charge.get("error")
            if isinstance(erreur, dict):
                detail = str(erreur.get("message") or "")
            elif isinstance(erreur, str):
                detail = erreur
        message = f"{nom} : {raison} ({code})."
        if detail:
            message += " " + _message_sans_cle(detail, cle)
        if local and code == 404:
            message = (f"{nom} répond, mais le modèle « {modele_demande} » "
                       "est introuvable (404). Vérifie son identifiant.")
        return resultat(etat, message, catalogue=catalogue)
    modele_reel = ""
    if entetes is not None:
        modele_reel = (entetes.get("x-routed-via") or "").strip()
    if not modele_reel and isinstance(charge, dict):
        modele_reel = str(charge.get("model") or "").strip()
    if not modele_reel:
        modele_reel = "auto" if modele_demande.startswith("auto") else modele_demande
    return resultat("Prêt", f"{nom} répond.", modele=modele_reel,
                    catalogue=catalogue)
