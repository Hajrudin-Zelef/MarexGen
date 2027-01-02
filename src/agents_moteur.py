"""Lot 19-51 : le moteur des agents de SAM (parties 3 et 4 du brief).
Aucun lien avec le pont : testable avec un faux modèle et une fausse
horloge, sans réseau.

Un agent a sa propre liste de messages et appelle le modèle directement
par litellm.completion, avec agent_chat.parametres_slot(slot), comme
_appel_modele_classeur. Jamais l'interpréteur de SAM, ni ses messages,
ni son historique : ils ne supportent pas deux utilisateurs à la fois.
Réflexion éteinte pour tous (bridge_alias.extra_body, repli
bridge_raisonnement, comme le classeur).

Interface pour le pont (partie B) :

    moteur = MoteurAgents(
        appel_modele=None,      # défaut : litellm direct (voir plus bas)
        horloge=time.monotonic, # fausse horloge possible pour les tests
        date_jour=None,         # fonction -> « 2 janvier 2027 »
        sur_evenement=None,     # fonction(dict) appelée à chaque fait
        catalogue=None,         # catalogue raisonnement OpenRouter
        classer_erreur=None,    # défaut : agent_chat.classer_erreur
        cout_appel=None,        # défaut : agent_chat.cout_appel
        parametres_slot=None)   # défaut : agent_chat.parametres_slot

    groupe = moteur.lancer(
        demandes,               # [{"agent", "titre", "mission",
                                #   "fichier"?, et pour le Vérificateur
                                #   "reponse_prevue", "preuves"}]
        reglages,               # agents_reglages.resoudre(...)
        slots,                  # tous les slots configurés du pont
        mode="agent",           # "agent" ou "chat"
        fournisseur_sam=None,   # slot.fournisseur de SAM (mode Agent :
                                # il compte pour 1 chez lui)
        fournisseurs_off=(),    # fournisseurs coupés pour SAM (lecture)
        discussion_id="", titre_groupe="",
        demande_claire=True,    # l'utilisateur a demandé les agents ?
        tour_resultat=False,    # tour qui annonce le résultat : seul le
                                # Vérificateur peut être appelé
        deja_lances=0,          # agents déjà lancés pour cette demande
        fichiers_joints=(),     # chemins joints à la discussion
        noms_clients="auto",    # voir agents_outils.ContexteOutils
        collectes_base=None, corpus_base=None,
        contexte_par_agent=None)  # fonction(demande, reglage) ->
                                  # ContexteOutils, si le pont veut
                                  # régler les outils lui-même
    Lève ErreurAgents (phrase claire en français) si la demande casse
    une limite : groupe déjà en cours, plus de 4 par demande, agent
    inconnu ou éteint, mode Chat sans demande claire (2 au plus, pas
    de Vérificateur ; réglage « Seulement si je le demande » = refus),
    tour de résultat sans Vérificateur, titre ou mission trop longs.

    groupe.attendre(delai_s=None) -> dict résultat (bloque ; delai en
        secondes réelles, None = jusqu'à la fin ; rend None si le délai
        passe avant la fin)
    groupe.arreter()              tous coupés, aucun résultat annoncé
    groupe.repondre_maintenant()  coupés, on garde ce qui est prêt
    groupe.etat() -> {"groupe_id", "discussion_id", "titre", "etat",
                      "lignes": [{"agent", "nom", "titre", "etat",
                                  "duree_s", "modele", "fournisseur"}]}
        états d'agent : "en_attente", "travaille", "fini", "pas_fini",
        "echoue", "arrete". duree_s : temps depuis le lancement, à
        l'horloge du moteur (l'écran fait avancer son affichage seul).

    Résultat d'un groupe (attendre, et événement groupe_fin) :
    {"groupe_id", "discussion_id", "titre",
     "etat": "fini" | "arrete" | "repondre_maintenant",
     "ligne_forfait": str | None, "duree_s": float,
     "resultats": [{"agent", "nom", "titre",
                    "etat": "fini" | "pas_fini" | "echoue" | "arrete",
                    "resume": str, "sources": [{"titre", "url", ...}],
                    "modele": "fournisseur/identifiant" | "",
                    "fournisseur": str, "duree_s": float (travail,
                    depuis la place), "attente_s": float,
                    "cout": float | None (None = inconnu, jamais zéro
                    inventé ; 0.0 seulement si aucun appel modèle),
                    "raison": str}]}

    Événements (sur_evenement, dicts) : "groupe_debut" {groupe_id,
    discussion_id, titre, lignes}, "agent_etat" {groupe_id,
    discussion_id, ligne}, "agent_resultat" {groupe_id,
    discussion_id, resultat}, "ligne_forfait" {groupe_id,
    discussion_id, texte}, "groupe_fin" {groupe_id, discussion_id,
    resultat}. Un agent coupé ne rend plus rien, même si sa réponse
    arrive après (époque) : aucun événement tardif.

    Faux modèle pour les tests : appel_modele(slot, messages, outils,
    delai_s, catalogue=None) rend {"contenu": str, "appels_outils":
    [{"id", "nom", "arguments": dict ou texte JSON}], "usage":
    {"entree", "sortie", "cache", "cout_api"}} ou lève une exception.
    outils : les schémas litellm permis, [] quand le résumé est
    demandé sans outil. delai_s : temps restant avant la coupe.

Les limites sont tenues ici, par l'application, pas par une consigne.
"""

import datetime
import json
import sys
import threading
import time
import uuid

import agents_consignes
import agents_outils
import agents_reglages
import bridge_securite
import preuves

# ── les limites (partie 3), chacune avec sa raison ───────────────────────────
AGENTS_SIMULTANES_MAX = 3       # 3 agents en même temps au plus
AGENTS_PAR_DEMANDE_MAX = 4      # 4 par demande, Vérificateur compris
APPELS_PAR_FOURNISSEUR_MAX = 2  # jamais plus de 2 chez un fournisseur ;
                                # en mode Agent SAM compte pour 1 chez lui
DELAI_AGENT = 300               # 5 min au plus, depuis la place obtenue ;
                                # plafond de sécurité, pas une durée à
                                # atteindre : résumé rendu dès qu'il est prêt
