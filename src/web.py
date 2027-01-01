"""Recherche web rapide (lots 13-14-14b) : chaîne de moteurs + corpus.

    python web.py chercher "question" ["question en"] [-n 5] [--frais]
    python web.py corpus "question" [-n 5] [--frais]
    python web.py profond "question"
    python web.py tester <moteur>

Moteurs (ordre dans MAREXGEN_MOTEURS, posé par le pont) : essayés dans
l'ordre, arrêt au premier qui rend ≥ 1 résultat, un seul appel payé par
question, 12 s par appel et 40 s au total. Clés en environnement
(MAREXGEN_NWS_CLE / MAREXGEN_CLE_<MOTEUR>), jamais affichées.
Cache disque partagé (MAREXGEN_CACHE) : 30 min sujet chaud / 7 jours,
plafond 1 Go. Mise de côté des moteurs (MAREXGEN_MOTEURS_ETAT) : 401/402/
403 jusqu'à la relance, 429 10 min — nom, cause et fin seulement.
Erreur : message clair sans nom de service, sortie 2, jamais de trace.
"""
import argparse
import gzip
import hashlib
import http.client
import json
import os
import re
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

URL_DEFAUT = "https://nws.neva-ci.pro"
PLAFOND_CACHE = 1024 ** 3
BUDGET = 40.0                 # lot 14b : toute la commande, 2 questions comprises
MOTEURS_ORIGINE = ("nws", "tavily", "exa", "brave", "you", "parallel",
                   "oxylabs", "searxng", "jina")
# Comparés sans accents ni majuscules (voir _simple).
MOTS_CHAUDS = ("actualite", "prix", "price", "tarif", "version", "disponib",
               "aujourd'hui", "today", "dernier", "derniere", "latest",
               "news", "nouvelle", "recent")
# Sujets d'actualité : chaque moteur traduit dans SON paramètre de fraîcheur.
MOTS_ACTUALITE = ("actualite", "nouvelles", "news", "aujourd'hui", "today")
MOTS_VIDES_RELANCE = {"dernier", "derniers", "derniere", "dernieres",
                      "nouvelle", "nouvelles", "actualite", "actualites",
                      "latest", "news", "cherche", "recherche", "trouve",
                      "le", "la", "les", "un", "une", "des", "du", "de", "sur",
                      "pour", "avec", "dans", "the", "about", "on", "of"}

# Lot 14h : mots vides du filtre de pertinence (français + anglais). Ensemble
# distinct : MOTS_VIDES_RELANCE n'est pas modifié (relance simplifiée).
MOTS_VIDES_FILTRE = {
    # français : articles, pronoms, prépositions, mots de question, être/avoir/faire
    "le", "la", "les", "un", "une", "des", "du", "de", "d", "au", "aux", "et",
    "ou", "a", "en", "dans", "sur", "pour", "par", "avec", "sans", "chez",
    "vers", "entre", "comme", "mais", "donc", "car", "que", "qui", "quoi",
    "dont", "quand", "comment", "pourquoi", "combien", "quel", "quelle",
    "quels", "quelles", "est", "sont", "etre", "suis", "es", "sommes",
    "etes", "ai", "as", "avons", "avez", "ont", "avoir", "fait", "faire",
    "fais", "font", "je", "tu", "il", "elle", "on", "nous", "vous", "ils",
    "elles", "me", "te", "se", "lui", "leur", "leurs", "mon", "ma", "mes",
    "ton", "ta", "tes", "son", "sa", "ses", "notre", "nos", "votre", "vos",
    "ce", "cet", "cette", "ces", "cela", "ca", "ceci", "moi", "toi", "pas",
    "plus", "moins", "tres", "bien", "tout", "tous", "toute", "toutes",
    "aussi", "encore", "deja", "meilleur", "meilleure", "meilleurs",
    "meilleures", "prix", "tarif", "tarifs", "cout", "coute", "cher", "chers",
    # anglais
    "the", "an", "of", "to", "in", "on", "for", "and", "or", "with",
    "without", "is", "are", "was", "were", "be", "been", "being", "am", "do",
    "does", "did", "have", "has", "had", "i", "you", "he", "she", "it", "we",
    "they", "my", "your", "his", "her", "our", "their", "this", "that",
    "these", "those", "what", "which", "who", "whom", "whose", "when",
    "where", "why", "how", "best", "price", "prices", "cost", "cheap",
    "cheapest", "top", "good", "new", "latest", "about", "from", "by", "at",
    "as", "not", "no", "yes", "much", "many", "some", "any", "find", "search",
    "buy", "need", "want",
}


