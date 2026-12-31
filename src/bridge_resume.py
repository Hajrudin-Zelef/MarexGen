"""Résumé du matin (lot 9).

Au premier moment où le pont est connecté et libre après 6 h, une fois par
jour : le pont ouvre une session dédiée et demande à l'agent un résumé
court, À PARTIR DES DONNÉES CI-DESSOUS (tâches, activité de la veille,
alertes, état du PC, rappels du jour). L'agent n'exécute aucun code pendant
ce tour (garde dans bridge.py) : il lit seulement ce message.

Tout est lecture seule ; un fichier absent ou abîmé donne « aucune donnée »,
jamais une exception.
"""

import json
import os
import re
from datetime import datetime, timedelta

HEURE_RESUME = 6
FICHIER_ETAT = "resume-matin.json"
TITRE_MAX = 100
ACTIVITE_MAX = 10


def jour_de(maintenant):
    return maintenant.strftime("%Y-%m-%d")


def deja_fait(dossier_app, maintenant):
    try:
        with open(os.path.join(dossier_app, FICHIER_ETAT), encoding="utf-8") as f:
            return json.load(f).get("jour") == jour_de(maintenant)
    except (OSError, ValueError, AttributeError):
        return False


def doit_lancer(dossier_app, maintenant):
    return maintenant.hour >= HEURE_RESUME and not deja_fait(dossier_app, maintenant)


def marquer_fait(dossier_app, maintenant):
    """Écrit le jour AVANT le tour : un résumé qui plante ne se relance pas
    toutes les minutes. Écriture atomique."""
    os.makedirs(dossier_app, exist_ok=True)
    chemin = os.path.join(dossier_app, FICHIER_ETAT)
    tmp = chemin + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"jour": jour_de(maintenant)}, f)
    os.replace(tmp, chemin)


def _lignes_json(chemin):
    try:
        with open(chemin, encoding="utf-8", errors="replace") as f:
            for ligne in f:
                ligne = ligne.strip()
                if not ligne:
                    continue
                try:
                    objet = json.loads(ligne)
                except ValueError:
                    continue
                if isinstance(objet, dict):
                    yield objet
    except OSError:
        return


def resume_activite(dossier_systeme, jour):
    """Minutes passées par fenêtre au premier plan ce jour-là (1 ligne
    d'activité = 1 minute), les ACTIVITE_MAX plus longues."""
    compte = {}
    for a in _lignes_json(os.path.join(dossier_systeme, "activite", f"{jour}.jsonl")):
        titre = str(a.get("titre") or "").strip()[:TITRE_MAX]
        processus = str(a.get("processus") or "").strip()
        if not titre:
            continue
        cle = (processus, titre)
        compte[cle] = compte.get(cle, 0) + 1
    tri = sorted(compte.items(), key=lambda e: (-e[1], e[0]))
    return [(p, t, m) for (p, t), m in tri[:ACTIVITE_MAX]]


def alertes_recentes(dossier_systeme, maintenant):
    limite = jour_de(maintenant - timedelta(days=1))
    alertes = []
    for a in _lignes_json(os.path.join(dossier_systeme, "alertes.jsonl")):
        if str(a.get("jour") or "") >= limite:
            alertes.append(f"{a.get('titre', '')} : {a.get('corps', '')}".strip(" :"))
    return alertes[-10:]


def etat_pc(dossier_systeme):
    try:
        with open(os.path.join(dossier_systeme, "instantane.json"), encoding="utf-8") as f:
            inst = json.load(f)
    except (OSError, ValueError):
        return []
    if not isinstance(inst, dict):
        return []
    lignes = []
    machine = inst.get("machine") if isinstance(inst.get("machine"), dict) else {}
    if machine.get("allume_depuis"):
        lignes.append(f"PC allumé depuis {machine['allume_depuis']}")
    if machine.get("ram_libre_pourcent") is not None:
        lignes.append(f"mémoire libre : {machine['ram_libre_pourcent']} %")
    disques = inst.get("disques")
    if isinstance(disques, list):
        for d in disques:
            if isinstance(d, dict):
                try:
                    lignes.append(_ligne_disque(d))
                except Exception:       # noqa : disque mal formé → ignoré
                    continue
    return lignes