DELAI_SANS_OUTIL = 255          # à 4 min 15, plus aucun outil : résumé
                                # demandé avec ce que l'agent a
DELAI_DERNIER = 30              # le dernier du groupe a encore 30 s, puis
                                # son résumé est demandé (sauf s'il
                                # attendait encore sa place)
DELAI_RESUME_DEMANDE = 45       # entre le résumé demandé et la coupe
                                # (4 min 15 -> 5 min, même écart pour le
                                # dernier : 30 s puis 45 s pour répondre)
APPEL_MODELE_MAX = 120          # secondes par appel : un fournisseur muet ne
                                # mange pas les 5 min, le secours a son tour
DELAI_VERIFICATION = 120        # le Vérificateur lancé par l'application :
                                # il relit, il ne cherche pas
PAUSE_COUPURE = 1800            # clé refusée ou solde épuisé : nouvel essai
                                # après 30 min, un forfait se recharge seul
OUTILS_PAR_AGENT_MAX = 12       # appels d'outils par agent
ESSAIS_PAR_MODELE_MAX = 2       # essais par modèle (réponse vide comprise)
CHAT_SANS_DEMANDE_MAX = 2       # mode Chat sans demande claire : 2 agents
TITRE_MAX = 60                  # caractères du titre d'une demande
MISSION_MAX = 4000              # caractères de la mission de SAM
PREUVES_MAX = 20000             # reponse_prevue et preuves du Vérificateur
SORTIE_MAX_JETONS = 4096        # résumé de 1 500 mots au plus, plus les
                                # commandes de l'ingénieur réseau

# ── les modèles (partie 4) : 1er choix, 2e choix, secours ────────────────────
# Le Vérificateur a un autre modèle exprès : un modèle voit mal ses
# propres erreurs. Un modèle local n'entre que si l'utilisateur l'a
# choisi lui-même pour cet agent (réglage "modele"), jamais par ce
# tableau. Fournisseur sans clé : ignoré.
MODELES_AUTO = {
    "defaut": ("opencode/deepseek-v4.1-flash",
               "deepseek/deepseek-flash",
               "openrouter/deepseek/deepseek-v4.1-flash-1214"),
    "verificateur": ("opencode/minimax-m3",
                     "deepseek/deepseek-flash",
                     "openrouter/minimax/minimax-m3"),
}

_FOURNISSEURS_LOCAUX = ("llamacpp", "ollama", "lmstudio", "strata", "basalt")
_ID_PAR_NOM_SLOT = {"DeepSeek": "deepseek", "OpenRouter": "openrouter",
                    "OpenCodeGo": "opencode"}
_NOM_AFFICHE = {"DeepSeek": "DeepSeek", "OpenRouter": "OpenRouter",
                "OpenCodeGo": "OpenCode"}

_MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet",
         "août", "septembre", "octobre", "novembre", "décembre")

_ETATS_FINIS = ("fini", "pas_fini", "echoue", "arrete")


class ErreurAgents(Exception):
    """Phrase claire en français, à montrer à SAM ou à l'utilisateur."""


class _AucunCandidat(Exception):
    """Tous les candidats sont tombés en panne pendant l'attente."""


def ref_de_slot(slot):
    """« fournisseur/identifiant », comme bridge_alias.ref_slot."""
    fournisseur_id = getattr(slot, "fournisseur_id", "") or \
        _ID_PAR_NOM_SLOT.get(getattr(slot, "fournisseur", ""), "")
    return f"{fournisseur_id}/{getattr(slot, 'label', '')}"


def _est_local(slot):
    if getattr(slot, "local", False):
        return True
    return (getattr(slot, "fournisseur_id", "") or "") in _FOURNISSEURS_LOCAUX


def _date_jour_defaut():
    jour = datetime.date.today()
    return f"{jour.day} {_MOIS[jour.month - 1]} {jour.year}"


class _Agent:
    """L'état d'un agent pendant un groupe (interne au moteur)."""

    def __init__(self, demande, reglage, contexte, maintenant, rang=0):
        # Deux missions peuvent aller au même agent : la clé les sépare.
        self.cle = f"{reglage['id']}-{rang}"
        self.demande = demande
        self.reglage = reglage
        self.contexte = contexte
        self.etat = "en_attente"
        self.lance_a = maintenant
        self.debut_mission = None       # place obtenue : le délai part là
        self.fini_a = None
        self.resume = ""
        self.raison = ""
        self.modele = ""
        self.fournisseur = ""
        self.place = None               # fournisseur de la place gardée
        self.a_attendu_place = False
        self.dernier_applique = False
        self.echeance_resume = None
        self.echeance_coupe = None
        self.epoque = 0
        self.appels_modele = 0
        self.cout_connu = 0.0
        self.cout_inconnu = False
        self.delai = DELAI_AGENT
        self.relu = False               # une seule correction demandée
        self.non_prouves = []           # valeurs du résumé jamais lues

    def ligne(self, maintenant):
        return {"cle": self.cle,
                "agent": self.reglage["id"], "nom": self.reglage["nom"],
                "titre": self.demande["titre"], "etat": self.etat,
                "duree_s": round(max(0.0, (self.fini_a or maintenant)
                                     - self.lance_a), 1),
                "modele": self.modele, "fournisseur": self.fournisseur}

    def resultat(self, maintenant):
        fin = self.fini_a or maintenant
        if self.appels_modele == 0:
            cout = 0.0                  # aucun appel : coût connu, zéro
        elif self.cout_inconnu:
            cout = None                 # inconnu, jamais zéro inventé
        else:
            cout = self.cout_connu
        return {
            "cle": self.cle,
            "agent": self.reglage["id"], "nom": self.reglage["nom"],
            "titre": self.demande["titre"], "etat": self.etat,
            "resume": self.resume,
            "sources": list(self.contexte.sources_vues),
            "modele": self.modele, "fournisseur": self.fournisseur,
            "duree_s": round(max(0.0, fin - self.debut_mission), 1)
                       if self.debut_mission is not None else 0.0,
            "attente_s": round(max(0.0, (self.debut_mission or fin)
                                   - self.lance_a), 1),
            "cout": cout, "raison": self.raison,
            "non_prouves": list(self.non_prouves),
            "lu": list(self.contexte.lu),
        }


