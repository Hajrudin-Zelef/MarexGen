"""Accès direct aux sites populaires, sans recherche web avant.

    python sites.py youtube "<mots>"
        → 5 vidéos au plus (id, titre, chaine, duree, integrable), sans navigateur
    python sites.py ouvrir <site ou https://…> [--chercher "<mots>"] [--lire] [--onglet <id>]
        → page ouverte dans le navigateur de l'utilisateur (browse), délai borné ;
          avec --lire, un site public est lu sans fenêtre (page.py)

Une ligne JSON sur stdout (puis le contenu de la page avec --lire), erreurs
courtes, jamais de traceback.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import browse_appel
import contenu_interdit
import outils
import page_securite

DELAI_YOUTUBE = 10
DELAI_INTEGRABLE = 4
# browse attend par défaut le chargement COMPLET, 30 s : trop pour YouTube ou
# Gmail. Le document suffit ; au-delà du délai, browse rend l'onglet quand même.
ATTENTE_PAGE_MS = 12000
DELAI_OUVRIR = 20
DELAI_LIRE = 10
MAX_VIDEOS = 5
MAX_TEXTE = 4500                 # SAM ne voit que les 6 000 derniers caractères
CREATE_NO_WINDOW = 0x08000000

# nom → (adresse, recherche ou None). {q} : mots encodés.
SITES = {
    "youtube": ("https://www.youtube.com/", "https://www.youtube.com/results?search_query={q}"),
    "google": ("https://www.google.com/", "https://www.google.com/search?q={q}"),
    "gmail": ("https://mail.google.com/mail/u/0/", "https://mail.google.com/mail/u/0/#search/{q}"),
    "drive": ("https://drive.google.com/drive/my-drive", "https://drive.google.com/drive/search?q={q}"),
    "docs": ("https://docs.google.com/document/u/0/", None),
    "sheets": ("https://docs.google.com/spreadsheets/u/0/", None),
    "agenda": ("https://calendar.google.com/calendar/u/0/r", None),
    "maps": ("https://www.google.com/maps", "https://www.google.com/maps/search/{q}"),
    "traduction": ("https://translate.google.com/", "https://translate.google.com/?sl=auto&tl=fr&text={q}"),
    "google actualites": ("https://news.google.com/", "https://news.google.com/search?q={q}"),
    "photos": ("https://photos.google.com/", None),
    "meet": ("https://meet.google.com/", None),
    "hotmail": ("https://outlook.live.com/mail/0/", None),
    "whatsapp": ("https://web.whatsapp.com/", None),
    "telegram": ("https://web.telegram.org/", None),
    "claude": ("https://claude.ai/new", None),
    "chatgpt": ("https://chatgpt.com/", None),
    "gemini": ("https://gemini.google.com/app", None),
    "deepseek": ("https://chat.deepseek.com/", None),
    "mistral": ("https://chat.mistral.ai/", None),
    "perplexity": ("https://www.perplexity.ai/", "https://www.perplexity.ai/search?q={q}"),
    "opencode": ("https://opencode.ai/", None),
    "openrouter": ("https://openrouter.ai/", "https://openrouter.ai/models?q={q}"),
    "huggingface": ("https://huggingface.co/", "https://huggingface.co/models?search={q}"),
    "github": ("https://github.com/", "https://github.com/search?q={q}&type=repositories"),
    "stackoverflow": ("https://stackoverflow.com/", "https://stackoverflow.com/search?q={q}"),
    "pypi": ("https://pypi.org/", "https://pypi.org/search/?q={q}"),
    "npm": ("https://www.npmjs.com/", "https://www.npmjs.com/search?q={q}"),
    "ldlc": ("https://www.ldlc.com/", "https://www.ldlc.com/recherche/{q}/"),
    "amazon": ("https://www.amazon.fr/", "https://www.amazon.fr/s?k={q}"),
    "jumia": ("https://www.jumia.ci/", "https://www.jumia.ci/catalog/?q={q}"),
    "wikipedia": ("https://fr.wikipedia.org/", "https://fr.wikipedia.org/w/index.php?search={q}"),
    "facebook": ("https://www.facebook.com/", "https://www.facebook.com/search/top?q={q}"),
    "instagram": ("https://www.instagram.com/", None),
    "tiktok": ("https://www.tiktok.com/", "https://www.tiktok.com/search?q={q}"),
    "x": ("https://x.com/", "https://x.com/search?q={q}"),
    "linkedin": ("https://www.linkedin.com/", None),
    "spotify": ("https://open.spotify.com/", "https://open.spotify.com/search/{q}"),
    "netflix": ("https://www.netflix.com/", None),
    "canva": ("https://www.canva.com/", None),
    "notion": ("https://www.notion.so/", None),
}
ALIAS = {
    "outlook": "hotmail", "live": "hotmail", "gpt": "chatgpt", "openai": "chatgpt",
    "claudeai": "claude", "anthropic": "claude", "hf": "huggingface", "calendar": "agenda",
    "googleagenda": "agenda", "googlecalendar": "agenda", "googledrive": "drive",
    "googledocs": "docs", "googlesheets": "sheets", "googlemaps": "maps", "googlephotos": "photos",
    "googlemeet": "meet", "translate": "traduction", "googletraduction": "traduction",
    "googletranslate": "traduction", "googlenews": "googleactualites", "twitter": "x", "yt": "youtube",
    "whatsappweb": "whatsapp",
}


class Erreur(Exception):
    """Erreur courte en français."""


def _cle(nom):
    texte = unicodedata.normalize("NFKD", str(nom)).casefold()
    return "".join(c for c in texte if c.isalnum())


_PAR_CLE = {_cle(nom): valeur for nom, valeur in SITES.items()}


def adresse(site, mots=""):
    """Adresse directe d'un site connu ou d'une page http(s)."""
    site, mots = str(site or "").strip(), str(mots or "").strip()
    if contenu_interdit.media_interdit(site + " " + mots):
        raise Erreur("contenu interdit : accès refusé")
    domaine = re.fullmatch(r"(?:https?://)?(?:www\.)?([\w-]+)\.[a-z]{2,}/?", site.lower())
    cle = _cle(domaine.group(1) if domaine else site)       # « youtube.com » = youtube
    connu = _PAR_CLE.get(ALIAS.get(cle, cle))
    if connu:
        base, recherche = connu
        if not mots:
            return base
        if not recherche:
            raise Erreur("ce site n'a pas de recherche directe : ouvre-le sans --chercher")
        return recherche.replace("{q}", urllib.parse.quote(mots, safe=""))
    if mots:
        raise Erreur("site inconnu : donne l'adresse complète, sans --chercher")
    url = site if "://" in site else "https://" + site
    morceaux = urllib.parse.urlsplit(url)
    if morceaux.scheme not in ("http", "https") or not re.fullmatch(r"[\w.-]+\.[A-Za-z]{2,}|localhost|[\d.]+", morceaux.hostname or ""):
        raise Erreur("site inconnu : donne une adresse https://…")
    return url


# ── YouTube sans navigateur ─────────────────────────────────────────────────
def _telecharger(url, delai):
    requete = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; MarexGen)", "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.6"})
    with urllib.request.urlopen(requete, timeout=delai) as reponse:
        return reponse.read(8 * 1024 * 1024).decode("utf-8", errors="replace")


def _donnees_initiales(page):
    for m in re.finditer(r"ytInitialData\s*(?:\"\])?\s*=\s*", page):
        try:
            donnees, _ = json.JSONDecoder().raw_decode(page, m.end())
        except ValueError:
            continue
        if isinstance(donnees, dict):
            return donnees
    raise Erreur("page YouTube illisible")


def _texte(noeud):
    if isinstance(noeud, str):
        return noeud
    if not isinstance(noeud, dict):
        return ""
    if isinstance(noeud.get("runs"), list):
        return "".join(str(r.get("text", "")) for r in noeud["runs"] if isinstance(r, dict))
    return str(noeud.get("simpleText") or noeud.get("content") or "")


def _premier(noeud, cle):
    """Première valeur de `cle` trouvée en profondeur."""
    pile = [noeud]
    while pile:
        n = pile.pop()
        if isinstance(n, dict):
            if cle in n:
                return n[cle]
            pile.extend(reversed(list(n.values())))
        elif isinstance(n, list):
            pile.extend(reversed(n))
    return None


def _videos(donnees):
    """Vidéos dans l'ordre de la page (ancien et nouveau format de carte)."""
    trouvees, vues, pile = [], set(), [donnees]
    while pile:
        n = pile.pop()
        if isinstance(n, list):
            pile.extend(reversed(n))
            continue
        if not isinstance(n, dict):
            continue
        # Publicités et rayons « Shorts » : pas des résultats.
        pile.extend(reversed([v for k, v in n.items() if k not in ("adSlotRenderer", "reelShelfRenderer")]))
        video = None
        ancien, nouveau = n.get("videoRenderer"), n.get("lockupViewModel")
        if isinstance(ancien, dict):
            video = {"id": ancien.get("videoId"), "titre": _texte(ancien.get("title")),
                     "chaine": _texte(ancien.get("ownerText") or ancien.get("longBylineText")),
                     "duree": _texte(ancien.get("lengthText"))}
        elif isinstance(nouveau, dict) and "VIDEO" in str(nouveau.get("contentType")):
            meta = _premier(nouveau, "lockupMetadataViewModel") or {}
            lignes = _premier(meta, "metadataParts") or []
            badge = _premier(nouveau.get("contentImage"), "thumbnailBadgeViewModel") or {}
            video = {"id": nouveau.get("contentId"), "titre": _texte(meta.get("title")),
                     "chaine": _texte(lignes[0].get("text")) if lignes and isinstance(lignes[0], dict) else "",
                     "duree": str(badge.get("text") or "")}
        if not video or not re.fullmatch(r"[A-Za-z0-9_-]{11}", str(video["id"] or "")) or video["id"] in vues:
            continue
        vues.add(video["id"])
        if video["titre"] and not contenu_interdit.media_interdit(video["titre"] + " " + video["chaine"]):
            trouvees.append(video)
    return trouvees


