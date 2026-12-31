"""Patches terminal → événements du pont MarexGen : remplace les symboles terminal de agent_chat.

- ``Rendu`` → ``RenduBrut`` : transmet le flux en markdown brut (pas de boîtes
  ``╔══``/``║``/``┌─``, pas de ``md_inline``, aucune ANSI) ; chunks ``message`` et ``code``
  → ``texte_delta`` (markdown, fences incluses pour le code) ; chunks ``console`` →
  ``exec_output`` (sortie d'exécution, sans troncature : l'UI a un scrollback).
  Throttlage (Review Focus 4) : ``texte_delta``/``exec_output`` émis à max 20/s
  (buffer + minuteur, dernier contenu cumulé flushé, aucune perte).
- ``proposer_suite`` → ``proposer_suite_pont`` : émet ``{"name": "suite_proposee"}`` puis
  bloque sur ``etat_pont["continuer_event"]`` ; renvoie ``etat_pont["continuer_valeur"]``
  (défaut True = « Continuer ») puis efface l'événement. Contrat pour le pont (Task 5) :
  créer/effacer l'événement avant chaque tour, poser ``continuer_valeur`` (bool) avant
  ``set()`` (commande ``continue {valeur}``).
- ``Surveillant`` → ``SurveillantPont`` : no-op — l'arrêt passe par la commande ``stop``
  du pont (Task 5), pas par le clavier.
- ``load_coffre`` → ``load_coffre_pont(mot_de_passe)`` : déchiffre ``agent_chat.COFFRE``
  (v1 historique comme v2 scrypt + sel, auto-détection — lot D) ; lève ``InvalidToken``
  si le mot de passe est faux ; ni ``getpass``, ni ``sys.exit``, ni impression
  (Task 5 : ``auth_erreur``).
- surcharge de modèles (``bridge_modeles``) : ``appliquer_patches`` pose aussi le slug
  OpenRouter V4.1 Flash 1214 + tarif dans ``OPENROUTER_MODELES``/``PRIX`` — le backend
  ``agent_chat.py`` reste inchangé, ``desappliquer`` restaure liste et tarifs.

``appliquer_patches(agent_chat, emettre, etat_pont)`` remplace ces symboles et renvoie
``{"desappliquer": ...}`` qui restaure les originaux (identité ``is``) et ferme sans flush
les ``ThrottleTexte`` restants (aucun minuteur orphelin, aucune émission après coup).
"""

import threading
import time
import weakref

import agent_chat
from agent_chat import Rendu
import bridge_alias
import bridge_joints
import bridge_fournisseurs
import bridge_raisonnement
from bridge_appels import avec_reprise
from bridge_modeles import appliquer as appliquer_modeles
from bridge_protocol import tronquer_texte_evenement

PERIODE_THROTTLE = 0.05      # fenêtre de 50 ms → max 20 événements/s (Review Focus 4)

# Délai maximal d'attente d'une réponse « continuer ? » (lot stabilité) :
# au-delà, on ne continue pas (False) et l'UI est prévenue (attente_expiree)
# pour fermer les boutons — jamais un tour gelé pour toujours.
DELAI_CONTINUER = 600.0      # 10 min ; injectable en test (monkeypatch)

_EMETTEUR = None             # callback du pont, installé par appliquer_patches
_GARDE_ECRITURE = None       # garde du volet (lot 2, §4bis) : (code, langage) -> None.
                             # Lot 19-5 : un refus ne lève plus Annule, le pont
                             # substitue l'exécution (computer.run) et le travail
                             # continue ; Annule reste pour Stop/refus définitifs.
_SUIVI_SORTIE = None         # lot 19-5 : (texte console) -> None, suivi de progrès
_THROTTLES_ACTIFS = weakref.WeakSet()   # purge des minuteurs à desappliquer()


def fixer_suivi_sortie(fonction):
    """Installe (ou retire avec None) le suivi des sorties console du tour
    (lot 19-5 : absence de progrès, hash des sorties)."""
    global _SUIVI_SORTIE
    _SUIVI_SORTIE = fonction


