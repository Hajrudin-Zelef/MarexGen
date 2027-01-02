# Classe mère de Pont : licence, activation, donner une licence.
# Lot 19-48 : déplacé de bridge.py sans changement.

import base64
import hashlib
import json
import os
from datetime import date, datetime, timezone
from bridge_pont_commun import (activation, module_licence, agent_chat,
    ecriture, bridge_fournisseurs, chiffrer_coffre,
    enregistrer_secret_connu, base_donnees, chemin_coffre_explicite)


class PontLicence:
    # ── licence (lot 19-3) ──
    # Tableau section 6 : pas de licence = écran de licence seulement ;
    # annuelle finie = ouvrir/lire/exporter/réglages oui, écrire à SAM,
    # tâches planifiées, micro, actions, créer/modifier non. Le refus
    # est ici (avant tout modèle) et dans Go ; l'écran explique.
    _COMMANDES_TOUJOURS = frozenset((
        "ping", "authenticate", "coffre_statut", "coffre_creer",
        "premier_lancement", "activation_creer",
        "licence_vendeur_etat", "licence_vendeur_deverrouiller",
        "licence_vendeur_creer", "licence_vendeur_registre",
        "licence_vendeur_renouveler",
        "fournisseurs_cles", "recherche_cles", "nws_cle",
        "stop", "autorisation_reponse", "continue", "continuer_travail",
        "reprendre_etape",
        # Lot 19-51 : arrêter les agents est toujours permis ;
        # signaler fenêtre/discussion lue ne fait aucun travail.
        "agents_arreter", "agents_repondre_maintenant",
        "fenetre_etat", "discussion_lue"))
    _COMMANDES_LECTURE = frozenset((
        "list_sessions", "open_session", "resume_lire",
        "memory_list", "memory_count",
        "skills_list", "depenses", "navigateurs", "browse_statut",
        "context_info", "list_models", "settings_get", "taches_lister",
        "corpus_statut", "corpus_chercher", "rappels_lister",
        "classeur_lister", "classeur_lire",
        "agents_etat",      # lot 19-51 : blocs des agents, lecture seule
        "new_session",      # page vide : rien n'est écrit avant un envoi
        "moteurs_statut", "fournisseurs_etat"))
    _COMMANDES_REGLAGES = frozenset((
        "settings_set", "set_model", "session_reglages", "cache_statut", "cache_vider",
        "moteur_tester", "fournisseur_tester",
        "godmode_definir", "godmode_deverrouiller", "godmode_verrouiller",
        "godmode_statut",
        # Lot 19-20 : corriger/effacer ses fiches reste permis licence finie.
        "classeur_corriger", "classeur_fait_supprimer", "classeur_renommer",
        "classeur_supprimer", "classeur_privee", "classeur_restaurer",
        "classeur_annuler_note"))

    @classmethod
    def _categorie_commande(cls, nom):
        if nom in cls._COMMANDES_TOUJOURS:
            return "toujours"
        if nom in cls._COMMANDES_LECTURE:
            return "lecture"
        if nom in cls._COMMANDES_REGLAGES:
            return "reglages"
        return "travail"    # send, compact, traduire, créer/modifier,
                            # tâches planifiées, inconnu : fermé par défaut

    def _licence_cfg(self, cle, defaut=None):
        if isinstance(self.licence_config, dict):
            return self.licence_config.get(cle, defaut)
        return defaut

    def _licence_maintenant(self):
        maintenant = self._licence_cfg("maintenant")
        if callable(maintenant):
            return maintenant()
        return maintenant or datetime.now(timezone.utc).astimezone()

    def _licence_publique(self):
        publique = self._licence_cfg("cle_publique")
        if publique is not None:
            return publique
        return module_licence.lire_cle_publique(
            self._licence_cfg("chemin_cle_publique"))

    def _licence_numero(self):
        numero = self._licence_cfg("numero_pc")
        if numero:
            return numero
        return module_licence.numero_pc()

    def verdict_licence(self):
        """Verdict relu à chaque fois (licence.json vérifiée à chaque
        lecture). Sans configuration (tests anciens) : valable."""
        if self.licence_config is None:
            return {"etat": "valable", "message": "", "type": "vie",
                    "creation": "", "fin": "", "numero": "",
                    "identifiant": ""}
        try:
            numero = self._licence_numero()
        except module_licence.ErreurLicence as e:
            return {"etat": "numero_introuvable", "message": str(e),
                    "type": "", "creation": "", "fin": "", "numero": "",
                    "identifiant": ""}
        recente = self._licence_cfg("date_recente")
        if recente is None:
            recente = module_licence.lire_date_recente(
                self._licence_cfg("chemin_date"))
        return module_licence.verdict_fichier(
            self._licence_publique(), numero,
            chemin=self._licence_cfg("chemin"),
            aujourd_hui=self._licence_maintenant(),
            date_recente_vue=recente)

    def refus_licence(self, categorie):
        """Message de refus pour cette catégorie, ou "" si permis.
        Une tâche déjà en cours n'est jamais interrompue par la fin
        d'une licence : le refus se joue à la demande, pas pendant."""
        if categorie == "toujours" or self.licence_config is None:
            return ""
        verdict = self.verdict_licence()
        etat = verdict.get("etat")
        if etat == "valable":
            return ""
        if etat == "finie" and categorie in ("lecture", "reglages"):
            return ""
        return verdict.get("message") or module_licence.MESSAGE_INVALIDE

    def _dire_planifiee_refusee_une_fois(self, verdict):
        """Tâche planifiée refusée : le dire une fois, sans répéter
        chaque jour (marque par date de fin, dans les données)."""
        marque = os.path.join(self.dossier_app, "licence-planifiee.json")
        cle = verdict.get("fin") or verdict.get("etat") or ""
        try:
            with open(marque, encoding="utf-8") as f:
                if json.load(f).get("dite") == cle:
                    return
        except Exception:
            pass
        try:
            os.makedirs(self.dossier_app, exist_ok=True)
            with open(marque, "w", encoding="utf-8") as f:
                json.dump({"dite": cle}, f)
        except OSError:
            pass
        self.emettre({"name": "erreur",
                      "message": "Le résumé du matin n'a pas eu lieu : "
                                 + (verdict.get("message") or
                                    "licence finie.")})

    # ── activation d'un autre PC (lot 19-1) ──
    # Commandes réservées à l'appli : SAM ne peut ni créer ni lire une
    # activation (motifs protégés bridge_securite, verdict
    # bridge_autorisations, CLI de activation.py toujours refusée).
    # Limite : la personne qui reçoit une clé peut l'utiliser ; c'est la
    # limite de dépense sur cette clé séparée qui protège.
    def commande_activation_creer(self, commande):
        """activation_creer {nom, fournisseur, cle, moteur_recherche,
        cle_recherche} → ok {code, contenu} : code de 12 caractères
        affiché une seule fois, contenu = base64 du fichier chiffré
        (Activation-<nom>.marexgen, écrit par Go). La clé est collée par
        celui qui prépare, jamais prise dans son coffre/ses réglages."""
        # Lot 19-3 : numéro du PC + type → la licence voyage dans le
        # fichier (un fichier et un code). Il faut la clé vendeur
        # déverrouillée ; sans ces champs, ancien fichier, l'écran
        # demandera la licence à part.
        licence_texte = ""
        numero = str(commande.get("numero_pc") or "").strip()
        type_licence = str(commande.get("type_licence") or "").strip()
        if numero or type_licence:
            try:
                licence_texte = self._vendeur_creer_licence(
                    commande.get("nom"), numero, type_licence)
            except module_licence.ErreurLicence as e:
                self.repondre(commande, "erreur", message=str(e))
                return
        try:
            code, contenu = activation.creer_activation(
                commande.get("nom"), commande.get("fournisseur"),
                commande.get("cle"), commande.get("moteur_recherche"),
                commande.get("cle_recherche"),
                licence_texte=licence_texte)
        except activation.ErreurActivation as e:
            self.repondre(commande, "erreur", message=str(e))
            return
        except Exception:   # noqa : jamais de détail (secret possible)
            self.repondre(commande, "erreur",
                          message="L'activation n'a pas pu être créée. Réessaie.")
            return
        self.repondre_sans_masquage(
            commande, code=code,
            contenu=base64.b64encode(contenu).decode("ascii"))

    def commande_premier_lancement(self, commande):
        """premier_lancement {password, mode:"activation", contenu, code}
        ou {password, mode:"cle", fournisseur, cle} → ok {fournisseur,
        hote, cle_appli, moteur_recherche, cle_recherche}. Crée le coffre
        (jamais d'écrasement), app_password = password ; clé au coffre
        pour deepseek/openrouter/opencode, sinon cle_appli rendue à Go
        pour le stockage DPAPI. Le fournisseur choisi devient le seul
        actif et prioritaire. Activation abîmée, code faux ou date de
        plus de 7 jours : erreur claire, rien d'enregistré."""
        mot_de_passe = commande.get("password")
        if not isinstance(mot_de_passe, str) or not mot_de_passe:
            self.repondre(commande, "erreur",
                          message="Choisis un mot de passe.")
            return
        # PC lent : l'appli renvoie la même demande si la réponse tarde. Une
        # demande identique déjà réussie rend la même réponse, jamais « un
        # coffre existe déjà ». Empreinte en mémoire, dans ce processus.
        empreinte = hashlib.sha256(json.dumps(
            {k: v for k, v in commande.items() if k != "id"},
            sort_keys=True, default=str).encode()).hexdigest()
        if self._premier_lancement and self._premier_lancement[0] == empreinte:
            self.repondre_sans_masquage(commande, **self._premier_lancement[1])
            return
        chemin = (chemin_coffre_explicite()
                  or (os.path.join(base_donnees(), "coffre.enc")
                      if base_donnees() else agent_chat.COFFRE))
        if os.path.exists(chemin):
            self.repondre(commande, "erreur",
                          message="un coffre existe déjà (supprime-le pour recommencer)")
            return
        mode = commande.get("mode")
        try:
            if mode == "activation":
                brut = commande.get("contenu")
                try:
                    contenu = base64.b64decode(
                        "".join(brut.split()) if isinstance(brut, str) else "",
                        validate=True)
                except Exception:
                    raise activation.ErreurActivation(
                        "Ce fichier d'activation est illisible. "
                        "Demande le fichier d'origine, puis réessaie.") from None
                donnees = activation.lire_activation(
                    contenu, commande.get("code"))
                licence_texte = str(commande.get("licence") or "").strip() \
                    or donnees.get("licence") or ""
                fournisseur = donnees["fournisseur"]
                cle = donnees["cle"]
                moteur = donnees["moteur_recherche"]
                cle_recherche = donnees["cle_recherche"]
            elif mode == "cle":
                licence_texte = str(commande.get("licence") or "").strip()
                fournisseur, cle, moteur, cle_recherche = \
                    activation.valider_choix(commande.get("fournisseur"),
                                             commande.get("cle"))
            else:
                raise activation.ErreurActivation(
                    "Choisis le fichier d'activation, ou « J'ai ma propre clé ».")
        except activation.ErreurActivation as e:
            self.repondre(commande, "erreur", message=str(e))
            return
        # Lot 19-3 : licence fournie (fichier ou collée) vérifiée
        # AVANT de créer le coffre : refusée, rien n'est enregistré.
        # Absente (ancien fichier) : le coffre se crée et l'écran de
        # licence demande la licence à part, rien n'est effacé.
        if licence_texte and self.licence_config is not None:
            try:
                numero = self._licence_numero()
            except module_licence.ErreurLicence as e:
                self.repondre(commande, "erreur", message=str(e))
                return
            verdict = module_licence.analyser_licence(
                licence_texte, self._licence_publique(), numero,
                self._licence_maintenant())
            if verdict["etat"] != "valable":
                self.repondre(commande, "erreur",
                              message=verdict["message"])
                return
        if len(cle) >= 8:
            enregistrer_secret_connu(cle)
        if len(cle_recherche) >= 8:
            enregistrer_secret_connu(cle_recherche)
        # Paramètres d'abord : si leur écriture échoue, aucun coffre n'est
        # créé et le premier lancement peut recommencer. Choisi seul
        # actif + prioritaire (1er modèle), autres éteints ; moteur de
        # recherche donné seul actif de même.
        config = bridge_fournisseurs.valider_fournisseurs(
            self.parametres.get("fournisseurs"))
        for fid in bridge_fournisseurs.FOURNISSEURS:
            config[fid]["actif"] = fid == fournisseur
        modeles = [m for m in config[fournisseur]["modeles"] if m]
        valeurs = dict(self.parametres)
        valeurs["fournisseurs"] = config
        valeurs["modele_prioritaire"] = modeles[0] if modeles else ""
        # Lot 19-5 : nouvelle installation en Auto comme tout le monde ;
        # SAM demande seulement pour ce qui supprime, modifie un fichier
        # de l'utilisateur, envoie ou paie.
        valeurs["permission"] = "auto"
        if moteur:
            valeurs["moteurs"] = [
                {**m, "actif": m.get("nom") == moteur}
                for m in self._moteurs_parametres()]
        try:
            self.parametres = self.parametres_store.ecrire(valeurs)
        except Exception:   # noqa : aucun détail, rien d'autre d'écrit
            self.repondre(commande, "erreur",
                          message="Les réglages n'ont pas pu être enregistrés. Réessaie.")
            return
        # Coffre : clé dedans pour les fournisseurs du coffre (champs
        # existants + api_key de compatibilité), sinon coffre sans clé
        # fournisseur — elle vit côté appli (DPAPI via Go).
        secrets = {"app_password": mot_de_passe}
        champs = {"deepseek": "deepseek_api_key",
                  "openrouter": "openrouter_api_key",
                  "opencode": "opencode_go_api_key"}
        if fournisseur in champs:
            secrets[champs[fournisseur]] = cle
        secrets["api_key"] = (secrets.get("openrouter_api_key")
                              or secrets.get("deepseek_api_key") or "")
        try:
            contenu = chiffrer_coffre(secrets, mot_de_passe)
            if os.path.exists(chemin):   # apparu entre-temps : jamais écraser
                self.repondre(commande, "erreur",
                              message="un coffre existe déjà (supprime-le pour recommencer)")
                return
            ecriture.ecrire_atomique(os.path.abspath(chemin), contenu)
        except Exception:   # noqa : pas de demi-coffre, pas de détail
            self.repondre(commande, "erreur",
                          message="Le coffre n'a pas pu être créé. Réessaie.")
            return
        hote = bridge_fournisseurs.hote_de(config[fournisseur]["url"])
        cle_appli = "" if fournisseur in bridge_fournisseurs.CLES_COFFRE else cle
        if cle_appli:
            # En RAM tout de suite : authenticate enchaîne dans ce
            # processus, avant même que Go renvoie la clé DPAPI.
            self.cles_fournisseurs_appli[fournisseur] = \
                bridge_fournisseurs.CleLiee(cle_appli, hote)
        if moteur and cle_recherche:
            self.cles_moteurs[moteur] = cle_recherche
            self._nws_env_perime = True
        licence_presente = False
        if licence_texte and self.licence_config is not None:
            try:
                # PC réinstallé : une licence plus longue déjà là est gardée.
                module_licence.verifier_remplacement(
                    self.verdict_licence(), verdict)
                module_licence.ecrire_licence(
                    licence_texte, self._licence_cfg("chemin"))
            except (OSError, module_licence.ErreurLicence):
                pass                        # verdict relu juste après
        if self.licence_config is not None:
            licence_presente = self.verdict_licence()["etat"] == "valable"
        champs_rendus = {"fournisseur": fournisseur, "hote": hote,
                         "cle_appli": cle_appli, "moteur_recherche": moteur,
                         "cle_recherche": cle_recherche,
                         "licence_presente": licence_presente}
        self._premier_lancement = (empreinte, champs_rendus)
        self.repondre_sans_masquage(commande, **champs_rendus)


    # ── « Donner une licence » (lot 19-3, côté vendeur) ──
    # Page visible seulement si cle-licence.enc existe ; elle s'ouvre
    # même sans licence sur ce PC (le vendeur crée la sienne ici).
    # Mot de passe de la clé demandé une fois par session, gardé en
    # mémoire seulement. La clé secrète ne ressort jamais : ni
    # réponse, ni journal, ni erreur (secrets connus = masquage).
    def _vendeur_chemin(self):
        return self._licence_cfg("chemin_vendeur") or \
            module_licence.chemin_cle_vendeur()

    def _registre_chemin(self):
        return self._licence_cfg("chemin_registre") or \
            module_licence.chemin_registre()

    def commande_licence_vendeur(self, commande):
        nom = commande.get("name")
        visible = os.path.isfile(self._vendeur_chemin())
        if nom == "licence_vendeur_etat":
            self.repondre(commande, visible=visible,
                          deverrouille=self._vendeur is not None)
            return
        if not visible:
            self.repondre(commande, "erreur",
                          message="La clé de licence est introuvable sur ce PC.")
            return
        if not self.authentifie:
            self.repondre(commande, "erreur", message="non authentifié")
            return
        try:
            if nom == "licence_vendeur_deverrouiller":
                mot_de_passe = str(commande.get("password") or "")
                graine = module_licence.dechiffrer_cle_vendeur(
                    mot_de_passe, self._vendeur_chemin())
                module_licence.verifier_cle_vendeur(
                    graine, self._licence_publique())
                registre = module_licence.lire_registre(
                    mot_de_passe, self._registre_chemin())
                self._vendeur = {"graine": graine,
                                 "mot_de_passe": mot_de_passe,
                                 "registre": registre}
                self.repondre(commande, visible=True, deverrouille=True,
                              registre=registre)
            elif nom == "licence_vendeur_creer":
                texte = self._vendeur_creer_licence(
                    commande.get("nom"), commande.get("numero_pc"),
                    commande.get("type_licence"))
                self.repondre(commande, licence=texte,
                              registre=self._vendeur["registre"])
            elif nom == "licence_vendeur_registre":
                self._vendeur_exiger()
                self.repondre(commande,
                              registre=self._vendeur["registre"])
            elif nom == "licence_vendeur_renouveler":
                texte = self._vendeur_renouveler(commande.get("id"))
                self.repondre(commande, licence=texte,
                              registre=self._vendeur["registre"])
        except module_licence.ErreurLicence as e:
            self.repondre(commande, "erreur", message=str(e))
        except Exception:   # noqa : jamais de détail (secret possible)
            self.repondre(commande, "erreur",
                          message="La licence n'a pas pu être créée. Réessaie.")

    def _vendeur_exiger(self):
        if self._vendeur is None:
            raise module_licence.ErreurLicence(
                "Ouvre d'abord la page « Donner une licence » "
                "et écris le mot de passe de ta clé.")
        return self._vendeur

    def _vendeur_creer_licence(self, nom_personne, numero, type_licence,
                               debut=None):
        vendeur = self._vendeur_exiger()
        nom_personne = str(nom_personne or "").strip()
        if not nom_personne:
            raise module_licence.ErreurLicence(
                "Écris le nom de la personne.")
        numero = module_licence.valider_numero_pc(numero)
        type_licence = str(type_licence or "").strip()
        maintenant = self._licence_maintenant()
        creation = maintenant.date() if isinstance(maintenant, datetime) \
            else maintenant
        texte = module_licence.creer_licence(
            vendeur["graine"], numero, type_licence,
            debut=debut, creation=creation)
        entree = module_licence.entree_registre(
            nom_personne, numero, type_licence, texte,
            self._licence_publique(), creation)
        vendeur["registre"] = [*vendeur["registre"], entree]
        module_licence.ecrire_registre(
            vendeur["registre"], vendeur["mot_de_passe"],
            self._registre_chemin())
        return texte

    def _vendeur_renouveler(self, identifiant):
        vendeur = self._vendeur_exiger()
        entree = next((e for e in vendeur["registre"]
                       if e.get("id") == identifiant), None)
        if entree is None:
            raise module_licence.ErreurLicence(
                "Cette licence n'est pas dans le registre.")
        if entree.get("type") == module_licence.TYPE_VIE:
            raise module_licence.ErreurLicence(
                "Cette licence est déjà à vie : rien à renouveler.")
        maintenant = self._licence_maintenant()
        aujourd_hui = maintenant.date() if isinstance(maintenant, datetime) \
            else maintenant
        debut = module_licence.debut_renouvellement(entree, aujourd_hui)
        return self._vendeur_creer_licence(
            entree.get("nom"), entree.get("numero"),
            module_licence.TYPE_ANNUELLE, debut=debut)
