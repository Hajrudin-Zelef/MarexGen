"""Lot 19-55 : petit logo de chaque site fournisseur.

L'icône vient du site lui-même (jamais d'un service tiers, jamais une image
cherchée ailleurs), une seule fois, puis reste sur le PC dans
<données>/prix/logos. Un site qui refuse la lecture n'est pas contourné :
l'écran montre son initiale.
"""
import base64
import concurrent.futures
import hashlib
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

import page_lecture
import page_securite

AGENT = "MarexGen/1.0 (lecture prix fournisseurs)"
PAR_APPEL = 8
ADRESSES_MAX = 400
TAILLE_MAX = 100_000
DELAI = 6
RETENTER_JOURS = 30         # site lu, mais sans logo utilisable
_ICONE_WORDPRESS = "w-logo-blue"        # icône d'usine, pas un logo

_MAGIQUES = ((b"\x89PNG\r\n\x1a\n", "image/png"), (b"\xff\xd8\xff", "image/jpeg"),
             (b"GIF8", "image/gif"), (b"\x00\x00\x01\x00", "image/x-icon"))


def type_image(octets):
    """Type réel, lu dans les octets : l'en-tête du site peut mentir."""
    for debut, nom in _MAGIQUES:
        if octets.startswith(debut):
            return nom
    if octets[:4] == b"RIFF" and octets[8:12] == b"WEBP":
        return "image/webp"
    tete = octets[:1000].lstrip(b"\xef\xbb\xbf \r\n\t").lower()
    if tete.startswith(b"<svg") or (
            tete.startswith((b"<?xml", b"<!--")) and b"<svg" in tete):
        return "image/svg+xml"
    return ""


def icones_de(page, adresse):
    """Adresses des icônes annoncées par la page, la plus nette d'abord."""
    trouvees = []
    for balise in re.findall(r"(?is)<link\b[^>]*>", page):
        attributs = {m[0].lower(): page_lecture.html_module.unescape(
            m[1] or m[2] or m[3]).strip() for m in re.findall(
                r"""(?is)([a-z-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))""",
                balise)}
        rel = attributs.get("rel", "").lower().split()
        lien = attributs.get("href", "")
        apple = any(r.startswith("apple-touch-icon") for r in rel)
        if not lien or not (apple or "icon" in rel) \
                or lien.lower().startswith("data:") or _ICONE_WORDPRESS in lien:
            continue
        taille = re.match(r"(\d+)x\d+", attributs.get("sizes", "").lower())
        pixels = int(taille.group(1)) if taille else 180 if apple else \
            150 if ".svg" in lien.lower() else 32
        # Au-delà de 200 px : lourd pour une pastille de 32.
        note = pixels if pixels <= 200 else 100
        trouvees.append((-note, len(trouvees),
                         urllib.parse.urljoin(adresse + "/", lien)))
    return list(dict.fromkeys(t[2] for t in sorted(trouvees)))


def lire_image(url, delai=DELAI):
    """Octets d'une image https publique, b"" si le site n'en a pas."""
    try:
        page_securite.valider_url(url)
    except page_securite.ErreurPage as e:
        raise page_lecture.Erreur(str(e))
    if not url.lower().startswith("https://"):
        raise page_lecture.Erreur("adresse non https refusée")
    requete = urllib.request.Request(
        url, headers={"User-Agent": AGENT, "Accept": "image/*"})
    try:
        ouvreur = urllib.request.build_opener(page_lecture.RedirectionSure)
        with ouvreur.open(requete, timeout=delai) as reponse:
            octets = reponse.read(TAILLE_MAX + 1)
    except page_lecture.Erreur:
        raise
    except urllib.error.HTTPError:
        return b""
    except Exception:
        raise page_lecture.Erreur("site injoignable")
    return octets if len(octets) <= TAILLE_MAX and type_image(octets) else b""


def _chercher(adresse, lire_page, lire_icone):
    """Octets du logo ; b"" = ce site n'en a pas ; None = à retenter."""
    joint = False
    try:
        candidates = icones_de(lire_page(adresse, DELAI), adresse)[:2]
        joint = True
    except page_lecture.RefusSite:
        return b""
    except page_lecture.Erreur:
        candidates = []
    for url in candidates + [adresse + "/favicon.ico"]:
        try:
            octets = lire_icone(url, DELAI)
            joint = True
        except page_lecture.Erreur:
            continue
        if octets and type_image(octets):
            return octets
    return b"" if joint else None


def _fichier(dossier, hote):
    return os.path.join(dossier, hashlib.sha256(hote.encode()).hexdigest()[:24])


def _garde(dossier, hote):
    """Data URI gardée, "" si le site n'a pas de logo, None si inconnu."""
    chemin = _fichier(dossier, hote)
    try:
        with open(chemin, "rb") as f:
            octets = f.read(TAILLE_MAX + 1)
        if not octets:
            age = time.time() - os.path.getmtime(chemin)
            return "" if age < RETENTER_JOURS * 86400 else None
    except OSError:
        return None
    genre = type_image(octets)
    return f"data:{genre};base64,{base64.b64encode(octets).decode()}" \
        if genre else None


def logos(brut, dossier, lire_page=None, lire_icone=None):
    """{"logos": {hôte: data URI ou ""}, "manquants": [adresses]}.

    Sans « lire », rien ne part sur Internet : seuls les logos gardés."""
    adresses = (brut or {}).get("adresses")
    adresses = adresses if isinstance(adresses, list) else []
    sites = {}
    for adresse in adresses[:ADRESSES_MAX]:
        hote = page_lecture._hote(adresse) if isinstance(adresse, str) else ""
        if hote and adresse.lower().startswith("https://"):
            sites.setdefault(hote, adresse)
    rendus = {h: _garde(dossier, h) for h in sites}
    manquants = [h for h, valeur in rendus.items() if valeur is None]
    if (brut or {}).get("lire") is True and manquants:
        lire_page = lire_page or (lambda url, delai:
                                  page_lecture.lire_page_https(url, delai, AGENT))
        lire_icone = lire_icone or lire_image
        os.makedirs(dossier, exist_ok=True)

        def travail(hote):
            racine = "https://" + urllib.parse.urlsplit(sites[hote]).netloc
            octets = _chercher(racine, lire_page, lire_icone)
            if octets is None:
                return
            chemin = _fichier(dossier, hote)
            provisoire = f"{chemin}.{os.getpid()}.tmp"
            with open(provisoire, "wb") as f:
                f.write(octets)
            os.replace(provisoire, chemin)

        demandes = manquants[:PAR_APPEL]
        with concurrent.futures.ThreadPoolExecutor(PAR_APPEL) as pool:
            concurrent.futures.wait([pool.submit(travail, h) for h in demandes])
        for hote in demandes:
            rendus[hote] = _garde(dossier, hote)
        manquants = manquants[PAR_APPEL:]
    return {"logos": {h: v for h, v in rendus.items() if v is not None},
            "manquants": [sites[h] for h in manquants]}
