"""Sécurité partagée du lot 14d (page.py / page_service.py).

Règles, sans exception côté production :
- http/https seulement, aucun identifiant dans l'URL ;
- adresses locales / privées / réservées refusées, IPv4 et IPv6,
  vérifiées après résolution DNS (chaque adresse rendue compte :
  une seule privée suffit à refuser, contre le DNS rebinding) ;
- champs mot de passe et carte bancaire jamais remplis ;
- refus du site (401/403/429, Access Denied, captcha…) signalé avec
  le préfixe stable « REFUS_SITE: » pour que SAM bascule sur browse,
  un seul essai, jamais de nouvel essai automatique.

Le contrôle qui fait foi est page_filtre.py, seule sortie réseau du
navigateur : il se connecte à l'adresse même qu'il a contrôlée, donc ni
redirection ni DNS qui change de réponse ne mène au réseau local.
"""
import ipaddress
import os
import re
import socket
import urllib.parse

PREFIXE_REFUS_SITE = "REFUS_SITE: "
PREFIXE_INDISPONIBLE = "option indisponible: "

# Réseaux refusés (contrat lot 14d, liste figée).
RESEAUX_PRIVES = tuple(ipaddress.ip_network(r) for r in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8",
    "169.254.0.0/16", "0.0.0.0/8", "100.64.0.0/10",
    "::1/128", "fc00::/7", "fe80::/10",
    "64:ff9b::/96", "64:ff9b:1::/48", "2002::/16", "::/96",
    "192.0.0.0/24", "198.18.0.0/15", "224.0.0.0/4", "240.0.0.0/4",
    "fec0::/10", "ff00::/8",
))
RESEAUX_BOUCLE = tuple(ipaddress.ip_network(r)
                       for r in ("127.0.0.0/8", "::1/128"))

HOTES_LOCAUX = ("localhost",)
SUFFIXES_LOCAUX = (".localhost", ".local", ".internal", ".home.arpa")


class ErreurPage(Exception):
    """Erreur claire en français, rendue telle quelle à SAM."""


def dossier_donnees():
    """Même convention que fichiers.py / rappels.py / corpus.py."""
    base = (os.environ.get("MAREXGEN_APP", "").strip()
            or os.environ.get("MAREXGEN_DATA", "").strip() or "data")
    return os.path.abspath(base)


def dossier_page(donnees=None):
    return os.path.join(donnees or dossier_donnees(), "page")


def chemin_etat(donnees=None):
    return os.path.join(dossier_page(donnees), "service.json")


def _adresse(ip):
    """ipaddress, en déballant les IPv4 mappées en IPv6 (::ffff:a.b.c.d)."""
    adresse = ipaddress.ip_address(str(ip).strip())
    if isinstance(adresse, ipaddress.IPv6Address) and adresse.ipv4_mapped:
        return adresse.ipv4_mapped
    return adresse


def ip_privee(ip):
    try:
        adresse = _adresse(ip)
    except ValueError:
        return True                      # illisible = refusée
    return any(adresse.version == reseau.version and adresse in reseau
               for reseau in RESEAUX_PRIVES)


def ip_boucle(ip):
    try:
        adresse = _adresse(ip)
    except ValueError:
        return False
    return any(adresse.version == reseau.version and adresse in reseau
               for reseau in RESEAUX_BOUCLE)


def hote_local(hote):
    hote = (hote or "").strip().lower().rstrip(".")
    return hote in HOTES_LOCAUX or hote.endswith(SUFFIXES_LOCAUX)


def resolveur_defaut(hote):
    """Adresses IP du nom, via le résolveur du système. Lève OSError."""
    try:
        ipaddress.ip_address(hote)
        return [hote]                    # littéral IP : pas de DNS
    except ValueError:
        pass
    infos = socket.getaddrinfo(hote, None, proto=socket.IPPROTO_TCP)
    adresses = []
    for info in infos:
        ip = info[4][0]
        if ip not in adresses:
            adresses.append(ip)
    return adresses


def valider_url(url, resolveur=None, autoriser_local_test=False):
    """Valide une URL de navigation. Rend l'URL normalisée (str).

    autoriser_local_test : injection INTERNE aux tests uniquement
    (paramètre de constructeur du service, jamais exposé par la CLI) ;
    n'autorise que la boucle locale (127/8, ::1), rien d'autre.
    """
    brut = str(url or "").strip()
    if not brut:
        raise ErreurPage("Adresse vide : donne une adresse http ou https.")
    morceaux = urllib.parse.urlsplit(brut)
    if morceaux.scheme.lower() not in ("http", "https"):
        raise ErreurPage(
            f"Adresse refusée ({morceaux.scheme or 'sans schéma'}) : "
            "seuls http et https sont ouverts.")
    if morceaux.username or morceaux.password:
        raise ErreurPage("Adresse refusée : identifiants dans l'adresse.")
    hote = morceaux.hostname
    if not hote:
        raise ErreurPage("Adresse refusée : aucun nom de site.")
    try:
        morceaux.port                    # lève si port illisible
    except ValueError:
        raise ErreurPage("Adresse refusée : port illisible.")
    if hote_local(hote) and not autoriser_local_test:
        raise ErreurPage(f"Adresse locale refusée : {hote}.")
    try:
        ipaddress.ip_address(hote)
        adresses = [hote]                # littéral : aucun résolveur
    except ValueError:
        resoudre = resolveur or resolveur_defaut
        try:
            adresses = resoudre(hote)
        except Exception:
            raise ErreurPage(f"Site introuvable : {hote} ne répond pas au DNS.")
    if not adresses:
        raise ErreurPage(f"Site introuvable : {hote} ne répond pas au DNS.")
    for ip in adresses:
        if autoriser_local_test and ip_boucle(ip):
            continue
        if ip_privee(ip):
            raise ErreurPage(
                f"Adresse locale ou privée refusée : {hote} ({ip}).")
    return brut


