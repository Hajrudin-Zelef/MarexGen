"""Lot 18-4 A : agenda de MarexGen (rendez-vous et échéances).

Données : ``<données>/agenda/agenda.json`` (écriture atomique sous verrou
inter-processus, fichier abîmé mis de côté et dit, jamais effacé).
Heures gardées avec leur décalage ; journée entière gardée comme date seule.
Champ « origine » gardé pour plus tard (rien n'est relié à Google/Outlook).

Qui écrit quoi :
- l'écran de l'appli (via Go, clé de l'appli) : ``ecrire`` / ``supprimer`` ;
- SAM : seulement ``proposer`` (une carte numérotée, rien n'est écrit avant
  le clic de l'utilisateur) et ``lister`` / ``lire``. La date d'une
  proposition est calculée ici, par le code, jamais par l'IA.
- la surveillance (bulles, téléphone) est dans ``win/rappels.go``, le seul
  moteur de rappels ; elle lit ce fichier sans l'IA et coffre verrouillé.

    python agenda.py lister|ecrire|supprimer|proposer|appliquer-proposition
    (données JSON sur stdin, une ligne JSON sur stdout)
"""

import argparse
import calendar
import copy
import hashlib
import json
import os
import re
import secrets
import shutil
import sys
import time
import unicodedata
from contextlib import contextmanager
from datetime import date, datetime, time as heure, timedelta

ELEMENTS_MAX = 5000
TITRE_MAX = 200
TEXTE_MAX = 2000
GENRES = ("rendez-vous", "echeance")
STATUTS = ("a_faire", "fait", "annule")
PRIORITES = ("basse", "normale", "haute")
FREQUENCES = ("jour", "semaine", "mois", "annee")
# Lot 18-4 B : type d'un rendez-vous (Autre par défaut) ; Intervention et
# Visite peuvent demander un rapport le jour même.
TYPES_RDV = ("autre", "intervention", "visite")
PORTEES = ("un", "suivants", "tous")
JOURS_FR = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi",
            "dimanche")
MOIS_FR = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet",
           "août", "septembre", "octobre", "novembre", "décembre")
ORIGINES_RAPPEL = ("rappel", "ancien-rappel")
# Échéance automatique passée depuis plus longtemps : plus signalée (un
# vieux devis sans réponse ne reste pas « en retard » pour toujours).
AUTO_RETARD_MAX = 30
RAPPELS_DEFAUT = ({"genre": "veille", "heure": "18:00"}, {"minutes": 60})


class ErreurAgenda(ValueError):
    """Message en français, à montrer tel quel."""


class DateFloue(ErreurAgenda):
    """Date trop vague : SAM doit demander, jamais deviner."""


def maintenant_local():
    return datetime.now().astimezone()


def dossier_donnees():
    base = os.environ.get("MAREXGEN_APP", "").strip() \
        or os.environ.get("MAREXGEN_DATA", "").strip() or "data"
    return os.path.abspath(base)


# ── écriture atomique + verrou (même protocole que rappels.py) ──────────────

@contextmanager
def verrou_fichier(chemin):
    os.makedirs(os.path.dirname(chemin) or ".", exist_ok=True)
    verrou = chemin + ".lock"
    for _ in range(250):
        try:
            fd = os.open(verrou, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            break
        except FileExistsError:
            try:
                if time.time() - os.path.getmtime(verrou) > 10:
                    os.remove(verrou)
                    continue
            except OSError:
                pass
            time.sleep(0.02)
    else:
        raise ErreurAgenda("fichier occupé par une autre écriture, réessaie")
    try:
        yield
    finally:
        try:
            os.remove(verrou)
        except OSError:
            pass


def ouvrir_patient(chemin):
    """Windows refuse la lecture pendant un remplacement : réessayer."""
    for essai in range(5):
        try:
            return open(chemin, encoding="utf-8")
        except PermissionError:
            if essai == 4:
                raise
            time.sleep(0.05)


def lire_entree():
    """stdin en UTF-8, quelle que soit la page de code de Windows."""
    tampon = getattr(sys.stdin, "buffer", None)
    if tampon is None:
        return sys.stdin.read()
    return tampon.read().decode("utf-8-sig")


def ecrire_atomique(chemin, donnees):
    dossier = os.path.dirname(chemin) or "."
    os.makedirs(dossier, exist_ok=True)
    tmp = f"{chemin}.{secrets.token_hex(4)}.tmp"
    with open(tmp, "wb") as f:
        f.write(donnees)
        f.flush()
        os.fsync(f.fileno())
    for essai in range(4):
        try:
            os.replace(tmp, chemin)
            return
        except PermissionError:
            if essai == 3:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                raise
            time.sleep(0.1)


def ecrire_json_atomique(chemin, objet):
    ecrire_atomique(chemin, (json.dumps(objet, ensure_ascii=False, indent=1)
                             + "\n").encode("utf-8"))


# ── dates en français, calculées par le code ────────────────────────────────

def _sans_accents(texte):
    return "".join(c for c in unicodedata.normalize("NFD", texte.lower())
                   if unicodedata.category(c) != "Mn")


def date_complete_fr(quand, journee_entiere=False):
    """« mardi 5 janvier 2027 à 10 h » (ou « … à 10 h 30 »)."""
    if isinstance(quand, str):
        quand = _lire_debut(quand, journee_entiere)
    jour = quand.date() if isinstance(quand, datetime) else quand
    texte = (f"{JOURS_FR[jour.weekday()]} {jour.day} "
             f"{MOIS_FR[jour.month - 1]} {jour.year}")
    if journee_entiere or not isinstance(quand, datetime):
        return texte
    if quand.minute:
        return f"{texte} à {quand.hour} h {quand.minute:02d}"
    return f"{texte} à {quand.hour} h"


def _lire_debut(valeur, journee_entiere=False):
    """ISO avec décalage → datetime ; date seule → date."""
    if not isinstance(valeur, str) or not valeur.strip():
        raise ErreurAgenda("date manquante")
    valeur = valeur.strip()
    if journee_entiere or re.fullmatch(r"\d{4}-\d{2}-\d{2}", valeur):
        try:
            return date.fromisoformat(valeur[:10])
        except ValueError as e:
            raise ErreurAgenda(f"date invalide : {valeur}") from e
    try:
        quand = datetime.fromisoformat(valeur.replace(" ", "T", 1))
    except ValueError as e:
        raise ErreurAgenda(f"date invalide : {valeur}") from e
    if quand.tzinfo is None:
        quand = quand.astimezone()
    return quand


def _dernier_jour(annee, mois):
    return calendar.monthrange(annee, mois)[1]


def _date_bornee(annee, mois, jour):
    """Le 31 dans un mois de 30 jours → le dernier jour du mois."""
    return date(annee, mois, min(jour, _dernier_jour(annee, mois)))


def analyser_date_fr(texte, maintenant=None, heure_defaut=None):
    """« mardi à 10 h », « demain à 9 h », « le 31 », « le 31 janvier »,
    « 31/01/2027 », ISO… → datetime local. Date floue → DateFloue (SAM
    demande). Date passée → refusée."""
    maintenant = maintenant or maintenant_local()
    if not isinstance(texte, str) or not texte.strip():
        raise DateFloue("dis-moi quel jour, par exemple « mardi à 10 h »")
    brut = " ".join(texte.strip().split())
    bas = _sans_accents(brut)
    if re.search(r"semaine prochaine|mois prochain|bientot|un de ces|"
                 r"dans quelques|plus tard|prochainement", bas):
        raise DateFloue(
            f"« {brut} », c'est trop vague pour moi : quel jour exactement ?")
    bas = re.sub(r"\bheures?\b", "h", bas)
    bas = re.sub(r"\bmidi\b", "12 h", bas)
    # Heure éventuelle : « à 10 h », « 10h30 », « 10:30 ».
    h, mi, heure_donnee = None, 0, False
    m = re.search(r"(?:^|\s)(?:a\s*)?(\d{1,2})\s*[h:]\s*(\d{2})?\b", bas)
    reste = bas
    if m and not re.fullmatch(r"\d{4}-\d{2}-\d{2}.*", bas):
        h, mi, heure_donnee = int(m.group(1)), int(m.group(2) or 0), True
        if h > 23 or mi > 59:
            raise ErreurAgenda(f"heure invalide : {brut}")
        reste = (bas[:m.start()] + " " + bas[m.end():]).strip()
    # « mardi 5 janvier » : le nom du jour doit correspondre à la date.
    nom_jour = None
    m = re.fullmatch(r"(?:le\s+)?(" + "|".join(JOURS_FR)
                     + r")\s+(?:le\s+)?(\d.*)", reste)
    if m:
        nom_jour, reste = m.group(1), m.group(2)
    jour = None
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})(?:[ t](\d{1,2}):(\d{2}))?",
                     reste)
    if m:
        try:
            jour = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError as e:
            raise ErreurAgenda(f"date invalide : {brut}") from e
        if m.group(4):
            h, mi, heure_donnee = int(m.group(4)), int(m.group(5)), True
    if jour is None:
        m = re.fullmatch(r"(?:le\s+)?(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?", reste)
        if m:
            annee = int(m.group(3)) if m.group(3) else maintenant.year
            if annee < 100:
                annee += 2000
            try:
                jour = date(annee, int(m.group(2)), int(m.group(1)))
            except ValueError as e:
                raise ErreurAgenda(f"date invalide : {brut}") from e
            if not m.group(3) and jour < maintenant.date():
                jour = _date_exacte(annee + 1, jour.month, jour.day, brut)
    if jour is None:
        m = re.fullmatch(
            r"(?:le\s+)?(\d{1,2})(?:er)?\s+(" + "|".join(
                _sans_accents(mo) for mo in MOIS_FR) + r")(?:\s+(\d{4}))?",
            reste)
        if m:
            mois = [_sans_accents(mo) for mo in MOIS_FR].index(m.group(2)) + 1
            annee = int(m.group(3)) if m.group(3) else maintenant.year
            jour = _date_exacte(annee, mois, int(m.group(1)), brut)
            if not m.group(3) and jour < maintenant.date():
                jour = _date_exacte(annee + 1, mois, int(m.group(1)), brut)
    if jour is None:
        m = re.fullmatch(r"(?:le\s+)?(\d{1,2})(?:er)?", reste)
        if m:
            voulu = int(m.group(1))
            if not 1 <= voulu <= 31:
                raise ErreurAgenda(f"jour invalide : {brut}")
            # Prochain mois qui a vraiment ce jour (« le 31 » dit en
            # février : 31 mars, jamais un autre jour en silence).
            annee, mois = maintenant.year, maintenant.month
            for _ in range(4):
                if voulu <= _dernier_jour(annee, mois):
                    jour = date(annee, mois, voulu)
                    if _avec_heure(jour, h, mi, heure_donnee, heure_defaut,
                                   maintenant) > maintenant:
                        break
                annee, mois = (annee + 1, 1) if mois == 12 \
                    else (annee, mois + 1)
    if jour is None:
        if reste in ("aujourd'hui", "aujourdhui", "ce jour"):
            jour = maintenant.date()
        elif reste == "demain":
            jour = maintenant.date() + timedelta(days=1)
        elif reste in ("apres-demain", "apres demain"):
            jour = maintenant.date() + timedelta(days=2)
        else:
            m = re.fullmatch(r"dans\s+(\d{1,3})\s+jours?", reste)
            if m:
                jour = maintenant.date() + timedelta(days=int(m.group(1)))
    if jour is None:
        nom = reste.removeprefix("le ").strip()
        if nom in JOURS_FR:
            ecart = (JOURS_FR.index(nom) - maintenant.weekday()) % 7
            jour = maintenant.date() + timedelta(days=ecart)
            candidat = _avec_heure(jour, h, mi, heure_donnee, heure_defaut,
                                   maintenant)
            if candidat <= maintenant:
                jour += timedelta(days=7)
    if jour is None:
        raise DateFloue(
            f"je n'ai pas compris la date « {brut} » : quel jour exactement ?")
    if nom_jour and JOURS_FR[jour.weekday()] != nom_jour:
        raise DateFloue(
            f"le {jour.day} {MOIS_FR[jour.month - 1]} {jour.year} est un "
            f"{JOURS_FR[jour.weekday()]}, pas un {nom_jour} : quel jour ?")
    quand = _avec_heure(jour, h, mi, heure_donnee, heure_defaut, maintenant)
    if quand <= maintenant:
        raise ErreurAgenda(
            f"cette date est déjà passée : {date_complete_fr(quand)}")
    return quand


