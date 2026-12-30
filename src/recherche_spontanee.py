"""Recherche spontanée (lot 19-5, partie D) : module pur et injectable.

SAM peut, de lui-même, chercher une nouveauté utile sur un sujet récent
(prix, produit, panne, techno, projet) et déposer une petite carte.
Aucun appel modèle : le texte de la carte est extractif (extraits des
sources, 3 lignes au plus). Lecture seule : la recherche passe par
web.py (moteurs configurés, environnement existant), jamais par un
navigateur connecté, jamais de clic, d'envoi ni d'écriture hors l'état
ci-dessous. page.py n'est pas utilisé : les extraits suffisent, et ne
pas ouvrir de page est la lecture la plus sûre.

Protections (toutes dans ce module, pas seulement dans l'appelant) :
- réglage activé, licence valable et clé de recherche présente exigés ;
- jamais pendant un travail en cours (paramètre ``en_travail``) ;
- 2 recherches par jour au plus, 1 heure au moins entre deux ;
- sujets privés écartés (santé, argent personnel, vie privée, client,
  téléphone, adresse, contrat, e-mail, numéro…) ; au moindre doute,
  le sujet est écarté et il ne se passe rien (silence) ;
- un sujet refusé par l'utilisateur ne revient jamais ;
- un sujet déjà recherché ne revient pas (fenêtre de 90 jours) ;
- état abîmé : silence, rien n'est écrasé (les limites et les refus
  ne sont jamais contournés par un fichier illisible).

État : ``<dossier>/recherche-spontanee.json``, écrit atomiquement
(fichier temporaire dans le même dossier + os.replace) :
    {"recherches": [{"date": iso, "sujet_cle": str}, ...],
     "refuses": [sujet_cle, ...],
     "cartes": [{"id", "sujet", "texte", "sources"}, ...]}
``sources`` : [{"titre", "url", "domaine"}, ...], 3 au plus.

API pour l'intégration (partie B, pont) :

    carte = verifier(dossier, messages, actif, licence_valable,
                     cle_recherche, en_travail, maintenant,
                     chercher_fn=None)
        dossier        : dossier de données (str ou Path) où vit l'état.
        messages       : messages récents, liste de str ou de dicts
                         {"role": "user", "content": ...} (aussi
                         "texte"/"contenu") ; seuls les messages de
                         l'utilisateur comptent, du plus récent au
                         plus ancien (12 derniers examinés).
        actif          : réglage « recherche spontanée » (défaut activé
                         côté réglages ; ici, False = silence).
        licence_valable: bool, déjà vérifié par l'appelant.
        cle_recherche  : présence d'une clé de recherche (bool ou la
                         clé elle-même ; vide/None = silence). La clé
                         n'est ni lue ni stockée ici : web.py lit
                         l'environnement existant.
        en_travail     : True si un travail est en cours = silence.
        maintenant     : datetime, timestamp, date ISO ou None (= now).
        chercher_fn    : injection pour les tests, fonction(sujet) ->
                         liste de sources dicts {titre/title, url,
                         extrait/snippet/text/content, domaine}, ou
                         tuple de web._chercher_une, ou {"sources": [...]}.
                         Défaut : web._chercher_une si importable,
                         sinon subprocess « web.py chercher -n 3 --frais »
                         (timeout borné, sortie parsée).
        Retourne la carte créée {"id", "sujet", "texte", "sources"}
        ou None (silence : rien à dire, ne rien afficher). Une
        tentative qui ne donne rien compte quand même dans les
        limites, pour ne pas réessayer en boucle.

    refuser(dossier, id_carte) -> bool
        Retire la carte et inscrit son sujet dans les refus définitifs.
        False si l'id est inconnu ou l'état abîmé.

    cartes_en_attente(dossier) -> list[carte]
        Cartes déposées pas encore refusées (copies).

    choisir_sujet(messages) -> str | None
        Sujet nettoyé (mots utiles seulement, jamais le message brut)
        du message récent le plus pertinent, ou None.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
from datetime import date, datetime, timedelta

NOM_ETAT = "recherche-spontanee.json"
MAX_PAR_JOUR = 2
DELAI_MIN = timedelta(hours=1)
MAX_SOURCES = 3
MAX_LIGNES = 3
FENETRE_SUJETS = timedelta(days=90)
TIMEOUT_SUBPROCESS = 45  # web.py a son propre budget de 40 s
BUDGET_WEB = 35.0

_VERROU = threading.Lock()

# Déclencheurs : sujets où une nouveauté aide vraiment (préfixes, comparés
# sans accents ni majuscules). Sans déclencheur, pas de recherche.
DECLENCHEURS = (
    # prix
    "prix", "tarif", "cout", "promo", "solde", "disponib", "stock",
    "moins cher",
    # produit
    "modele", "reference", "fiche technique", "caracteristique",
    "compatib", "firmware", "mise a jour", "version", "driver",
    "pilote", "nouveau", "nouvelle version", "sortie", "lancement",
    # panne
    "panne", "erreur", "bug", "ne demarre", "ne s allume",
    "ne fonctionne", "dysfonctionn", "plantage", "depannage",
    "repar", "surchauffe", "ecran noir", "ecran bleu",
    # techno
    "technologie", "norme", "protocole", "wifi", "ethernet",
    "processeur", "carte graphique", "serveur", "onduleur",
    "imprimante", "switch", "routeur", "reseau", "logiciel",
    "intelligence artificielle", "windows", "linux",
    # projet
    "projet", "chantier", "installation", "migration",
    "deploiement", "renovation", "mise en place", "amenagement",
)

# Privé : un seul de ces mots suffit à écarter le sujet (doute = écarté).
PRIVE = (
    # santé
    "sante", "maladie", "medecin", "hopital", "clinique", "ordonnance",
    "symptome", "douleur", "grossesse", "handicap", "diagnostic",
    # argent personnel
    "salaire", "banque", "bancaire", "iban", "rib", "credit",
    "dette", "impot", "revenu", "finances", "mon argent",
    # vie privée / identité
    "famille", "enfant", "epouse", "mari", "femme", "anniversaire",
    "personnel", "prive", "confidentiel", "mot de passe",
    "identifiant", "secret", "token", "cle api", "rendez vous",
    "agenda",
    # client / administratif
    "client", "cliente", "contrat", "facture", "devis", "commande",
    # coordonnées
    "telephone", "adresse", "domicile", "email", "courriel",
    "numero", "monsieur", "madame",
)

MOTS_VIDES = {
    "je", "tu", "il", "elle", "nous", "vous", "ils", "elles", "me",
    "te", "se", "mon", "ma", "mes", "ton", "ta", "tes", "son", "sa",
    "ses", "le", "la", "les", "un", "une", "des", "du", "de", "d",
    "au", "aux", "et", "ou", "a", "en", "dans", "sur", "pour", "par",
    "avec", "sans", "chez", "vers", "entre", "comme", "mais", "donc",
    "car", "que", "qui", "quoi", "dont", "quand", "comment",
    "pourquoi", "combien", "quel", "quelle", "quels", "quelles",
    "est", "sont", "etre", "suis", "es", "sommes", "etes", "ai",
    "as", "avons", "avez", "ont", "avoir", "fait", "faire", "peux",
    "peut", "pouvez", "veux", "veut", "voudrais", "cherche",
    "recherche", "trouve", "dis", "moi", "merci", "bonjour",
    "salut", "sam", "stp", "svp", "please", "the", "of", "and",
    "for", "with", "what", "is", "how", "much", "y", "il y a",
    "c", "l", "s", "n", "j", "t", "m", "ce", "cet", "cette", "ces",
    "ca", "cela", "aussi", "alors", "donc", "tres", "plus", "pas",
    "ne", "non", "oui", "si", "tout", "tous", "toute", "toutes",
}


def _simple(texte):
    """Minuscules sans accents, apostrophes/tirets en espaces."""
    texte = unicodedata.normalize("NFKD", str(texte or ""))
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", texte.lower()).strip()


def _contient(texte_simple, motifs):
    mots = texte_simple.split()
    for motif in motifs:
        if " " in motif:
            if motif in texte_simple:
                return True
        elif any(m.startswith(motif) for m in mots):
            return True
    return False


def _prive(texte):
    """Coordonnées ou sujet privé dans le message brut : écarté."""
    if re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", texte):
        return True
    if re.search(r"https?://|www\.", texte, re.I):
        return True
    # Téléphone / numéro long : 8 chiffres ou plus, séparateurs compris.
    for groupe in re.findall(r"\+?\d[\d .\-]{6,}\d", texte):
        if sum(c.isdigit() for c in groupe) >= 8:
            return True
    # Numéro seul de 6 chiffres ou plus (compte, série, dossier…).
    if re.search(r"\b\d{6,}\b", texte):
        return True
    # « chez Untel », « M. Untel », « société Untel » : un nom, pas un sujet.
    if re.search(r"\bchez\s+\w|\b(?:M|Mr|Mme|Dr)\.?\s+[A-ZÀ-Ý]|"
                 r"\b(?:soci[ée]t[ée]|entreprise|[ée]tablissements?)\s+[A-ZÀ-Ý]", texte):
        return True
    return _contient(_simple(texte), PRIVE)


def _mots_utiles(texte):
    """Mots du sujet, casse d'origine gardée (modèles), 10 au plus."""
    mots = []
    for mot in re.findall(r"[^\W_]+(?:[-.][^\W_]+)*", texte, re.UNICODE):
        simple = _simple(mot)
        if not simple or simple in MOTS_VIDES:
            continue
        if len(simple) < 2 and not any(c.isdigit() for c in simple):
            continue
        if simple not in [_simple(m) for m in mots]:
            mots.append(mot)
        if len(mots) >= 10:
            break
    return mots