# ── garde de redirection (lot 14b) : jamais une clé vers un autre domaine ────
class _GardeDomaine(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        avant = urllib.parse.urlparse(req.full_url)
        apres = urllib.parse.urlparse(newurl)
        if avant.hostname != apres.hostname or (
                avant.scheme == "https" and apres.scheme != "https"):
            raise urllib.error.HTTPError(
                req.full_url, 470, "redirection vers un autre domaine refusée",
                headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


urllib.request.install_opener(urllib.request.build_opener(_GardeDomaine()))


def _simple(texte):
    """Minuscules, sans accents, apostrophe droite : pour comparer des mots."""
    decompose = unicodedata.normalize("NFKD", str(texte).replace("’", "'"))
    return "".join(c for c in decompose if not unicodedata.combining(c)).lower()


# ── moteurs (lot 14b) ────────────────────────────────────────────────────────
def _lire_moteurs():
    """Liste [{nom, actif, url}] depuis MAREXGEN_MOTEURS ; absente = nws seul
    (comportement lot 13, conservé pour les tests et les installs anciennes)."""
    brut = os.environ.get("MAREXGEN_MOTEURS", "").strip()
    if not brut:
        return [{"nom": "nws", "actif": True, "url": ""}]
    try:
        liste = json.loads(brut)
    except Exception:
        return []
    return [m for m in liste
            if isinstance(m, dict) and m.get("nom") in MOTEURS_ORIGINE]


def _cle_moteur(nom):
    if nom == "nws":
        return os.environ.get("MAREXGEN_NWS_CLE", "")
    return os.environ.get(f"MAREXGEN_CLE_{nom.upper()}", "")


def _collectes_locales():
    """Index des collectes de ce PC, posé par le pont quand il est prêt."""
    return os.path.isfile(os.environ.get("MAREXGEN_COLLECTES", ""))


def _base_nws(entree=None):
    if isinstance(entree, dict) and entree.get("url"):
        return str(entree["url"])
    return os.environ.get("MAREXGEN_NWS_URL", "") or URL_DEFAUT


def _configure(m):
    """Configuré = clé présente ; SearXNG : URL présente (clé facultative)."""
    if m.get("nom") == "searxng":
        return bool(str(m.get("url") or "").strip())
    return bool(_cle_moteur(str(m.get("nom") or "")))


def _entetes(en_tetes=None):
    # Nom honnête de l'app : « Python-urllib » est refusé d'office par
    # certains services, et un 403 mettrait le moteur de côté.
    base = {"Accept": "application/json", "Accept-Encoding": "gzip",
            "User-Agent": "MarexGen/1.0"}
    if en_tetes:
        base.update(en_tetes)
    return base


def _bearer(cle):
    return _entetes({"Authorization": f"Bearer {cle}",
                     "Content-Type": "application/json"})


def _construire(nom, entree, question, n, fraicheur, relance):
    """(url, en_tetes, corps dict|None) — formes documentées par la doc
    officielle de chaque moteur (vérifiées lot 14b)."""
    cle = _cle_moteur(nom)
    frais = fraicheur and not relance
    if nom == "tavily":
        corps = {"query": question, "max_results": n}
        if frais:
            corps["time_range"] = "month"
        return "https://api.tavily.com/search", _bearer(cle), corps
    if nom == "exa":
        corps = {"query": question, "numResults": n,
                 "contents": {"text": {"maxCharacters": 300}}}
        if frais:
            corps["startPublishedDate"] = (date.today() -
                                           timedelta(days=30)).isoformat()
        return "https://api.exa.ai/search", _bearer(cle), corps
    if nom == "brave":
        params = {"q": question, "count": min(20, max(1, n))}
        if frais:
            params["freshness"] = "pm"            # 31 jours (doc Brave)
        return ("https://api.search.brave.com/res/v1/web/search?"
                + urllib.parse.urlencode(params),
                _entetes({"X-Subscription-Token": cle}), None)
    if nom == "you":
        corps = {"query": question, "count": n}
        if frais:
            corps["freshness"] = "month"          # 30 jours (doc You.com)
        return "https://ydc-index.io/v1/search", _entetes(
            {"X-API-Key": cle, "Content-Type": "application/json"}), corps
    if nom == "parallel":
        # Doc : /v1 pour toute nouvelle intégration ; max_results y va dans
        # advanced_settings (422 sinon).
        corps = {"objective": question, "search_queries": [question],
                 "advanced_settings": {"max_results": n}}
        return "https://api.parallel.ai/v1/search", _entetes(
            {"x-api-key": cle, "Content-Type": "application/json"}), corps
    if nom == "oxylabs":
        # Doc : aucun paramètre de fraîcheur → rien envoyé.
        return ("https://webapi.oxylabs.io/v1/search", _bearer(cle),
                {"query": question, "max_results": n})
    if nom == "searxng":
        params = {"q": question, "format": "json"}
        if frais:
            params["time_range"] = "month"
        entetes = _entetes()
        if cle:
            entetes["Authorization"] = f"Bearer {cle}"
        return (str(entree.get("url") or "").rstrip("/")
                + "/search?" + urllib.parse.urlencode(params), entetes, None)
    if nom == "jina":
        # Doc : X-Respond-With: no-content = extraits sans contenu des pages.
        return ("https://s.jina.ai/" + urllib.parse.quote(question, safe=""),
                _entetes({"Authorization": f"Bearer {cle}",
                          "X-Respond-With": "no-content"}), None)
    raise ValueError(f"moteur inconnu : {nom}")


def _effectuer(url, en_tetes, corps, delai, essais=2):
    """Un appel HTTP ; nouvel essai après 1 s si coupure/délai/502/503/504."""
    for essai in range(1, essais + 1):
        try:
            donnees = json.dumps(corps).encode() if corps is not None else None
            requete = urllib.request.Request(url, data=donnees,
                                             headers=en_tetes)
            with urllib.request.urlopen(requete, timeout=delai) as reponse:
                brut = reponse.read()
                if reponse.headers.get("Content-Encoding") == "gzip":
                    brut = gzip.decompress(brut)
                return json.loads(brut.decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            if e.code not in (502, 503, 504) or essai == essais:
                raise
        except (OSError, http.client.HTTPException):  # coupure ou délai
            if essai == essais:
                raise
        time.sleep(1)


def _requete(chemin, cle, url_base, delai, corps=None, essais=2):
    """Forme NWS/lot13 (conservée : tests et corpus/profond)."""
    return _effectuer(url_base.rstrip("/") + chemin,
                      {"Authorization": f"Bearer {cle}",
                       "Content-Type": "application/json",
                       "Accept": "application/json",
                       "Accept-Encoding": "gzip"},
                      corps, delai, essais)


def _appeler(nom, entree, question, n, fraicheur, relance, delai, essais):
    """Un appel du moteur `nom` (seam de test : web._appeler)."""
    if nom == "nws":
        params = {"q": question, "max_results": n}
        if fraicheur and not relance:
            params["time_range"] = "month"
        return _requete("/search?" + urllib.parse.urlencode(params),
                        _cle_moteur("nws"), _base_nws(entree),
                        delai, None, essais)
    url, en_tetes, corps = _construire(nom, entree, question, n,
                                       fraicheur, relance)
    return _effectuer(url, en_tetes, corps, delai, essais)


def _parser(nom, reponse):
    """Réponse du moteur → sources normalisées (format commun lot 13)."""
    if not isinstance(reponse, (dict, list)):
        return []
    if nom == "brave":
        brut = (reponse.get("web") or {}).get("results") or []
    elif nom == "you":
        brut = (reponse.get("results") or {}).get("web") or []
    elif nom == "parallel":
        brut = [{**r, "content": " ".join(r.get("excerpts") or [])}
                for r in (reponse.get("results") or []) if isinstance(r, dict)]
    elif nom == "oxylabs":
        brut = [{**r, "content": " ".join(r.get("outline") or [])}
                for r in (reponse.get("results") or []) if isinstance(r, dict)]
    elif nom == "jina":
        brut = reponse.get("data") or []
    else:
        brut = _liste_sources(reponse)
    return _normaliser_sources(brut)


def _classer(e):
    """(statut, message) pour `web.py tester` — les 4 statuts de la carte."""
    code = getattr(e, "code", None)
    if code in (401, 403):
        return "cle-refusee", f"erreur HTTP {code}"
    if code in (402, 432, 433):          # 432/433 : plafonds de Tavily
        return "credits", f"erreur HTTP {code}"
    if code == 429:
        return "limite", "trop de demandes, réessaie plus tard"
    if code == 470:
        return "injoignable", "redirection vers un autre domaine refusée"
    if code is not None:
        return "injoignable", f"erreur HTTP {code}"
    return "injoignable", "service injoignable ou délai dépassé"


# ── mise de côté des moteurs (lot 14b) : nom, cause, fin — jamais de clé ──────
def _etat_chemin():
    return os.environ.get("MAREXGEN_MOTEURS_ETAT", "").strip() or None


def _lire_etat():
    chemin = _etat_chemin()
    if not chemin:
        return {}
    try:
        with open(chemin, encoding="utf-8") as f:
            donnees = json.load(f)
        return donnees if isinstance(donnees, dict) else {}
    except Exception:
        return {}


def _ecrire_etat(donnees):
    chemin = _etat_chemin()
    if not chemin:
        return
    try:
        dossier = os.path.dirname(chemin)
        if dossier:
            os.makedirs(dossier, exist_ok=True)
        tmp = f"{chemin}.{os.getpid()}.tmp"   # atomique : 2 questions en parallèle
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(donnees, f)
        os.replace(tmp, chemin)
    except Exception:
        pass


_VERROU_ETAT = threading.Lock()   # 2 questions en parallèle


def _marquer_etat(nom, cause, fin):
    with _VERROU_ETAT:
        donnees = _lire_etat()
        donnees[nom] = {"cause": cause, "fin": fin}
        _ecrire_etat(donnees)


def _liste_sources(reponse):
    if isinstance(reponse, list):
        return reponse
    if isinstance(reponse, dict):
        for cle in ("sources", "results", "hits", "items"):
            if isinstance(reponse.get(cle), list):
                return reponse[cle]
    return []


def _nettoyer(texte, limite=300):
    texte = re.sub(r"<[^>]+>", " ", str(texte or ""))
    texte = re.sub(r"\s+", " ", texte).strip()
    if len(texte) > limite:
        texte = texte[:limite].rsplit(" ", 1)[0]
    return texte


def _url_propre(url):
    """Retire utm_*, gclid et fbclid ; le reste de l'URL est gardé tel quel
    (la réencoder casserait certains liens)."""
    base, question, reste = url.partition("?")
    if not question:
        return url
    params, diese, ancre = reste.partition("#")
    gardes = [p for p in params.split("&")
              if not re.match(r"(utm_[^=]*|gclid|fbclid)(=|$)", p, re.I)]
    return base + ("?" + "&".join(gardes) if gardes else "") + diese + ancre


def _domaine(url):
    try:
        return urllib.parse.urlparse(url).hostname or ""
    except ValueError:
        return ""


def _limiter_par_site(sources):
    """2 résultats au plus par site, sauf si tout vient d'un seul site."""
    if len({s["domaine"] for s in sources} - {""}) <= 1:
        return sources
    par_site, sortie = {}, []
    for s in sources:
        site = s["domaine"].removeprefix("www.")
        par_site[site] = par_site.get(site, 0) + 1
        if not site or par_site[site] <= 2:
            sortie.append(s)
    return sortie


def _normaliser_sources(sources):
    vues, sortie = set(), []
    for s in sources:
        if not isinstance(s, dict):
            continue
        url = _url_propre(str(s.get("url") or ""))
        if not re.match(r"https?://", url, re.I):
            url = ""
        if url and url in vues:
            continue
        domaine = _domaine(url)
        vues.add(url)
        sortie.append({
            "titre": _nettoyer(s.get("title") or s.get("source") or s.get("path")
                               or "Sans titre", 120),
            "domaine": domaine,
            "extrait": _nettoyer(s.get("snippet") or s.get("text")
                                 or s.get("content") or s.get("description")
                                 or ""),
            "url": url,
        })
    return sortie


# ── cache disque (commun à tous les moteurs, lot 14b : clé sans URL) ─────────
def _dossier_cache():
    return os.environ.get("MAREXGEN_CACHE", "").strip() or None


def _cle_cache(route, question, n):
    normalisee = " ".join(unicodedata.normalize("NFKC", question).lower().split())
    brut = f"{route}\n{normalisee}\n{n}".encode()
    return hashlib.sha256(brut).hexdigest()


def _validite(question):
    bas = _simple(question)
    return 1800 if any(m in bas for m in MOTS_CHAUDS) else 7 * 86400


def _lire_cache(route, question, n, max_age=None):
    dossier = _dossier_cache()
    if not dossier:
        return None
    chemin = os.path.join(dossier, f"web-{_cle_cache(route, question, n)}.json")
    try:
        with open(chemin, encoding="utf-8") as f:
            entree = json.load(f)
        age = time.time() - float(entree["quand"])
        limite = max_age if max_age is not None else _validite(question)
        sources = entree["sources"]
        if (0 <= age <= limite and isinstance(sources, list) and sources and all(
                isinstance(s, dict) and all(
                    isinstance(s.get(c), str)
                    for c in ("titre", "domaine", "extrait", "url"))
                for s in sources)):
            return entree
    except Exception:
        pass
    return None


def _ecrire_cache(route, question, n, sources, synthese=""):
    dossier = _dossier_cache()
    if not dossier or not sources:
        return
    try:
        os.makedirs(dossier, exist_ok=True)
        chemin = os.path.join(
            dossier, f"web-{_cle_cache(route, question, n)}.json")
        tmp = f"{chemin}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"quand": time.time(), "sources": sources,
                       "synthese": synthese}, f, ensure_ascii=False)
        os.replace(tmp, chemin)
        _menage(dossier)
    except Exception:
        pass


def _menage(dossier):
    """Plafond 1 Go, plus anciens d'abord ; au plus une fois par jour."""
    marqueur = os.path.join(dossier, ".menage")
    try:
        if time.time() - os.path.getmtime(marqueur) < 86400:
            return
    except OSError:
        pass
    try:
        fichiers = []
        total = 0
        for nom in os.listdir(dossier):
            if re.fullmatch(r"web-[0-9a-f]{64}\.json", nom):
                chemin = os.path.join(dossier, nom)
                taille = os.path.getsize(chemin)
                fichiers.append((os.path.getmtime(chemin), chemin, taille))
                total += taille
        for _quand, chemin, taille in sorted(fichiers):
            if total <= PLAFOND_CACHE:
                break
            os.remove(chemin)
            total -= taille
        with open(marqueur, "w", encoding="utf-8") as f:
            f.write(str(int(time.time())))
    except Exception:
        pass


def _afficher(sources, entete="", synthese="", duree=None, en_cache=False):
    if entete:
        print(entete)
    if synthese:
        print(_nettoyer(synthese, 4000))
    for i, s in enumerate(sources, 1):
        print(f"[{i}] {s['titre']}" + (f" — {s['domaine']}" if s["domaine"] else ""))
        if s["extrait"]:
            print(f"    {s['extrait']}")
        if s["url"]:
            print(f"    {s['url']}")
    if en_cache:
        print("Durée : en cache")
    elif duree is not None:
        print(f"Durée : {duree:.1f} s".replace(".", ","))
    print(f"{len(sources)} résultat(s)")


def _simplifier(question):
    mots = [m for m in re.sub(r"\b(?:qu|[ldnsjcmt])['’]", " ", question,
                              flags=re.I).split()
            if _simple(m).strip(".,;:!?") not in MOTS_VIDES_RELANCE]
    return " ".join(mots)


# ── lot 14h : filtre de pertinence (route « chercher » seulement) ─────────────
def _mots_utiles(question):
    """Mots utiles de la question : _simple, sans MOTS_ACTUALITE,
    MOTS_VIDES_RELANCE, MOTS_VIDES_FILTRE, années seules ni petits nombres
    (« top 5 » : un chiffre isolé se trouve partout) ; 3 lettres au moins ou
    contenant un chiffre (C3530). Dédupliqués, ordre conservé."""
    utiles, vus = [], set()
    for mot in re.findall(r"[a-z0-9]+", _simple(question)):
        if mot in MOTS_VIDES_RELANCE or mot in MOTS_ACTUALITE \
                or mot in MOTS_VIDES_FILTRE:
            continue
        # Année seule ou petit nombre ; « 3530 » reste une référence.
        if re.fullmatch(r"(?:19|20)\d{2}|\d{1,2}", mot):
            continue
        if len(mot) < 3 and not any(ch.isdigit() for ch in mot):
            continue
        if mot not in vus:
            vus.add(mot)
            utiles.append(mot)
    return utiles


def _mot_dans_champ(mot, champ):
    """Vrai si `mot` (déjà _simple) correspond dans `champ` (_simple) :
    - référence avec un chiffre : sans espaces ni tirets, en partie de mot
      (C3530 trouve « iR-ADV C3530i » et « C 3530 ») ;
    - 6 lettres ou plus : ses 5 premières lettres au DÉBUT d'un mot ;
    - 3 à 5 lettres (ou A4, C5) : mot entier, « s » ou « x » final accepté."""
    if len(mot) >= 3 and any(ch.isdigit() for ch in mot):
        compact = re.sub(r"[\s-]+", "", mot)
        return bool(compact) and compact in re.sub(r"[\s-]+", "", champ)
    if len(mot) >= 6:
        prefixe = re.escape(mot[:5])
        return re.search(r"(?<![a-z0-9])" + prefixe, champ) is not None
    motif = r"(?<![a-z0-9])" + re.escape(mot) + r"[sx]?(?![a-z0-9])"
    return re.search(motif, champ) is not None


def _filtrer_pertinents(sources, question):
    """Garde les résultats dont le titre, l'extrait ou l'URL contient au moins
    un mot utile. Sécurité : aucun mot utile, ou tout écarté → liste d'origine.
    Ne provoque ni nouvelle recherche ni passage au moteur suivant."""
    if not sources:
        return sources
    mots = _mots_utiles(question)
    if not mots:
        return sources
    gardes = []
    for s in sources:
        if not isinstance(s, dict):
            continue
        champ = _simple(" ".join(str(s.get(c) or "")
                                 for c in ("titre", "extrait", "url")))
        if any(_mot_dans_champ(m, champ) for m in mots):
            gardes.append(s)
    return gardes if gardes else sources


def _chercher_une(route, question, n, frais, echeance=None):
    """(sources, synthese, entete_cache, erreur) pour une question.

    « chercher » : chaîne de moteurs dans l'ordre, arrêt au premier ≥ 1.
    corpus/profond : NWS seul (inchangé) ; corpus : les collectes de ce PC
    d'abord (lot 19-50), le serveur si elles ne donnent rien."""
    if route == "corpus" and _collectes_locales():
        import collectes
        try:
            trouvees = collectes.chercher(question, n)
        except Exception as e:      # noqa : index abîmé, le serveur répond
            print(f"collectes : {type(e).__name__}", file=sys.stderr)
            trouvees = []
        if trouvees or not _cle_moteur("nws"):
            return [{"titre": t["titre"] + (f" ({t['date']})" if t["date"] else ""),
                     "domaine": _domaine(t["url"]), "extrait": t["extrait"],
                     "url": _url_propre(t["url"])} for t in trouvees], "", "", None
    if not frais:
        entree_cache = _lire_cache(route, question, n)
        if entree_cache:
            quand = time.strftime("%d/%m/%Y %H:%M",
                                  time.localtime(entree_cache["quand"]))
            return (entree_cache["sources"], entree_cache.get("synthese", ""),
                    f"(réponse gardée du {quand})", None)
    if route != "chercher":
        cle = _cle_moteur("nws")
        if not cle:
            return None, "", "", "aucune clé configurée"
        try:
            if route == "corpus":
                reponse = _requete("/rag/search", cle, _base_nws(), 12,
                                   {"query": question, "limit": n})
            else:
                reponse = _requete("/deepsearch", cle, _base_nws(), 120, {
                    "question": question, "use_corpus": True, "use_web": True,
                    "include_answer": True, "max_sources": 8}, essais=1)
        except Exception as e:
            code = e.code if isinstance(e, urllib.error.HTTPError) else None
            if code is not None and code not in (502, 503, 504):
                return None, "", "", f"erreur HTTP {code}"
            entree_cache = _lire_cache(route, question, n, max_age=7 * 86400)
            if entree_cache:
                quand = time.strftime("%d/%m/%Y %H:%M",
                                      time.localtime(entree_cache["quand"]))
                return (entree_cache["sources"], entree_cache.get("synthese", ""),
                        f"(service indisponible : réponse gardée du {quand}, "
                        "peut être dépassée)", None)
            return None, "", "", (f"erreur HTTP {code}" if code else
                                  "service injoignable ou délai dépassé")
        synthese = ""
        if isinstance(reponse, dict):
            synthese = str(reponse.get("answer") or reponse.get("synthese") or "")
        sources = _normaliser_sources(_liste_sources(reponse))
        if sources and not (isinstance(reponse, dict) and reponse.get("warning")):
            _ecrire_cache(route, question, n, sources, synthese)
        return sources, synthese, "", None

    # ── chaîne de moteurs (lot 14b) ──
    actifs = [m for m in _lire_moteurs()
              if m.get("actif") and _configure(m)]
    etat = _lire_etat()
    maintenant = time.time()
    tenus = {m["nom"] for m in actifs
             if (etat.get(m["nom"]) or {}).get("cause") in ("refus", "credits")
             or float((etat.get(m["nom"]) or {}).get("fin") or 0) > maintenant}
    erreurs, sans_resultat = [], None    # 1er moteur qui a répondu « 0 »
    # Secours « réponse gardée » : aucun moteur n'a répondu et au moins un est
    # en panne de service (réseau/délai/5xx) — pas pour une clé ou un quota.
    panne = False
    fraicheur = any(m in _simple(question) for m in MOTS_ACTUALITE)
    for i, m in enumerate(actifs):
        nom = m["nom"]
        if nom in tenus:
            erreurs.append("moteur mis de côté (clé refusée ou limite atteinte)")
            continue
        if echeance is not None and time.time() >= echeance:
            # Moteurs restants jamais interrogés : « 0 résultat » serait faux.
            erreurs.append("délai dépassé")
            sans_resultat, panne = None, True
            break
        restants = [x for x in actifs[i + 1:] if x["nom"] not in tenus]
        delai = 12.0 if echeance is None else max(
            1.0, min(12.0, echeance - time.time()))
        # Nouvel essai : dernier moteur seulement, et s'il tient dans le budget.
        essais = 2 if not restants and (
            echeance is None or time.time() + 2 * delai + 1 <= echeance) else 1
        try:
            reponse = _appeler(nom, m, question, n, fraicheur, False,
                               delai, essais)
        except Exception as e:
            code = getattr(e, "code", None)
            if code in (401, 402, 403, 432, 433):
                # Jusqu'à la relance de l'app ou un changement de clé/URL.
                _marquer_etat(nom, "credits" if code in (402, 432, 433)
                              else "refus", 0)
                erreurs.append(f"erreur HTTP {code}")
            elif code == 429:
                _marquer_etat(nom, "limite", time.time() + 600)
                erreurs.append("erreur HTTP 429")
            elif code == 470:
                erreurs.append("redirection vers un autre domaine refusée")
            elif code is not None:
                erreurs.append(f"erreur HTTP {code}")
                panne = panne or code >= 500
            else:
                panne = True
                erreurs.append("service injoignable ou délai dépassé")
            continue
        # Certains moteurs ignorent n (SearXNG, Jina) : on coupe ici.
        # Lot 14h : filtre de pertinence d'abord (un hors-sujet ne prend pas la
        # place d'un bon résultat du même site), puis limite par site et [:n].
        trouve = _limiter_par_site(
            _filtrer_pertinents(_parser(nom, reponse), question))[:n]
        if trouve:
            synthese = ""
            if isinstance(reponse, dict):
                synthese = str(reponse.get("answer")
                               or reponse.get("synthese") or "")
            if not (isinstance(reponse, dict) and reponse.get("warning")):
                _ecrire_cache(route, question, n, trouve, synthese)
            return trouve, synthese, "", None
        sans_resultat = sans_resultat or m
    if sans_resultat or not erreurs:
        # Personne n'a de résultat : UNE relance simplifiée, sur le premier
        # moteur qui a répondu.
        simplifiee = _simplifier(question)
        if (sans_resultat and simplifiee
                and simplifiee.lower() != question.lower()
                and (echeance is None or time.time() < echeance)):
            premier = sans_resultat
            delai = 12.0 if echeance is None else max(
                1.0, min(12.0, echeance - time.time()))
            try:
                reponse = _appeler(premier["nom"], premier, simplifiee, n,
                                   fraicheur, True, delai, 1)
                trouve = _limiter_par_site(_filtrer_pertinents(
                    _parser(premier["nom"], reponse), question))[:n]
                if trouve:
                    synthese = ""
                    if isinstance(reponse, dict):
                        synthese = str(reponse.get("answer")
                                       or reponse.get("synthese") or "")
                    _ecrire_cache(route, question, n, trouve, synthese)
                    return trouve, synthese, "", None
            except Exception:
                pass
        return [], "", "", None          # 0 résultat(s), sortie 0
    if panne:
        # Aucun moteur n'a répondu : réponse gardée de moins de 7 j.
        entree_cache = _lire_cache(route, question, n, max_age=7 * 86400)
        if entree_cache:
            quand = time.strftime("%d/%m/%Y %H:%M",
                                  time.localtime(entree_cache["quand"]))
            return (entree_cache["sources"], entree_cache.get("synthese", ""),
                    f"(service indisponible : réponse gardée du {quand}, "
                    "peut être dépassée)", None)
    return None, "", "", erreurs[0]


def _tester(moteur):
    """web.py tester <moteur> : 1 recherche, ni cache ni mise de côté.
    Dernière ligne = JSON {statut, message} pour le pont."""
    def dire(statut, message, code=0):
        print(json.dumps({"statut": statut, "message": message},
                         ensure_ascii=False))
        return code
    entree = next((m for m in _lire_moteurs() if m.get("nom") == moteur), None)
    if entree is None or moteur not in MOTEURS_ORIGINE:
        return dire("injoignable", "moteur inconnu", 2)
    if moteur != "searxng" and not _cle_moteur(moteur):
        return dire("cle-refusee", "aucune clé configurée")
    if moteur == "searxng" and not str(entree.get("url") or "").strip():
        return dire("injoignable", "URL obligatoire")
    try:
        reponse = _appeler(moteur, entree, "test", 1, False, False, 12.0, 1)
        sources = _parser(moteur, reponse)
        return dire("ok", f"{len(sources)} résultat(s)")
    except Exception as e:
        statut, message = _classer(e)
        if moteur == "searxng" and getattr(e, "code", None) == 403:
            statut = "injoignable"
            message = "format JSON désactivé sur l'instance (search.formats)"
        return dire(statut, message)


def main(argv=None):
    parseur = argparse.ArgumentParser(prog="web.py")
    sous = parseur.add_subparsers(dest="commande", required=True)
    for nom in ("chercher", "corpus", "profond"):
        p = sous.add_parser(nom)
        p.add_argument("questions", nargs="+")
        p.add_argument("-n", type=int, default=5)
        p.add_argument("--frais", action="store_true")
    sous.add_parser("tester").add_argument("moteur")
    args = parseur.parse_args(argv)
    if args.commande == "tester":
        return _tester(args.moteur)
    n = max(1, min(30, args.n))
    if args.commande == "chercher":
        if not any(m.get("actif") and _configure(m)
                   for m in _lire_moteurs()):
            print("Recherche web indisponible : aucune clé configurée.")
            return 2
    elif not _cle_moteur("nws") and not (
            args.commande == "corpus" and _collectes_locales()):
        print("Recherche web indisponible : aucune clé configurée.")
        return 2
    # Deux textes = deux recherches. Au-delà (guillemets oubliés) ou hors
    # « chercher », tous les mots forment une seule question.
    if args.commande == "chercher" and len(args.questions) == 2:
        questions = list(dict.fromkeys(args.questions))
    else:
        questions = [" ".join(args.questions)]
    debut = time.time()
    echeance = debut + BUDGET if args.commande == "chercher" else None
    with ThreadPoolExecutor(max_workers=2) as pool:
        resultats = list(pool.map(
            lambda q: _chercher_une(args.commande, q, n, args.frais, echeance),
            questions))
    sources, syntheses, entetes, erreurs = [], [], [], []
    vues = set()
    for src, synthese, entete, erreur in resultats:
        if erreur:
            erreurs.append(erreur)
            continue
        if entete:
            entetes.append(entete)
        if synthese:
            syntheses.append(synthese)
        for s in src or []:
            if s["url"] and s["url"] in vues:
                continue
            vues.add(s["url"])
            sources.append(s)
    if args.commande == "chercher":
        sources = _limiter_par_site(sources)
    if not sources and erreurs:
        print(f"Recherche web en échec : {erreurs[0]}.")
        return 2
    if erreurs:
        entetes.append("(une des deux recherches a échoué)")
    _afficher(sources, "\n".join(dict.fromkeys(entetes)), "\n".join(syntheses),
              duree=time.time() - debut,
              en_cache=all(r[2] for r in resultats))
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    sys.exit(main())