def fixer_garde(fonction):
    """Installe (ou retire avec None) la garde du volet, lue à chaque fermeture
    de bloc de code par RenduBrut."""
    global _GARDE_ECRITURE
    _GARDE_ECRITURE = fonction


class ThrottleTexte:
    """Buffer + minuteur : émet le texte accumulé au plus une fois par fenêtre.

    Le premier texte d'une salve est émis immédiatement (latence nulle) ; les suivants
    s'accumulent et sont flushés par le minuteur ; ``vider()`` flushe synchronement ce
    qui reste (fin de bloc, fin de tour) — aucune perte, ordre conservé (émissions
    sérialisées par le verrou). La borne tient aussi en flux soutenu : une émission
    immédiate n'a lieu que si la dernière date d'au moins ``periode`` (sinon le texte
    attend la fenêtre) — jamais deux émissions à moins de ``periode`` d'intervalle.
    ``fabriquer_minuteur`` et ``horloge`` sont injectables pour les tests.
    """

    def __init__(self, emettre_texte, periode=PERIODE_THROTTLE,
                 fabriquer_minuteur=threading.Timer, horloge=time.monotonic):
        self._emettre_texte = emettre_texte
        self._periode = periode
        self._fabriquer = fabriquer_minuteur
        self._horloge = horloge
        self._verrou = threading.Lock()
        self._tampon = ""
        self._minuteur = None
        self._derniere_emission = None     # instant (horloge) de la dernière émission
        self._ferme = False
        _THROTTLES_ACTIFS.add(self)

    def ajouter(self, texte):
        if not texte:
            return
        with self._verrou:
            if self._ferme:
                return
            self._tampon += texte
            if self._minuteur is not None:
                return                      # la fenêtre en cours flushera l'accumulé
            derniere = self._derniere_emission
            if derniere is not None and self._horloge() - derniere < self._periode:
                self._armer()               # trop tôt : pas d'immédiat, la fenêtre flushera
                return
            pret, self._tampon = self._tampon, ""
            self._noter_emission()
            self._armer()
            self._emettre_texte(pret)       # 1er delta d'une salve : immédiat

    def _armer(self):
        self._minuteur = self._fabriquer(self._periode, self._purger)
        self._minuteur.daemon = True
        self._minuteur.start()

    def _noter_emission(self):
        self._derniere_emission = self._horloge()

    def _purger(self):
        with self._verrou:
            pret, self._tampon, self._minuteur = self._tampon, "", None
            if pret and not self._ferme:
                self._noter_emission()
                self._emettre_texte(pret)

    def vider(self):
        with self._verrou:
            if self._minuteur is not None:
                self._minuteur.cancel()
            pret, self._tampon, self._minuteur = self._tampon, "", None
            if pret and not self._ferme:
                self._noter_emission()
                self._emettre_texte(pret)

    def jeter(self):
        """Jette le tampon sans fermer (changement de modèle, lot 14m-bis)."""
        with self._verrou:
            if self._minuteur is not None:
                self._minuteur.cancel()
            self._tampon, self._minuteur = "", None

    def annuler(self):
        """Fermeture sans flush (tour avorté, desappliquer) : annule le minuteur en
        cours et jette le tampon — aucun événement émis après coup."""
        with self._verrou:
            if self._minuteur is not None:
                self._minuteur.cancel()
            self._tampon, self._minuteur, self._ferme = "", None, True


