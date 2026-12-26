"""Browse-1 : vrai navigateur via le binaire `browse` (MCP + extension).

`agent_chat.py` / `navigateur.py` restent inchangés : tout est consigne
(par tour, via ``bridge.consignes_app``) + détection (commande IPC
``browse_statut``). Le kernel d'open-interpreter étant un sous-processus
séparé, aucun patch runtime ne peut y injecter un canal : la consigne donne
le snippet CLI exact, avec repli Playwright quand `browse` est absent.
"""

import shutil
import subprocess

CANAUX = {"chrome": "chrome", "edge": "msedge"}
PORTS_RELAIS = (19988, 19990, 19991, 19992, 19993, 19994, 19995, 19996, 19997)


def statut_browse(lequel=None, executer=None):
    """Détection sans crash : binaire présent ? relais joignable ?

    ``lequel`` / ``executer`` sont injectables pour les tests (défauts :
    ``shutil.which`` / ``subprocess.run``). Tout échec → repli sûr,
    jamais d'exception vers le pont.
    """
    which = lequel or shutil.which
    run = executer or subprocess.run
    if which("browse") is None:
        return {"installe": False, "relais": False, "navigateurs": []}
    try:
        acheve = run(["browse", "status"], capture_output=True, timeout=5)
        joint = acheve.returncode == 0
    except Exception:
        joint = False
    return {"installe": True, "relais": bool(joint), "navigateurs": []}


def consignes_browse(navigateur="chromium", web_defaut=True, browse=None,
                     page_sans_fenetre=False):
    """Lignes de consigne Browse pour le tour (liste, éventuellement vide).

    Lot 14d : ``page_sans_fenetre`` actif → Browse ne sert qu'aux cas
    browse (connecté, connexions, paiements, captchas, adresses locales,
    refus page.py) ; lire une page publique passe par page.py (consigne
    PAGE du pont). Éteint : textes inchangés."""
    if not web_defaut:
        return []
    browse = browse or {}
    cas = ("cas browse seulement (connecté, connexions, paiements, captchas, "
           "adresses locales, refus page.py ; page publique à lire = page.py) : "
           if page_sans_fenetre else "")
    if browse.get("installe"):
        return [
            "NAVIGATEUR (Browse, vrai navigateur avec tes logins) : " + cas
            + "commence "
            "directement par l'action ; `browse status` seulement si une "
            "commande échoue (puis `browse install` / `browse pair` pour "
            "appairer l'extension). VITESSE : chaque exécution séparée coûte "
            "plusieurs secondes, donc fais en UNE seule exécution tout ce qui "
            "est déjà décidé (ouvrir, puis défiler, puis lire) ; une nouvelle "
            "exécution seulement si tu dois lire la page avant de choisir. Le "
            "handoff reste seul dans son exécution. Tout subprocess vers browse : "
            "timeout=40, jamais sans limite ; navigate avec "
            "\"waitUntil\":\"domcontentloaded\",\"timeout\":12000 dans --json. Pas "
            "de pause (sleep) sauf si l'utilisateur veut voir lentement ; pas de "
            "capture de contrôle, l'utilisateur voit la page en direct. "
            "CLI : `browse "
            "navigate <url>` (nouvel onglet en fond, retourne "
            "l'id ; `--tab <id>` pour réutiliser ; `--json "
            "'{\"url\":...,\"allowedOrigins\":[...]}' pour restreindre le domaine, "
            "`readOnly:true` pour consulter sans toucher), `browse snapshot --tab "
            "<id>` (refs e12), `browse click/fill/type e12 --tab <id>`, "
            "`browse press Enter --tab <id>`, "
            "`browse screenshot/network/console/recording --tab <id>`. "
            "Défiler : `browse press PageDown --tab <id>` (`--count 3` pour aller "
            "plus loin, `End`/`Home` pour le bas/haut ; lentement = plusieurs "
            "appels avec une pause d'une seconde). Option inconnue : une seule "
            "fois `browse <outil> --help`, jamais `browse --help` en boucle.",
            "HANDOFF Browse (login, 2FA, paiement, captcha/Cloudflare) : "
            "`browse handoff \"message\" <tab>` affiche une carte dans le "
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
        return [
            "NAVIGATEUR : Browse non installé ou non appairé — " + cas
            + "pilote " + nom
            + " en visible (playwright channel='"
            + CANAUX[navigateur] + "', headless=False) pour que "
            + "l'utilisateur voie la "
            + ("page" if page_sans_fenetre else "recherche")
            + " ; navigateur.py en repli. "
            + "Ne scrape jamais en code aveugle. Pour le vrai navigateur avec "
            "tes logins (onglets groupés, handoff login/2FA) : installe Browse "
            "(`irm https://opencode.ai/browse/install.ps1 | iex` dans PowerShell, "
            "puis extension Chrome + `browse pair`).",
        ]
    return [
        "NAVIGATEUR : " + (
            cas + "utilise navigateur.py (ouvrir/cliquer) — fenêtre visible — "
            "plutôt que du scraping en code que l'utilisateur ne peut pas suivre. "
            if page_sans_fenetre else
            "pour les recherches, utilise navigateur.py "
            "(ouvrir/cliquer) — fenêtre visible — plutôt que du "
            "scraping en code que l'utilisateur ne peut pas suivre. ")
        + "Pour le vrai "
        "navigateur avec tes logins : installe Browse (`irm "
        "https://opencode.ai/browse/install.ps1 | iex`, extension + "
        "`browse pair`).",
    ]