def _ligne_disque(d):
    """« 1.9 Go libres (96.9 %) » a été lu comme « très chargé » : on dit
    explicitement libre ET occupé, et la taille totale si elle est connue."""
    ligne = f"disque {d.get('lecteur', '?')} : {d.get('libre_go', '?')} Go libres"
    total = d.get("total_go")
    if isinstance(total, (int, float)) and not isinstance(total, bool) and total > 0:
        ligne += f" sur {total} Go"
    libre = d.get("libre_pourcent")
    if isinstance(libre, (int, float)) and not isinstance(libre, bool) and 0 <= libre <= 100:
        ligne += f" ({libre} % libre, {round(100 - libre, 1)} % occupé)"
    return ligne


def _liste_textes(valeur):
    """Liste de textes propre ; une entrée absente ou tordue est ignorée."""
    if not isinstance(valeur, (list, tuple)):
        return []
    sortie = []
    for element in valeur:
        if isinstance(element, str):
            texte = element.strip()
            if texte:
                sortie.append(texte)
    return sortie


def _taches_textes(taches):
    if not isinstance(taches, (list, tuple)):
        return []
    sortie = []
    for t in taches:
        if isinstance(t, dict):
            texte = t.get("texte")
        elif isinstance(t, str):
            texte = t
        else:
            texte = None
        if isinstance(texte, str) and texte.strip():
            sortie.append(texte.strip())
    return sortie


def donnees_du_jour(maintenant, taches, dossier_app, rappels=None,
                    point_agenda=None):
    """Données du résumé du matin pour l'écran (lecture seule, sans modèle).

    Mêmes sources que construire_message ; une source absente ou abîmée
    donne une liste vide, jamais une exception."""
    systeme = os.path.join(str(dossier_app), "systeme")
    point = point_agenda if isinstance(point_agenda, dict) else {}
    try:
        alertes = _liste_textes(alertes_recentes(systeme, maintenant))
    except Exception:               # noqa : fichier abîmé → liste vide
        alertes = []
    try:
        pc = _liste_textes(etat_pc(systeme))
    except Exception:               # noqa : fichier abîmé → liste vide
        pc = []
    return {
        "date": jour_de(maintenant),
        "rendez_vous": _liste_textes(point.get("jour")),
        "taches": _taches_textes(taches),
        "retards": _liste_textes(point.get("retards")),
        "semaine": _liste_textes(point.get("semaine")),
        "rappels": _liste_textes(rappels),
        "alertes": alertes,
        "pc": pc,
    }


def page_resume(session):
    """Vue JSON d'un résumé du matin pour l'écran (sans changer la session)."""
    if not isinstance(session, dict):
        return None
    titre = str(session.get("titre") or "")
    donnees_brutes = session.get("resume_donnees")
    donnees = dict(donnees_brutes) if isinstance(donnees_brutes, dict) else None
    reponse = ""
    historique = session.get("historique")
    if isinstance(historique, list):
        for entree in historique:
            if isinstance(entree, dict):
                agent = entree.get("agent")
                if isinstance(agent, str) and agent.strip():
                    reponse = agent.strip()
                    break
    if not reponse:
        messages = session.get("messages")
        if isinstance(messages, list):
            for message in messages:
                if not isinstance(message, dict):
                    continue
                if message.get("role") != "assistant":
                    continue
                contenu = message.get("content")
                if isinstance(contenu, str) and contenu.strip():
                    reponse = contenu.strip()
                    break
    # Ancien résumé : ni données ni priorité à part, son texte reste entier.
    priorite, texte = separer_priorite(reponse) if donnees is not None \
        else ("", reponse)
    date = ""
    if donnees and isinstance(donnees.get("date"), str) \
            and len(donnees["date"]) >= 10:
        date = donnees["date"][:10]
    if not date:
        date = date_du_titre(titre) or str(session.get("modifié") or "")[:10]
    return {
        "id": str(session.get("id") or ""),
        "titre": titre or "Résumé du matin",
        "date": date,
        "priorite": priorite,
        "texte": texte,
        "donnees": donnees,
    }


# SAM met souvent un émoji ou du gras autour du mot.
_RE_PRIORITE = re.compile(r"^\W*PRIORIT(?:É|E\u0301?)\b[^\w:]*:\s*(.+)$", re.IGNORECASE)


def separer_priorite(reponse):
    """Sépare la ligne « PRIORITÉ : … » (parmi les trois premières) du reste."""
    lignes = str(reponse or "").strip().splitlines()
    pleines = [i for i, ligne in enumerate(lignes) if ligne.strip()][:3]
    for i in pleines:
        m = _RE_PRIORITE.match(lignes[i].strip())
        priorite = m.group(1).strip(" *_") if m else ""
        if priorite:
            return priorite, "\n".join(lignes[:i] + lignes[i + 1:]).strip()
    return "", "\n".join(lignes)


