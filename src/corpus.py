"""Corpus de documents personnels de l'utilisateur (lot 11).

Un dossier choisi dans l'app (sous-dossiers compris) est découpé en morceaux
d'environ 800 caractères et rangé dans un index SQLite FTS5 (classement
BM25 intégré, accents ignorés). L'agent y cherche AVANT de répondre à une
question sur les documents, avec la ligne de commande :

    python corpus.py chercher "question" [-n 5] [--base <corpus.db>]

Formats : PDF (pypdf, seule dépendance ajoutée), Word .docx (lu directement
dans le zip, sans dépendance), Markdown, texte. Les PDF scannés (pages sans
texte) sont comptés et signalés, pas lus (pas d'OCR). Tout reste sur le PC.

Mise à jour incrémentale : seuls les fichiers nouveaux ou modifiés (taille
ou date) sont relus, les supprimés sont retirés ; chaque fichier est validé
dans sa propre transaction (une indexation interrompue garde ce qui est fait).
"""

import argparse
import os
import re
import sqlite3
import sys
import time
import unicodedata
import zipfile
from datetime import datetime
from xml.etree import ElementTree

EXTENSIONS = (".pdf", ".docx", ".md", ".markdown", ".txt")
TAILLE_MAX = 50 * 1024 * 1024
DOCX_XML_MAX = 60 * 1024 * 1024   # document.xml décompressé (garde-fou zip)
MORCEAU = 800
CHEVAUCHEMENT = 150
VERSION = "1"
LISTE_MAX = 50                    # fichiers en erreur / scannés rendus au statut

# Lot 11b : sous-dossiers du dossier par défaut <données>/rag/ — nom →
# (description pour la consigne agent, texte du README.txt déposé dedans).
# Créés seulement dans le dossier par défaut, jamais dans un dossier choisi.
SOUS_DOSSIERS = {
    "technique": (
        "manuels, codes d'erreur, notes de service copieurs",
        "Manuels techniques, codes d'erreur et notes de service copieurs.\n"
        "Range ici les PDF constructeurs et les procédures de dépannage machine.\n"),
    "procedures": (
        "modes opératoires et check-lists Mediatec",
        "Modes opératoires et check-lists Mediatec.\n"
        "Ce qui fait foi en interne : en cas de désaccord, procedures prime.\n"),
    "clients": (
        "fiches d'intervention, contrats, plans par client",
        "Fiches d'intervention, contrats et plans par client.\n"
        "Un sous-dossier par client si tu veux, l'indexation suit.\n"),
    "rag-interne": (
        "documents perso bruts",
        "Documents personnels bruts, non triés.\n"),
    "corpus": (
        "contenus collectés, moins fiables, à recouper",
        "Contenus collectés (web, veille) : moins fiables, à recouper\n"
        "avec technique et procedures avant de t'y fier.\n"),
}

# Mots vides retirés des questions (sinon « le », « de »… dominent BM25).
MOTS_VIDES = frozenset("""
a à afin ai aie aies ait alors as au aucun aucune aussi autre aux avais avait avec avez avoir
avons c ça car ce ceci cela celle celles celui cependant ces cet cette ceux chaque chez ci comme
comment d dans de des depuis dont donc du elle elles en encore entre es est et étaient était été
être eu eux fait faire fais il ils j je jusqu l la le les leur leurs lui m ma mais me même mes
moi mon n ne ni nos notre nous on ont ou où par parce pas peu peut plus pour pourquoi qu quand
que quel quelle quelles quels qui quoi s sa sans se sera ses si sien son sont sous sur t ta te
tes toi ton tous tout toute toutes très tu un une vos votre vous y the of and or to in is it
dis donne trouve cherche montre explique peux pourrais veux voudrais svp stp merci document
documents fichier fichiers
""".split())


class ErreurLecture(Exception):
    """Fichier illisible (message destiné à l'utilisateur)."""


