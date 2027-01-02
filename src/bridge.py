"""Boucle IPC du pont MarexGen : relie l'app Go au backend ``agent_chat`` inchangé.

Topologie (décision §7.4 de la conception) : le lecteur IPC tourne dans un thread
annexe ; la boucle des tours (``executer_tour``) tourne dans le thread principal du
processus, pour que ``_thread.interrupt_main()`` (commande ``stop``, même chemin
d'annulation que le Surveillant du CLI) atteigne le tour en cours.

- ``send`` pendant un tour → réponse ``ok {file: true}`` et mise en file (spec §7.5) ;
  le message est injecté avant le tour suivant — jamais deux tours concurrents.
- ``open_session`` / ``new_session`` / ``delete_session`` sont sérialisés comme
  ``compact`` à travers ``file_tours`` : ils mutent la conversation partagée, les
  traiter depuis le thread lecteur pendant un tour corromprait le checkpoint
  (messages écrasés, historique d'une session dans l'autre). Validation des ids
  immédiate (pure), mutation + réponse émises depuis la tâche sérialisée, après
  la fin du tour en cours.
- ``list_models`` (lecture pure) : instantané des slots ``{label, fournisseur,
  prioritaire}`` dans l'ordre courant (index 0 = prioritaire, même sémantique
  que /modeles du CLI) — jamais de réordonnancement ni d'effet sur les tours ;
  lu depuis le thread lecteur comme ``context_info`` (course bénigne : cf.
  commentaire de ``commande_list_models``).
- À la fin de chaque tour, la session active est checkpointée AVANT l'émission
  de ``tour_fin`` (retour test Win11 : l'UI rafraîchit sa liste à tour_fin —
  lire pendant le replace donnait WinError 5) ; le checkpoint porte
  (``interpreter.messages`` + ``historique`` + ``SESSION_OPENCODE``, spec §7.7) ;
  au démarrage, la session ouverte est rechargée et signalée (``session_chargee``).
- ``tour_fin`` porte ``meta`` (spec §4.2) : ``repondu``, ``code_execute``,
  ``temps``, et si le backend les expose (``Etat.appels`` / ``Etat.utilises``,
  même matière que ``pied_de_page``) : ``modele``, ``tokens_entree``,
  ``tokens_sortie``, ``tokens_total``, ``cache``, ``cout`` — absent sinon.
- Une exception inattendue pendant un tour → événement ``erreur`` (jamais de
  propagation) : le checkpoint reste celui du dernier tour terminé.

``boucle(lecteur, ecrivain, injection)`` est le cœur testable ; ``main()`` est le
point d'entrée réel (Task 12) : stdin/stdout + import d'open-interpreter, sans rien
d'autre sur stdout (les logs passent sur stderr).
"""

import base64
import contextlib
import hashlib
import json
import os
import queue
import re
import shutil
import sys
import subprocess
import tempfile
import threading
import time
import _thread
from datetime import date, datetime, timezone

from bridge_consignes import (CONSIGNE_VIE_PRIVEE_LOI,
    CONSIGNE_CONTENU_INTERDIT, CONSIGNE_ACTION_SENSIBLE,
    DEBUT_REGLE_CONFIRMATION, REGLE_CARTE, CONSIGNE_RAISONNEMENT,
    CONSIGNE_CODE_A_MONTRER, CONSIGNE_FORMATEUR, CONSIGNE_MOTS_SIMPLES,
    CONSIGNE_FORMAT_REPONSE, _VERBES_ACTION, _RE_DEMANDE_ACTION,
    _CONSIGNES_OUTILS, MARQUE_OUTILS, CONSIGNE_OUTILS_A_LA_DEMANDE,
    _RE_OUTILS_CHAT, _copie_morceau, separer_marque, _RE_RETENIR_SEUL,
    _RE_AUTRE_DEMANDE, fait_a_retenir, _RE_DIT_FAIT, CONTROLE_ACTION,
    action_inventee, CONSIGNE_CHOIX)
from bridge_pont_commun import (RACINE, InvalidToken, activation,
    module_licence, agent_chat, bridge_alias, bridge_autorisations,
    ecriture, RAISON_ARTICLES, RAISON_MODIFICATION_FICHIER,
    RAISON_SIGNATURE, RAISON_SUPPRESSION_LISTE, analyser_action_sensible,
    commande_pc, demande_souris, geste_souris, phrase_souris,
    proposition_office, semble_ecriture, consignes_browse_navigateur,
    bridge_fournisseurs, bridge_joints, bridge_raisonnement, statut_browse,
    code_vers_contenu_interdit, chiffrer_coffre, SortieEvenements, Memoires,
    appliquer_patches, fixer_garde, fixer_suivi_sortie,
    code_touche_fichier_protege, detecter_secrets, enregistrer_secret_connu,
    hacher_mot_de_passe, masquer, masquer_profond, verifier_mot_de_passe,
    decoder_ligne, encoder_ligne, Sessions, _maintenant_iso,
    identifiant_valide, est_resume, CLES_PARAMETRES, MOTEURS_CONNUS,
    Parametres, Taches, bridge_resume, classeur, corpus, modules_app,
    outils, page_securite, souris, recherche_spontanee, contient_carte_voix,
    extraire_chemins_cartes, Rappels, CONTEXTE_MAX_ORIGINE,
    TEMPERATURE_ORIGINE, SEUIL_JAMAIS, ENV_DONNEES, ENV_COFFRE,
    base_donnees, ENV_APP, dossier_app, DELAI_CORPUS_CHAT,
    MOTS_SANS_RECHERCHE, noter_accord_signature, noter_accord_suppression,
    noter_accord_modification, noter_accord_page_valider,
    accord_modification_present, chemin_coffre_explicite, DOSSIER_SKILLS,
    skills_disponibles, lire_competences, _description_skill,
    SOUVENIRS_MAX_CHARS, NAVIGATEURS, navigateurs_disponibles)
from bridge_pont_accords import PontAccords
from bridge_pont_sessions import PontSessions
from bridge_pont_licence import PontLicence
from bridge_pont_modeles import PontModeles
from bridge_pont_collectes import PontCollectes
from bridge_pont_corpus import PontCorpus
from bridge_pont_consignes import PontConsignes
from bridge_pont_agents import PontAgents


