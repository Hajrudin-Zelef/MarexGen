"""Paramètres persistants du pont MarexGen (validation type Cetas Lite).

Un seul objet JSON dans ``data/parametres.json``. Validation par listes
blanches et bornes : toute clé inconnue est ignorée, toute valeur hors liste
retombe sur son défaut. Écriture atomique (``.tmp`` puis ``os.replace``) avec
les mêmes retries que ``bridge_sessions`` (verrous transitoires Windows).
"""

import json
import math
import os
import time

import bridge_alias
import bridge_fournisseurs

CHEMIN_DEFAUT = os.path.join("data", "parametres.json")

THEMES = ("clair", "sombre")
PALETTES = (
    "bleu", "violet", "vert", "vert_pur", "vert_sauge", "bleu_ocean", "jaune_or", "rouge",
)
MODES_AGENT = ("agent", "chat")
MODES_AUDIO = ("dictee", "vocal")
PERMISSIONS = ("auto", "lecture", "ecriture")
NAVIGATEURS = ("chromium", "chrome", "edge")

CLES = (
    "theme",
    "palette",
    "modele_prioritaire",
    "web_defaut",
    "mode_agent",
    "mode_audio",
    "permission",
    "skills_actifs",
    "navigateur",
    "prompt_compact",
    "resume_matin",
    "corpus_dossier",
    "executions_max",
    "duree_max_tour",
    "lignes_apercu",
    "moteurs",
    "cache_actif",
    "cache_dossier",
    "choix_actifs",
    "prenom_accueil",
    "fond_halo",
    "navigateur_direct",
    "voix_nom",
    "voix_vitesse",
    "voix_auto",
    "voix_continuer",
    "meta_ouverte",
    "raisonnement",
    "page_sans_fenetre",
    "relais_modele",
    "modele_documents",
    "office_fichier_ouvert",
    "filee_dossier",
    "filee_confirme",
    "fournisseurs",
    "samagent",
    "recherche_spontanee",
    "classeur_actif",
    "auto_migration_faite",
)

RELAIS_MODES = ("relais", "arret")

# Retries du replace : mêmes valeurs que bridge_sessions (WinError 5 transitoire).
RETRY_REPLACE = 4
RETRY_PAUSE = 0.1

LONGUEUR_MAX_LABEL = 120
LONGUEUR_MAX_CHEMIN = 1000
MAX_SKILLS = 50


# Lot 14b : les 9 moteurs de recherche, ordre canonique (nws d'abord).
MOTEURS_CONNUS = ("nws", "tavily", "exa", "brave", "you", "parallel",
                  "oxylabs", "searxng", "jina")


def _moteurs_defauts():
    urls = {"nws": "https://nws.neva-ci.pro"}
    return [{"nom": n, "actif": n == "nws", "url": urls.get(n, "")}
            for n in MOTEURS_CONNUS]


def _moteurs(brut, defauts):
    """Liste moteurs validée ; première lecture : migration nws_actif/nws_url
    (source unique ensuite — jamais deux réglages qui se contredisent)."""
    v = brut.get("moteurs")
    if isinstance(v, list):
        sortie, vus = [], set()
        for e in v:
            if not isinstance(e, dict):
                continue
            nom = e.get("nom")
            if nom in MOTEURS_CONNUS and nom not in vus:
                vus.add(nom)
                sortie.append({
                    "nom": nom,
                    "actif": bool(e.get("actif")),
                    "url": str(e.get("url") or "").strip()[:LONGUEUR_MAX_CHEMIN],
                })
        for d in defauts["moteurs"]:
            if d["nom"] not in vus:
                sortie.append(dict(d))
        return sortie
    liste = [dict(d) for d in defauts["moteurs"]]
    if isinstance(brut.get("nws_actif"), bool):
        liste[0]["actif"] = brut["nws_actif"]
    url = str(brut.get("nws_url") or "").strip()[:LONGUEUR_MAX_CHEMIN]
    if url:
        liste[0]["url"] = url
    return liste


def _prenom_accueil(valeur, defaut):
    """Lot 14f : prénom affiché à l'accueil — texte 30 max, défaut vide
    (« Bonjour » seul). L'ancienne clé « prenom » (ancien défaut) est
    ignorée : réglage local, jamais envoyé au modèle."""
    if valeur is None:
        return defaut
    if not isinstance(valeur, str):
        return defaut
    return valeur.strip()[:30]


def _voix_nom(valeur):
    """Lot 14l : nom de la voix choisie (200 max, "" = automatique)."""
    if not isinstance(valeur, str):
        return ""
    return valeur.strip()[:200]


