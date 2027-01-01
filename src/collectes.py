"""Les collectes de l'utilisateur, cherchées sur ce PC (lot 19-50).

Dossier : <données>/corpus-nws, copie Git du dépôt que son serveur remplit.
On le lit et on le rafraîchit (git pull), jamais on n'y écrit. La liste des
fiches et leurs étiquettes françaises viennent de corpus_articles.jsonl : une
question en français trouve ainsi une fiche en anglais.

Index à part de ses documents (<données>/collectes.db). Il ne contient pas le
texte, seulement les mots ramenés à leur racine ; les extraits sont relus dans
les fiches. Une fiche changée reçoit un nouveau numéro : l'ancien, absent de
la table « fiches », est ignoré, et la base est refaite quand il y en a trop.

    python collectes.py chercher "question" [-n 6] [--base <collectes.db>]
    python collectes.py actualiser --dossier <dossier> --base <collectes.db>
"""
import argparse
import json
import math
import os
import re
import sqlite3
import subprocess
import sys
import time
import unicodedata

from corpus import MOTS_VIDES as VIDES_FR

LISTE = "corpus_articles.jsonl"
VERSION = "1"
TEXTE_MAX = 60_000          # caractères lus par fiche
LOT = 400                   # fiches par transaction
PERIMEES_MAX = 0.15         # au-delà, la base est refaite
EXTRAIT = 700
DELAI_GIT = 900
VARIABLE = "MAREXGEN_COLLECTES"     # chemin de l'index, posé par le pont

_MOT = re.compile(r"\d+(?:\.\d+)+|[^\W_]+")
_VIDES_EN = frozenset("""
an are be been but by can could did do does for from had has have he her his
how i if its my no not of on or our she so some such than that the their them
then there these they this those to was we were what when where which who why
will with would you your about into more most other over also just only any all
may new use used using one two get make like
""".split())
_VIDES_QUESTION = frozenset("""
bonjour bonsoir salut merci sam difference differences meilleur meilleure
meilleurs quoi sert servir besoin savoir parle parler resume resumer explique
expliquer comparer compare vs dire sais connais penses pense faut falloir
utiliser utilise mettre place marche marcher fonctionne fonctionner exemple
aujourd hui derniere dernieres dernier derniers nouvelle nouvelles nouveau
nouveaux actualite actualites actu recent recents recente recentes info infos
chose choses truc trucs hier demain soir matin
""".split())
_RECENT = re.compile(
    r"\b(derni\w+|nouveaut\w+|nouvel\w+|nouveau\w*|actu\w*|r[ée]cent\w*|"
    r"aujourd|cette semaine|ce mois|latest|news)\b", re.I)
# Français et anglais partagent beaucoup de racines techniques : ôter la
# terminaison rapproche « configurer », « configuration » et « configuring ».
_FINS = tuple(sorted("""
issements issement ements ement ations ation ateurs ateur ateuse atrice euses
euse eurs eur ables able ibles ible ives ive ifs if ees ee es er ez ent ant
ants ante antes ing ings ed e s x
""".split(), key=len, reverse=True))


def _sans_accents(texte):
    return "".join(c for c in unicodedata.normalize("NFD", texte)
                   if not unicodedata.combining(c))


_racines = {}


def racine(mot):
    """Racine d'un mot, "" pour un mot vide ou une lettre seule."""
    connue = _racines.get(mot)
    if connue is not None:
        return connue
    net = _sans_accents(mot.lower()).replace("œ", "oe").replace("æ", "ae")
    if len(net) < 2 or len(net) > 40 or net in VIDES_FR or mot.lower() in VIDES_FR \
            or net in _VIDES_EN:
        r = ""
    else:
        r = net
        if not any(c.isdigit() for c in net):
            for fin in _FINS:
                if len(net) - len(fin) >= 4 and net.endswith(fin):
                    r = net[:-len(fin)]
                    break
    if len(_racines) < 400_000:
        _racines[mot] = r
    return r


