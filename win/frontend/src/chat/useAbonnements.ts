import { fusionnerEtatActu } from '../actualites'
import { signalerAgenda } from '../agenda'
import { normaliserNoteEvenement } from '../classeur'
import { texteSansEtapes } from '../components/Etapes'
import { lireEtatCorpus } from '../corpus'
import { extrairePropositionDocument } from '../documents'
import { activiteDe, sortieEnEchec } from '../etat-robot'
import { viserPanne } from '../gardien-cible'
import { arreterTousMedias } from '../media'
import { estCarteVoix, extraireCartesFichier, extraireBlocFichiers } from '../pieces'
import { fusionnerRappels, lireRappels } from '../rappels'
import { type ReglagesSession } from '../samagent'
import { type MetaTour } from '../scrollback/reducteur'
import { extrairePropositions, libelleMessageUtilisateur } from '../taches'
import { arreter as arreterVoix, aUnMediaAutomatique, texteALire, lire as lireVoix, LECTURE_DIRECTE } from '../voix'
import { souscrire, app } from '../wails'
import { useEffect } from 'react'
import { lireBinding, lireEffets, memoriserSession, propre } from './outils'
import type { useTour } from './useTour'
import type { usePages } from './usePages'
import type { useEtats } from './useEtats'
import type { useReponses } from './useReponses'