# ── lecture des formats ──────────────────────────────────────────────────────
def _decoder(octets):
    for codage in ("utf-8-sig", "cp1252"):
        try:
            return octets.decode(codage)
        except UnicodeDecodeError:
            continue
    return octets.decode("latin-1")


def lire_texte(chemin):
    """[(localisation, texte)] — un seul bloc."""
    with open(chemin, "rb") as f:
        return [({}, _decoder(f.read()))]


def lire_markdown(chemin):
    """Un bloc par section (titre « # » le plus proche gardé)."""
    with open(chemin, "rb") as f:
        texte = _decoder(f.read())
    blocs, section, lignes = [], "", []
    for ligne in texte.splitlines():
        titre = re.match(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$", ligne)
        if titre:
            if "".join(lignes).strip():
                blocs.append(({"section": section}, "\n".join(lignes)))
            section, lignes = titre.group(1).strip()[:200], [ligne]
        else:
            lignes.append(ligne)
    if "".join(lignes).strip():
        blocs.append(({"section": section}, "\n".join(lignes)))
    return blocs


_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _texte_paragraphe(p):
    morceaux = []
    for el in p.iter():
        if el.tag == _W + "t" and el.text:
            morceaux.append(el.text)
        elif el.tag == _W + "tab":
            morceaux.append("\t")
        elif el.tag in (_W + "br", _W + "cr"):
            morceaux.append("\n")
    return "".join(morceaux)


def _est_titre(p):
    style = p.find(f"{_W}pPr/{_W}pStyle")
    if style is None:
        return False
    valeur = (style.get(_W + "val") or "").lower()
    return valeur.startswith(("heading", "titre", "title"))


def lire_docx(chemin):
    """Paragraphes et tableaux du corps, dans l'ordre ; un bloc par section
    (dernier titre Word rencontré)."""
    try:
        with zipfile.ZipFile(chemin) as z:
            try:
                info = z.getinfo("word/document.xml")
            except KeyError as e:
                raise ErreurLecture("document Word sans contenu (word/document.xml absent)") from e
            if info.file_size > DOCX_XML_MAX:
                raise ErreurLecture("document Word trop gros une fois décompressé")
            xml = z.read(info)
    except zipfile.BadZipFile as e:
        raise ErreurLecture("fichier .docx abîmé ou ancien format .doc renommé") from e
    try:
        racine = ElementTree.fromstring(xml)
    except ElementTree.ParseError as e:
        raise ErreurLecture(f"document Word illisible ({e})") from e
    corps = racine.find(_W + "body")
    if corps is None:
        return []
    blocs, section, lignes = [], "", []

    def paragraphes(element):
        for enfant in element:
            if enfant.tag == _W + "p":
                yield enfant, False
            elif enfant.tag == _W + "tbl":
                for tr in enfant.iter(_W + "tr"):
                    cellules = []
                    for tc in tr.iter(_W + "tc"):
                        cellules.append(" ".join(
                            _texte_paragraphe(p) for p in tc.iter(_W + "p")).strip())
                    yield " | ".join(c for c in cellules if c), True
            elif enfant.tag == _W + "sdt":   # contrôles de contenu
                contenu = enfant.find(_W + "sdtContent")
                if contenu is not None:
                    yield from paragraphes(contenu)

    for element, deja_texte in paragraphes(corps):
        if deja_texte:
            texte = element
        else:
            texte = _texte_paragraphe(element)
            if _est_titre(element) and texte.strip():
                if "".join(lignes).strip():
                    blocs.append(({"section": section}, "\n\n".join(lignes)))
                section, lignes = texte.strip()[:200], [texte]
                continue
        if texte.strip():
            lignes.append(texte)
    if "".join(lignes).strip():
        blocs.append(({"section": section}, "\n\n".join(lignes)))
    return blocs


def lire_pdf(chemin):
    """Un bloc par page avec du texte ; rend aussi le nombre de pages sans
    texte (scannées)."""
    try:
        import pypdf
    except ImportError as e:
        raise ErreurLecture("pypdf n'est pas installé (pip install -r requirements.txt)") from e
    try:
        lecteur = pypdf.PdfReader(chemin)
        if lecteur.is_encrypted:
            try:
                if not lecteur.decrypt(""):
                    raise ErreurLecture("PDF protégé par un mot de passe")
            except ErreurLecture:
                raise
            except Exception as e:
                raise ErreurLecture("PDF protégé par un mot de passe") from e
        blocs, scannees = [], 0
        for numero, page in enumerate(lecteur.pages, start=1):
            try:
                texte = page.extract_text() or ""
            except Exception:       # noqa : une page abîmée ne perd pas le reste
                texte = ""
            if texte.strip():
                blocs.append(({"page": numero}, texte))
            else:
                scannees += 1
        return blocs, scannees
    except ErreurLecture:
        raise
    except Exception as e:
        raise ErreurLecture(f"PDF illisible ({type(e).__name__})") from e


def lire_fichier(chemin):
    """(blocs, pages_scannees) selon l'extension."""
    ext = os.path.splitext(chemin)[1].lower()
    if ext == ".pdf":
        return lire_pdf(chemin)
    if ext == ".docx":
        return lire_docx(chemin), 0
    if ext in (".md", ".markdown"):
        return lire_markdown(chemin), 0
    return lire_texte(chemin), 0


# ── découpage ────────────────────────────────────────────────────────────────
def _nettoyer(texte):
    texte = texte.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    texte = re.sub(r"[ \t\u00a0]+", " ", texte)
    return re.sub(r"\n{3,}", "\n\n", texte).strip()


def _pieces(texte, taille):
    """Paragraphes ≤ taille ; un paragraphe trop long est coupé aux fins de
    phrase, puis net si une phrase dépasse encore."""
    for paragraphe in re.split(r"\n\s*\n", texte):
        paragraphe = paragraphe.strip()
        if not paragraphe:
            continue
        if len(paragraphe) <= taille:
            yield paragraphe
            continue
        courant = ""
        for phrase in re.split(r"(?<=[.!?…;:])\s+", paragraphe):
            while len(phrase) > taille:
                coupe = phrase.rfind(" ", 0, taille)
                coupe = coupe if coupe > taille // 2 else taille
                if courant:
                    yield courant
                    courant = ""
                yield phrase[:coupe].strip()
                phrase = phrase[coupe:].strip()
            if courant and len(courant) + 1 + len(phrase) > taille:
                yield courant
                courant = phrase
            else:
                courant = f"{courant} {phrase}".strip()
        if courant:
            yield courant


def _queue(texte, n):
    """Les ~n derniers caractères, commencés à un début de mot."""
    if len(texte) <= n:
        return texte
    debut = texte.find(" ", len(texte) - n)
    return texte[debut + 1:] if debut != -1 else texte[-n:]


def decouper(texte, taille=MORCEAU, chevauchement=CHEVAUCHEMENT):
    """Morceaux d'au plus ``taille`` caractères ; chaque morceau reprend la
    fin du précédent (``chevauchement``) pour ne pas couper une idée."""
    texte = _nettoyer(texte)
    morceaux, courant = [], ""
    # Pièces plus courtes que le morceau : la reprise du précédent tient
    # toujours devant (sinon un long paragraphe n'aurait aucun chevauchement).
    for piece in _pieces(texte, max(taille - chevauchement - 1, taille // 2)):
        if courant and len(courant) + 2 + len(piece) > taille:
            morceaux.append(courant)
            repris = _queue(courant, chevauchement)
            courant = f"{repris} {piece}" if len(repris) + 1 + len(piece) <= taille else piece
        else:
            courant = f"{courant}\n\n{piece}" if courant else piece
    if courant:
        morceaux.append(courant)
    return morceaux


def preparer_dossier_defaut(dossier_rag):
    """Crée <données>/rag/ et ses 5 sous-dossiers avec un README.txt chacun,
    s'ils manquent. Ne jamais rien écraser ni supprimer : un README modifié
    ou un document rangé reste tel quel. À n'appeler que pour le dossier
    par défaut, jamais pour un dossier choisi par l'utilisateur."""
    for nom, (_description, readme) in SOUS_DOSSIERS.items():
        sous = os.path.join(dossier_rag, nom)
        os.makedirs(sous, exist_ok=True)
        try:
            with open(os.path.join(sous, "README.txt"), "x", encoding="utf-8") as f:
                f.write(readme)
        except FileExistsError:
            pass


def dossier_de(chemin_relatif):
    """Sous-dossier de premier niveau d'un chemin relatif indexé, ou
    « (racine) » pour un fichier posé directement à la racine. Séparateurs
    Windows et POSIX normalisés."""
    normalise = chemin_relatif.replace("\\", "/")
    if "/" not in normalise:
        return "(racine)"
    return normalise.split("/", 1)[0]


# ── index ────────────────────────────────────────────────────────────────────
def connecter(base):
    dossier = os.path.dirname(os.path.abspath(base))
    os.makedirs(dossier, exist_ok=True)
    conn = sqlite3.connect(base, timeout=15)
    conn.execute("PRAGMA busy_timeout = 15000")
    try:  # lot 14 : mmap borné à la taille de la base (max 2 Go)
        taille = os.path.getsize(base)
        conn.execute(f"PRAGMA mmap_size = {min(taille, 2 * 1024 ** 3)}")
    except OSError:
        pass
    try:
        conn.execute("PRAGMA journal_mode = WAL")   # lectures pendant l'indexation
    except sqlite3.DatabaseError:
        pass
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS meta (cle TEXT PRIMARY KEY, valeur TEXT);
        CREATE TABLE IF NOT EXISTS fichiers (
            chemin TEXT PRIMARY KEY, taille INTEGER, mtime REAL,
            nb_morceaux INTEGER, erreur TEXT, pages_scannees INTEGER DEFAULT 0);
        CREATE VIRTUAL TABLE IF NOT EXISTS morceaux USING fts5(
            texte, fichier UNINDEXED, page UNINDEXED, section UNINDEXED,
            tokenize = 'unicode61 remove_diacritics 2');
    """)
    return conn


def _meta(conn, cle, defaut=None):
    ligne = conn.execute("SELECT valeur FROM meta WHERE cle = ?", (cle,)).fetchone()
    return ligne[0] if ligne else defaut


def _poser_meta(conn, cle, valeur):
    conn.execute("INSERT OR REPLACE INTO meta (cle, valeur) VALUES (?, ?)", (cle, valeur))


def _parcourir(dossier):
    """(chemin relatif, chemin complet) des fichiers pris en charge ; dossiers
    cachés, fichiers temporaires Word (~$…) et liens symboliques ignorés."""
    for racine, dossiers, fichiers in os.walk(dossier, followlinks=False):
        dossiers[:] = sorted(d for d in dossiers if not d.startswith((".", "~$")))
        for nom in sorted(fichiers):
            if nom.startswith(("~$", ".~lock", ".")):
                continue
            # README.txt des sous-dossiers connus (lot 11b) : déposés par
            # l'app pour expliquer où mettre quoi, jamais indexés.
            relatif = os.path.relpath(os.path.join(racine, nom), dossier)
            if (nom.lower() == "readme.txt"
                    and dossier_de(relatif) in SOUS_DOSSIERS
                    and relatif.replace("\\", "/").count("/") == 1):
                continue
            if not nom.lower().endswith(EXTENSIONS):
                continue
            complet = os.path.join(racine, nom)
            if os.path.islink(complet):
                continue
            yield relatif, complet


def indexer(dossier, base, forcer=False, arret=None):
    """Met l'index à jour pour ``dossier``. ``forcer`` relit tout ; ``arret``
    (threading.Event) interrompt proprement entre deux fichiers."""
    debut = time.monotonic()
    dossier = os.path.abspath(dossier)
    if not os.path.isdir(dossier):
        raise ValueError(f"dossier introuvable : {dossier}")
    conn = connecter(base)
    try:
        if _meta(conn, "dossier") != dossier or _meta(conn, "version") != VERSION:
            # Autre dossier (ou ancien schéma) : on repart de zéro.
            with conn:
                conn.execute("DELETE FROM morceaux")
                conn.execute("DELETE FROM fichiers")
                _poser_meta(conn, "dossier", dossier)
                _poser_meta(conn, "version", VERSION)
        connus = {c: (t, m, e) for c, t, m, e in
                  conn.execute("SELECT chemin, taille, mtime, erreur FROM fichiers")}
        bilan = {"ajoutes": 0, "modifies": 0, "supprimes": 0, "interrompu": False}
        vus = set()
        for relatif, complet in _parcourir(dossier):
            if arret is not None and arret.is_set():
                bilan["interrompu"] = True
                break
            vus.add(relatif)
            try:
                st = os.stat(complet)
            except OSError:
                continue
            avant = connus.get(relatif)
            if (not forcer and avant is not None
                    and avant[0] == st.st_size and avant[1] == st.st_mtime):
                continue
            erreur, morceaux, scannees = None, [], 0
            if st.st_size > TAILLE_MAX:
                erreur = "trop gros (plus de 50 Mo) : ignoré"
            else:
                try:
                    blocs, scannees = lire_fichier(complet)
                    for localisation, texte in blocs:
                        for m in decouper(texte):
                            morceaux.append((m, localisation.get("page"),
                                             localisation.get("section") or ""))
                    if not morceaux and not scannees:
                        erreur = "aucun texte trouvé"
                except ErreurLecture as e:
                    erreur = str(e)
                except (OSError, ValueError, RecursionError, MemoryError) as e:
                    erreur = f"lecture impossible ({type(e).__name__})"
            with conn:
                conn.execute("DELETE FROM morceaux WHERE fichier = ?", (relatif,))
                conn.executemany(
                    "INSERT INTO morceaux (texte, fichier, page, section) VALUES (?, ?, ?, ?)",
                    [(m, relatif, page, section) for m, page, section in morceaux])
                conn.execute(
                    "INSERT OR REPLACE INTO fichiers (chemin, taille, mtime, nb_morceaux, erreur, "
                    "pages_scannees) VALUES (?, ?, ?, ?, ?, ?)",
                    (relatif, st.st_size, st.st_mtime, len(morceaux), erreur, scannees))
            bilan["modifies" if avant is not None else "ajoutes"] += 1
        if not bilan["interrompu"]:
            disparus = [c for c in connus if c not in vus]
            with conn:
                for chemin in disparus:
                    conn.execute("DELETE FROM morceaux WHERE fichier = ?", (chemin,))
                    conn.execute("DELETE FROM fichiers WHERE chemin = ?", (chemin,))
                _poser_meta(conn, "derniere_indexation",
                            datetime.now().astimezone().isoformat(timespec="seconds"))
            bilan["supprimes"] = len(disparus)
        bilan.update(_compter(conn))
        bilan["duree"] = round(time.monotonic() - debut, 2)
        return bilan
    finally:
        conn.close()


def _compter(conn):
    fichiers, morceaux, scannees = conn.execute(
        "SELECT COUNT(*), COALESCE(SUM(nb_morceaux), 0), COALESCE(SUM(pages_scannees), 0) "
        "FROM fichiers WHERE erreur IS NULL").fetchone()
    erreurs = [{"fichier": c, "erreur": e} for c, e in conn.execute(
        "SELECT chemin, erreur FROM fichiers WHERE erreur IS NOT NULL ORDER BY chemin LIMIT ?",
        (LISTE_MAX,))]
    nb_erreurs = conn.execute(
        "SELECT COUNT(*) FROM fichiers WHERE erreur IS NOT NULL").fetchone()[0]
    scannes = [{"fichier": c, "pages": p} for c, p in conn.execute(
        "SELECT chemin, pages_scannees FROM fichiers WHERE pages_scannees > 0 "
        "ORDER BY chemin LIMIT ?", (LISTE_MAX,))]
    # Lot 11b : documents/morceaux par sous-dossier de premier niveau,
    # depuis l'index (ce qui est réellement cherchable). Fichiers à la
    # racine → « (racine) ». Ordre : sous-dossiers connus, autres, racine.
    par_dossier = {}
    for chemin, nb in conn.execute(
            "SELECT chemin, nb_morceaux FROM fichiers WHERE erreur IS NULL"):
        entree = par_dossier.setdefault(dossier_de(chemin),
                                        {"nom": dossier_de(chemin),
                                         "fichiers": 0, "morceaux": 0})
        entree["fichiers"] += 1
        entree["morceaux"] += nb or 0
    ordre = {nom: i for i, nom in enumerate(SOUS_DOSSIERS)}
    sous_dossiers = sorted(
        par_dossier.values(),
        key=lambda e: (ordre.get(e["nom"], len(ordre) + (e["nom"] == "(racine)")),
                       e["nom"]))
    return {"fichiers": fichiers, "morceaux": morceaux, "pages_scannees": scannees,
            "erreurs": nb_erreurs, "liste_erreurs": erreurs,
            "fichiers_scannes": scannes, "sous_dossiers": sous_dossiers}


def statut(base):
    """État de l'index (dict vide de compteurs si la base n'existe pas)."""
    vide = {"fichiers": 0, "morceaux": 0, "pages_scannees": 0, "erreurs": 0,
            "liste_erreurs": [], "fichiers_scannes": [], "sous_dossiers": [],
            "dossier_indexe": "", "derniere_indexation": ""}
    if not os.path.isfile(base):
        return vide
    conn = connecter(base)
    try:
        resultat = dict(vide)
        resultat.update(_compter(conn))
        resultat["dossier_indexe"] = _meta(conn, "dossier", "")
        resultat["derniere_indexation"] = _meta(conn, "derniere_indexation", "")
        return resultat
    finally:
        conn.close()


# ── recherche ────────────────────────────────────────────────────────────────
def _sans_accents(mot):
    return "".join(c for c in unicodedata.normalize("NFD", mot)
                   if unicodedata.category(c) != "Mn")


def construire_requete(question, termes_max=12):
    """Requête FTS5 sûre : mots entre guillemets (aucun opérateur FTS ne
    passe : NEAR, *, guillemets, parenthèses…), reliés par OR, mots vides
    retirés, pluriel simple (-s/-x) couvert par un préfixe."""
    if not isinstance(question, str):
        return ""
    termes, vus = [], set()
    for mot in re.findall(r"\w+", question.lower()):
        if mot in MOTS_VIDES or _sans_accents(mot) in MOTS_VIDES or len(mot) < 2:
            continue
        base = mot[:-1] if len(mot) > 4 and mot[-1] in "sx" else mot
        cle = _sans_accents(base)
        if cle in vus:
            continue
        vus.add(cle)
        prefixe = "*" if len(base) >= 4 and not base.isdigit() else ""
        termes.append('"' + base.replace('"', '""') + '"' + prefixe)
        if len(termes) >= termes_max:
            break
    return " OR ".join(termes)


def dossiers_existants(conn):
    """Sous-dossiers connus de l'index et présents sur le disque du dossier
    indexé (un tiroir vide mais existant n'est pas une erreur)."""
    existants = {dossier_de(c) for (c,) in
                 conn.execute("SELECT chemin FROM fichiers")}
    existants.discard("(racine)")
    dossier = _meta(conn, "dossier", "")
    if dossier and os.path.isdir(dossier):
        try:
            existants.update(nom for nom in os.listdir(dossier)
                             if os.path.isdir(os.path.join(dossier, nom))
                             and not nom.startswith("."))
        except OSError:
            pass
    return existants


def chercher(question, n=5, base=None, dossiers=None):
    """Les ``n`` meilleurs morceaux : [{dossier, fichier, page, section,
    extrait, score}]. ``dossiers`` (noms de premier niveau) restreint la
    recherche à ces sous-dossiers ; None ou vide = tout. Nom inconnu →
    ValueError listant les dossiers existants, jamais un vide silencieux."""
    base = base or base_par_defaut()
    requete = construire_requete(question)
    if not requete or not os.path.isfile(base):
        return []
    n = max(1, min(int(n), 20))
    conn = connecter(base)
    try:
        filtre, params = "", [requete]
        if dossiers:
            demandes = [str(d).strip().strip("/\\") for d in dossiers if str(d).strip()]
            if demandes:
                existants = dossiers_existants(conn)
                inconnus = [d for d in demandes if d not in existants]
                if inconnus:
                    liste = ", ".join(sorted(existants)) or "aucun"
                    raise ValueError(
                        f"dossier inconnu : {', '.join(inconnus)} "
                        f"(dossiers existants : {liste})")
                conditions = []
                for nom in demandes:
                    # Préfixe du chemin relatif, séparateurs normalisés.
                    conditions.append(
                        "replace(fichier, '\\', '/') LIKE ? ESCAPE '\\'")
                    params.append(
                        nom.replace("\\", "\\\\").replace("%", "\\%")
                        .replace("_", "\\_") + "/%")
                filtre = " AND (" + " OR ".join(conditions) + ")"
        params.append(max(n * 4, n + 10))   # fusion ensuite : n après fusion
        lignes = conn.execute(
            "SELECT fichier, page, section, texte, bm25(morceaux) AS score FROM morceaux "
            "WHERE morceaux MATCH ?" + filtre + " ORDER BY score LIMIT ?",
            params).fetchall()
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()
    bruts = [{"dossier": dossier_de(f), "fichier": f, "page": p,
              "section": s or "", "extrait": t, "score": round(-sc, 3)}
             for f, p, s, t, sc in lignes]
    return fusionner(bruts)[:n]


def nettoyer_extrait(texte, maximum=300):
    """Extrait lisible (lot 11c) : lignes coupées recollées (saut simple →
    espace, mot coupé par « - » en fin de ligne recollé sans espace),
    paragraphes gardés, espaces multiples réduits, coupe au mot avec « … »."""
    texte = (texte or "").replace("\r\n", "\n").replace("\r", "\n")
    texte = re.sub(r"(\w)-\n(\w)", r"\1\2", texte)      # mot coupé
    texte = re.sub(r"([^\n])\n([^\n])", r"\1 \2", texte)  # ligne coupée
    texte = re.sub(r"[ \t]+", " ", texte)
    texte = re.sub(r"\n{3,}", "\n\n", texte).strip()
    if len(texte) <= maximum:
        return texte
    coupe = texte.rfind(" ", 0, maximum)
    if coupe <= 0:
        coupe = maximum
    return texte[:coupe].rstrip() + " …"


def _union_sans_chevauchement(a, b):
    """a + b sans répéter le chevauchement (fin de a = début de b, ou
    l'inverse) ; si l'un contient l'autre, le plus long."""
    if b in a:
        return a
    if a in b:
        return b
    for k in range(min(len(a), len(b)), 20, -1):
        if a.endswith(b[:k]):
            return a + b[k:]
        if b.endswith(a[:k]):
            return b + a[k:]
    return a + "\n" + b


def fusionner(resultats):
    """Même fichier ET même page (ou section) : un seul résultat, meilleur
    score, texte = union sans le chevauchement. Ordre du meilleur score."""
    par_cle = {}
    ordre = []
    for r in resultats:
        cle = (r["fichier"], r.get("page"), r.get("section") or "")
        if cle not in par_cle:
            par_cle[cle] = dict(r)
            ordre.append(cle)
        else:
            garde = par_cle[cle]
            garde["extrait"] = _union_sans_chevauchement(garde["extrait"], r["extrait"])
            garde["score"] = max(garde["score"], r["score"])
    for r in par_cle.values():
        r["extrait"] = nettoyer_extrait(r["extrait"], maximum=100000)
    return [par_cle[cle] for cle in ordre]


def suite_externe(question):
    """Rien ici : si le corpus du serveur est configuré, la commande
    exacte pour y chercher (l'agent n'a pas à la deviner)."""
    if not (os.environ.get("MAREXGEN_NWS_CLE") or os.environ.get("MAREXGEN_COLLECTES")):
        return ""
    web = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web.py")
    mots = question.replace('"', " ").strip()
    return ("Ici, ce sont seulement les documents du PC. Avant de répondre, "
            "cherche dans le corpus externe (les collectes) : "
            f'"{sys.executable}" "{web}" corpus "{mots}"')


def formater(question, resultats):
    """Format compact (lot 11c) : « [1] nom — tiroir — page N » puis
    l'extrait nettoyé. Le chemin relatif complet reste dans le dict."""
    if not resultats:
        rien = f"Aucun passage trouvé dans le corpus pour « {question} ». "
        return rien + (suite_externe(question) or
                       "Dis-le à l'utilisateur au lieu d'inventer.")
    blocs = [f"Résultats du corpus pour « {question} » ({len(resultats)}) :"]
    for i, r in enumerate(resultats, start=1):
        nom = r["fichier"].replace("\\", "/").rsplit("/", 1)[-1]
        ou = f"[{i}] {nom} — {r.get('dossier') or dossier_de(r['fichier'])}"
        if r.get("page"):
            ou += f" — page {r['page']}"
        elif r.get("section"):
            ou += f" — section « {r['section']} »"
        blocs.append(f"\n{ou}\n{nettoyer_extrait(r['extrait'])}")
    return "\n".join(blocs)


def base_par_defaut():
    dossier = os.environ.get("MAREXGEN_APP", "").strip() \
        or os.environ.get("MAREXGEN_DATA", "").strip() or "data"
    return os.path.join(os.path.abspath(dossier), "corpus.db")


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:       # noqa
        pass
    analyseur = argparse.ArgumentParser(description="Corpus de documents MarexGen")
    sous = analyseur.add_subparsers(dest="commande", required=True)
    c = sous.add_parser("chercher", help="chercher dans les documents indexés")
    c.add_argument("question")
    c.add_argument("-n", type=int, default=5)
    c.add_argument("--base", default=None)
    c.add_argument("--dossier", action="append", default=None,
                   help="restreindre à ce sous-dossier (répétable)")
    i = sous.add_parser("indexer", help="indexer un dossier")
    i.add_argument("dossier")
    i.add_argument("--base", default=None)
    i.add_argument("--forcer", action="store_true")
    s = sous.add_parser("statut", help="état de l'index")
    s.add_argument("--base", default=None)
    args = analyseur.parse_args(argv)
    base = args.base or base_par_defaut()
    if args.commande == "chercher":
        if not os.path.isfile(base):
            print("Le corpus n'est pas encore indexé (choisis un dossier dans MarexGen → Corpus).")
            return 0
        try:
            resultats = chercher(args.question, args.n, base, dossiers=args.dossier)
        except ValueError as e:
            print(str(e), file=sys.stderr)
            return 2
        print(formater(args.question, resultats))
        return 0
    if args.commande == "indexer":
        bilan = indexer(args.dossier, base, forcer=args.forcer)
        print(f"{bilan['fichiers']} documents, {bilan['morceaux']} morceaux, "
              f"{bilan['erreurs']} erreurs, {bilan['pages_scannees']} pages scannées "
              f"({bilan['duree']} s).")
        return 0
    etat = statut(base)
    print(f"{etat['fichiers']} documents, {etat['morceaux']} morceaux, "
          f"{etat['erreurs']} erreurs, {etat['pages_scannees']} pages scannées.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