def _racines_de(texte):
    """Racines d'un texte. « 5.6 » reste d'un bloc (5v6) ; un chiffre seul se
    colle au mot d'avant : « RAID 5 » donne raid et raid5, comme « RAID5 »."""
    sortie, avant = [], ""
    for mot in _MOT.findall(texte):
        if len(mot) == 1 and mot.isdigit():
            if avant:
                sortie.append(avant + mot)
            avant = ""
            continue
        r = mot.replace(".", "v") if "." in mot else racine(mot)
        if r:
            sortie.append(r)
        avant = r
    return sortie


def termes_de(question, maximum=14):
    """Racines utiles d'une question, sans doublon ni mot de politesse."""
    utile = re.sub(r"[^\W\d_]+", lambda m: "" if _sans_accents(m.group().lower())
                   in _VIDES_QUESTION else m.group(), question or "")
    return list(dict.fromkeys(_racines_de(utile)))[:maximum]


# ── lecture d'une fiche ──────────────────────────────────────────────────────
def _champ(entete, nom):
    m = re.search(rf"^{nom}\s*:\s*(.+)$", entete, re.M)
    return m.group(1).strip().strip("\"'") if m else ""


def _date(entete, corps, chemin):
    for source in (_champ(entete, "published_at"), _champ(entete, "date"),
                   _champ(entete, "fetched_at")):
        if re.match(r"20\d\d-\d\d-\d\d", source):
            return source[:10]
    m = re.search(r"(?:Collection date|Date)\W{1,8}(20\d\d-\d\d-\d\d)", corps[:3000])
    if m:
        return m.group(1)
    # Nom du dossier : AAMMJJ (collect-261230) ou JJMMAA (collect-240926).
    m = re.search(r"-(\d\d)(\d\d)(\d\d)(?:\D|$)", chemin.split("/", 1)[0])
    if m:
        a, b, c = m.groups()
        demain = time.strftime("%Y-%m-%d", time.localtime(time.time() + 86400))
        for an, mois, jour in ((a, b, c), (c, b, a)):
            date = f"20{an}-{mois}-{jour}"
            if "2026" <= date <= demain and 1 <= int(mois) <= 12 and 1 <= int(jour) <= 31:
                return date
    return ""


def lire_fiche(dossier, chemin):
    """{titre, url, date, corps} ; None si la fiche est illisible."""
    complet = os.path.join(dossier, *chemin.split("/"))
    try:
        with open(complet, encoding="utf-8", errors="replace") as f:
            brut = f.read(TEXTE_MAX)
    except (OSError, ValueError):
        return None
    entete, corps = "", brut
    m = re.match(r"\ufeff?---\r?\n(.*?)\r?\n---\r?\n", brut, re.S)
    if m:
        entete, corps = m.group(1), brut[m.end():]
    titre = _champ(entete, "title")
    if not titre:
        m = re.search(r"^#\s+(.+)$", corps, re.M)
        titre = m.group(1).strip() if m else os.path.basename(chemin)[:-3]
    url = _champ(entete, "source")
    if not url.startswith("http"):
        m = re.search(r"(?:Source|URL)\W{1,8}(https?://[^\s)>\"]+)", corps[:3000])
        url = m.group(1) if m else ""
    return {"titre": titre, "url": url, "date": _date(entete, corps, chemin),
            "corps": corps.strip()}


# ── index ────────────────────────────────────────────────────────────────────
def connecter(base):
    conn = sqlite3.connect(base, timeout=15)
    try:
        conn.execute(f"PRAGMA mmap_size = {min(os.path.getsize(base), 2 * 1024 ** 3)}")
    except OSError:
        pass
    return conn