def _sujet_cle(sujet):
    return _simple(sujet)


def _textes_utilisateur(messages):
    """Textes des messages de l'utilisateur, du plus récent au plus ancien."""
    textes = []
    for message in list(messages or [])[-12:]:
        if isinstance(message, str):
            textes.append(message)
        elif isinstance(message, dict):
            role = _simple(message.get("role") or "")
            if role and role not in ("user", "utilisateur", "human"):
                continue
            for cle in ("content", "texte", "contenu", "text"):
                if isinstance(message.get(cle), str):
                    textes.append(message[cle])
                    break
    return list(reversed(textes))


def _sujet_depuis(texte):
    """Sujet nettoyé d'un message, ou None (privé, sans déclencheur…)."""
    if not texte or len(texte) > 2000 or _prive(texte):
        return None
    if not _contient(_simple(texte), DECLENCHEURS):
        return None
    mots = _mots_utiles(texte)
    if len(mots) < 3:
        return None
    return " ".join(mots)


def choisir_sujet(messages):
    """Sujet du message récent le plus pertinent, ou None.

    Le sujet est reconstruit en mots utiles : le message brut, avec
    tout ce qu'il peut contenir de personnel, ne part jamais en
    recherche.
    """
    for texte in _textes_utilisateur(messages):
        sujet = _sujet_depuis(texte)
        if sujet:
            return sujet
    return None