def date_du_titre(titre):
    m = re.search(r"Résumé du matin\s*—\s*(\d{2})/(\d{2})/(\d{4})",
                  str(titre or ""))
    if not m:
        return ""
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"


def construire_message(maintenant, taches, dossier_app, rappels=None,
                       point_agenda=None):
    """Message du tour « résumé du matin » (en français, données incluses)."""
    systeme = os.path.join(dossier_app, "systeme")
    hier = jour_de(maintenant - timedelta(days=1))
    parties = [
        f"RÉSUMÉ DU MATIN — {maintenant.strftime('%d/%m/%Y %H:%M')}.",
        "Commence par la TOUTE PREMIÈRE ligne « PRIORITÉ : <une phrase courte> ». "
        "Puis fais mon résumé du matin, en français facile et COURT (12 lignes max) : "
        "1) mes tâches à faire, les plus importantes d'abord ; "
        "2) le travail qui n'est peut-être pas fini d'après les fenêtres d'hier "
        "(dis bien que c'est une supposition) ; "
        "3) les alertes et l'état du PC ; 4) les rendez-vous du jour, "
        "les retards et les échéances de la semaine ; "
        "5) une priorité conseillée pour la journée. "
        "Réponds seulement avec les données ci-dessous : n'exécute aucun code, ne lance "
        "aucune commande, ne modifie rien. Si une rubrique est vide, dis-le en une ligne.",
        "",
        "TÂCHES À FAIRE :",
    ]
    parties += [f"- {t['texte']}" for t in taches] or ["(aucune)"]
    parties += ["", f"FENÊTRES LES PLUS UTILISÉES HIER ({hier}, en minutes) :"]
    activite = resume_activite(systeme, hier)
    parties += [f"- {m} min : {t}" + (f" ({p})" if p else "") for p, t, m in activite] \
        or ["(aucune donnée d'activité)"]
    parties += ["", "ALERTES DES DERNIÈRES 24 H :"]
    parties += [f"- {a}" for a in alertes_recentes(systeme, maintenant)] or ["(aucune)"]
    parties += ["", "ÉTAT DU PC :"]
    parties += [f"- {l}" for l in etat_pc(systeme)] or ["(pas de relevé)"]
    parties += ["", "RAPPELS DU JOUR :"]
    parties += [f"- {r}" for r in (rappels or [])] or ["(aucun)"]
    # Lot 18-4 A : point du matin de l'agenda, dans le même résumé.
    point = point_agenda or {}
    parties += ["", "RENDEZ-VOUS DU JOUR :"]
    parties += [f"- {r}" for r in point.get("jour") or []] or ["(aucun)"]
    parties += ["", "EN RETARD :"]
    parties += [f"- {r}" for r in point.get("retards") or []] or ["(aucun)"]
    parties += ["", "ÉCHÉANCES DE LA SEMAINE :"]
    parties += [f"- {r}" for r in point.get("semaine") or []] or ["(aucune)"]
    oubli = phrase_liens_oublies(dossier_app, maintenant)
    if oubli:
        parties += ["", "LIENS DU JOUR (phrase déjà écrite, recopie-la "
                    "telle quelle dans ton résumé) :", oubli]
    return "\n".join(parties)


def phrase_liens_oublies(dossier_app, maintenant):
    """Oubli de la veille : une phrase écrite par le code, sans modèle.
    Rien si tout est envoyé ou si l'oubli ne date pas d'avant aujourd'hui."""
    try:
        import liens_jour
        jours, articles, detail = liens_jour.reste_a_envoyer(dossier_app)
    except Exception:       # noqa : fichier abîmé → résumé sans liens
        return ""
    hier = jour_de(maintenant - timedelta(days=1))
    anciens = [(j, n) for j, n in detail if j <= hier]
    if not anciens:
        return ""
    total = sum(n for _, n in anciens)
    mot_jour = "jour" if len(anciens) == 1 else "jours"
    mot_article = "article" if total == 1 else "articles"
    return (f"Tu as encore {len(anciens)} {mot_jour} de liens à envoyer "
            f"({total} {mot_article}), dont ceux d'hier ou avant : "
            "Actualités > Liens du jour.")


def maintenant_local():
    return datetime.now().astimezone()