def _schema(conn):
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS meta (cle TEXT PRIMARY KEY, valeur TEXT);
        CREATE TABLE IF NOT EXISTS fiches (
            id INTEGER PRIMARY KEY AUTOINCREMENT, chemin TEXT UNIQUE,
            marque TEXT, titre TEXT, resume TEXT, date TEXT, url TEXT);
        CREATE VIRTUAL TABLE IF NOT EXISTS mots USING fts5(
            etiquettes, titre, texte, content = '', tokenize = 'unicode61');
    """)


def _meta(conn, cle, defaut=""):
    ligne = conn.execute("SELECT valeur FROM meta WHERE cle = ?", (cle,)).fetchone()
    return ligne[0] if ligne else defaut


def _poser(conn, **valeurs):
    conn.executemany("INSERT OR REPLACE INTO meta VALUES (?, ?)",
                     [(c, str(v)) for c, v in valeurs.items()])


def _lire_liste(dossier):
    """{chemin: (étiquettes, résumé)} ; une ligne abîmée est passée."""
    liste = {}
    with open(os.path.join(dossier, LISTE), encoding="utf-8", errors="replace") as f:
        for ligne in f:
            try:
                d = json.loads(ligne)
                chemin = str(d["chemin"]).replace("\\", "/")
            except (ValueError, KeyError, TypeError):
                continue
            # Dossiers « _… » et fichiers INDEX : des listes de liens.
            if chemin.startswith(("/", "_")) \
                    or chemin.rsplit("/", 1)[-1].upper().startswith("INDEX") or ":" in chemin.split("/", 1)[0] \
                    or ".." in chemin.split("/"):
                continue
            titre, mots, resume = (str(d.get(c) or "").strip() for c in
                                   ("titre_fr", "mots_cles_fr", "resume_fr"))
            liste[chemin] = (titre, mots, resume)
    return liste


def _rafraichir(dossier):
    """git pull sans fenêtre ni question ; "" si tout va bien."""
    if not os.path.isdir(os.path.join(dossier, ".git")):
        return ""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never")
    try:
        r = subprocess.run(
            ["git", "-C", dossier, "pull", "--ff-only", "--quiet"],
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=DELAI_GIT, env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except FileNotFoundError:
        return "Git n'est pas installé"
    except (OSError, subprocess.SubprocessError) as e:
        return f"mise à jour impossible ({type(e).__name__})"
    return "" if r.returncode == 0 else "mise à jour impossible (internet ou connexion à GitHub)"


def actualiser(dossier, base, git=True):
    """Récupère les nouveautés puis met l'index à jour, par lots : arrêtée
    en route, elle reprend où elle en était."""
    erreur = _rafraichir(dossier) if git else ""
    liste = _lire_liste(dossier)
    if os.path.isfile(base):
        conn = connecter(base)
        try:
            _schema(conn)
            n, dernier = conn.execute(
                "SELECT COUNT(*), COALESCE(MAX(id), 0) FROM fiches").fetchone()
            bon = _meta(conn, "version") == VERSION and (
                dernier < 1000 or 1 - n / dernier < PERIMEES_MAX)
        except sqlite3.DatabaseError:
            bon = False
        conn.close()
        if not bon:
            for suite in ("", "-wal", "-shm"):
                try:
                    os.remove(base + suite)
                except FileNotFoundError:
                    pass
    os.makedirs(os.path.dirname(os.path.abspath(base)), exist_ok=True)
    conn = connecter(base)
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
        _schema(conn)
        connues = dict(conn.execute("SELECT chemin, marque FROM fiches"))
        a_faire = []
        for chemin, etiquettes in liste.items():
            try:
                st = os.stat(os.path.join(dossier, *chemin.split("/")))
            except (OSError, ValueError):
                continue
            marque = f"{st.st_size}:{int(st.st_mtime)}:{sum(map(len, etiquettes))}"
            if connues.pop(chemin, None) != marque:
                a_faire.append((chemin, marque, etiquettes))
        with conn:
            # Ce qui reste n'est plus dans la liste ou sur le disque.
            conn.executemany("DELETE FROM fiches WHERE chemin = ?",
                             [(c,) for c in connues])
            _poser(conn, version=VERSION, essai=int(time.time()), dossier=os.path.abspath(dossier),
                   total=len(liste), reste=len(a_faire), erreur=erreur)
        for debut in range(0, len(a_faire), LOT):
            with conn:
                for chemin, marque, (titre_fr, mots_fr, resume) in a_faire[debut:debut + LOT]:
                    fiche = lire_fiche(dossier, chemin)
                    if fiche is None:
                        continue
                    conn.execute("DELETE FROM fiches WHERE chemin = ?", (chemin,))
                    numero = conn.execute(
                        "INSERT INTO fiches (chemin, marque, titre, resume, date, url) "
                        "VALUES (?, ?, ?, ?, ?, ?)",
                        (chemin, marque, titre_fr or fiche["titre"], resume,
                         fiche["date"], fiche["url"])).lastrowid
                    conn.execute(
                        "INSERT INTO mots (rowid, etiquettes, titre, texte) VALUES (?, ?, ?, ?)",
                        (numero, " ".join(_racines_de(f"{titre_fr} {mots_fr} {resume}")),
                         " ".join(_racines_de(fiche["titre"])),
                         " ".join(_racines_de(fiche["corps"]))))
                _poser(conn, reste=max(0, len(a_faire) - debut - LOT))
        with conn:
            if a_faire:
                conn.execute("INSERT INTO mots (mots) VALUES ('optimize')")
            _poser(conn, reste=0, prete=1)
            if not erreur:
                _poser(conn, mise_a_jour=time.strftime("%Y-%m-%dT%H:%M:%S%z"))
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        return {"fiches": conn.execute("SELECT COUNT(*) FROM fiches").fetchone()[0],
                "nouvelles": len(a_faire), "retirees": len(connues), "erreur": erreur}
    finally:
        conn.close()


def statut(base):
    vide = {"fiches": 0, "total": 0, "reste": 0, "prete": False, "essai": 0,
            "mise_a_jour": "", "erreur": ""}
    if not os.path.isfile(base):
        return vide
    conn = connecter(base)
    try:
        return {"fiches": conn.execute("SELECT COUNT(*) FROM fiches").fetchone()[0],
                "total": int(_meta(conn, "total", "0")),
                "reste": int(_meta(conn, "reste", "0")),
                "essai": int(_meta(conn, "essai", "0")),
                "prete": _meta(conn, "prete") == "1",
                "mise_a_jour": _meta(conn, "mise_a_jour"),
                "erreur": _meta(conn, "erreur")}
    except (sqlite3.DatabaseError, ValueError):
        return vide
    finally:
        conn.close()


# ── recherche ────────────────────────────────────────────────────────────────
def _passages(corps, poids, maximum=EXTRAIT):
    """(extrait, note du meilleur) : les paragraphes qui portent le plus de
    mots cherchés, remis dans l'ordre."""
    notes = []
    blocs = (b[i:i + 1200] for b in re.split(r"\n\s*\n", corps)
             for i in range(0, len(b), 1200))
    for rang, brut in enumerate(blocs):
        p = re.sub(r"\s+", " ", brut).strip()
        if len(p) < 40 or re.match(r"#+ [^\n]*$", brut.strip()) or re.match(r"[-*] \*\*(Source|Site|Type|Language|Verif|Coll)", p):
            continue
        presents = set(_racines_de(p))
        note = sum(w for t, w in poids.items() if t in presents)
        notes.append((-note, rang, p))
    notes.sort()
    gardes, place = [], maximum
    for note, rang, p in notes:
        if gardes and (note == 0 or place < 120):
            break
        gardes.append((rang, p[:place].rsplit(" ", 1)[0] + " …" if len(p) > place else p))
        place -= len(p)
        if place <= 0:
            break
    return " […] ".join(p for _, p in sorted(gardes)), -notes[0][0] if notes else 0


