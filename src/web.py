"""Recherche web rapide (lot 13) : sources web et corpus externe.

    python web.py chercher "question" [-n 5]   recherche web simple et rapide
    python web.py corpus "question" [-n 5]     corpus externe (technique/veille)
    python web.py profond "question"           recherche approfondie (sur demande)

La clé et l'URL viennent de l'environnement (posées par le pont) ; la clé
n'est jamais affichée, même en erreur. Erreur réseau/HTTP : message clair
sans nom de service, code de sortie 2, jamais de trace Python.
"""
import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

URL_DEFAUT = "https://nws.neva-ci.pro"


def _requete(chemin, cle, url_base, delai, corps=None):
    url = url_base.rstrip("/") + chemin
    donnees = json.dumps(corps).encode() if corps is not None else None
    requete = urllib.request.Request(url, data=donnees, headers={
        "Authorization": f"Bearer {cle}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    })
    with urllib.request.urlopen(requete, timeout=delai) as reponse:
        return json.loads(reponse.read().decode("utf-8", "replace"))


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
    return texte[:limite]


def _afficher(sources):
    for i, s in enumerate(sources, 1):
        if not isinstance(s, dict):
            continue
        titre = _nettoyer(s.get("title") or s.get("source") or s.get("path") or "Sans titre", 120)
        url = str(s.get("url") or "")
        domaine = urllib.parse.urlparse(url).hostname or ""
        extrait = _nettoyer(s.get("snippet") or s.get("text") or s.get("content") or "")
        print(f"[{i}] {titre}" + (f" — {domaine}" if domaine else ""))
        if extrait:
            print(f"    {extrait}")
        if url:
            print(f"    {url}")
    print(f"{len(sources)} résultat(s)")


def main(argv=None):
    parseur = argparse.ArgumentParser(prog="web.py")
    sous = parseur.add_subparsers(dest="commande", required=True)
    for nom in ("chercher", "corpus", "profond"):
        p = sous.add_parser(nom)
        p.add_argument("question")
        p.add_argument("-n", type=int, default=5)
    args = parseur.parse_args(argv)
    cle = os.environ.get("MAREXGEN_NWS_CLE", "")
    url_base = os.environ.get("MAREXGEN_NWS_URL", "") or URL_DEFAUT
    if not cle:
        print("Recherche web indisponible : aucune clé configurée.")
        return 2
    n = max(1, min(30, args.n))
    try:
        if args.commande == "chercher":
            q = urllib.parse.urlencode({"q": args.question, "max_results": n})
            reponse = _requete(f"/search?{q}", cle, url_base, 30)
            _afficher(_liste_sources(reponse))
        elif args.commande == "corpus":
            reponse = _requete("/rag/search", cle, url_base, 30,
                               {"query": args.question, "limit": n})
            _afficher(_liste_sources(reponse))
        else:
            reponse = _requete("/deepsearch", cle, url_base, 120, {
                "question": args.question, "use_corpus": True, "use_web": True,
                "include_answer": True, "max_sources": 8})
            if isinstance(reponse, dict):
                synthese = reponse.get("answer") or reponse.get("synthese")
                if synthese:
                    print(_nettoyer(synthese, 4000))
            _afficher(_liste_sources(reponse))
    except urllib.error.HTTPError as e:
        print(f"Recherche web en échec : erreur HTTP {e.code}.")
        return 2
    except Exception:
        print("Recherche web en échec : service injoignable ou délai dépassé.")
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    sys.exit(main())