export function useAbonnements(p: ReturnType<typeof useTour> & ReturnType<typeof usePages> & ReturnType<typeof useEtats> & ReturnType<typeof useReponses> & {
  // Lot 19-51 : blocs des agents de la discussion chargée (useAgents).
  surSessionChargeeAgents?: (d: Record<string, unknown>) => void
}) {
  const { actuEtatRef, colonneAuto, colonneFermeeTour, debutRaisonnement, demanderResume,
  demarrerEcouteParlerRef, dernierEnvoiBrut, directMasque, enTourRef, envoyer, erreurTourRef, etatParlerRef,
  fenetreAvantParler, fermerColonneRaisonnement, godmodeAttenteRef, memoriserFichiersConnus, modeRef,
  montrerAlertes, montrerRobot, ouvrirVolet, pageUtilisee, panneauRef, parametresRef, parlerTourRef,
  poserBientot, queueTextePage, rafraichirSessions, reactionsRef, resoudreFichiers, resumeAttenteRef,
  setActiviteRobot, setActuEnAttente, setActuEtat, setAlertesAgenda, setAutorisation, setBulleSysteme,
  setClasseurVersion, setColonneRaisonnement, setCompactage, setCorpus, setDerniereNotif, setDirect,
  setDureeRaisonnement, setEnTour, setErreurVoix, setEtapesReportees, setEtatParler,
  setFicheClasseurDemandee, setFile, setGodmodeActif, setGodmodeAttente, setLectureAuto, setLimiteClasseur,
  setMemoireVue, setMessageParler, setMetas, setMonpcEtat, setNotesClasseur, setNotifsMini,
  setNumeroDiscussion, setOuvrirLiensSignal, setPontEpuise, setPropositionDocument, setPropositions,
  setRaisonnements, setRappelsDus, setReactions, setRecherchesSpontanees, setReglagesSession, setRelance,
  setReponseSam, setResumeChargement, setResumeDemande, setResumeErreur, setResumeNouveau, setRetardsAgenda,
  setSessionActive, setSouris, setSuiteProposee, setTexteSaisi, sortieEtape, suiteProposeeRef,
  suiviRaisonnement, surOK, surSessionChargeeAgents, tachesRef, tampon, texteTour, voixEtatRef } = p
  // ── souscriptions (une fois pour la vie de l'écran) ──
  useEffect(() => {
    // ligne/ligne_propre : lignes d'information du CLI (⏹, ⤷ bascule, ✗…)
    // rendues comme sortie console neutre ; le pied de page « ↳ » est filtré
    // (tour_fin émet déjà la ligne méta — pas de doublon). prefixe ne part
    // jamais (RenduBrut remplace le Rendu original qui l'utilisait).
    const ligneConsole = (d: Record<string, unknown>) => {
      const texte = propre(String(d.texte ?? '')).replace(/\n+$/, '')
      if (texte && !texte.includes('↳')) envoyer({ type: 'execOutput', texte: `${texte}\n` })
    }
    const desabonnements = [
      // Message écrit dans une notification Windows : même place dans le
      // fil que s'il venait de la barre de saisie.
      souscrire('souris:etat', (d: Record<string, unknown>) =>
        setSouris({ actif: d?.actif === true, etape: String(d?.etape ?? ''), fenetre: String(d?.fenetre ?? '') })),
      // Répondu depuis la notification Windows.
      souscrire('accord:repondu', () => setAutorisation(null)),
      souscrire('bulle:message', (d: Record<string, unknown>) => {
        const texte = String(d?.texte ?? '')
        if (texte) envoyer({ type: 'messageUtilisateur', texte })
      }),
      souscrire('pont:tour_debut', (d: Record<string, unknown> = {}) => {
        texteTour.current = ''
        sortieEtape.current = ''
        setActiviteRobot('reflechit')
        setNotesClasseur([])      // sinon « Noté » glisserait sous la réponse suivante
        directMasque.current = false
        pageUtilisee.current = false
        queueTextePage.current = ''
        setDirect(null)
        setLectureAuto(false)
        arreterVoix()
        setErreurVoix(null)
        erreurTourRef.current = false
        colonneFermeeTour.current = false
        debutRaisonnement.current = null
        setDureeRaisonnement(0)
        // Lot 9 : le résumé du matin part du pont, pas de la saisie — une
        // ligne utilisateur l'annonce dans la conversation.
        if (d?.resume_matin === true) envoyer({ type: 'messageUtilisateur', texte: 'Résumé du matin' })
        // Même ligne qu'à la réouverture (libelleMessageUtilisateur).
        if (d?.agents_resultat === true) envoyer({ type: 'messageUtilisateur', texte: `Résultat : ${String(d.titre ?? '')}` })
        envoyer({ type: 'tourDebut' })
        enTourRef.current = true
        setEnTour(true)
        setSuiteProposee(false)
        setFile((n) => Math.max(0, n - 1))
        void rafraichirSessions() // première question : la discussion existe déjà
      }),
      souscrire('pont:texte_delta', (d: Record<string, unknown>) => {
        const texte = String(d.texte ?? '')
        // Lot 14d : SAM cite page.py (consigne PAGE : PAGE = '…page.py')
        // → le sondage EcranPageInfo peut monter le bloc écran direct.
        const combinePage = queueTextePage.current + texte
        if (/page\.py/i.test(combinePage)) pageUtilisee.current = true
        queueTextePage.current = combinePage.slice(-32)
        if (texteTour.current.length < 200_000) texteTour.current += texte
        const activite = activiteDe(texteTour.current)
        if (activite !== 'reflechit' && texte.includes('`')) sortieEtape.current = ''
        setActiviteRobot(activite)
        envoyer({ type: 'texteDelta', texte })
      }),
      souscrire('pont:raisonnement_delta', (d: Record<string, unknown>) => {
        const cle = typeof d.cle === 'string' ? d.cle : ''
        const texte = String(d.texte ?? '')
        if (!cle || !texte) return
        const premier = debutRaisonnement.current === null
        if (premier) debutRaisonnement.current = Date.now()
        if (premier) {
          tampon.current.pensee = {}
          setRaisonnements((avant) => ({ ...avant, [cle]: { texte, duree: undefined } }))
        } else {
          tampon.current.pensee[cle] = (tampon.current.pensee[cle] ?? '') + texte
          poserBientot()
        }
        if (premier && !colonneFermeeTour.current && panneauRef.current === null &&
            modeRef.current === 'complet' && window.innerWidth >= 1000) {
          colonneAuto.current = true
          suiviRaisonnement.current = true
          setColonneRaisonnement(cle)
        }
      }),
      souscrire('pont:raisonnement_reset', (d: Record<string, unknown>) => {
        const cle = typeof d.cle === 'string' ? d.cle : ''
        if (!cle) return
        delete tampon.current.pensee[cle]
        debutRaisonnement.current = null
        setRaisonnements((avant) => {
          const suite = { ...avant }
          delete suite[cle]
          return suite
        })
      }),
      souscrire('pont:exec_output', (d: Record<string, unknown>) => {
        const texte = String(d.texte ?? '')
        sortieEtape.current = (sortieEtape.current + texte).slice(-20_000)
        envoyer({ type: 'execOutput', texte })
      }),
      souscrire('pont:ligne', ligneConsole),
      souscrire('pont:ligne_propre', ligneConsole),
      souscrire('pont:statut', (d: Record<string, unknown>) =>
        envoyer({ type: 'statut', texte: propre(String(d.texte ?? '')) }),
      ),
      souscrire('pont:statut_efface', () => envoyer({ type: 'statutEfface' })),
      // Lot 15 : le modèle choisi a échoué, un autre prend le relais —
      // ligne discrète visible dans le chat, jamais en console repliée.
      souscrire('pont:modele_relais', (d: Record<string, unknown>) => {
        const texte = String(d.texte ?? '').trim()
        if (texte) envoyer({ type: 'modeleRelais', texte })
      }),
      souscrire('pont:tour_fin', (d: Record<string, unknown>) => {
        const reponseTexte = texteTour.current
        const metaRobot = d.meta as MetaTour | undefined
        if (metaRobot?.code_execute && !metaRobot.arrete) {
          montrerRobot(sortieEnEchec(sortieEtape.current) ? 'desole' : 'reussi')
        }
        pageUtilisee.current = false
        queueTextePage.current = ''
        setDirect(null)
        // Revue finale : tour_fin SANS meta (garde) — formaterMeta planterait
        // sur meta.temps ; le tour se termine quand même (bouton Arrêter,
        // suite), seul le pied de page méta est absent.
        setResumeDemande(false)
        setEnTour(false)
        setSuiteProposee(false)
        setLectureAuto(true)
        const rais = d.raisonnement as { cle?: unknown; duree?: unknown } | undefined
        if (rais && typeof rais.cle === 'string') {
          const cleRais = rais.cle
          setRaisonnements((avant) => avant[cleRais]
            ? { ...avant, [cleRais]: { ...avant[cleRais],
                duree: typeof rais.duree === 'number' ? rais.duree : avant[cleRais].duree } }
            : avant)
        }
        if (colonneAuto.current) fermerColonneRaisonnement(false)
        setAutorisation(null) // filet : le volet ne survit jamais à la fin du tour
        if (modeRef.current === 'mini') {
          setNotifsMini((n) => n + 1)
          setDerniereNotif(d.resume_matin === true ? 'Résumé du matin prêt' : 'Réponse terminée')
        }
        setReponseSam(texteTour.current)
        const propositionDoc = extrairePropositionDocument(texteTour.current)
        if (propositionDoc) setPropositionDocument(propositionDoc)
        const nouvelles = extrairePropositions(texteTour.current, tachesRef.current)
        texteTour.current = ''
        if (nouvelles.length > 0) {
          setPropositions((avant) => [
            ...avant,
            ...nouvelles.filter((n) => !avant.some((a) => a.toLocaleLowerCase('fr') === n.toLocaleLowerCase('fr'))),
          ].slice(-3))
        }
        if (d.meta) {
          envoyer({ type: 'tourFin', meta: d.meta as MetaTour })
        }
        // Lot 14j-2 : chemins des cartes fichier de la réponse finale de SAM
        // (Go les a enregistrés AVANT de relayer tour_fin).
        if (Array.isArray(d.fichiers)) {
          const chemins = (d.fichiers as unknown[]).filter((c): c is string => typeof c === 'string' && c !== '')
          if (chemins.length > 0) resoudreFichiers(chemins)
        }
        // Lot 14h : la session en cours est connue dès le premier message
        // (session vierge enregistrée au checkpoint) → ligne active + reprise.
        if (typeof d.session === 'string' && d.session) {
          setSessionActive(d.session)
          memoriserSession(d.session)
        }
        // Retour test Win11 : la liste des sessions ne se rafraîchissait pas
        // après un tour — le checkpoint vient de créer/mettre à jour la
        // session sur disque, la colonne gauche doit le refléter.
        void rafraichirSessions()
        // Lot 14l : lecture automatique (paramètre ou carte voix) seulement
        // pour un tour en direct réussi, sans média déjà lancé par une carte.
        const meta = d.meta as MetaTour | undefined
        const voixDemandee = d.voix === true || estCarteVoix(reponseTexte)
        const reglages = parametresRef.current
        const doitLire = !erreurTourRef.current && meta?.arrete !== true &&
          meta?.repondu !== false && !aUnMediaAutomatique(reponseTexte) &&
          (reglages.voix_auto === true || voixDemandee || parlerTourRef.current)
        if (parlerTourRef.current) {
          if (doitLire) {
            setEtatParler('reponse')
            setMessageParler('Je réponds')
            // Voix qui ne démarre pas (aucune voix) : ne pas rester bloqué.
            window.setTimeout(() => {
              if (etatParlerRef.current === 'reponse' && parlerTourRef.current && voixEtatRef.current !== 'lecture') {
                // Transition de fin de lecture manquée ou voix jamais
                // démarrée : la suite de conversation a quand même lieu.
                parlerTourRef.current = false
                if (reglages.voix_continuer !== false) {
                  demarrerEcouteParlerRef.current()
                } else {
                  setEtatParler('repos')
                  setMessageParler('')
                  const avant = fenetreAvantParler.current
                  fenetreAvantParler.current = null
                  if (avant) void app.ParlerTermine(avant.cacheAvant, avant.modeAvant).catch(() => undefined)
                }
              }
            }, 4000)
          } else {
            // Arrêté, erreur ou rien à lire : retour au repos, fenêtre remise.
            parlerTourRef.current = false
            setEtatParler('repos')
            setMessageParler('')
            const avant = fenetreAvantParler.current
            fenetreAvantParler.current = null
            if (avant) void app.ParlerTermine(avant.cacheAvant, avant.modeAvant).catch(() => undefined)
          }
        }
        if (doitLire) {
          const lu = texteALire(texteSansEtapes([reponseTexte]))
          if (lu) {
            setErreurVoix(null)
            lireVoix(LECTURE_DIRECTE, lu, {
              voixNom: reglages.voix_nom ?? '',
              vitesse: reglages.voix_vitesse ?? 1,
            })
          }
        }
      }),
      souscrire('pont:navigateur_direct', (d: Record<string, unknown> = {}) => {
        const etat = String(d.etat ?? '')
        if (etat === 'fin') {
          setDirect(null)
          return
        }
        if (directMasque.current) return
        if (etat === 'pause') {
          setDirect({
            etat: 'pause',
            titre: '',
            domaine: '',
            image: '',
            message: String(d.message ?? 'Pause : à toi de jouer dans Chrome'),
            source: 'browse',
          })
          return
        }
        if (etat === 'actif') {
          const image = typeof d.image === 'string' ? d.image : ''
          const titre = typeof d.titre === 'string' ? d.titre : ''
          const domaine = typeof d.domaine === 'string' ? d.domaine : ''
          // SAM passe à browse : l'écran suit browse (source 'browse',
          // le flux page.py s'arrête dans NavigateurDirect).
          setDirect((avant) => ({
            etat: 'actif',
            titre: titre || (avant?.source === 'browse' ? avant.titre : ''),
            domaine: domaine || (avant?.source === 'browse' ? avant.domaine : ''),
            image,
            message: '',
            source: 'browse',
          }))
        }
      }),
      souscrire('pont:secret_bloque', () => {
        // Le message n'est jamais parti : on le retire de l'écran et on rend
        // la saisie pour que l'utilisateur retire le secret.
        envoyer({ type: 'retirerDernierMessageUtilisateur' })
        setTexteSaisi(dernierEnvoiBrut.current)
        setBulleSysteme(
          "Ce message contient un secret (clé, mot de passe ou jeton). Je ne l'ai pas envoyé. Considère-le comme exposé et révoque-le. Pour stocker un secret, utilise le Coffre dans Paramètres.",
        )
      }),
      souscrire('pont:godmode', (d: Record<string, unknown>) => {
        setGodmodeActif(Boolean(d.actif))
        godmodeAttenteRef.current = Boolean(d.attente)
        setGodmodeAttente(Boolean(d.attente))
        if (d.message) setBulleSysteme(String(d.message))
      }),
      souscrire('pont:resume_pret', (d: Record<string, unknown>) => {
        void rafraichirSessions()
        if (d.discret === true) setResumeNouveau(true)
        setResumeDemande(false)
        if (panneauRef.current === 'resumes' && typeof d.session === 'string' && d.session) {
          demanderResume(d.session)
        }
      }),
      souscrire('pont:suite_proposee', () => {
        envoyer({ type: 'suiteProposee' })
        suiteProposeeRef.current = true
        setSuiteProposee(true)
      }),
      souscrire('pont:autorisation_demandee', (d: Record<string, unknown>) => {
        if (parlerTourRef.current) {
          setEtatParler('accord')
          setMessageParler('Attend ton accord')
          const reglages = parametresRef.current
          lireVoix('parler-sam', "J'ai besoin de ton accord à l'écran.", {
            voixNom: reglages.voix_nom ?? '', vitesse: reglages.voix_vitesse ?? 1,
          })
          const avant = fenetreAvantParler.current
          if (avant && (avant.cacheAvant || avant.modeAvant === 'mini')) {
            void app.DefinirMode('compact')
          }
        }
        if (modeRef.current === 'mini') {
          setNotifsMini((n) => n + 1)
          setDerniereNotif('Attend ton accord')
        }
        setAutorisation({
          code: String(d.code ?? ''),
          langage: String(d.langage ?? 'python'),
          permission: String(d.permission ?? 'auto'),
          mode: String(d.mode ?? 'agent'),
          ...(typeof d.phrase === 'string' && d.phrase ? { phrase: d.phrase } : {}),
          ...(typeof d.sensible === 'string' && d.sensible
            ? { sensible: d.sensible }
            : {}),
          ...(typeof d.extrait === 'string' && d.extrait ? { extrait: d.extrait } : {}),
          ...(lireEffets(d.effets).length > 0 ? { effets: lireEffets(d.effets) } : {}),
        })
      }),
      souscrire('pont:refus', (d: Record<string, unknown>) => {
        erreurTourRef.current = true
        envoyer({ type: 'refus', message: propre(String(d.message ?? '')) })
      }),
      souscrire('pont:erreur', (d: Record<string, unknown>) => {
        setResumeDemande(false)
        // Erreur de commande (elle a un id) pendant une lecture : dite sur la
        // page, pas dans la discussion ouverte derrière.
        if (resumeAttenteRef.current && d.id !== undefined) {
          resumeAttenteRef.current = false
          setResumeChargement(false)
          setResumeErreur(propre(String(d.message || "Le résumé n'a pas pu être lu.")))
          return
        }
        envoyer({ type: 'erreur', message: propre(String(d.message ?? 'Erreur du pont.')) })
        setCompactage((c) => (c === 'en-cours' ? null : c))
        // Les erreurs de TOUR n'ont pas d'id ; celles de COMMANDE (settings_set,
        // mémoire, compact…) en ont un et ne doivent pas débloquer la barre
        // pendant qu'un tour continue.
        if (d.id === undefined) {
          erreurTourRef.current = true
          setEnTour(false)
          montrerRobot('desole', 7000)
          if (colonneAuto.current) fermerColonneRaisonnement(false)
          if (parlerTourRef.current) {
            parlerTourRef.current = false
            setEtatParler('repos')
            setMessageParler(String(d.message ?? 'Le modèle a échoué.'))
            const reglages = parametresRef.current
            lireVoix('parler-sam', 'Le modèle a échoué.', {
              voixNom: reglages.voix_nom ?? '', vitesse: reglages.voix_vitesse ?? 1,
            })
            const avant = fenetreAvantParler.current
            fenetreAvantParler.current = null
            if (avant) void app.ParlerTermine(avant.cacheAvant, avant.modeAvant).catch(() => undefined)
          }
        }
      }),
      // §7.6 : l'App Go ré-authentifie automatiquement le pont relancé après
      // crash (pont:crash ci-dessous) avec le mot de passe retenu — l'utilisateur
      // n'a rien à faire. Si la reprise échoue (coffre indisponible…), le signal
      // est visible ici, jamais muet.
      souscrire('pont:auth_erreur', (d: Record<string, unknown>) =>
        envoyer({
          type: 'erreur',
          message: `SAM n’a pas pu redémarrer : ${propre(String(d.message ?? ''))}`,
        }),
      ),
      souscrire('pont:crash', (d: Record<string, unknown>) => {
        setDirect(null)
        erreurTourRef.current = true
        envoyer({ type: 'crash', tentative: Number(d.tentative ?? 0) })
        setRelance(Number(d.tentative ?? 0))
        // Lot stabilité : état épuisé du superviseur → bouton de relance
        // manuelle dans le bandeau (repli tentative ≥ 5 si payload ancien).
        setPontEpuise(d.etat === 'epuise' || Number(d.tentative ?? 0) >= 5)
        setEnTour(false)
        setSuiteProposee(false)
      }),
      // Lot stabilité : attente expirée côté pont (volet ou suite sans
      // réponse en 10 min) — fermer le volet et les boutons, le tour est
      // déjà terminé en refus côté pont.
      souscrire('pont:attente_expiree', () => {
        setAutorisation(null)
        setSuiteProposee(false)
      }),
      // Lot 19-5 : étape mise de côté (Plus tard / sans réponse) —
      // carte de fin, Reprendre relance cette seule étape.
      souscrire('pont:autorisation_reportee', (d: Record<string, unknown>) => {
        const id = String(d.id ?? '')
        if (!id) return
        setAutorisation(null)
        setEtapesReportees((avant) => [
          ...avant.filter((e) => e.id !== id),
          { id, phrase: String(d.phrase ?? ''), effets: lireEffets(d.effets) },
        ])
      }),
      // Lot 19-5 : SAM a cherché tout seul — carte courte sur l'accueil.
      souscrire('pont:recherche_spontanee', (d: Record<string, unknown>) => {
        const id = String(d.id ?? '')
        if (!id) return
        const sources = Array.isArray(d.sources)
          ? d.sources.flatMap((src) => {
              if (!src || typeof src !== 'object') return []
              const o = src as Record<string, unknown>
              const url = typeof o.url === 'string' ? o.url : ''
              if (!/^https?:\/\//i.test(url)) return []
              return [{ titre: typeof o.titre === 'string' && o.titre ? o.titre : url, url }]
            })
          : []
        setRecherchesSpontanees((avant) => [
          ...avant.filter((r) => r.id !== id),
          { id, sujet: String(d.sujet ?? ''), texte: String(d.texte ?? ''), sources },
        ])
      }),
      // Lot 19-20 : fiche(s) notée(s) après la réponse — ligne discrète.
      souscrire('pont:classeur_note', (d: Record<string, unknown>) => {
        const groupe = normaliserNoteEvenement(d)
        if (!groupe) return
        montrerRobot('note')
        setNotesClasseur((avant) => [
          ...avant.filter((n) => n.note_id !== groupe.note_id),
          groupe,
        ])
        setClasseurVersion((v) => v + 1)
      }),
      souscrire('pont:classeur_limite', (d: Record<string, unknown>) => {
        const message = typeof d.message === 'string' ? d.message : ''
        if (message) setLimiteClasseur(message)
      }),
      souscrire('pont:session_chargee', (d: Record<string, unknown>) => {
        directMasque.current = false
        pageUtilisee.current = false
        queueTextePage.current = ''
        setDirect(null)
        arreterTousMedias()
        arreterVoix()
        setLectureAuto(false)
        envoyer({ type: 'sessionChargee' })
        setReglagesSession((d.reglages as ReglagesSession | undefined) ?? {})
        setCompactage(null)
        setMemoireVue(false)
        setNumeroDiscussion((n) => n + 1)
        const brutReactions = d.reactions && typeof d.reactions === 'object'
          ? d.reactions as Record<string, unknown> : {}
        const propresReactions: Record<string, 1 | -1> = {}
        for (const [cle, valeur] of Object.entries(brutReactions)) {
          if (valeur === 1 || valeur === -1) propresReactions[cle] = valeur
        }
        setReactions(propresReactions)
        reactionsRef.current = propresReactions
        const brutRais = d.raisonnements && typeof d.raisonnements === 'object'
          ? d.raisonnements as Record<string, unknown> : {}
        const propresRais: Record<string, { texte: string; duree?: number }> = {}
        for (const [cle, valeur] of Object.entries(brutRais)) {
          const v = valeur as { texte?: unknown; duree?: unknown }
          if (v && typeof v.texte === 'string' && v.texte) {
            propresRais[cle] = { texte: v.texte,
              duree: typeof v.duree === 'number' ? v.duree : undefined }
          }
        }
        setRaisonnements(propresRais)
        // Le pont a déjà vérifié chaque champ (_metas_valides).
        setMetas(d.metas && typeof d.metas === 'object' ? d.metas as Record<string, MetaTour> : {})
        surSessionChargeeAgents?.(d)
        setColonneRaisonnement(null)
        setPropositions([]) // propositions liées à l'ancienne conversation
        setRelance(null)
        setPontEpuise(false)
        setNotesClasseur([])
        setLimiteClasseur('')
        setFicheClasseurDemandee(null)
        if (typeof d.session === 'string' && d.session) setSessionActive(d.session)
        void rafraichirSessions()
        // M3 : le panneau Mémoire ouvert suivrait sinon l'ancienne session.
        if (panneauRef.current === 'memoire') app.ListerMemoire()
        // Fix B (revue, spec §7.2) : le pont rejoue le transcript de la session
        // — les messages arrivent dans l'ordre (user, assistant…). Lot
        // rapidité : un seul dispatch chargerTranscript pose tous les blocs
        // figés d'un coup (même résultat que l'ancien replay message par
        // message, un seul rendu au lieu d'un par message).
        const messages = (Array.isArray(d.messages) ? d.messages : [])
          .map((m) => m as Record<string, unknown>)
          .filter((entrée) => entrée.role === 'user' || entrée.role === 'assistant' || entrée.role === 'computer')
          .map((entrée) => {
            const content = String(entrée.content ?? '')
            return {
              role: entrée.role as 'user' | 'assistant' | 'computer',
              content: entrée.role === 'user' ? libelleMessageUtilisateur(content) : content,
            }
          })
          .filter((m) => m.content)
        // Lot 14j-1 : les chemins du bloc joint exact ont été enregistrés par
        // Go à la réception de session_chargee ; on récupère leurs identifiants
        // (jamais un chemin libre : Go refuse ce qu'il n'a pas vu).
        const cheminsSession: string[] = []
        for (const m of messages) {
          if (m.role === 'assistant') {
            for (const chemin of extraireCartesFichier(m.content)) cheminsSession.push(chemin)
            continue
          }
          const extrait = extraireBlocFichiers(m.content)
          if (!extrait) continue
          for (const f of extrait.fichiers) if (f.chemin) cheminsSession.push(f.chemin)
        }
        if (cheminsSession.length > 0) resoudreFichiers(cheminsSession)
        envoyer({ type: 'chargerTranscript', messages })
        // Revue finale : le replay crée des blocs (arrivées de contenu) — sans
        // retourAuBas, le compteur nonVus sort gonflé du chargement et la
        // première remontée affiche des « nouveaux » contenus déjà lus.
        envoyer({ type: 'retourAuBas' })
      }),
      // Lot 12 : l'app Go signale les rappels arrivés (la bulle est déjà
      // partie) → bandeau dans la conversation, liste du panneau rafraîchie.
      souscrire('rappels:du', (d: Record<string, unknown>) => {
        setRappelsDus((avant) => fusionnerRappels(avant, lireRappels(d.rappels)))
        app.ListerRappels() // point 12 : pastille Agenda à jour
      }),
      // Lot 17 : relevé terminé (ou réglage changé) → état relu. Panneau
      // ouvert et nouveaux articles : bouton « N nouvelles », liste
      // inchangée ; sinon l'état remplace (pastille à jour).
      souscrire('actualites:maj', () => {
        lireBinding(() => app.ActualitesEtat())
          .then((etat) => {
            if (!etat) return
            // Corrections 8 et 9 : liste vide = affichage direct ;
            // sinon seule la liste attend « N nouvelles », enCours /
            // dernierReleve / sources suivent tout de suite.
            const fusion = fusionnerEtatActu(
              actuEtatRef.current,
              etat,
              panneauRef.current === 'actualites',
            )
            actuEtatRef.current = fusion.affiche
            setActuEtat(fusion.affiche)
            setActuEnAttente(fusion.enAttente)
          })
          .catch(() => undefined)
      }),
      // Lot 16A : relevé « Mon PC » terminé → état relu (le niveau en
      // charge utile ne sert qu'à savoir que c'est fini).
      souscrire('monpc:maj', () => {
        lireBinding(() => app.MonPCEtat())
          .then((etat) => {
            if (etat) setMonpcEtat(etat)
          })
          .catch(() => undefined)
      }),
      // Lot 16B : clic sur la bulle du bilan de la semaine → ouvre Mon PC.
      souscrire('monpc:ouvrir', () => {
        ouvrirVolet('monpc')
      }),
      // Lot 16E : clic sur une bulle du Gardien → Mon PC, sur la panne.
      souscrire('gardien:ouvrir', (id: unknown) => {
        viserPanne(typeof id === 'string' ? id : '')
        ouvrirVolet('monpc')
      }),
      // Lot 18-4 A : alertes agenda de la surveillance Go.
      souscrire('agenda:alerte', (d: Record<string, unknown>) => {
        montrerAlertes(d.alertes)
        signalerAgenda()
      }),
      souscrire('agenda:retards', (d: Record<string, unknown>) => {
        setRetardsAgenda(Number(d.nombre) || 0)
      }),
      souscrire('agenda:ouvrir', () => ouvrirVolet('agenda')),
      // Rappel du soir : clic bulle → Actualités sur Liens du jour.
      souscrire('actualites:liens', () => {
        setOuvrirLiensSignal((n) => n + 1)
        ouvrirVolet('actualites')
      }),
      souscrire('agenda:reporter', () => ouvrirVolet('agenda')),
      souscrire('agenda:action', (d: Record<string, unknown>) => {
        // Réglée depuis la bulle Windows : la bannière suit.
        if (d.action !== 'ouvrir') {
          setAlertesAgenda((avant) => avant.filter((a) => a.id !== d.id))
        }
        // Fait sur une tâche datée : la cocher, jamais la décocher.
        const tache = String(d.element_id ?? '').replace(/^tache-/, '')
        if (d.action === 'fait' && tachesRef.current.some(
          (t) => t.id === tache && !t.fait)) {
          app.BasculerTache(tache)
        }
        app.ListerTaches()
        signalerAgenda()
      }),
      souscrire('pont:corpus_indexe', (d: Record<string, unknown>) => setCorpus(lireEtatCorpus(d.corpus))),
      souscrire('pont:ok', surOK),
    ]
    return () => desabonnements.forEach((desabonnement) => desabonnement())
  }, [surOK, surSessionChargeeAgents, rafraichirSessions, memoriserFichiersConnus, resoudreFichiers, ouvrirVolet, demanderResume])

  // chargements initiaux : sessions (colonne gauche) + modèles (sélecteur) +
  // compétences (menu « + », M6 : le menu ne dépend plus d'une ouverture du panneau).
  // Fetch initial dans un effet : synchronisation avec le système externe (pont).
}
