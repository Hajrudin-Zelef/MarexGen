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

import os
import queue
import sys
import threading
import time
import _thread

# ``python src/bridge.py`` : agent_chat est à la racine du dépôt, pas dans src/.
RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if RACINE not in sys.path:
    sys.path.insert(0, RACINE)

from cryptography.fernet import InvalidToken

import agent_chat
from bridge_events import SortieEvenements
from bridge_patches import appliquer_patches
from bridge_protocol import decoder_ligne, encoder_ligne
from bridge_sessions import Sessions, _maintenant_iso
from bridge_settings import CLES as CLES_PARAMETRES
from bridge_settings import Parametres


DOSSIER_SKILLS = os.path.join(RACINE, ".agent", "skills")


def skills_disponibles():
    """Noms des skills réels (dossier avec un SKILL.md) — liste blanche de
    ``skills_actifs``. ``None`` si le dossier est INCONNU (OSError : verrou
    transitoire Windows) : ne jamais confondre avec ``[]`` (dossier vide), sous
    peine d'effacer les skills actifs à la première écriture d'une autre clé."""
    try:
        noms = os.listdir(DOSSIER_SKILLS)
    except OSError:
        return None
    return sorted(
        nom for nom in noms
        if os.path.isfile(os.path.join(DOSSIER_SKILLS, nom, "SKILL.md"))
    )


def identifiant_valide(sid):
    """Id de session venant de l'IPC (potentiellement hostile) : jamais un chemin."""
    return (isinstance(sid, str) and sid and sid not in (".", "..")
            and os.path.basename(sid) == sid and "/" not in sid and "\\" not in sid)


