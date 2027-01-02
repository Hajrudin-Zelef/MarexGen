import { type EtatActu, ETAT_ACTU_VIDE } from '../actualites'
import { type AlerteAgenda, lireAlertes } from '../agenda'
import { type GroupeNotesClasseur } from '../classeur'
import { type ResultatCompactage } from '../components/ColonneReglages'
import { LISTE_LARGEUR } from '../components/Discussions'
import { type DemandeAutorisation } from '../components/VoletAutorisation'
import { type InfoContexte } from '../components/panneaux/Contexte'
import { type Modele } from '../components/panneaux/Modeles'
import { type EtatCorpus, type ResultatCorpus } from '../corpus'
import { arreterTousMedias } from '../media'
import { type EtatSante, ETAT_MONPC_VIDE } from '../monpc'
import { type Parametres as Reglages, parametresAmorce, type Competence, type Depenses, type CacheInfo, type BrowseStatut, type PartageInfo, type StatutDictee, memoriserTheme, memoriserPalette } from '../parametres'
import { type Fichier, type Collage } from '../pieces'
import { type Rappel } from '../rappels'
import { creerSaisie } from '../saisie'
import { type ReglagesSession } from '../samagent'
import { type MetaTour } from '../scrollback/reducteur'
import { type Tache } from '../taches'
import { type EtatVoix, arreter as arreterVoix } from '../voix'
import { app } from '../wails'
import { useState, useRef, useCallback, useEffect } from 'react'
import { CLE_LISTE_REPLIEE, memoriserSession, type EtapeReportee, type RechercheSpontanee } from './outils'
import type { useTour } from './useTour'
import type { usePages } from './usePages'