def _voix_vitesse(valeur):
    """Lot 14l : vitesse 0.7 à 1.5, valeur finie ; sinon défaut 1.0."""
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
        return 1.0
    vitesse = float(valeur)
    if not math.isfinite(vitesse):
        return 1.0
    return max(0.7, min(1.5, vitesse))


def _raisonnement(valeur):
    """Lot 14m : {"Fournisseur|label": bool}, 100 entrées au plus."""
    if not isinstance(valeur, dict):
        return {}
    sortie = {}
    for cle, v in valeur.items():
        if len(sortie) >= 100:
            break
        if not isinstance(cle, str) or not isinstance(v, bool):
            continue
        nom = cle.strip()[:200]
        if not nom:
            continue
        sortie[nom] = v
    return sortie


def _fournisseurs(brut):
    """Lot 19-33 : un fichier d'avant les alias reçoit, une seule fois, les
    nouvelles listes de modèles en ligne (clés, adresses et IA du PC gardées)."""
    config = bridge_fournisseurs.valider_fournisseurs(brut.get("fournisseurs"))
    if "samagent" in brut or not isinstance(brut.get("fournisseurs"), dict):
        return config
    defauts = bridge_fournisseurs.fournisseurs_defaut()
    en_ligne = bridge_fournisseurs.CLES_COFFRE
    for fid in en_ligne:
        config[fid]["modeles"] = list(defauts[fid]["modeles"])
    # Seul un fournisseur retiré servait : ne pas laisser l'appli sans modèle.
    if not any(entree["actif"] for entree in config.values()):
        for fid in en_ligne:
            config[fid]["actif"] = True
    return config


def parametres_defaut() -> dict:
    """Valeurs par défaut, dict neuf à chaque appel (jamais partagé)."""
    return {
        "theme": "clair",
        "palette": "bleu",
        "modele_prioritaire": "",
        "web_defaut": True,
        "navigateur": "chromium",
        "prompt_compact": True,
        "mode_agent": "agent",
        "mode_audio": "dictee",
        "permission": "auto",       # lot 19-5 : Auto est le mode de départ
        "skills_actifs": [],
        "resume_matin": True,
        "corpus_dossier": "",
        "executions_max": 150,      # lot 19-5 : sécurité haute, pas un garde-fou court
        "duree_max_tour": 7200,     # lot 19-5 : 2 h par demande
        "lignes_apercu": 3,
        "moteurs": _moteurs_defauts(),
        "cache_actif": True,
        "cache_dossier": "",
        "choix_actifs": True,       # lot 14e : réponses en un clic (ligne CHOIX)
        "prenom_accueil": "",       # lot 14f : salutation de l'accueil (30 max)
        "fond_halo": True,          # lot 14f : fond avec halo de couleur
        "navigateur_direct": True,  # lot 14c : voir le navigateur de SAM en direct
        "voix_nom": "",             # lot 14l : voix choisie ("" = automatique)
        "voix_vitesse": 1.0,        # lot 14l : vitesse 0.7 à 1.5
        "voix_auto": False,         # lot 14l : lire les réponses (défaut non)
        "voix_continuer": True,     # lot 14n : continuer la conversation vocale
        "meta_ouverte": False,      # lot 14m : ligne de méta dépliée
        "raisonnement": {},         # lot 14m : réglage par "Fournisseur|label"
        "page_sans_fenetre": True,  # lot 14d : lire les pages sans fenêtre (page.py)
        "relais_modele": "relais",  # lot 15 : relais automatique ou arrêt
        "modele_documents": "",     # lot 15 : modèle documents (lot 18)
        # Lot 18-3 B : fichier ouvert dans Office (demander par défaut),
        # dossier Filee choisi et chemin Filee confirmé une première fois.
        "office_fichier_ouvert": "demander",
        "filee_dossier": "",
        "filee_confirme": "",
        "fournisseurs": bridge_fournisseurs.fournisseurs_defaut(),
        # Lot 19-33 : Samagent nano/pro par mode, et réglages avancés.
        "samagent": bridge_alias.defaut(),
        # Lot 19-5 : recherche spontanée activée au départ (partie D).
        "recherche_spontanee": True,
        # Lot 19-20 : SAM prend des notes dans le classeur (défaut oui).
        "classeur_actif": True,
        # Lot 19-5 : nouvelle installation déjà en Auto, rien à migrer ;
        # un ancien fichier en Plan sans cette clé migre une seule fois.
        "auto_migration_faite": True,
    }


def _texte(valeur):
    return valeur if isinstance(valeur, str) else None


def _choix(valeur, autorisees, defaut):
    return valeur if valeur in autorisees else defaut