# ── état ────────────────────────────────────────────────────────────────────

def _chemin(dossier):
    return os.path.join(str(dossier), NOM_ETAT)


def _lire_etat(dossier):
    """État validé, {} si absent, None si abîmé (silence, pas d'écrasement)."""
    try:
        with open(_chemin(dossier), encoding="utf-8") as f:
            etat = json.load(f)
    except FileNotFoundError:
        return {"recherches": [], "refuses": [], "cartes": []}
    except (OSError, ValueError):
        return None
    if not isinstance(etat, dict):
        return None
    for cle in ("recherches", "refuses", "cartes"):
        if not isinstance(etat.get(cle), list):
            return None
    etat["recherches"] = [
        r for r in etat["recherches"]
        if isinstance(r, dict) and isinstance(r.get("date"), str)
        and isinstance(r.get("sujet_cle"), str)]
    etat["refuses"] = [r for r in etat["refuses"] if isinstance(r, str)]
    etat["cartes"] = [
        c for c in etat["cartes"]
        if isinstance(c, dict) and isinstance(c.get("id"), str)
        and isinstance(c.get("sujet"), str)]
    return etat


def _ecrire_etat(dossier, etat):
    """Écriture atomique : temporaire dans le même dossier + os.replace."""
    dossier = str(dossier)
    os.makedirs(dossier, exist_ok=True)
    fd, temporaire = tempfile.mkstemp(
        dir=dossier, prefix=".recherche-spontanee-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(etat, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporaire, _chemin(dossier))
    except BaseException:
        try:
            os.unlink(temporaire)
        except OSError:
            pass
        raise


def _maintenant(valeur):
    if valeur is None:
        return datetime.now()
    if isinstance(valeur, datetime):
        return valeur.replace(tzinfo=None) if valeur.tzinfo else valeur
    if isinstance(valeur, date):
        return datetime(valeur.year, valeur.month, valeur.day)
    if isinstance(valeur, (int, float)):
        return datetime.fromtimestamp(valeur)
    if isinstance(valeur, str):
        try:
            lu = datetime.fromisoformat(valeur)
        except ValueError:
            return None
        return lu.replace(tzinfo=None) if lu.tzinfo else lu
    return None


def _date_lue(valeur):
    try:
        lu = datetime.fromisoformat(valeur)
    except (TypeError, ValueError):
        return None
    return lu.replace(tzinfo=None) if lu.tzinfo else lu


# ── recherche par défaut (lecture seule) ────────────────────────────────────

def _parser_sortie_web(sortie):
    """Sortie de « web.py chercher » (_afficher) -> sources dicts."""
    sources, courante = [], None
    for ligne in str(sortie or "").splitlines():
        entete = re.match(r"\[(\d+)\]\s+(.*)", ligne)
        if entete:
            titre = entete.group(2).strip()
            domaine = ""
            if " — " in titre:
                titre, domaine = titre.rsplit(" — ", 1)
            courante = {"titre": titre.strip(), "domaine": domaine.strip(),
                        "extrait": "", "url": ""}
            sources.append(courante)
        elif courante is not None and ligne.startswith("    "):
            contenu = ligne.strip()
            if re.match(r"https?://", contenu, re.I):
                courante["url"] = contenu
            elif contenu and not courante["extrait"]:
                courante["extrait"] = contenu
    return sources


def _chercher_defaut(sujet):
    """web._chercher_une si importable (env existant), sinon subprocess.

    Lecture seule dans les deux cas : moteurs de recherche configurés,
    aucun navigateur, aucun clic, aucun envoi.
    """
    dossier_src = os.path.dirname(os.path.abspath(__file__))
    if dossier_src not in sys.path:
        sys.path.insert(0, dossier_src)
    try:
        import web
    except ImportError:
        web = None
    if web is not None and callable(getattr(web, "_chercher_une", None)):
        sources, _synthese, _entete, erreur = web._chercher_une(
            "chercher", sujet, MAX_SOURCES, True,
            time.time() + BUDGET_WEB)
        return [] if erreur else (sources or [])
    chemin_web = os.path.join(dossier_src, "web.py")
    if not os.path.isfile(chemin_web):
        return []
    resultat = subprocess.run(
        [sys.executable, chemin_web, "chercher", sujet,
         "-n", str(MAX_SOURCES), "--frais"],
        capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=TIMEOUT_SUBPROCESS,
        env=dict(os.environ))
    if resultat.returncode != 0:
        return []
    return _parser_sortie_web(resultat.stdout)


def _normaliser_sources(brut):
    """Retour de chercher_fn -> sources propres, citables, 3 au plus."""
    if isinstance(brut, tuple):          # web._chercher_une
        brut = brut[0] if brut and not (len(brut) > 3 and brut[3]) else []
    if isinstance(brut, dict):
        brut = brut.get("sources") or []
    if isinstance(brut, str):
        brut = _parser_sortie_web(brut)
    sources, vues = [], set()
    for source in brut or []:
        if not isinstance(source, dict):
            continue
        url = str(source.get("url") or "").strip()
        if not re.match(r"https?://", url, re.I) or url in vues:
            continue
        vues.add(url)
        titre = re.sub(r"\s+", " ", str(
            source.get("titre") or source.get("title") or "")).strip()
        extrait = re.sub(r"<[^>]+>", " ", str(
            source.get("extrait") or source.get("snippet")
            or source.get("text") or source.get("content") or ""))
        extrait = re.sub(r"\s+", " ", extrait).strip()
        domaine = str(source.get("domaine") or "").strip()
        if not domaine:
            domaine = re.sub(r"^https?://(www\.)?", "", url).split("/")[0]
        sources.append({"titre": titre or domaine, "url": url,
                        "domaine": domaine, "_extrait": extrait})
        if len(sources) >= MAX_SOURCES:
            break
    return sources


def _texte_extractif(sources):
    """3 lignes au plus, phrases des extraits (aucun appel modèle)."""
    lignes, vues = [], set()
    for source in sources:
        texte = source.get("_extrait") or source["titre"]
        phrase = re.split(r"(?<=[.!?])\s+", texte)[0].strip()
        if len(phrase) > 200:
            phrase = phrase[:200].rsplit(" ", 1)[0] + "…"
        if phrase and _simple(phrase) not in vues:
            vues.add(_simple(phrase))
            lignes.append(phrase)
        if len(lignes) >= MAX_LIGNES:
            break
    return "\n".join(lignes)


# ── API ─────────────────────────────────────────────────────────────────────

def verifier(dossier, messages, actif, licence_valable, cle_recherche,
             en_travail, maintenant, chercher_fn=None, noms_prives=()):
    """Une recherche spontanée si tout l'autorise, sinon silence (None).
    noms_prives : clients connus, None s'ils sont illisibles (silence)."""
    if noms_prives is None:
        return None
    noms = [n for n in (_simple(n) for n in noms_prives) if len(n) > 2]
    if not actif or not licence_valable or not cle_recherche or en_travail:
        return None
    instant = _maintenant(maintenant)
    if instant is None:
        return None
    with _VERROU:
        etat = _lire_etat(dossier)
        if etat is None:
            return None
        dates = [d for d in (_date_lue(r["date"])
                             for r in etat["recherches"]) if d]
        if sum(1 for d in dates if d.date() == instant.date()) >= MAX_PAR_JOUR:
            return None
        if dates and instant - max(dates) < DELAI_MIN:
            return None
        exclus = set(etat["refuses"])
        exclus |= {r["sujet_cle"] for r in etat["recherches"]
                   if (_date_lue(r["date"]) or instant)
                   >= instant - FENETRE_SUJETS}
        sujet = None
        for texte in _textes_utilisateur(messages):
            brut_simple = f" {_simple(texte)} "
            if any(f" {n} " in brut_simple for n in noms):
                continue
            candidat = _sujet_depuis(texte)
            if candidat and _sujet_cle(candidat) not in exclus:
                sujet = candidat
                break
        if sujet is None:
            return None
        # La tentative compte dans les limites, même sans résultat :
        # pas de réessai en boucle sur un sujet qui ne donne rien.
        etat["recherches"] = [
            r for r in etat["recherches"]
            if (_date_lue(r["date"]) or instant) >= instant - FENETRE_SUJETS]
        etat["recherches"].append(
            {"date": instant.isoformat(timespec="seconds"),
             "sujet_cle": _sujet_cle(sujet)})
        try:
            brut = (chercher_fn or _chercher_defaut)(sujet)
        except Exception:
            brut = []
        sources = _normaliser_sources(brut)
        carte = None
        if sources:
            texte = _texte_extractif(sources)
            if texte:
                carte = {
                    "id": hashlib.sha1(
                        (_sujet_cle(sujet) + "|" + instant.isoformat())
                        .encode("utf-8")).hexdigest()[:12],
                    "sujet": sujet,
                    "texte": texte,
                    "sources": [{k: s[k] for k in ("titre", "url", "domaine")}
                                for s in sources],
                }
                etat["cartes"] = (etat["cartes"] + [carte])[-20:]
        try:
            _ecrire_etat(dossier, etat)
        except OSError:
            return None
        return dict(carte) if carte else None


def refuser(dossier, id_carte):
    """Retire la carte et refuse son sujet pour toujours. -> bool"""
    with _VERROU:
        etat = _lire_etat(dossier)
        if etat is None:
            return False
        cartes = [c for c in etat["cartes"] if c.get("id") != id_carte]
        if len(cartes) == len(etat["cartes"]):
            return False
        retiree = next(c for c in etat["cartes"] if c.get("id") == id_carte)
        cle = _sujet_cle(retiree["sujet"])
        if cle not in etat["refuses"]:
            etat["refuses"].append(cle)
        etat["cartes"] = cartes
        try:
            _ecrire_etat(dossier, etat)
        except OSError:
            return False
        return True


def cartes_en_attente(dossier):
    """Cartes déposées et pas encore refusées (copies, [] si état abîmé)."""
    etat = _lire_etat(dossier)
    if etat is None:
        return []
    return [dict(c) for c in etat["cartes"]]
