"""Lot 19-51 : réglages des agents (partie 10 du brief).

On enregistre seulement ce que l'utilisateur a changé, pour qu'une mise
à jour améliore les textes d'origine sans écraser les siens. Une valeur
fausse reprend son défaut, sans casser le reste. « Revenir à
l'original » efface le changement.

Forme enregistrée (les changements, rien d'autre) :

    {"actifs": false,                    # agents allumés (défaut oui)
     "mode_chat": "demande",             # "necessaire" (défaut) ou
                                         # "demande" = seulement si je
                                         # le demande
     "monnaie": "EUR",                   # défaut "XOF" (FCFA)
     "agents": {"acheteur": {"actif": false, "nom": "…", "quand": "…",
                             "instructions": "…",
                             "sources": ["internet"],
                             "mots_max": 200,
                             "modele": "automatique" ou
                                       "fournisseur/identifiant"}}}

Interface pour le pont (partie B) :

    defauts()                 réglages complets d'origine.
    valider(changements)      changements nettoyés : valeurs fausses,
                              inconnues ou égales au défaut retirées
                              (donc un retour à l'original efface).
    resoudre(changements)     réglages complets en vigueur : défauts +
                              changements validés. Chaque agent porte
                              aussi son "id".
    appliquer(changements, chemin, valeur)
                              nouveau dict de changements après le
                              réglage d'une valeur ; chemin : "actifs",
                              "mode_chat", "monnaie" ou
                              ("agents", id, champ). Une valeur égale
                              au défaut efface le changement.
    revenir_original(changements, agent_id=None)
                              efface les changements d'un agent, ou de
                              tous si agent_id est None (les réglages
                              généraux restent).
    MONNAIES                  codes acceptés : XOF, EUR et les monnaies
                              des cours BCE que prix.taux_bce connaît.
    LIMITES                   bornes des champs, pour l'écran.
"""

import copy

import agents_consignes

# XOF et EUR sont à parité fixe ; les autres viennent des cours BCE
# (prix.taux_bce). Une monnaie hors de cette liste reprend XOF.
MONNAIES = (
    "XOF", "EUR", "USD", "GBP", "CHF", "JPY", "CAD", "AUD", "CNY",
    "BGN", "CZK", "DKK", "HUF", "PLN", "RON", "SEK", "ISK", "NOK",
    "TRY", "BRL", "HKD", "IDR", "ILS", "INR", "KRW", "MXN", "MYR",
    "NZD", "PHP", "SGD", "THB", "ZAR",
)

MODES_CHAT = ("necessaire", "demande")
MODELE_AUTOMATIQUE = "automatique"

LIMITES = {
    "nom": 40,                 # caractères
    "quand": 200,              # caractères
    "instructions": 6000,      # caractères
    "mots_max_min": 50,        # mots du résumé
    "mots_max_max": 1500,
    "modele": 240,             # caractères de la référence
}

_CHAMPS_AGENT = ("actif", "nom", "quand", "instructions", "sources",
                 "mots_max", "modele")


def defauts():
    """Réglages complets d'origine (les 10 agents de la partie 11)."""
    return {
        "actifs": True,
        "mode_chat": "necessaire",
        "monnaie": "XOF",
        "agents": {
            a["id"]: {
                "id": a["id"],
                "actif": True,
                "nom": a["nom"],
                "quand": a["quand"],
                "instructions": a["instructions"],
                "sources": list(a["sources"]),
                "mots_max": a["mots_max"],
                "modele": MODELE_AUTOMATIQUE,
            }
            for a in agents_consignes.AGENTS
        },
    }


def _texte(valeur, maxi):
    """Texte nettoyé, ou None si faux : pas un texte, vide, ou plus
    long que la limite (on ne coupe pas en silence, le défaut revient)."""
    if not isinstance(valeur, str):
        return None
    propre = valeur.replace("\x00", "").strip()
    if not propre or len(propre) > maxi:
        return None
    return propre


def _sources(valeur):
    """Liste de sources valide (ordre fixe, sans doublon), ou None.
    La liste vide est valable : l'agent ne cherche nulle part, il lui
    reste l'outil de calcul."""
    if not isinstance(valeur, list):
        return None
    choisies = [s for s in agents_consignes.SOURCES if s in valeur]
    if len(choisies) != len(set(valeur)):
        return None                     # une source inconnue : faux
    return choisies