export function useEtats(p: ReturnType<typeof useTour> & ReturnType<typeof usePages>) {
  const { compact, directMasque, pageMenu, panneau, setDirect, setPageMenu, setPanneau, setPile, setSessions } = p
  const [modeles, setModeles] = useState<Modele[] | null>(null)
  const [memoire, setMemoire] = useState<string[]>([])
  // Lot 9 : tâches + propositions de l'agent (ajoutées seulement au clic).
  const [taches, setTaches] = useState<Tache[]>([])
  const tachesRef = useRef<Tache[]>([])
  const [propositions, setPropositions] = useState<string[]>([])
  const texteTour = useRef('') // réponse du tour en cours (détection des propositions)
  // Lot 11 : corpus de documents.
  const [corpus, setCorpus] = useState<EtatCorpus | null>(null)
  const [resultatsCorpus, setResultatsCorpus] = useState<ResultatCorpus[] | null>(null)
  // Lot 12 : rappels (liste du panneau + bandeau des rappels arrivés) et
  // raccourci global (réglé dans le panneau Rappels).
  const [rappels, setRappels] = useState<Rappel[]>([])
  // Lot 17 : actualités — état affiché, état en attente pendant la
  // lecture (bouton « N nouvelles », la liste ne saute jamais).
  const [actuEtat, setActuEtat] = useState<EtatActu>(ETAT_ACTU_VIDE)
  const [actuEnAttente, setActuEnAttente] = useState<EtatActu | null>(null)
  // Lot 17-bis : la page Actualités, une fois ouverte, reste montée
  // (cachée) quand on revient au chat — onglet, sous-filtre et position
  // de défilement retrouvés au retour, dans la même ouverture de l'app.
  const [actuMontee, setActuMontee] = useState(false)
  if (panneau === 'actualites' && !actuMontee) setActuMontee(true)
  // Lot 16A : même mécanique pour la page « Mon PC » (montée une fois,
  // cachée derrière le chat, sections dépliées et position retrouvées).
  const [monpcEtat, setMonpcEtat] = useState<EtatSante>(ETAT_MONPC_VIDE)
  const [monpcMontee, setMonpcMontee] = useState(false)
  if (panneau === 'monpc' && !monpcMontee) setMonpcMontee(true)
  // Lot 18-2 : volet Documents (formulaire, suivi), même mécanique
  // page pleine montée une fois. Proposition de texte de SAM pour un
  // champ du document, montrée dans le volet avant acceptation.
  const [documentsMontee, setDocumentsMontee] = useState(false)
  if (panneau === 'documents' && !documentsMontee) setDocumentsMontee(true)
  const [propositionDocument, setPropositionDocument] = useState<string | null>(null)
  // Lot 18-4 B : document à ouvrir depuis une échéance de l'agenda
  // (prérempli, ou brouillon du rapport de la semaine préparé).
  const [demandeDocument, setDemandeDocument] = useState<{
    cle: number; type: string; donnees?: Record<string, unknown>; brouillonId?: string
    document?: Record<string, unknown>
  } | null>(null)
  // Lot 18-5 B : rendez-vous prérempli depuis une visite de contrat.
  const [demandeAgenda, setDemandeAgenda] = useState<{
    cle: number; visite: Record<string, unknown>
  } | null>(null)
  const [reponseSam, setReponseSam] = useState('') // dernière réponse, pour la colonne SAM du Tableur
  // Pages pleines (Actualités, Mon PC) : le chat est caché et inerte
  // derrière, l'entrée de la page est active à la place d'« Accueil ».
  // L'Agenda aussi : une semaine ne tient pas dans un volet. En fenêtre
  // compacte il reste un volet, sinon il n'y serait plus accessible.
  const enVitrine = panneau === 'vitrine'
  const agendaPlein = !compact && (panneau === 'agenda' || panneau === 'taches'
    || panneau === 'rappels' || panneau === 'notes')
  // Lot 18-4 B : Mémoire en page entière comme l'Agenda ; en fenêtre
  // compacte elle reste un volet.
  const memoirePleine = !compact && (panneau === 'memoire'
    || panneau === 'contexte' || panneau === 'corpus')
  const pagePleine = panneau === 'vitrine' || panneau === 'actualites' || panneau === 'monpc'
    || panneau === 'resumes' || panneau === 'documents' || agendaPlein || memoirePleine
  // En fenêtre compacte, pas de barre latérale donc pas de retour depuis
  // une page pleine — on la quitte (le chat compact reprend).
  if (compact && pagePleine) {
    setPanneau(null)
    setPile([])
    if (pageMenu !== 'chat') setPageMenu('chat')
  }
  const actuEtatRef = useRef<EtatActu>(ETAT_ACTU_VIDE)
  const [rappelsDus, setRappelsDus] = useState<Rappel[]>([])
  // Lot 18-4 A : alertes agenda (bannière Ouvrir/Fait/Reporter) et
  // nombre d'échéances en retard pour la pastille.
  const [alertesAgenda, setAlertesAgenda] = useState<AlerteAgenda[]>([])
  const [retardsAgenda, setRetardsAgenda] = useState(0)
  const montrerAlertes = useCallback((brut: unknown) => {
    const nouvelles = lireAlertes(brut)
    if (nouvelles.length === 0) return
    setAlertesAgenda((avant) => {
      const ids = new Set(avant.map((a) => a.id))
      return [...avant, ...nouvelles.filter((a) => !ids.has(a.id))]
    })
  }, [])
  const [raccourci, setRaccourci] = useState({ valeur: '', erreur: '' })
  const [contexte, setContexte] = useState<InfoContexte | null>(null)
  const [saisie] = useState(creerSaisie)
  const setTexteSaisi = saisie.ecrire
  const [parametres, setParametres] = useState<Reglages>(parametresAmorce)
  const [webSearch, setWebSearch] = useState(parametres.web_defaut)
  const [permission, setPermission] = useState(parametres.permission)
  const parametresInitialises = useRef(false)
  const actionUtilisateur = useRef(false) // une action précède une réponse de lecture
  const lectureInitiale = useRef(true)    // ParametresLire pas encore résolu
  const ecritureParametres = useRef<Promise<unknown>>(Promise.resolve())
  // Lot 19-33 : colonne de la clé à molette et réglages de cette discussion.
  const [reglagesOuverts, setReglagesOuverts] = useState(false)
  const [reglagesSession, setReglagesSession] = useState<ReglagesSession>({})
  const [compactage, setCompactage] = useState<ResultatCompactage | 'en-cours' | null>(null)
  const [numeroDiscussion, setNumeroDiscussion] = useState(0)
  const [memoireVue, setMemoireVue] = useState(false) // « presque pleine » fermé
  const [fichiers, setFichiers] = useState<Fichier[]>([])
  // Lot 14j-1 : identifiants Go des fichiers déjà joints/vus, par chemin ; et
  // aperçu ouvert (état éphémère, jamais dans la session).
  const [fichiersConnus, setFichiersConnus] = useState<Record<string, Fichier>>({})
  const [apercu, setApercu] = useState<{ fichier: Fichier; images?: Fichier[] } | null>(null)
  // Lot 14k : VLC présent (bouton « Lire dans VLC ») et lecture automatique
  // seulement après un tour fini dans cette fenêtre (jamais à la réouverture).
  const [vlcDispo, setVlcDispo] = useState(false)
  const [lectureAuto, setLectureAuto] = useState(false)
  // Lot 14l : état du moteur vocal, erreur affichée, et repères du tour.
  const [voixEtat, setVoixEtat] = useState<EtatVoix>({ id: null, etat: 'arret', erreur: null })
  const [erreurVoix, setErreurVoix] = useState<string | null>(null)
  const [reactions, setReactions] = useState<Record<string, 1 | -1>>({})
  // Lot 19-20 : notes du classeur prises après une réponse (ligne
  // « 📝 Noté dans : … » + Annuler), limite une fois, fiche à ouvrir.
  const [notesClasseur, setNotesClasseur] = useState<GroupeNotesClasseur[]>([])
  const [limiteClasseur, setLimiteClasseur] = useState('')
  const [ficheClasseurDemandee, setFicheClasseurDemandee] = useState<string | null>(null)
  const [classeurVersion, setClasseurVersion] = useState(0)
  // Lot 14m-bis : colonne Raisonnement (texte à part, jamais dans la réponse).
  const [metas, setMetas] = useState<Record<string, MetaTour>>({}) // « Données » des réponses relues
  const [colonneRaisonnement, setColonneRaisonnement] = useState<string | null>(null)
  const colonneAuto = useRef(false)
  const colonneFermeeTour = useRef(false)
  const debutRaisonnement = useRef<number | null>(null)
  const [dureeRaisonnement, setDureeRaisonnement] = useState(0)
  const zoneRaisonnementRef = useRef<HTMLDivElement | null>(null)
  const suiviRaisonnement = useRef(true)
  const fermerColonneRaisonnement = useCallback((manuelle: boolean) => {
    if (manuelle) colonneFermeeTour.current = true
    colonneAuto.current = false
    setColonneRaisonnement(null)
  }, [])
  const reactionsRef = useRef<Record<string, 1 | -1>>({})
  const parametresRef = useRef(parametres)
  const erreurTourRef = useRef(false)
  useEffect(() => {
    parametresRef.current = parametres
  }, [parametres])
  const memoriserFichiersConnus = useCallback((liste: Fichier[]) => {
    setFichiersConnus((avant) => {
      const suite = { ...avant }
      for (const f of liste) {
        if (f.chemin) suite[f.chemin] = { ...f }
      }
      return suite
    })
  }, [])
  // Lot 14j-2 : résout des chemins déjà enregistrés par Go (cartes fichier
  // de tour_fin / session rouverte) en identifiants d'aperçu.
  const resoudreFichiers = useCallback((chemins: string[]) => {
    const uniques = [...new Set(chemins.filter((c) => typeof c === 'string' && c))]
    for (let i = 0; i < uniques.length; i += 20) {
      const lot = uniques.slice(i, i + 20)
      void Promise.resolve()
        .then(() => app.DecrireFichiers(lot))
        .then((infos) => {
          if (!Array.isArray(infos)) return
          memoriserFichiersConnus(infos.slice(0, lot.length).map((info, k) => ({
            nom: info.nom,
            taille: info.taille,
            chemin: lot[k],
            erreur: info.erreur ?? (info.id ? undefined : 'chemin non autorisé'),
            id: info.id,
            dossier: info.dossier,
            executable: info.executable,
          })))
        })
        .catch(() => undefined)
    }
  }, [memoriserFichiersConnus])
  const [collage, setCollage] = useState<Collage | null>(null) // lot 10 : texte copié
  const [avisSaisie, setAvisSaisie] = useState<string | null>(null)
  const [skillsActifs, setSkillsActifs] = useState<string[]>([])
  const skillsRef = useRef<string[]>([]) // M5 : valeur fraîche synchrone (double-clic)
  const [competences, setCompetences] = useState<Competence[] | null>(null)
  const [autorisation, setAutorisation] = useState<DemandeAutorisation | null>(null)
  // Lot 19-5 : cartes de fin (étapes reportées), cartes accueil
  // (recherche spontanée), bandeau de migration Plan → Auto.
  const [etapesReportees, setEtapesReportees] = useState<EtapeReportee[]>([])
  const [recherchesSpontanees, setRecherchesSpontanees] = useState<RechercheSpontanee[]>([])
  const [migrationFermee, setMigrationFermee] = useState(false)
  const [depenses, setDepenses] = useState<Depenses | null>(null)
  const [coffre, setCoffre] = useState<boolean | null>(null)
  const [cache, setCache] = useState<CacheInfo | null>(null)
  const [navigateurs, setNavigateurs] = useState<string[] | null>(null)
  const [browse, setBrowse] = useState<BrowseStatut | null>(null)
  const [partage, setPartage] = useState<PartageInfo | null>(null)
  const [statutDictee, setStatutDictee] = useState<StatutDictee | null>(null)
  const [dicteeEnCours, setDicteeEnCours] = useState(false)
  // Lot 14n : « Parler à SAM ».
  const [etatParler, setEtatParler] = useState<'repos' | 'ecoute' | 'transcription' | 'reflexion' | 'reponse' | 'accord'>('repos')
  const [messageParler, setMessageParler] = useState('')
  const [niveauMicro, setNiveauMicro] = useState(0)
  const etatParlerRef = useRef(etatParler)
  const fenetreAvantParler = useRef<{ cacheAvant: boolean; modeAvant: string } | null>(null)
  const parlerTourRef = useRef(false)
  const fluxMicroRef = useRef<{ arreter: () => void } | null>(null)
  const minuteursParler = useRef<number[]>([])
  const minuteurMessageParler = useRef<number | null>(null)
  const enTourRef = useRef(false)
  const autorisationRef = useRef<DemandeAutorisation | null>(null)
  const godmodeAttenteRef = useRef(false)
  const suiteProposeeRef = useRef(false)
  const dicteeEnCoursRef = useRef(false)
  const voixEtatRef = useRef('arret')
  const demarrerEcouteParlerRef = useRef<() => void>(() => undefined)
  const [debutDictee, setDebutDictee] = useState<number | null>(null)
  const [erreurDictee, setErreurDictee] = useState<string | null>(null)
  const [sessionActive, setSessionActive] = useState<string | null>(null)
  const [suppression, setSuppression] = useState<{
    id: string
    titre: string
    nombre: number | null
  } | null>(null)
  // M4 : ref stable + focus à l'ouverture seulement (une callback-ref inline
  // rejouerait focus() à chaque rendu : texte_delta, tour_fin, refresh…).
  const refCarteModale = useRef<HTMLDivElement | null>(null)
  useEffect(() => {
    if (panneau === 'parametres') refCarteModale.current?.focus()
  }, [panneau])

  const rafraichirSessions = useCallback(async () => {
    try {
      setSessions(await app.ListerSessions())
    } catch {
      // Pont momentanément indisponible (démarrage, crash, mock en panne) :
      // on garde la dernière liste connue et on ne propage surtout pas un
      // rejet non géré (les erreurs de tour/commande sont déjà signalées
      // par leurs propres handlers).
    }
  }, [])

  const ouvrirSession = useCallback((id: string) => {
    arreterTousMedias()
    arreterVoix()
    setLectureAuto(false)
    memoriserSession(id)
    app.OuvrirSession(id)
  }, [])

  // ── largeurs redimensionnables (persistées) : colonne + panneau latéral ──
  function lireLargeur(cle: string, defaut: number, min: number, max: number): number {
    try {
      const brut = localStorage.getItem(cle)
      if (brut === null || brut.trim() === '') return defaut
      const v = Number(brut)
      return Number.isFinite(v) ? Math.min(max, Math.max(min, v)) : defaut
    } catch {
      return defaut
    }
  }

  function ecrireLargeur(cle: string, valeur: number, min: number, max: number): number {
    const bornee = Math.min(max, Math.max(min, Math.round(valeur)))
    try {
      localStorage.setItem(cle, String(bornee))
    } catch {
      // Stockage indisponible : largeur de session seulement.
    }
    return bornee
  }

  const [largeurPanneau, setLargeurPanneau] = useState(() =>
    lireLargeur('marexgen:panneau-largeur', 340, 260, 640),
  )
  const [largeurListe, setLargeurListe] = useState(() =>
    lireLargeur('marexgen:discussions-largeur', LISTE_LARGEUR.defaut, LISTE_LARGEUR.min, LISTE_LARGEUR.max),
  )
  const changerLargeurListe = useCallback((n: number) => {
    setLargeurListe(ecrireLargeur('marexgen:discussions-largeur', n, LISTE_LARGEUR.min, LISTE_LARGEUR.max))
  }, [])
  const [listeRepliee, setListeRepliee] = useState(() => {
    try {
      return localStorage.getItem(CLE_LISTE_REPLIEE) === '1'
    } catch {
      return false
    }
  })
  const replierListe = useCallback((repliee: boolean) => {
    setListeRepliee(repliee)
    try {
      localStorage.setItem(CLE_LISTE_REPLIEE, repliee ? '1' : '0')
    } catch {
      // Stockage indisponible : pour cette fois seulement.
    }
  }, [])
  const changerLargeurPanneau = useCallback((n: number) => {
    setLargeurPanneau(ecrireLargeur('marexgen:panneau-largeur', n, 260, 640))
  }, [])

  // ── paramètres (socle lot 1) ──
  // appliquerParametres : recale l'UI sur l'objet validé par le pont ; les
  // bascules de session (web/permission) ne prennent leur valeur qu'à la
  // PREMIÈRE application — ensuite elles suivent les actions de l'utilisateur.
  // Le miroir localStorage du thème/palette n'est écrit QUE par une action
  // utilisateur (une lecture en timeout renvoyant les défauts ne l'écrase pas).
  const appliquerParametres = useCallback((p: Reglages) => {
    // Lot 19-51 : settings_set ne rend pas les textes d'origine des
    // agents ; ceux déjà lus restent, sinon le volet se viderait.
    setParametres((avant) => ({
      ...p,
      agents_defauts: p.agents_defauts ?? avant.agents_defauts,
      agents_limites: p.agents_limites ?? avant.agents_limites,
      agents_monnaies: p.agents_monnaies ?? avant.agents_monnaies,
    }))
    // Mirroirs locaux : uniquement depuis une VRAIE réponse du pont (jamais
    // les défauts de timeout — ParametresLire rend null en cas d'échec).
    memoriserTheme(p.theme)
    memoriserPalette(p.palette)
    setSkillsActifs(Array.isArray(p.skills_actifs) ? [...p.skills_actifs] : [])
    skillsRef.current = Array.isArray(p.skills_actifs) ? [...p.skills_actifs] : []
    if (!parametresInitialises.current) {
      parametresInitialises.current = true
      setWebSearch(Boolean(p.web_defaut))
      setPermission(String(p.permission || 'auto'))
    }
  }, [])

  // changerParametre : application optimiste immédiate (thème/palette sans
  // attendre l'aller-retour) puis persistance pont SÉRIALISÉE (deux clics
  // rapides ne peuvent pas arriver dans le désordre : chaque écriture attend
  // la précédente). La réponse settings_set recale sur la vérité validée.
  const changerParametre = useCallback((cle: string, valeur: unknown) => {
    actionUtilisateur.current = true
    setParametres((prec) => (prec ? ({ ...prec, [cle]: valeur } as Reglages) : prec))
    if (cle === 'web_defaut' && typeof valeur === 'boolean') setWebSearch(valeur)
    if (cle === 'permission' && typeof valeur === 'string') setPermission(valeur)
    if (cle === 'skills_actifs' && Array.isArray(valeur)) {
      const noms = (valeur as unknown[]).filter((s): s is string => typeof s === 'string')
      setSkillsActifs(noms)
      skillsRef.current = [...noms]
    }
    if (cle === 'theme' && typeof valeur === 'string') memoriserTheme(valeur)
    if (cle === 'palette' && typeof valeur === 'string') memoriserPalette(valeur)
    if (cle === 'navigateur_direct' && valeur === false) {
      directMasque.current = true
      setDirect(null)
    }
    if (cle === 'page_sans_fenetre' && valeur === false) {
      setDirect((avant) => (avant?.source === 'page' ? null : avant))
    }
    ecritureParametres.current = ecritureParametres.current
      .catch(() => undefined)
      .then(() => app.ParametresEcrire(cle, valeur))
      .then(() => {
        // Le pont a refait sa liste de modèles sans l'annoncer : la relire,
        // sinon le sélecteur du chat garde les anciens.
        if (cle === 'fournisseurs' || cle === 'samagent' || cle === 'mode_agent') app.ListerModeles()
      })
      .catch(() => undefined)
  }, [])

  return { actionUtilisateur, actuEnAttente, actuEtat, actuEtatRef, actuMontee, agendaPlein, alertesAgenda,
  apercu, appliquerParametres, autorisation, autorisationRef, avisSaisie, browse, cache, changerLargeurListe,
  changerLargeurPanneau, changerParametre, classeurVersion, coffre, collage, colonneAuto, colonneFermeeTour,
  colonneRaisonnement, compactage, competences, contexte, corpus, debutDictee, debutRaisonnement,
  demandeAgenda, demandeDocument, demarrerEcouteParlerRef, depenses, dicteeEnCours, dicteeEnCoursRef,
  documentsMontee, dureeRaisonnement, ecrireLargeur, ecritureParametres, enTourRef, enVitrine, erreurDictee,
  erreurTourRef, erreurVoix, etapesReportees, etatParler, etatParlerRef, fenetreAvantParler,
  fermerColonneRaisonnement, ficheClasseurDemandee, fichiers, fichiersConnus, fluxMicroRef,
  godmodeAttenteRef, largeurListe, largeurPanneau, lectureAuto, lectureInitiale, limiteClasseur, lireLargeur,
  listeRepliee, memoire, memoirePleine, memoireVue, memoriserFichiersConnus, messageParler, metas,
  migrationFermee, minuteurMessageParler, minuteursParler, modeles, monpcEtat, monpcMontee, montrerAlertes,
  navigateurs, niveauMicro, notesClasseur, numeroDiscussion, ouvrirSession, pagePleine, parametres,
  parametresInitialises, parametresRef, parlerTourRef, partage, permission, propositionDocument,
  propositions, raccourci, rafraichirSessions, rappels, rappelsDus, reactions, reactionsRef,
  recherchesSpontanees, refCarteModale, reglagesOuverts, reglagesSession, replierListe, reponseSam,
  resoudreFichiers, resultatsCorpus, retardsAgenda, saisie, sessionActive, setActuEnAttente, setActuEtat,
  setActuMontee, setAlertesAgenda, setApercu, setAutorisation, setAvisSaisie, setBrowse, setCache,
  setClasseurVersion, setCoffre, setCollage, setColonneRaisonnement, setCompactage, setCompetences,
  setContexte, setCorpus, setDebutDictee, setDemandeAgenda, setDemandeDocument, setDepenses,
  setDicteeEnCours, setDocumentsMontee, setDureeRaisonnement, setErreurDictee, setErreurVoix,
  setEtapesReportees, setEtatParler, setFicheClasseurDemandee, setFichiers, setFichiersConnus,
  setLargeurListe, setLargeurPanneau, setLectureAuto, setLimiteClasseur, setListeRepliee, setMemoire,
  setMemoireVue, setMessageParler, setMetas, setMigrationFermee, setModeles, setMonpcEtat, setMonpcMontee,
  setNavigateurs, setNiveauMicro, setNotesClasseur, setNumeroDiscussion, setParametres, setPartage,
  setPermission, setPropositionDocument, setPropositions, setRaccourci, setRappels, setRappelsDus,
  setReactions, setRecherchesSpontanees, setReglagesOuverts, setReglagesSession, setReponseSam,
  setResultatsCorpus, setRetardsAgenda, setSessionActive, setSkillsActifs, setStatutDictee, setSuppression,
  setTaches, setTexteSaisi, setVlcDispo, setVoixEtat, setWebSearch, skillsActifs, skillsRef, statutDictee,
  suiteProposeeRef, suiviRaisonnement, suppression, taches, tachesRef, texteTour, vlcDispo, voixEtat,
  voixEtatRef, webSearch, zoneRaisonnementRef }
}
