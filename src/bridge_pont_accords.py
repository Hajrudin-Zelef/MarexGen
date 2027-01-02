# Classe mère de Pont : accords : Godmode, volet de confirmation, lot 19-5, absence de progrès, carte d'accord.
# Lot 19-48 : déplacé de bridge.py sans changement.

import hashlib
import os
import re
import threading
from bridge_pont_commun import (RACINE, agent_chat, bridge_autorisations, ecriture,
    RAISON_ARTICLES, RAISON_MODIFICATION_FICHIER, RAISON_SIGNATURE,
    RAISON_SUPPRESSION_LISTE, analyser_action_sensible, commande_pc,
    geste_souris, phrase_souris, proposition_office, semble_ecriture,
    code_vers_contenu_interdit, code_touche_fichier_protege,
    hacher_mot_de_passe, masquer, verifier_mot_de_passe,
    noter_accord_signature, noter_accord_suppression,
    noter_accord_modification, noter_accord_page_valider,
    accord_modification_present, skills_disponibles)


class PontAccords:
    # ── Godmode (lot 11h) ──
    def _fichier_securite(self):
        return os.path.join(self.dossier_app, "securite.json")

    def _lire_securite(self):
        import json as _json
        try:
            with open(self._fichier_securite(), encoding="utf-8") as f:
                return _json.load(f)
        except Exception:
            return {}

    def _ecrire_securite(self, donnees):
        ecriture.ecrire_json(self._fichier_securite(), donnees)

    def _godmode_demander(self, commande):
        if not self._lire_securite().get("godmode"):
            self.emettre({"name": "godmode", "actif": False, "attente": False,
                          "message": "Définis d'abord un mot de passe dans Paramètres › Sécurité"})
            self.repondre(commande)
            return
        self.attente_mot_de_passe = True
        self.emettre({"name": "godmode", "actif": False, "attente": True})
        self.repondre(commande)

    def _godmode_tenter(self, commande, mot_de_passe):
        donnees = self._lire_securite()
        enregistre = donnees.get("godmode")
        if not enregistre:
            self.attente_mot_de_passe = False
            self.emettre({"name": "godmode", "actif": False, "attente": False,
                          "message": "Définis d'abord un mot de passe dans Paramètres › Sécurité"})
            self.repondre(commande)
            return
        if donnees.get("bloque_jusqua", 0) > self.horloge():
            self.emettre({"name": "godmode", "actif": False, "attente": True,
                          "message": "Trop de tentatives. Réessaie dans quelques minutes."})
            self.repondre(commande)
            return
        if verifier_mot_de_passe(mot_de_passe, enregistre):
            donnees["echecs"] = 0
            donnees.pop("bloque_jusqua", None)
            self._ecrire_securite(donnees)
            self.attente_mot_de_passe = False
            self.godmode_actif = True
            self.emettre({"name": "godmode", "actif": True, "attente": False})
        else:
            donnees["echecs"] = donnees.get("echecs", 0) + 1
            if donnees["echecs"] >= 3:
                donnees["bloque_jusqua"] = self.horloge() + 300
                donnees["echecs"] = 0
            self._ecrire_securite(donnees)
            self.emettre({"name": "godmode", "actif": False, "attente": True,
                          "message": "Mot de passe incorrect"})
        self.repondre(commande)

    def commande_godmode(self, commande):
        nom = commande.get("name")
        if nom == "godmode_statut":
            self.repondre(commande, defini=bool(self._lire_securite().get("godmode")),
                          actif=self.godmode_actif)
            return
        if nom == "godmode_verrouiller":
            self.godmode_actif = False
            self.attente_mot_de_passe = False
            self.emettre({"name": "godmode", "actif": False, "attente": False})
            self.repondre(commande)
            return
        if nom == "godmode_deverrouiller":
            self.attente_mot_de_passe = True
            self._godmode_tenter(commande, str(commande.get("password") or ""))
            return
        # godmode_definir : mot de passe du coffre exigé (+ ancien si défini)
        nouveau = str(commande.get("password") or "")
        if len(nouveau) < 12:
            self.repondre(commande, "erreur",
                          message="Mot de passe Godmode : 12 caractères minimum")
            return
        chargeur = self.injection.get("load_coffre") or agent_chat.load_coffre
        try:
            chargeur(str(commande.get("password_coffre") or ""))
        except Exception:
            self.repondre(commande, "erreur", message="Mot de passe du coffre incorrect")
            return
        donnees = self._lire_securite()
        if donnees.get("godmode") and not verifier_mot_de_passe(
                str(commande.get("ancien") or ""), donnees["godmode"]):
            self.repondre(commande, "erreur", message="Ancien mot de passe Godmode incorrect")
            return
        donnees["godmode"] = hacher_mot_de_passe(nouveau)
        donnees["echecs"] = 0
        donnees.pop("bloque_jusqua", None)
        self._ecrire_securite(donnees)
        self.repondre(commande)

    # ── volet de confirmation d'écriture (lot 2, §4bis) ──
    # Borne du code joint à autorisation_demandee (le bloc complet transite
    # déjà en deltas ; le volet n'a besoin que d'un aperçu).
    CODE_DEMANDE_MAX = 4000

    # Délai maximal d'attente d'une réponse au volet (lot stabilité) : au-delà,
    # REFUS explicite et l'UI est prévenue (attente_expiree) pour fermer le
    # volet — jamais un tour gelé pour toujours. Injectable en test
    # (monkeypatch de l'attribut de classe).
    DELAI_AUTORISATION = 600.0   # 10 min

    # ── lot 19-5 : effets, accords portés, substitution, progrès ──
    # Genres toujours redemandés, accord jamais porté (brief §4 + tâche).
    _GENRES_A_CHAQUE_FOIS = ("suppression", "envoi", "envoyer", "signature",
                             "signer", "article", "page_valider", "valider",
                             "payer", "paiement", "page", "protege", "arret")
    _GENRES_SANS_CARTE = ("creation", "création", "lecture", "aucun", "")

    def _compter_execution(self):
        self.executions_tour += 1
        maximum = int(self.parametres.get("executions_max") or 150)
        if self.executions_tour > maximum:
            # Plafond haut atteint : résumé + proposer Continuer
            # (suite_proposee existant, via proposer_suite du backend ;
            # reprise = compteurs remis à zéro par _sur_continuer).
            self.plafond_atteint = "executions"
            self.etat_pont["suite_resume"] = self._resume_plafond()
            self.etat_pont["plafond_suite"] = True
            self.declencher_arret("garde-fou")
            raise agent_chat.Annule()

    def _resume_plafond(self):
        return (f"{self.executions_tour} étapes faites"
                + (f", {len(self.fichiers_crees)} fichier(s) créé(s)"
                   if self.fichiers_crees else "")
                + " : plafond de sécurité atteint, le travail peut continuer.")

    @staticmethod
    def _hash_texte(texte):
        return hashlib.sha256(
            str(texte).encode("utf-8", "replace")).hexdigest()

    def _lecture_web_libre(self, code, langage):
        """Lot 19-59 : en mode Chat, chercher et lire avec les outils de
        MarexGen passe sans carte, globe allumé seulement."""
        if not self.parametres.get("web_defaut", True):
            return False
        lus = bridge_autorisations.lecture_web_seule(
            code, langage, os.path.join(RACINE, "src"), self.variables_noyau)
        return bool(lus) and ("page" not in lus
                              or self.page_sans_fenetre_actif())

    def _effets_bloc(self, code, langage):
        """Effets §3 du bloc, via analyser_bloc (partie A) quand il est là.

        Contrat partie A : analyser_bloc(code, langage, contexte) ->
        list[dict] genre/raison/phrase/cibles/portee/a_chaque_fois, le
        contexte porte fichiers_crees. Repli (partie A absente) :
        analyser_action_sensible, un seul effet, genre déduit de la raison.
        """
        self._oublier_fichiers_changes()
        contexte = {
            "fichiers_crees": set(self.fichiers_crees),
            "dossier_app": self.dossier_app,
            "permission": self.parametres.get("permission") or "auto",
            "godmode": bool(self.godmode_actif),
            "cwd": self.cwd_noyau,
            "variables": self.variables_noyau,
            "creations": set(),
        }
        self._creations_bloc = contexte["creations"]
        analyser = getattr(bridge_autorisations, "analyser_bloc", None)
        effets = None
        if callable(analyser):
            try:
                effets = analyser(code, langage, contexte)
            except TypeError:
                try:
                    effets = analyser(code, langage)
                except Exception:
                    effets = None
            except Exception:
                effets = None        # repli ci-dessous, jamais un passage libre
        if effets is None:
            raison, extrait = analyser_action_sensible(code, langage)
            if not raison:
                return []
            genre = self._genre_depuis_raison(raison)
            effets = [{"genre": genre, "raison": raison,
                       "phrase": self._phrase_effet(genre, raison, []),
                       "cibles": [], "portee": extrait or genre,
                       "a_chaque_fois": self._a_chaque_fois(genre)}]
        normalises = []
        for effet in effets or []:
            if not isinstance(effet, dict):
                continue
            genre = str(effet.get("genre") or "").strip().lower()
            raison = str(effet.get("raison") or genre)
            cibles = [str(c) for c in (effet.get("cibles") or [])]
            portee = str(effet.get("portee") or
                         (os.path.dirname(cibles[0]) if cibles else genre))
            normalises.append({
                "genre": genre, "raison": raison,
                "phrase": str(effet.get("phrase") or
                              self._phrase_effet(genre, raison, cibles)),
                "cibles": cibles, "portee": portee,
                "a_chaque_fois": bool(effet.get("a_chaque_fois"))
                or self._a_chaque_fois(genre),
                "extrait": str(effet.get("extrait") or ""),
            })
        return normalises

    def _a_chaque_fois(self, genre):
        return any(m in genre for m in self._GENRES_A_CHAQUE_FOIS)

    @staticmethod
    def _genre_depuis_raison(raison):
        r = raison.lower()
        for mots, genre in (
                (("signature", "cachet"), "signature"),
                (("article",), "articles"),
                (("suppression",), "suppression"),
                (("modification d'un fichier",), "modification"),
                (("envoi",), "envoi"),
                (("masquée", "masquee"), "masquee"),
                (("registre", "protection", "disque", "arrêt", "arret",
                  "gardien", "installation", "installer"), "pc"),
                (("page web",), "page_valider"),
                (("action sur le pc",), "pc")):
            if any(m in r for m in mots):
                return genre
        return "sensible"

    @staticmethod
    def _phrase_effet(genre, raison, cibles):
        """Une phrase simple pour la carte (le code va dans « Détails »)."""
        cibles_txt = ", ".join(cibles[:5])
        if len(cibles) > 5:
            cibles_txt += f" et {len(cibles) - 5} autre(s)"
        phrases = {
            "suppression": "Supprimer " + (cibles_txt or "des éléments") + " ?",
            "modification": "Modifier " + (cibles_txt or "un de tes fichiers") + " ?",
            "envoi": "Envoyer " + (cibles_txt or "un message") + " ?",
            "payer": "Payer" + (f" : {cibles_txt}" if cibles_txt else "") + " ?",
            "paiement": "Payer" + (f" : {cibles_txt}" if cibles_txt else "") + " ?",
            "signature": "Signer le document ?",
            "articles": "Changer un article du contrat ?",
            "page_valider": "Valider sur la page" +
                            (f" : {cibles_txt}" if cibles_txt else "") + " ?",
            "valider": "Valider" + (f" : {cibles_txt}" if cibles_txt else "") + " ?",
            "pc": "Changer le PC (" + raison + ") ?",
            "masquee": "Lancer une commande masquée ?",
        }
        return phrases.get(genre, raison[:1].upper() + raison[1:] + " ?")

    _RE_CREATION = re.compile(
        r"""(?:open|Path|mkdir|makedirs|touch|write_text|write_bytes)\s*\(\s*['"]([^'"]+)['"]"""
        r"""|(?:mkdir|touch|New-Item|ni)\s+(?:-p\s+|-ItemType\s+\w+\s+)?['"]?([^\s'";]+)""")

    def _noter_creations(self, code, langage, effets):
        """Suivi des fichiers créés par SAM dans ce travail : cibles des
        effets « creation » de l'analyseur, sinon chemins évidents
        (open en x/w sur un chemin nouveau, mkdir). Passé en contexte à
        analyser_bloc : retravailler ces fichiers ne demande rien.

        Ici ce ne sont que des promesses : _confirmer_creations tranche
        après l'exécution. Un fichier absent que le bloc voulait supprimer
        serait sinon « créé par SAM », et supprimé sans carte plus tard."""
        self.creations_attendues = set(self._creations_bloc)
        contexte = {"cwd": self.cwd_noyau, "variables": self.variables_noyau}
        connues, inconnues = bridge_autorisations.variables_connues(
            code, langage, contexte)
        for nom in inconnues:
            self.variables_noyau.pop(nom, None)
        self.variables_noyau.update(connues)
        if bridge_autorisations._RE_CHANGE_DOSSIER.search(code):
            self.cwd_noyau = ""
        for effet in effets:
            if effet["genre"] in ("creation", "création"):
                for cible in effet["cibles"]:
                    if not os.path.lexists(str(cible)):
                        self.creations_attendues.add(os.path.normpath(str(cible)))
        for m in self._RE_CREATION.finditer(code):
            chemin = m.group(1) or m.group(2) or ""
            if not chemin or chemin.startswith(("http", "-", "$")):
                continue
            # open(..., "w") sur un fichier qui n'existe pas encore =
            # création ; sur un existant, l'analyseur décide (modification).
            absolu = os.path.join(self.cwd_noyau, chemin) if self.cwd_noyau else chemin
            if os.path.isabs(absolu) and not os.path.lexists(absolu):
                self.creations_attendues.add(os.path.normpath(absolu))

    @staticmethod
    def _identite_fichier(chemin):
        """Ce fichier-là, pas un autre au même endroit ; None s'il manque."""
        try:
            infos = os.lstat(os.path.expanduser(chemin))
        except (OSError, ValueError):
            return None
        return (infos.st_dev, infos.st_ino,
                infos.st_ctime_ns if os.name == "nt" else 0)

    def _confirmer_creations(self):
        """Juste après l'exécution : est à SAM ce qui n'existait pas avant et
        existe maintenant. Un fichier qu'il vient de remplacer reste à lui."""
        chemins = self.creations_attendues | set(self.fichiers_crees)
        self.creations_attendues = set()
        self.fichiers_crees = {
            c: identite for c in chemins
            if (identite := self._identite_fichier(c)) is not None}

    def _oublier_fichiers_changes(self):
        """Avant un bloc : supprimé ou remplacé entre-temps, le fichier est à
        l'utilisateur ; un dossier où il a ajouté les siens aussi."""
        self.fichiers_crees = {
            c: identite for c, identite in self.fichiers_crees.items()
            if self._identite_fichier(c) == identite}
        a_lui = {os.path.normcase(os.path.normpath(os.path.expanduser(c)))
                 for c in self.fichiers_crees}
        for chemin in list(self.fichiers_crees):
            dossier = os.path.expanduser(chemin)
            if os.path.isdir(dossier) and not self._contenu_connu(dossier, a_lui):
                del self.fichiers_crees[chemin]

    @staticmethod
    def _contenu_connu(dossier, connus, plafond=500):
        for racine, dossiers, fichiers in os.walk(dossier):
            for nom in dossiers + fichiers:
                plafond -= 1
                if plafond < 0 or os.path.normcase(os.path.normpath(
                        os.path.join(racine, nom))) not in connus:
                    return False
        return True

    def _preuves_accord(self, effets, code):
        """Preuves consommées par les services, écrites après l'accord
        (et réécrites quand l'accord porté vaut pour ce travail)."""
        for effet in effets:
            genre, raison = effet["genre"], effet["raison"]
            if genre == "signature" or raison == RAISON_SIGNATURE:
                noter_accord_signature()
            elif genre == "articles" or raison == RAISON_ARTICLES:
                noter_accord_signature("accord-articles")
            elif "suppression" in genre or raison == RAISON_SUPPRESSION_LISTE:
                noter_accord_suppression()
            elif genre == "modification" or raison == RAISON_MODIFICATION_FICHIER:
                proposition, hash_office = proposition_office(code)
                if proposition:
                    noter_accord_modification(proposition, hash_office)
            elif genre in ("page_valider", "valider", "payer", "paiement", "page"):
                if effet["cibles"]:
                    noter_accord_page_valider(effet["cibles"][0], self.dossier_app)

    # ── substitution d'exécution (refus / report / progrès) ──
    def _installer_enveloppe_computer(self):
        """Enveloppe interpreter.computer.run (open-interpreter 0.4.3).

        Quand la garde a refusé un bloc, AUCUNE exécution ne passe
        jusqu'au bloc suivant. On ne compare pas le texte : respond.py
        réécrit parfois le code entre la garde et l'exécution (« import
        computer »…), un bloc refusé partirait alors quand même.
        Les appels internes (stream=False) gardent leur liste : rendre un
        générateur ici les empêcherait de s'exécuter.
        """
        computer = getattr(self.interpreter, "computer", None)
        run = getattr(computer, "run", None)
        if computer is None or not callable(run):
            return False
        if getattr(run, "_marexgen_enveloppe", False):
            return True
        pont = self

        def avec_notes(flux):
            retenu, notes = None, ""
            try:
                for morceau in flux:
                    if retenu is not None:
                        yield retenu
                        retenu = None
                    if isinstance(morceau, dict) and morceau.get("type") == "console" \
                            and morceau.get("format") == "output" and morceau.get("content"):
                        retenu = morceau        # les notes vont à la fin
                    else:
                        yield morceau
            finally:
                pont._confirmer_creations()
            notes = pont._prendre_notes()
            if retenu is not None:
                yield dict(retenu, content=str(retenu["content"]) + notes) if notes else retenu
            elif notes:
                yield {"type": "console", "format": "output", "content": notes}

        def run_enveloppe(*args, **kwargs):
            flux = bool(kwargs.get("stream") or (len(args) > 2 and args[2]))
            # Lot 19-51 : groupe d'agents attendu sur place (mode
            # Chat, Vérificateur) — l'attente se fait ici, pas dans
            # la garde, en regardant l'annulation ; les notes
            # (message écrit pendant l'attente) ferment la sortie.
            attente = pont._agents_attendre_sortie() \
                if hasattr(pont, "_agents_attendre_sortie") else None
            if attente is not None:
                pont.blocage_execution = None
                sortie = [{"type": "console", "format": "output",
                           "content": attente}]
                return iter(sortie) if flux else sortie
            blocage = pont.blocage_execution
            if blocage is not None:
                sortie = [{"type": "console", "format": "output", "content": blocage}]
                return iter(sortie) if flux else sortie
            pont._attendre_python()
            resultat = run(*args, **kwargs)
            return avec_notes(resultat) if flux else resultat

        run_enveloppe._marexgen_enveloppe = True
        try:
            computer.run = run_enveloppe
        except Exception:
            return False
        return True

    def _prendre_notes(self):
        """Notes à joindre à la prochaine sortie d'exécution."""
        notes = []
        for message in self.messages_pendant_travail:
            if not message["injecte"]:
                message["injecte"] = True
                notes.append(
                    "\n[Message de l'utilisateur pendant le travail : "
                    + message["texte"]
                    + " — tiens-en compte à l'étape suivante, sans "
                      "recommencer ce qui est déjà fait.]")
        notes.extend(self.notes_en_attente)
        self.notes_en_attente = []
        return "".join(notes)

    def _substituer(self, code, sortie_console):
        """Le bloc ne sera pas exécuté : SAM lit cette sortie à la place et
        le travail continue. Si le blocage ne peut pas être posé, le tour
        s'arrête : jamais une exécution après un refus."""
        self.blocage_execution = sortie_console
        if self._installer_enveloppe_computer():
            return
        if getattr(self.interpreter, "computer", None) is not None:
            raise agent_chat.Annule()
        if self.interpreter is not None:    # aucun moteur d'exécution
            self.interpreter.messages.append(
                {"role": "computer", "type": "console",
                 "format": "output", "content": sortie_console})

    # ── absence de progrès ──
    _RE_ECHEC_SORTIE = re.compile(
        r"Traceback|Error|Exception|échec|echec|refusé|refuse|"
        r"command not found|No such file", re.IGNORECASE)

    def _suivi_sortie(self, texte):
        """Sortie console d'une étape (hook bridge_patches) : hash pour
        l'absence de progrès. 10 étapes sans résultat nouveau -> note
        « change de méthode / dis ce qui est déjà fait », une fois."""
        if self._code_en_cours_hash is None:
            return
        sortie_hash = self._hash_texte(texte.strip())
        deja_vu = any(e["sortie_hash"] == sortie_hash
                      for e in self.executions_suivi)
        self.executions_suivi.append({
            "code_hash": self._code_en_cours_hash,
            "sortie_hash": sortie_hash,
            "echec": bool(self._RE_ECHEC_SORTIE.search(texte or "")),
        })
        self._code_en_cours_hash = None
        self._sans_progres = self._sans_progres + 1 if deja_vu else 0
        if self._sans_progres >= 10:
            self._sans_progres = 0
            self.notes_en_attente.append(
                "\n[Pont : 10 étapes sans résultat nouveau. Change de "
                "méthode ; si tu es vraiment bloqué, dis-le en une phrase "
                "et donne ce qui est déjà fait.]")

    def _meme_code_rate(self, code_hash):
        """3e fois le même bloc, ratées les 2 fois d'avant : on ne le relance
        pas, SAM change de méthode."""
        precedents = [e for e in self.executions_suivi
                      if e["code_hash"] == code_hash]
        if len(precedents) < 2:
            return False
        # Ratée seulement : relire un état qui ne bouge pas encore
        # (téléchargement, page) est une attente normale.
        return all(e["echec"] for e in precedents[-2:])

    def garde_ecriture(self, code, langage):
        """Porte appelée à chaque fermeture de bloc de code (RenduBrut),
        AVANT l'exécution. Lot 19-5 :

        - effets §3 (supprimer, modifier un fichier de l'utilisateur,
          envoyer/payer/signer, changer le PC, masqué) : carte en Auto,
          Godmode, Plan et Build ; accord porté par le travail
          (genre, portée) sauf suppression/envoi/signature/articles/
          page_valider/valider/payer, redemandés à chaque fois ;
        - écriture hors §3 : carte seulement en Plan/Build ou mode Chat
          (Godmode vaut Auto) ;
        - refus, « Plus tard » ou sans réponse : le travail CONTINUE,
          l'exécution du bloc exact est substituée par une sortie
          console, le même effet refusé ne rouvre pas de carte ;
        - refus définitifs (protégé, interdit, synthèse, résumé) :
          Annule, inchangés, Godmode compris.
        """
        self._code_vu_ce_tour = True
        # Lot 11h : fichiers protégés, Godmode compris.
        if code_touche_fichier_protege(code):
            if self.sortie is not None:
                self.sortie.ligne_propre("  ⛔ Accès refusé : fichier protégé.")
            raise agent_chat.Annule()
        # Lot 14k-bis : refus définitif, sans volet d'accord, Godmode compris.
        if code_vers_contenu_interdit(code):
            if self.sortie is not None:
                self.sortie.ligne_propre("  ⛔ Refusé : contenu interdit.")
            raise agent_chat.Annule()
        # Lot 11d : synthèse = aucun code.
        if self.synthese_en_cours:
            raise agent_chat.Annule()
        if self.tour_resume:
            # Résumé du matin (lot 9) : souvent sans personne devant l'écran —
            # aucun code n'est exécuté, jamais de volet d'accord en attente.
            if self.sortie is not None:
                self.sortie.ligne_propre("  ⛔ Résumé du matin : code non exécuté (lecture seule).")
            raise agent_chat.Annule()
        self.blocage_execution = None       # nouveau bloc, nouvelle décision
        self._installer_enveloppe_computer()
        # Lot 19-51 : appel agents_lancer seul dans son bloc, après
        # les refus de sécurité ci-dessus et avant les effets —
        # jamais exécuté, aucune carte (lecture seule), tous modes.
        if self._agents_garde(code, langage):
            return
        code_hash = self._hash_texte(code)
        self._code_en_cours_hash = code_hash
        # Lot 19-59 : globe barré, les outils de recherche ne partent pas.
        if not self.parametres.get("web_defaut", True) \
                and bridge_autorisations.cherche_en_ligne(
                    code, langage, os.path.join(RACINE, "src")):
            self._substituer(code, (
                "Non exécuté : l'utilisateur a coupé la recherche sur "
                "internet (globe barré). Dis-le en une phrase, indique le "
                "bouton globe sous la zone de saisie, et n'essaie aucun "
                "autre chemin."))
            self._compter_execution()
            return
        effets = self._effets_bloc(code, langage)
        effets_carte = [e for e in effets
                        if e["genre"] not in self._GENRES_SANS_CARTE]
        # Reprise d'étape reportée : pré-accordé une fois, code exact.
        if code_hash in self.preaccords:
            effets_pre = self.preaccords.pop(code_hash)
            self._preuves_accord(effets_pre, code)
            self._noter_creations(code, langage, effets)
            self._compter_execution()
            return
        # Lot 18-3 A : carte « Modifier ce fichier ? » déjà acceptée.
        proposition, _hash_office = proposition_office(code)
        if proposition and accord_modification_present(proposition) \
                and all(e["genre"] in ("modification", "creation", "création")
                        for e in effets_carte):
            self._noter_creations(code, langage, effets)
            self._compter_execution()
            return
        # Même code raté/identique 3 fois : substitution, autre méthode.
        if self._meme_code_rate(code_hash):
            self._substituer(code, (
                "Non exécuté par le pont : même étape déjà ratée deux "
                "fois. Change de méthode ; si tu es bloqué, "
                "dis-le en une phrase et donne ce qui est déjà fait."))
            self._compter_execution()
            return
        # Effet déjà refusé dans ce travail : pas de deuxième carte, pas
        # d'autre chemin — substitution directe.
        if code_hash in self.codes_refuses or any(
                (e["genre"], e["portee"]) in self.refus_travail
                for e in effets_carte):
            self._substituer(code, (
                "Refusé par l'utilisateur : cette action n'a pas été "
                "faite. Ne la réessaie pas par un autre chemin ; continue "
                "le reste du travail autrement."))
            self._compter_execution()
            return
        permission = self.parametres.get("permission") or "auto"
        # Lot 14h : mode figé au début du tour.
        mode = (getattr(self, "mode_tour", None)
                or self.parametres.get("mode_agent") or "agent")
        a_demander = [e for e in effets_carte
                      if e["a_chaque_fois"]
                      or (e["genre"], e["portee"]) not in self.accords_travail]
        if effets_carte and not a_demander:
            # Accord déjà donné pour ce travail, même action/même portée.
            self._preuves_accord(effets_carte, code)
            self._noter_creations(code, langage, effets)
            self._compter_execution()
            return
        if not effets_carte:
            ecriture = semble_ecriture(code, langage)
            if self.godmode_actif or permission == "auto":
                besoin = mode == "chat" and not self.godmode_actif \
                    and bool(code.strip())
            elif mode == "chat":
                besoin = bool(code.strip())
            else:
                besoin = ecriture and not self.autorisation_session
            if besoin and mode == "chat" and self._lecture_web_libre(code, langage):
                besoin = False
            if not besoin:
                # Gestes de souris : limite propre (3 min), pas le plafond.
                if geste_souris(code):
                    self.souris_ts = self.horloge()
                    self.souris_tour = True
                elif not (getattr(self, "souris_tour", False)
                          and commande_pc(code)):
                    self._compter_execution()
                self._noter_creations(code, langage, effets)
                return
        # ── carte d'accord (regroupée : phrase + effets, code en détails)
        sensible = bool(effets_carte)
        if a_demander:
            phrase = " ".join(e["phrase"] for e in a_demander)
        else:
            phrase = masquer(phrase_souris(code)) or (
                "Exécuter ce code ?" if mode == "chat"
                else "Écrire sur ce PC ?")
        apercu = code if len(code) <= self.CODE_DEMANDE_MAX else (
            code[:self.CODE_DEMANDE_MAX] + "\n…(tronqué)")
        demande = {"name": "autorisation_demandee", "code": apercu,
                   "langage": langage, "permission": permission, "mode": mode,
                   "phrase": masquer(phrase), "effets": a_demander}
        if sensible:
            demande["sensible"] = a_demander[0]["raison"]
            demande["extrait"] = masquer(
                a_demander[0].get("extrait")
                or ", ".join(a_demander[0]["cibles"])
                or a_demander[0]["portee"] or code.strip())[:200]
        resume = masquer(phrase)
        if len(resume) <= 180:
            demande["resume"] = resume
        evenement = threading.Event()
        self.etat_pont.pop("autorisation_valeur", None)
        self.etat_pont["autorisation_sensible"] = sensible
        # État complet AVANT l'événement et l'envoi : une réponse immédiate
        # ne doit ni se perdre ni élever les droits d'une action sensible.
        self.etat_pont["autorisation_event"] = evenement
        self.emettre(demande)
        defaut_refus = {"autoriser": False, "session": False, "elever": False}
        delai_depasse = False
        if not evenement.wait(timeout=self.DELAI_AUTORISATION):
            delai_depasse = True
            self.etat_pont.pop("autorisation_event", None)
            self.etat_pont.pop("autorisation_valeur", None)
            self.etat_pont.pop("autorisation_sensible", None)
            self.emettre({"name": "attente_expiree", "genre": "autorisation"})
            valeur = dict(defaut_refus, reporter=True)
        else:
            valeur = self.etat_pont.pop(
                "autorisation_valeur",
                dict(defaut_refus) if sensible
                else {"autoriser": True, "session": False, "elever": False})
            self.etat_pont.pop("autorisation_event", None)
            self.etat_pont.pop("autorisation_sensible", None)
        if valeur.get("autoriser", not sensible):
            if valeur.get("elever") and not sensible:
                self.elever_permissions()
            if valeur.get("session") and not sensible:
                self.autorisation_session = True
            for effet in effets_carte:
                if not effet["a_chaque_fois"]:
                    self.accords_travail.add((effet["genre"], effet["portee"]))
            self._preuves_accord(effets_carte, code)
            self._noter_creations(code, langage, effets)
            self._compter_execution()
            return
        if valeur.get("stop") and self.etat is not None:
            # Stop pendant le volet : arrêt net, tour terminé (inchangé).
            self.etat.annule.clear()
            self.emettre({"name": "refus", "message":
                          "Action refusée : ce code n'a pas été exécuté."})
            raise agent_chat.Annule()
        # Lot 19-5 : refus / Plus tard / sans réponse — le travail
        # continue, ce bloc exact est substitué, jamais réessayé tel quel.
        if valeur.get("reporter"):
            self._compteur_etape += 1
            identifiant = f"etape-{self._compteur_etape}"
            self.etapes_reportees[identifiant] = {
                "code": code, "langage": langage, "phrase": phrase,
                "effets": a_demander}
            self.codes_refuses.add(code_hash)
            self._substituer(code, (
                "Étape mise de côté par l'utilisateur : elle n'a pas été "
                "faite et lui sera représentée à la fin. Continue le reste "
                "du travail sans elle."))
            if not delai_depasse:
                self.emettre({"name": "refus", "message":
                              "Étape mise de côté : elle te sera "
                              "représentée à la fin."})
        else:
            for effet in effets_carte:
                self.refus_travail.add((effet["genre"], effet["portee"]))
            self.codes_refuses.add(code_hash)
            self._substituer(code, (
                "Refusé par l'utilisateur : cette action n'a pas été "
                "faite. Ne la réessaie pas par un autre chemin ; continue "
                "le reste du travail autrement."))
            self.emettre({"name": "refus", "message": (
                "Pas de réponse : ce code n'a pas été exécuté."
                if delai_depasse else
                "Action refusée : ce code n'a pas été exécuté.")})
        self._compter_execution()


    def elever_permissions(self):
        """Élévation du volet : mode → agent, et permission → ecriture SEULEMENT
        si elle était sur lecture (lot 14h : en Auto, passer en Agent laisse
        Auto). Persisté en UNE écriture atomique."""
        if self.tour_actif:
            self.mode_tour = "agent"        # vaut aussi pour la suite de CE tour
        try:
            valeurs = self.parametres_store.charger(skills=skills_disponibles())
            valeurs["mode_agent"] = "agent"
            if valeurs.get("permission") == "lecture":
                valeurs["permission"] = "ecriture"
            self.parametres = self.parametres_store.ecrire(valeurs)
        except Exception as e:      # noqa : un disque en échec n'annule pas l'autorisation
            self.parametres["mode_agent"] = "agent"
            if self.parametres.get("permission") == "lecture":
                self.parametres["permission"] = "ecriture"
            self.emettre({"name": "erreur",
                          "message": f"paramètres non enregistrés : {e}"})

    def commande_autorisation_reponse(self, commande):
        # B1 : sans demande en attente, la réponse est rejetée — jamais
        # d'élévation spontanée. Défaut fail-closed : champ absent = refus.
        evenement = self.etat_pont.get("autorisation_event")
        if evenement is None:
            self.repondre(commande, "erreur",
                          message="aucune demande d'autorisation en attente")
            return
        # Élévation appliquée ICI (thread lecteur) avant la réponse : la réponse
        # porte déjà les paramètres élevés et le tour reprend avec la bonne
        # garde — pas de course entre la réponse et le réveil du tour.
        autoriser = bool(commande.get("autoriser", False))
        # Lot 14g : action sensible en cours → ni élévation ni session (le
        # volet ne les propose pas ; bloqué ICI avant de réveiller le tour).
        sensible = bool(self.etat_pont.get("autorisation_sensible"))
        if autoriser and bool(commande.get("elever", False)) and not sensible:
            self.elever_permissions()
        self.etat_pont["autorisation_valeur"] = {
            "autoriser": autoriser,
            "session": bool(commande.get("session", False)) and not sensible,
            "elever": False,  # déjà appliquée ci-dessus
            # Lot 19-5 : bouton « Plus tard » du volet.
            "reporter": bool(commande.get("reporter", False)) and not autoriser,
        }
        evenement.set()
        # L'UI recale permission/mode sur cette vérité (élévation persistée).
        self.repondre(commande, parametres=self.parametres,
                      source="autorisation")

