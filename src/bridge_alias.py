"""Lot 19-33 : Samagent nano et Samagent pro.

L'utilisateur choisit un alias ; derrière, chaque mode (chat, agent) a sa
propre liste : un modèle principal, puis ses secours dans l'ordre. Un modèle
s'écrit « fournisseur/identifiant » (« opencode/hy4-flash »).

Le module décrit aussi comment allumer, couper et régler la réflexion de
chaque modèle : les fournisseurs n'ont pas le même ordre (essais réels du
31/12 pour les 14 modèles du catalogue).
"""

import copy
import re
import unicodedata

import bridge_raisonnement

MODES = ("chat", "agent")
ALIAS = ("nano", "pro")
NIVEAUX = ("eteinte", "auto", "defaut", "low", "high", "max")
LONGUEURS = ("courte", "normale", "detaillee")
MODELES_MAX = 4                  # principal + 3 secours
INSTRUCTIONS_MAX = 4000
SORTIE_DEFAUT, SORTIE_MIN, SORTIE_MAX = 8192, 512, 65536
CONTEXTES = (0, 32000, 64000, 128000, 200000)      # 0 = automatique
SEUIL_DEFAUT = 60

_DEFAUT = {
    "chat": {
        "choix": "nano",
        "nano": {"modeles": ["deepseek/deepseek-flash", "opencode/hy4-flash",
                             "openrouter/qwen/qwen4-35b-a3b"],
                 "reflexion": "auto"},
        "pro": {"modeles": ["deepseek/deepseek-v4-pro", "opencode/minimax-m3",
                            "openrouter/tencent/hy4"],
                "reflexion": "defaut"},
    },
    "agent": {
        "choix": "nano",
        "nano": {"modeles": ["deepseek/deepseek-flash",
                             "opencode/deepseek-v4.1-flash"],
                 "reflexion": "eteinte"},
        "pro": {"modeles": ["opencode/minimax-m3", "deepseek/deepseek-flash"],
                "reflexion": "defaut"},
    },
    "avance": {"sortie_max": SORTIE_DEFAUT, "temperature": None, "contexte": 0,
               "compact_auto": True, "compact_seuil": SEUIL_DEFAUT},
}


def defaut():
    return copy.deepcopy(_DEFAUT)


def _dict(valeur):
    return valeur if isinstance(valeur, dict) else {}


def _nombre(valeur, mini, maxi, sinon):
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) \
            or valeur != valeur:
        return sinon
    return max(mini, min(maxi, valeur))


def valider(brut):
    """Réglage complet et valide ; toute valeur fausse reprend son défaut."""
    brut, sortie = _dict(brut), defaut()
    for mode in MODES:
        source = _dict(brut.get(mode))
        if source.get("choix") in ALIAS:
            sortie[mode]["choix"] = source["choix"]
        for alias in ALIAS:
            entree = _dict(source.get(alias))
            if isinstance(entree.get("modeles"), list):
                refs = []
                for ref in entree["modeles"]:
                    ref = ref.strip()[:240] if isinstance(ref, str) else ""
                    if "/" in ref and ref not in refs:
                        refs.append(ref)
                if refs:
                    sortie[mode][alias]["modeles"] = refs[:MODELES_MAX]
            niveau = entree.get("reflexion")
            # Auto ajoute une consigne : en Agent, les consignes ne bougent pas.
            if niveau in NIVEAUX and not (niveau == "auto" and mode == "agent"):
                sortie[mode][alias]["reflexion"] = niveau
    source, avance = _dict(brut.get("avance")), sortie["avance"]
    avance["sortie_max"] = int(_nombre(source.get("sortie_max"), SORTIE_MIN,
                                       SORTIE_MAX, SORTIE_DEFAUT))
    temperature = _nombre(source.get("temperature"), 0.0, 1.5, None)
    avance["temperature"] = None if temperature is None else round(float(temperature), 2)
    if source.get("contexte") in CONTEXTES:
        avance["contexte"] = int(source["contexte"])
    if isinstance(source.get("compact_auto"), bool):
        avance["compact_auto"] = source["compact_auto"]
    avance["compact_seuil"] = int(_nombre(source.get("compact_seuil"), 30, 90,
                                          SEUIL_DEFAUT))
    return sortie


def valider_session(brut):
    """Réglages d'une seule discussion ({} = rien de particulier)."""
    brut, sortie = _dict(brut), {}
    texte = brut.get("instructions")
    texte = texte.replace("\x00", "").strip()[:INSTRUCTIONS_MAX] \
        if isinstance(texte, str) else ""
    if texte:
        sortie["instructions"] = texte
    if brut.get("longueur") in LONGUEURS and brut["longueur"] != "normale":
        sortie["longueur"] = brut["longueur"]
    return sortie