class Groupe:
    """Un groupe d'agents en cours. Créé par MoteurAgents.lancer."""

    def __init__(self, moteur, demandes, reglages, slots, mode,
                 fournisseur_sam, fournisseurs_off, discussion_id,
                 titre_groupe):
        self.moteur = moteur
        self.id = uuid.uuid4().hex[:12]
        self.discussion_id = discussion_id
        self.titre = titre_groupe
        self.mode = mode
        self.reglages = reglages
        self.slots = list(slots or ())
        self.fournisseurs_off_sam = set(fournisseurs_off or ())
        # Places par fournisseur : 2, moins SAM en mode Agent chez lui.
        self.capacites = {}
        if mode == "agent" and fournisseur_sam:
            self.capacites[fournisseur_sam] = \
                APPELS_PAR_FOURNISSEUR_MAX - 1
        self.agents = []
        self.places = {}                # fournisseur -> places prises
        self.travailleurs = 0
        self.verification = None        # fabrique la demande de relecture
        self.etat_final = None          # fini / arrete / repondre_maintenant
        self.ligne_forfait = None
        self.lance_a = moteur.horloge()
        self.fini_a = None
        self._verrou = threading.Condition()
        self._termine = threading.Event()
        self._resultat = None

    # ── lecture pour le pont ─────────────────────────────────────────────
    def etat(self):
        with self._verrou:
            maintenant = self.moteur.horloge()
            return {"groupe_id": self.id,
                    "discussion_id": self.discussion_id,
                    "titre": self.titre,
                    "etat": self.etat_final or "en_cours",
                    "lignes": [a.ligne(maintenant) for a in self.agents]}

    def attendre(self, delai_s=None):
        """Résultat du groupe, ou None si delai_s (secondes réelles)
        passe avant la fin."""
        if not self._termine.wait(delai_s):
            return None
        return self._resultat

    @property
    def termine(self):
        return self._termine.is_set()

    # ── boutons ──────────────────────────────────────────────────────────
    def arreter(self):
        """Tous les agents coupés, aucun résultat annoncé."""
        self._couper("arrete", "arrete", "arrêté par l'utilisateur")

    def repondre_maintenant(self):
        """Agents en cours coupés ; SAM répond avec ce qui est prêt et
        dit ce qui manque (état pas_fini, sources déjà trouvées)."""
        self._couper("repondre_maintenant", "pas_fini",
                     "coupé pour répondre maintenant")

    def _couper(self, etat_final, etat_agent, raison):
        evenements = []
        with self._verrou:
            if self.etat_final is not None:
                return
            self.etat_final = etat_final
            for agent in self.agents:
                if agent.etat not in _ETATS_FINIS:
                    self.moteur._terminer(self, agent, etat_agent, raison,
                                          evenements)
            self._verrou.notify_all()
        self.moteur._emettre(evenements)