def _skills(valeur, skills):
    """Liste de noms : chaînes non vides, dédoublonnées, ordre conservé,
    filtrées par la liste blanche quand elle est fournie (None = pas de filtre)."""
    if not isinstance(valeur, list):
        return []
    autorises = set(skills) if skills is not None else None
    noms = []
    for nom in valeur:
        if not isinstance(nom, str):
            continue
        nom = nom.strip()[:LONGUEUR_MAX_LABEL]
        if not nom or nom in noms:
            continue
        if autorises is not None and nom not in autorises:
            continue
        noms.append(nom)
        if len(noms) >= MAX_SKILLS:
            break
    return noms


def valider_parametres(brut, labels_modeles=None, skills=None) -> dict:
    """Retourne un dict complet et valide, défauts compris.

    ``labels_modeles`` : labels des slots disponibles — si fourni, un modèle
    prioritaire absent est ramené à "". ``skills`` : noms de skills réels — si
    fourni, ``skills_actifs`` est filtré dessus.
    """
    brut = brut if isinstance(brut, dict) else {}
    defauts = parametres_defaut()

    modele = _texte(brut.get("modele_prioritaire"))
    if modele is None:
        modele = defauts["modele_prioritaire"]
    else:
        modele = modele.strip()[:200]  # lot 15 : identifiants jusqu'à 200
        if labels_modeles is not None and modele and modele not in set(labels_modeles):
            modele = ""

    web = brut.get("web_defaut")
    if not isinstance(web, bool):
        web = defauts["web_defaut"]

    compact = brut.get("prompt_compact")
    if not isinstance(compact, bool):
        compact = defauts["prompt_compact"]

    corpus_dossier = _texte(brut.get("corpus_dossier"))
    corpus_dossier = corpus_dossier.strip() if corpus_dossier is not None else ""
    if len(corpus_dossier) > LONGUEUR_MAX_CHEMIN or "\x00" in corpus_dossier:
        corpus_dossier = ""

    resume = brut.get("resume_matin")
    if not isinstance(resume, bool):
        resume = defauts["resume_matin"]

    def _entier(cle, mini, maxi):
        v = brut.get(cle)
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            return defauts[cle]
        return max(mini, min(maxi, int(v)))

    # Lot 19-5 : anciens défauts jamais changés à la main (8 / 600)
    # passent aux nouvelles valeurs ; toute autre valeur est un choix.
    a_migrer = brut.get("auto_migration_faite") is not True
    executions_max = _entier("executions_max", 1, 10000)
    if a_migrer and executions_max == 8:
        executions_max = 150
    duree_max_tour = _entier("duree_max_tour", 30, 86400)
    if a_migrer and duree_max_tour == 600:
        duree_max_tour = 7200
    # Lot 19-5 : passage unique Plan -> Auto. Un ancien fichier en
    # "lecture" sans auto_migration_faite migre, avec le drapeau
    # transitoire permission_migration (à montrer une fois, jamais
    # persisté : ecrire le retire). Ensuite le choix de l'utilisateur,
    # Plan compris, n'est plus jamais changé.
    permission = _choix(brut.get("permission"), PERMISSIONS, defauts["permission"])
    migration = permission == "lecture" and a_migrer
    if migration:
        permission = "auto"
    valeurs = {
        "executions_max": executions_max,
        "duree_max_tour": duree_max_tour,
        "lignes_apercu": _entier("lignes_apercu", 0, 10),
        "moteurs": _moteurs(brut, defauts),
        "cache_actif": brut.get("cache_actif") if isinstance(brut.get("cache_actif"), bool) else defauts["cache_actif"],
        "cache_dossier": (_texte(brut.get("cache_dossier")) or "").strip()[:LONGUEUR_MAX_CHEMIN],
        "choix_actifs": brut.get("choix_actifs") if isinstance(brut.get("choix_actifs"), bool) else defauts["choix_actifs"],
        "prenom_accueil": _prenom_accueil(brut.get("prenom_accueil"), defauts["prenom_accueil"]),
        "fond_halo": brut.get("fond_halo") if isinstance(brut.get("fond_halo"), bool) else defauts["fond_halo"],
        "navigateur_direct": brut.get("navigateur_direct") if isinstance(brut.get("navigateur_direct"), bool) else defauts["navigateur_direct"],
        "voix_nom": _voix_nom(brut.get("voix_nom")),
        "voix_vitesse": _voix_vitesse(brut.get("voix_vitesse")),
        "voix_auto": brut.get("voix_auto") if isinstance(brut.get("voix_auto"), bool) else defauts["voix_auto"],
        "voix_continuer": brut.get("voix_continuer") if isinstance(brut.get("voix_continuer"), bool) else defauts["voix_continuer"],
        "meta_ouverte": brut.get("meta_ouverte") if isinstance(brut.get("meta_ouverte"), bool) else defauts["meta_ouverte"],
        "raisonnement": _raisonnement(brut.get("raisonnement")),
        "page_sans_fenetre": brut.get("page_sans_fenetre") if isinstance(brut.get("page_sans_fenetre"), bool) else defauts["page_sans_fenetre"],
        "relais_modele": _choix(brut.get("relais_modele"), RELAIS_MODES, defauts["relais_modele"]),
        "modele_documents": (_texte(brut.get("modele_documents")) or "").strip()[:200],
        "office_fichier_ouvert": _choix(brut.get("office_fichier_ouvert"), ("demander", "visible", "copie"), defauts["office_fichier_ouvert"]),
        "filee_dossier": (_texte(brut.get("filee_dossier")) or "").strip()[:LONGUEUR_MAX_CHEMIN],
        "filee_confirme": (_texte(brut.get("filee_confirme")) or "").strip()[:LONGUEUR_MAX_CHEMIN],
        "fournisseurs": _fournisseurs(brut),
        "samagent": bridge_alias.valider(brut.get("samagent")),
        "theme": _choix(brut.get("theme"), THEMES, defauts["theme"]),
        "palette": _choix(brut.get("palette"), PALETTES, defauts["palette"]),
        "modele_prioritaire": modele,
        "web_defaut": web,
        "prompt_compact": compact,
        "navigateur": _choix(brut.get("navigateur"), NAVIGATEURS, defauts["navigateur"]),
        "mode_agent": _choix(brut.get("mode_agent"), MODES_AGENT, defauts["mode_agent"]),
        "mode_audio": _choix(brut.get("mode_audio"), MODES_AUDIO, defauts["mode_audio"]),
        "permission": permission,
        "skills_actifs": _skills(brut.get("skills_actifs"), skills),
        "resume_matin": resume,
        "corpus_dossier": corpus_dossier,
        "recherche_spontanee": brut.get("recherche_spontanee") if isinstance(brut.get("recherche_spontanee"), bool) else defauts["recherche_spontanee"],
        "classeur_actif": brut.get("classeur_actif") if isinstance(brut.get("classeur_actif"), bool) else defauts["classeur_actif"],
        "auto_migration_faite": True,
    }
    if migration:
        valeurs["permission_migration"] = True
    return valeurs