class Pont(PontAccords, PontSessions, PontLicence, PontModeles, PontCorpus, PontCollectes, PontConsignes, PontAgents):
    """État du pont + boucle principale (cœur de ``boucle``)."""

    # Délai maximal d'attente de l'import d'Open Interpreter à
    # l'authentification (lot rapidité) ; injectable en test.
    DELAI_IMPORT = 120.0

    def __init__(self, lecteur, ecrivain, injection=None):
        self.lecteur = lecteur
        self.ecrivain = ecrivain
        self.injection = dict(injection or {})
        self.verrou_ecriture = threading.Lock()
        self.verrou_file = threading.Lock()
        self.file_tours = queue.Queue()     # tours/compacts sérialisés sur le thread principal
        self.en_attente = 0                 # tours en file ou en cours (> 0 = occupé)
        self.authentifie = False
        self._premier_lancement = None      # lot 19-1 : (empreinte, réponse)
        # Lot 19-3 : licence. ``injection["licence"]`` = dict de
        # configuration (vide = chemins réels, clé publique du dépôt,
        # numéro du PC réel) ; absent = pas de garde (tests anciens,
        # même couture que load_coffre/slots — le main réel la pose
        # toujours, aucune variable d'environnement ne la contourne).
        # Les tests injectent leur clé publique et leur numéro de PC.
        self.licence_config = self.injection.get("licence")
        self._vendeur = None                # session « Donner une licence » :
                                            # graine + mot de passe + registre,
                                            # mémoire seulement, jamais émis
        self._planifiee_dite = False
        self.etat = None                    # agent_chat.Etat, créé à l'authentification
        self._env_transmis = False          # un tour a déjà pu lancer le noyau
        self.corpus_prechauffe = False      # lot 14 : corpus.db déjà lu une fois
        self._nws_env_perime = False        # lot 13 : noyau à recréer (env NWS changé)
        self.cles_moteurs = {}           # lot 14b : clés en RAM (jamais en dur)
        # Lot 15 : clés fournisseurs — appli (DPAPI via Go) et coffre, RAM
        # seulement, jamais émises ni journalisées.
        self.cles_fournisseurs_appli = {}
        self.cles_fournisseurs_coffre = {}
        self.derniers_etats_fournisseurs = {}
        self.sortie = None                  # SortieEvenements
        self.voyant = None
        self.interpreter = self.injection.get("interpreter")
        # Lot rapidité : l'import d'Open Interpreter (plusieurs secondes)
        # tourne en arrière-plan dès la création du pont ; la boucle IPC
        # démarre tout de suite et les commandes sans interpréteur
        # (coffre_statut, settings_get, list_sessions…) répondent pendant
        # l'import. Seul authenticate attend sa fin (attendre_interpreter).
        # Chemin injection historique inchangé : un "interpreter" fourni
        # directement ne déclenche aucun import.
        self._import_evenement = None
        self._import_erreur = None
        self._import_echec_message = ""
        importer = self.injection.get("import_interpreter")
        if importer is not None and self.interpreter is None:
            self._import_evenement = threading.Event()
            threading.Thread(target=self._importer_interpreter,
                             args=(importer,), daemon=True,
                             name="pont-import").start()
        self.historique = []
        self.session_active = None
        self.sessions = self.injection.get("sessions")
        self.memoires = self.injection.get("memoires")
        self.parametres_store = self.injection.get("parametres")
        base = base_donnees()
        if base is None:
            if self.sessions is None:
                self.sessions = Sessions()
            if self.memoires is None:
                self.memoires = Memoires()
            self.memoire_globale = agent_chat.FICHIER_MEMOIRE  # repli (M2)
            if self.parametres_store is None:
                self.parametres_store = Parametres()
        else:
            # Portable : tout sous la base ; le backend est patché à
            # l'exécution (l'injection explicite garde la priorité).
            os.makedirs(base, exist_ok=True)
            if self.sessions is None:
                self.sessions = Sessions(os.path.join(base, "sessions"))
            if self.memoires is None:
                self.memoires = Memoires(os.path.join(base, "memoires"))
            self.memoire_globale = os.path.join(base, "memoire.txt")
            agent_chat.FICHIER_MEMOIRE = self.memoire_globale
            agent_chat.COFFRE = (chemin_coffre_explicite()
                                 or os.path.join(base, "coffre.enc"))
            if self.parametres_store is None:
                self.parametres_store = Parametres(
                    os.path.join(base, "parametres.json"))
        self.parametres = self.parametres_store.charger(skills=skills_disponibles())
        # Lots 8 à 12 : dossier des données de l'app (injection = tests).
        self.dossier_app = os.path.abspath(
            self.injection.get("dossier_app") or dossier_app())
        # Lot 9 : tâches + résumé du matin.
        self.taches = self.injection.get("taches") or Taches(
            os.path.join(self.dossier_app, "taches.json"))
        self.tour_resume = False            # tour « résumé du matin » en cours
        self.resume_en_file = False         # un résumé est déjà en file
        self.resume_discret = False         # résumé automatique : tour invisible
        self.arret_planificateur = threading.Event()
        # Lot 11 : corpus de documents (index dans <données>/corpus.db).
        self.corpus_base = os.path.join(self.dossier_app, "corpus.db")
        self.corpus_verrou = threading.Lock()   # jamais deux indexations à la fois
        self.corpus_en_cours = False
        self.corpus_derniere = None             # time.monotonic() de la dernière fin
        self.corpus_erreur = ""
        self.corpus_nb = None                   # documents indexés (cache des consignes)
        self.corpus_sous_dossiers = None        # comptages par sous-dossier (cache consignes)
        # Lot 11b : dossier par défaut <données>/rag/ + ses 5 tiroirs, créés
        # au démarrage seulement si aucun dossier choisi (jamais dans un
        # dossier choisi par l'utilisateur, jamais d'écrasement).
        if not self.corpus_dossier_choisi():
            try:
                corpus.preparer_dossier_defaut(self.corpus_dossier_defaut())
            except OSError as e:
                print(f"corpus : dossier par défaut inaccessible : {e}",
                      file=sys.stderr)
        self.auth_en_cours = False              # pas d'indexation pendant l'auth
        # Lot 19-50 : ses collectes, copiées sur ce PC (corpus-nws).
        self.collectes_en_cours = False
        self.sources_proposees = []             # extraits donnés à SAM ce tour
        self.collectes_essai = None             # time.monotonic() du dernier essai
        self.noter_collectes()
        # Lot 12 : rappels (les bulles sont affichées par l'app Go).
        self.rappels = Rappels(self.dossier_app)
        # Lot 19-20 : classeur de SAM, commun à toutes les discussions ; une
        # seule prise de notes à la fois, en fil de fond, jamais bloquante.
        self.classeur = self.injection.get("classeur") or classeur.Classeur(
            self.dossier_app)
        self._note_classeur_verrou = threading.Lock()
        self._note_classeur_en_cours = False
        self._refus_ce_tour = 0
        self._note_du_tour = None
        self._chats_avec_outils = set()
        self.etat_pont = {}                 # continuer_event / continuer_valeur (bridge_patches)
        # Lot 14m : raisonnement par modèle + catalogue OpenRouter en cache/fond.
        self.etat_pont["raisonnement"] = dict(self.parametres.get("raisonnement") or {})
        if "catalogue_openrouter" in self.injection:
            self.catalogue_openrouter = self.injection.get("catalogue_openrouter")
        else:
            self.catalogue_openrouter = bridge_raisonnement.lire_cache(self.dossier_app)
            if (not bridge_raisonnement.cache_frais(self.dossier_app)
                    and self.injection.get("configurer", True)):
                bridge_raisonnement.lancer_rafraichissement(
                    self.dossier_app, self._recevoir_catalogue)
        self.etat_pont["catalogue_openrouter"] = self.catalogue_openrouter
        self.autorisation_session = False   # volet (lot 2) : écritures autorisées
                                            # pour la session en cours (RAM, reset
                                            # nouvelle/ouverture de session)
        self.depenses_total = 0.0           # lot 3 : cumul des coûts des tours
        self.depenses_sessions = {}         # lot 3 : id session -> coût cumulé
        self.choix_modele_manuel = False    # set_model manuel post-auth : le
                                            # prioritaire ne l'écrase plus
        self.tour_actif = False             # un tour tourne (thread dédié, lot 11d)
        self._code_vu_ce_tour = False       # un bloc est passé devant la garde
        self._chauffe = None                # moteur Python qui démarre en fond
        self._chauffe_numero = 0
        self._chauffe_verrou = threading.Lock()
        self.dernier_tour_fin = 0.0         # lot 19-5 : SAM libre depuis
        # Lot 11d : arrêt fiable + garde-fous + synthèse.
        self.epoque_tour = 0                # change à la fin forcée (palier 3)
        self.tour_thread = None             # thread du tour en cours
        self.tour_epoque = -1               # époque du tour en cours
        self.executions_tour = 0            # blocs de code exécutés ce tour
        self.arrets_tour = 0                # appuis Arrêter ce tour (2 = sec)
        self.arret_raison = None            # "bouton" | "garde-fou" | None
        self.synthese_en_cours = False
        self.tour_debut_ts = 0.0
        self.tour_cid = None
        self.horloge = time.time            # injectable (tests durée max)
        self.zombies = set()                # idents des threads de tour abandonnés
        self.fils_zombies = []              # leurs Thread, attendus avant l'item suivant
        self.godmode_actif = False          # lot 11h, conversation en cours seulement
        # Lot 19-5 : travail autonome. Accords/refus portés par le travail
        # (session), fichiers créés par SAM, étapes reportées, substitution
        # des exécutions refusées, suivi de progrès, messages pendant le
        # travail. Tout en RAM, reset au changement de session.
        self.accords_travail = set()        # (genre, portée) déjà accordés
        self.refus_travail = set()          # (genre, portée) refusés : sans carte
        self.codes_refuses = set()          # hash des blocs refusés/reportés
        self.joints = bridge_joints.Joints()    # lot 19-34, mode Chat
        self.fichiers_crees = {}            # chemin créé par SAM -> identité
        self.creations_attendues = set()    # à vérifier après le bloc
        self.etapes_reportees = {}          # id -> {code, langage, phrase, effets}
        self._compteur_etape = 0
        self.preaccords = {}                # hash code -> effets (reprise, une fois)
        self.blocage_execution = None       # sortie rendue à la place du bloc refusé
        self.variables_noyau = {}           # textes connus posés par les blocs précédents
        self.cwd_noyau = os.getcwd()        # "" dès qu'un bloc a pu changer de dossier
        self._creations_bloc = set()
        self.notes_en_attente = []          # notes pour la prochaine exécution
        self.messages_pendant_travail = []  # {texte, vocal, id, injecte}
        self.executions_suivi = []          # {code_hash, sortie_hash, echec}
        self._code_en_cours_hash = None
        self._sans_progres = 0
        self.plafond_atteint = None         # "executions" | "duree" | None
        self.attente_mot_de_passe = False
        self.reserves_flux = {}             # nom de flux → fin non émise (masquage flux)
        # Lot 19-51 : agents de SAM (moteur, groupe en cours, non-lus).
        self._agents_init()

    # ── émission (sérialisée : lecteur et tours écrivent tous les deux) ──
    def emettre(self, objet):
        # Lot 11d : un thread de tour abandonné (palier 3, époque dépassée)
        # n'écrit plus rien — ni événements, ni session (voir faire_tour).
        # Par ident (et pas « thread du tour courant ») : un zombie reste muet
        # même après le démarrage du tour suivant.
        if threading.get_ident() in self.zombies:
            return
        if getattr(self, "resume_discret", False) and isinstance(objet, dict) \
                and objet.get("name") in self.EVENEMENTS_DU_TOUR:
            return
        # Lot 19-51 : tour qui annonce un résultat dans une autre
        # discussion — rien de son tour dans la discussion ouverte ;
        # agents_etat / agents_resultat_pret / non_lus passent.
        if getattr(self, "agents_tour_discret", False) \
                and isinstance(objet, dict) \
                and objet.get("name") in self.EVENEMENTS_DU_TOUR:
            return
        if isinstance(objet, dict) and objet.get("name") == "refus":
            self._refus_ce_tour = getattr(self, "_refus_ce_tour", 0) + 1
        # Masquage + réserves sous le même verrou que l'écriture : lecteur et
        # tours émettent en parallèle, l'ordre et les réserves restent cohérents.
        with self.verrou_ecriture:
            objet = self._masquer_evenement(objet)
            if objet is not None:
                self.ecrivain(objet)

    # Résumé du matin automatique : rien de son tour ne va dans la discussion
    # ouverte à l'écran ; seul « resume_pret » l'annonce.
    EVENEMENTS_DU_TOUR = frozenset((
        "session_chargee", "tour_debut", "tour_fin", "texte_delta",
        "raisonnement_delta", "exec_output", "ligne_propre", "ligne", "statut",
        "statut_efface", "modele_relais", "suite_proposee", "refus",
        "classeur_note", "classeur_limite"))

    FLUX_MASQUES = ("texte_delta", "exec_output", "raisonnement_delta")

    def _vider_reserves(self, sauf=None):
        """Émet (masquée) la fin retenue de chaque flux, sauf ``sauf``.
        Appelé avant tout autre événement : l'ordre d'affichage est gardé
        et un flux ne déborde jamais dans l'autre."""
        for nom in self.FLUX_MASQUES:
            entree = self.reserves_flux.get(nom)
            if nom != sauf and entree:
                # appelé sous verrou_ecriture (emettre)
                texte, extra = entree if isinstance(entree, tuple) else (entree, {})
                self.reserves_flux.pop(nom)
                self.ecrivain({"name": nom, **extra, "texte": masquer(texte)})

    def _masquer_evenement(self, objet):
        """Lot 11h : masque les secrets émis vers l'UI. En flux (texte_delta /
        exec_output, une réserve par flux), la fin non encore émise reste en
        réserve (≥ 80 car. ou jusqu'au dernier espace) pour qu'un secret coupé
        entre deltas soit masqué sur le texte accumulé ; toute autre émission
        (ou l'autre flux) vide d'abord les réserves."""
        if not isinstance(objet, dict):
            return objet
        nom = objet.get("name")
        if nom in self.FLUX_MASQUES and isinstance(objet.get("texte"), str):
            self._vider_reserves(sauf=nom)
            avant = self.reserves_flux.get(nom, "")
            avant = avant[0] if isinstance(avant, tuple) else avant
            accumule = avant + objet["texte"]
            coupe = max(accumule.rfind(" "), accumule.rfind("\n"))
            extra = {k: v for k, v in objet.items() if k not in ("name", "texte")}
            if len(accumule) - coupe <= 80:
                self.reserves_flux[nom] = (accumule, extra)
                return None
            sure = accumule[:coupe + 1]
            self.reserves_flux[nom] = (accumule[coupe + 1:], extra)
            return {**objet, "texte": masquer(sure)}
        # statut/statut_efface (voyant, très fréquents) n'entrent pas dans le
        # fil du texte : ils ne vident pas les réserves.
        if nom not in ("statut", "statut_efface"):
            self._vider_reserves()
        return masquer_profond(objet)

    def repondre(self, commande, nom="ok", **champs):
        self.emettre({"name": nom, "id": commande.get("id"), **champs})

    def repondre_sans_masquage(self, commande, nom="ok", **champs):
        """Réponse IPC locale portant un secret par contrat (lot 19-1 :
        code d'activation affiché une fois, clé à ranger en DPAPI par Go).
        Le masquage des secrets connus la rendrait inutilisable ; elle ne
        part que vers l'appli Go sur ce canal, jamais dans la conversation
        ni les journaux. Réservé aux réponses ok d'activation_creer et
        premier_lancement — les erreurs passent par ``repondre``."""
        with self.verrou_ecriture:
            self._vider_reserves()
            self.ecrivain({"name": nom, "id": commande.get("id"), **champs})

    # ── cycle de vie ──
    def executer(self):
        self.migrer_memoire_globale()
        patches = appliquer_patches(agent_chat, self.emettre, self.etat_pont)
        fixer_garde(self.garde_ecriture)
        fixer_suivi_sortie(self._suivi_sortie)
        try:
            self.restaurer_session_ouverte()
            lecteur = threading.Thread(target=self.lire_commandes, daemon=True,
                                       name="pont-lecteur")
            lecteur.start()
            if self.injection.get("planificateur", True):
                threading.Thread(target=self.planificateur, daemon=True,
                                 name="pont-planificateur").start()
            self.boucle_tours()             # thread principal : interrupt_main l'atteint
        finally:
            self.arret_planificateur.set()
            patches["desappliquer"]()

    @staticmethod
    def _reactions_valides(brut):
        if not isinstance(brut, dict):
            return {}
        valides = {}
        for cle, valeur in list(brut.items())[:500]:
            if (isinstance(cle, str) and 1 <= len(cle) <= 64
                    and all(c.isalnum() or c in "_-" for c in cle)
                    and isinstance(valeur, int) and not isinstance(valeur, bool)
                    and valeur in (1, -1)):
                valides[cle] = valeur
        return valides

    @staticmethod
    def _raisonnements_valides(brut):
        """Raisonnements enregistrés {clé: {texte, duree}} : 50 réponses au
        plus (les plus récentes), 20 000 caractères chacune. Ancienne
        session sans le champ : {}."""
        if not isinstance(brut, dict):
            return {}
        valides = {}
        for cle, valeur in list(brut.items())[-50:]:
            if not (isinstance(cle, str) and 1 <= len(cle) <= 64
                    and all(c.isalnum() or c in "_-" for c in cle)):
                continue
            if isinstance(valeur, dict):
                texte = valeur.get("texte")
                duree = valeur.get("duree")
            else:
                texte, duree = valeur, None
            if not isinstance(texte, str) or not texte:
                continue
            entree = {"texte": texte[:20_000]}
            if isinstance(duree, (int, float)) and not isinstance(duree, bool):
                entree["duree"] = round(float(duree), 1)
            valides[cle] = entree
        return valides

    @staticmethod
    def _cle_demande(texte, precedentes):
        """Même clé que les pouces côté app (cleReactionDemande) : empreinte
        de la demande normalisée + numéro d'occurrence."""
        def normaliser(t):
            t = str(t or "")
            if re.match(r"RÉSUMÉ DU MATIN — \d{2}/\d{2}/\d{4}", t):
                t = "Résumé du matin"
            # Lot 19-51 : message interne d'annonce de résultat.
            m = re.match(r"\[RÉSULTAT AGENTS — ([^\]]+)\]", t)
            if m:
                t = "Résultat : " + m.group(1)
            return re.sub(r"\s+", " ", t).strip()
        cible = normaliser(texte)
        occurrence = 1 + sum(1 for d in precedentes if normaliser(d) == cible)
        def imul(a, b):
            return ((a & 0xFFFFFFFF) * (b & 0xFFFFFFFF)) & 0xFFFFFFFF
        h1, h2 = 0xDEADBEEF, 0x41C6CE57
        octets = cible.encode("utf-16-be", "surrogatepass")
        for i in range(0, len(octets), 2):
            c = (octets[i] << 8) | octets[i + 1]
            h1 = imul(h1 ^ c, 2654435761)
            h2 = imul(h2 ^ c, 1597334677)
        h1 = imul(h1 ^ (h1 >> 16), 2246822507) ^ imul(h2 ^ (h2 >> 13), 3266489909)
        h2 = imul(h2 ^ (h2 >> 16), 2246822507) ^ imul(h1 ^ (h1 >> 13), 3266489909)
        return f"d-{h2:08x}{h1:08x}-{occurrence}"

    def _preparer_raisonnement_tour(self, texte):
        precedentes = []
        session = self.session_active or {}
        for m in session.get("messages") or []:
            if isinstance(m, dict) and m.get("role") == "user":
                precedentes.append(agent_chat.contenu_texte(m))
        self.etat_pont["raisonnement_cle"] = self._cle_demande(texte, precedentes)
        self.etat_pont["raisonnement_tour"] = {
            "texte": "", "modele": None, "debut": None, "fin": None, "tronque": False}

    @staticmethod
    def _cartes_valides(brut):
        """Lot 19-57 : meta.cartes nettoyée (20 au plus) — url https
        seulement, image https ou vide, prix vu / vu_liste / a_verifier / vide.
        Même filtre à la production, à l'enregistrement avec la
        discussion et à la réouverture."""
        cartes = []
        for c in brut if isinstance(brut, list) else []:
            if len(cartes) >= 20:
                break
            if not isinstance(c, dict):
                continue
            url = c.get("url")
            if not isinstance(url, str) \
                    or not url.lower().startswith("https://"):
                continue
            image = c.get("image")
            cartes.append({
                "url": url[:600],
                "valeur": c["valeur"][:120]
                if isinstance(c.get("valeur"), str) else "",
                "image": image[:600] if isinstance(image, str)
                and image.lower().startswith("https://") else "",
                "prix": c["prix"] if c.get("prix") in
                ("vu", "vu_liste", "a_verifier", "") else "",
            })
        return cartes

    @staticmethod
    def _metas_valides(brut):
        """Lignes « Données » enregistrées {clé de la réponse: meta} : 200
        réponses au plus, champs connus seulement. Ancienne session : {}."""
        if not isinstance(brut, dict):
            return {}
        valides = {}
        for cle, meta in list(brut.items())[-200:]:
            if not (isinstance(cle, str) and 1 <= len(cle) <= 64
                    and all(c.isalnum() or c in "_-" for c in cle)
                    and isinstance(meta, dict)):
                continue
            propre = {c: meta[c] for c in ("repondu", "code_execute", "arrete")
                      if isinstance(meta.get(c), bool)}
            for c in ("temps", "tokens_entree", "tokens_sortie", "tokens_total",
                      "cache", "cout"):
                if isinstance(meta.get(c), (int, float)) and not isinstance(meta[c], bool):
                    propre[c] = meta[c]
            for c in ("modele", "modele_reel", "fournisseur"):
                if isinstance(meta.get(c), str):
                    propre[c] = meta[c][:200]
            sources = [{"titre": s["titre"][:200],
                        "url": s["url"][:600] if s["url"].startswith("http") else ""}
                       for s in (meta.get("sources") if isinstance(meta.get("sources"), list)
                                 else [])[:6]
                       if isinstance(s, dict) and isinstance(s.get("titre"), str)
                       and isinstance(s.get("url"), str)]
            if sources:
                propre["sources"] = sources
            sans_preuve = [v[:60] for v in (
                meta.get("non_verifie")
                if isinstance(meta.get("non_verifie"), list) else [])[:8]
                if isinstance(v, str)]
            if sans_preuve:
                propre["non_verifie"] = sans_preuve
            cartes = Pont._cartes_valides(meta.get("cartes"))
            if cartes:
                propre["cartes"] = cartes
            # Lot 19-51 : temps, modèle et coût de chaque agent dans
            # le volet « Données » (cout absent/None = inconnu).
            agents = []
            for a in (meta.get("agents")
                      if isinstance(meta.get("agents"), list) else [])[:8]:
                if not isinstance(a, dict):
                    continue
                ligne = {c: a[c][:200] for c in
                         ("agent", "nom", "titre", "etat", "modele",
                          "fournisseur") if isinstance(a.get(c), str)}
                if isinstance(a.get("duree_s"), (int, float)) \
                        and not isinstance(a.get("duree_s"), bool):
                    ligne["duree_s"] = a["duree_s"]
                ligne["cout"] = a["cout"] if isinstance(
                    a.get("cout"), (int, float)) \
                    and not isinstance(a.get("cout"), bool) else None
                agents.append(ligne)
            if agents:
                propre["agents"] = agents
                if isinstance(meta.get("agents_cout_total"),
                              (int, float)):
                    propre["agents_cout_total"] = \
                        meta["agents_cout_total"]
                propre["agents_cout_inconnu"] = bool(
                    meta.get("agents_cout_inconnu"))
            if "temps" in propre:       # l'écran l'affiche toujours
                valides[cle] = propre
        return valides

    def _enregistrer_meta(self, meta):
        """Garde la ligne « Données » du tour avec la discussion : sans cela
        elle disparaissait dès qu'on la rouvrait."""
        cle = self.etat_pont.get("raisonnement_cle")
        if not cle or self.session_active is None:
            return
        metas = self._metas_valides(self.session_active.get("metas"))
        metas.pop(cle, None)
        metas[cle] = meta
        self.session_active["metas"] = self._metas_valides(metas)

    def _enregistrer_raisonnement(self):
        """Range le raisonnement du tour dans la session (à part des
        messages, masqué, borné) ; renvoie {cle, duree} ou None."""
        try:
            flush = self.etat_pont.get("raisonnement_flush")
            if callable(flush):
                flush()
            tour = self.etat_pont.get("raisonnement_tour") or {}
            texte = tour.get("texte") or ""
            cle = self.etat_pont.get("raisonnement_cle")
            session = self.session_active
            if not texte or not cle or session is None:
                return None
            duree = None
            if tour.get("debut") is not None and tour.get("fin") is not None:
                duree = round(max(0.0, tour["fin"] - tour["debut"]), 1)
            raisonnements = self._raisonnements_valides(session.get("raisonnements"))
            raisonnements.pop(cle, None)
            entree = {"texte": masquer(texte)[:20_000]}
            if duree is not None:
                entree["duree"] = duree
            raisonnements[cle] = entree
            while len(raisonnements) > 50:
                raisonnements.pop(next(iter(raisonnements)))
            session["raisonnements"] = raisonnements
            return {"cle": cle, "duree": duree}
        except Exception:
            return None

    @staticmethod
    def _session_est_resume(session):
        return est_resume(session)

    def restaurer_session_ouverte(self):
        """Au démarrage : la session la plus récente est rechargée (spec §7.7),
        SAUF si c'est un résumé du matin (lot 14h) : une vierge est alors
        préparée, non enregistrée tant qu'aucun message n'est envoyé (deux
        lancements vides = aucune nouvelle session)."""
        entrees = self.sessions.lister()
        if entrees:
            session = self.sessions.lire(entrees[0]["id"])
            if session is not None and not self._session_est_resume(session):
                self.activer_session(session)
                # Lot 19-51 : groupe arrêté avec l'appli, dit au retour.
                self._agents_retour_fermeture()
                return
        self.session_active = self.sessions.creer()
        self.session_active["session_opencode"] = agent_chat.SESSION_OPENCODE
        self.basculer_memoire(self.session_active)
        self._agents_retour_fermeture()

    def _reset_travail_19_5(self):
        """Lot 19-5 : nouveau travail — accords, refus, créations et étapes
        reportées de la session précédente ne valent plus."""
        self.accords_travail = set()
        self.refus_travail = set()
        self.codes_refuses = set()
        self.fichiers_crees = {}
        self.creations_attendues = set()
        self.etapes_reportees = {}
        self.preaccords = {}
        self.blocage_execution = None
        self.notes_en_attente = []
        self.messages_pendant_travail = []
        self.executions_suivi = []
        self._sans_progres = 0
        self.plafond_atteint = None

    def activer_session(self, session):
        """Charge une session : messages, historique, SESSION_OPENCODE réutilisé (§7.8)."""
        self.autorisation_session = False   # volet (lot 2) : RAM de session seulement
        self._reset_travail_19_5()
        self.basculer_memoire(session)
        self.session_active = session
        if self.interpreter is not None:
            self.interpreter.messages = list(session.get("messages") or [])
        self.historique = list(session.get("historique") or [])
        code = session.get("session_opencode")
        if code:
            agent_chat.SESSION_OPENCODE = code
        # Fix B (revue, spec §7.2) : le transcript rejouable part avec
        # session_chargee — rouvrir une session n'est plus un déroulé vide.
        self.emettre({"name": "session_chargee", "titre": session.get("titre", ""),
                      "session": session.get("id", ""),
                      "messages": self.transcript_de(session),
                      "reactions": self._reactions_valides(session.get("reactions")),
                      "reglages": bridge_alias.valider_session(session.get("reglages")),
                      "raisonnements": self._raisonnements_valides(session.get("raisonnements")),
                      "metas": self._metas_valides(session.get("metas")),
                      # Lot 19-51 : bloc des agents de cette
                      # discussion (encore là après redémarrage).
                      "agents_blocs": self._agents_blocs_discussion(
                          session.get("id"))})

    @staticmethod
    def transcript_de(session):
        """Transcript rejouable côté app (AFFICHAGE seulement — historique et
        envois au modèle inchangés) : user/assistant + sorties console
        (role computer) dans l'ordre réel, pour les rendre en appels repliés
        au rechargement (lot 11c-bis). Sorties plafonnées à 20 000 caractères.
        system exclu. Contenu vide après extraction → exclu."""
        entrees = []
        for m in (session.get("messages") or []):
            if not isinstance(m, dict):
                continue
            role = m.get("role")
            if role == "computer" or m.get("type") == "console":
                contenu = agent_chat.contenu_texte(m)
                if contenu:
                    if len(contenu) > 20000:
                        contenu = contenu[:20000] + "\n… [sortie tronquée]"
                    entrees.append({"role": "computer", "content": contenu})
            elif role in ("user", "assistant"):
                contenu = agent_chat.contenu_texte(m)
                if contenu and role == "assistant" and m.get("type") == "code":
                    # Open Interpreter stocke le code SANS fence : on la remet
                    # pour que l'app l'affiche en « Code exécuté » repliable.
                    langue = str(m.get("format") or "python")
                    contenu = f"```{langue}\n{contenu.rstrip()}\n```"
                if contenu:
                    entrees.append({"role": role, "content": contenu})
        return entrees

    # ── thread lecteur IPC ──
    def lire_commandes(self):
        while True:
            try:
                commande = self.lecteur()
            except Exception:
                commande = None             # lecteur en panne = fin de flux
            if commande is None:
                break
            try:
                self.traiter_commande(commande)
            except Exception as e:      # noqa : une commande ne doit jamais tuer le lecteur
                self.repondre(commande, "erreur", message=str(e))
        self.arret_planificateur.set()
        self.file_tours.put(("fin", None, None))

    def traiter_commande(self, commande):
        nom = commande.get("name")
        # Lot 19-3 : refus licence dans le pont, avant tout appel à un
        # modèle (tableau section 6 du brief). L'écran ne fait
        # qu'expliquer ; Go refuse aussi de son côté.
        refus = self.refus_licence(self._categorie_commande(nom))
        if refus:
            self.repondre(commande, "erreur", message=refus,
                          licence=self.verdict_licence().get("etat", ""))
            return
        if nom == "ping":
            # Détection d'un agent gelé (lot robustesse) : réponse immédiate.
            self.repondre(commande)
        elif nom == "send":
            self.commande_send(commande)
        elif nom in ("godmode_definir", "godmode_deverrouiller", "godmode_verrouiller", "godmode_statut"):
            self.commande_godmode(commande)
        elif nom in ("cache_statut", "cache_vider"):
            self.commande_cache(commande)
        elif nom == "nws_cle":
            # Lot 13 : clé transmise par Go, jamais émise ni journalisée.
            cle = str(commande.get("cle") or "")
            url = str(commande.get("url") or "")
            if cle != os.environ.get("MAREXGEN_NWS_CLE", ""):
                self._nws_env_perime = True
            if cle:
                os.environ["MAREXGEN_NWS_CLE"] = cle
                enregistrer_secret_connu(cle)
            else:
                os.environ.pop("MAREXGEN_NWS_CLE", None)
            if cle:
                self.cles_moteurs["nws"] = cle
                self._oublier_etat("nws")
            else:
                self.cles_moteurs.pop("nws", None)
            if url:
                self._fixer_url_moteur("nws", url)
            self.repondre(commande)
        elif nom == "recherche_cles":
            self.commande_recherche_cles(commande)
        elif nom == "moteur_tester":
            self.commande_moteur_tester(commande)
        elif nom == "moteurs_statut":
            self.repondre(commande, etat=self._lire_etat_moteurs())
        elif nom == "fournisseurs_cles":
            self.commande_fournisseurs_cles(commande)
        elif nom == "fournisseurs_etat":
            self.repondre(commande, fournisseurs=self._fournisseurs_etat())
        elif nom == "fournisseur_tester":
            self.commande_fournisseur_tester(commande)
        elif nom == "stop":
            self.commande_stop(commande)
        elif nom in ("continue", "continuer_travail"):
            self.commande_continue(commande)
        elif nom == "reprendre_etape":
            self.commande_reprendre_etape(commande)
        elif nom == "recherche_spontanee_refuser":
            ok = recherche_spontanee.refuser(
                self.dossier_app, str(commande.get("id") or ""))
            self.repondre(commande, refuse=bool(ok))
        elif nom == "autorisation_reponse":
            self.commande_autorisation_reponse(commande)
        elif nom == "authenticate":
            self.commande_authenticate(commande)
        elif nom == "list_sessions":
            self.repondre(commande, sessions=self._agents_liste_sessions(
                self.sessions.lister()))
        elif nom == "agents_repondre_maintenant":
            self.commande_agents_repondre_maintenant(commande)
        elif nom == "agents_arreter":
            self.commande_agents_arreter(commande)
        elif nom == "agents_etat":
            self.commande_agents_etat(commande)
        elif nom == "fenetre_etat":
            self.commande_fenetre_etat(commande)
        elif nom == "discussion_lue":
            self.commande_discussion_lue(commande)
        elif nom == "resume_lire":
            self.commande_resume_lire(commande)
        elif nom == "open_session":
            self.commande_open_session(commande)
        elif nom == "reaction":
            self.commande_reaction(commande)
        elif nom == "rename_session":
            self.commande_rename_session(commande)
        elif nom == "delete_session":
            self.commande_delete_session(commande)
        elif nom == "new_session":
            self.commande_new_session(commande)
        elif nom in ("memory_add", "memory_list", "memory_delete", "memory_count"):
            # M2 : sérialisées avec tours/sessions — une lecture immédiate verrait
            # la session d'avant pendant un switch (open/new en file).
            with self.verrou_file:
                self.en_attente += 1
                self.file_tours.put(("memory", commande, None))
        elif nom == "skills_list":
            self.repondre(commande, competences=lire_competences())
        elif nom == "depenses":
            self.commande_depenses(commande)
        elif nom == "coffre_statut":
            self.commande_coffre_statut(commande)
        elif nom == "coffre_creer":
            self.commande_coffre_creer(commande)
        elif nom == "activation_creer":
            self.commande_activation_creer(commande)
        elif nom == "premier_lancement":
            self.commande_premier_lancement(commande)
        elif nom in ("licence_vendeur_etat", "licence_vendeur_deverrouiller",
                     "licence_vendeur_creer", "licence_vendeur_registre",
                     "licence_vendeur_renouveler"):
            self.commande_licence_vendeur(commande)
        elif nom == "navigateurs":
            self.repondre(commande, navigateurs=navigateurs_disponibles())
        elif nom == "browse_statut":
            self.repondre(commande, **statut_browse())
        elif nom == "context_info":
            self.commande_context_info(commande)
        elif nom == "compact":
            self.commande_compact(commande)
        elif nom == "list_models":
            self.commande_list_models(commande)
        elif nom == "set_model":
            self.commande_set_model(commande)
        elif nom == "session_reglages":
            self.commande_session_reglages(commande)
        elif nom == "settings_get":
            # Lot 19-51 : parametres.agents ne garde que les
            # changements ; les textes d'origine partent à côté,
            # pour le volet « Agents » (retour à l'original).
            import agents_reglages as _agents_reglages
            self.repondre(commande, parametres=self.parametres,
                          source="lecture",
                          agents_defauts=_agents_reglages.defauts(),
                          agents_limites=_agents_reglages.LIMITES,
                          agents_monnaies=list(
                              _agents_reglages.MONNAIES))
        elif nom == "settings_set":
            self.commande_settings_set(commande)
        elif nom in ("taches_lister", "tache_ajouter", "tache_basculer", "tache_supprimer", "tache_date"):
            self.commande_taches(commande)
        elif nom == "corpus_statut":
            self.repondre(commande, corpus=self.statut_corpus())
        elif nom == "corpus_indexer":
            # Après écriture/retrait d'un article lu : incrémental,
            # jamais la relecture complète de corpus_reindexer.
            self.lancer_indexation()
            self.repondre(commande, corpus=self.statut_corpus())
        elif nom == "corpus_reindexer":
            if not self.corpus_dossier():
                self.repondre(commande, "erreur", message="aucun dossier de corpus choisi")
            else:
                self.lancer_indexation(forcer=True)
                self.repondre(commande, corpus=self.statut_corpus())
        elif nom == "corpus_chercher":
            question = str(commande.get("question") or "")
            dossier = str(commande.get("dossier") or "").strip()
            try:
                resultats = corpus.chercher(
                    question, 5, self.corpus_base,
                    dossiers=[dossier] if dossier else None)
            except Exception as e:      # noqa : une commande reçoit toujours une réponse
                self.repondre(commande, "erreur", message=f"recherche impossible : {e}")
                return
            self.repondre(commande, corpus_resultats=resultats, question=question)
        elif nom == "traduire_texte":
            with self.verrou_file:
                self.en_attente += 1
                self.file_tours.put(("traduire", commande, commande.get("id")))
        elif nom in ("rappels_lister", "rappel_ajouter", "rappel_supprimer"):
            self.commande_rappels(commande)
        elif nom in ("classeur_lister", "classeur_lire", "classeur_corriger",
                     "classeur_fait_supprimer", "classeur_renommer",
                     "classeur_supprimer", "classeur_privee",
                     "classeur_restaurer", "classeur_annuler_note"):
            self.commande_classeur(commande)
        elif nom == "resume_matin_lancer":
            if not self.authentifie:
                self.repondre(commande, "erreur", message="non authentifié")
            elif self.verifier_resume_matin(force=True):
                self.repondre(commande, resume_matin=True)
            else:
                self.repondre(commande, "erreur", message="un résumé du matin est déjà en cours")
        else:
            self.repondre(commande, "erreur", message=f"commande inconnue : {nom}")

    # ── commandes de conversation ──
    def commande_send(self, commande):
        if not self.authentifie:
            self.repondre(commande, "erreur", message="non authentifié")
            return
        texte = str(commande.get("texte") or "").strip()
        if not texte:
            self.repondre(commande, "erreur", message="texte vide")
            return
        # Lot 11h défense en profondeur : en attente de mot de passe, tout
        # send est une tentative Godmode, jamais mis en file ni enregistré.
        if self.attente_mot_de_passe:
            self._godmode_tenter(commande, texte)
            return
        if texte == "/hajrudin":
            self._godmode_demander(commande)
            return
        if texte == "/hajrudin off":
            self.godmode_actif = False
            self.attente_mot_de_passe = False
            self.emettre({"name": "godmode", "actif": False, "attente": False})
            self.repondre(commande)
            return
        if detecter_secrets(texte):
            self.emettre({"name": "secret_bloque"})
            self.repondre(commande, "erreur", message="secret_bloque")
            return
        if getattr(self, "agents_tour_discret", False):
            # Lot 19-51 : pendant le tour qui annonce un résultat
            # dans une autre discussion, un message part dans la
            # file comme un tour normal (discussion ouverte), jamais
            # dans messages_pendant_travail de la mauvaise discussion.
            with self.verrou_file:
                self.en_attente += 1
                self.file_tours.put(
                    ("tour", (texte, commande.get("vocal") is True),
                     commande.get("id")))
            self.repondre(commande, file=True)
            return
        if self.tour_actif and not self.tour_resume:
            # Lot 19-5 : message pendant le travail — pris en compte à
            # l'étape suivante (note dans la prochaine sortie d'exécution),
            # sans arrêter ni mettre un tour entier en file. S'il n'a pas
            # pu être injecté avant la fin du tour, faire_tour le remet en
            # file comme un tour normal (rien n'est perdu).
            self.messages_pendant_travail.append({
                "texte": texte, "vocal": commande.get("vocal") is True,
                "id": commande.get("id"), "injecte": False})
            self.repondre(commande, file=True, etape_suivante=True)
            return
        with self.verrou_file:
            en_file = self.en_attente > 0
            self.en_attente += 1
            self.file_tours.put(("tour", (texte, commande.get("vocal") is True), commande.get("id")))
        if en_file:
            self.repondre(commande, file=True)
        else:
            self.repondre(commande)

    # Lot 11d : paliers d'arrêt (injectables en test).
    DELAI_PALIER2 = 5.0     # terminer le noyau
    DELAI_PALIER3 = 15.0    # fin de tour forcée
    DELAI_SYNTHESE = 30.0   # synthèse bornée

    def _interrompre_noyau(self):
        """Palier 1 : computer.stop() (finish_flag) + interrupt_kernel direct
        sur les langages actifs ayant un km (API OI 0.4.3 vérifiée)."""
        try:
            computer = getattr(self.interpreter, "computer", None)
            if computer is None:
                return
            try:
                computer.stop()
            except Exception:
                pass
            terminal = getattr(computer, "terminal", None)
            for langage in list(getattr(terminal, "_active_languages", {}).values()):
                km = getattr(langage, "km", None)
                if km is not None:
                    try:
                        km.interrupt_kernel()
                    except Exception:
                        pass
        except Exception:
            pass

    def _chauffer_python(self):
        """Démarre le noyau Python pendant que le modèle répond : l'attente
        (plusieurs secondes sous Windows) ne s'ajoute plus à la première
        action. Appelé après l'environnement, dont le noyau hérite."""
        computer = getattr(self.interpreter, "computer", None)
        terminal = getattr(computer, "terminal", None)
        actifs = getattr(terminal, "_active_languages", None)
        if not isinstance(actifs, dict) or "python" in actifs \
                or (self._chauffe is not None and self._chauffe.is_alive()):
            return
        with self._chauffe_verrou:
            self._chauffe_numero += 1
            numero = self._chauffe_numero

        def travail():
            try:
                moteur = terminal.get_language("python")(computer)
            except Exception:
                return              # l'exécution le démarrera, comme avant
            with self._chauffe_verrou:
                garder = numero == self._chauffe_numero and "python" not in actifs
                if garder:
                    actifs["python"] = moteur
            if not garder:          # arrêt demandé entre-temps
                try:
                    moteur.terminate()
                except Exception:
                    pass
        self._chauffe = threading.Thread(target=travail, daemon=True,
                                         name="pont-chauffe-python")
        self._chauffe.start()

    def _attendre_python(self):
        """Avant d'exécuter : jamais deux noyaux en même temps."""
        fil = self._chauffe
        if fil is not None and fil is not threading.current_thread():
            fil.join(30)
            self._chauffe = None

    def _terminer_noyau(self):
        """Palier 2/3 : computer.terminate() — noyau tué, recréé au tour suivant."""
        with self._chauffe_verrou:
            self._chauffe_numero += 1
        try:
            computer = getattr(self.interpreter, "computer", None)
            if computer is not None:
                computer.terminate()
        except Exception:
            pass

    def declencher_arret(self, raison):
        """Chemin unique d'arrêt (bouton ou garde-fou), 3 paliers."""
        etat = self.etat
        if not self.tour_actif or etat is None:
            return
        if raison == "bouton":
            self.arrets_tour += 1
            if self.arrets_tour >= 2:
                self._fin_forcee()  # double appui : arrêt sec, pas de synthèse
                return
        if self.arret_raison is None:
            self.arret_raison = raison
        etat.t_annule = time.time()
        etat.annule.set()
        self.etat_pont["arret_demande"] = True  # pas de proposer_suite (11d)
        self._interrompre_noyau()
        if etat.phase == "exec" and self.tour_thread == threading.main_thread().ident:
            _thread.interrupt_main()
        # Paliers 2 et 3 en arrière-plan, seulement si le tour vit encore
        # dans la même époque.
        epoque = self.epoque_tour
        # La synthèse a son propre minuteur (DELAI_SYNTHESE) : les paliers de
        # l'arrêt qui l'a déclenchée ne la coupent pas.
        def paliers():
            time.sleep(self.DELAI_PALIER2)
            if self.tour_actif and self.epoque_tour == epoque and not self.synthese_en_cours:
                self._terminer_noyau()
            reste = max(0.0, self.DELAI_PALIER3 - self.DELAI_PALIER2)
            time.sleep(reste)
            if self.tour_actif and self.epoque_tour == epoque and not self.synthese_en_cours:
                self._fin_forcee()
        threading.Thread(target=paliers, daemon=True, name="pont-paliers").start()

    DELAI_ZOMBIE = 30.0     # attente max d'un tour abandonné avant l'item suivant

    def attendre_zombies(self):
        """Un tour abandonné (palier 3) partage l'interpréteur : on lui laisse
        jusqu'à DELAI_ZOMBIE pour sortir (noyau déjà terminé) avant de lancer
        l'item suivant, pour ne pas toucher interpreter.messages à deux."""
        limite = time.time() + self.DELAI_ZOMBIE
        for fil in list(self.fils_zombies):
            fil.join(max(0.0, limite - time.time()))
            if not fil.is_alive():
                self.fils_zombies.remove(fil)
                # les idents sont recyclés : un thread neuf ne doit pas hériter
                # du mutisme d'un zombie mort
                self.zombies.discard(fil.ident)

    def _fin_forcee(self):
        """Palier 3 : fin de tour forcée, époque changée (zombie muet),
        noyau terminé avant que le tour suivant démarre."""
        self._terminer_noyau()
        if self.tour_thread is not None:
            self.zombies.add(self.tour_thread)
        self.epoque_tour += 1
        self.tour_actif = False
        meta = {"repondu": False, "code_execute": self.executions_tour > 0,
                "temps": round(self.horloge() - self.tour_debut_ts, 1),
                "arrete": True}
        self.emettre({"name": "tour_fin", "meta": meta, "tour": self.tour_cid})

    def commande_stop(self, commande):
        # Lot 19-51 : mode Chat, les agents attendus s'arrêtent avec
        # SAM ; mode Agent, le groupe en arrière-plan continue.
        self._agents_stop()
        # Arrêter simple = coupe + synthèse (si une étape a eu lieu) ;
        # double appui = arrêt sec ; appui pendant la synthèse = coupe net.
        if self.synthese_en_cours:
            self.arrets_tour = 2
            self.declencher_arret("bouton")
        elif self.tour_actif:
            self.declencher_arret("bouton")
        # Refus propre si gelé dans la garde d'écriture (inchangé).
        refus = self.etat_pont.get("autorisation_event")
        if refus is not None:
            self.etat_pont["autorisation_valeur"] = {
                "autoriser": False, "session": False, "elever": False,
                "stop": True,
            }
            refus.set()
        self.repondre(commande)

    def commande_continue(self, commande):
        evenement = self.etat_pont.get("continuer_event")
        if evenement is not None:
            self.etat_pont["continuer_valeur"] = bool(commande.get("valeur", True))
            evenement.set()
        self.repondre(commande)

    def _sur_continuer(self):
        """Lot 19-5 : reprise après plafond — compteurs remis à zéro."""
        self.executions_tour = 0
        self.tour_debut_ts = self.horloge()
        self.plafond_atteint = None
        self.arret_raison = None
        self.arrets_tour = 0
        self.etat_pont.pop("arret_demande", None)
        self.etat_pont.pop("suite_resume", None)
        if self.etat is not None:
            self.etat.annule.clear()

    def commande_reprendre_etape(self, commande):
        """Lot 19-5 : reprendre une étape reportée (« Plus tard » / sans
        réponse). Le volet est réémis ; si l'accord est donné, le code
        EXACT est exécuté via computer.run, ou pré-accordé une fois pour
        le tour suivant si computer.run est indisponible — le modèle ne
        modifie jamais l'étape. En file sérialisée avec les tours."""
        identifiant = str(commande.get("id_etape") or commande.get("etape")
                          or "")
        if identifiant not in self.etapes_reportees:
            # Forme du brief : reprendre_etape {id} — l'id est celui de
            # l'étape (la corrélation IPC, si présente, passe par "cid").
            candidat = str(commande.get("id") or "")
            if candidat in self.etapes_reportees:
                identifiant = candidat
        if identifiant not in self.etapes_reportees:
            self.repondre(commande, "erreur",
                          message="étape reportée inconnue")
            return
        with self.verrou_file:
            self.en_attente += 1
            self.file_tours.put(("reprendre_etape", identifiant,
                                 commande.get("id")))
        self.repondre(commande, file=True)

    def faire_reprendre_etape(self, identifiant):
        etape = self.etapes_reportees.get(identifiant)
        if etape is None:
            return
        code, langage = etape["code"], etape["langage"]
        effets = etape["effets"]
        # Réémettre le volet pour cette étape exacte.
        evenement = threading.Event()
        self.etat_pont.pop("autorisation_valeur", None)
        self.etat_pont["autorisation_sensible"] = bool(effets)
        self.etat_pont["autorisation_event"] = evenement
        self.emettre({"name": "autorisation_demandee", "code": code,
                      "langage": langage, "phrase": etape["phrase"],
                      "effets": effets, "etape": identifiant,
                      "permission": self.parametres.get("permission") or "auto",
                      "mode": self.parametres.get("mode_agent") or "agent",
                      **({"sensible": effets[0]["raison"]} if effets else {})})
        if not evenement.wait(timeout=self.DELAI_AUTORISATION):
            self.etat_pont.pop("autorisation_event", None)
            self.etat_pont.pop("autorisation_valeur", None)
            self.etat_pont.pop("autorisation_sensible", None)
            self.emettre({"name": "attente_expiree", "genre": "autorisation"})
            self.emettre({"name": "autorisation_reportee", "id": identifiant,
                          "phrase": etape["phrase"], "effets": effets})
            return                      # toujours en attente, représentée
        valeur = self.etat_pont.pop("autorisation_valeur",
                                     {"autoriser": False})
        self.etat_pont.pop("autorisation_event", None)
        self.etat_pont.pop("autorisation_sensible", None)
        if valeur.get("reporter"):
            self.emettre({"name": "autorisation_reportee", "id": identifiant,
                          "phrase": etape["phrase"], "effets": effets})
            return
        self.etapes_reportees.pop(identifiant, None)
        if not valeur.get("autoriser"):
            for effet in effets:
                self.refus_travail.add((effet["genre"], effet["portee"]))
            self.codes_refuses.add(hashlib.sha256(
                code.encode("utf-8", "replace")).hexdigest())
            self.emettre({"name": "refus", "message":
                          "Action refusée : ce code n'a pas été exécuté."})
            return
        for effet in effets:
            if not effet.get("a_chaque_fois"):
                self.accords_travail.add((effet["genre"], effet["portee"]))
        self._preuves_accord(effets, code)
        self._noter_creations(code, langage, effets)
        computer = getattr(self.interpreter, "computer", None)
        run = getattr(computer, "run", None)
        if callable(run):
            # Code exact, tel quel, hors modèle. L'enveloppe (si posée)
            # laisse passer : le blocage est levé pour ce code seulement.
            self.blocage_execution = None
            self._installer_enveloppe_computer()
            try:
                for morceau in run(langage, code):
                    if isinstance(morceau, dict) and morceau.get("content"):
                        self.emettre({"name": "exec_output",
                                      "texte": str(morceau["content"])})
            except TypeError:
                # Signature inconnue : pré-accord une fois plutôt qu'un
                # appel deviné (API computer.run non vérifiée ici).
                self.preaccords[hashlib.sha256(
                    code.encode("utf-8", "replace")).hexdigest()] = effets
                self._tour_preaccorde(code)
            except Exception as e:      # noqa : rapporté, jamais propagé
                self.emettre({"name": "erreur",
                              "message": f"étape reprise impossible : {e}"})
        else:
            self.preaccords[hashlib.sha256(
                code.encode("utf-8", "replace")).hexdigest()] = effets
            self._tour_preaccorde(code)

    def _tour_preaccorde(self, code):
        """Reprise sans computer.run : nouveau tour où SAM réémet le bloc
        exact, pré-accordé une fois par la garde (le modèle ne le modifie
        pas : la consigne interne porte le bloc tel quel)."""
        consigne = ("[Étape reportée accordée] Exécute maintenant ce bloc "
                    "exactement tel quel, sans le modifier, puis dis le "
                    "résultat en une phrase :\n```python\n" + code + "\n```")
        with self.verrou_file:
            self.en_attente += 1
            self.file_tours.put(("tour", (consigne, False), None))

    # ── thread principal : tours, compacts et sessions, strictement séquentiels ──
    def boucle_tours(self):
        while True:
            try:
                genre, charge, cid = self.file_tours.get()
            except KeyboardInterrupt:
                # interrupt_main a frappé pendant l'attente (fenêtre de course
                # stop/fin-de-tour) : rien n'est en cours d'exécution, le pont
                # survit et attend l'item suivant.
                continue
            if genre == "fin":
                break
            self.attendre_zombies()
            self._synchroniser_env_nws()
            try:
                if genre == "tour":
                    # Lot 11d : thread dédié — une fin forcée (palier 3)
                    # débloque la file même si le thread du tour est zombie.
                    # Époque capturée AVANT le démarrage : tour_epoque n'est
                    # posé qu'à l'intérieur de faire_tour (sinon, après une fin
                    # forcée, la boucle repartait sans attendre ce tour).
                    epoque = self.epoque_tour
                    if self.parametres.get("mode_agent") != "chat":
                        self._chauffer_python()
                    texte_tour, vocal_tour = charge if isinstance(charge, tuple) else (charge, False)
                    fil = threading.Thread(target=self.faire_tour,
                                           args=(texte_tour, cid), kwargs={"vocal": vocal_tour},
                                           daemon=True,
                                           name="pont-tour")
                    fil.start()
                    while fil.is_alive() and self.epoque_tour == epoque:
                        fil.join(0.05)
                    if fil.is_alive():
                        self.fils_zombies.append(fil)
                elif genre == "memory":
                    self.faire_memory(charge)
                elif genre == "compact":
                    self.faire_compact(cid)
                elif genre == "open_session":
                    self.faire_open_session(charge)
                elif genre == "new_session":
                    self.faire_new_session(charge)
                elif genre == "delete_session":
                    self.faire_delete_session(charge)
                elif genre == "resume_matin":
                    self.faire_resume_matin(charge)
                elif genre == "agents_resultat":
                    # Lot 19-51 : annonce du résultat, après le tour
                    # en cours et les messages déjà en attente.
                    self.faire_agents_resultat(charge)
                elif genre == "traduire":
                    self.commande_traduire(charge)
                elif genre == "reprendre_etape":
                    self.faire_reprendre_etape(charge)
            except Exception as e:      # noqa : crash-reprise (f) — jamais de propagation
                # Lot B : l'erreur d'un tour porte son tour (le waiter téléphone
                # sait que C'EST SON tour qui a échoué). Champ `tour` distinct
                # de `id` : la barre UI ne se débloque que sur les erreurs
                # sans `id` — comportement inchangé pour elle.
                erreur = {"name": "erreur",
                          "message": f"Erreur pendant le traitement : {e}"}
                if genre == "tour":
                    erreur["tour"] = cid
                self.emettre(erreur)
            except KeyboardInterrupt:
                # interrupt_main frappé HORS de la zone protégée d'agent_chat
                # (fin de tour, entre deux items de la file) : la tâche avorte
                # mais le pont survit — même traitement qu'un crash (f).
                # Lot B : tagué du tour comme l'erreur générique ci-dessus.
                interruption = {"name": "erreur",
                                "message": "Traitement interrompu (arrêt demandé)."}
                if genre == "tour":
                    interruption["tour"] = cid
                self.emettre(interruption)
            finally:
                with self.verrou_file:
                    self.en_attente -= 1

    def tokens_systeme_reel(self):
        """T19 : tokens réels du system_message effectif (base + prompt + souvenirs
        + CONSIGNES APP) — à comparer à l'estimation TOKENS_SYSTEME (3000)."""
        if self.interpreter is None:
            return None
        try:
            return agent_chat.estimer_tokens(
                [{"role": "system", "content": self.interpreter.system_message or ""}])
        except Exception:      # noqa : la mesure ne doit jamais casser context_info
            return None

    def plafonner_souvenirs(self):
        """T19 : en mode compact, les souvenirs sont plafonnés (lignes les plus
        récentes dans le budget) — la base open-interpreter et PROMPT_SYSTEME
        restent intacts. Repli : prompt_compact=False = message complet."""
        if not self.parametres.get("prompt_compact", True):
            return
        if self.interpreter is None:
            return
        message = self.interpreter.system_message or ""
        marqueur = "Mémoire de l'utilisateur"
        i = message.find(marqueur)
        if i < 0:
            return
        tete, souvenirs = message[:i], message[i:]
        lignes = souvenirs.splitlines()
        if not lignes:
            return
        # L'en-tête est toujours gardée ; les souvenirs sont pris par la fin
        # (les plus récents) dans le budget.
        entete, souvenirs_lignes = lignes[0], lignes[1:]
        gardees = []
        budget = SOUVENIRS_MAX_CHARS - len(entete) - 1
        tronque = False
        if souvenirs_lignes and len(souvenirs_lignes[-1]) > budget:
            gardees.append(souvenirs_lignes[-1][:max(budget - 1, 0)] + "…")
            tronque = True
        else:
            for ligne in reversed(souvenirs_lignes):
                if budget - len(ligne) - 1 < 0:
                    break
                gardees.append(ligne)
                budget -= len(ligne) + 1
            tronque = len(gardees) < len(souvenirs_lignes)
        if tronque:
            gardees.append("…(souvenirs tronqués : mode compact, voir prompt_compact)")
        self.interpreter.system_message = (tete + entete + "\n"
                                           + "\n".join(reversed(gardees)))

    def dossier_cache(self):
        return str(self.parametres.get("cache_dossier") or "") or \
            os.path.join(self.dossier_app, "cache")

    def commande_cache(self, commande):
        """cache_statut / cache_vider : seuls web-<64 hex>.json (et leurs
        temporaires) sont comptés ou supprimés, le reste n'est pas à nous."""
        dossier = self.dossier_cache()
        vider = commande.get("name") == "cache_vider"
        taille = fichiers = 0
        try:
            noms = os.listdir(dossier)
        except OSError:
            noms = []
        for nom in noms:
            if not re.fullmatch(r"web-[0-9a-f]{64}\.json(\.\d+\.tmp)?", nom):
                continue
            chemin = os.path.join(dossier, nom)
            try:
                octets = os.path.getsize(chemin)
                if vider:
                    os.remove(chemin)
                    continue
            except OSError:             # lu ou écrit au même moment : suivant
                continue
            taille += octets
            fichiers += 1
        self.repondre(commande, cache={"dossier": dossier, "taille": taille,
                                       "fichiers": fichiers})

    @staticmethod
    def _verifier_dossier_cache(dossier):
        """Message d'erreur, ou "" si le dossier est absolu et accessible en
        écriture (créé s'il manque)."""
        if not os.path.isabs(dossier):
            return "dossier du cache : chemin complet attendu"
        try:
            os.makedirs(dossier, exist_ok=True)
            with tempfile.TemporaryFile(dir=dossier):
                pass
        except OSError:
            return "dossier du cache inaccessible en écriture"
        return ""

    def _memoire_libre_pourcent(self):
        """Relevé du lot 8 (instantane.json) ; 100 si absent ou illisible."""
        try:
            with open(os.path.join(self.dossier_app, "systeme", "instantane.json"),
                      encoding="utf-8") as f:
                return float(json.load(f)["machine"]["ram_libre_pourcent"])
        except (OSError, ValueError, KeyError, TypeError):
            return 100.0

    def prechauffer_corpus(self):
        """Lot 14 : lecture de corpus.db en fond (mémoire de fichiers Windows),
        en pause pendant auth/tour, sauté si mémoire libre < 15 %."""
        def travail():
            try:
                if self._memoire_libre_pourcent() < 15:
                    return
                with open(self.corpus_base, "rb") as f:
                    while not self.arret_planificateur.is_set():
                        if self.auth_en_cours or self.tour_actif:
                            time.sleep(0.2)
                            continue
                        if not f.read(1024 * 1024):
                            break
            except OSError:
                pass
        threading.Thread(target=travail, daemon=True,
                         name="pont-prechauffage").start()

    MESSAGES_MAX_CAR = 240000       # lot 19-5 : seuil d'allègement

    def _alleger_messages(self):
        """Conversation longue : avant le tour, les anciennes sorties
        console sont résumées factuellement dans interpreter.messages.
        Objectif (premier message utilisateur), étapes récentes et
        réponses gardés tels quels. Renvoie le nombre de sorties allégées."""
        if self.interpreter is None:
            return 0
        messages = getattr(self.interpreter, "messages", None)
        if not isinstance(messages, list) or len(messages) < 10:
            return 0
        total = sum(len(str(m.get("content") or ""))
                    for m in messages if isinstance(m, dict))
        if total <= self.MESSAGES_MAX_CAR:
            return 0
        allegees = 0
        for m in messages[:-20]:    # les 20 derniers intacts
            if not isinstance(m, dict):
                continue
            if m.get("role") != "computer" and m.get("type") != "console":
                continue
            contenu = m.get("content")
            if not isinstance(contenu, str) or len(contenu) <= 500:
                continue
            m["content"] = (
                f"[Sortie ancienne résumée : {len(contenu)} caractères. "
                f"Début : {contenu[:200]} … Fin : {contenu[-100:]}]")
            allegees += 1
        return allegees

    def faire_tour(self, texte, cid=None, resume=False, vocal=False,
                   agents_contexte=None):
        self.mode_tour = self.parametres.get("mode_agent") or "agent"
        if self.session_active is None:     # jamais un tour sans discussion
            self._repartir_vierge()
        # Lot 19-51 : contexte agents du tour (demande claire, déjà
        # lancés, résultats) + résumés prêts donnés avec ce message.
        suffixe_agents = self._agents_tour_debut(
            texte, resume=resume, contexte=agents_contexte)
        texte_sam = texte + suffixe_agents
        repondu_tour = False
        note_payload = None
        self._note_du_tour = None
        self.tour_actif = True
        self.tour_thread = threading.get_ident()
        self.tour_epoque = self.epoque_tour
        epoque = self.epoque_tour
        self.tour_cid = cid
        self.executions_tour = 0
        self.souris_tour = False
        self.arrets_tour = 0
        self.arret_raison = None
        self.synthese_en_cours = False
        self.correction_en_cours = False
        self.tour_debut_ts = self.horloge()
        self.plafond_atteint = None
        self.blocage_execution = None
        self._code_vu_ce_tour = False
        self._refus_ce_tour = 0
        # Un refus vaut pour cette demande. L'utilisateur qui redemande la
        # même chose ensuite doit revoir la carte, pas un « non » muet.
        self.refus_travail = set()
        self.codes_refuses = set()
        self.executions_suivi = []
        self._sans_progres = 0
        souris.nouveau_tour()
        self.etat_pont["sur_continuer"] = self._sur_continuer
        # Chien de garde durée max (horloge injectable) : plafond haut
        # 2 h, atteint = résumé + proposer Continuer, pas un arrêt sec.
        def garde_duree():
            maximum = float(self.parametres.get("duree_max_tour") or 7200)
            while self.tour_actif and self.epoque_tour == epoque:
                if self.horloge() - self.tour_debut_ts > (
                        max(maximum, 7200) if getattr(self, "souris_tour", False) else maximum):
                    self.plafond_atteint = "duree"
                    self.etat_pont["suite_resume"] = self._resume_plafond()
                    self.etat_pont["plafond_suite"] = True
                    self.declencher_arret("garde-fou")
                    return
                time.sleep(0.05)
        threading.Thread(target=garde_duree, daemon=True, name="pont-garde").start()
        try:
            session = self.session_active
            if session is not None and not resume and not session.get("titre"):
                # Première question : dans la liste tout de suite, et pas
                # perdue si l'appli s'arrête avant la réponse.
                try:
                    titre_tour = (agents_contexte or {}).get(
                        "titre_resultat") or texte
                    self.sessions.titrer_automatiquement(session, titre_tour)
                    self.sessions.sauver(session)
                except OSError:
                    pass            # le checkpoint de fin de tour le dira
            debut = {"name": "tour_debut", "tour": cid}
            if resume:
                debut["resume_matin"] = True
            if (agents_contexte or {}).get("tour_resultat"):
                debut["agents_resultat"] = True
                debut["titre"] = agents_contexte.get("titre_resultat")
                debut["session"] = (self.session_active or {}).get("id")
            self.emettre(debut)
            self.etat_pont.pop("arret_demande", None)
            self.etat_pont["continuer_event"] = threading.Event()
            self.etat_pont.pop("continuer_valeur", None)
            self.etat_pont.pop("autorisation_event", None)
            self.etat_pont.pop("autorisation_valeur", None)
            self.etat_pont.pop("autorisation_sensible", None)
            self.basculer_memoire(self.session_active)
            # Tâche à la souris : le modèle agit sans longue réflexion.
            # Jamais pendant le tour qui annonce un résultat d'agents.
            self.souris_tour = not (agents_contexte or {}).get(
                "tour_resultat") and demande_souris(
                texte, self.horloge() - getattr(self, "souris_ts", float("-inf")) < 900)
            self.etat_pont["souris_tour"] = self.souris_tour
            self.appliquer_alias(self.mode_tour)
            self._preparer_joints(texte, actif=not resume)
            self.etat_pont["niveau_reflexion"] = self._niveau_du_tour(texte)
            self._preparer_raisonnement_tour(texte)
            agent_chat.appliquer_prompt(self.interpreter)
            self.plafonner_souvenirs()
            self.appliquer_consignes_app()
            if self.interpreter is not None:
                # Retire une éventuelle consigne vocale du tour précédent.
                marqueur = "\n\nCONSIGNE VOCALE (ce tour seulement)"
                if marqueur in self.interpreter.system_message:
                    self.interpreter.system_message = \
                        self.interpreter.system_message.split(marqueur)[0]
            if vocal and self.interpreter is not None:
                # Lot 14n : consigne de ce tour seulement — prompt système
                # reconstruit à chaque tour, jamais affichée ni enregistrée.
                self.interpreter.system_message += (
                    "\n\nCONSIGNE VOCALE (ce tour seulement) : la demande a été "
                    "dictée et ta réponse sera lue à voix haute. Réponse courte "
                    "faite pour être écoutée, 3 phrases au plus sauf si "
                    "l'utilisateur veut plus de détail, pas de tableau.")
            if self.interpreter is not None:
                self.interpreter.system_message += self.corpus_mode_chat(texte)
                if self.epoque_tour != epoque:
                    return
                if not resume:
                    self.interpreter.system_message += bridge_alias.consigne_session(
                        (self.session_active or {}).get("reglages"))
                    bloc_classeur = self._contexte_classeur_tour(texte)
                    if bloc_classeur:
                        self.interpreter.system_message += "\n\n" + bloc_classeur
            self._alleger_messages()
            self._installer_enveloppe_computer()
            avant = len(self.historique)
            messages_avant = len(getattr(self.interpreter, "messages", None) or [])
            fait = "" if resume else self._fait_a_noter(texte)
            with self._reponse_de_l_appli(texte, fait), \
                    self._reflexion_auto(actif=not (fait or resume)), \
                    self._chat_allege(texte, actif=not (fait or resume)):
                agent_chat.executer_tour(self.interpreter, texte_sam, self.etat, self.sortie,
                                         self.voyant, self.historique)
            if self.epoque_tour != epoque:
                return False  # zombie : ne rien écrire (messages/historique/session)
            self._agents_retirer_suffixe(texte, suffixe_agents)
            if not resume and not fait:
                self._refaire_si_invente(texte, avant, messages_avant, epoque)
                if self.epoque_tour != epoque:
                    return False
                # Lot 19-51 : agents dits lancés sans l'être, puis
                # prix/totaux/dates contre les preuves (une correction).
                self._agents_refaire_si_invente(
                    texte, avant, messages_avant, epoque)
                if self.epoque_tour != epoque:
                    return False
                self._controler_preuves(
                    texte, avant, messages_avant, epoque)
                if self.epoque_tour != epoque:
                    return False
            # Synthèse (11d) : arrêt simple ou garde-fou, au moins une étape,
            # pas de double appui. Réponse normale dans la session, consigne
            # interne jamais affichée (message user retiré après coup).
            if (self.arret_raison is not None and self.arrets_tour < 2
                    and self.executions_tour >= 1 and not resume):
                self._faire_synthese(epoque)
                if self.epoque_tour != epoque:
                    return False
            repondu = len(self.historique) > avant
            repondu_tour = repondu
            meta = self.meta_tour(repondu)
            if self.arret_raison is not None:
                meta["arrete"] = True
            if getattr(self.etat, "appels", None):
                print(self.bilan_temps(meta), file=sys.stderr, flush=True)
            self.cumuler_depense(meta)
            raisonnement = self._enregistrer_raisonnement()
            if repondu and isinstance(self.historique[-1], dict):
                sources = self.sources_utilisees(self.historique[-1].get("agent"))
                if sources:
                    meta["sources"] = sources
                # Lot 19-51 : agents dans « Données », sources reprises.
                self._agents_preparer_meta(
                    meta, self.historique[-1].get("agent"))
                # Lot 19-57 : photo et état de preuve des cartes, sur
                # la réponse finale (correction des chiffres déjà
                # faite plus haut), filtrés comme le reste de meta.
                cartes = self._cartes_valides(self._cartes_meta(
                    self.historique[-1].get("agent"),
                    meta.get("non_verifie")))
                if cartes:
                    meta["cartes"] = cartes
            self._enregistrer_meta(meta)
            self.checkpointer(texte)
            fichiers_tour = []
            voix_tour = False
            if repondu and self.historique:
                dernier = self.historique[-1]
                if isinstance(dernier, dict):
                    texte_dernier = str(dernier.get("agent") or "")
                    fichiers_tour = extraire_chemins_cartes(texte_dernier)
                    voix_tour = contient_carte_voix(texte_dernier)
            fin = {"name": "tour_fin", "meta": meta, "tour": cid,
                   "session": (self.session_active or {}).get("id")}
            if resume:
                fin["resume_matin"] = True
            if (agents_contexte or {}).get("tour_resultat"):
                fin["agents_resultat"] = True
                # Notification Windows une fois, fenêtre pas au
                # premier plan : Go décide avec ce titre.
                fin["notification_titre"] = (
                    "Résultat : "
                    + str(agents_contexte.get("titre_resultat") or ""))
            if fichiers_tour:
                fin["fichiers"] = fichiers_tour
            if voix_tour:
                fin["voix"] = True
            if raisonnement:
                fin["raisonnement"] = raisonnement
            reponse_finale = ""
            if repondu and self.historique and isinstance(self.historique[-1], dict):
                reponse_finale = str(self.historique[-1].get("agent") or "")
            # Lot 19-5 : étapes mises de côté représentées à la fin du tour.
            for identifiant, etape in list(self.etapes_reportees.items()):
                if not etape.get("representee"):
                    etape["representee"] = True
                    self.emettre({"name": "autorisation_reportee",
                                  "id": identifiant,
                                  "phrase": etape["phrase"],
                                  "effets": etape["effets"]})
            # Lot 19-51 : réponse complète non lue = pastille +1.
            self._agents_tour_fin(repondu)
            self.emettre(fin)
            note, self._note_du_tour = self._note_du_tour, None
            if note:
                self.emettre({**note, "tour": cid,
                              "session": (self.session_active or {}).get("id")})
            # Lot 19-20 : la prise de notes part APRÈS tour_fin, en fond,
            # sans verrou de tour ni attente pour la personne. Le lancement
            # effectif attend la fin du bloc finally (tour_actif déjà faux)
            # pour qu'un message envoyé tout de suite ne soit jamais pris
            # pour un message « pendant le travail ».
            # Une valeur sans preuve n'entre pas dans le classeur : SAM la
            # relirait demain comme un fait.
            if not resume and not fait \
                    and not (self.agents_tour or {}).get("non_verifie"):
                etapes_reussies = sum(
                    1 for e in self.executions_suivi if not e.get("echec"))
                etapes_echouees = sum(
                    1 for e in self.executions_suivi if e.get("echec"))
                if not self.executions_suivi and self.executions_tour:
                    etapes_reussies = self.executions_tour
                note_payload = {
                    "reponse": reponse_finale,
                    "etapes_reussies": etapes_reussies,
                    "etapes_echouees": etapes_echouees,
                    "arrete": self.arret_raison is not None,
                    "refuse": self._refus_ce_tour > 0,
                    "tour": cid,
                    "session_id": (self.session_active or {}).get("id"),
                }
        except KeyboardInterrupt:
            if self.epoque_tour == epoque:
                if self._enregistrer_raisonnement():
                    self.checkpointer(texte)
                self.emettre({"name": "erreur",
                              "message": "Traitement interrompu (arrêt demandé).",
                              "tour": cid})
        except Exception as e:  # noqa : jamais de propagation (crash-reprise)
            if self.epoque_tour == epoque:
                if self._enregistrer_raisonnement():
                    self.checkpointer(texte)
                self.emettre({"name": "erreur",
                              "message": f"Erreur pendant le traitement : {e}",
                              "tour": cid})
        finally:
            if self.epoque_tour == epoque:
                self.tour_actif = False
                self.dernier_tour_fin = time.time()
                self.mode_tour = None
                # Lot 19-5 : un message pendant le travail qui n'a pas pu
                # être injecté à une étape suivante repart comme un tour
                # normal, jamais perdu.
                restants = [m for m in self.messages_pendant_travail
                            if not m["injecte"]]
                self.messages_pendant_travail = []
                for message in restants:
                    with self.verrou_file:
                        self.en_attente += 1
                        self.file_tours.put(
                            ("tour", (message["texte"], message["vocal"]),
                             message["id"]))
                if note_payload is not None:
                    try:
                        self._lancer_note_classeur(
                            texte, note_payload["reponse"],
                            etapes_reussies=note_payload["etapes_reussies"],
                            etapes_echouees=note_payload["etapes_echouees"],
                            arrete=note_payload["arrete"],
                            refuse=note_payload["refuse"],
                            tour=note_payload["tour"],
                            session_id=note_payload["session_id"])
                    except Exception:
                        pass
            else:
                # zombie qui sort : son ident peut être recyclé par le
                # prochain thread de tour, on le retire de la liste muette
                self.zombies.discard(threading.get_ident())
            if self.epoque_tour == epoque:
                self.agents_tour = None
        return repondu_tour

    def _rien_execute(self):
        return not (getattr(self.etat, "code_execute", False) or self.executions_tour
                    or self._code_vu_ce_tour)

    def _refaire_si_invente(self, texte, avant, messages_avant, epoque):
        """« ✅ ouverte » sans une seule étape : la fausse réponse est retirée
        de la mémoire (sinon il la recopie) et la demande repart, une fois."""
        if (self.mode_tour or self.parametres.get("mode_agent")) == "chat" \
                or self.arret_raison is not None or len(self.historique) != avant + 1 \
                or not self._rien_execute() \
                or not action_inventee(texte, self.historique[-1].get("agent")):
            return
        messages = self.interpreter.messages
        if len(messages) < messages_avant:
            return                  # discussion allégée entre-temps : ne rien couper
        del messages[messages_avant:]
        self.historique.pop()
        self.sortie.ligne_propre("  ↻ Rien n'avait été exécuté : je le fais vraiment.")
        agent_chat.executer_tour(self.interpreter, texte + CONTROLE_ACTION, self.etat,
                                 self.sortie, self.voyant, self.historique)
        if self.epoque_tour != epoque:
            return
        for m in self.interpreter.messages[messages_avant:]:
            if isinstance(m, dict) and m.get("role") == "user" \
                    and CONTROLE_ACTION in str(m.get("content") or ""):
                m["content"] = str(m["content"]).replace(CONTROLE_ACTION, "")
        if len(self.historique) > avant:
            derniere = self.historique[-1]
            derniere["user"] = texte
            if self._rien_execute() and action_inventee(texte, derniere.get("agent")):
                self.sortie.ligne_propre(
                    "  ⚠ Attention : SAM dit que c'est fait, mais il n'a rien exécuté. "
                    "Ouvre une nouvelle discussion ou change de modèle.")

    def _faire_synthese(self, epoque):
        """Dernier appel modèle sans code, borné à DELAI_SYNTHESE."""
        if self.arrets_tour >= 2:
            return
        self.synthese_en_cours = True
        if self.etat is not None:
            self.etat.annule.clear()
        consigne = ("[Synthèse interne] Le tour a été arrêté. Résume ce que tu "
                    "as trouvé jusqu'ici, cite tes sources, dis ce qui manque. "
                    "N'exécute aucun code, sans question ni ligne CHOIX.")
        messages_avant = len(self.interpreter.messages) if self.interpreter else 0
        historique_avant = len(self.historique)
        # Borne 30 s : même paliers, via un minuteur qui déclenche l'arrêt.
        def couper_synthese():
            self.arrets_tour = 2            # borne atteinte : coupe nette
            self.declencher_arret("bouton")
        minuteur = threading.Timer(self.DELAI_SYNTHESE, couper_synthese)
        minuteur.daemon = True
        minuteur.start()
        try:
            agent_chat.executer_tour(self.interpreter, consigne, self.etat,
                                     self.sortie, self.voyant, self.historique)
        except Exception:
            pass
        finally:
            minuteur.cancel()
            self.synthese_en_cours = False
        if self.epoque_tour != epoque or self.interpreter is None:
            return
        # La consigne interne ne reste pas dans la session : on retire le
        # message user de synthèse, la réponse assistant reste (rechargement).
        messages = self.interpreter.messages
        for i in range(len(messages) - 1, messages_avant - 1, -1):
            m = messages[i]
            if isinstance(m, dict) and m.get("role") == "user" \
                    and "[Synthèse interne]" in str(m.get("content") or ""):
                del messages[i]
                break
        # Historique : remplacer l'entrée synthèse par la réponse seule.
        if len(self.historique) > historique_avant:
            derniere = self.historique[-1]
            if isinstance(derniere, dict) and "[Synthèse interne]" in str(derniere.get("user") or ""):
                derniere["user"] = "(synthèse après arrêt)"

    def bilan_temps(self, meta):
        """Une ligne de pont.log par tour : où passe le temps (attente du
        modèle, écriture du modèle, exécution). Jamais de texte ni d'adresse."""
        attente = ecriture = 0.0
        appels = [a for a in getattr(self.etat, "appels", []) if a.get("t0") is not None]
        for a in appels:
            fin = a.get("t2") or a.get("t1") or a["t0"]
            premier = a.get("t1") or fin
            attente += max(0.0, premier - a["t0"])
            ecriture += max(0.0, fin - premier)
        total = float(meta.get("temps") or 0)
        reste = max(0.0, total - attente - ecriture)
        return (f"temps du tour : {total:.1f} s = attente du modèle {attente:.1f} s "
                f"+ écriture {ecriture:.1f} s ({len(appels)} appels) "
                f"+ exécution et reste {reste:.1f} s ({self.executions_tour} étapes)")

    def meta_tour(self, repondu):
        """Méta de tour_fin (spec §4.2) : la ligne sous chaque réponse du CLI
        (``pied_de_page``) — modèle · temps · tokens ↑↓ ⇅ · cache · coût.
        Champs absents quand le backend ne les expose pas (pas d'appel tracé)."""
        etat = self.etat
        meta = {"repondu": bool(repondu), "code_execute": bool(etat.code_execute) or self.executions_tour > 0,
                "temps": round(time.time() - etat.t_tour, 1)}
        appels = [a for a in etat.appels if a["t1"] is not None or a["usage"]]
        if etat.utilises:
            meta["modele"] = " → ".join(s.label for s in etat.utilises)
        elif appels:
            meta["modele"] = appels[-1]["slot"].label
        # Lot 15 : qui a vraiment répondu (modèle réel + fournisseur).
        dernier_slot = (etat.utilises[-1] if etat.utilises
                        else appels[-1]["slot"] if appels else None)
        if dernier_slot is not None:
            fid = getattr(dernier_slot, "fournisseur_id", "") or ""
            meta["fournisseur"] = (getattr(etat, "fournisseur_reel", "")
                                   or bridge_fournisseurs.nom_fournisseur(fid)
                                   or dernier_slot.fournisseur)
            reel = (getattr(etat, "modele_reel", "")
                    or getattr(dernier_slot, "modele_reel", "") or "")
            if not reel:
                reel = ("auto" if dernier_slot.label.startswith("auto")
                        else dernier_slot.label)
            meta["modele_reel"] = reel
        if not appels:
            return meta
        e_tot = s_tot = c_tot = 0
        cout, inconnus, estime = 0.0, 0, False
        for a in appels:
            u = a["usage"]
            if u:       # compteurs réels du fournisseur (même lecture que pied_de_page)
                e, sor, c, co = u["entree"], u["sortie"], u["cache"], u["cout"]
            else:       # pas de comptage : estimation prudente, pas de cache connu
                estime = True
                e, sor, c, co = a["prompt_est"], int(a["car"] / agent_chat.CAR_PAR_TOKEN), 0, None
            e_tot += e
            s_tot += sor
            c_tot += c
            k = agent_chat.cout_appel(a["slot"], e, sor, c, co)
            if k is None:
                inconnus += 1
            else:
                cout += k
        meta["tokens_entree"] = e_tot
        meta["tokens_sortie"] = s_tot
        meta["tokens_total"] = e_tot + s_tot
        if not estime:
            meta["cache"] = c_tot       # estimé sans usage : « cache n/d » au CLI → absent
        if inconnus < len(appels):
            meta["cout"] = round(cout, 5)
        return meta

    def faire_compact(self, cid):
        try:
            avant = agent_chat.estimer_tokens(self.interpreter.messages)
            ok = agent_chat.maintenance_contexte(self.interpreter, self.etat,
                                                 self.sortie, force=True)
            self.emettre({"name": "ok", "id": cid, "compacte": bool(ok), "avant": avant,
                          "apres": agent_chat.estimer_tokens(self.interpreter.messages)})
        except Exception as e:      # noqa
            self.emettre({"name": "erreur", "id": cid, "message": str(e)})

    def checkpointer(self, texte=None):
        """Spec §7.7 : messages + historique + SESSION_OPENCODE après chaque tour
        terminé ; au pire le tour interrompu est perdu, jamais la conversation."""
        session = self.session_active
        if session is None:
            return
        try:
            if self.interpreter is not None:
                session["messages"] = masquer_profond(list(self.interpreter.messages))
            session["historique"] = masquer_profond(list(self.historique))
            session["session_opencode"] = agent_chat.SESSION_OPENCODE
            if texte and not session.get("titre"):
                self.sessions.titrer_automatiquement(session, texte)
            self.sessions.sauver(session)
        except Exception as e:      # noqa : un échec disque ne doit pas tuer le pont
            self.emettre({"name": "erreur", "message": f"checkpoint impossible : {e}"})