class MoteurAgents:
    """Le moteur : un seul groupe à la fois dans toute l'application."""

    def __init__(self, appel_modele=None, horloge=time.monotonic,
                 date_jour=None, sur_evenement=None, catalogue=None,
                 classer_erreur=None, cout_appel=None,
                 parametres_slot=None):
        self.appel_modele = appel_modele or self._appel_litellm
        self.horloge = horloge
        self.date_jour = date_jour or _date_jour_defaut
        self.sur_evenement = sur_evenement
        self.catalogue = catalogue
        self._classer_erreur = classer_erreur
        self._cout_appel = cout_appel
        self._parametres_slot = parametres_slot
        self._verrou = threading.Lock()
        self._groupe_actif = None
        # État des agents, à part de celui de SAM : un fournisseur en
        # panne pour les agents n'est pas désactivé pour SAM.
        self._pauses_agents = {}             # fournisseur -> fin (horloge)

    @property
    def groupe_en_cours(self):
        with self._verrou:
            groupe = self._groupe_actif
        return groupe if groupe is not None and not groupe.termine else None

    def oublier_fournisseurs(self, fournisseur=None):
        """Oublie les pannes vues par les agents (nouvelle clé, test réussi,
        modèle choisi) : d'un fournisseur, ou de tous."""
        with self._verrou:
            if fournisseur is None:
                self._pauses_agents.clear()
            else:
                self._pauses_agents.pop(fournisseur, None)

    # ── lancement ────────────────────────────────────────────────────────
    def lancer(self, demandes, reglages, slots, mode="agent",
               fournisseur_sam=None, fournisseurs_off=(),
               discussion_id="", titre_groupe="", demande_claire=True,
               tour_resultat=False, deja_lances=0, fichiers_joints=(),
               noms_clients="auto", collectes_base=None, corpus_base=None,
               contexte_par_agent=None, demande_utilisateur="",
               verification=None):
        demandes = self._valider(demandes, reglages, mode, demande_claire,
                                 tour_resultat, deja_lances)
        with self._verrou:
            if self._groupe_actif is not None \
                    and not self._groupe_actif.termine:
                raise ErreurAgents(
                    "Un travail d'agents est déjà en cours : attends sa "
                    "fin ou arrête-le avant d'en lancer un autre.")
            groupe = Groupe(self, demandes, reglages, slots, mode,
                            fournisseur_sam, fournisseurs_off,
                            discussion_id, titre_groupe)
            self._groupe_actif = groupe
        maintenant = self.horloge()
        for rang, demande in enumerate(demandes):
            reglage = reglages["agents"][demande["agent"]]
            if contexte_par_agent is not None:
                contexte = contexte_par_agent(demande, reglage)
            else:
                autorises = list(fichiers_joints or ())
                if demande.get("fichier"):
                    autorises.append(demande["fichier"])
                contexte = agents_outils.ContexteOutils(
                    demande["agent"], reglage["sources"],
                    monnaie=reglages["monnaie"],
                    fichiers_autorises=autorises,
                    noms_clients=noms_clients,
                    collectes_base=collectes_base,
                    corpus_base=corpus_base)
            contexte.demande = str(demande_utilisateur or "")
            groupe.agents.append(_Agent(demande, reglage, contexte,
                                        maintenant, rang))
        relecteur = reglages["agents"].get("verificateur") or {}
        if verification and relecteur.get("actif", True) \
                and not any(d["agent"] == "verificateur" for d in demandes) \
                and deja_lances + len(demandes) < AGENTS_PAR_DEMANDE_MAX:
            groupe.verification = verification
        self._emettre([{"type": "groupe_debut", "groupe_id": groupe.id,
                        "discussion_id": discussion_id,
                        "titre": titre_groupe,
                        "lignes": groupe.etat()["lignes"]}])
        # Copie : la supervision peut ajouter le Vérificateur, qu'elle lance.
        premiers = list(groupe.agents)
        threading.Thread(target=self._superviser, args=(groupe,),
                         daemon=True, name="agents-supervision").start()
        for agent in premiers:
            threading.Thread(target=self._travailler, args=(groupe, agent),
                             daemon=True,
                             name=f"agent-{agent.reglage['id']}").start()
        return groupe

    def _valider(self, demandes, reglages, mode, demande_claire,
                 tour_resultat, deja_lances):
        if mode not in ("agent", "chat"):
            raise ErreurAgents("Mode inconnu : « agent » ou « chat ».")
        if not isinstance(reglages, dict) \
                or not isinstance(reglages.get("agents"), dict):
            raise ErreurAgents("Réglages des agents illisibles.")
        if not reglages.get("actifs", True):
            raise ErreurAgents("Les agents sont éteints dans les réglages.")
        if not isinstance(demandes, list) or not demandes:
            raise ErreurAgents("Aucun agent à lancer.")
        if isinstance(deja_lances, bool) \
                or not isinstance(deja_lances, int) or deja_lances < 0:
            deja_lances = 0
        if deja_lances + len(demandes) > AGENTS_PAR_DEMANDE_MAX:
            raise ErreurAgents(
                f"{AGENTS_PAR_DEMANDE_MAX} agents au plus par demande, "
                "Vérificateur compris.")
        if mode == "chat" and not demande_claire:
            if reglages.get("mode_chat") == "demande":
                raise ErreurAgents(
                    "Réglage « Seulement si je le demande » : sans "
                    "demande claire de l'utilisateur, aucun agent en "
                    "mode Chat.")
            if len(demandes) > CHAT_SANS_DEMANDE_MAX:
                raise ErreurAgents(
                    f"En mode Chat sans demande claire, "
                    f"{CHAT_SANS_DEMANDE_MAX} agents au plus.")
            if any(isinstance(d, dict) and d.get("agent") == "verificateur"
                   for d in demandes):
                raise ErreurAgents(
                    "En mode Chat sans demande claire, pas de "
                    "Vérificateur automatique.")
        propres = []
        for demande in demandes:
            if not isinstance(demande, dict):
                raise ErreurAgents("Demande d'agent illisible.")
            identifiant = demande.get("agent")
            reglage = reglages["agents"].get(identifiant)
            if reglage is None:
                raise ErreurAgents(
                    f"Agent inconnu : « {str(identifiant)[:40]} ».")
            if not reglage.get("actif", True):
                raise ErreurAgents(
                    f"L'agent {reglage['nom']} est éteint dans les "
                    "réglages.")
            if tour_resultat and identifiant != "verificateur":
                raise ErreurAgents(
                    "Pendant le tour qui annonce le résultat, seul le "
                    "Vérificateur peut être appelé.")
            titre = demande.get("titre")
            titre = titre.strip() if isinstance(titre, str) else ""
            if len(titre) > TITRE_MAX:
                raise ErreurAgents(
                    f"Titre trop long : {TITRE_MAX} caractères au plus.")
            mission = demande.get("mission")
            if not isinstance(mission, str) or not mission.strip():
                raise ErreurAgents("Mission manquante pour un agent.")
            if len(mission) > MISSION_MAX:
                raise ErreurAgents(
                    f"Mission trop longue : {MISSION_MAX} caractères "
                    "au plus.")
            propre = {"agent": identifiant,
                      "titre": titre or reglage["nom"],
                      "mission": mission.strip()}
            fichier = demande.get("fichier")
            if fichier:
                if not isinstance(fichier, str) or len(fichier) > 1000:
                    raise ErreurAgents("Chemin de fichier illisible.")
                propre["fichier"] = fichier
            for cle in ("reponse_prevue", "preuves"):
                valeur = demande.get(cle) or ""
                if not isinstance(valeur, str) or len(valeur) > PREUVES_MAX:
                    raise ErreurAgents(
                        f"« {cle} » trop long : {PREUVES_MAX} caractères "
                        "au plus.")
                propre[cle] = valeur
            propres.append(propre)
        return propres

    # ── événements ───────────────────────────────────────────────────────
    def _emettre(self, evenements):
        if not self.sur_evenement:
            return
        for evenement in evenements:
            try:
                self.sur_evenement(evenement)
            except Exception as e:      # le pont ne doit pas casser l'agent
                print(f"agents : événement perdu ({type(e).__name__})",
                      file=sys.stderr)

    # ── places chez les fournisseurs ─────────────────────────────────────
    def _candidats(self, groupe, agent):
        """Slots dans l'ordre d'essai : modèle choisi d'abord, puis le
        tableau. Sans clé, local non choisi, fournisseur coupé ou en
        pause pour les agents : écartés."""
        choisi = agent.reglage.get("modele") or \
            agents_reglages.MODELE_AUTOMATIQUE
        tableau = MODELES_AUTO["verificateur"
                               if agent.reglage["id"] == "verificateur"
                               else "defaut"]
        refs = []
        if choisi != agents_reglages.MODELE_AUTOMATIQUE:
            refs.append(choisi)
        refs += [r for r in tableau if r not in refs]
        par_ref = {}
        for slot in groupe.slots:
            par_ref.setdefault(ref_de_slot(slot), slot)
        maintenant = self.horloge()
        candidats = []
        for ref in refs:
            slot = par_ref.get(ref)
            if slot is None:
                continue                # pas configuré : ignoré
            if _est_local(slot) and ref != choisi:
                continue                # local : seulement si choisi
            if not _est_local(slot) \
                    and not getattr(slot, "api_key", ""):
                continue                # fournisseur sans clé : ignoré
            fournisseur = getattr(slot, "fournisseur", "")
            if fournisseur in groupe.fournisseurs_off_sam:
                continue
            if self._pauses_agents.get(fournisseur, 0) > maintenant:
                continue
            candidats.append(slot)
        return candidats

    def _prendre_place(self, groupe, agent, candidats):
        """Prend une place chez le premier candidat qui en a une (le 2e
        choix part tout de suite si le 1er est plein). Attend sinon.
        Rend le slot, ou None si l'agent a été coupé en attendant.
        La place est gardée pendant toute la mission."""
        premier_essai = True
        while True:
            # Un candidat a pu tomber en panne pendant l'attente.
            maintenant = self.horloge()
            candidats = [s for s in candidats
                         if self._pauses_agents.get(
                             getattr(s, "fournisseur", ""), 0) <= maintenant]
            if not candidats:
                raise _AucunCandidat
            evenements = []
            with groupe._verrou:
                if agent.etat in _ETATS_FINIS:
                    return None
                if groupe.travailleurs < AGENTS_SIMULTANES_MAX:
                    for slot in candidats:
                        fournisseur = getattr(slot, "fournisseur", "")
                        capacite = groupe.capacites.get(
                            fournisseur, APPELS_PAR_FOURNISSEUR_MAX)
                        if groupe.places.get(fournisseur, 0) < capacite:
                            groupe.places[fournisseur] = \
                                groupe.places.get(fournisseur, 0) + 1
                            groupe.travailleurs += 1
                            agent.place = fournisseur
                            agent.modele = ref_de_slot(slot)
                            agent.fournisseur = fournisseur
                            if agent.debut_mission is None:
                                agent.debut_mission = self.horloge()
                                agent.echeance_resume = \
                                    agent.debut_mission + agent.delai \
                                    - (DELAI_AGENT - DELAI_SANS_OUTIL)
                                agent.echeance_coupe = \
                                    agent.debut_mission + agent.delai
                            agent.etat = "travaille"
                            evenements.append(self._evenement_etat(
                                groupe, agent))
                            self._emettre(evenements)
                            return slot
                if premier_essai:
                    agent.a_attendu_place = True
                    premier_essai = False
                groupe._verrou.wait(0.02)

    def _rendre_place(self, groupe, agent):
        """Rend la place gardée (une seule fois). Verrou du groupe tenu."""
        if agent.place is not None:
            groupe.places[agent.place] = max(
                0, groupe.places.get(agent.place, 1) - 1)
            groupe.travailleurs = max(0, groupe.travailleurs - 1)
            agent.place = None
            groupe._verrou.notify_all()

    def _evenement_etat(self, groupe, agent):
        return {"type": "agent_etat", "groupe_id": groupe.id,
                "discussion_id": groupe.discussion_id,
                "ligne": agent.ligne(self.horloge())}

    def _terminer(self, groupe, agent, etat, raison, evenements,
                  resume=None):
        """Finit un agent (verrou du groupe tenu) : époque avancée pour
        que sa réponse tardive ne rende plus rien, place rendue."""
        if agent.etat in _ETATS_FINIS:
            return
        agent.etat = etat
        agent.raison = raison
        if resume is not None:
            agent.resume = resume
        agent.fini_a = self.horloge()
        agent.epoque += 1
        agent.contexte.arret.set()
        agent.contexte.arreter_processus()
        self._rendre_place(groupe, agent)
        evenements.append(self._evenement_etat(groupe, agent))
        evenements.append({
            "type": "agent_resultat", "groupe_id": groupe.id,
            "discussion_id": groupe.discussion_id,
            "resultat": agent.resultat(self.horloge())})
        groupe._verrou.notify_all()

    # ── supervision : délais, dernier agent, fin du groupe ───────────────
    def _superviser(self, groupe):
        while True:
            evenements = []
            with groupe._verrou:
                maintenant = self.horloge()
                en_cours = [a for a in groupe.agents
                            if a.etat not in _ETATS_FINIS]
                # Le dernier du groupe : encore 30 s, puis résumé demandé.
                # Pas un agent qui attendait encore sa place : il garde
                # ses 5 minutes.
                if len(groupe.agents) > 1 and len(en_cours) == 1:
                    dernier = en_cours[0]
                    if dernier.etat == "travaille" \
                            and not dernier.a_attendu_place \
                            and not dernier.dernier_applique:
                        dernier.dernier_applique = True
                        dernier.echeance_resume = min(
                            dernier.echeance_resume,
                            maintenant + DELAI_DERNIER)
                        dernier.echeance_coupe = min(
                            dernier.echeance_coupe,
                            dernier.echeance_resume
                            + DELAI_RESUME_DEMANDE)
                for agent in en_cours:
                    if agent.echeance_coupe is not None \
                            and maintenant >= agent.echeance_coupe:
                        self._terminer(
                            groupe, agent, "pas_fini",
                            "pas fini dans le temps imparti ; sources "
                            "déjà trouvées jointes", evenements)
                relecteur = self._relecteur(groupe, maintenant) \
                    if not [a for a in groupe.agents
                            if a.etat not in _ETATS_FINIS] else None
                if relecteur is not None:
                    groupe.agents.append(relecteur)
                    evenements.append(self._evenement_etat(groupe, relecteur))
                    threading.Thread(
                        target=self._travailler, args=(groupe, relecteur),
                        daemon=True, name="agent-verificateur").start()
                elif all(a.etat in _ETATS_FINIS for a in groupe.agents):
                    if groupe.etat_final is None:
                        groupe.etat_final = "fini"
                    groupe.fini_a = maintenant
                    groupe._resultat = {
                        "groupe_id": groupe.id,
                        "discussion_id": groupe.discussion_id,
                        "titre": groupe.titre,
                        "etat": groupe.etat_final,
                        "ligne_forfait": groupe.ligne_forfait,
                        "duree_s": round(max(0.0, maintenant
                                             - groupe.lance_a), 1),
                        "resultats": [a.resultat(maintenant)
                                      for a in groupe.agents],
                    }
                    evenements.append({
                        "type": "groupe_fin", "groupe_id": groupe.id,
                        "discussion_id": groupe.discussion_id,
                        "resultat": groupe._resultat})
                    groupe._termine.set()
                    with self._verrou:
                        if self._groupe_actif is groupe:
                            self._groupe_actif = None
                else:
                    groupe._verrou.wait(0.05)
            # Hors verrou : le pont écrit sur le disque en recevant ceci.
            self._emettre(evenements)
            if groupe.termine:
                return

    def _relecteur(self, groupe, maintenant):
        """Le Vérificateur lancé par l'application quand les autres ont fini :
        SAM ne peut pas l'oublier. Rien après un bouton ou sans résumé."""
        fabrique, groupe.verification = groupe.verification, None
        if fabrique is None or groupe.etat_final is not None:
            return None
        resultats = [a.resultat(maintenant) for a in groupe.agents]
        if not any(r["resume"] for r in resultats):
            return None
        try:
            demande = fabrique(resultats)
        except Exception as e:          # sans relecture plutôt que sans réponse
            print(f"agents : relecture impossible ({type(e).__name__})",
                  file=sys.stderr)
            return None
        reglage = groupe.reglages["agents"]["verificateur"]
        contexte = agents_outils.ContexteOutils(
            "verificateur", (), monnaie=groupe.reglages["monnaie"])
        contexte.demande = demande["mission"]
        contexte.lu = [demande["preuves"]]
        agent = _Agent(demande, reglage, contexte, maintenant,
                       len(groupe.agents))
        agent.delai = DELAI_VERIFICATION
        agent.dernier_applique = True   # pas la règle des 30 secondes
        return agent

    # ── le travail d'un agent ────────────────────────────────────────────
    def _messages(self, groupe, agent):
        """Consigne (partie fixe + instructions), puis la mission en
        dernier pour le cache du fournisseur. Secrets masqués."""
        demande = agent.demande
        mission = demande["mission"]
        if demande.get("fichier"):
            mission += f"\n\nFichier à lire : {demande['fichier']}"
        ajouts = preuves.suppositions(mission, agent.contexte.demande) \
            if agent.contexte.demande \
            and agent.reglage["id"] != "verificateur" else []
        if ajouts:
            mission += ("\n\n[Application] L'utilisateur n'a pas donné ces "
                        "valeurs : " + ", ".join(ajouts) + ". Ne les prends "
                        "pas pour vraies : trouve la bonne valeur, ou écris "
                        "« hypothèse » à côté.")
        if agent.reglage["id"] == "verificateur":
            mission += ("\n\nRÉPONSE PRÉVUE :\n"
                        + (demande.get("reponse_prevue") or "")
                        + "\n\nPREUVES :\n"
                        + (demande.get("preuves") or ""))
        consigne = agents_consignes.consigne_agent(
            agent.reglage, self.date_jour(), groupe.reglages["monnaie"])
        return [
            {"role": "system", "content": bridge_securite.masquer(consigne)},
            {"role": "user", "content": bridge_securite.masquer(mission)},
        ]

    def _travailler(self, groupe, agent):
        try:
            self._boucle(groupe, agent)
        except Exception as e:          # un plantage reste dans cet agent
            evenements = []
            with groupe._verrou:
                self._terminer(groupe, agent, "echoue",
                               f"a échoué ({type(e).__name__})", evenements)
            self._emettre(evenements)

    def _boucle(self, groupe, agent):
        candidats = self._candidats(groupe, agent)
        if not candidats:
            evenements = []
            with groupe._verrou:
                self._terminer(
                    groupe, agent, "echoue",
                    "aucun modèle disponible (fournisseur sans clé ou "
                    "en panne)", evenements)
            self._emettre(evenements)
            return
        try:
            slot = self._prendre_place(groupe, agent, candidats)
        except _AucunCandidat:
            slot = None
            evenements = []
            with groupe._verrou:
                self._terminer(
                    groupe, agent, "echoue",
                    "aucun modèle disponible (fournisseur sans clé ou "
                    "en panne)", evenements)
            self._emettre(evenements)
            return
        if slot is None:
            return
        messages = self._messages(groupe, agent)
        schemas = agents_outils.schemas_outils(agent.reglage["id"],
                                               agent.reglage["sources"])
        outils_faits = 0
        resume_demande = False
        echecs = {}                     # référence -> essais ratés
        essayes = set()                 # références de ce tour d'essais
        while True:
            with groupe._verrou:
                if agent.etat in _ETATS_FINIS:
                    return
                epoque = agent.epoque
            maintenant = self.horloge()
            if maintenant >= agent.echeance_coupe:
                evenements = []
                with groupe._verrou:
                    self._terminer(groupe, agent, "pas_fini",
                                   "pas fini dans le temps imparti ; "
                                   "sources déjà trouvées jointes",
                                   evenements)
                self._emettre(evenements)
                return
            sans_outil = maintenant >= agent.echeance_resume \
                or outils_faits >= OUTILS_PAR_AGENT_MAX
            if sans_outil and not resume_demande:
                resume_demande = True
                messages.append({
                    "role": "user",
                    "content": "Le temps est écoulé : donne ton résumé "
                               "maintenant, avec ce que tu as, sans "
                               "outil."})
            agent.appels_modele += 1
            try:
                reponse = self.appel_modele(
                    slot, messages, [] if sans_outil else schemas,
                    min(APPEL_MODELE_MAX,
                        max(0.0, agent.echeance_coupe - maintenant)),
                    catalogue=self.catalogue)
            except Exception as erreur:
                agent.cout_inconnu = True   # appel sans usage connu
                slot = self._basculer(groupe, agent, slot, candidats,
                                      echecs, essayes, erreur)
                if slot is None:
                    return
                continue
            evenements = []
            with groupe._verrou:
                if agent.etat in _ETATS_FINIS or agent.epoque != epoque:
                    return              # réponse tardive : rien ne rend
                if self.horloge() >= agent.echeance_coupe:
                    # Réponse arrivée après la coupe : pas fini, avec
                    # les sources déjà trouvées.
                    self._terminer(groupe, agent, "pas_fini",
                                   "pas fini dans le temps imparti ; "
                                   "sources déjà trouvées jointes",
                                   evenements)
            if evenements:
                self._emettre(evenements)
                return
            self._compter_cout(agent, slot, reponse)
            contenu = bridge_securite.masquer(
                str((reponse or {}).get("contenu") or ""))
            appels = [{**a, "id": a.get("id") or f"appel-{outils_faits}-{i}"}
                      for i, a in enumerate(
                          (reponse or {}).get("appels_outils") or [])]
            if appels and not sans_outil:
                messages.append(self._message_appels(contenu, appels))
                for appel in appels:
                    if outils_faits >= OUTILS_PAR_AGENT_MAX:
                        texte = ("Refusé : 12 appels d'outils au plus. "
                                 "Donne ton résumé avec ce que tu as.")
                    else:
                        outils_faits += 1
                        resultat = agents_outils.executer(
                            agent.contexte, appel.get("nom"),
                            self._arguments(appel))
                        texte = resultat["texte"]
                    messages.append({
                        "role": "tool",
                        "tool_call_id": str(appel.get("id") or ""),
                        "content": bridge_securite.masquer(texte)})
                continue
            ecarts = self._sans_preuve(agent, contenu)
            if ecarts and not agent.relu and not sans_outil:
                agent.relu = True
                messages += [
                    {"role": "assistant", "content": contenu},
                    {"role": "user", "content":
                     "[Contrôle de l'application] Ces valeurs ne sont ni dans "
                     "la demande ni dans ce que tu as lu : "
                     + ", ".join(ecarts) + ". Pour chacune : trouve la preuve "
                     "avec un outil (ouvre la fiche du modèle exact), ou écris « hypothèse » à côté, ou "
                     "retire-la. Redonne ensuite le résumé complet."}]
                continue
            if contenu.strip():
                agent.non_prouves = ecarts
                resume = agents_consignes.couper_resume(
                    contenu, agent.reglage["mots_max"],
                    hors_commandes=agent.reglage["id"] == "reseau")
                evenements = []
                with groupe._verrou:
                    if agent.etat not in _ETATS_FINIS \
                            and agent.epoque == epoque:
                        self._terminer(groupe, agent, "fini", "",
                                       evenements, resume=resume)
                self._emettre(evenements)
                return
            # Réponse vide : un deuxième essai sur le même modèle, puis
            # le fournisseur suivant.
            slot = self._basculer(groupe, agent, slot, candidats, echecs,
                                  essayes, None, reponse_vide=True)
            if slot is None:
                return

    def _sans_preuve(self, agent, contenu):
        """Valeurs du résumé jamais lues. Sans la demande de l'utilisateur
        (essai du moteur seul), rien à comparer."""
        if not agent.contexte.demande or not contenu.strip() \
                or agent.reglage["id"] == "verificateur":
            return []
        try:
            return preuves.ecarts(
                contenu, [agent.contexte.demande, *agent.contexte.lu],
                dates=False) + preuves.incoherences(contenu)
        except Exception as e:          # un contrôle ne casse pas la mission
            print(f"agents : contrôle impossible ({type(e).__name__})",
                  file=sys.stderr)
            return []

    def _message_appels(self, contenu, appels):
        return {
            "role": "assistant", "content": contenu or None,
            "tool_calls": [{
                "id": str(appel.get("id") or f"appel-{i}"),
                "type": "function",
                "function": {
                    "name": str(appel.get("nom") or ""),
                    "arguments": bridge_securite.masquer(
                        appel.get("arguments")
                        if isinstance(appel.get("arguments"), str)
                        else json.dumps(appel.get("arguments") or {},
                                        ensure_ascii=False)),
                },
            } for i, appel in enumerate(appels)],
        }

    def _arguments(self, appel):
        arguments = appel.get("arguments")
        if isinstance(arguments, dict):
            return arguments
        if isinstance(arguments, str):
            try:
                lu = json.loads(arguments)
                return lu if isinstance(lu, dict) else {}
            except ValueError:
                return {}
        return {}

    # ── panne d'un modèle : fournisseur suivant ──────────────────────────
    def _basculer(self, groupe, agent, slot, candidats, echecs, essayes,
                  erreur, reponse_vide=False):
        """Après une panne : classe l'erreur, marque le fournisseur
        (état des agents, à part de SAM), prend une place chez le
        suivant. Rend le nouveau slot, ou None si l'agent a fini
        (échoué ou coupé)."""
        reference = ref_de_slot(slot)
        fournisseur = getattr(slot, "fournisseur", "")
        echecs[reference] = echecs.get(reference, 0) + 1
        if reponse_vide:
            libelle = "réponse vide"
            # Même modèle une deuxième fois avant de basculer.
            if echecs[reference] < ESSAIS_PAR_MODELE_MAX:
                return slot
        else:
            libelle, pause, coupe = self._classer(erreur)
            with self._verrou:
                if coupe:
                    pause = PAUSE_COUPURE
                if pause and pause != float("inf"):
                    self._pauses_agents[fournisseur] = \
                        self.horloge() + pause
            self._ligne_forfait(groupe, slot, libelle, erreur, candidats)
        essayes.add(reference)
        while True:
            suivant = self._suivant(groupe, agent, candidats, echecs,
                                    essayes)
            if suivant is None and essayes:
                # Deuxième tour d'essais si un modèle peut encore
                # répondre (2 essais au plus par modèle).
                essayes.clear()
                suivant = self._suivant(groupe, agent, candidats, echecs,
                                        essayes)
            if suivant is None:
                evenements = []
                with groupe._verrou:
                    self._terminer(
                        groupe, agent, "echoue",
                        f"a échoué : {libelle} chez "
                        f"{_NOM_AFFICHE.get(fournisseur, fournisseur)}",
                        evenements)
                self._emettre(evenements)
                return None
            if getattr(suivant, "fournisseur", "") == agent.place:
                with groupe._verrou:    # même fournisseur : place gardée
                    agent.modele = ref_de_slot(suivant)
                return suivant
            evenements = []
            with groupe._verrou:
                if agent.etat in _ETATS_FINIS:
                    return None
                self._rendre_place(groupe, agent)
                agent.etat = "en_attente"
                evenements.append(self._evenement_etat(groupe, agent))
            self._emettre(evenements)
            # La place chez le secours peut demander d'attendre ; le
            # délai de 5 minutes, lui, continue de courir.
            try:
                return self._prendre_place(groupe, agent, [suivant])
            except _AucunCandidat:
                essayes.add(ref_de_slot(suivant))

    def _suivant(self, groupe, agent, candidats, echecs, essayes):
        """Prochain candidat utilisable, dans l'ordre, 2 essais au plus
        par modèle."""
        utilisables = {ref_de_slot(s) for s in self._candidats(groupe, agent)}
        for slot in candidats:
            reference = ref_de_slot(slot)
            if reference in essayes \
                    or echecs.get(reference, 0) >= ESSAIS_PAR_MODELE_MAX:
                continue
            if reference in utilisables:
                return slot
        return None

    def _ligne_forfait(self, groupe, slot, libelle, erreur, candidats):
        """Forfait OpenCode épuisé : une petite ligne discrète, une
        seule fois par groupe."""
        fournisseur_id = getattr(slot, "fournisseur_id", "") or \
            _ID_PAR_NOM_SLOT.get(getattr(slot, "fournisseur", ""), "")
        if fournisseur_id != "opencode":
            return
        message = str(erreur).lower()
        if libelle != "solde insuffisant" and "quota" not in message \
                and "insufficient" not in message:
            return
        suivant = next((s for s in candidats
                        if getattr(s, "fournisseur", "")
                        != getattr(slot, "fournisseur", "")), None)
        with groupe._verrou:
            if groupe.ligne_forfait is not None:
                return
            if suivant is not None:
                nom = _NOM_AFFICHE.get(getattr(suivant, "fournisseur", ""),
                                       getattr(suivant, "fournisseur", ""))
                groupe.ligne_forfait = (
                    f"Forfait OpenCode épuisé, les agents passent sur "
                    f"{nom}.")
            else:
                groupe.ligne_forfait = (
                    "Forfait OpenCode épuisé, aucun autre fournisseur "
                    "n'est disponible.")
            texte = groupe.ligne_forfait
        self._emettre([{"type": "ligne_forfait", "groupe_id": groupe.id,
                        "discussion_id": groupe.discussion_id,
                        "texte": texte}])

    def _classer(self, erreur):
        if self._classer_erreur is not None:
            return self._classer_erreur(erreur)
        try:
            import agent_chat       # à la racine, posé par le pont
            return agent_chat.classer_erreur(erreur)
        except Exception:
            message = str(erreur).lower()
            if "insufficient" in message or "quota" in message \
                    or "balance" in message or "credit" in message:
                return "solde insuffisant", float("inf"), True
            return "erreur", 60, False

    # ── coûts ────────────────────────────────────────────────────────────
    def _compter_cout(self, agent, slot, reponse):
        usage = (reponse or {}).get("usage")
        if not isinstance(usage, dict):
            agent.cout_inconnu = True
            return
        cout = None
        fonction = self._cout_appel
        if fonction is None:
            try:
                import agent_chat
                fonction = agent_chat.cout_appel
            except Exception:
                fonction = None
        if fonction is not None:
            try:
                cout = fonction(slot, usage.get("entree") or 0,
                                usage.get("sortie") or 0,
                                usage.get("cache") or 0,
                                usage.get("cout_api"))
            except Exception:
                cout = None
        elif usage.get("cout_api") is not None:
            cout = usage["cout_api"]
        if isinstance(cout, (int, float)) and not isinstance(cout, bool):
            agent.cout_connu += float(cout)
        else:
            agent.cout_inconnu = True

    # ── appel réel : litellm direct, réflexion éteinte ───────────────────
    def _appel_litellm(self, slot, messages, outils, delai_s,
                       catalogue=None):
        import litellm
        try:
            litellm.drop_params = True
        except Exception:
            pass
        if self._parametres_slot is not None:
            parametres = dict(self._parametres_slot(slot))
        else:
            try:
                import agent_chat
                parametres = dict(agent_chat.parametres_slot(slot))
            except Exception:
                parametres = {"model": getattr(slot, "litellm_model", ""),
                              "api_key": getattr(slot, "api_key", "")}
                if getattr(slot, "api_base", None):
                    parametres["api_base"] = slot.api_base
        # Réflexion éteinte, comme _appel_modele_classeur.
        try:
            import bridge_alias
            import bridge_raisonnement
            parametres.pop("extra_body", None)
            if bridge_alias.niveaux(slot, catalogue):
                parametres["extra_body"] = bridge_alias.extra_body(
                    slot, "eteinte", catalogue)
            else:
                parametres = bridge_raisonnement.appliquer_extra_body(
                    parametres, slot,
                    {bridge_raisonnement.cle_modele(slot): False}, catalogue)
        except Exception:
            pass
        parametres.update(messages=messages,
                          max_tokens=SORTIE_MAX_JETONS, temperature=0,
                          stream=False, timeout=max(1.0, delai_s),
                          num_retries=0)
        if outils:
            parametres["tools"] = outils
        return _analyser_reponse(litellm.completion(**parametres))