def _integrable(identifiant):
    """oEmbed officiel : 401/403 = lecture interdite hors de YouTube."""
    url = "https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(
        "https://www.youtube.com/watch?v=" + identifiant, safe="")
    try:
        _telecharger(url, DELAI_INTEGRABLE)
        return True
    except urllib.error.HTTPError as e:
        return False if e.code in (401, 403, 404) else None
    except Exception:
        return None                # inconnu : la carte garde « Ouvrir sur YouTube »


def youtube(mots):
    mots = str(mots or "").strip()
    if not mots:
        raise Erreur("recherche vide")
    url = adresse("youtube", mots)
    try:
        page = _telecharger(url + "&hl=fr", DELAI_YOUTUBE)
    except Exception:
        raise Erreur("YouTube ne répond pas : essaie ouvrir youtube --chercher \"<mots>\" --lire")
    videos = _videos(_donnees_initiales(page))[:MAX_VIDEOS]
    if not videos:
        raise Erreur("aucune vidéo trouvée")
    with ThreadPoolExecutor(MAX_VIDEOS) as groupe:
        for video, ok in zip(videos, groupe.map(_integrable, [v["id"] for v in videos])):
            video["integrable"] = ok
    return videos


# ── ouverture dans le navigateur de l'utilisateur ───────────────────────────
def _browse(args, delai):
    # Lot 19-2 : PATH d'abord (façon actuelle), puis état partagé et
    # dossiers Outils — Browse installé par MarexGen-Tools est reconnu.
    exe = outils.chemin("browse")
    if not exe:
        raise Erreur("il manque Browse, qui sert à agir dans le navigateur de l'utilisateur")
    options = {"creationflags": CREATE_NO_WINDOW} if os.name == "nt" else {}
    try:
        # Lot 19-4 : sortie en fichier provisoire (browse_appel), sinon
        # le relais démarré au premier appel garde le tuyau ouvert et
        # capture_output attend sa fin (45 s).
        r = browse_appel.lancer([exe, *args], delai, options=options)
    except subprocess.TimeoutExpired:
        raise Erreur(f"le navigateur n'a pas répondu en {delai} s : vérifie avec browse status, sans réessayer en boucle")
    except OSError:
        raise Erreur("Browse n'a pas pu être lancé")
    sortie = r.stdout.decode("utf-8", errors="replace").strip()
    if r.returncode != 0:
        detail = (r.stderr.decode("utf-8", errors="replace").strip() or sortie).splitlines()
        raise Erreur("Browse : " + (detail[0][:200] if detail else "échec"))
    return sortie


