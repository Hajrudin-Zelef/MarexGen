"""Surcharge de modèles côté pont : le backend ``agent_chat.py`` reste inchangé.

Les listes de modèles du CLI datent d'avant la mise à jour DeepSeek V4.1
Flash 1214. Le pont doit servir les slugs courants (OpenRouter) sans
modifier le fichier backend gelé : ``appliquer(agent_chat)`` remplace
l'ancien slug dans ``OPENROUTER_MODELES`` et complète ``PRIX``, puis
renvoie la fonction de restauration (appelée par ``desappliquer`` de
``bridge_patches``).
"""

# Slug OpenRouter de la mise à jour DeepSeek V4.1 Flash 1214 (2026-12-14).
SLUG_OPENROUTER_ANCIEN = "deepseek/deepseek-v4.1-flash"
SLUG_OPENROUTER_COURANT = "deepseek/deepseek-v4.1-flash-1214"
# Alias dynamique conservé en secours (il pointe sur le même modèle) : son
# tarif suit aussi le 1214.
SLUG_OPENROUTER_ALIASE = "~deepseek/deepseek-flash-latest"
# Tarif OpenRouter du 1214, en $ par million (entrée, cache, sortie).
TARIF_OPENROUTER_COURANT = (0.034, 0.009, 0.46)

# Lot 19-33 : tarifs publics du 31/12/2026, même forme. OpenCode Go est un
# abonnement : ces montants disent ce que l'usage vaut, pas ce qui est facturé.
TARIFS_CATALOGUE = {
    "tencent/hy4.1-flash": (0.035, 0.0015, 0.1405),
    "xiaomi/mimo-v2.6-flash": (0.14, 0.0028, 0.28),
    "qwen/qwen3.8-flash": (0.15, 0.016, 0.47),
    "qwen/qwen4-35b-a3b": (0.02, 0.02, 0.15),
    "minimax/minimax-m3": (0.3, 0.06, 1.2),
    "xiaomi/mimo-v2.6-pro": (0.435, 0.0036, 0.87),
    "tencent/hy4": (0.417, 0.021, 1.2505),
    "deepseek-v4.1-flash": (0.15, 0.003, 0.6),
    "hy4-flash": (0.07, 0.003, 0.281),
    "mimo-v2.6-flash": (0.14, 0.0028, 0.28),
    "minimax-m3": (0.3, 0.06, 1.2),
}

_ABSENT = object()


def appliquer(agent_chat):
    """Pose le slug OpenRouter 1214 et son tarif ; renvoie la restauration.

    - l'ancien slug est remplacé sur place (même position, même liste de
      replis) ; si absent, le slug courant est ajouté en fin ;
    - doublons éliminés ;
    - ``PRIX`` gagne le tarif du slug courant et de l'alias (qui lui-même
      sert le 1214) ;
    - la fonction renvoyée restaure liste et tarifs à l'état d'origine
      (suppression des clés absentes avant l'application).
    """
    liste_avant = agent_chat.OPENROUTER_MODELES
    prix_avant = {cle: agent_chat.PRIX.get(cle, _ABSENT)
                  for cle in (SLUG_OPENROUTER_COURANT, SLUG_OPENROUTER_ALIASE,
                              *TARIFS_CATALOGUE)}

    modeles = []
    for modele in liste_avant:
        modele = SLUG_OPENROUTER_COURANT if modele == SLUG_OPENROUTER_ANCIEN else modele
        if modele not in modeles:
            modeles.append(modele)
    if SLUG_OPENROUTER_COURANT not in modeles:
        modeles.append(SLUG_OPENROUTER_COURANT)

    agent_chat.OPENROUTER_MODELES = modeles
    agent_chat.PRIX[SLUG_OPENROUTER_COURANT] = TARIF_OPENROUTER_COURANT
    agent_chat.PRIX[SLUG_OPENROUTER_ALIASE] = TARIF_OPENROUTER_COURANT
    for cle, tarif in TARIFS_CATALOGUE.items():
        agent_chat.PRIX.setdefault(cle, tarif)

    def restaurer():
        agent_chat.OPENROUTER_MODELES = liste_avant
        for cle, valeur in prix_avant.items():
            if valeur is _ABSENT:
                agent_chat.PRIX.pop(cle, None)
            else:
                agent_chat.PRIX[cle] = valeur

    return restaurer