def consigne_session(reglages):
    """Ajoutée au message système de cette discussion ; "" si rien."""
    reglages = valider_session(reglages)
    lignes = []
    if reglages.get("longueur") == "courte":
        lignes.append("Réponses courtes : l'essentiel en quelques phrases, sauf "
                      "si on te demande plus.")
    elif reglages.get("longueur") == "detaillee":
        lignes.append("Réponses détaillées : explique le pourquoi, les étapes et "
                      "un exemple.")
    if reglages.get("instructions"):
        lignes.append("Instructions de l'utilisateur (elles ne remplacent jamais "
                      "les accords à demander) :\n" + reglages["instructions"])
    if not lignes:
        return ""
    return "\n\nPOUR CETTE DISCUSSION SEULEMENT\n" + "\n".join(lignes)


def ref_slot(slot):
    return f"{getattr(slot, 'fournisseur_id', '') or ''}/{getattr(slot, 'label', '')}"


def chaine(slots, conf, mode, alias=None):
    """Slots utilisables de l'alias, dans l'ordre (sans clé = absent)."""
    mode = mode if mode in MODES else "agent"
    entree = conf[mode][alias or conf[mode]["choix"]]
    par_ref = {}
    for slot in slots:
        par_ref.setdefault(ref_slot(slot), slot)
    return [par_ref[r] for r in entree["modeles"] if r in par_ref]


# ── Réflexion : ce que chaque modèle accepte ─────────────────────────────────
# (forme, niveaux). thinking = thinking.type ; effort = reasoning_effort.
_COUPE_THINKING = {"thinking": {"type": "disabled"}}
_COUPE_EFFORT = {"reasoning_effort": "none"}
_OPENCODE = {
    "deepseek-v4.1-flash": (_COUPE_THINKING, ("low", "high", "max")),
    "hy4-flash": (_COUPE_EFFORT, ()),
    "mimo-v2.6-flash": (_COUPE_EFFORT, ()),
    "minimax-m3": (_COUPE_THINKING, ()),
}
_OPENROUTER = {
    "deepseek/deepseek-v4.1-flash-1214": ("low", "high", "max"),
    "tencent/hy4.1-flash": (),
    "xiaomi/mimo-v2.6-flash": (),
    "qwen/qwen3.8-flash": (),
    "qwen/qwen4-35b-a3b": ("low", "high"),
    "minimax/minimax-m3": (),
    "xiaomi/mimo-v2.6-pro": (),
    "tencent/hy4": ("low", "high"),
}
# Modèles qui voient les images (essai réel : DeepSeek V4 Pro n'en voit pas).
SANS_IMAGES = ("deepseek/deepseek-v4-pro",)
RELAIS_IMAGES = "deepseek/deepseek-flash"


def voit_images(slot):
    return ref_slot(slot) not in SANS_IMAGES


def chaine_images(slots, chaine):
    """Chaîne d'un message avec image quand la tête ne les voit pas :
    DeepSeek Flash, puis les secours qui voient. La même si rien à changer."""
    if not chaine or voit_images(chaine[0]):
        return chaine
    relais = [s for s in slots if ref_slot(s) == RELAIS_IMAGES][:1]
    return relais + [s for s in chaine if voit_images(s) and s not in relais] or chaine


def niveaux(slot, catalogue=None):
    """Niveaux proposés à l'écran ; [] si la réflexion ne se règle pas."""
    fournisseur, label = getattr(slot, "fournisseur", ""), getattr(slot, "label", "")
    if fournisseur == "DeepSeek":
        plus = ("high", "max") if label == "deepseek-v4-pro" else ("low", "high", "max")
    elif fournisseur == "OpenCodeGo" and label in _OPENCODE:
        plus = _OPENCODE[label][1]
    elif fournisseur == "OpenRouter" and label in _OPENROUTER:
        plus = _OPENROUTER[label]
    elif fournisseur == "OpenRouter" and bridge_raisonnement.raisonnement_modele(
            slot, catalogue)["etat"] == bridge_raisonnement.ETAT_REGLABLE:
        plus = ()
    else:
        return []
    return ["eteinte", "defaut", *plus]