def _browse_present():
    return outils.chemin("browse") is not None


def _ouvrir_habituel(url):
    """Sans Browse : page ouverte dans le navigateur par défaut du PC."""
    try:
        if os.name == "nt":
            os.startfile(url)            # url déjà contrôlée par adresse() : http(s)
            return
        import webbrowser
        if webbrowser.open(url):
            return
    except OSError:
        pass
    raise Erreur("le navigateur du PC ne s'ouvre pas")


# Sites lisibles sans compte. Les autres sites connus (messagerie, réseaux,
# IA…) servent surtout connecté : navigateur de l'utilisateur.
SITES_PUBLICS = ("wikipedia", "ldlc", "amazon", "jumia")


def _domaine(url):
    return ".".join((urllib.parse.urlsplit(url).hostname or "").lower().split(".")[-2:])


def _sans_fenetre(url):
    """Lire cette adresse sans fenêtre ? Réglage éteint ou site connu
    utilisé connecté : non."""
    connectes = {_domaine(v[0]) for k, v in SITES.items() if k not in SITES_PUBLICS}
    if _domaine(url) in connectes:
        return False
    try:
        with open(os.path.join(page_securite.dossier_donnees(), "parametres.json"), encoding="utf-8") as f:
            reglages = json.load(f)
        return reglages.get("page_sans_fenetre", True) is not False and bool(reglages.get("web_defaut", True))
    except (OSError, ValueError, AttributeError):
        return True