class Parametres:
    """Store fichier des paramètres (charger / valider / écrire)."""

    def __init__(self, chemin: str = CHEMIN_DEFAUT):
        self.chemin = chemin

    def charger(self, skills=None) -> dict:
        """Charge et valide ; fichier absent, illisible, non-UTF-8 ou corrompu →
        défauts. ``skills`` (optionnel) élague les skills disparus du disque."""
        try:
            with open(self.chemin, encoding="utf-8") as f:
                brut = json.load(f)
        except (OSError, ValueError):
            # ValueError couvre JSONDecodeError ET UnicodeDecodeError : un
            # fichier d'octets invalides ne doit jamais faire tomber le pont.
            return parametres_defaut()
        valeurs = valider_parametres(brut, skills=skills)
        if valeurs.get("permission_migration"):
            # Persister tout de suite auto_migration_faite (et Auto) :
            # le drapeau transitoire reste dans le dict rendu, à montrer
            # une fois, mais le fichier ne remigrera plus. Un échec
            # d'écriture ne doit pas empêcher de lire les paramètres.
            try:
                self.ecrire(valeurs)
            except OSError:
                pass
        return valeurs

    def ecrire(self, valeurs: dict) -> dict:
        """Valide puis écrit atomiquement ; retourne le dict réellement écrit."""
        valides = valider_parametres(valeurs)
        valides.pop("permission_migration", None)  # transitoire, jamais en dur
        dossier = os.path.dirname(self.chemin)
        if dossier:
            os.makedirs(dossier, exist_ok=True)
        tmp = self.chemin + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(valides, f, ensure_ascii=False, indent=2)
        for essai in range(RETRY_REPLACE):
            try:
                os.replace(tmp, self.chemin)
                return valides
            except PermissionError:
                if essai == RETRY_REPLACE - 1:
                    raise
                time.sleep(RETRY_PAUSE)
        return valides  # pragma: no cover - boucle toujours retournée/levée

    def definir(self, cle: str, valeur, labels_modeles=None, skills=None) -> dict:
        """Modifie UNE clé (valide le tout) et persiste ; clé inconnue → ValueError."""
        if cle not in CLES:
            raise ValueError(f"clé de paramètre inconnue : {cle}")
        valeurs = self.charger(skills=skills)
        valeurs[cle] = valeur
        modifiees = valider_parametres(
            valeurs, labels_modeles=labels_modeles, skills=skills
        )
        return self.ecrire(modifiees)
