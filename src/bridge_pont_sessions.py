# Classe mère de Pont : sessions, mémoire, contexte, coffre.
# Lot 19-48 : déplacé de bridge.py sans changement.

import os
from bridge_pont_commun import (agent_chat, ecriture, chiffrer_coffre,
    _maintenant_iso, identifiant_valide, est_resume, bridge_resume,
    base_donnees, chemin_coffre_explicite)


class PontSessions:
    # ── sessions ──
    def commande_resume_lire(self, commande):
        """Lecture seule d'un résumé du matin ; ne change jamais la session
        active (pas de open_session, pas de file de tours)."""
        sid = commande.get("session")
        if not identifiant_valide(sid):
            self.repondre(commande, "erreur", message="identifiant de session invalide")
            return
        try:
            session = self.sessions.lire(sid)
        except Exception:       # noqa : lecture impossible -> erreur courte
            session = None
        if session is None:
            self.repondre(commande, "erreur", message="résumé introuvable")
            return
        if not est_resume(session):
            self.repondre(commande, "erreur",
                          message="cette discussion n'est pas un résumé du matin")
            return
        try:
            page = bridge_resume.page_resume(session)
        except Exception:       # noqa : session abîmée -> erreur courte
            page = None
        if page is None:
            self.repondre(commande, "erreur", message="résumé illisible")
            return
        self.repondre(commande, resume_page=page)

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

    def commande_reaction(self, commande):
        """Lot 14m : pouce sur une réponse (1, -1 ou 0), session active seulement."""
        if not self.authentifie:
            self.repondre(commande, "erreur", message="coffre verrouillé")
            return
        session = self.session_active
        if session is None:
            self.repondre(commande, "erreur", message="aucune session active")
            return
        reponse = commande.get("reponse")
        valeur = commande.get("valeur")
        if (not isinstance(reponse, str) or not 1 <= len(reponse) <= 64
                or not all(c.isalnum() or c in "_-" for c in reponse)):
            self.repondre(commande, "erreur", message="identifiant de réponse invalide")
            return
        if isinstance(valeur, bool) or not isinstance(valeur, int) or valeur not in (-1, 0, 1):
            self.repondre(commande, "erreur", message="valeur de réaction invalide")
            return
        avant = self._reactions_valides(session.get("reactions"))
        reactions = dict(avant)
        if valeur == 0:
            reactions.pop(reponse, None)
        else:
            reactions[reponse] = valeur
        session["reactions"] = reactions
        try:
            self.sessions.sauver(session)
        except Exception as e:      # noqa
            session["reactions"] = avant
            self.repondre(commande, "erreur", message=f"enregistrement impossible : {e}")
            return
        self.repondre(commande, reponse=reponse, valeur=valeur, reactions=dict(reactions))

    def commande_delete_session(self, commande):
        sid = commande.get("session")
        if not identifiant_valide(sid):
            self.repondre(commande, "erreur", message="identifiant de session invalide")
            return
        # Lot 19-51 : dès la demande, le groupe de cette discussion
        # est arrêté et son résultat jeté (la suppression du fichier
        # reste sérialisée ci-dessous).
        self._agents_discussion_supprimee(sid)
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
            etait = self.godmode_actif or self.attente_mot_de_passe
            self.godmode_actif = False
            self.attente_mot_de_passe = False
            # Godmode par session (post-11h) : prévenir l'interface.
            if etait:
                self.emettre({"name": "godmode", "actif": False, "attente": False})
            self.activer_session(session)
            # Lot 19-51 : ouverte par l'utilisateur = lue (sauf
            # fenêtre connue pas au premier plan).
            self._agents_discussion_ouverte(session.get("id"))
            self.repondre(commande, titre=session.get("titre", ""))
        except Exception as e:      # noqa : une commande reçoit toujours une réponse
            self.repondre(commande, "erreur", message=str(e))

    def _repartir_vierge(self):
        """Discussion ouverte supprimée : une neuve prend sa place. Sans elle,
        SAM gardait les anciens messages, et le message suivant n'était ni
        enregistré ni accepté pour lancer les agents."""
        if self.godmode_actif or self.attente_mot_de_passe:
            self.emettre({"name": "godmode", "actif": False, "attente": False})
        self.godmode_actif = self.attente_mot_de_passe = False
        self.autorisation_session = False
        session = self.sessions.creer()
        agent_chat.SESSION_OPENCODE = session["session_opencode"]
        if self.interpreter is not None:
            self.interpreter.messages = []
        self.historique = []
        self.session_active = session
        self._reset_travail_19_5()
        self.basculer_memoire(session)

    def faire_delete_session(self, commande):
        try:
            sid = commande.get("session")
            self.sessions.supprimer(sid)
            self.memoires.supprimer(sid)
            self.depenses_sessions.pop(sid, None)  # m3 : pas de fuite lente
            if (self.session_active is not None
                    and self.session_active.get("id") == commande.get("session")):
                self._repartir_vierge()
            self.repondre(commande, supprime=commande.get("session"))  # Fix A (revue)
        except Exception as e:      # noqa
            self.repondre(commande, "erreur", message=str(e))

    def faire_new_session(self, commande):
        """Comme le /reset du CLI : SESSION_OPENCODE régénéré, conversation vidée.

        Réutilisation (spec) : si la session active n'a encore aucun message,
        rien de nouveau n'est créé — même id renvoyée telle quelle (deux
        new_session d'affilée = une seule session sur disque)."""
        try:
            actif = self.session_active
            vierge = (actif is not None and not actif.get("messages")
                      and not actif.get("historique"))
            session = actif if vierge else self.sessions.creer()
            etait = self.godmode_actif or self.attente_mot_de_passe
            self.godmode_actif = False
            self.attente_mot_de_passe = False
            # Godmode par session (post-11h) : prévenir l'interface.
            if etait:
                self.emettre({"name": "godmode", "actif": False, "attente": False})
            if self.interpreter is not None:
                self.interpreter.messages = []
            self.historique = []
            # No-op sur réutilisation (l'id est déjà le courant), régénération
            # comme /reset sinon.
            agent_chat.SESSION_OPENCODE = session["session_opencode"]
            self.session_active = session
            self.autorisation_session = False   # volet (lot 2) : RAM de session seulement
            self._reset_travail_19_5()
            self.basculer_memoire(session)
            # Pas de fichier avant le premier message (checkpoint) : une page
            # vide n'est pas une discussion.
            self.repondre(commande, session=session["id"],
                          titre=session.get("titre", ""))
        except Exception as e:      # noqa
            self.repondre(commande, "erreur", message=str(e))

    # ── mémoire / contexte / modèles ──
    def basculer_memoire(self, session):
        """M2 : redirige FICHIER_MEMOIRE vers le fichier de la session (ou le
        repli). Les fonctions memoire_* du backend suivent sans modification.
        M5 : id corrompu (JSON édité) -> repli global, jamais de crash."""
        try:
            sid = session.get("id") if session is not None else None
            if sid is None:
                raise ValueError("pas de session")
            self.memoires.creer(sid)
            agent_chat.FICHIER_MEMOIRE = self.memoires.chemin(sid)
        except (ValueError, TypeError, AttributeError):
            agent_chat.FICHIER_MEMOIRE = self.memoire_globale

    def migrer_memoire_globale(self):
        """M3 : archive le memoire.txt global (daté, jamais relu), une seule
        fois (marqueur). Sessions existantes = mémoire vierge."""
        marqueur = os.path.join(self.memoires.dossier, ".migration_faite")
        if os.path.exists(marqueur):
            return
        try:
            if os.path.isfile(self.memoire_globale):
                from datetime import date
                cible = os.path.join(os.path.dirname(self.memoire_globale),
                                     f"memoire-avant-sessions-{date.today().isoformat()}.txt")
                os.replace(self.memoire_globale, cible)
        except OSError:
            pass
        try:
            with open(marqueur, "w", encoding="utf-8") as f:
                f.write("1")
        except OSError:
            pass

    def faire_memory(self, commande):
        """M2 : exécute une commande mémoire sur le thread principal, APRÈS les
        tours/switches en file — session_active toujours à jour."""
        nom = commande.get("name")
        try:
            if nom == "memory_add":
                self.faire_memory_add(commande)
            elif nom == "memory_list":
                if self.session_active is None:
                    self.repondre(commande, "erreur", message="aucune session active")
                    return
                self.basculer_memoire(self.session_active)
                self.repondre(commande, items=agent_chat.memoire_lire())
            elif nom == "memory_delete":
                self.faire_memory_delete(commande)
            elif nom == "memory_count":
                self.faire_memory_count(commande)
        except Exception as e:      # noqa : une commande reçoit toujours une réponse
            self.repondre(commande, "erreur", message=str(e))

    def faire_memory_add(self, commande):
        if self.session_active is None:  # M6 : pas de résurrection du global
            self.repondre(commande, "erreur", message="aucune session active")
            return
        self.basculer_memoire(self.session_active)
        texte = commande.get("texte")
        if not isinstance(texte, str) or not texte.strip():
            self.repondre(commande, "erreur", message="texte manquant")
        else:
            self.repondre(commande, ajoute=agent_chat.memoire_ajouter(texte))

    def faire_memory_delete(self, commande):
        if self.session_active is None:  # M6 : pas de suppression dans le vide
            self.repondre(commande, "erreur", message="aucune session active")
            return
        self.basculer_memoire(self.session_active)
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

    def faire_memory_count(self, commande):
        """M4 : nombre de souvenirs d'une session (volet de suppression)."""
        sid = commande.get("session")
        if not identifiant_valide(sid):
            self.repondre(commande, "erreur", message="identifiant de session invalide")
            return
        if not self.memoires.existe(sid):  # MINEUR-5 : fantôme -> erreur, pas 0
            self.repondre(commande, "erreur", message="session inconnue")
            return
        self.repondre(commande, session=sid, nombre=self.memoires.compter(sid))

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
        systeme_reel = self.tokens_systeme_reel()
        champs = {} if systeme_reel is None else {"systeme_reel": systeme_reel}
        self.repondre(commande, utilise=utilise, fenetre=fen, **champs,
                      pourcentage=100 * utilise // max(fen, 1), modele=slot.label,
                      plafond=agent_chat.CONTEXTE_MAX_UTILISE,
                      seuil=min(1.0, agent_chat.SEUIL_COMPACTAGE),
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

    def commande_depenses(self, commande):
        """T12 : suivi local des coûts (pas le solde fournisseurs) — total
        depuis le lancement + compteur de la session active. Lecture seule."""
        sid = self.session_active.get("id") if self.session_active else None
        compteur = (self.session_active or {}).get("compteur")
        compteur = compteur if isinstance(compteur, dict) else {}
        self.repondre(commande, total=round(self.depenses_total, 5),
                      session=round(self.depenses_sessions.get(sid, 0.0), 5),
                      discussion={"tokens": int(compteur.get("tokens") or 0),
                                  "cout": round(float(compteur.get("cout") or 0), 5)})

    def cumuler_depense(self, meta):
        """T12 : après chaque tour, le coût du méta alimente le total et la
        session active (zéro coût tracé → rien à cumuler). Accumulation brute,
        arrondi à la lecture (pas de dérive) ; booléens et non-finis ignorés."""
        import math
        cout = meta.get("cout")
        tokens = meta.get("tokens_total")
        if self.session_active is not None and isinstance(tokens, int):
            # Gardé avec la discussion : juste même après un redémarrage.
            avant = self.session_active.get("compteur")
            avant = avant if isinstance(avant, dict) else {}
            valable = isinstance(cout, (int, float)) and not isinstance(cout, bool) \
                and math.isfinite(cout)
            self.session_active["compteur"] = {
                "tokens": int(avant.get("tokens") or 0) + tokens,
                "cout": float(avant.get("cout") or 0) + (cout if valable else 0)}
        if isinstance(cout, bool) or not isinstance(cout, (int, float)):
            return
        if not math.isfinite(cout):
            return
        self.depenses_total += cout
        if self.session_active is not None:
            sid = self.session_active.get("id")
            self.depenses_sessions[sid] = self.depenses_sessions.get(sid, 0.0) + cout

    def commande_coffre_statut(self, commande):
        """T14 : le coffre est-il configuré ? Jamais les clés, juste l'existence
        du fichier chiffré. Lecture seule."""
        chemin = agent_chat.COFFRE
        configure = os.path.isfile(chemin) and os.access(chemin, os.R_OK)
        self.repondre(commande, configure=bool(configure))

    def commande_coffre_creer(self, commande):
        """Task 4 portable : premier lancement — crée le coffre chiffré
        (jamais d'écrasement silencieux : existant → erreur). Le mot de passe
        et les clés ne transitent que par ce canal IPC local, jamais argv/logs.
        Répond « ok » ; l'UI enchaîne avec authenticate (chemin éprouvé)."""
        mot_de_passe = commande.get("password") or ""
        mot_de_passe_app = commande.get("app_password") or ""
        cles = commande.get("cles") or {}
        if not isinstance(cles, dict):
            cles = {}
        chemin = (chemin_coffre_explicite()
                  or (os.path.join(base_donnees(), "coffre.enc")
                      if base_donnees() else agent_chat.COFFRE))
        if os.path.exists(chemin):
            self.repondre(commande, "erreur",
                          message="un coffre existe déjà (supprime-le pour recommencer)")
            return
        if not mot_de_passe:
            self.repondre(commande, "erreur",
                          message="le mot de passe du coffre ne peut pas être vide")
            return
        if not mot_de_passe_app:
            self.repondre(commande, "erreur",
                          message="le mot de passe app ne peut pas être vide")
            return
        secrets = {"app_password": mot_de_passe_app}
        for nom in ("openrouter_api_key", "deepseek_api_key", "opencode_go_api_key"):
            valeur = cles.get(nom)
            if isinstance(valeur, str) and valeur.strip():
                secrets[nom] = valeur.strip()
        # Compat ancien agent : champ historique 'api_key' (cf. setup_coffre).
        secrets["api_key"] = (secrets.get("openrouter_api_key")
                              or secrets.get("deepseek_api_key") or "")
        if not secrets["api_key"] and not secrets.get("opencode_go_api_key"):
            self.repondre(commande, "erreur",
                          message="aucune clé saisie : le coffre ne servirait à rien")
            return
        try:
            ecriture.ecrire_atomique(os.path.abspath(chemin),
                                     chiffrer_coffre(secrets, mot_de_passe))
        except Exception as e:      # noqa : disque en échec → erreur explicite, pas de demi-coffre
            self.repondre(commande, "erreur",
                          message=f"coffre non créé : {e}")
            return
        self.repondre(commande)
