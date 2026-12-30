"""Browse-1 : vrai navigateur via le binaire `browse` (MCP + extension).

`agent_chat.py` / `navigateur.py` restent inchangés : tout est consigne
(par tour, via ``bridge.consignes_app``) + détection (commande IPC
``browse_statut``). Le kernel d'open-interpreter étant un sous-processus
séparé, aucun patch runtime ne peut y injecter un canal : la consigne donne
le snippet CLI exact, avec repli Playwright quand `browse` est absent.

Lot 19-2 : Browse est cherché par outils.py (PATH d'abord, puis état
partagé et dossiers Outils) ; hors PATH, les consignes donnent son
chemin complet dans chaque commande. Même règle pour navigateur.py :
chemin complet partout où il est cité, avec l'exemple exact — c'est un
module à importer (ouvrir/cliquer), pas une commande à lancer.
"""

import os
import shutil

import browse_appel
import outils

CANAUX = {"chrome": "chrome", "edge": "msedge"}
PORTS_RELAIS = (19988, 19990, 19991, 19992, 19993, 19994, 19995, 19996, 19997)

# navigateur.py vit à la racine de l'appli, à côté d'agent_chat.py
# (ce fichier est dans src/) : chemin complet, jamais deviné par SAM.
CHEMIN_NAVIGATEUR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "navigateur.py")


def exemple_navigateur(chemin=None):
    """Exemple exact pour ouvrir une page avec navigateur.py : un module
    (ouvrir rend le titre, cliquer clique un texte), pas un programme —
    ``python navigateur.py`` ne ferait rien."""
    chemin = chemin or CHEMIN_NAVIGATEUR
    dossier = os.path.dirname(chemin)
    return (
        f"navigateur.py est à {chemin} — c'est un module à importer, "
        "pas une commande. Exemple exact, en Python : "
        f"import sys; sys.path.insert(0, {dossier!r}); import navigateur; "
        "print(navigateur.ouvrir(\"https://exemple.fr\")) "
        "(rend le titre de la page ; navigateur.cliquer(\"texte du lien\") "
        "clique ; il ne rend pas le texte de la page)")


def statut_browse(lequel=None, executer=None):
    """Détection sans crash : binaire présent ? relais joignable ?

    ``lequel`` / ``executer`` sont injectables pour les tests (défauts :
    outils.chemin — PATH, état partagé, dossiers Outils — /
    ``browse_appel.lancer``). Tout échec → repli sûr, jamais d'exception
    vers le pont.
    """
    exe = lequel("browse") if lequel else outils.chemin("browse")
    if not exe:
        return {"installe": False, "relais": False, "navigateurs": []}
    try:
        # Lot 19-4 : sortie en fichier provisoire (browse_appel) — un
        # premier `browse status` peut démarrer le relais, qui garderait
        # le tuyau de capture_output ouvert. ``executer`` injecté (tests)
        # garde l'ancienne forme d'appel.
        acheve = (executer([exe, "status"], capture_output=True, timeout=5)
                  if executer else browse_appel.lancer([exe, "status"], 5))
        joint = acheve.returncode == 0
    except Exception:
        joint = False
    return {"installe": True, "relais": bool(joint), "navigateurs": []}


# Browse absent : ouvrir un site marche quand même, dans le navigateur du PC.
SANS_BROWSE = (
    "Ouvrir un site pour l'utilisateur : sites.py ouvrir, dans son navigateur "
    "habituel, sans poser de question. Agir avec ses comptes : impossible sans "
    "Browse ; dis « Il manque Browse, qui sert à agir dans ton navigateur », "
    "puis une ligne seule :::carte {\"type\":\"outil-manquant\","
    "\"outil\":\"browse\"} ::: (bouton vers Paramètres > Outils), "
    "sans commande à taper. Tu ne lances jamais l'outil d'installation "
    "des outils et tu n'écris jamais leur état.")


def _commande_browse(chemin_browse):
    """« browse » s'il est dans le PATH (commandes inchangées), sinon
    son chemin complet entre guillemets dans chaque commande."""
    if not chemin_browse or shutil.which("browse") == chemin_browse:
        return "browse"
    return f'"{chemin_browse}"'