def adresses_autorisees(hote, resolveur=None, autoriser_local_test=False):
    """Adresses où se connecter, ou [] si une seule est locale ou privée."""
    if hote_local(hote) and not autoriser_local_test:
        return []
    try:
        ipaddress.ip_address(hote)
        adresses = [hote]
    except ValueError:
        try:
            adresses = (resolveur or resolveur_defaut)(hote)
        except Exception:
            return []
    if any(ip_privee(ip) and not (autoriser_local_test and ip_boucle(ip)) for ip in adresses):
        return []
    return list(adresses)


def url_ressource_autorisee(url, resolveur=None,
                            autoriser_local_test=False):
    """Décision pour CHAQUE requête de la page (interception Playwright).

    http/https : mêmes contrôles que la navigation. data:/blob:/about:
    laissés passer (images et contenus intégrés, aucune connexion).
    Tout le reste (file:, chrome:, ftp:…) est refusé.
    """
    scheme = urllib.parse.urlsplit(str(url or "")).scheme.lower()
    if scheme in ("data", "blob", "about"):
        return True
    if scheme not in ("http", "https"):
        return False
    try:
        valider_url(url, resolveur=resolveur,
                    autoriser_local_test=autoriser_local_test)
        return True
    except ErreurPage:
        return False


_RE_CHAMP_SENSIBLE = re.compile(
    r"mot\s*de\s*passe|pass\s*(?:word|wd|code)|card[\s_-]*(?:number|num|no)\b|"
    r"num[ée]ro\s*(?:de\s*)?(?:la\s*)?carte|carte\s*(?:bancaire|bleue)|"
    r"credit[\s_-]*card|\bcvv2?\b|\bcvc2?\b|cryptogramme|\biban\b", re.IGNORECASE)


def champ_sensible(type_champ, autocomplete, *noms):
    """Mot de passe ou carte bancaire : jamais remplis par SAM. Beaucoup de
    sites n'indiquent pas ``autocomplete`` : nom et libellé comptent aussi."""
    if any(_RE_CHAMP_SENSIBLE.search(str(n or "")) for n in noms):
        return True
    if str(type_champ or "").strip().lower() == "password":
        return True
    auto = str(autocomplete or "").strip().lower()
    jetons = auto.split()
    if any(j.startswith("cc-") for j in jetons):
        return True
    return any(j in ("current-password", "new-password", "one-time-code")
               for j in jetons)


_MARQUEURS_REFUS = (
    "access denied", "acces refuse", "accès refusé", "403 forbidden",
    "401 unauthorized", "429 too many requests", "too many requests",
    "are you a robot", "verify you are human", "vérifiez que vous êtes humain",
    "checking your browser", "attention required", "cf-chl",
    "captcha", "je ne suis pas un robot", "i'm not a robot",
    "unusual traffic", "trafic inhabituel", "bot detection",
)


def refus_site(statut, titre, texte):
    """Cause du refus du site, ou None. Statut du document principal
    401/403/429, ou marqueurs forts dans le titre / le début du texte.
    Un seul essai : l'appelant rend REFUS_SITE et SAM bascule sur browse.
    """
    if statut in (401, 403, 429):
        return f"le site répond {statut}"
    debut = f"{titre or ''}\n{str(texte or '')[:2000]}".lower()
    for marqueur in _MARQUEURS_REFUS:
        if marqueur in debut:
            return f"le site bloque l'accès ({marqueur})"
    return None


def origine_autorisee(origine):
    """Contrôle Origin de l'écran WebSocket.

    Acceptées : absence d'Origin (client natif), origines locales
    (localhost / 127.0.0.1 / [::1], tout port, http ou https) et les
    origines de la webview Wails (wails://wails sous macOS/Linux,
    http://wails.localhost sous Windows). Toute origine externe est
    refusée, y compris « null » (page file:// ou opaque).
    """
    if origine is None or str(origine).strip() == "":
        return True
    valeur = str(origine).strip()
    if valeur.lower() == "null":
        return False
    morceaux = urllib.parse.urlsplit(valeur)
    if morceaux.scheme.lower() == "wails":
        return (morceaux.hostname or "").lower() in ("wails", "localhost")
    if morceaux.scheme.lower() not in ("http", "https"):
        return False
    hote = (morceaux.hostname or "").lower()
    return hote in ("localhost", "127.0.0.1", "::1", "wails.localhost")