class Pont:
    """État du pont + boucle principale (cœur de ``boucle``)."""

    def __init__(self, lecteur, ecrivain, injection=None):
        self.lecteur = lecteur
        self.ecrivain = ecrivain
        self.injection = dict(injection or {})
        self.verrou_ecriture = threading.Lock()
        self.verrou_file = threading.Lock()
        self.file_tours = queue.Queue()     # tours/compacts sérialisés sur le thread principal
        self.en_attente = 0                 # tours en file ou en cours (> 0 = occupé)
        self.authentifie = False
        self.etat = None                    # agent_chat.Etat, créé à l'authentification
        self.sortie = None                  # SortieEvenements
        self.voyant = None
        self.interpreter = self.injection.get("interpreter")
        self.historique = []
        self.session_active = None
        self.sessions = self.injection.get("sessions") or Sessions()
        self.parametres_store = self.injection.get("parametres") or Parametres()
        self.parametres = self.parametres_store.charger(skills=skills_disponibles())
        self.etat_pont = {}                 # continuer_event / continuer_valeur (bridge_patches)
        self.tour_actif = False             # un tour tourne sur le thread principal
                                            # (lecture lecteur, écriture thread principal :
                                            # lecture GIL-atome, cf. commande_stop)

    # ── émission (sérialisée : lecteur et tours écrivent tous les deux) ──
    def emettre(self, objet):
        with self.verrou_ecriture:
            self.ecrivain(objet)

    def repondre(self, commande, nom="ok", **champs):
        self.emettre({"name": nom, "id": commande.get("id"), **champs})

    # ── cycle de vie ──
    def executer(self):
        patches = appliquer_patches(agent_chat, self.emettre, self.etat_pont)
        try:
            self.restaurer_session_ouverte()
            lecteur = threading.Thread(target=self.lire_commandes, daemon=True,
                                       name="pont-lecteur")
            lecteur.start()
            self.boucle_tours()             # thread principal : interrupt_main l'atteint
        finally:
            patches["desappliquer"]()

    def restaurer_session_ouverte(self):
        """Au démarrage : la session la plus récente est rechargée (spec §7.7) ;
        sans session, une vierge est préparée (checkpointée au premier tour)."""
        entrees = self.sessions.lister()
        if entrees:
            session = self.sessions.lire(entrees[0]["id"])
            if session is not None:
                self.activer_session(session)
                return
        self.session_active = self.sessions.creer()
        self.session_active["session_opencode"] = agent_chat.SESSION_OPENCODE

    def activer_session(self, session):
        """Charge une session : messages, historique, SESSION_OPENCODE réutilisé (§7.8)."""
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
                      "messages": self.transcript_de(session)})

    @staticmethod
    def transcript_de(session):
        """Transcript rejouable côté app : entrées user/assistant + contenus ;
        system/console/exécutables exclus (ils ne sont pas des tours de dialogue).
        Le contenu est extrait comme le fait agent_chat.contenu_texte : une liste
        de chunks (dicts ``{"text": …}``) est JOINTE, pas omise. Contenu vide
        après extraction (liste vide, absent) → exclu : rien à rejouer."""
        entrees = []
        for m in (session.get("messages") or []):
            if not isinstance(m, dict) or m.get("role") not in ("user", "assistant"):
                continue
            contenu = agent_chat.contenu_texte(m)
            if contenu:
                entrees.append({"role": m.get("role"), "content": contenu})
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
        self.file_tours.put(("fin", None, None))

    def traiter_commande(self, commande):
        nom = commande.get("name")
        if nom == "send":
            self.commande_send(commande)
        elif nom == "stop":
            self.commande_stop(commande)
        elif nom == "continue":
            self.commande_continue(commande)
        elif nom == "authenticate":
            self.commande_authenticate(commande)
        elif nom == "list_sessions":
            self.repondre(commande, sessions=self.sessions.lister())
        elif nom == "open_session":
            self.commande_open_session(commande)
        elif nom == "rename_session":
            self.commande_rename_session(commande)
        elif nom == "delete_session":
            self.commande_delete_session(commande)
        elif nom == "new_session":
            self.commande_new_session(commande)
        elif nom == "memory_add":
            texte = commande.get("texte")
            if not isinstance(texte, str) or not texte.strip():
                self.repondre(commande, "erreur", message="texte manquant")
            else:
                self.repondre(commande, ajoute=agent_chat.memoire_ajouter(texte))
        elif nom == "memory_list":
            self.repondre(commande, items=agent_chat.memoire_lire())
        elif nom == "memory_delete":
            self.commande_memory_delete(commande)
        elif nom == "context_info":
            self.commande_context_info(commande)
        elif nom == "compact":
            self.commande_compact(commande)
        elif nom == "list_models":
            self.commande_list_models(commande)
        elif nom == "set_model":
            self.commande_set_model(commande)
        elif nom == "settings_get":
            self.repondre(commande, parametres=self.parametres, source="lecture")
        elif nom == "settings_set":
            self.commande_settings_set(commande)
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
        with self.verrou_file:
            en_file = self.en_attente > 0
            self.en_attente += 1
            self.file_tours.put(("tour", texte, commande.get("id")))
        if en_file:
            self.repondre(commande, file=True)
        else:
            self.repondre(commande)

    def commande_stop(self, commande):
        # Fenêtre de course stop/fin-de-tour (revue finale) : interrupt_main ne
        # doit frapper QUE si un tour est réellement en cours — ``en_attente``
        # couvre aussi les tâches de session en file, et le flag posé par
        # agent_chat ne voit pas la fin du tour. Sans ce garde, un
        # KeyboardInterrupt sur le thread principal HORS du try de
        # ``boucle_tours`` (pendant ``get()``, entre deux items…) tuerait le
        # pont. ``tour_actif`` est posé/retiré autour de ``faire_tour``.
        etat = self.etat
        if self.tour_actif and etat is not None:
            # Chemin exact du Surveillant (agent_chat.py:1518-1521) : pose l'annulation,
            # et n'interrompt le thread principal que si du code s'exécute (le flux de
            # chunks voit seul l'annulation dans les autres phases).
            etat.t_annule = time.time()
            etat.annule.set()
            if etat.phase == "exec":
                _thread.interrupt_main()
        self.repondre(commande)

    def commande_continue(self, commande):
        evenement = self.etat_pont.get("continuer_event")
        if evenement is not None:
            self.etat_pont["continuer_valeur"] = bool(commande.get("valeur", True))
            evenement.set()
        self.repondre(commande)

    # ── authentification et moteur ──
    def commande_authenticate(self, commande):
        mot_de_passe = commande.get("password") or ""
        chargeur = self.injection.get("load_coffre") or agent_chat.load_coffre
        try:
            secrets = chargeur(mot_de_passe)
        except InvalidToken:
            self.repondre(commande, "auth_erreur", message="Mot de passe incorrect")
            return
        except Exception as e:      # noqa : coffre absent/illisible → même réponse d'UI
            self.repondre(commande, "auth_erreur", message=f"coffre indisponible : {e}")
            return
        if not self.authentifie and not self.construire_moteur(secrets):
            self.repondre(commande, "auth_erreur", message="Aucune clé API dans le coffre")
            return
        self.authentifie = True
        self.normaliser_modele_prioritaire()
        self.repondre(commande, "auth_ok")

    def normaliser_modele_prioritaire(self):
        """Plan §3 : le modèle prioritaire doit être "" ou un label réel des
        slots. Une valeur posée avant l'auth (slots inconnus) est revalidée ici
        et purgée/persistée si le fournisseur ne la propose plus."""
        if self.etat is None:
            return
        valeur = self.parametres.get("modele_prioritaire") or ""
        labels = [s.label for s in self.etat.slots]
        if not valeur or valeur in labels:
            return
        try:
            self.parametres = self.parametres_store.definir(
                "modele_prioritaire", "", labels_modeles=labels,
                skills=skills_disponibles())
        except Exception as e:      # noqa : un disque en échec ne bloque pas l'auth
            self.parametres["modele_prioritaire"] = ""
            self.emettre({"name": "erreur",
                          "message": f"paramètres non enregistrés : {e}"})

    def construire_moteur(self, secrets):
        """Slots, Etat, Voyant réel (ses statuts périodiques sont acceptés par l'UI),
        configuration de l'interpréteur — une seule fois, au premier auth_ok."""
        slots = self.injection.get("slots")
        if slots is None:
            slots = agent_chat.construire_slots(*agent_chat.extraire_cles(secrets))
        if not slots:
            return False
        self.sortie = SortieEvenements(self.emettre)
        self.etat = agent_chat.Etat(slots, self.sortie)
        self.etat.surveillant = agent_chat.Surveillant(self.etat)   # SurveillantPont (no-op)
        self.voyant = agent_chat.Voyant(self.sortie, self.etat)
        self.voyant.start()
        if self.interpreter is not None and self.injection.get("configurer", True):
            agent_chat.configurer_interpreter(self.interpreter, self.etat, self.sortie)
        return True

    # ── sessions ──
    def commande_open_session(self, commande):
        sid = commande.get("session")
        if not identifiant_valide(sid):
            self.repondre(commande, "erreur", message="identifiant de session invalide")
            return
        # Sérialisé avec les tours (comme compact) : activer une session pendant un
        # tour remplacerait messages/historique en cours → checkpoint inter-sessions.
        with self.verrou_file:
            self.en_attente += 1
            self.file_tours.put(("open_session", commande, None))

    def commande_rename_session(self, commande):
        sid = commande.get("session")
        if not identifiant_valide(sid):
            self.repondre(commande, "erreur", message="identifiant de session invalide")
            return
        titre = str(commande.get("titre") or "")
        try:
            self.sessions.renommer(sid, titre)
        except FileNotFoundError:
            self.repondre(commande, "erreur", message="session inconnue")
            return
        # Sinon le prochain checkpoint réécrirait le titre périmé de la session
        # en mémoire et annulerait silencieusement le renommage.
        if self.session_active is not None and self.session_active.get("id") == sid:
            self.session_active["titre"] = titre
            if "modifié" in self.session_active:
                self.session_active["modifié"] = _maintenant_iso()
        # Fix A (revue) : payload discriminant — l'app rafraîchit sa liste
        # à la réception, pas à la résolution (sèche) du binding.
        self.repondre(commande, renomme=sid)

    def commande_delete_session(self, commande):
        sid = commande.get("session")
        if not identifiant_valide(sid):
            self.repondre(commande, "erreur", message="identifiant de session invalide")
            return
        # Sérialisé : supprimer la session active pendant un tour passerait
        # session_active à None et perdrait le checkpoint du tour.
        with self.verrou_file:
            self.en_attente += 1
            self.file_tours.put(("delete_session", commande, None))

    def commande_new_session(self, commande):
        # Sérialisé : vider interpreter.messages/historique pendant un tour corrompt
        # le chemin rollback du CLI (interpreter.messages[:n0]) et le checkpoint.
        with self.verrou_file:
            self.en_attente += 1
            self.file_tours.put(("new_session", commande, None))

    # ── tâches de session, exécutées sur le thread principal (après le tour en cours) ──
    def faire_open_session(self, commande):
        try:
            session = self.sessions.lire(commande.get("session"))
            if session is None:
                self.repondre(commande, "erreur", message="session inconnue")
                return
            self.activer_session(session)
            self.repondre(commande, titre=session.get("titre", ""))
        except Exception as e:      # noqa : une commande reçoit toujours une réponse
            self.repondre(commande, "erreur", message=str(e))

    def faire_delete_session(self, commande):
        try:
            self.sessions.supprimer(commande.get("session"))
            if (self.session_active is not None
                    and self.session_active.get("id") == commande.get("session")):
                self.session_active = None  # plus de checkpoint tant qu'une session n'est pas rouverte
            self.repondre(commande, supprime=commande.get("session"))  # Fix A (revue)
        except Exception as e:      # noqa
            self.repondre(commande, "erreur", message=str(e))

    def faire_new_session(self, commande):
        """Comme le /reset du CLI : SESSION_OPENCODE régénéré, conversation vidée."""
        try:
            session = self.sessions.creer()
            if self.interpreter is not None:
                self.interpreter.messages = []
            self.historique = []
            agent_chat.SESSION_OPENCODE = session["session_opencode"]
            self.session_active = session
            self.repondre(commande, session=session["id"], titre="")
        except Exception as e:      # noqa
            self.repondre(commande, "erreur", message=str(e))

    # ── mémoire / contexte / modèles ──
    def commande_memory_delete(self, commande):
        numero = commande.get("numero")
        if not isinstance(numero, int) or numero < 1:
            self.repondre(commande, "erreur", message="numéro invalide")
            return
        supprime = agent_chat.memoire_supprimer(numero)
        if supprime is None:
            self.repondre(commande, "erreur", message="numéro invalide")
        else:
            # Payload discriminant (revue finale) : le TEXTE du mémo serait
            # routé comme une session (chaîne) côté app — panneau Mémoire
            # périmé et second Oublier sur le mauvais mémo. Le numéro (int,
            # style des réponses existantes) ne l'est pas.
            self.repondre(commande, supprime_memo=numero)

    def commande_context_info(self, commande):
        if not self.authentifie or self.etat is None:
            self.repondre(commande, "erreur", message="non authentifié")
            return
        chaine = self.etat.chaine()
        if not chaine:
            self.repondre(commande, "erreur", message="aucun modèle disponible")
            return
        slot = chaine[0]
        fen = agent_chat.fenetre_utile(slot)
        utilise = agent_chat.estimer_tokens(self.interpreter.messages) + agent_chat.TOKENS_SYSTEME
        self.repondre(commande, utilise=utilise, fenetre=fen,
                      pourcentage=100 * utilise // max(fen, 1), modele=slot.label,
                      plafond=agent_chat.CONTEXTE_MAX_UTILISE, seuil=agent_chat.SEUIL_COMPACTAGE,
                      tokens_systeme=agent_chat.TOKENS_SYSTEME)

    def commande_compact(self, commande):
        if not self.authentifie:
            self.repondre(commande, "erreur", message="non authentifié")
            return
        # Sérialisé avec les tours : maintenance et executer_tour touchent les mêmes
        # messages — jamais en parallèle. La réponse (émise à la fin du compact)
        # porte le résultat (compacte).
        with self.verrou_file:
            self.en_attente += 1
            self.file_tours.put(("compact", None, commande.get("id")))

    def commande_set_model(self, commande):
        if not self.authentifie or self.etat is None:
            self.repondre(commande, "erreur", message="non authentifié")
            return
        index = commande.get("index")
        slots = self.etat.slots
        if not isinstance(index, int) or not 0 <= index < len(slots):
            self.repondre(commande, "erreur", message="index invalide")
            return
        slots.insert(0, slots.pop(index))       # comme /modeles du CLI
        self.repondre(commande, modele=slots[0].label)

    def commande_settings_set(self, commande):
        """settings_set {cle, valeur} : clé inconnue → erreur ; valeur hors
        liste → défaut (validation bridge_settings) ; écriture atomique puis
        retour de l'objet complet (l'UI se recale sur la vérité validée)."""
        cle = commande.get("cle")
        if cle not in CLES_PARAMETRES:
            self.repondre(commande, "erreur", message=f"clé de paramètre inconnue : {cle}")
            return
        labels = None
        if self.authentifie and self.etat is not None:
            labels = [s.label for s in self.etat.slots]
        try:
            self.parametres = self.parametres_store.definir(
                cle, commande.get("valeur"),
                labels_modeles=labels,
                skills=skills_disponibles(),
            )
        except Exception as e:      # noqa : une commande reçoit toujours une réponse
            self.repondre(commande, "erreur", message=str(e))
            return
        self.repondre(commande, parametres=self.parametres, source="ecriture")

    def commande_list_models(self, commande):
        """Read-only (ruling Task 5-fix2) : instantané des slots pour le
        sélecteur de modèles de l'app — jamais de réordonnancement ni d'effet
        sur les tours (``set_model`` est la seule commande qui réordonne).

        Course : lu depuis le thread lecteur pendant qu'un tour peut itérer
        ``etat.slots`` — mais ``set_model`` mute déjà cette liste depuis ce
        même thread, donc la lecture n'est pas plus risquée qu'un état déjà
        admis (itérations de listes atomiques sous le GIL) ; un instantané
        légèrement périmé est acceptable pour un affichage. Pas de
        sérialisation ``file_tours`` nécessaire."""
        if not self.authentifie or self.etat is None:
            self.repondre(commande, "erreur", message="non authentifié")
            return
        slots = self.etat.slots
        self.repondre(commande, modeles=[
            {"label": s.label, "fournisseur": s.fournisseur, "prioritaire": i == 0}
            for i, s in enumerate(slots)])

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
            try:
                if genre == "tour":
                    self.faire_tour(charge)
                elif genre == "compact":
                    self.faire_compact(cid)
                elif genre == "open_session":
                    self.faire_open_session(charge)
                elif genre == "new_session":
                    self.faire_new_session(charge)
                elif genre == "delete_session":
                    self.faire_delete_session(charge)
            except Exception as e:      # noqa : crash-reprise (f) — jamais de propagation
                self.emettre({"name": "erreur",
                              "message": f"Erreur pendant le traitement : {e}"})
            except KeyboardInterrupt:
                # interrupt_main frappé HORS de la zone protégée d'agent_chat
                # (fin de tour, entre deux items de la file) : la tâche avorte
                # mais le pont survit — même traitement qu'un crash (f).
                self.emettre({"name": "erreur",
                              "message": "Traitement interrompu (arrêt demandé)."})
            finally:
                with self.verrou_file:
                    self.en_attente -= 1

    def faire_tour(self, texte):
        # Flag lu par commande_stop : interrupt_main n'est émis que pour un
        # tour réellement en cours (fenêtre de course stop/fin-de-tour).
        self.tour_actif = True
        try:
            self.emettre({"name": "tour_debut"})
            # Contrat bridge_patches : événement neuf et effacé avant chaque tour.
            self.etat_pont["continuer_event"] = threading.Event()
            self.etat_pont.pop("continuer_valeur", None)
            agent_chat.appliquer_prompt(self.interpreter)
            avant = len(self.historique)
            agent_chat.executer_tour(self.interpreter, texte, self.etat, self.sortie,
                                     self.voyant, self.historique)
            repondu = len(self.historique) > avant
            # Ordre (retour test Win11) : le checkpoint est écrit AVANT
            # l'émission de tour_fin — l'UI rafraîchit la liste des sessions à
            # tour_fin et relisait les fichiers pendant le replace (WinError 5,
            # Accès refusé). Checkpoint d'abord : aucun lecteur pendant l'écriture.
            self.checkpointer(texte)
            self.emettre({"name": "tour_fin", "meta": self.meta_tour(repondu)})
        finally:
            self.tour_actif = False

    def meta_tour(self, repondu):
        """Méta de tour_fin (spec §4.2) : la ligne sous chaque réponse du CLI
        (``pied_de_page``) — modèle · temps · tokens ↑↓ ⇅ · cache · coût.
        Champs absents quand le backend ne les expose pas (pas d'appel tracé)."""
        etat = self.etat
        meta = {"repondu": bool(repondu), "code_execute": bool(etat.code_execute),
                "temps": round(time.time() - etat.t_tour, 1)}
        appels = [a for a in etat.appels if a["t1"] is not None or a["usage"]]
        if etat.utilises:
            meta["modele"] = " → ".join(s.label for s in etat.utilises)
        elif appels:
            meta["modele"] = appels[-1]["slot"].label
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
            ok = agent_chat.maintenance_contexte(self.interpreter, self.etat,
                                                 self.sortie, force=True)
            self.emettre({"name": "ok", "id": cid, "compacte": bool(ok)})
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
                session["messages"] = list(self.interpreter.messages)
            session["historique"] = list(self.historique)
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
    Pont(lecteur, ecrivain, injection).executer()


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

    injection = {}
    try:
        from interpreter import interpreter as interprete
    except Exception as e:      # noqa : dépendance absente → message clair, pas de crash muet
        ecrivain({"name": "erreur",
                  "message": f"Open Interpreter non installé ({e}) : pip install open-interpreter"})
        return 1
    injection["interpreter"] = interprete
    boucle(lecteur, ecrivain, injection)
    return 0


if __name__ == "__main__":
    sys.exit(main())