def consignes_browse(navigateur="chromium", web_defaut=True, browse=None,
                     page_sans_fenetre=False, chemin_browse=None,
                     chemin_navigateur=None, chromium=True):
    """Lignes de consigne Browse pour le tour (liste, éventuellement vide).

    Lot 14d : ``page_sans_fenetre`` actif → Browse ne sert qu'aux cas
    browse (connecté, connexions, paiements, captchas, adresses locales,
    refus page.py) ; lire une page publique passe par page.py (consigne
    PAGE du pont). Éteint : textes inchangés.
    Lot 19-2 : ``chemin_browse`` hors PATH → chemin complet dans les
    commandes ; navigateur.py toujours en chemin complet + exemple.
    Lot 19-6 : ``chromium`` faux (module éteint ou pas téléchargé) →
    navigateur.py n'est plus cité ; Browse, ou Playwright avec Edge ou
    Chrome ; aucun des trois, la carte Allumer de Chromium."""
    if not web_defaut:
        return []
    browse = browse or {}
    exemple = exemple_navigateur(chemin_navigateur)
    cas = ("cas browse seulement (connecté, connexions, paiements, captchas, "
           "adresses locales, refus page.py ; page publique à lire = page.py) : "
           if page_sans_fenetre else "")
    if browse.get("installe"):
        b = _commande_browse(chemin_browse)
        return [
            "NAVIGATEUR (Browse, vrai navigateur avec tes logins) : " + cas
            + "commence "
            "directement par l'action ; `" + b + " status` seulement si une "
            "commande échoue (puis `" + b + " install` / `" + b + " pair` pour "
            "appairer l'extension). VITESSE : chaque exécution séparée coûte "
            "plusieurs secondes, donc fais en UNE seule exécution tout ce qui "
            "est déjà décidé (ouvrir, puis défiler, puis lire) ; une nouvelle "
            "exécution seulement si tu dois lire la page avant de choisir. Le "
            "handoff reste seul dans son exécution. Tout subprocess vers browse : "
            "timeout=40, jamais sans limite, et sortie dans un fichier "
            "provisoire, jamais capture_output (le relais de browse garde le "
            "tuyau ouvert et l'appel attend 45 s) : import tempfile ; "
            "f = tempfile.TemporaryFile() ; subprocess.run([browse, …], "
            "stdout=f, stderr=subprocess.STDOUT, timeout=40) ; f.seek(0) ; "
            "print(f.read().decode('utf-8', 'replace')). navigate avec "
            "\"waitUntil\":\"domcontentloaded\",\"timeout\":12000 dans --json. Pas "
            "de pause (sleep) sauf si l'utilisateur veut voir lentement ; pas de "
            "capture de contrôle, l'utilisateur voit la page en direct. "
            "CLI : `" + b + " "
            "navigate <url>` (nouvel onglet en fond, retourne "
            "l'id ; `--tab <id>` pour réutiliser ; `--json "
            "'{\"url\":...,\"allowedOrigins\":[...]}' pour restreindre le domaine, "
            "`readOnly:true` pour consulter sans toucher), `" + b + " snapshot --tab "
            "<id>` (refs e12), `" + b + " click/fill/type e12 --tab <id>`, "
            "`" + b + " press Enter --tab <id>`, "
            "`" + b + " screenshot/network/console/recording --tab <id>`. "
            "Défiler : `" + b + " press PageDown --tab <id>` (`--count 3` pour aller "
            "plus loin, `End`/`Home` pour le bas/haut ; lentement = plusieurs "
            "appels avec une pause d'une seconde). Option inconnue : une seule "
            "fois `" + b + " <outil> --help`, jamais `" + b + " --help` en boucle.",
            "HANDOFF Browse (login, 2FA, paiement, captcha/Cloudflare) : "
            "`" + b + " handoff \"message\" <tab>` affiche une carte dans le "
            "navigateur — l'utilisateur fait la partie humaine puis clique "
            "Continue (seul un vrai clic termine ; `continued` = cliqué, pas "
            "vérifié : relis toujours la page après). Ne résous jamais un "
            "captcha ou un Cloudflare toi-même : handoff systématique. "
            "Garde-fous honnêtes : `allowedOrigins` limite les navigations "
            "(pas les fetch de la page), `readOnly` bloque les clics (pas "
            "`eval`) — ne jamais ouvrir dans Browse une page que "
            "l'utilisateur ne veut pas exposer.",
        ]
    if navigateur in CANAUX:
        nom = "Chrome" if navigateur == "chrome" else "Edge"
        repli = (" ; repli : " + exemple + ". " if chromium else
                 " ; aucun navigateur de secours sur ce PC. ")
        return [
            "NAVIGATEUR : Browse non installé ou non appairé — " + cas
            + "pilote " + nom
            + " en visible (playwright channel='"
            + CANAUX[navigateur] + "', headless=False) pour que "
            + "l'utilisateur voie la "
            + ("page" if page_sans_fenetre else "recherche")
            + repli
            + "Ne scrape jamais en code aveugle. " + SANS_BROWSE,
        ]
    if not chromium:
        return [
            "NAVIGATEUR : " + cas
            + "aucun navigateur de secours sur ce PC (Chromium pas "
            "installé, ni Edge ni Chrome trouvés). On te demande "
            "d'ouvrir une page ou d'agir dans un navigateur : dis "
            "« Il manque Chromium, le navigateur de secours. », puis "
            "une ligne seule :::carte {\"type\":\"module-eteint\","
            "\"module\":\"chromium\",\"nom\":\"Chromium\"} ::: "
            "(bouton Allumer, qui le télécharge). Tu ne le télécharges "
            "pas toi-même. " + SANS_BROWSE,
        ]
    return [
        "NAVIGATEUR : " + (
            cas + "utilise navigateur.py (ouvrir/cliquer) — fenêtre visible — "
            "plutôt que du scraping en code que l'utilisateur ne peut pas suivre. "
            if page_sans_fenetre else
            "pour les recherches, utilise navigateur.py "
            "(ouvrir/cliquer) — fenêtre visible — plutôt que du "
            "scraping en code que l'utilisateur ne peut pas suivre. ")
        + exemple + ". " + SANS_BROWSE,
    ]