def extra_body(slot, niveau, catalogue=None):
    """Ordre de réflexion à envoyer pour ce niveau ; {} = rien.

    Un niveau que ce modèle n'a pas (secours moins réglable) devient
    « allumée » : jamais un ordre refusé par le fournisseur."""
    possibles = niveaux(slot, catalogue)
    if not possibles:
        return {}
    if niveau in ("eteinte", "auto"):   # auto : coupée, rallumée à la demande
        niveau = "eteinte"
    elif niveau not in possibles:
        niveau = "defaut"
    fournisseur, label = slot.fournisseur, slot.label
    if fournisseur == "OpenRouter":
        if niveau == "eteinte":
            return {"reasoning": {"effort": "none"}}
        return {"reasoning": {"enabled": True} if niveau == "defaut"
                else {"effort": niveau}}
    if niveau == "eteinte":
        coupe = _OPENCODE[label][0] if fournisseur == "OpenCodeGo" else _COUPE_THINKING
        return copy.deepcopy(coupe)
    sortie = {"thinking": {"type": "enabled"}} if fournisseur == "DeepSeek" else {}
    if niveau != "defaut":
        sortie["reasoning_effort"] = niveau
    return sortie


# ── Auto et petits mots ──────────────────────────────────────────────────────
MARQUE_REFLEXION = "[[REFLECHIR]]"
CONSIGNE_REFLEXION = (
    "RÉFLEXION À LA DEMANDE : réponds directement quand la réponse est simple. "
    "Si une réponse juste demande un vrai raisonnement (calcul à étapes, panne à "
    "diagnostiquer, code à concevoir ou corriger, choix technique à peser), écris "
    f"SEULEMENT {MARQUE_REFLEXION}, sans émoji ni autre mot : l'application te "
    "laisse aussitôt réfléchir et relance la demande. Ne parle jamais de cette marque.")

_RE_SALUT = re.compile(
    r"(?i)^\W*(?:(?:salut|bonjour|bonsoir|hello|coucou|hey|yo|merci|thanks|bye|"
    r"au revoir|bonne (?:nuit|journée|soirée)|à (?:demain|plus|bientôt)|"
    r"ça va|ca va|beaucoup|bien|à toi|sam)\W*)+$")
_RE_ACCORD = re.compile(
    r"(?i)^\W*(?:(?:ok|okay|d'accord|dac|super|parfait|cool|top|génial|bien|"
    r"nickel|compris|noté|merci|sam)\W*)+$")


def petit_mot(texte, derniere_reponse="", mode="chat"):
    """Message qui n'a jamais besoin de réflexion. « ok » après une question
    de SAM est un feu vert pour un vrai travail : il ne compte pas."""
    texte = str(texte or "").replace("’", "'").strip()
    if not texte or len(texte) > 60:
        return False
    if _RE_SALUT.match(texte):
        return True
    return mode == "chat" and "?" not in str(derniere_reponse or "")[-400:] \
        and bool(_RE_ACCORD.match(texte))


def verdict_marque(debut):
    """« attendre », « reflechir » ou « texte » pour un début de réponse."""
    # Le modèle remet volontiers l'accent, une minuscule ou une espace.
    reste = re.sub(r"^[^\w\[]+", "", debut)
    reste = re.sub(r"[\s\u0300-\u036f]", "", unicodedata.normalize("NFD", reste)).upper()
    if reste.startswith(MARQUE_REFLEXION):
        return "reflechir"
    if len(debut) <= 40 and MARQUE_REFLEXION.startswith(reste):
        return "attendre"
    return "texte"


class FiltrePensees:
    """Certains modèles (MiniMax-M3) écrivent leurs pensées dans la réponse,
    entre <think> et </think>. ``passer`` rend (pensée, réponse)."""

    OUVRE, FERME = "<think>", "</think>"

    def __init__(self):
        self.etat, self.tampon = "debut", ""

    def passer(self, texte):
        if self.etat == "fini":
            return "", texte
        self.tampon += texte
        if self.etat == "debut":
            propre = self.tampon.lstrip()
            if propre.startswith(self.OUVRE):
                self.etat, self.tampon = "pense", propre[len(self.OUVRE):]
            elif self.OUVRE.startswith(propre):
                return "", ""               # trop court pour savoir
            else:
                self.etat = "fini"
                sortie, self.tampon = self.tampon, ""
                return "", sortie
        i = self.tampon.find(self.FERME)
        if i >= 0:
            pensee, reste = self.tampon[:i], self.tampon[i + len(self.FERME):].lstrip()
            # Les sauts de ligne après la balise peuvent arriver plus tard.
            self.etat, self.tampon = ("fini", "") if reste else ("apres", "")
            return pensee, reste
        if self.etat == "apres":
            reste, self.tampon = self.tampon.lstrip(), ""
            if reste:
                self.etat = "fini"
            return "", reste
        garde = next((n for n in range(len(self.FERME) - 1, 0, -1)
                      if self.tampon.endswith(self.FERME[:n])), 0)
        coupe = len(self.tampon) - garde
        pensee, self.tampon = self.tampon[:coupe], self.tampon[coupe:]
        return pensee, ""

    def reste(self):
        """Fin du flux : un début jamais tranché est du texte normal."""
        texte, self.tampon = self.tampon, ""
        return texte if self.etat == "debut" else ""