def _date_exacte(annee, mois, jour, brut):
    try:
        return date(annee, mois, jour)
    except ValueError as e:
        raise ErreurAgenda(f"cette date n'existe pas : {brut}") from e


def debut_depuis_texte(texte, maintenant, garde=None):
    """Date dite par l'utilisateur → champs debut/journee_entiere. Sans
    heure : celle de l'élément déplacé (``garde``), sinon journée entière,
    jamais une heure inventée."""
    if garde is not None:
        ancien = _lire_debut(garde["debut"], garde["journee_entiere"])
        if isinstance(ancien, datetime):
            quand = analyser_date_fr(texte, maintenant,
                                     (ancien.hour, ancien.minute))
            return {"debut": quand.isoformat(timespec="seconds"),
                    "journee_entiere": False}
    quand = analyser_date_fr(texte, maintenant, (23, 59))
    autre = analyser_date_fr(texte, maintenant, (23, 58)) \
        if quand.minute == 59 and quand.hour == 23 else quand
    if quand != autre:
        return {"debut": quand.date().isoformat(), "journee_entiere": True}
    return {"debut": quand.isoformat(timespec="seconds"),
            "journee_entiere": False}


def _avec_heure(jour, h, mi, heure_donnee, heure_defaut, maintenant):
    if not heure_donnee:
        if heure_defaut is not None:
            h, mi = heure_defaut
        else:
            h, mi = 9, 0
    return datetime.combine(jour, heure(h, mi)).astimezone(
        maintenant.tzinfo)


# ── élément : validation ────────────────────────────────────────────────────

def _texte(valeur, maxi, champ, obligatoire=False):
    if valeur is None:
        valeur = ""
    if not isinstance(valeur, str):
        raise ErreurAgenda(f"{champ} : texte attendu")
    valeur = valeur.strip()[:maxi]
    if obligatoire and not valeur:
        raise ErreurAgenda(f"{champ} manquant")
    return valeur


def _rappels_valides(brut, defauts):
    if brut is None:
        return [dict(r) for r in defauts]
    if not isinstance(brut, list) or len(brut) > 6:
        raise ErreurAgenda("rappels : liste de 6 au plus")
    sortie = []
    for r in brut:
        if not isinstance(r, dict):
            raise ErreurAgenda("rappel illisible")
        if r.get("genre") == "veille":
            h = str(r.get("heure") or "18:00")
            if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", h):
                raise ErreurAgenda("heure de la veille invalide")
            sortie.append({"genre": "veille", "heure": h})
        else:
            minutes = r.get("minutes")
            if isinstance(minutes, bool) or not isinstance(minutes, int) \
                    or not 0 <= minutes <= 60 * 24 * 30:
                raise ErreurAgenda("rappel : minutes avant invalides")
            sortie.append({"minutes": minutes})
    return sortie


def valider_element(brut, defauts_rappels=RAPPELS_DEFAUT, existant=None):
    if not isinstance(brut, dict):
        raise ErreurAgenda("élément illisible")
    base = dict(existant or {})
    # repetition = None retire la répétition (choix « Aucune »).
    base.update({k: v for k, v in brut.items()
                 if v is not None or k == "repetition"})
    genre = base.get("genre") or "rendez-vous"
    if genre not in GENRES:
        raise ErreurAgenda("genre inconnu (rendez-vous ou échéance)")
    journee = bool(base.get("journee_entiere"))
    debut = _lire_debut(base.get("debut"), journee)
    journee = not isinstance(debut, datetime)   # date seule = journée entière
    duree = base.get("duree_minutes", 60)
    if isinstance(duree, bool) or not isinstance(duree, int) \
            or not 0 <= duree <= 60 * 24 * 7:
        raise ErreurAgenda("durée invalide")
    statut = base.get("statut") or "a_faire"
    if statut not in STATUTS:
        raise ErreurAgenda("statut inconnu")
    priorite = base.get("priorite") or "normale"
    if priorite not in PRIORITES:
        raise ErreurAgenda("priorité inconnue")
    repetition = base.get("repetition")
    if repetition:
        if not isinstance(repetition, dict) \
                or repetition.get("frequence") not in FREQUENCES:
            raise ErreurAgenda("répétition inconnue")
        fin = repetition.get("fin") or ""
        if fin:
            fin = _lire_debut(fin, True).isoformat()
            if fin < (debut.date() if isinstance(debut, datetime)
                      else debut).isoformat():
                raise ErreurAgenda("la répétition finit avant de commencer")
        # Lot 18-4 B : « une semaine sur deux » = intervalle 2 (1 par
        # défaut, 1 à 4, semaine seulement). La date de début fixe la
        # bonne semaine ; les anciennes répétitions valent 1.
        intervalle = repetition.get("intervalle", 1)
        if isinstance(intervalle, bool) or not isinstance(intervalle, int) \
                or not 1 <= intervalle <= 4:
            raise ErreurAgenda("intervalle de répétition : 1 à 4")
        if intervalle != 1 and repetition["frequence"] != "semaine":
            raise ErreurAgenda(
                "l'intervalle ne vaut que pour « chaque semaine »")
        repetition = {"frequence": repetition["frequence"], "fin": fin,
                      "intervalle": intervalle}
    else:
        repetition = None
    type_rdv = base.get("type_rdv") or "autre"
    if type_rdv not in TYPES_RDV:
        raise ErreurAgenda("type de rendez-vous inconnu")
    if genre != "rendez-vous":
        type_rdv = "autre"
    rapport_demande = bool(base.get("rapport_demande")) \
        and type_rdv in ("intervention", "visite")
    exceptions = base.get("exceptions") or {}
    if not isinstance(exceptions, dict):
        exceptions = {}
    return {
        "id": _texte(base.get("id"), 64, "id") or secrets.token_hex(6),
        "genre": genre,
        "titre": _texte(base.get("titre"), TITRE_MAX, "titre", True),
        "debut": debut.isoformat(timespec="seconds")
        if isinstance(debut, datetime) else debut.isoformat(),
        "journee_entiere": journee,
        "duree_minutes": duree,
        "lieu": _texte(base.get("lieu"), 200, "lieu"),
        "client": _texte(base.get("client"), 200, "client"),
        "type_rdv": type_rdv,
        "rapport_demande": rapport_demande,
        "priorite": priorite,
        "important": bool(base.get("important")),
        "note": _texte(base.get("note"), TEXTE_MAX, "note"),
        "document": _texte(base.get("document"), 300, "document"),
        # Lot 18-5 B : rendez-vous créé depuis une visite de contrat.
        "contrat_id": _texte(base.get("contrat_id"), 120, "contrat"),
        "visite_id": _texte(base.get("visite_id"), 120, "visite"),
        "rappels": _rappels_valides(
            brut.get("rappels") if "rappels" in brut
            else base.get("rappels"), defauts_rappels),
        "repetition": repetition,
        "statut": statut,
        "origine": _texte(base.get("origine"), 40, "origine"),
        "exceptions": exceptions,
        "cree": _texte(base.get("cree"), 40, "cree")
        or maintenant_local().isoformat(timespec="seconds"),
        "modifie": maintenant_local().isoformat(timespec="seconds"),
    }


# ── occurrences (répétition, 31 → dernier jour, exceptions) ────────────────

