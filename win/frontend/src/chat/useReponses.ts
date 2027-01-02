import { signalerAgenda } from '../agenda'
import { type Modele } from '../components/panneaux/Modeles'
import { lireEtatCorpus, lireResultatsCorpus } from '../corpus'
import { arreterTousMedias } from '../media'
import { type Parametres as Reglages, type Competence, type Depenses } from '../parametres'
import { lireRappels } from '../rappels'
import { normaliserResumePage } from '../resumes'
import { type ReglagesSession } from '../samagent'
import { lireTaches } from '../taches'
import { arreter as arreterVoix, abonnerEtatVoix } from '../voix'
import { app } from '../wails'
import { useCallback, useEffect } from 'react'
import { memoriserSession } from './outils'
import type { useTour } from './useTour'
import type { usePages } from './usePages'
import type { useEtats } from './useEtats'

export function useReponses(p: ReturnType<typeof useTour> & ReturnType<typeof usePages> & ReturnType<typeof useEtats> & {
  // Lot 19-51 : réponses des commandes agents (useAgents).
  surReponseAgents?: (d: Record<string, unknown>) => void
  consommerDiscussionLue?: (session: string) => boolean
}) {
  const { actionUtilisateur, apercu, appliquerParametres, autorisation, colonneRaisonnement,
  debutRaisonnement, enTour, envoyer, fermerColonneRaisonnement, godmodeAttente, lectureAuto,
  lectureInitiale, panneau, panneauRef, rafraichirSessions, raisonnements, reactionsRef, reglagesOuverts,
  resumeAttenteRef, setBrowse, setCache, setCoffre, setColonneRaisonnement, setCompactage, setCompetences,
  setContexte, setCorpus, setDepenses, setDureeRaisonnement, setErreurVoix, setFicheClasseurDemandee,
  setFile, setLectureAuto, setLimiteClasseur, setMemoire, setMemoireVue, setMetas, setModeles,
  setNavigateurs, setNotesClasseur, setNumeroDiscussion, setPermission, setPontEpuise, setRaisonnements,
  setRappels, setReactions, setReglagesOuverts, setReglagesSession, setRelance, setResultatsCorpus,
  setResumeChargement, setResumeErreur, setResumeNouveau, setResumePage, setResumePageId, setSessionActive,
  setSuppression, setTaches, setVoixEtat, setWebSearch, suiviRaisonnement, suppression, tachesRef,
  zoneRaisonnementRef, surReponseAgents, consommerDiscussionLue } = p
  // ── routage des réponses de commandes (pont:ok, corrélées par id côté Go) ──
  // Une clé de charge = une commande : modeles (list_models), items
  // (memory_list), file (send mis en file §7.5), session (new_session —
  // faire_new_session n'émet PAS session_chargee), compacte (compact),
  // renomme (rename_session) / supprime STRING (delete_session) → refresh de
  // la liste (Fix A revue : bindings secs, refresh à la réponse du pont),
  // ajoute / supprime_memo NOMBRE (memory_add/memory_delete) → refresh
  // mémoire. Revue finale : memory_delete répond supprime_memo (le numéro) et
  // non plus le TEXTE du mémo — une chaîne serait routée comme une session,
  // laissant le panneau Mémoire périmé. supprime reste exclusivement session.
  // L'ok vide (send direct, stop, continue) : rien à faire.
  const surOK = useCallback(
    (d: Record<string, unknown>) => {
      // Lot 19-51 : agents_etat répond {session, blocs, groupe} et les
      // boutons {groupe_id, session} — avant la branche new_session,
      // qui confondrait ces réponses avec une nouvelle discussion.
      if (Array.isArray(d.blocs)) {
        surReponseAgents?.(d)
        return
      }
      if (typeof d.groupe_id === 'string' || d.deja_fini === true) return
      if (d.resume_page && typeof d.resume_page === 'object') {
        const page = normaliserResumePage(d.resume_page)
        if (page) {
          setResumePage(page)
          setResumePageId(page.id)
          setResumeErreur('')
          setResumeNouveau(false) // il est à l'écran
        } else {
          setResumeErreur("Le résumé reçu n'est pas lisible.")
        }
        setResumeChargement(false)
        resumeAttenteRef.current = false
        return
      }
      if (d.corpus && typeof d.corpus === 'object') {
        setCorpus(lireEtatCorpus(d.corpus))
        return
      }
      if (Array.isArray(d.corpus_resultats)) {
        setResultatsCorpus(lireResultatsCorpus(d.corpus_resultats))
        return
      }
      if (Array.isArray(d.rappels)) {
        setRappels(lireRappels(d.rappels))
        return
      }
      if (Array.isArray(d.taches)) {
        const liste = lireTaches(d.taches)
        tachesRef.current = liste
        setTaches(liste)
        signalerAgenda()
        return
      }
      if (d.parametres && typeof d.parametres === 'object') {
        // Toute donnée du pont est plus fraîche que la lecture initiale en vol :
        // la résolution tardive de ParametresLire ne doit pas l'écraser.
        lectureInitiale.current = false
        // Lot 19-51 : textes d'origine des agents, à côté des
        // paramètres dans settings_get (pas dans settings_set).
        const avecAgents = {
          ...(d.parametres as Reglages),
          ...(d.agents_defauts && typeof d.agents_defauts === 'object'
            ? { agents_defauts: d.agents_defauts } : {}),
          ...(d.agents_limites && typeof d.agents_limites === 'object'
            ? { agents_limites: d.agents_limites } : {}),
          ...(Array.isArray(d.agents_monnaies)
            ? { agents_monnaies: d.agents_monnaies } : {}),
        } as Reglages
        if (d.source === 'lecture') {
          // Lecture initiale : son payload peut être périmé si l'utilisateur a
          // déjà agi. On ne l'applique que sans action.
          if (!actionUtilisateur.current) {
            appliquerParametres(avecAgents)
          }
        } else {
          // Réponse d'écriture (settings_set) ou d'autorisation (élévation du
          // volet) : vérité validée, toujours appliquée — y compris pendant la
          // fenêtre de montage (M1 : sinon une lecture initiale tardive
          // écraserait l'élévation, et le bouclier resterait stale).
          actionUtilisateur.current = true
          const p = avecAgents
          appliquerParametres(p)
          setPermission(String(p.permission || 'auto'))
          setWebSearch(Boolean(p.web_defaut))
        }
        return
      }
      if (d.cache && typeof d.cache === 'object') {
        const c = d.cache as Record<string, unknown>
        setCache({ dossier: String(c.dossier ?? ''), taille: Number(c.taille) || 0, fichiers: Number(c.fichiers) || 0 })
        return
      }
      if (Array.isArray(d.modeles)) {
        const liste = d.modeles as Modele[]
        setModeles(liste)
        return
      }
      if (d.utilise !== undefined) {
        setContexte({
          utilise: Number(d.utilise),
          fenetre: Number(d.fenetre),
          pourcentage: Number(d.pourcentage),
          modele: String(d.modele ?? ''),
          plafond: Number(d.plafond),
          seuil: Number(d.seuil),
          tokens_systeme: Number(d.tokens_systeme),
          systeme_reel: typeof d.systeme_reel === 'number' ? d.systeme_reel : undefined,
        })
        return
      }
      if (d.file === true) {
        setFile((n) => n + 1)
        return
      }
      // memory_count AVANT new_session : les deux portent {session} (string),
      // seul le compteur porte en plus {nombre}.
      if (typeof d.nombre === 'number' && typeof d.session === 'string') {
        // Lot 19-51 : discussion_lue répond {session, nombre: 0},
        // comme memory_count ; la réponse attendue part par ici.
        if (consommerDiscussionLue?.(d.session)) return
        const { session: sid, nombre } = d as { session: string; nombre: number }
        setSuppression((demande) =>
          demande && demande.id === sid ? { ...demande, nombre } : demande,
        )
        return
      }
      if (typeof d.session === 'string') {
        envoyer({ type: 'sessionChargee' })
        arreterTousMedias()
        arreterVoix()
        setLectureAuto(false)
        setReactions({})
        reactionsRef.current = {}
        setRaisonnements({})
        setMetas({})
        setColonneRaisonnement(null)
        setRelance(null)
        setPontEpuise(false)
        setNotesClasseur([])
        setLimiteClasseur('')
        setFicheClasseurDemandee(null)
        setSessionActive(d.session || null)
        setReglagesSession({})
        setCompactage(null)
        setMemoireVue(false)
        setNumeroDiscussion((n) => n + 1)
        // Pas encore enregistrée : la rouvrir après « Actualiser » échouerait.
        memoriserSession(null)
        void rafraichirSessions()
        // M3 complet : comme session_chargee, la mémoire affichée suit la session.
        if (panneauRef.current === 'memoire') app.ListerMemoire()
        return
      }
      if (Array.isArray(d.items)) {
        setMemoire(d.items as string[])
        return
      }
      if (Array.isArray(d.competences)) {
        setCompetences(d.competences as Competence[])
        return
      }
      if (d.reglages_session && typeof d.reglages_session === 'object') {
        setReglagesSession(d.reglages_session as ReglagesSession)
        return
      }
      if (typeof d.total === 'number') {
        const discussion = d.discussion as Depenses['discussion']
        setDepenses({
          total: Number(d.total),
          session: Number(d.session ?? 0),
          ...(discussion ? { discussion } : {}),
        })
        return
      }
      if (typeof d.configure === 'boolean') {
        setCoffre(Boolean(d.configure))
        return
      }
      if (typeof d.installe === 'boolean') {
        // browse_statut (phase 2) AVANT navigateurs : les deux portent
        // `navigateurs`, seul browse_statut porte `installe`.
        setBrowse({
          installe: Boolean(d.installe),
          relais: Boolean(d.relais),
          navigateurs: Array.isArray(d.navigateurs)
            ? (d.navigateurs as unknown[]).filter((n): n is string => typeof n === 'string')
            : [],
        })
        return
      }
      if (Array.isArray(d.navigateurs)) {
        setNavigateurs((d.navigateurs as unknown[]).filter(
          (n): n is string => typeof n === 'string',
        ))
        return
      }
      if (d.compacte !== undefined) {
        setCompactage({ fait: d.compacte === true, avant: Number(d.avant) || 0, apres: Number(d.apres) || 0 })
        app.ContexteInfo() // rafraîchit les compteurs du panneau ouvert
        return
      }
      if (d.ajoute !== undefined || d.supprime_memo !== undefined) {
        app.ListerMemoire()
        return
      }
      if (typeof d.renomme === 'string' || typeof d.supprime === 'string') {
        void rafraichirSessions()
        return
      }
      if (typeof d.modele === 'string') {
        app.ListerModeles() // les slots ont été réordonnés : liste à jour
      }
    },
    [rafraichirSessions, appliquerParametres, surReponseAgents, consommerDiscussionLue],
  )

  // La permission de lecture auto s'éteint vite : revenir au chat (après les
  // Paramètres, un changement de taille…) ne doit pas relancer un média.
  useEffect(() => {
    if (!lectureAuto) return
    const minuterie = window.setTimeout(() => setLectureAuto(false), 10_000)
    return () => window.clearTimeout(minuterie)
  }, [lectureAuto])

  // Lot 14l : abonnement à l'état du moteur vocal.
  useEffect(() => abonnerEtatVoix((suivant) => {
    setVoixEtat(suivant)
    if (suivant.erreur) setErreurVoix(suivant.erreur)
  }), [])

  // Lot 14k/14l : quitter l'écran de chat coupe médias et voix.
  useEffect(() => () => {
    arreterTousMedias()
    arreterVoix()
  }, [])
  useEffect(() => {
    const avantFermeture = () => arreterVoix()
    window.addEventListener('beforeunload', avantFermeture)
    window.addEventListener('pagehide', avantFermeture)
    return () => {
      window.removeEventListener('beforeunload', avantFermeture)
      window.removeEventListener('pagehide', avantFermeture)
    }
  }, [])

  const fermerReglages = useCallback(() => {
    setReglagesOuverts(false)
    document.querySelector<HTMLElement>('[data-reglages]')?.focus()
  }, [])

  // Lot 14l : Échap arrête la voix seulement si rien d'autre ne prend Échap
  // (menu slash/godmode, aperçu, panneau, volet, suppression, tour en cours).
  useEffect(() => {
    const auClavier = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || e.defaultPrevented) return
      if (colonneRaisonnement !== null) {
        e.preventDefault()
        e.stopPropagation()
        fermerColonneRaisonnement(true)
        return
      }
      if (reglagesOuverts && panneau === null && !apercu && !autorisation) {
        e.preventDefault()
        fermerReglages()
        return
      }
      if (apercu || panneau !== null || autorisation || suppression || godmodeAttente || enTour) return
      arreterVoix()
    }
    window.addEventListener('keydown', auClavier)
    return () => window.removeEventListener('keydown', auClavier)
  }, [apercu, panneau, autorisation, suppression, godmodeAttente, enTour, colonneRaisonnement, fermerColonneRaisonnement, reglagesOuverts, fermerReglages])

  useEffect(() => {
    if (colonneRaisonnement === null) return
    const dehors = (e: MouseEvent) => {
      const cible = e.target as HTMLElement
      if (cible.closest('.colonne-raisonnement') || cible.closest('[data-raisonnement]')) return
      fermerColonneRaisonnement(true)
    }
    document.addEventListener('mousedown', dehors)
    return () => document.removeEventListener('mousedown', dehors)
  }, [colonneRaisonnement, fermerColonneRaisonnement])
  useEffect(() => {
    const zone = zoneRaisonnementRef.current
    if (zone && suiviRaisonnement.current) zone.scrollTop = zone.scrollHeight
  }, [raisonnements, colonneRaisonnement])
  useEffect(() => {
    if (!enTour || colonneRaisonnement === null) return
    const minuteur = window.setInterval(() => {
      if (debutRaisonnement.current !== null) {
        setDureeRaisonnement(Math.round((Date.now() - debutRaisonnement.current) / 1000))
      }
    }, 500)
    return () => window.clearInterval(minuteur)
  }, [enTour, colonneRaisonnement])

  return { fermerReglages, surOK }
}