def _lire(objet, cle, defaut=None):
    if isinstance(objet, dict):
        return objet.get(cle, defaut)
    return getattr(objet, cle, defaut)


def _analyser_reponse(reponse):
    """Réponse litellm (dict ou objet) -> forme du faux modèle."""
    choix = (_lire(reponse, "choices") or [None])[0]
    message = _lire(choix, "message") if choix is not None else None
    appels = []
    for appel in _lire(message, "tool_calls") or []:
        fonction = _lire(appel, "function") or {}
        appels.append({"id": _lire(appel, "id") or "",
                       "nom": _lire(fonction, "name") or "",
                       "arguments": _lire(fonction, "arguments") or {}})
    usage_brut = _lire(reponse, "usage")
    usage = None
    if usage_brut is not None:
        details = _lire(usage_brut, "prompt_tokens_details") or {}
        cout = _lire(usage_brut, "cost")
        usage = {
            "entree": _lire(usage_brut, "prompt_tokens") or 0,
            "sortie": _lire(usage_brut, "completion_tokens") or 0,
            "cache": _lire(details, "cached_tokens") or 0,
            "cout_api": float(cout) if isinstance(cout, (int, float))
                        else None,
        }
    return {"contenu": _lire(message, "content") or "",
            "appels_outils": appels, "usage": usage}