def _lire_sans_fenetre(url):
    """(résultat, texte), ou None si le site refuse ou si le mode est
    indisponible : l'appelant ouvre alors le navigateur, une fois."""
    try:
        import page
        rendu = page.demander({"action": "ouvrir", "url": url})
    except Exception:
        return None
    if not rendu.get("ok"):
        return None
    return ({"sans_fenetre": True, "url": rendu.get("url") or url, "titre": rendu.get("titre") or ""},
            str(rendu.get("texte") or "")[:MAX_TEXTE] + "\n(suite : page.py defiler, liens ou cliquer ; pas browse)")


def ouvrir(site, mots="", lire=False, onglet=None):
    url = adresse(site, mots)
    if lire and not onglet and _sans_fenetre(url):
        rendu = _lire_sans_fenetre(url)
        if rendu:
            return rendu
    if not onglet and not _browse_present():
        _ouvrir_habituel(url)
        return {"navigateur": "habituel", "url": url}, ""
    demande = {"url": url, "waitUntil": "domcontentloaded", "timeout": ATTENTE_PAGE_MS}
    if onglet:
        demande["tab"] = int(onglet) if str(onglet).isdigit() else str(onglet)
    sortie = _browse(["navigate", "--json", json.dumps(demande, ensure_ascii=False)], DELAI_OUVRIR)
    try:
        rendu = json.loads(sortie)
    except ValueError:
        rendu = {}
    if not isinstance(rendu, dict):
        rendu = {}
    tab = rendu.get("tab") or onglet
    if not tab:
        m = re.search(r"\btab\b\W{1,4}([\w.-]+)", sortie)
        tab = m.group(1) if m else None
    resultat = {"tab": tab, "url": rendu.get("url") or url, "titre": rendu.get("title") or ""}
    for cle in ("challenge", "warning", "pending"):
        if rendu.get(cle):
            resultat[cle] = str(rendu[cle])[:300]
    texte = ""
    if lire and tab:
        for essai in range(2):
            texte = _browse(["snapshot", "--tab", str(tab)], DELAI_LIRE)
            if len(texte) > 400 or essai:
                break
            time.sleep(1.5)        # application qui finit de s'afficher
        if len(texte) > MAX_TEXTE:
            texte = texte[:MAX_TEXTE] + "\n(suite : browse snapshot)"
    return resultat, texte


def main(argv=None):
    parseur = argparse.ArgumentParser(prog="sites.py")
    sous = parseur.add_subparsers(dest="commande", required=True)
    sous.add_parser("youtube").add_argument("mots", nargs="+")
    p = sous.add_parser("ouvrir")
    p.add_argument("site")
    p.add_argument("--chercher", default="")
    p.add_argument("--lire", action="store_true")
    p.add_argument("--onglet", default=None)
    try:
        args = parseur.parse_args(argv)
    except SystemExit:
        return 2
    try:
        if args.commande == "youtube":
            print(json.dumps({"videos": youtube(" ".join(args.mots))}, ensure_ascii=False))
        else:
            resultat, texte = ouvrir(args.site, args.chercher, args.lire, args.onglet)
            print(json.dumps(resultat, ensure_ascii=False))
            if texte:
                print(texte)
        return 0
    except Erreur as e:
        print(json.dumps({"erreur": str(e)}, ensure_ascii=False))
    except Exception as e:
        print(json.dumps({"erreur": f"erreur inattendue ({type(e).__name__})"}, ensure_ascii=False))
    return 1


if __name__ == "__main__":
    for flux in (sys.stdout, sys.stderr):
        try:
            flux.reconfigure(encoding="utf-8", errors="replace", newline="")
        except Exception:
            pass
    sys.exit(main())