class RenduBrut(Rendu):
    """Rendu du pont : markdown brut, pas de boîte terminal, pas d'ANSI.

    Sous-classe de ``agent_chat.Rendu`` : ``traiter`` (contrôle du flux : annulation,
    filtres de chunks, start/end/role) est hérité tel quel — seul l'affichage est
    remplacé. Mêmes effets de bord sur ``Etat`` que l'original (phases, code_execute)
    et même contrat public pour ``executer_tour`` (``traiter``/``terminer``/``texte_agent``).

    - chunks ``message`` et ``code`` → markdown brut throttlé via ``sortie.ecrire``
      (événements ``texte_delta``) ; le code est posé en fences markdown, le rendu
      coloré se fait côté frontend ;
    - chunks ``console`` → throttlés vers l'émetteur du pont (événements ``exec_output``),
      repli sur ``sortie.ecrire`` hors du pont ; pas de troncature ``MAX_LIGNES_SORTIE``.
    """

    def __init__(self, sortie, etat):
        super().__init__(sortie, etat)
        self.delta_texte = ThrottleTexte(sortie.ecrire)
        self.code_en_cours = ""      # bloc de code accumulé (volet, lot 2)
        self.console_en_cours = ""   # lot 19-5 : sortie accumulée (suivi progrès)
        self.code_langage = "python"
        emetteur = _EMETTEUR
        if emetteur is not None:
            self.delta_exec = ThrottleTexte(
                lambda texte: emetteur(
                    {"name": "exec_output",
                     "texte": tronquer_texte_evenement(texte)}))
        else:
            self.delta_exec = ThrottleTexte(sortie.ecrire)

    # --- ouverture / fermeture de blocs (contrat de la mère, sans affichage) ---
    def ouvrir(self, genre, fmt=None):
        self.fermer()
        self.bloc = genre
        self.bloc_vide = True
        if genre == "code":
            self.code_en_cours = ""
            self.code_langage = fmt or "python"
        self.etat.set_phase("reponse")
        # pas de fence ici : elle n'est posée qu'au premier contenu (bloc jamais
        # alimenté → aucune fence orpheline, cf. fermer/contenu)

    def fermer(self):
        if self.bloc is None:
            return
        genre, self.bloc = self.bloc, None
        if genre == "message":
            self.delta_texte.vider()
        elif genre == "code":
            code, langage = self.code_en_cours, self.code_langage
            self.code_en_cours = ""
            garde = _GARDE_ECRITURE
            if garde is not None and code.strip():
                # Volet (lot 2, §4bis) : bloque AVANT code_execute — prouvé dans
                # la source d'open-interpreter 0.4.3 (interpreter/core/respond.py) :
                # les chunks code (start/content/end) sont yieldés pendant le
                # stream LLM (« for chunk in interpreter.llm.run(...) »), puis un
                # chunk « confirmation » (« such that the user can stop code
                # execution »), et SEULEMENT ENSUITE computer.run() exécute. Le
                # générateur est donc suspendu à son yield — l'exécution n'a pas
                # encore eu lieu. Un refus lève Annule (même chemin que le double
                # Échap, sans annule.set() : rollback, pas de relance).
                garde(code, langage)
            if not self.bloc_vide:
                self.delta_texte.ajouter("\n```\n")
            self.delta_texte.vider()
            self.etat.code_execute = True
            self.etat.set_phase("exec")
        elif genre == "console":
            self.delta_exec.vider()
            suivi, texte = _SUIVI_SORTIE, self.console_en_cours
            self.console_en_cours = ""
            if suivi is not None:
                try:
                    suivi(texte)
                except Exception:
                    pass            # le suivi ne casse jamais le tour
            self.etat.set_phase("attente")

    # --- écriture du contenu (contrat de la mère, en brut) ---
    def contenu(self, genre, fmt, texte):
        if not texte:
            return
        if genre == "message" and self.bloc != "message" and not texte.strip():
            return                          # pas de bloc « Agent » vide
        if self.bloc != genre:
            self.ouvrir(genre, fmt)
        if self.bloc_vide:
            texte = texte.lstrip("\n")      # pas de ligne vide en début de bloc
            if not texte:
                return
            self.bloc_vide = False
            if genre == "code":
                self.delta_texte.ajouter(f"```{fmt or 'python'}\n")
        if genre == "message":
            self.texte_agent += texte
            self.delta_texte.ajouter(texte)
        elif genre == "code":
            self.code_en_cours += texte
            self.delta_texte.ajouter(texte)
        elif genre == "console":
            self.console_en_cours += texte
            self.delta_exec.ajouter(texte)

    def terminer(self):
        self.fermer()
        self.delta_texte.vider()
        self.delta_exec.vider()


class SurveillantPont:
    """Remplaçant no-op du Surveillant clavier : sans tty, l'arrêt passe par la commande
    ``stop`` du pont (Task 5). Même contrat d'usage (``demarrer``/``arreter`` inoffensifs)."""

    def __init__(self, etat):
        self.etat = etat

    def demarrer(self):
        pass

    def arreter(self):
        pass


