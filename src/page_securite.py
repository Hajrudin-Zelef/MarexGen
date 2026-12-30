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
import json
import os
import re
import socket
import time
import unicodedata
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


# ── Lot 19-5 : bouton qui engage (contrôle à l'action, dans le service) ──
# Cliquer un lien, un menu, un onglet ou un bouton de lecture est libre.
# Payer, commander, envoyer, publier, supprimer, accepter des conditions,
# signer… demandent la carte d'accord : « cliquer » est refusé ici, seul
# « valider » avec la preuve écrite par le pont après la carte passe.
# Fermer un bandeau de cookies en refusant est toujours libre.

def _sans_accents(texte):
    decompose = unicodedata.normalize("NFKD", str(texte or ""))
    return "".join(c for c in decompose
                   if not unicodedata.combining(c)).casefold()


_RE_COOKIES_REFUSER = re.compile(
    r"\b(?:tout refuser|refuser tout|refuser les cookies|refuser|"
    r"reject all|reject cookies|reject|refuse all|refuse cookies|"
    r"decline all|decline cookies|continuer sans accepter|"
    r"necessaires uniquement|essentiels uniquement|"
    r"necessary only|essential only)\b")
_BOUTONS_SENSIBLES = (
    (r"\b(?:payer|payez|pay|checkout|passer au paiement|"
     r"proceed to (?:payment|checkout)|regler (?:la|le|ma|mon)? ?"
     r"(?:commande|facture|montant)?)\b",
     "ce bouton paie ou lance le paiement"),
    (r"\b(?:commander|commandez|passer la commande|finaliser la commande|"
     r"place (?:an |your )?order|order now|acheter|achetez|buy now|buy)\b"
     r"|^\s*order\s*$",
     "ce bouton passe une commande ou un achat"),
    (r"\b(?:envoyer|envoyez|send|soumettre|submit|publier|publiez|publish|"
     r"poster|partager|share|transmettre)\b|^\s*post\s*$",
     "ce bouton envoie ou publie quelque chose"),
    (r"\b(?:supprimer|supprimez|delete|effacer|erase|vider|"
     r"remove (?:account|file|item|all)|desactiver le compte|"
     r"fermer le compte|close account)\b",
     "ce bouton supprime quelque chose"),
    (r"\b(?:accepter|acceptez|accept|agree|j'accepte|i agree)\b",
     "ce bouton accepte des conditions"),
    (r"\b(?:signer|signez|signature)\b|\bsign(?!\s+(?:in|up|out)\b)\b",
     "ce bouton signe quelque chose"),
    (r"\b(?:s'abonner|abonner|subscribe|souscrire|reserver|reserve|"
     r"book now|transferer|transfer|virer|virement|withdraw)\b",
     "ce bouton engage quelque chose"),
    (r"\b(?:installer|installez|install|desinstaller|uninstall)\b",
     "ce bouton installe ou désinstalle quelque chose"),
    (r"\b(?:confirmer|confirmez|confirm|valider|validez|validate|"
     r"enregistrer|enregistrez|save changes)\b|^\s*save\s*$",
     "ce bouton confirme ou envoie le formulaire"),
)
_RE_HREF_SENSIBLE = re.compile(
    r"/(?:checkout|payment|pay|order|commande|paiement|delete|supprimer|"
    r"unsubscribe|desabonner)(?:[/?#]|$)", re.IGNORECASE)


def bouton_sensible(libelle, genre="", href=""):
    """Pourquoi ce clic veut la carte d'accord, « » s'il est libre.

    Un long lien est un titre d'article (« Comment supprimer… »), pas un
    ordre ; un onglet ou un champ ne se clique pas pour engager. Le vrai
    libellé du vrai bouton est contrôlé ici, à l'action, quelle que soit
    la forme du code qui a demandé le clic."""
    texte = " ".join(_sans_accents(libelle).split())
    genre = _sans_accents(genre).strip()
    if _RE_COOKIES_REFUSER.search(texte) and not re.search(
            r"\b(?:payer|pay|commander|order|envoyer|send)\b", texte) \
            and not re.search(r"\b(?:accepter|accept)\b", texte.replace(
                "sans accepter", "").replace("without accepting", "")):
        return ""
    if genre in ("champ", "liste", "onglet"):
        return ""
    if genre == "lien" and len(texte) > 40:
        return ""
    for motif, raison in _BOUTONS_SENSIBLES:
        if re.search(motif, texte):
            return raison
    if href and genre in ("bouton", "element", "") \
            and _RE_HREF_SENSIBLE.search(str(href)):
        return "ce bouton mène à une action qui engage"
    return ""


# ── Preuve d'accord « page valider » ─────────────────────────────────────
# Écrite par le pont après la carte d'accord (jamais par SAM : le nom est
# protégé dans bridge_securite), consommée une seule fois par le service,
# liée à la cible demandée et, quand le pont la connaît, à l'adresse de
# la page. Dix minutes de validité, comme les autres preuves.

def chemin_preuve_valider(donnees=None):
    return os.path.join(dossier_page(donnees), "accord-page-valider.json")


def ecrire_preuve_valider(cible, url="", donnees=None):
    """Le pont appelle ceci après le oui de l'utilisateur sur la carte."""
    dossier = dossier_page(donnees)
    os.makedirs(dossier, exist_ok=True)
    chemin = chemin_preuve_valider(donnees)
    temporaire = f"{chemin}.{os.getpid()}.tmp"
    descripteur = os.open(temporaire,
                          os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descripteur, "w", encoding="utf-8") as fichier:
        json.dump({"cible": str(cible or ""), "url": str(url or ""),
                   "expire": time.time() + 600}, fichier)
    os.replace(temporaire, chemin)
    try:
        os.chmod(chemin, 0o600)
    except OSError:
        pass
    return chemin


def consommer_preuve_valider(cibles, url="", donnees=None):
    """Vrai si la preuve correspond (une des cibles, adresse si écrite) ;
    la preuve est consommée dans tous les cas où elle existe."""
    chemin = chemin_preuve_valider(donnees)
    try:
        with open(chemin, encoding="utf-8") as fichier:
            preuve = json.load(fichier)
    except (OSError, ValueError):
        preuve = None
    try:
        os.unlink(chemin)
    except OSError:
        pass
    if not isinstance(preuve, dict):
        return False
    try:
        if float(preuve.get("expire") or 0) < time.time():
            return False
    except (TypeError, ValueError):
        return False
    voulue = _sans_accents(preuve.get("cible")).strip()
    if not voulue or voulue not in {
            _sans_accents(c).strip() for c in cibles if str(c or "").strip()}:
        return False
    adresse = str(preuve.get("url") or "").strip()
    if adresse and url and adresse != str(url).strip():
        return False
    return True