def _occurrence_suivante(anchor, k, frequence, intervalle=1):
    """k-ième occurrence depuis l'ancre (jour du mois gardé, borné).
    Semaine avec intervalle : l'ancre fixe la bonne semaine."""
    jour = anchor.date() if isinstance(anchor, datetime) else anchor
    if frequence == "jour":
        cible = jour + timedelta(days=k)
    elif frequence == "semaine":
        cible = jour + timedelta(days=7 * intervalle * k)
    elif frequence == "mois":
        total = (jour.year * 12 + jour.month - 1) + k
        cible = _date_bornee(total // 12, total % 12 + 1, jour.day)
    else:  # annee (29 février → 28 les années sans 29)
        cible = _date_bornee(jour.year + k, jour.month, jour.day)
    if isinstance(anchor, datetime):
        return datetime.combine(cible, anchor.timetz())
    return cible


def _en_datetime(valeur):
    if isinstance(valeur, datetime):
        return valeur
    return datetime.combine(valeur, heure(9, 0)).astimezone()


def occurrences_element(element, debut_fenetre, fin_fenetre):
    """Occurrences de l'élément dans [debut, fin) : dicts prêts à afficher,
    avec statut effectif et En retard calculés."""
    journee = element["journee_entiere"]
    anchor = _lire_debut(element["debut"], journee)
    repetition = element.get("repetition")
    fin_rep = None
    if repetition and repetition.get("fin"):
        fin_rep = date.fromisoformat(repetition["fin"])
    sortie = []
    k = 0
    if repetition and repetition["frequence"] in ("jour", "semaine"):
        pas = 1 if repetition["frequence"] == "jour" \
            else 7 * repetition.get("intervalle", 1)
        ecart = (debut_fenetre.date()
                 - (anchor.date() if isinstance(anchor, datetime)
                    else anchor)).days
        k = max(0, ecart // pas - 1)
    while k <= 20000:
        quand = _occurrence_suivante(
            anchor, k, repetition["frequence"],
            repetition.get("intervalle", 1)) if repetition else anchor
        k += 1
        jour = quand.date() if isinstance(quand, datetime) else quand
        if fin_rep and jour > fin_rep:
            break
        if _en_datetime(quand) >= fin_fenetre and jour > fin_fenetre.date():
            break
        cle = jour.isoformat()
        exception = (element.get("exceptions") or {}).get(cle) or {}
        if exception.get("annule"):
            if not repetition:
                break
            continue
        occ = dict(element)
        occ.pop("exceptions", None)
        for champ in ("titre", "lieu", "client", "priorite", "important",
                      "note", "document", "statut", "duree_minutes",
                      "rappels", "journee_entiere", "type_rdv",
                      "rapport_demande"):
            if champ in exception:
                occ[champ] = exception[champ]
        debut_occ = _lire_debut(exception["debut"], occ["journee_entiere"]) \
            if exception.get("debut") else quand
        occ["debut"] = debut_occ.isoformat(timespec="seconds") \
            if isinstance(debut_occ, datetime) else debut_occ.isoformat()
        occ["occurrence"] = cle
        occ["repete"] = bool(repetition)
        if debut_fenetre <= _en_datetime(debut_occ) < fin_fenetre or \
                (occ["journee_entiere"] and debut_fenetre.date()
                 <= (debut_occ if isinstance(debut_occ, date)
                     else debut_occ.date()) < fin_fenetre.date()):
            sortie.append(occ)
        if not repetition:
            break
        if _en_datetime(quand) >= fin_fenetre and not exception.get("debut"):
            # Une exception plus loin peut ramener une occurrence dans la
            # fenêtre : on continue tant que la clé d'exception peut suivre.
            cles = sorted((element.get("exceptions") or {}).keys())
            if not cles or cle >= cles[-1]:
                break
    return sortie


def marquer_conflits(occurrences):
    """Deux rendez-vous qui se chevauchent : signalés, jamais bloqués."""
    rdvs = [o for o in occurrences if o["genre"] == "rendez-vous"
            and o["statut"] == "a_faire" and not o["journee_entiere"]]
    for o in occurrences:
        o["conflit"] = False
    plages = []
    for o in rdvs:
        debut = _lire_debut(o["debut"])
        plages.append((debut, debut + timedelta(
            minutes=o["duree_minutes"] or 60), o))
    plages.sort(key=lambda p: p[0])
    # Balayage : comparer au rendez-vous ouvert qui finit le plus tard.
    dernier = None
    for debut, fin, o in plages:
        if dernier and debut < dernier[0]:
            o["conflit"] = dernier[1]["conflit"] = True
        if not dernier or fin > dernier[0]:
            dernier = (fin, o)
    return occurrences


def statut_affiche(occurrence, maintenant):
    if occurrence["statut"] == "fait":
        return "Fait"
    if occurrence["statut"] == "annule":
        return "Annulé"
    debut = _lire_debut(occurrence["debut"], occurrence["journee_entiere"])
    if not isinstance(debut, datetime):
        passe = debut < maintenant.date()   # en retard le lendemain
    else:
        passe = debut < maintenant
    if occurrence["genre"] == "echeance" and passe:
        # Un rappel (« rappelle-moi… ») a sonné : rien à cocher.
        if occurrence.get("origine") in ORIGINES_RAPPEL:
            return "Fait"
        return "En retard"
    return "À faire"


# ── réglages d'alertes (lus ici, écrits par Go : agenda/alertes.json) ──────

def _jours_reglage(valeur, defaut):
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
        return defaut
    return max(0, min(365, int(valeur)))


def lire_reglages_alertes(dossier):
    chemin = os.path.join(dossier, "agenda", "alertes.json")
    try:
        with open(chemin, encoding="utf-8") as f:
            brut = json.load(f)
    except (OSError, ValueError):
        brut = {}
    if not isinstance(brut, dict):
        brut = {}
    try:
        rappels = _rappels_valides(brut.get("rappels_defaut"),
                                   RAPPELS_DEFAUT)
    except ErreurAgenda:
        rappels = [dict(r) for r in RAPPELS_DEFAUT]
    return {
        "rappels_defaut": rappels,
        "auto_devis": brut.get("auto_devis", True) is not False,
        "auto_travail": brut.get("auto_travail", True) is not False,
        "auto_certification":
            brut.get("auto_certification", True) is not False,
        "auto_rapport": brut.get("auto_rapport", True) is not False,
        # Lot 18-5 B : contrats, allumé au départ, jours modifiables.
        "auto_contrats": brut.get("auto_contrats", True) is not False,
        "contrats_visite_jours": _jours_reglage(
            brut.get("contrats_visite_jours"), 7),
        "contrats_preavis_jours": _jours_reglage(
            brut.get("contrats_preavis_jours"), 30),
        "contrats_echeance_jours": _jours_reglage(
            brut.get("contrats_echeance_jours"), 30),
        "contrats_releve_jours": _jours_reglage(
            brut.get("contrats_releve_jours"), 0),
    }


# ── échéances automatiques, calculées depuis les sources ───────────────────
# Devis (documents/devis), travaux et certifications (suivi/suivi.json) :
# rien n'est copié dans l'agenda ; si la source change ou est réglée,
# l'échéance suit. Même calcul côté Go pour la surveillance.

def _lire_json_doux(chemin):
    try:
        with open(chemin, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


# Lot 18-4 B : document à faire après une intervention ou une visite, et
# rapport de la semaine. Calculés depuis les rendez-vous, les documents
# créés et le suivi — jamais copiés. Même calcul côté Go
# (win/rappels_auto.go), test commun sur les mêmes données.

# sorte -> (type de document, titre de l'échéance)
SORTES_DOCUMENT = {
    "fiche": ("intervention", "Fiche d'intervention à faire"),
    "visite": ("visite", "Rapport de visite à faire"),
    # « Rapport demandé » après une intervention : rapport de visite au
    # titre « Rapport d'intervention » (le rapport hebdomadaire est un
    # autre document, un seul par semaine).
    "rapport": ("visite", "Rapport d'intervention à faire"),
}
DOSSIERS_DOCUMENTS = {"intervention": "interventions",
                      "visite": "visites", "rapport": "rapports"}


def _lundi(jour):
    return jour - timedelta(days=jour.weekday())


def _rappels_veille(reglages):
    """Journée entière : le rappel « minutes avant » ne s'applique pas,
    il reste celui de la veille (et le point du matin)."""
    veille = [dict(r) for r in reglages["rappels_defaut"]
              if r.get("genre") == "veille"]
    return veille


def documents_crees(dossier, types=("intervention", "visite", "rapport"),
                    depuis=None):
    """Documents créés (JSON de données), exemples et vierges exclus ;
    d'un document refait, seule la dernière version compte. ``depuis`` :
    les dossiers des années d'avant ne sont pas relus.
    Rend des dicts {type, date, client, chemin, agenda, donnees} triés
    par date puis chemin — même ordre côté Go."""
    sortie = []
    remplaces = set()
    base_documents = os.path.join(dossier, "documents")
    for type_doc in types:
        racine = os.path.join(dossier, "documents",
                              DOSSIERS_DOCUMENTS[type_doc])
        for annee in sorted(os.listdir(racine)) if os.path.isdir(racine) \
                else []:
            dossier_annee = os.path.join(racine, annee)
            if not os.path.isdir(dossier_annee) or (
                    depuis and annee.isdigit() and int(annee) < depuis.year):
                continue
            for nom in sorted(os.listdir(dossier_annee)):
                if not nom.endswith(".json") \
                        or nom.startswith(("Exemple_", "Vierge_")):
                    continue
                chemin = os.path.join(dossier_annee, nom)
                stocke = _lire_json_doux(chemin)
                if not isinstance(stocke, dict) or stocke.get("exemple") \
                        or stocke.get("vierge") \
                        or stocke.get("type") != type_doc:
                    continue
                if stocke.get("remplace"):
                    remplaces.add(str(stocke["remplace"]))
                donnees = stocke.get("donnees") or {}
                brut_date = donnees.get("date") \
                    or donnees.get("semaine_debut") \
                    or donnees.get("date_debut") or ""
                try:
                    jour = date.fromisoformat(str(brut_date)[:10])
                except ValueError:
                    jour = None
                lien = stocke.get("agenda") \
                    if isinstance(stocke.get("agenda"), dict) else {}
                sortie.append({
                    "type": type_doc, "date": jour,
                    "client": _client_nom(donnees), "chemin": chemin,
                    "agenda": lien, "donnees": donnees,
                })
    sortie = [d for d in sortie if os.path.relpath(
        d["chemin"], base_documents).replace(os.sep, "/") not in remplaces]
    sortie.sort(key=lambda d: (d["date"] or date.min, d["chemin"]))
    return sortie


def _brouillons_lies(dossier):
    """Brouillons commencés depuis une échéance : on les rouvre au lieu
    d'en créer un deuxième. {(type, élément, occurrence): id}."""
    racine = os.path.join(dossier, "documents", "brouillons")
    sortie = {}
    for nom in sorted(os.listdir(racine)) if os.path.isdir(racine) else []:
        if not nom.endswith(".json") or nom.startswith("Exemple_"):
            continue
        lu = _lire_json_doux(os.path.join(racine, nom))
        donnees = lu.get("donnees") if isinstance(lu, dict) else None
        if isinstance(donnees, dict) and donnees.get("_agenda_element_id"):
            sortie[(lu.get("type"), donnees["_agenda_element_id"],
                    donnees.get("_agenda_occurrence"))] = lu.get("id")
    return sortie


def _jour_occurrence(occ):
    """Jour réel : un rendez-vous déplacé compte à sa nouvelle date."""
    return date.fromisoformat(occ["debut"][:10])


def _magasin_brut(dossier):
    """Éléments et « Pas besoin » lus tels quels (échéances auto)."""
    brut = _lire_json_doux(os.path.join(dossier, "agenda", "agenda.json"))
    if not isinstance(brut, dict):
        return [], []
    elements = []
    for brut_element in brut.get("elements") or []:
        try:
            elements.append(valider_element(brut_element))
        except ErreurAgenda:
            continue
    ignores = [str(i) for i in brut.get("documents_ignores") or []]
    return elements, ignores


def _occurrences_rdv(elements, debut_jour, fin_jour):
    """Occurrences de rendez-vous entre deux jours (fin comprise)."""
    debut = datetime.combine(debut_jour, heure(0, 0)).astimezone()
    fin = datetime.combine(fin_jour + timedelta(days=1),
                           heure(0, 0)).astimezone()
    sortie = []
    for element in elements:
        if element["genre"] != "rendez-vous":
            continue
        sortie.extend(occurrences_element(element, debut, fin))
    sortie.sort(key=lambda o: (o["occurrence"], o["id"]))
    return sortie


def _rdv_passe(occurrence, maintenant):
    debut = _lire_debut(occurrence["debut"],
                        occurrence["journee_entiere"])
    if not isinstance(debut, datetime):
        return debut < maintenant.date()
    fin = debut + timedelta(minutes=occurrence["duree_minutes"] or 0)
    return fin <= maintenant


def _besoins_documents(elements, maintenant, ignores):
    """Documents dus après un rendez-vous passé : une fiche ou un
    rapport de visite, plus le rapport du jour si demandé. Annulé ou
    « Pas besoin » : rien. Au-delà de 30 jours, plus signalé."""
    aujourdhui = maintenant.date()
    besoins = []
    for occ in _occurrences_rdv(
            elements, aujourdhui - timedelta(days=AUTO_RETARD_MAX),
            aujourdhui):
        if occ["statut"] == "annule" \
                or occ.get("type_rdv") not in ("intervention", "visite") \
                or not _rdv_passe(occ, maintenant):
            continue
        sortes = ["fiche" if occ["type_rdv"] == "intervention"
                  else "visite"]
        if occ.get("rapport_demande") and occ["type_rdv"] == "intervention":
            sortes.append("rapport")    # une visite a déjà son rapport
        for sorte in sortes:
            cle = f"{occ['id']}|{occ['occurrence']}|{sorte}"
            if cle in ignores:
                continue
            besoins.append({"cle": cle, "sorte": sorte, "rdv": occ,
                            "jour": _jour_occurrence(occ)})
    besoins.sort(key=lambda b: (b["jour"], b["rdv"]["id"],
                                0 if b["sorte"] != "rapport" else 1))
    return besoins


def _document_regle(besoin, doc):
    """Ce document règle-t-il ce besoin (hors lien explicite) ? Même
    type, même client, daté du jour du rendez-vous ou des 7 jours
    suivants. Sans client, seul le lien explicite règle."""
    type_doc = SORTES_DOCUMENT[besoin["sorte"]][0]
    if doc["type"] != type_doc or doc["date"] is None:
        return False
    client_rdv = _sans_accents(besoin["rdv"]["client"].strip())
    if not client_rdv or _sans_accents(doc["client"].strip()) != client_rdv:
        return False
    return besoin["jour"] <= doc["date"] \
        <= besoin["jour"] + timedelta(days=7)


def besoins_non_regles(docs, elements, maintenant, ignores):
    """Besoins restants après appariement : un document ne règle qu'un
    seul rendez-vous. Lien explicite d'abord, puis même type/client."""
    besoins = _besoins_documents(elements, maintenant, ignores)
    utilises = set()
    regles = set()
    for besoin in besoins:
        for i, doc in enumerate(docs):
            if i in utilises:
                continue
            lien = doc["agenda"]
            if lien.get("element_id") == besoin["rdv"]["id"] \
                    and lien.get("occurrence") == besoin["rdv"]["occurrence"] \
                    and doc["type"] == SORTES_DOCUMENT[besoin["sorte"]][0]:
                utilises.add(i)
                regles.add(besoin["cle"])
                besoin["document"] = doc
                break
    for besoin in besoins:
        if besoin["cle"] in regles:
            continue
        for i, doc in enumerate(docs):
            if i in utilises or doc["agenda"].get("element_id"):
                continue
            if _document_regle(besoin, doc):
                utilises.add(i)
                regles.add(besoin["cle"])
                besoin["document"] = doc
                break
    return [b for b in besoins if b["cle"] not in regles]


def _travail_semaine(docs, elements, travaux_suivi, lundi):
    """Jours travaillés de la semaine (lundi–dimanche) : rendez-vous
    Intervention, Visite, avec client ou intitulé « Travail… », fiche ou
    visite créée, travail du suivi daté. Un rendez-vous personnel ne
    compte jamais."""
    dimanche = lundi + timedelta(days=6)
    jours = set()
    for occ in _occurrences_rdv(elements, lundi, dimanche):
        if occ["statut"] == "annule":
            continue
        if occ.get("type_rdv") in ("intervention", "visite") \
                or occ["client"].strip() \
                or _cle_titre(occ["titre"]).startswith("travail"):
            jours.add(_jour_occurrence(occ))
    for doc in docs:
        if doc["type"] != "rapport" and doc["date"] and lundi <= doc["date"] <= dimanche:
            jours.add(doc["date"])
    for travail in travaux_suivi:
        try:
            jour = date.fromisoformat(str(travail.get("date"))[:10])
        except ValueError:
            continue
        if lundi <= jour <= dimanche:
            jours.add(jour)
    return jours


def _rapport_semaine_existe(docs, lundi):
    for doc in docs:
        if doc["type"] == "rapport" and doc["date"] and _lundi(doc["date"]) == lundi:
            return doc
    return None


def echeances_documents_rapport(dossier, elements, travaux_suivi,
                                maintenant, reglages, ignores):
    """Échéances « document à faire » et « rapport de la semaine »,
    discrètes : le document à faire ne sonne jamais (agenda et point du
    matin), le rapport de la semaine s'annonce la veille."""
    aujourdhui = maintenant.date()
    sortie = []
    docs = documents_crees(
        dossier, depuis=aujourdhui - timedelta(days=AUTO_RETARD_MAX + 7))
    brouillons = _brouillons_lies(dossier)
    for besoin in besoins_non_regles(docs, elements, maintenant,
                                     ignores):
        rdv, sorte = besoin["rdv"], besoin["sorte"]
        type_doc, titre = SORTES_DOCUMENT[sorte]
        sortie.append({
            "id": f"auto-doc-{rdv['id']}-{rdv['occurrence']}-{sorte}",
            "genre": "echeance", "source": "document",
            "titre": titre, "debut": besoin["jour"].isoformat(),
            "journee_entiere": True, "duree_minutes": 0,
            "lieu": rdv["lieu"], "client": rdv["client"],
            "priorite": "normale", "important": False, "note": "",
            "document": "", "rappels": [],
            "repetition": None, "statut": "a_faire",
            "origine": "automatique",
            "brouillon_id": brouillons.get(
                (type_doc, rdv["id"], rdv["occurrence"])) or "",
            "occurrence": besoin["jour"].isoformat(),
            "repete": False, "conflit": False,
            "en_retard": besoin["jour"] < aujourdhui,
            "type_document": type_doc, "sorte": sorte,
            "rdv_id": rdv["id"], "rdv_occurrence": rdv["occurrence"],
            "titre_rdv": rdv["titre"], "debut_rdv": rdv["debut"],
            "journee_rdv": rdv["journee_entiere"],
        })
    if reglages.get("auto_rapport", True):
        # Semaine en cours et semaine passée (en retard le lendemain de
        # l'échéance) ; une semaine sans travail n'a pas de rapport dû.
        for lundi in (_lundi(aujourdhui) - timedelta(days=7),
                      _lundi(aujourdhui)):
            jours = _travail_semaine(docs, elements, travaux_suivi,
                                     lundi)
            if not jours or _rapport_semaine_existe(docs, lundi):
                continue
            samedi = lundi + timedelta(days=5)
            echeance = samedi if samedi in jours \
                else lundi + timedelta(days=4)
            sortie.append({
                "id": f"auto-rapport-{lundi.isoformat()}",
                "genre": "echeance", "source": "rapport-semaine",
                "titre": "Rapport de la semaine à faire",
                "debut": echeance.isoformat(), "journee_entiere": True,
                "duree_minutes": 0, "lieu": "", "client": "",
                "priorite": "normale", "important": False, "note": "",
                "document": "", "rappels": _rappels_veille(reglages),
                "repetition": None, "statut": "a_faire",
                "origine": "automatique",
                "occurrence": echeance.isoformat(),
                "repete": False, "conflit": False,
                "en_retard": echeance < aujourdhui,
                "type_document": "rapport", "sorte": "rapport-semaine",
                "semaine_debut": lundi.isoformat(),
            })
    return sortie


def echeances_auto(dossier, maintenant=None, reglages=None,
                   elements=None, ignores=None):
    maintenant = maintenant or maintenant_local()
    reglages = reglages or lire_reglages_alertes(dossier)
    aujourdhui = maintenant.date()
    sortie = []
    suivi = _lire_json_doux(os.path.join(dossier, "suivi", "suivi.json")) \
        or {}
    travaux = [t for t in suivi.get("travaux") or [] if isinstance(t, dict)]
    if reglages["auto_devis"]:
        acceptes = {str(t.get("numero_devis") or "")
                    for t in travaux
                    if t.get("statut") in ("En cours", "Terminé", "Bloqué")}
        devis = {}
        racine = os.path.join(dossier, "documents", "devis")
        for annee in sorted(os.listdir(racine)) if os.path.isdir(racine) \
                else []:
            dossier_annee = os.path.join(racine, annee)
            if not os.path.isdir(dossier_annee):
                continue
            for nom in sorted(os.listdir(dossier_annee)):
                if not nom.endswith(".json"):
                    continue
                stocke = _lire_json_doux(os.path.join(dossier_annee, nom))
                if not isinstance(stocke, dict) or stocke.get("exemple") \
                        or stocke.get("type") != "devis":
                    continue
                base = str(stocke.get("numero_base")
                           or stocke.get("numero") or nom)
                version = stocke.get("version_doc") or 1
                if base not in devis or version >= devis[base][0]:
                    devis[base] = (version, stocke)
        for base, (_v, stocke) in devis.items():
            donnees = stocke.get("donnees") or {}
            if base in acceptes or str(stocke.get("numero") or "") in acceptes:
                continue
            if str(donnees.get("statut") or "").lower() in (
                    "accepté", "accepte", "terminé", "termine"):
                continue
            try:
                date_doc = date.fromisoformat(str(donnees.get("date"))[:10])
            except ValueError:
                continue
            validite = donnees.get("validite_jours", 15)
            if isinstance(validite, bool) \
                    or not isinstance(validite, (int, float)):
                validite = 15
            fin = date_doc + timedelta(days=int(validite))
            if fin < aujourdhui - timedelta(days=AUTO_RETARD_MAX):
                continue
            sortie.append({
                "id": "auto-devis-" + hashlib.sha1(
                    base.encode()).hexdigest()[:10],
                "genre": "echeance", "source": "devis",
                "titre": f"Fin de validité du devis {base}",
                "debut": fin.isoformat(), "journee_entiere": True,
                "duree_minutes": 0, "lieu": "",
                "client": _client_nom(donnees), "priorite": "normale",
                "important": False, "note": "",
                "document": str(stocke.get("numero") or base),
                "rappels": [dict(r) for r in reglages["rappels_defaut"]],
                "repetition": None, "statut": "a_faire",
                "origine": "automatique", "occurrence": fin.isoformat(),
                "repete": False, "conflit": False,
                "en_retard": fin < aujourdhui,
            })
    if reglages["auto_travail"]:
        for t in travaux:
            if t.get("statut") not in ("Bloqué", "En cours"):
                continue
            try:
                depuis = date.fromisoformat(str(t.get("date"))[:10])
            except ValueError:
                continue
            echeance = depuis + timedelta(days=7)
            if echeance > aujourdhui:
                continue
            sortie.append({
                "id": "auto-travail-" + str(t.get("id") or "")[:24],
                "genre": "echeance", "source": "travail",
                "titre": f"Travail {str(t.get('statut')).lower()} "
                         f"depuis 7 jours : {t.get('travail') or ''}".strip(),
                "debut": echeance.isoformat(), "journee_entiere": True,
                "duree_minutes": 0, "lieu": "",
                "client": str(t.get("client") or ""),
                "priorite": "normale", "important": False, "note": "",
                "document": str(t.get("numero_devis") or ""),
                "rappels": [{"minutes": 0}], "repetition": None,
                "statut": "a_faire", "origine": "automatique",
                "occurrence": echeance.isoformat(), "repete": False,
                "conflit": False, "en_retard": echeance < aujourdhui,
            })
    if reglages["auto_certification"]:
        for c in suivi.get("certifications") or []:
            if not isinstance(c, dict) \
                    or c.get("statut") in ("Expirée",):
                continue
            try:
                expiration = date.fromisoformat(
                    str(c.get("date_expiration"))[:10])
            except ValueError:
                continue
            if expiration < aujourdhui - timedelta(days=AUTO_RETARD_MAX):
                continue
            for jours in (60, 15):
                echeance = expiration - timedelta(days=jours)
                if echeance > aujourdhui + timedelta(days=90):
                    continue
                if jours == 60 and expiration - timedelta(days=15) \
                        <= aujourdhui:
                    continue    # l'étape des 15 jours a pris le relais
                sortie.append({
                    "id": "auto-certif-" + str(c.get("id") or "")[:24]
                    + f"-{jours}",
                    "genre": "echeance", "source": "certification",
                    "titre": f"Certification {c.get('nom') or ''} : "
                             f"expire dans {jours} jours le "
                             f"{expiration.isoformat()}",
                    "debut": echeance.isoformat(), "journee_entiere": True,
                    "duree_minutes": 0, "lieu": "", "client": "",
                    "priorite": "normale", "important": False, "note": "",
                    "document": "", "rappels": [{"minutes": 0}],
                    "repetition": None, "statut": "a_faire",
                    "origine": "automatique",
                    "occurrence": echeance.isoformat(), "repete": False,
                    # Un préavis n'est pas un retard : seulement une fois
                    # la certification vraiment expirée.
                    "conflit": False, "en_retard": expiration < aujourdhui,
                })
    if elements is None:
        elements, ignores = _magasin_brut(dossier)
    sortie.extend(echeances_documents_rapport(
        dossier, elements, travaux, maintenant, reglages,
        set(ignores or [])))
    # Lot 18-5 B : dates des contrats signés, calculées. Un fichier
    # illisible n'arrête ni l'agenda ni les autres alertes.
    try:
        import contrats_suivi
        sortie.extend(contrats_suivi.dates_agenda(
            dossier, maintenant, reglages, elements))
    except Exception:
        pass
    for o in sortie:
        o["statut_affiche"] = "En retard" if o["en_retard"] else "À faire"
    return sortie


def _client_nom(donnees):
    client = donnees.get("client")
    if isinstance(client, dict):
        return str(client.get("nom") or "")
    return str(client or "")


# ── magasin ─────────────────────────────────────────────────────────────────

def _cle_titre(titre):
    return " ".join(_sans_accents(str(titre)).split())


def _proposition_rythme(magasin, element):
    """Lot 18-4 B point 6 : même titre ajouté 3 fois au même rythme
    (chaque semaine, ou une semaine sur deux) → proposer une seule
    fois de le répéter. Repéré par le code, jamais par l'IA. Refusé ou
    déjà proposé : plus jamais pour ce titre."""
    if element["genre"] != "rendez-vous" or element.get("repetition"):
        return None
    cle = _cle_titre(element["titre"])
    rythmes = magasin.setdefault("rythmes", {})
    if cle in rythmes:
        return None
    memes = [e for e in magasin["elements"]
             if _cle_titre(e["titre"]) == cle and e["statut"] != "annule"]
    if any(e.get("repetition") for e in memes):
        return None
    jours = {date.fromisoformat(e["debut"][:10]): e["id"] for e in memes}
    nouveau = date.fromisoformat(element["debut"][:10])
    intervalle = None
    for ecart, valeur in ((7, 1), (14, 2)):
        pas = timedelta(days=ecart)
        debut = fin = nouveau
        while debut - pas in jours:
            debut -= pas
        while fin + pas in jours:
            fin += pas
        if (fin - debut).days >= 2 * ecart:
            intervalle = valeur
            break
    if intervalle is None:
        return None
    rythmes[cle] = {"etat": "propose", "titre": element["titre"]}
    return {
        # La série part du dernier déjà noté : aucun jour en double.
        "titre": element["titre"], "element_id": jours[fin],
        "intervalle": intervalle,
        "jour": JOURS_FR[nouveau.weekday()],
        "prochaines_dates": [
            date_complete_fr(fin + timedelta(
                days=7 * intervalle * i)) for i in (1, 2, 3)],
    }


class Agenda:
    def __init__(self, dossier):
        self.dossier = dossier
        self.dossier_agenda = os.path.join(dossier, "agenda")
        self.chemin = os.path.join(self.dossier_agenda, "agenda.json")
        self.retour = {}

    def _lire(self):
        try:
            with ouvrir_patient(self.chemin) as f:
                brut = json.load(f)
        except FileNotFoundError:
            return {"version": 1, "elements": [], "reprise": {},
                    "illisibles": [], "documents_ignores": [],
                    "rythmes": {}}
        except OSError as e:
            # Occupé (antivirus, autre écriture) : le fichier est bon, on
            # n'y touche pas.
            raise ErreurAgenda(f"agenda occupé, réessaie : {e}") from e
        except ValueError as e:
            # Abîmé : mis de côté, jamais effacé, et l'appli le dit.
            cote = f"{self.chemin}.illisible-{int(time.time())}"
            try:
                os.replace(self.chemin, cote)
            except OSError:
                pass
            raise ErreurAgenda(
                f"agenda.json illisible, mis de côté ({os.path.basename(cote)})"
                f" : {e}") from e
        if not isinstance(brut, dict) \
                or not isinstance(brut.get("elements"), list):
            cote = f"{self.chemin}.illisible-{int(time.time())}"
            try:
                os.replace(self.chemin, cote)
            except OSError:
                pass
            raise ErreurAgenda(
                "agenda.json illisible, mis de côté "
                f"({os.path.basename(cote)})")
        # Élément illisible : gardé à part dans le fichier, jamais perdu.
        illisibles = list(brut.get("illisibles") or [])
        elements = []
        for brut_element in brut["elements"]:
            try:
                element = valider_element(brut_element)
            except ErreurAgenda:
                illisibles.append(brut_element)
                continue
            element["modifie"] = str(brut_element.get("modifie")
                                     or element["modifie"])
            elements.append(element)
        return {"version": 1, "elements": elements,
                "reprise": brut.get("reprise") or {},
                "illisibles": illisibles,
                "documents_ignores": [str(i) for i in
                                      brut.get("documents_ignores") or []],
                "rythmes": brut.get("rythmes")
                if isinstance(brut.get("rythmes"), dict) else {}}

    def _modifier(self, changement):
        with verrou_fichier(self.chemin):
            magasin = self._lire()
            resultat = changement(magasin)
            if len(magasin["elements"]) > ELEMENTS_MAX:
                raise ErreurAgenda(
                    f"trop d'éléments dans l'agenda ({ELEMENTS_MAX} au plus)")
            ecrire_json_atomique(self.chemin, magasin)
            return resultat

    # Reprise des anciens rappels et tâches, sans perte, avec sauvegarde.
    def reprendre_anciens(self):
        chemin_rappels = os.path.join(self.dossier, "rappels.json")
        chemin_taches = os.path.join(self.dossier, "taches.json")
        if not os.path.exists(chemin_rappels) \
                and not os.path.exists(chemin_taches):
            return {"rappels": 0, "taches": 0}
        with verrou_fichier(self.chemin):
            magasin = self._lire()
            reprise = magasin.setdefault("reprise", {})
            if reprise.get("faite"):
                return {"rappels": 0, "taches": 0}
            sauvegarde = os.path.join(self.dossier_agenda,
                                      "sauvegarde-anciens")
            os.makedirs(sauvegarde, exist_ok=True)
            horodatage = time.strftime("%Y%m%d-%H%M%S")
            for chemin in (chemin_rappels, chemin_taches):
                if os.path.exists(chemin):
                    cible = os.path.join(
                        sauvegarde,
                        f"{os.path.basename(chemin)}.{horodatage}")
                    if not os.path.exists(cible):
                        shutil.copy2(chemin, cible)
            ids = {e["id"] for e in magasin["elements"]}
            nb_rappels = 0
            anciens = _lire_json_doux(chemin_rappels)
            for r in anciens if isinstance(anciens, list) else []:
                if not isinstance(r, dict) or not r.get("id"):
                    continue
                eid = f"ancien-rappel-{r['id']}"
                if eid in ids:
                    continue
                try:
                    element = valider_element({
                        "id": eid, "genre": "echeance",
                        "titre": r.get("texte"), "debut": r.get("quand"),
                        "duree_minutes": 0, "rappels": [{"minutes": 0}],
                        "origine": "ancien-rappel",
                    })
                except ErreurAgenda:
                    continue
                magasin["elements"].append(element)
                ids.add(eid)
                nb_rappels += 1
            nb_taches = 0
            anciennes_taches = _lire_json_doux(chemin_taches)
            if isinstance(anciennes_taches, list):
                # Les tâches restent dans taches.json, tenu par le pont :
                # la date absente vaut « sans date », rien à réécrire.
                nb_taches = len([t for t in anciennes_taches
                                 if isinstance(t, dict)])
            reprise["faite"] = maintenant_local().isoformat(
                timespec="seconds")
            reprise["rappels"] = nb_rappels
            # Repris une fois pour toutes : supprimé dans l'agenda, un
            # ancien rappel ne revient pas depuis rappels.json.
            reprise["ids"] = sorted(i.removeprefix("ancien-rappel-")
                                    for i in ids
                                    if i.startswith("ancien-rappel-"))
            reprise["taches"] = nb_taches
            ecrire_json_atomique(self.chemin, magasin)
            return {"rappels": nb_rappels, "taches": nb_taches}

    def elements(self):
        self.reprendre_anciens()
        return self._lire()["elements"]

    def rappels_repris(self):
        return set(self._lire()["reprise"].get("ids") or [])

    def prochaine_occurrence(self, element, maintenant):
        """Clé de l'occurrence visée quand SAM parle d'une série."""
        if not element.get("repetition"):
            return element["debut"][:10]
        suivantes = [o for o in occurrences_element(
            element, maintenant, maintenant + timedelta(days=800))
            if o["statut"] == "a_faire"]
        if not suivantes:
            raise ErreurAgenda("cette répétition est terminée")
        return min(suivantes, key=lambda o: _en_datetime(_lire_debut(
            o["debut"], o["journee_entiere"])))["occurrence"]

    def lister(self, debut=None, fin=None, maintenant=None):
        maintenant = maintenant or maintenant_local()
        debut = _lire_debut(debut) if debut else \
            maintenant - timedelta(days=370)
        fin = _lire_debut(fin) if fin else maintenant + timedelta(days=370)
        if isinstance(debut, date) and not isinstance(debut, datetime):
            debut = datetime.combine(debut, heure(0, 0)).astimezone()
        if isinstance(fin, date) and not isinstance(fin, datetime):
            fin = datetime.combine(fin, heure(0, 0)).astimezone()
        occurrences = []
        self.reprendre_anciens()
        magasin = self._lire()
        for element in magasin["elements"]:
            occurrences.extend(occurrences_element(element, debut, fin))
        # Tâches datées (taches.json, anciens chemins) : échéances aussi.
        for tache in self._taches_datees():
            quand = _lire_debut(tache["date"],
                                "T" not in tache["date"]
                                and " " not in tache["date"])
            if debut <= _en_datetime(quand) < fin:
                occurrences.append({
                    "id": "tache-" + tache["id"], "genre": "echeance",
                    "source": "tache", "titre": tache["texte"],
                    "debut": quand.isoformat(timespec="seconds")
                    if isinstance(quand, datetime) else quand.isoformat(),
                    "journee_entiere": not isinstance(quand, datetime),
                    "duree_minutes": 0, "lieu": "", "client": "",
                    "priorite": "normale", "important": False, "note": "",
                    "document": "", "rappels": [{"minutes": 0}],
                    "repetition": None,
                    "statut": "fait" if tache["fait"] else "a_faire",
                    "origine": "tache",
                    "occurrence": (quand.date() if isinstance(quand, datetime)
                                   else quand).isoformat(),
                    "repete": False,
                })
        for auto in echeances_auto(self.dossier, maintenant,
                                   elements=magasin["elements"],
                                   ignores=magasin["documents_ignores"]):
            quand = date.fromisoformat(auto["debut"])
            if debut.date() <= quand < fin.date() + timedelta(days=1):
                occurrences.append(auto)
        marquer_conflits(occurrences)
        for o in occurrences:
            o.setdefault("statut_affiche", statut_affiche(o, maintenant))
            o["en_retard"] = o["statut_affiche"] == "En retard"
        occurrences.sort(key=lambda o: (o["debut"], o["titre"]))
        return occurrences

    def _taches_datees(self):
        brut = _lire_json_doux(os.path.join(self.dossier, "taches.json"))
        sortie = []
        for t in brut if isinstance(brut, list) else []:
            if isinstance(t, dict) and t.get("id") and t.get("date"):
                sortie.append({"id": str(t["id"]),
                               "texte": str(t.get("texte") or ""),
                               "fait": bool(t.get("fait")),
                               "date": str(t["date"])})
        return sortie

    def clients(self):
        brut = _lire_json_doux(os.path.join(
            self.dossier, "documents", "clients.json")) or {}
        noms = [str(c.get("nom")) for c in brut.get("clients") or []
                if isinstance(c, dict) and c.get("nom")]
        return sorted(set(noms))

    def documents_lies(self):
        sortie = []
        racine = os.path.join(self.dossier, "documents")
        for genre in ("devis", "interventions", "rapports", "reunions",
                      "visites"):
            dossier_genre = os.path.join(racine, genre)
            if not os.path.isdir(dossier_genre):
                continue
            for annee in sorted(os.listdir(dossier_genre), reverse=True):
                dossier_annee = os.path.join(dossier_genre, annee)
                if not os.path.isdir(dossier_annee):
                    continue
                for nom in sorted(os.listdir(dossier_annee), reverse=True):
                    if not nom.endswith(".json") or len(sortie) >= 200:
                        continue
                    stocke = _lire_json_doux(
                        os.path.join(dossier_annee, nom))
                    if not isinstance(stocke, dict) or stocke.get("exemple"):
                        continue
                    titre = str(stocke.get("numero") or nom[:-5])
                    objet = str((stocke.get("donnees") or {}).get("objet")
                                or "")
                    sortie.append(f"{titre} — {objet}".strip(" —"))
        return sortie

    def ecrire(self, brut, occurrence=None, portee="tous"):
        """Ajoute ou modifie. Portée pour une répétition : un / suivants /
        tous. Rend l'élément touché."""
        self.reprendre_anciens()
        reglages = lire_reglages_alertes(self.dossier)
        if portee not in PORTEES:
            raise ErreurAgenda("portée inconnue")

        def changement(magasin):
            elements = magasin["elements"]
            voulu = (brut or {}).get("id")
            existant = next((e for e in elements if e["id"] == voulu), None)
            if existant is None:
                if voulu:
                    raise ErreurAgenda("cet élément n'existe plus")
                element = valider_element(brut, reglages["rappels_defaut"])
                elements.append(element)
                self.retour = {"cree": element["id"]}
                proposition = _proposition_rythme(magasin, element)
                if proposition:
                    self.retour["proposition_rythme"] = proposition
                return element
            self.retour = {"avant": copy.deepcopy(existant)}
            premiere = occurrence and existant.get("repetition") \
                and occurrence <= existant["debut"][:10]
            if not existant.get("repetition") or portee == "tous" \
                    or not occurrence \
                    or (portee == "suivants" and premiere):
                fusion = dict(brut)
                if occurrence and existant.get("repetition") \
                        and brut.get("debut"):
                    # Déplacer toute la série : même écart pour l'ancre.
                    occ = _lire_debut(occurrence, True)
                    anchor = _lire_debut(existant["debut"],
                                         existant["journee_entiere"])
                    nouveau = _lire_debut(
                        brut["debut"], brut.get("journee_entiere", existant[
                            "journee_entiere"]))
                    ecart = (nouveau.date() if isinstance(nouveau, datetime)
                             else nouveau) - occ
                    fusion["exceptions"] = _decaler_exceptions(
                        existant.get("exceptions"), ecart)
                    cible = (anchor.date() if isinstance(anchor, datetime)
                             else anchor) + ecart
                    if isinstance(nouveau, datetime):
                        fusion["debut"] = datetime.combine(
                            cible, nouveau.timetz()).isoformat(
                                timespec="seconds")
                    else:
                        fusion["debut"] = cible.isoformat()
                element = valider_element(fusion, reglages["rappels_defaut"],
                                          existant)
                elements[elements.index(existant)] = element
                return element
            if portee == "un":
                # Compléter l'exception déjà là (déplacer puis marquer Fait
                # ne ramène pas l'ancienne date), valeurs contrôlées.
                exceptions = existant.setdefault("exceptions", {})
                exception = dict(exceptions.get(occurrence) or {})
                champs = [c for c in (
                    "titre", "debut", "lieu", "client", "priorite",
                    "important", "note", "document", "statut",
                    "duree_minutes", "rappels", "journee_entiere",
                    "type_rdv", "rapport_demande")
                    if brut.get(c) is not None]
                controle = valider_element(
                    {c: brut[c] for c in champs},
                    reglages["rappels_defaut"],
                    dict(existant, repetition=None))
                exception.update({c: controle[c] for c in champs})
                exceptions[occurrence] = exception
                existant["modifie"] = maintenant_local().isoformat(
                    timespec="seconds")
                return existant
            # suivants : la série s'arrête la veille, une nouvelle commence.
            veille = (date.fromisoformat(occurrence)
                      - timedelta(days=1)).isoformat()
            anciens_exceptions = {
                k: v for k, v in (existant.get("exceptions") or {}).items()
                if k < occurrence}
            nouveau_brut = dict(existant)
            existant["repetition"] = {
                "frequence": existant["repetition"]["frequence"],
                "fin": veille,
                "intervalle": existant["repetition"].get("intervalle", 1)}
            existant["exceptions"] = anciens_exceptions
            nouveau_brut.pop("id", None)
            ecart = timedelta(0)
            if brut.get("debut"):
                ecart = date.fromisoformat(str(brut["debut"])[:10]) \
                    - date.fromisoformat(occurrence)
            nouveau_brut["exceptions"] = _decaler_exceptions(
                {k: v for k, v in (nouveau_brut.get("exceptions")
                                   or {}).items() if k > occurrence}, ecart)
            nouveau_brut.update({k: v for k, v in brut.items()
                                 if k != "id"})
            if not brut.get("debut"):
                anchor = _lire_debut(existant["debut"],
                                     existant["journee_entiere"])
                jour = date.fromisoformat(occurrence)
                nouveau_brut["debut"] = datetime.combine(
                    jour, anchor.timetz()).isoformat(timespec="seconds") \
                    if isinstance(anchor, datetime) else jour.isoformat()
            element = valider_element(nouveau_brut,
                                      reglages["rappels_defaut"])
            elements.append(element)
            self.retour["cree"] = element["id"]
            return element
        return self._modifier(changement)

    def restaurer(self, retour):
        """Annuler juste après : remet l'élément d'avant, retire celui
        que le changement avait créé."""
        if not isinstance(retour, dict):
            raise ErreurAgenda("rien à annuler")
        avant = valider_element(retour["avant"]) if retour.get("avant") \
            else None

        def changement(magasin):
            touches = {retour.get("cree"), (avant or {}).get("id")} - {None}
            magasin["elements"][:] = [e for e in magasin["elements"]
                                      if e["id"] not in touches]
            if avant:
                magasin["elements"].append(avant)
            return True
        return self._modifier(changement)

    def supprimer(self, element_id, occurrence=None, portee="tous"):
        self.reprendre_anciens()
        if portee not in PORTEES:
            raise ErreurAgenda("portée inconnue")

        def changement(magasin):
            elements = magasin["elements"]
            existant = next((e for e in elements if e["id"] == element_id),
                            None)
            if existant is None:
                raise ErreurAgenda("élément inconnu")
            if not existant.get("repetition") or portee == "tous" \
                    or not occurrence or (
                        portee == "suivants"
                        and occurrence <= existant["debut"][:10]):
                elements.remove(existant)
                return True
            if portee == "un":
                existant.setdefault("exceptions", {})[occurrence] = \
                    {"annule": True}
                return True
            veille = (date.fromisoformat(occurrence)
                      - timedelta(days=1)).isoformat()
            existant["repetition"] = {
                "frequence": existant["repetition"]["frequence"],
                "fin": veille,
                "intervalle": existant["repetition"].get("intervalle", 1)}
            existant["exceptions"] = {
                k: v for k, v in (existant.get("exceptions") or {}).items()
                if k < occurrence}
            return True
        return self._modifier(changement)

    def pas_besoin(self, element_id, occurrence, sorte):
        """« Pas besoin » sur une échéance document : elle ne revient
        plus pour ce rendez-vous (le rendez-vous lui-même ne bouge pas)."""
        if sorte not in SORTES_DOCUMENT:
            raise ErreurAgenda("document inconnu")
        cle = f"{element_id}|{occurrence}|{sorte}"

        def changement(magasin):
            ignores = magasin.setdefault("documents_ignores", [])
            if cle not in ignores:
                ignores.append(cle)
            return True
        return self._modifier(changement)

    def rythme_refuser(self, titre):
        """Refus de la proposition de rythme : plus jamais ce titre."""
        def changement(magasin):
            magasin.setdefault("rythmes", {})[_cle_titre(titre)] = {
                "etat": "refuse", "titre": str(titre)}
            return True
        return self._modifier(changement)

    def du_jour_et_semaine(self, maintenant=None):
        """Point du matin : rendez-vous du jour, retards, échéances de la
        semaine (lundi–dimanche)."""
        maintenant = maintenant or maintenant_local()
        lundi = maintenant.date() - timedelta(days=maintenant.weekday())
        debut = datetime.combine(lundi - timedelta(days=370),
                                 heure(0, 0)).astimezone()
        fin = datetime.combine(lundi + timedelta(days=7),
                               heure(0, 0)).astimezone()
        occurrences = self.lister(debut.isoformat(), fin.isoformat(),
                                  maintenant)
        aujourdhui = maintenant.date().isoformat()
        jour, retards, semaine = [], [], []
        for o in occurrences:
            if o["statut"] != "a_faire" or o["statut_affiche"] == "Fait":
                continue
            jour_occ = o["debut"][:10]
            ligne = o["titre"]
            if not o["journee_entiere"]:
                ligne = f"{o['debut'][11:16]} {ligne}"
            if o["client"]:
                ligne += f" ({o['client']})"
            if o["en_retard"]:
                retards.append(f"{jour_occ} {ligne}")
            elif jour_occ == aujourdhui:
                jour.append(ligne)
            elif lundi.isoformat() <= jour_occ \
                    and o["genre"] == "echeance":
                semaine.append(f"{jour_occ} {ligne}")
        def borner(lignes):
            reste = len(lignes) - 15
            return lignes[:15] + ([f"… et {reste} de plus"]
                                  if reste > 0 else [])
        return {"jour": borner(jour), "retards": borner(retards[::-1]),
                "semaine": borner(semaine)}


# ── propositions de SAM : carte numérotée, rien avant le clic ──────────────

def _dossier_propositions(dossier):
    return os.path.join(dossier, "agenda", "propositions")


def _purger_propositions(dossier):
    """Les cartes de plus de 30 jours ne servent plus."""
    racine = _dossier_propositions(dossier)
    try:
        noms = os.listdir(racine)
    except OSError:
        return
    for nom in noms:
        chemin = os.path.join(racine, nom)
        try:
            if time.time() - os.path.getmtime(chemin) > 30 * 86400:
                os.unlink(chemin)
        except OSError:
            continue


# Ce que SAM peut remplir ; date, identifiant et statut viennent du code.
CHAMPS_SAM = ("genre", "titre", "lieu", "client", "priorite", "important",
              "note", "document", "duree_minutes", "rappels", "repetition",
              "type_rdv", "rapport_demande")


def _champs_sam(brut):
    if not isinstance(brut, dict):
        raise ErreurAgenda("proposition illisible")
    return {k: v for k, v in brut.items()
            if k in CHAMPS_SAM and v is not None}


def _numero_proposition(dossier):
    alphabet = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
    for _ in range(50):
        numero = "".join(secrets.choice(alphabet) for _ in range(6))
        if not os.path.exists(os.path.join(
                _dossier_propositions(dossier), numero + ".json")):
            return numero
    raise ErreurAgenda("proposition impossible, réessaie")


def _libelle_rythme(element):
    repetition = element.get("repetition")
    if not repetition:
        return ""
    jour = JOURS_FR[date.fromisoformat(element["debut"][:10]).weekday()]
    if repetition["frequence"] == "semaine":
        intervalle = repetition.get("intervalle", 1)
        if intervalle == 1:
            return f"chaque {jour}"
        if intervalle == 2:
            return f"un {jour} sur deux"
        return f"un {jour} toutes les {intervalle} semaines"
    return {"jour": "chaque jour", "mois": "chaque mois",
            "annee": "chaque année"}[repetition["frequence"]]


def _prochaines_dates(element, nombre=3):
    debut = _lire_debut(element["debut"], element["journee_entiere"])
    repetition = element.get("repetition")
    dates = []
    for k in range(nombre):
        quand = _occurrence_suivante(
            debut, k, repetition["frequence"],
            repetition.get("intervalle", 1)) if repetition else debut
        dates.append(date_complete_fr(quand, element["journee_entiere"]))
    return dates


def _rythme_texte(texte, maintenant):
    """« chaque mardi à 10 h », « un samedi sur deux à partir du
    9 janvier » → (champs de début, répétition) calculés par le code.
    Sans samedi de départ connu : DateFloue, SAM demande. Rend None si
    le texte n'est pas un rythme."""
    bas = " ".join(_sans_accents(str(texte)).split())
    jours = "|".join(JOURS_FR)
    m = re.fullmatch(rf"(?:chaque|tous les)\s+({jours})s?\b\s*(.*)", bas)
    if m:
        jour, reste = m.group(1), m.group(2).strip()
        champs = debut_depuis_texte(f"{jour} {reste}".strip(), maintenant)
        return champs, {"frequence": "semaine", "fin": "", "intervalle": 1}
    m = re.fullmatch(rf"(?:un|une)\s+({jours})\s+sur\s+deux\b\s*(.*)", bas)
    if m:
        jour, reste = m.group(1), m.group(2).strip()
        depart = re.search(
            r"(?:a partir (?:du|de|des)|des le|debut le|premier le)\s+(.+)$",
            reste)
        if not depart:
            # Quel samedi commencer ? Le code ne devine pas la semaine.
            ecart = (JOURS_FR.index(jour) - maintenant.weekday()) % 7
            premier = maintenant.date() + timedelta(days=ecart or 7)
            raise DateFloue(
                f"un {jour} sur deux, d'accord — mais quel {jour} "
                f"commencer : le {date_complete_fr(premier)} ou le "
                f"{date_complete_fr(premier + timedelta(days=7))} ?")
        texte_depart = depart.group(1)
        if not re.search(r"\d\s*(?:h|:)|\bmidi\b", texte_depart):
            # « un samedi sur deux à 10 h à partir du 9 » : garder l'heure.
            texte_depart += " " + reste[:depart.start()].strip()
        champs = debut_depuis_texte(texte_depart.strip(), maintenant)
        debut_jour = date.fromisoformat(champs["debut"][:10])
        if JOURS_FR[debut_jour.weekday()] != jour:
            raise DateFloue(
                f"le {date_complete_fr(debut_jour)} n'est pas un {jour} : "
                f"quel {jour} commencer ?")
        return champs, {"frequence": "semaine", "fin": "", "intervalle": 2}
    return None


def proposer(dossier, brut, maintenant=None):
    """SAM propose ; le code calcule la date et garde la carte. Rend le
    numéro court à recopier dans la carte du chat."""
    maintenant = maintenant or maintenant_local()
    if not isinstance(brut, dict):
        raise ErreurAgenda("proposition illisible")
    action = brut.get("action") or "ajouter"
    agenda = Agenda(dossier)
    agenda.reprendre_anciens()
    reglages = lire_reglages_alertes(dossier)
    carte = {"action": action, "cree": maintenant.isoformat(
        timespec="seconds")}
    if action in ("ajouter", "modifier", "reporter"):
        changes = _champs_sam(brut.get("element") or {})
        cible = None
        if action != "ajouter":
            cible = _trouver(agenda, brut)
            _viser(agenda, cible, brut, carte, maintenant)
        if brut.get("quand_texte"):
            rythme = _rythme_texte(str(brut["quand_texte"]), maintenant) \
                if not cible else None
            if rythme:
                champs, repetition = rythme
                changes.update(champs)
                changes["repetition"] = repetition
            else:
                changes.update(debut_depuis_texte(
                    str(brut["quand_texte"]), maintenant,
                    carte["visee"] if cible else None))
        elif action != "modifier":
            raise DateFloue("quel jour, et à quelle heure ?")
        if cible:
            if not changes:
                raise ErreurAgenda("qu'est-ce qui change exactement ?")
            # Montré en entier, mais seuls les champs changés sont gardés :
            # client, lieu, note et rappels ne sont jamais effacés.
            element = valider_element(changes, reglages["rappels_defaut"],
                                      carte.pop("visee"))
            carte["changements"] = dict(changes, id=cible["id"])
        else:
            element = valider_element(changes, reglages["rappels_defaut"])
            element.pop("id", None)
        carte["element"] = element
        carte["date_complete"] = date_complete_fr(
            element["debut"], element["journee_entiere"])
        # Lot 18-4 B : la carte montre le rythme et les 3 prochaines
        # dates, le type et le rapport demandé — calculés par le code.
        carte["rythme"] = _libelle_rythme(element)
        carte["prochaines_dates"] = _prochaines_dates(element) \
            if element.get("repetition") else []
        details = ""
        if element.get("type_rdv") in ("intervention", "visite"):
            details += " — " + ("Intervention"
                                if element["type_rdv"] == "intervention"
                                else "Visite")
            if element.get("rapport_demande"):
                details += ", rapport demandé"
        if carte["rythme"]:
            details += f" — {carte['rythme']}"
        carte["resume"] = (
            ("Ajouter" if action == "ajouter" else
             "Reporter" if action == "reporter" else "Modifier")
            + f" : {element['titre']} — {carte['date_complete']}"
            + details
            + (_texte_portee(cible, carte["portee"]) if cible else ""))
    elif action == "supprimer":
        cible = _trouver(agenda, brut)
        carte["element_id"] = cible["id"]
        _viser(agenda, cible, brut, carte, maintenant)
        visee = carte.pop("visee")
        carte["date_complete"] = date_complete_fr(
            visee["debut"], visee["journee_entiere"])
        carte["resume"] = (f"Supprimer : {cible['titre']} — "
                           f"{carte['date_complete']}"
                           + _texte_portee(cible, carte["portee"]))
    elif action == "note":
        note = brut.get("note") or {}
        titre = _texte(note.get("titre"), TITRE_MAX, "titre", True)
        carte["note"] = {
            "titre": titre,
            "texte": _texte(note.get("texte"), 100000, "texte"),
            "etiquettes": note.get("etiquettes") or [],
            "client": _texte(note.get("client"), 200, "client"),
        }
        carte["resume"] = f"Nouvelle note : {titre}"
        carte["date_complete"] = ""
    elif action == "elements":
        elements = []
        for e in (brut.get("elements") or [])[:50]:
            champs = _champs_sam(e)
            champs.update(debut_depuis_texte(
                str(e.get("quand_texte") or ""), maintenant))
            element = valider_element(champs, reglages["rappels_defaut"])
            element.pop("id", None)
            elements.append(element)
        if not elements:
            raise ErreurAgenda("aucun élément à proposer")
        carte["elements"] = elements
        carte["resume"] = "Ajouter : " + " ; ".join(
            f"{e['titre']} — {date_complete_fr(e['debut'], e['journee_entiere'])}"
            for e in elements)
        carte["date_complete"] = ""
    else:
        raise ErreurAgenda("action inconnue")
    _purger_propositions(dossier)
    numero = _numero_proposition(dossier)
    carte["numero"] = numero
    os.makedirs(_dossier_propositions(dossier), exist_ok=True)
    ecrire_json_atomique(
        os.path.join(_dossier_propositions(dossier), numero + ".json"),
        carte)
    return {"numero": numero, "resume": carte["resume"],
            "date_complete": carte["date_complete"],
            "carte": f':::carte\n{{"type":"agenda","proposition":"{numero}"}}'
                     "\n:::"}


def _viser(agenda, cible, brut, carte, maintenant):
    """Occurrence visée d'une série : la prochaine, pas la première."""
    carte["occurrence"] = agenda.prochaine_occurrence(cible, maintenant)
    portee = brut.get("portee")
    carte["portee"] = portee if cible.get("repetition") \
        and portee in PORTEES else (
            "un" if cible.get("repetition") else "tous")
    visee = dict(cible)
    if cible.get("repetition"):
        jour = date.fromisoformat(carte["occurrence"])
        debut = datetime.combine(jour, heure(0, 0)).astimezone()
        for o in occurrences_element(cible, debut - timedelta(days=400),
                                     debut + timedelta(days=400)):
            if o["occurrence"] == carte["occurrence"]:
                visee.update(debut=o["debut"],
                             journee_entiere=o["journee_entiere"],
                             repetition=None)
    carte["visee"] = visee
    carte["avant"] = f"{cible['titre']} — " + date_complete_fr(
        visee["debut"], visee["journee_entiere"])


def _texte_portee(cible, portee):
    if not cible or not cible.get("repetition"):
        return ""
    return {"un": " (celui-ci seulement)",
            "suivants": " (celui-ci et les suivants)",
            "tous": " (toute la répétition)"}[portee]


def _decaler_exceptions(exceptions, ecart):
    """Série décalée : ses exceptions (faites, annulées) suivent."""
    return {(date.fromisoformat(k) + ecart).isoformat(): v
            for k, v in (exceptions or {}).items()}


def _trouver(agenda, brut):
    elements = agenda.elements()
    if brut.get("element_id"):
        for e in elements:
            if e["id"] == brut["element_id"]:
                return e
        raise ErreurAgenda("élément introuvable dans l'agenda")
    titre = _sans_accents(str(brut.get("titre") or ""))
    trouves = [e for e in elements
               if titre and titre in _sans_accents(e["titre"])
               and e["statut"] == "a_faire"]
    if not trouves:
        raise ErreurAgenda("je ne trouve pas cet élément dans l'agenda")
    if len(trouves) > 1:
        raise ErreurAgenda(
            "plusieurs éléments portent ce titre : précise lequel")
    return trouves[0]


def lire_proposition(dossier, numero):
    if not re.fullmatch(r"[A-Z0-9]{6}", numero or ""):
        raise ErreurAgenda("proposition introuvable")
    carte = _lire_json_doux(os.path.join(
        _dossier_propositions(dossier), numero + ".json"))
    if not isinstance(carte, dict):
        raise ErreurAgenda("Proposition trop ancienne : redemande à SAM.")
    return carte


def appliquer_proposition(dossier, numero, corrections=None):
    """Après le clic seulement : la preuve d'accord est écrite par Go
    (agenda/accords/<numéro>.json). Sans elle — Godmode compris — rien."""
    carte = lire_proposition(dossier, numero)
    if carte.get("etat"):
        raise ErreurAgenda("cette carte a déjà servi")
    chemin_accord = os.path.join(dossier, "agenda", "accords-agenda",
                                 numero + ".json")
    accord = _lire_json_doux(chemin_accord)
    if not isinstance(accord, dict):
        raise ErreurAgenda(
            "accord manquant : clique sur la carte pour confirmer")
    try:
        os.unlink(chemin_accord)
    except OSError:
        pass
    if accord.get("action") == "annuler":
        _marquer_proposition(dossier, numero, carte, "annule")
        return {"annule": True}
    corrections = corrections or accord.get("corrections") or {}
    agenda = Agenda(dossier)
    action = carte["action"]
    if action in ("ajouter", "modifier", "reporter"):
        element = dict(carte.get("changements") or carte["element"])
        if isinstance(corrections, dict):
            element.update({k: v for k, v in corrections.items()
                            if k in ("titre", "debut", "lieu", "client",
                                     "note", "genre", "duree_minutes",
                                     "journee_entiere", "type_rdv",
                                     "rapport_demande")})
        resultat = agenda.ecrire(element, carte.get("occurrence"),
                                 carte.get("portee") or "tous")
        if agenda.retour.get("proposition_rythme"):
            resultat = {"element": resultat,
                        "proposition_rythme":
                            agenda.retour["proposition_rythme"]}
    elif action == "supprimer":
        agenda.supprimer(carte["element_id"], carte.get("occurrence"),
                         carte.get("portee") or "tous")
        resultat = {"supprime": True}
    elif action == "note":
        import notes as module_notes
        note = dict(carte["note"])
        if isinstance(corrections, dict) and corrections.get("titre"):
            note["titre"] = corrections["titre"]
        resultat = module_notes.Notes(dossier).ecrire(note)
    elif action == "elements":
        resultat = [agenda.ecrire(e) for e in carte["elements"]]
    else:
        raise ErreurAgenda("action inconnue")
    _marquer_proposition(dossier, numero, carte, "fait")
    return {"ok": True, "resultat": resultat}


def _marquer_proposition(dossier, numero, carte, etat):
    """Gardée avec son état : la conversation rouverte montre « C'est
    fait », et une carte ne sert qu'une fois."""
    ecrire_json_atomique(
        os.path.join(_dossier_propositions(dossier), numero + ".json"),
        dict(carte, etat=etat))


def _preuve_ecran(dossier):
    """Vrai si l'appel vient de l'écran (clé de l'appli, suppression.py)."""
    try:
        import suppression
        return suppression.suppression_autorisee(dossier)
    except Exception:  # noqa
        return False


# ── ligne de commande (écran via Go, SAM pour proposer/lire) ───────────────

def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa
        pass
    analyseur = argparse.ArgumentParser(description="Agenda MarexGen")
    analyseur.add_argument("commande")
    analyseur.add_argument("--dossier", default=None)
    args = analyseur.parse_args(argv)
    dossier = args.dossier or dossier_donnees()
    brut = {}
    if not sys.stdin.isatty():
        try:
            texte = lire_entree()
            brut = json.loads(texte) if texte.strip() else {}
            if not isinstance(brut, dict):
                raise ValueError("objet attendu")
        except ValueError:
            print(json.dumps({"erreur": "données illisibles"},
                             ensure_ascii=False))
            return 2
    agenda = Agenda(dossier)
    try:
        if args.commande == "lister":
            occurrences = agenda.lister(brut.get("debut"), brut.get("fin"))
            sortie = {"occurrences": occurrences,
                      "rappels_defaut": lire_reglages_alertes(
                          dossier)["rappels_defaut"],
                      "clients": agenda.clients(),
                      "documents": agenda.documents_lies()}
        elif args.commande == "ecrire":
            if not _preuve_ecran(dossier):
                raise ErreurAgenda(
                    "écriture réservée à l'écran : propose une carte")
            sortie = {"element": agenda.ecrire(
                brut.get("element") or {}, brut.get("occurrence"),
                brut.get("portee") or "tous")}
            sortie["retour"] = agenda.retour
        elif args.commande == "restaurer":
            if not _preuve_ecran(dossier):
                raise ErreurAgenda("réservé à l'écran")
            agenda.restaurer(brut.get("retour"))
            sortie = {"restaure": True}
        elif args.commande == "supprimer":
            if not _preuve_ecran(dossier):
                raise ErreurAgenda(
                    "suppression réservée à l'écran ou à la carte d'accord")
            agenda.supprimer(str(brut.get("id") or ""),
                             brut.get("occurrence"),
                             brut.get("portee") or "tous")
            sortie = {"supprime": True}
        elif args.commande == "proposer":
            sortie = proposer(dossier, brut)
        elif args.commande == "appliquer-proposition":
            sortie = appliquer_proposition(
                dossier, str(brut.get("numero") or ""),
                brut.get("corrections"))
        elif args.commande == "pas-besoin":
            if not _preuve_ecran(dossier):
                raise ErreurAgenda("réservé à l'écran")
            agenda.pas_besoin(str(brut.get("element_id") or ""),
                              str(brut.get("occurrence") or ""),
                              str(brut.get("sorte") or ""))
            sortie = {"pas_besoin": True}
        elif args.commande == "rythme-refuser":
            if not _preuve_ecran(dossier):
                raise ErreurAgenda("réservé à l'écran")
            agenda.rythme_refuser(str(brut.get("titre") or ""))
            sortie = {"refuse": True}
        elif args.commande == "point-matin":
            sortie = agenda.du_jour_et_semaine()
        else:
            raise ErreurAgenda(f"commande inconnue : {args.commande}")
    except ErreurAgenda as e:
        print(json.dumps({"erreur": str(e)}, ensure_ascii=False))
        return 0
    except OSError as e:
        print(json.dumps({"erreur": f"fichier occupé, réessaie : {e}"},
                         ensure_ascii=False))
        return 0
    print(json.dumps(sortie, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
