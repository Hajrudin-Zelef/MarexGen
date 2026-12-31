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
                  for cle in (SLUG_OPENROUTER_COURANT, SLUG_OPENROUTER_ALIASE)}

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

    def restaurer():
        agent_chat.OPENROUTER_MODELES = liste_avant
        for cle, valeur in prix_avant.items():
            if valeur is _ABSENT:
                agent_chat.PRIX.pop(cle, None)
            else:
                agent_chat.PRIX[cle] = valeur

    return restaurer