def boucle(lecteur, ecrivain, injection=None):
    """Boucle principale testable : lecteur/écrivain injectables.

    ``lecteur()`` renvoie une commande décodée (dict) ou None (fin de flux) ;
    ``ecrivain(objet)`` émet un événement/réponse ; ``injection`` permet aux tests
    de fournir un faux ``interpreter``, un faux ``load_coffre``, des ``slots`` et un
    ``sessions`` alternatif (``configurer: False`` pour sauter open-interpreter).
    """
    avant = agent_chat.FICHIER_MEMOIRE
    try:
        Pont(lecteur, ecrivain, injection).executer()
    finally:
        agent_chat.FICHIER_MEMOIRE = avant


def main():
    """Point d'entrée du sous-processus (Task 12) : stdin/stdout + interpréteur réel."""
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:      # noqa
        pass
    import logging
    try:
        logging.basicConfig(stream=sys.stderr, level=logging.WARNING, force=True)
    except Exception:      # noqa
        pass

    try:
        outils.completer_path()     # avant le noyau, qui hérite du PATH
    except Exception:      # noqa
        logging.exception("dossiers des outils")

    verrou = threading.Lock()

    def ecrivain(objet):
        with verrou:
            sys.stdout.buffer.write(encoder_ligne(objet))
            sys.stdout.buffer.flush()

    def lecteur():
        while True:
            brut = sys.stdin.buffer.readline()
            if not brut:
                return None
            try:
                return decoder_ligne(brut)
            except ValueError as e:     # ligne invalide : signalée, le flux continue
                with verrou:
                    sys.stdout.buffer.write(encoder_ligne(
                        {"name": "erreur", "message": f"ligne invalide : {e}"}))
                    sys.stdout.buffer.flush()

    # Lot rapidité : l'import d'Open Interpreter part en arrière-plan
    # (thread du Pont) et la boucle IPC démarre tout de suite — le premier
    # écran répond sans attendre les imports lourds. Un import en échec
    # ressort en auth_erreur à l'authentification, pas en crash.
    def importer_interpreter():
        from interpreter import interpreter as interprete
        return interprete

    # Lot 19-3 : le pont réel porte toujours la garde licence
    # (chemins réels, clé publique du dépôt, numéro du PC réel).
    boucle(lecteur, ecrivain, {"import_interpreter": importer_interpreter,
                               "licence": {}})
    return 0


if __name__ == "__main__":
    sys.exit(main())
