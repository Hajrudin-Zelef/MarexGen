"""Recherche web rapide (lots 13-14) : sources web et corpus externe.

    python web.py chercher "question" ["question en"] [-n 5] [--frais]
    python web.py corpus "question" [-n 5] [--frais]
    python web.py profond "question"

Cache disque (MAREXGEN_CACHE, posé par le pont ; absent = pas de cache) :
un fichier web-<sha256>.json par réponse, validité 30 min si sujet chaud
sinon 7 jours, plafond 1 Go. La clé n'est jamais affichée ni gardée.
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
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

URL_DEFAUT = "https://nws.neva-ci.pro"
PLAFOND_CACHE = 1024 ** 3
# Comparés sans accents ni majuscules (voir _simple).
MOTS_CHAUDS = ("actualite", "prix", "price", "tarif", "version", "disponib",
               "aujourd'hui", "today", "dernier", "derniere", "latest",
               "news", "nouvelle", "recent")
# Sujets d'actualité : le service ne rend que les pages du dernier mois.
MOTS_ACTUALITE = ("actualite", "nouvelles", "news", "aujourd'hui", "today")
MOTS_VIDES_RELANCE = {"dernier", "derniers", "derniere", "dernieres",
                      "nouvelle", "nouvelles", "actualite", "actualites",
                      "latest", "news", "cherche", "recherche", "trouve",
                      "le", "la", "les", "un", "une", "des", "du", "de", "sur",
                      "pour", "avec", "dans", "the", "about", "on", "of"}


def _simple(texte):
    """Minuscules, sans accents, apostrophe droite : pour comparer des mots."""
    decompose = unicodedata.normalize("NFKD", str(texte).replace("’", "'"))
    return "".join(c for c in decompose if not unicodedata.combining(c)).lower()


def _requete(chemin, cle, url_base, delai, corps=None, essais=2):
    """Un appel ; un nouvel essai après 1 s si coupure/délai/502/503/504."""
    for essai in range(1, essais + 1):
        try:
            donnees = json.dumps(corps).encode() if corps is not None else None
            requete = urllib.request.Request(
                url_base.rstrip("/") + chemin, data=donnees, headers={
                    "Authorization": f"Bearer {cle}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "Accept-Encoding": "gzip",
                })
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
        if url and url in vues:
            continue
        domaine = _domaine(url)
        vues.add(url)
        sortie.append({
            "titre": _nettoyer(s.get("title") or s.get("source") or s.get("path")
                               or "Sans titre", 120),
            "domaine": domaine,
            "extrait": _nettoyer(s.get("snippet") or s.get("text")
                                 or s.get("content") or ""),
            "url": url,
        })
    return sortie


# ── cache disque ─────────────────────────────────────────────────────────────
def _dossier_cache():
    return os.environ.get("MAREXGEN_CACHE", "").strip() or None


def _cle_cache(route, url_base, question, n):
    normalisee = " ".join(unicodedata.normalize("NFKC", question).lower().split())
    brut = f"{route}\n{url_base}\n{normalisee}\n{n}".encode()
    return hashlib.sha256(brut).hexdigest()


def _validite(question):
    bas = _simple(question)
    return 1800 if any(m in bas for m in MOTS_CHAUDS) else 7 * 86400


def _lire_cache(route, url_base, question, n, max_age=None):
    dossier = _dossier_cache()
    if not dossier:
        return None
    chemin = os.path.join(dossier, f"web-{_cle_cache(route, url_base, question, n)}.json")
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


def _ecrire_cache(route, url_base, question, n, sources, synthese=""):
    dossier = _dossier_cache()
    if not dossier or not sources:
        return
    try:
        os.makedirs(dossier, exist_ok=True)
        chemin = os.path.join(
            dossier, f"web-{_cle_cache(route, url_base, question, n)}.json")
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


def _chercher_une(route, question, n, cle, url_base, frais):
    """(sources, synthese, entete_cache, erreur) pour une question."""
    if not frais:
        entree = _lire_cache(route, url_base, question, n)
        if entree:
            quand = time.strftime("%d/%m/%Y %H:%M", time.localtime(entree["quand"]))
            return (entree["sources"], entree.get("synthese", ""),
                    f"(réponse gardée du {quand})", None)
    try:
        if route == "chercher":
            params = {"q": question, "max_results": n}
            if any(m in _simple(question) for m in MOTS_ACTUALITE):
                params["time_range"] = "month"
            q = urllib.parse.urlencode(params)
            reponse = _requete(f"/search?{q}", cle, url_base, 12)
        elif route == "corpus":
            reponse = _requete("/rag/search", cle, url_base, 12,
                               {"query": question, "limit": n})
        else:
            reponse = _requete("/deepsearch", cle, url_base, 120, {
                "question": question, "use_corpus": True, "use_web": True,
                "include_answer": True, "max_sources": 8}, essais=1)
    except Exception as e:
        code = e.code if isinstance(e, urllib.error.HTTPError) else None
        if code is not None and code not in (502, 503, 504):
            return None, "", "", f"erreur HTTP {code}"
        # Secours : réponse gardée de moins de 7 jours, marquée et datée.
        entree = _lire_cache(route, url_base, question, n, max_age=7 * 86400)
        if entree:
            quand = time.strftime("%d/%m/%Y %H:%M", time.localtime(entree["quand"]))
            return (entree["sources"], entree.get("synthese", ""),
                    f"(service indisponible : réponse gardée du {quand}, "
                    "peut être dépassée)", None)
        return None, "", "", (f"erreur HTTP {code}" if code else
                              "service injoignable ou délai dépassé")
    synthese = ""
    if isinstance(reponse, dict):
        synthese = str(reponse.get("answer") or reponse.get("synthese") or "")
    sources = _normaliser_sources(_liste_sources(reponse))
    if not sources and route == "chercher":
        # 0 résultat : une relance avec les mots importants seulement.
        mots = [m for m in re.sub(r"\b(?:qu|[ldnsjcmt])['’]", " ", question,
                                  flags=re.I).split()
                if _simple(m).strip(".,;:!?") not in MOTS_VIDES_RELANCE]
        simplifiee = " ".join(mots)
        if simplifiee and simplifiee.lower() != question.lower():
            q = urllib.parse.urlencode({"q": simplifiee, "max_results": n})
            try:
                reponse = _requete(f"/search?{q}", cle, url_base, 12, essais=1)
                sources = _normaliser_sources(_liste_sources(reponse))
            except Exception:
                pass
    if sources and not (isinstance(reponse, dict) and reponse.get("warning")):
        _ecrire_cache(route, url_base, question, n, sources, synthese)
    return sources, synthese, "", None


def main(argv=None):
    parseur = argparse.ArgumentParser(prog="web.py")
    sous = parseur.add_subparsers(dest="commande", required=True)
    for nom in ("chercher", "corpus", "profond"):
        p = sous.add_parser(nom)
        p.add_argument("questions", nargs="+")
        p.add_argument("-n", type=int, default=5)
        p.add_argument("--frais", action="store_true")
    args = parseur.parse_args(argv)
    cle = os.environ.get("MAREXGEN_NWS_CLE", "")
    url_base = os.environ.get("MAREXGEN_NWS_URL", "") or URL_DEFAUT
    if not cle:
        print("Recherche web indisponible : aucune clé configurée.")
        return 2
    n = max(1, min(30, args.n))
    # Deux textes = deux recherches. Au-delà (guillemets oubliés) ou hors
    # « chercher », tous les mots forment une seule question.
    if args.commande == "chercher" and len(args.questions) == 2:
        questions = list(dict.fromkeys(args.questions))
    else:
        questions = [" ".join(args.questions)]
    debut = time.time()
    with ThreadPoolExecutor(max_workers=2) as pool:
        resultats = list(pool.map(
            lambda q: _chercher_une(args.commande, q, n, cle, url_base, args.frais),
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