def chercher(question, n=6, base=None):
    """Les fiches qui répondent le mieux : [{titre, url, date, extrait,
    chemin, note}]. Liste vide si rien ne colle vraiment (le serveur peut
    alors prendre le relais)."""
    base = base or os.environ.get(VARIABLE, "")
    termes = termes_de(question)
    if not termes or not base or not os.path.isfile(base):
        return []
    conn = connecter(base)
    try:
        dossier = _meta(conn, "dossier")
        total = max(1, conn.execute("SELECT COUNT(*) FROM fiches").fetchone()[0])
        poids = {}
        for t in termes:
            df = conn.execute("SELECT COUNT(*) FROM mots WHERE mots MATCH ?",
                              (f'"{t}"',)).fetchone()[0]
            # Mot inconnu partout : il ne peut départager aucune fiche.
            if df:
                poids[t] = math.log(1 + total / df)
        if not poids:
            return []
        lignes = conn.execute(
            "SELECT f.chemin, f.titre, f.resume, f.date, f.url, m.note FROM ("
            " SELECT rowid AS id, bm25(mots, 5.0, 3.0, 1.0) AS note FROM mots"
            " WHERE mots MATCH ? ORDER BY note LIMIT ?) AS m"
            " JOIN fiches AS f ON f.id = m.id ORDER BY m.note",
            (" OR ".join(f'"{t}"' for t in poids), 60)).fetchall()
    except sqlite3.DatabaseError:
        return []
    finally:
        conn.close()
    somme = sum(poids.values())
    recent = bool(_RECENT.search(question))
    jour = time.time() / 86400
    trouves = []
    for chemin, titre, resume, date, url, note in lignes[:max(24, n * 4)]:
        fiche = lire_fiche(dossier, chemin)
        if fiche is None:
            continue
        # Les mots doivent se trouver ensemble (titre et résumé, ou un même
        # paragraphe) : un guide de 200 pages contient tous les mots.
        extrait, note_passage = _passages(fiche["corps"], poids)
        tete = set(_racines_de(f"{titre} {resume} {fiche['titre']}"))
        sujet = sum(w for t, w in poids.items() if t in tete) / somme
        couverture = max(note_passage / somme, sujet)
        if couverture < 0.5:
            continue
        valeur = -note * (0.2 + 0.5 * couverture + 0.5 * sujet)
        if recent and date:
            try:
                age = jour - time.mktime(time.strptime(date, "%Y-%m-%d")) / 86400
                valeur *= 1 + 0.6 * math.exp(-max(0, age) / 20)
            except (ValueError, OverflowError):
                pass
        if resume and resume not in extrait:
            extrait = f"{resume} — {extrait}" if extrait else resume
        trouves.append((valeur, {"titre": titre, "url": url, "date": date,
                                 "extrait": extrait, "chemin": chemin,
                                 "note": round(valeur, 2)}))
    trouves.sort(key=lambda t: -t[0])
    sortie, titres = [], []
    for _, r in trouves:
        mots = set(_racines_de(r["titre"]))
        # Même article collecté deux fois, titre à peine différent.
        if any(len(mots & m) >= 0.75 * len(mots | m) for m in titres):
            continue
        titres.append(mots)
        sortie.append(r)
        if len(sortie) >= n:
            break
    return sortie


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:       # noqa : sortie remplacée par un test
        pass
    analyseur = argparse.ArgumentParser(prog="collectes.py")
    sous = analyseur.add_subparsers(dest="commande", required=True)
    c = sous.add_parser("chercher")
    c.add_argument("question")
    c.add_argument("-n", type=int, default=6)
    c.add_argument("--base", default=None)
    a = sous.add_parser("actualiser")
    a.add_argument("--dossier", required=True)
    a.add_argument("--base", required=True)
    a.add_argument("--sans-git", action="store_true")
    args = analyseur.parse_args(argv)
    if args.commande == "actualiser":
        print(json.dumps(actualiser(args.dossier, args.base, git=not args.sans_git),
                         ensure_ascii=False))
        return 0
    for r in chercher(args.question, args.n, args.base):
        print(f"{r['note']:7.2f}  {r['date'] or '----------'}  {r['titre']}\n"
              f"         {r['url']}\n         {r['extrait'][:300]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