def load_coffre_pont(mot_de_passe):
    """Déchiffre ``agent_chat.COFFRE`` — sans getpass, sans sys.exit, sans impression.

    Formats v1 (historique) et v2 (scrypt + sel, lot D) lus indifféremment
    (auto-détection au contenu) — le CLI historique, lui, ne lit que v1.

    Lève ``cryptography.fernet.InvalidToken`` si le mot de passe est faux (Task 5 :
    ``auth_erreur``), ``OSError`` si le coffre est absent, ``ValueError`` si le
    contenu est illisible ou d'une version inconnue.
    """
    from bridge_coffre import dechiffrer_coffre
    with open(agent_chat.COFFRE, "rb") as fp:
        return dechiffrer_coffre(fp.read(), mot_de_passe)


def appliquer_patches(agent_chat, emettre, etat_pont):
    """Remplace les symboles terminal de agent_chat ; renvoie ``{"desappliquer": ...}``."""
    global _EMETTEUR
    originaux = {
        "Rendu": agent_chat.Rendu,
        "proposer_suite": agent_chat.proposer_suite,
        "Surveillant": agent_chat.Surveillant,
        "load_coffre": agent_chat.load_coffre,
        "run_text_llm_corrige": agent_chat.run_text_llm_corrige,
        "parametres_slot": agent_chat.parametres_slot,
        "_flux_modele": agent_chat._flux_modele,
        "demander_resume": agent_chat.demander_resume,
        "fabriquer_completions": agent_chat.fabriquer_completions,
    }

    def proposer_suite_pont():
        if etat_pont.get("arret_demande") and not etat_pont.get("plafond_suite"):
            return False  # lot 11d : arrêt demandé, synthèse à la place
        # Lot 19-5 : plafond atteint — proposer Continuer malgré le
        # garde-fou, une seule fois par plafond.
        etat_pont.pop("plafond_suite", None)
        evenement = etat_pont.get("continuer_event")
        if evenement is None:
            emettre({"name": "suite_proposee"})
            return False                    # pas de mécanisme branché : ne jamais relancer en silence
        # Purge AVANT de proposer : un clic « continuer » arrivé après un délai
        # expiré laisserait l'event posé et ferait continuer la suite suivante
        # sans que l'utilisateur l'ait vue.
        evenement.clear()
        etat_pont.pop("continuer_valeur", None)
        # Lot 19-5 : plafond atteint — le résumé factuel du pont voyage
        # avec la proposition ; la reprise remet les compteurs à zéro.
        proposition = {"name": "suite_proposee"}
        if etat_pont.get("suite_resume"):
            proposition["resume"] = etat_pont["suite_resume"]
        emettre(proposition)
        if not evenement.wait(timeout=DELAI_CONTINUER):
            # Délai dépassé : on ne continue pas, et l'UI ferme ses boutons.
            evenement.clear()
            emettre({"name": "attente_expiree", "genre": "suite"})
            return False
        valeur = etat_pont.get("continuer_valeur", True)
        evenement.clear()                   # consommé : un tour suivant rebloquera
        if valeur:
            sur_continuer = etat_pont.get("sur_continuer")
            if callable(sur_continuer):
                try:
                    sur_continuer()
                except Exception:
                    pass
        return bool(valeur)

    _EMETTEUR = emettre
    _GARDE_ECRITURE = None               # le pont l'installe après les patches
    _SUIVI_SORTIE = None                 # idem (lot 19-5)
    agent_chat.Rendu = RenduBrut
    agent_chat.proposer_suite = proposer_suite_pont
    agent_chat.Surveillant = SurveillantPont
    # Lu par configurer_interpreter : à poser avant lui.
    agent_chat.run_text_llm_corrige = avec_reprise(
        agent_chat.run_text_llm_corrige, lambda: bool(etat_pont.get("arret_demande")))
    agent_chat.load_coffre = load_coffre_pont

    def parametres_slot_pont(slot):
        p = originaux["parametres_slot"](slot)
        # Lot 19-34 : l'adaptateur DeepSeek de litellm jette les images sans le
        # dire ; la même adresse, vue comme « openai », les transmet.
        if etat_pont.get("images_en_cours") and p["model"].startswith("deepseek/") \
                and p.get("api_base"):
            p["model"] = "openai/" + p["model"].split("/", 1)[1]
        # Lot 15 : délai propre au fournisseur (IA locales surtout). Le
        # chien de garde du flux est aligné dans flux_modele_pont.
        # Redirections : aucune option litellm vérifiable ici (litellm
        # absent de la machine de dev) — on n'envoie pas de paramètre non
        # vérifié ; le client Tester, lui, refuse tout autre hôte.
        delai = getattr(slot, "delai_regle", 0) or 0
        if delai:
            p["timeout"] = delai
        # Lot 19-33 : niveau de l'alias pour ce tour (petit mot et souris
        # compris) ; absent, l'ancien réglage par modèle.
        niveau = etat_pont.get("niveau_reflexion")
        if niveau and bridge_alias.niveaux(slot, etat_pont.get("catalogue_openrouter")):
            if etat_pont.get("souris_tour") or etat_pont.get("resume_en_cours"):
                niveau = "eteinte"
            extra = bridge_alias.extra_body(
                slot, niveau, etat_pont.get("catalogue_openrouter"))
            base = p.get("extra_body")
            p["extra_body"] = {**(base if isinstance(base, dict) else {}), **extra}
            if not p["extra_body"]:
                del p["extra_body"]
            return p
        reglages = etat_pont.get("raisonnement")
        if etat_pont.get("souris_tour"):
            # Seulement ce tour, et sans effet si le modèle réfléchit toujours.
            reglages = {bridge_raisonnement.cle_modele(slot): False}
        try:
            return bridge_raisonnement.appliquer_extra_body(
                p, slot, reglages,
                etat_pont.get("catalogue_openrouter"))
        except Exception:
            return dict(p)

    agent_chat.parametres_slot = parametres_slot_pont

    def demander_resume_pont(etat, texte):
        """Compactage : 1200 tokens au plus, des pensées les mangeraient."""
        etat_pont["resume_en_cours"] = True
        try:
            return originaux["demander_resume"](etat, texte)
        finally:
            etat_pont.pop("resume_en_cours", None)

    agent_chat.demander_resume = demander_resume_pont

    # Lot 14m-bis : colonne Raisonnement. Enveloppe _flux_modele : chaque
    # morceau passe sans changement ; le texte de raisonnement part aussi en
    # raisonnement_delta (regroupé 50 ms, masqué côté pont comme les
    # réponses). Une erreur ici ne casse jamais la réponse.
    throttle_raisonnement = ThrottleTexte(
        lambda texte: emettre({"name": "raisonnement_delta", "texte": texte,
                               "cle": etat_pont.get("raisonnement_cle")}))
    etat_pont["raisonnement_flush"] = throttle_raisonnement.vider

    def _texte_raisonnement(chunk):
        try:
            delta = chunk["choices"][0]["delta"]
        except Exception:
            try:
                delta = chunk.choices[0].delta
            except Exception:
                return ""
        for nom in ("reasoning_content", "reasoning"):
            try:
                valeur = delta.get(nom) if hasattr(delta, "get") else getattr(delta, nom, None)
            except Exception:
                valeur = None
            if isinstance(valeur, str) and valeur:
                return valeur
        return ""

    def _separer_pensees(chunk, filtre):
        """Retire du texte du morceau les pensées entre <think> ; les rend."""
        try:
            delta = chunk["choices"][0]["delta"]
        except Exception:
            try:
                delta = chunk.choices[0].delta
            except Exception:
                return ""
        contenu = delta.get("content") if hasattr(delta, "get") \
            else getattr(delta, "content", None)
        if not isinstance(contenu, str) or not contenu:
            return ""
        pensee, reponse = filtre.passer(contenu)
        if reponse != contenu:
            if isinstance(delta, dict):
                delta["content"] = reponse
            else:
                delta.content = reponse
        return pensee

    def _modele_reel_du_chunk(chunk, slot):
        """Vrai modèle d'un morceau de flux : en-tête x-routed-via si
        litellm l'expose (_hidden_params), sinon champ model."""
        try:
            caches = chunk.get("_hidden_params") if isinstance(chunk, dict) \
                else getattr(chunk, "_hidden_params", None)
            if isinstance(caches, dict):
                for cle in ("additional_headers", "headers"):
                    entetes = caches.get(cle)
                    if isinstance(entetes, dict):
                        for nom, valeur in entetes.items():
                            if str(nom).lower() == "x-routed-via" and valeur:
                                return str(valeur).strip()[:200]
            modele = chunk.get("model") if isinstance(chunk, dict) \
                else getattr(chunk, "model", None)
            if isinstance(modele, str) and modele.strip():
                return modele.strip()[:200]
        except Exception:
            pass
        return ""

    class _LitellmEcoute:
        """litellm remplace le modèle rendu par celui demandé (« auto ») et ne
        met pas les en-têtes HTTP dans les morceaux : on lit x-routed-via sur
        la réponse elle-même."""

        def __init__(self, vrai, slot):
            self._vrai, self._slot = vrai, slot

        def __getattr__(self, nom):
            return getattr(self._vrai, nom)

        def completion(self, *args, **kwargs):
            reponse = self._vrai.completion(*args, **kwargs)
            try:
                sources = [getattr(reponse, "_response_headers", None)]
                caches = getattr(reponse, "_hidden_params", None) or {}
                sources += [caches.get("additional_headers"), caches.get("headers")]
                for entetes in sources:
                    for nom, valeur in dict(entetes or {}).items():
                        if str(nom).lower().endswith("x-routed-via") and valeur:
                            self._slot.modele_reel = str(valeur).strip()[:200]
                            return reponse
            except Exception:
                pass
            return reponse

    def _verifier_contexte_local(params, slot):
        """IA locale : si la consigne système seule dépasse la fenêtre
        réglée, refuser avant l'envoi (jamais de demande coupée en
        silence). L'historique, lui, est déjà ajusté par le backend."""
        if not getattr(slot, "local", False):
            return
        contexte = int(getattr(slot, "contexte_regle", 0) or 0)
        if not contexte:
            return
        messages = params.get("messages") or []
        systeme = [m for m in messages
                   if isinstance(m, dict) and m.get("role") == "system"]
        estime_systeme = agent_chat.estimer_tokens(systeme)
        estime_total = agent_chat.estimer_tokens(messages)
        if estime_systeme > contexte or estime_total > contexte:
            nom = bridge_fournisseurs.nom_fournisseur(
                getattr(slot, "fournisseur_id", "")) or slot.fournisseur
            raise bridge_fournisseurs.ContexteLocalTropLong(
                f"La consigne de SAM (~{estime_systeme:,} tokens) ne tient "
                f"pas dans la fenêtre réglée pour {nom} ({contexte:,} "
                "tokens). Augmente la fenêtre de contexte du modèle local "
                "dans API et Modèles, ou choisis un modèle en ligne.")

    def _flux_avec_images(litellm, params, slot, etat, **kwargs):
        """Mode Chat : images jointes données au modèle s'il les voit. Un
        modèle qui les refuse est rappelé une fois sans elles, prévenu."""
        joints = etat_pont.get("joints")
        if joints is None or etat_pont.get("resume_en_cours"):
            yield from originaux["_flux_modele"](litellm, params, slot, etat, **kwargs)
            return
        voit = bridge_alias.voit_images(slot) and not getattr(slot, "sans_images", False)
        messages, images = joints.etendre(params.get("messages"), voit)
        _verifier_contexte_local({"messages": messages}, slot)
        etat_pont["images_en_cours"] = bool(images)
        commence = False
        try:
            for chunk in originaux["_flux_modele"](
                    litellm, {**params, "messages": messages}, slot, etat, **kwargs):
                commence = True
                yield chunk
            return
        except Exception as e:
            if commence or not images or not bridge_joints.refus_image(e):
                raise
            slot.sans_images = True
        finally:
            etat_pont.pop("images_en_cours", None)
        messages, _ = joints.etendre(params.get("messages"), False)
        yield from originaux["_flux_modele"](
            litellm, {**params, "messages": messages}, slot, etat, **kwargs)

    def flux_modele_pont(litellm, params, slot, etat, **kwargs):
        _verifier_contexte_local(params, slot)
        tour = etat_pont.get("raisonnement_tour")
        modele = f"{getattr(slot, 'fournisseur', '')}|{getattr(slot, 'label', '')}"
        separateur = ""
        try:
            if isinstance(tour, dict):
                if tour.get("modele") and tour["modele"] != modele and tour.get("texte"):
                    # Échec puis autre modèle : on repart de zéro.
                    throttle_raisonnement.jeter()
                    tour.update(texte="", modele=modele, debut=None, tronque=False)
                    emettre({"name": "raisonnement_reset",
                             "cle": etat_pont.get("raisonnement_cle")})
                elif tour.get("texte"):
                    separateur = "\n" if tour["texte"].endswith("\n") else "\n\n"
                tour["modele"] = modele
        except Exception:
            pass
        # Lot 15 : première réponse lente admise pour les IA locales — le
        # chien de garde du premier token suit le délai réglé du slot.
        delai_regle = int(getattr(slot, "delai_regle", 0) or 0)
        delai_avant = agent_chat.DELAI_PREMIER_TOKEN
        if delai_regle > delai_avant:
            agent_chat.DELAI_PREMIER_TOKEN = delai_regle
        succes_note = False
        slot.modele_reel = ""       # celui de l'appel précédent ne vaut plus
        ecoute = _LitellmEcoute(litellm, slot)
        filtre = bridge_alias.FiltrePensees()
        try:
            for chunk in _flux_avec_images(ecoute, params, slot, etat, **kwargs):
                reel = _modele_reel_du_chunk(chunk, slot)
                if reel and reel != slot.label:
                    slot.modele_reel = reel
                reel = slot.modele_reel or reel
                if not succes_note:
                    succes_note = True
                    noter = getattr(etat, "noter_succes", None)
                    if callable(noter):
                        noter(slot, reel)
                try:
                    texte = _texte_raisonnement(chunk) + _separer_pensees(chunk, filtre)
                    if texte and isinstance(tour, dict) and not tour.get("tronque"):
                        if separateur:
                            texte = separateur + texte
                            separateur = ""
                        if tour.get("debut") is None:
                            tour["debut"] = time.monotonic()
                        tour["fin"] = time.monotonic()
                        place = 200_000 - len(tour.get("texte", ""))
                        if len(texte) > place:
                            texte = texte[:max(place, 0)] + "\n… suite non affichée"
                            tour["tronque"] = True
                        tour["texte"] = tour.get("texte", "") + texte
                        throttle_raisonnement.ajouter(texte)
                except Exception:
                    pass
                yield chunk
            reste = filtre.reste()
            if reste:       # flux fini sur un début de balise : c'était du texte
                yield {"choices": [{"delta": {"content": reste}}]}
        finally:
            agent_chat.DELAI_PREMIER_TOKEN = delai_avant
        try:
            throttle_raisonnement.vider()
        except Exception:
            pass

    agent_chat._flux_modele = flux_modele_pont

    # Lot 15 : si aucun modèle n'a répondu, le dire dans le chat (la ligne
    # console du backend est repliée, donc invisible).
    def fabriquer_completions_pont(etat, sortie):
        completions = originaux["fabriquer_completions"](etat, sortie)

        def completions_pont(**params):
            try:
                yield from completions(**params)
            except agent_chat.AucunModele:
                noter = getattr(etat, "noter_aucun_modele", None)
                if callable(noter):
                    noter()
                raise

        return completions_pont

    agent_chat.fabriquer_completions = fabriquer_completions_pont
    restaurer_modeles = appliquer_modeles(agent_chat)   # slug OpenRouter 1214 + tarif

    def desappliquer():
        global _EMETTEUR, _GARDE_ECRITURE, _SUIVI_SORTIE
        for throttle in list(_THROTTLES_ACTIFS):
            throttle.annuler()              # fermeture sûre : pas d'émission après coup
        for nom, original in originaux.items():
            setattr(agent_chat, nom, original)
        restaurer_modeles()
        _EMETTEUR = None
        _GARDE_ECRITURE = None
        _SUIVI_SORTIE = None

    return {"desappliquer": desappliquer}