def _modele(valeur):
    if valeur == MODELE_AUTOMATIQUE:
        return MODELE_AUTOMATIQUE
    propre = _texte(valeur, LIMITES["modele"])
    if propre is None or "/" not in propre \
            or any(c.isspace() for c in propre):
        return None
    fournisseur, _, identifiant = propre.partition("/")
    if not fournisseur or not identifiant:
        return None
    return propre


def _champ_agent(champ, valeur):
    """Valeur validée d'un champ d'agent, ou None si fausse."""
    if champ == "actif":
        return valeur if isinstance(valeur, bool) else None
    if champ == "nom":
        return _texte(valeur, LIMITES["nom"])
    if champ == "quand":
        return _texte(valeur, LIMITES["quand"])
    if champ == "instructions":
        return _texte(valeur, LIMITES["instructions"])
    if champ == "sources":
        return _sources(valeur)
    if champ == "mots_max":
        if isinstance(valeur, bool) or not isinstance(valeur, int):
            return None
        if LIMITES["mots_max_min"] <= valeur <= LIMITES["mots_max_max"]:
            return valeur
        return None
    if champ == "modele":
        return _modele(valeur)
    return None


def valider(changements):
    """Changements nettoyés, prêts à enregistrer. Tout ce qui est faux,
    inconnu ou déjà égal au défaut disparaît : le fichier ne garde que
    les vrais changements de l'utilisateur."""
    if not isinstance(changements, dict):
        return {}
    origine = defauts()
    sortie = {}
    if isinstance(changements.get("actifs"), bool) \
            and changements["actifs"] != origine["actifs"]:
        sortie["actifs"] = changements["actifs"]
    if changements.get("mode_chat") in MODES_CHAT \
            and changements["mode_chat"] != origine["mode_chat"]:
        sortie["mode_chat"] = changements["mode_chat"]
    monnaie = changements.get("monnaie")
    if isinstance(monnaie, str) and monnaie.upper() in MONNAIES \
            and monnaie.upper() != origine["monnaie"]:
        sortie["monnaie"] = monnaie.upper()
    agents = changements.get("agents")
    if isinstance(agents, dict):
        gardes = {}
        for identifiant, champs in agents.items():
            if identifiant not in origine["agents"] \
                    or not isinstance(champs, dict):
                continue
            propres = {}
            for champ in _CHAMPS_AGENT:
                if champ not in champs:
                    continue
                valeur = _champ_agent(champ, champs[champ])
                if valeur is not None \
                        and valeur != origine["agents"][identifiant][champ]:
                    propres[champ] = valeur
            if propres:
                gardes[identifiant] = propres
        if gardes:
            sortie["agents"] = gardes
    return sortie


def resoudre(changements):
    """Réglages complets en vigueur : les défauts, avec les changements
    validés par-dessus."""
    sortie = defauts()
    propres = valider(changements)
    for cle in ("actifs", "mode_chat", "monnaie"):
        if cle in propres:
            sortie[cle] = propres[cle]
    for identifiant, champs in propres.get("agents", {}).items():
        sortie["agents"][identifiant].update(champs)
    return sortie


def appliquer(changements, chemin, valeur):
    """Nouveaux changements après le réglage d'une valeur (l'écran
    envoie une valeur à la fois). Remettre la valeur d'origine efface
    le changement ; une valeur fausse ne change rien."""
    sortie = copy.deepcopy(valider(changements))
    if chemin in ("actifs", "mode_chat", "monnaie"):
        sortie[chemin] = valeur
        return valider(sortie)
    if isinstance(chemin, (tuple, list)) and len(chemin) == 3 \
            and chemin[0] == "agents" and chemin[2] in _CHAMPS_AGENT \
            and agents_consignes.agent_par_id(chemin[1]) is not None:
        sortie.setdefault("agents", {}).setdefault(chemin[1], {})[
            chemin[2]] = valeur
        return valider(sortie)
    return sortie


def revenir_original(changements, agent_id=None):
    """« Revenir à l'original » : efface les changements d'un agent,
    ou de tous les agents si agent_id est None. Les réglages généraux
    (allumés, mode Chat, monnaie) restent."""
    sortie = valider(changements)
    if agent_id is None:
        sortie.pop("agents", None)
    elif isinstance(sortie.get("agents"), dict):
        sortie["agents"].pop(agent_id, None)
        if not sortie["agents"]:
            sortie.pop("agents")
    return sortie
