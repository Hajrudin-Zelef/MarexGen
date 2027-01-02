// Écran de chat MarexGen (spec §4.2) : SEUL propriétaire des souscriptions
// « pont:* ». Contrat wails.ts : EventsOff retire TOUS les listeners d'un nom
// — un callback par nom et par écran — donc aucun autre composant ne
// s'abonne ; tout le monde reçoit ses données par props. Les événements
// conversationnels alimentent le réducteur Task 9 ; les réponses de commandes
// (pont:ok corrélées, routées par leur clé de charge : modeles, items, file,
// compacte, modele, session…) alimentent les panneaux et la barre de saisie.
//
// Rappel mécanisme ListerModeles (décision documentée, Task 10) : le binding
// Go ListerModeles() est un envoi sec (Promise<void>, win/app.go envoyer) ;
// la réponse du pont arrive en événement pont:ok {modeles: [{label,
// fournisseur, prioritaire}]} — le frontend consomme donc souscrire, jamais
// la valeur de retour (idem mémoire/contexte/compact/set_model/send).
import { compterNouvelles, type ArticleActu, texteResume } from './actualites'
import Accueil from './components/Accueil'
import Apercu from './components/Apercu'
import BarreSaisie from './components/BarreSaisie'
import ColonneReglages from './components/ColonneReglages'
import Conversation from './components/Conversation'
import ColonneDiscussions, { vraiesDiscussions, groupeDe } from './components/Discussions'
import Gel from './components/Gel'
import Guide from './components/Guide'
import NavigateurDirect from './components/NavigateurDirect'
import PageAccueil, { type DiscussionAReprendre } from './components/PageAccueil'
import PanneauOnglets from './components/PanneauOnglets'
import PoigneeRedim from './components/PoigneeRedim'
import PresenceBulle from './components/PresenceBulle'
import Sidebar from './components/Sidebar'
import VoletAutorisation from './components/VoletAutorisation'
import Actualites from './components/panneaux/Actualites'
import Agenda from './components/panneaux/Agenda'
import Aide from './components/panneaux/Aide'
import Contexte from './components/panneaux/Contexte'
import Corpus from './components/panneaux/Corpus'
import Documents from './components/panneaux/Documents'
import Memoire from './components/panneaux/Memoire'
import MonPC from './components/panneaux/MonPC'
import Notes from './components/panneaux/Notes'
import Parametres from './components/panneaux/Parametres'
import { demanderOnglet } from './components/panneaux/OngletsVolet'
import Rappels from './components/panneaux/Rappels'
import ResumesMatin from './components/panneaux/ResumesMatin'
import Taches from './components/panneaux/Taches'
import { Fond } from './components/panneaux/monpc-dessins'
import { lireEtatCorpus, type EtatCorpus } from './corpus'
import { arreterTousMedias } from './media'
import { nombreRetardAgenda, type OngletMemoire, type OngletAgenda } from './navigation'
import { cyclePermission } from './parametres'
import { SaisieVivante } from './saisie'
import { nomAlias, MEMOIRE_PLEINE, basculerReflexion } from './samagent'
import { arreter as arreterVoix, pause as pauseVoix, reprendre as reprendreVoix } from './voix'
import { app } from './wails'
import { RETOUR_VERS, TITRES, ZOOM_MAX, ZOOM_MIN, lireBinding, pageDe, type DepotFichiers, type ModeFenetre } from './chat/outils'
import { useTour } from './chat/useTour'
import { usePages } from './chat/usePages'
import { useEtats } from './chat/useEtats'
import { useReponses } from './chat/useReponses'
import { useAbonnements } from './chat/useAbonnements'
import { useEffets } from './chat/useEffets'
import { useActions } from './chat/useActions'
import { useFichiers } from './chat/useFichiers'
import { useVoix } from './chat/useVoix'
import { useAffichage } from './chat/useAffichage'
import { useAgents } from './chat/useAgents'
import { creerAvis } from './chat/Avis'
import './chat.css'
import './menus.css'

export type { Panneau, ModeFenetre, DepotFichiers } from './chat/outils'

interface ProprietesChat {
  surDeconnexion: () => void
  // true uniquement en reprise après actualisation (App) : un login frais
  // n'ouvre pas la dernière session, on reste sur l'accueil.
  reprise?: boolean
  depot?: DepotFichiers | null
  modeFenetre?: ModeFenetre
  opacite?: number
  surOpacite?: (n: number) => void
}

export default function Chat({ surDeconnexion, reprise = false, modeFenetre = 'complet', opacite = 100, surOpacite, depot = null }: ProprietesChat) {
  const tour = useTour({ modeFenetre })
  const { bulleSysteme, changerZoom, compact, derniereNotif, direct, enTour, envoyer, etat, etatMaj, etroit,
  file, godmodeActif, godmodeAttente, listeSansPlace, mini, notifsMini, ouvrirLiensSignal, raisonnements,
  relance, resumeChargement, resumeErreur, resumeNouveau, resumePage, sessions, setBulleSysteme,
  setGodmodeAttente, souris, suiteProposee, zoom, zoomMontre, zoomTexte } = tour
  const pages = usePages({ ...tour, reprise })
  const { agendaMontee, allerAuChat, allerSection, demanderResume, etatModules, historiqueSections,
  memoireAccueil, memoireMontee, modulesEteints, ongletAgenda, ongletMemoire, ouvrirPage, ouvrirVolet,
  pageMenu, panneau, pile, reculer, resumeDemande, retourSection, sectionParametres, setEtatModules, setPile,
  setResumeDemande } = pages
  const etats = useEtats({ ...tour, ...pages })
  const { actuEnAttente, actuEtat, actuEtatRef, actuMontee, apercu, autorisation, avisSaisie, browse, cache,
  changerLargeurListe, changerLargeurPanneau, changerParametre, classeurVersion, coffre, collage,
  colonneAuto, colonneRaisonnement, compactage, competences, contexte, corpus, debutDictee, demandeAgenda,
  demandeDocument, depenses, dicteeEnCours, documentsMontee, dureeRaisonnement, enVitrine, erreurDictee,
  erreurVoix, etapesReportees, etatParler, fermerColonneRaisonnement, ficheClasseurDemandee, fichiers,
  fichiersConnus, largeurListe, largeurPanneau, lectureAuto, limiteClasseur, listeRepliee, memoire,
  memoireVue, messageParler, metas, modeles, monpcEtat, monpcMontee, navigateurs, niveauMicro, notesClasseur,
  ouvrirSession, pagePleine, parametres, partage, permission, propositionDocument, propositions, raccourci,
  rappels, reactions, refCarteModale, reglagesOuverts, reglagesSession, replierListe, reponseSam,
  resultatsCorpus, retardsAgenda, saisie, sessionActive, setActuEnAttente, setActuEtat, setApercu,
  setAvisSaisie, setCollage, setColonneRaisonnement, setCorpus, setDemandeAgenda, setDemandeDocument,
  setErreurVoix, setEtapesReportees, setFicheClasseurDemandee, setFichiers, setLimiteClasseur, setMemoireVue,
  setPropositionDocument, setPropositions, setRaccourci, setReglagesOuverts, setReglagesSession,
  setReponseSam, setResultatsCorpus, setSuppression, setTexteSaisi, skillsActifs, statutDictee,
  suiviRaisonnement, suppression, taches, vlcDispo, voixEtat, webSearch, zoneRaisonnementRef } = etats
  const agents = useAgents({ ...tour, ...pages, ...etats })
  const reponses = useReponses({ ...tour, ...pages, ...etats, ...agents })
  const { fermerReglages } = reponses
  useAbonnements({ ...tour, ...pages, ...etats, ...agents, ...reponses })
  const effets = useEffets({ ...tour, ...pages, ...etats, ...reponses, reprise })
  const actions = useActions({ ...tour, ...pages, ...etats, ...reponses, ...effets })
  const { demanderMonPC, envoyerMessage, ignorerConseilMonPC, ouvrirPanneauMenu, ouvrirSectionParametres,
  surChoix, verifierMonPC, zoneChatRef } = actions
  const fichiersHook = useFichiers({ ...tour, ...pages, ...etats, ...reponses, ...effets, ...actions, depot })
  const { afficherFichierDossier, aliasActif, analyserPressePapiers, annulerDictee, annulerNoteClasseur,
  arreter, basculerDictee, changerSamagent, choisirFichiers, compacter, confirmerSuppression, continuer,
  demanderSuppression, etatRaisonnement, lireReponse, masquerDirect, memoriser, modeSam, noterReponse,
  nouvelleSession, oublier, ouvrirApercu, ouvrirAvecFichier, ouvrirFicheClasseur, renommerSession, samagent } = fichiersHook
  const voix = useVoix({ ...tour, ...pages, ...etats, ...reponses, ...effets, ...actions, ...fichiersHook })
  const { annulerParler, annulerVocal, arreterPartage, basculerSkill, demarrerVocal, envoyerVocal,
  erreurVocale, humeurRobot, partager, repondreAutorisation } = voix
  const affichage = useAffichage({ ...tour, ...pages, ...etats, ...reponses, ...effets, ...actions, ...fichiersHook, ...voix, modeFenetre })
  const { contenuChatRef, retourVisible, vide } = affichage
  if (modeFenetre === 'guide') {
    return (
      <div className="ecran-mini mp-theme" data-theme={parametres.theme} data-palette={parametres.palette}>
        <Guide etat={souris} enTour={enTour} autorisation={autorisation} surReponse={repondreAutorisation} />
      </div>
    )
  }

  if (mini) {
    const etatMini = autorisation !== null ? 'accord' : enTour ? 'ecrit' : 'repos'
    const libelleMini =
      etatMini === 'accord' ? 'Attend ton accord' : etatMini === 'ecrit' ? 'En train d’écrire…' : 'Au repos'
    return (
      <div className="ecran-mini mp-theme" data-theme={parametres.theme} data-palette={parametres.palette}>
        {direct && (
          <div className="mini-direct">
            <NavigateurDirect direct={direct} compact questionEnAttente={autorisation !== null || suiteProposee || godmodeAttente} surMasquer={masquerDirect} />
          </div>
        )}
        <button
          type="button"
          className="barre-mini"
          aria-label="Ouvrir MarexGen"
          title="Ouvrir MarexGen"
          onClick={() => void app.DefinirMode('compact')}
        >
          <span className="mini-robot" aria-hidden="true">◉</span>
          <span className={`voyant-compact mini-${etatMini}`} role="status" aria-label={libelleMini} />
          <span className="mini-texte">{messageParler || derniereNotif || libelleMini}</span>
          {etatParler === 'ecoute' && (
            <span className="barre-parler-niveau" aria-hidden="true">
              <span style={{ width: `${Math.round(niveauMicro * 100)}%` }} />
            </span>
          )}
          {notifsMini > 0 && (
            <span className="mini-compteur" aria-label={`${notifsMini} notification(s)`}>
              {notifsMini}
            </span>
          )}
        </button>
        {etatParler !== 'repos' && (
          <button type="button" className="mini-croix-parler"
            aria-label="Annuler l’écoute" onClick={annulerParler}>✕</button>
        )}
      </div>
    )
  }

  const avis = creerAvis({ ...tour, ...pages, ...etats, ...reponses, ...effets, ...actions, ...fichiersHook, ...voix, ...affichage })
  const { avisHaut, avisMilieu, avisRappels, avisRecherches, banniereAlertes } = avis
  const discussions = vraiesDiscussions(sessions)
  const attendReponse = autorisation !== null || suiteProposee || godmodeAttente
  const derniere = vide ? discussions[0] : sessions.find((x) => x.id === sessionActive)
  const aReprendre: DiscussionAReprendre | null = vide && !derniere ? null : {
    titre: derniere?.titre || (vide ? 'Nouvelle session' : 'Discussion en cours'),
    etat: attendReponse ? 'SAM attend ta réponse'
      : enTour ? 'SAM y travaille'
        : vide ? `Dernière discussion, ${groupeDe(derniere?.['modifié'] ?? '').toLowerCase()}` : 'Discussion en cours',
  }
  const lancerNouvelle = () => {
    // Lot 17-bis : « + » quitte une page pleine ; les autres panneaux, eux,
    // ne changent pas.
    if (pagePleine) allerAuChat()
    else setPile([])
    nouvelleSession()
  }
  const allerSession = (id: string) => {
    if (pagePleine) allerAuChat()
    else setPile([])
    // Déjà ouverte derrière la page : on y revient, sans la recharger
    // pendant que SAM y travaille.
    if (!pagePleine || vide || id !== sessionActive) ouvrirSession(id)
  }
  // Clé à molette ou réflexion ouverte, fenêtre étroite : la liste cède la
  // place et « Parler à SAM » ouvre le tiroir.
  const listePossible = !compact && !listeSansPlace && !reglagesOuverts && colonneRaisonnement === null
  const listeVisible = listePossible && !listeRepliee && !pagePleine

  // Micro sans Hex : droit à l'onglet qui l'installe.
  const ouvrirReglagesMicro = () => {
    demanderOnglet('dictee', 'toi')
    ouvrirSectionParametres('dictee')
  }

  return (
    <div
      className={`ecran-chat mp-theme${colonneRaisonnement !== null ? ' avec-raisonnement' : reglagesOuverts ? ' avec-reglages' : ''}${compact ? ' compact' : ''}${etroit && !compact ? ' etroit' : ''}${listeVisible ? ' avec-liste' : ''}`}
      data-theme={parametres.theme}
      data-palette={parametres.palette}
      style={{
        ['--zoom-compact' as string]: String(zoom / 100),
        ['--zoom-texte' as string]: String(zoomTexte / 100),
      }}
    >
      <Sidebar
          sessions={sessions}
          resumeNouveau={resumeNouveau}
          humeur={humeurRobot}
          sessionActive={sessionActive}
          pageActive={pageMenu}
          surPage={(page) => {
            ouvrirPage(page)
          }}
          surPanneau={(cible) => {
            ouvrirPanneauMenu(cible)
          }}
          retardAgenda={nombreRetardAgenda(rappels, new Date(), retardsAgenda)}
          surNouvelleSession={lancerNouvelle}
          surOuvrirSession={allerSession}
          surDemanderSuppression={(id) => {
            if (pagePleine) ouvrirVolet(null) // la question se pose dans le chat
            demanderSuppression(id)
          }}
          surRenommerSession={renommerSession}
          modeleActif={nomAlias(aliasActif)}
          relance={relance}
          surDeconnexion={async () => {
            arreterVoix()
            await app.Deconnecter() // §7.6 : oublie le mot de passe retenu
            surDeconnexion()        // retour à l'écran de connexion
          }}
          surActualiser={() => app.actualiser()}
          nouveautesActu={actuEnAttente && panneau !== 'actualites'
            ? compterNouvelles(actuEtat.articles, actuEnAttente.articles)
            : actuEtat.nouveautes}
          attenteReponse={pagePleine && attendReponse}
          nonLusPoint={agents.nonLusTotal > 0 && (!listeVisible || agents.nonLusCaches)}
          nonLusTotal={agents.nonLusTotal}
          majPrete={etatMaj.pastille}
          modulesEteints={modulesEteints}
          surListe={listePossible ? () => {
            if (pagePleine) {
              allerAuChat()
              replierListe(false)
            } else replierListe(!listeRepliee)
          } : pagePleine ? () => allerAuChat() : undefined}
        />
      {listeVisible && (
        <ColonneDiscussions
          sessions={discussions}
          sessionActive={sessionActive}
          largeur={largeurListe}
          surLargeur={changerLargeurListe}
          surReplier={() => replierListe(true)}
          surNouvelle={lancerNouvelle}
          surOuvrir={allerSession}
          surSupprimer={demanderSuppression}
          surRenommer={renommerSession}
          surNonLusCaches={agents.setNonLusCaches}
        />
      )}
      <main
        className={`zone-chat${vide ? ' accueil-vide' : ' en-conversation'}${parametres.fond_halo === false ? ' fond-uni' : ''}${pagePleine ? ' page-pleine-affichee' : ''}${panneau === 'actualites' ? ' page-actualites-affichee' : ''}`}
        ref={zoneChatRef}
      >
        {retourVisible && (
          <div className="barre-retour">
            <button type="button" onClick={reculer} title="Alt + flèche gauche">
              <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1"
                strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M20 12H5M11 5.5 4.5 12l6.5 6.5" />
              </svg>
              Retour {RETOUR_VERS[pageDe(pile[pile.length - 1] ?? null)] ?? ''}
            </button>
          </div>
        )}
        {/* Lot 17-bis : page pleine affichée (Actualités, Mon PC) =
            chat monté derrière, caché et inerte (texte, fichiers,
            position, réponse en cours conservés ; le flux continue).
            Rien du chat n'apparaît. */}
        <div
          className={`chat-contenu${vide ? ' accueil-vide' : ''}${pagePleine ? ' chat-masque' : ''}`}
          ref={contenuChatRef}
          inert={pagePleine}
          aria-hidden={pagePleine || undefined}
        >
        <Fond />
        {zoomMontre > 0 && <span className="zoom-montre" role="status">Texte {zoomTexte} %</span>}
        {!enVitrine && avisHaut}
        {compact ? (
          <div className="barre-compacte">
            <span
              className={`voyant-compact${enTour ? ' actif' : ''}`}
              role="status"
              aria-label={enTour ? 'MarexGen écrit' : 'MarexGen au repos'}
            />
            <button
              type="button"
              aria-label="Réduire le texte"
              title="Réduire le texte (Ctrl + molette)"
              disabled={zoom <= ZOOM_MIN}
              onClick={() => changerZoom(zoom - 10)}
            >
              A−
            </button>
            <span className="zoom-valeur" aria-label="Zoom">{zoom}%</span>
            <button
              type="button"
              aria-label="Agrandir le texte"
              title="Agrandir le texte (Ctrl + molette)"
              disabled={zoom >= ZOOM_MAX}
              onClick={() => changerZoom(zoom + 10)}
            >
              A+
            </button>
            <input
              type="range"
              className="jauge-opacite"
              min={30}
              max={100}
              step={5}
              value={opacite}
              aria-label="Opacité"
              title={`Opacité ${opacite} %`}
              onChange={(e) => {
                const v = Number(e.target.value)
                surOpacite?.(v)
                void app.DefinirOpacite(v)
              }}
            />
            <button type="button" aria-label="Agrandir" title="Fenêtre complète" onClick={() => void app.BasculerCompact(false)}>
              ⤢
            </button>
            <button type="button" aria-label="Arrêter" title="Arrêter l’agent" onClick={arreter} disabled={!enTour}>
              ■
            </button>
            <button type="button" aria-label="Réduire" title="Ranger dans l’icône" onClick={() => void app.CacherFenetre()}>
              —
            </button>
          </div>
        ) : (
          <button
            type="button"
            className="bouton-mode-compact"
            onClick={() => void app.BasculerCompact(true)}
          >
            Mode compact
          </button>
        )}
        {!enVitrine && avisMilieu}
        {agents.avisAgents}
        {vide ? (
          <Accueil
            humeur={humeurRobot}
            prenom={parametres.prenom_accueil ?? ''}
            modulesEteints={modulesEteints}
            surRaccourci={(texte) => {
              setTexteSaisi(texte)
              window.requestAnimationFrame(() => {
                const champ = zoneChatRef.current?.querySelector('.champ-message-saisie') as HTMLTextAreaElement | null
                champ?.focus()
                try { champ?.setSelectionRange(texte.length, texte.length) } catch { /* input */ }
              })
            }}
          />
        ) : (
          <Conversation
            etat={etat}
            envoyer={envoyer}
            enTour={enTour}
            surChoix={surChoix}
            choixActifs={parametres.choix_actifs ?? true}
            choixBloques={autorisation !== null || suiteProposee || godmodeAttente}
            surRelancer={surChoix}
            lignesApercu={parametres.lignes_apercu ?? 3}
            direct={direct}
            compact={compact}
            surMasquerDirect={masquerDirect}
            fichiersConnus={fichiersConnus}
            surApercuFichier={ouvrirApercu}
            surOuvrirAvec={ouvrirAvecFichier}
            surAfficherDossier={afficherFichierDossier}
            vlcDispo={vlcDispo}
            lectureAuto={lectureAuto}
            voixEtat={voixEtat}
            surLireVoix={lireReponse}
            surPauseVoix={pauseVoix}
            surReprendreVoix={reprendreVoix}
            surArreterVoix={arreterVoix}
            metaOuverte={parametres.meta_ouverte === true}
            surBasculerMeta={() => changerParametre('meta_ouverte', !(parametres.meta_ouverte === true))}
            reactions={reactions}
            surNoterReponse={noterReponse}
            notesClasseur={notesClasseur.filter((g) => !g.session || !sessionActive || g.session === sessionActive)}
            surOuvrirClasseur={ouvrirFicheClasseur}
            surAnnulerNote={annulerNoteClasseur}
            raisonnements={raisonnements}
            metas={metas}
            surOuvrirRaisonnement={(cle) => {
              colonneAuto.current = false
              suiviRaisonnement.current = true
              setColonneRaisonnement(cle)
            }}
            surOuvrirSection={ouvrirSectionParametres}
            blocsAgents={agents.blocsAgents}
            surRepondreMaintenantAgents={agents.repondreMaintenantAgents}
            surArreterAgents={agents.arreterAgents}
          />
        )}
        {vide && !enVitrine && avisRecherches}
        {etapesReportees.map((e) => (
          <div key={e.id} className="carte-reportee">
            <p className="carte-reportee-texte">
              {e.phrase || 'Une étape attend ton accord.'}
            </p>
            {e.effets.length > 1 && (
              <ul className="volet-effets">
                {e.effets.map((effet, i) => (
                  <li key={`${effet.genre}-${i}`}>
                    <span>{effet.phrase}</span>
                    {effet.cibles.length > 0 && (
                      <ul className="volet-cibles">
                        {effet.cibles.map((cible) => (
                          <li key={cible}><code>{cible}</code></li>
                        ))}
                      </ul>
                    )}
                  </li>
                ))}
              </ul>
            )}
            <div className="volet-boutons">
              <button
                type="button"
                className="bouton-continuer"
                onClick={() => {
                  setEtapesReportees((avant) => avant.filter((x) => x.id !== e.id))
                  void app.ReprendreEtape(e.id)
                }}
              >
                Reprendre
              </button>
              <button
                type="button"
                onClick={() =>
                  setEtapesReportees((avant) => avant.filter((x) => x.id !== e.id))}
              >
                Laisser
              </button>
            </div>
          </div>
        ))}
        {panneau !== null && panneau !== 'parametres' && !pagePleine &&
          panneau !== 'memoire' && panneau !== 'contexte' && panneau !== 'corpus' &&
          panneau !== 'agenda' && panneau !== 'taches' && panneau !== 'rappels' && panneau !== 'notes' && (
          <aside
            className="panneau"
            role="dialog"
            aria-label={TITRES[panneau]}
            style={{ width: largeurPanneau }}
          >
            <PoigneeRedim
              label="Redimensionner le panneau"
              largeur={largeurPanneau}
              min={260}
              max={640}
              sens={-1}
              cote="gauche"
              surLargeur={changerLargeurPanneau}
            />
            <div className="panneau-entete">
              <h2>{TITRES[panneau]}</h2>
              <button type="button" onClick={reculer} aria-label="Fermer le panneau">
                ✕
              </button>
            </div>
            {panneau === 'aide' && <Aide />}
            {panneau === 'apropos' && (
              <div className="panneau-texte">
                <p>MarexGen — Chat · Code · Build · Innovate</p>
                <p>© Marexsoft Corporation</p>
              </div>
            )}
            {(panneau === 'profil' || panneau === 'preferences') && (
              <p className="panneau-texte">Bientôt disponible.</p>
            )}
          </aside>
        )}
        {(etatParler !== 'repos' || messageParler) && (
          <div className="barre-parler" role="status" aria-label={messageParler}>
            <span>{messageParler}</span>
            {etatParler === 'ecoute' && (
              <span className="barre-parler-niveau" aria-hidden="true">
                <span style={{ width: `${Math.round(niveauMicro * 100)}%` }} />
              </span>
            )}
            {messageParler.includes('Hex est absent') && (
              <button type="button" onClick={() => ouvrirReglagesMicro()}>
                Paramètres &gt; Voix
              </button>
            )}
            <button type="button" aria-label="Annuler l’écoute" onClick={annulerParler}>✕</button>
          </div>
        )}
        {colonneRaisonnement !== null && raisonnements[colonneRaisonnement] && (
          <aside className="colonne-raisonnement" role="dialog" aria-label="Réflexion">
            <div className="colonne-raisonnement-entete">
              <h2>Réflexion</h2>
              <span>{enTour ? dureeRaisonnement
                : Math.round(raisonnements[colonneRaisonnement].duree ?? dureeRaisonnement)} s</span>
              <button type="button" aria-label="Fermer la réflexion"
                onClick={() => fermerColonneRaisonnement(true)}>✕</button>
            </div>
            <div className="colonne-raisonnement-texte" ref={zoneRaisonnementRef}
              onScroll={(e) => {
                const zone = e.currentTarget
                suiviRaisonnement.current =
                  zone.scrollHeight - zone.scrollTop - zone.clientHeight < 40
              }}>
              {raisonnements[colonneRaisonnement].texte}
            </div>
          </aside>
        )}
        {reglagesOuverts && colonneRaisonnement === null && !pagePleine && (
          <ColonneReglages
            parametres={parametres}
            samagent={samagent}
            mode={modeSam}
            modeles={modeles}
            contexte={contexte}
            enTour={enTour}
            compactage={compactage}
            session={reglagesSession}
            usage={depenses?.discussion ?? null}
            surSamagent={changerSamagent}
            surSession={(suivant) => {
              setReglagesSession(suivant)
              app.SessionReglages(suivant)
            }}
            surCompacter={compacter}
            surSecours={() => ouvrirSectionParametres('api')}
            surFermer={fermerReglages}
          />
        )}
        {panneau === 'parametres' && (
          // Limite connue (revue) : pas de focus-trap ni de retour focus —
          // OK pour ce lot (modale utilitaire, pas de saisie critique).
          <div
            className="modale-overlay"
            data-testid="modale-parametres"
            onMouseDown={(e) => {
              if (e.target === e.currentTarget) reculer()
            }}
            onKeyDown={(e) => {
              if (e.key === 'Escape') reculer()
            }}
          >
            <div
              className="modale-carte plein-ecran"
              role="dialog"
              aria-modal="true"
              aria-label={TITRES[panneau]}
              tabIndex={-1}
              ref={refCarteModale}
            >
              <div className="panneau-entete">
                {historiqueSections.length > 0 && (
                  <button
                    type="button"
                    onClick={retourSection}
                    aria-label="Retour à la section précédente"
                    title="Revenir à la section précédente"
                  >
                    ←
                  </button>
                )}
                <h2>{TITRES[panneau]}</h2>
                <button type="button" onClick={reculer} aria-label="Fermer le panneau">
                  ✕
                </button>
              </div>
              <Parametres
                parametres={parametres}
                surParametre={changerParametre}
                modeles={modeles}
                competences={competences}
                surBasculerSkill={basculerSkill}
                depenses={depenses}
                coffre={coffre}
                cache={cache}
                navigateurs={navigateurs}
                browse={browse}
                dictee={statutDictee}
                partage={partage}
                surPartager={partager}
                surArreterPartage={arreterPartage}
                section={sectionParametres}
                surSection={(section) => allerSection(section)}
                surLireDocument={ouvrirApercu}
                etatModules={etatModules}
                surEtatModules={setEtatModules}
                modulesEteints={modulesEteints}
              />
            </div>
          </div>
        )}
        {suppression && (
          <div
            className="volet-autorisation"
            role="dialog"
            aria-label={`Supprimer ${suppression.titre} ?`}
            onKeyDown={(e) => {
              if (e.key === 'Escape') setSuppression(null)
            }}
          >
            <span className="volet-texte">
              Supprimer « {suppression.titre} » ?{' '}
              {suppression.nombre === null
                ? 'Sa mémoire sera aussi effacée.'
                : suppression.nombre === 1
                  ? 'Sa mémoire (1 souvenir) sera aussi effacée.'
                  : `Sa mémoire (${suppression.nombre} souvenirs) sera aussi effacée.`}
            </span>
            <div className="volet-boutons">
              <button type="button" className="bouton-continuer" onClick={confirmerSuppression}>
                Supprimer
              </button>
              <button type="button" onClick={() => setSuppression(null)}>
                Annuler
              </button>
            </div>
          </div>
        )}
        {!enVitrine && avisRappels}
        {!pagePleine && banniereAlertes}
        {propositionDocument && panneau !== 'documents' && (
          <div className="proposition-tache" role="status">
            <span>SAM propose un texte pour ton document.</span>
            <div className="volet-boutons">
              <button
                type="button"
                className="bouton-continuer"
                onClick={() => ouvrirVolet('documents')}
              >
                Voir dans Documents
              </button>
              <button type="button" onClick={() => setPropositionDocument(null)}>
                Ignorer
              </button>
            </div>
          </div>
        )}
        {propositions.map((proposition) => (
          <div key={proposition} className="proposition-tache" role="status">
            <span>
              SAM propose une tâche : <strong>{proposition}</strong>
            </span>
            <div className="volet-boutons">
              <button
                type="button"
                className="bouton-continuer"
                onClick={() => {
                  app.AjouterTache(proposition)
                  setPropositions((liste) => liste.filter((p) => p !== proposition))
                }}
              >
                Ajouter aux tâches
              </button>
              <button
                type="button"
                onClick={() => setPropositions((liste) => liste.filter((p) => p !== proposition))}
              >
                Ignorer
              </button>
            </div>
          </div>
        ))}
        {bulleSysteme && (
          <div className="bulle-systeme bulle-alerte" role="status">
            <span>⚠️ {bulleSysteme}</span>
            <button type="button" onClick={() => setBulleSysteme(null)}>
              Fermer
            </button>
          </div>
        )}
        {erreurVoix && (
          <div className="bulle-systeme bulle-alerte erreur-voix" role="status">
            <span>{erreurVoix}</span>
            <button type="button" onClick={() => setErreurVoix(null)}>
              Fermer
            </button>
          </div>
        )}
        {!samagent.avance.compact_auto && !memoireVue && !vide
          && (contexte?.pourcentage ?? 0) >= MEMOIRE_PLEINE && (
          <div className="bandeau-memoire" role="status">
            <span>La mémoire de cette discussion est presque pleine. SAM va oublier le début.</span>
            <span>
              <button type="button" className="reglages-action" disabled={enTour || compactage === 'en-cours'} onClick={compacter}>
                {compactage === 'en-cours' ? 'Compactage…' : 'Compacter maintenant'}
              </button>{' '}
              <button type="button" className="reglages-action" onClick={() => setMemoireVue(true)}>Plus tard</button>
            </span>
          </div>
        )}
        <SaisieVivante saisie={saisie}>{(texte) => (
        <BarreSaisie
          enAccueil={vide}
          modeAgent={parametres.mode_agent ?? 'agent'}
          surModeAgent={(mode) => changerParametre('mode_agent', mode)}
          godmodeAttente={godmodeAttente}
          godmodeActif={godmodeActif}
          raisonnement={etatRaisonnement}
          surRaisonnement={() => changerSamagent(basculerReflexion(samagent, modeSam))}
          surEchap={() => {
            setGodmodeAttente(false)
            arreterVoix()
            void app.GodmodeVerrouiller()
          }}
          texte={texte}
          surTexte={setTexteSaisi}
          surEnvoyer={() => {
            const suite = envoyerMessage(texte, { collage, fichiers })
            if (suite === 'message') {
              setCollage(null)
              setFichiers([])
            }
            if (suite !== 'media') setAvisSaisie(null)
            setTexteSaisi('')
          }}
          enTour={enTour}
          surArreter={arreter}
          suiteProposee={suiteProposee}
          surContinuer={continuer}
          file={file}
          alias={aliasActif}
          surAlias={(choix) => changerSamagent({ ...samagent, [modeSam]: { ...samagent[modeSam], choix } })}
          reglagesOuverts={reglagesOuverts}
          surReglages={() => {
            if (reglagesOuverts) fermerReglages()
            else {
              setColonneRaisonnement(null)
              setReglagesOuverts(true)
            }
          }}
          webSearch={webSearch}
          surWebSearch={(actif) => changerParametre('web_defaut', actif)}
          permission={permission}
          surPermission={() => changerParametre('permission', cyclePermission(permission))}
          fichiers={fichiers}
          surFichiers={setFichiers}
          surChoisirFichiers={choisirFichiers}
          surApercuFichier={ouvrirApercu}
          surOuvrirAvec={ouvrirAvecFichier}
          surAfficherDossier={afficherFichierDossier}
          surPressePapiers={analyserPressePapiers}
          collage={collage}
          surRetirerCollage={() => setCollage(null)}
          avis={avisSaisie}
          skillsDispo={competences?.map((c) => c.nom) ?? []}
          skillsActifs={skillsActifs}
          surSkills={(skills) => changerParametre('skills_actifs', skills)}
          dicteeDispo={statutDictee?.disponible ?? false}
          dicteeEnCours={dicteeEnCours}
          debutDictee={debutDictee}
          erreurDictee={erreurDictee}
          modeAudio={parametres.mode_audio ?? 'dictee'}
          surDictee={basculerDictee}
          surMicroAbsent={() => ouvrirReglagesMicro()}
          surAnnulerDictee={annulerDictee}
          surDemarrerVocal={demarrerVocal}
          surVocal={envoyerVocal}
          surAnnulerVocal={annulerVocal}
          surErreurVocale={erreurVocale}
        />
        )}</SaisieVivante>
        {/* une demande d'autorisation passe toujours devant l'aperçu */}
        {apercu && !autorisation && (
          <Apercu
            fichier={apercu.fichier}
            images={apercu.images}
            surFermer={() => {
              arreterTousMedias()
              setApercu(null)
            }}
            surOuvrirAvec={ouvrirAvecFichier}
            surAfficherDossier={afficherFichierDossier}
            vlcDispo={vlcDispo}
            compact={compact}
          />
        )}
        {autorisation && (
          <VoletAutorisation demande={autorisation} surReponse={repondreAutorisation} />
        )}
        </div>
        {enVitrine && (
          <div className="page-accueil">
            <PageAccueil
              prenom={parametres.prenom_accueil ?? ''}
              reprise={aReprendre}
              agenda={!modulesEteints.includes('agenda')}
              documents={!modulesEteints.includes('documents')}
              resume={sessions.find((x) => x.resume)}
              nouveautes={modulesEteints.includes('actualites') ? 0 : actuEtat.nouveautes}
              etatPC={modulesEteints.includes('monpc') ? null : monpcEtat}
              version={`${taches.length}-${rappels.length}-${classeurVersion}`}
              memoire={memoireAccueil}
              surDemander={() => {
                ouvrirVolet(null)
                if (!vide) nouvelleSession()
              }}
              surReprendre={() => {
                ouvrirVolet(null)
                if (vide && derniere) ouvrirSession(derniere.id)
              }}
              surResumes={() => ouvrirVolet('resumes')}
              surAgenda={() => ouvrirVolet('agenda')}
              surActualites={() => ouvrirVolet('actualites')}
              surFiche={ouvrirFicheClasseur}
              surMonPC={() => ouvrirVolet('monpc')}
              surCreer={(type) => {
                setDemandeDocument({ cle: Date.now(), type })
                ouvrirVolet('documents')
              }}
              surDocuments={() => ouvrirVolet('documents')}
              surDocument={(document) => {
                setDemandeDocument({ cle: Date.now(), type: String(document.type ?? ''), document })
                ouvrirVolet('documents')
              }}
            >
              {avisHaut}
              {avisMilieu}
              {avisRappels}
              {avisRecherches}
            </PageAccueil>
          </div>
        )}
        {/* Lot 17-bis : la page Actualités prend toute la place du chat,
            bord à bord à droite de la barre latérale — ni cadre, ni
            ombre, ni fermeture. Retour par la barre latérale seulement
            (Accueil, une session, « + ») ; un autre panneau ou
            Paramètres quitte aussi la page. Montée une fois, elle reste
            cachée derrière le chat pour retrouver onglet et position. */}
        {actuMontee && (
          <div
            className={`page-actualites${panneau === 'actualites' ? '' : ' page-masquee'}`}
            inert={panneau !== 'actualites'}
            aria-hidden={panneau !== 'actualites' || undefined}
          >
            <Gel visible={panneau === 'actualites'}>
            <Actualites
              etat={actuEtat}
              nouvelles={actuEnAttente ? compterNouvelles(actuEtat.articles, actuEnAttente.articles) : 0}
              resumeBloque={enTour || autorisation !== null || suiteProposee || godmodeAttente}
              visible={panneau === 'actualites'}
              surAfficherNouvelles={() => {
                if (!actuEnAttente) return
                actuEtatRef.current = { ...actuEnAttente, nouveautes: 0 }
                setActuEtat({ ...actuEnAttente, nouveautes: 0 })
                setActuEnAttente(null)
                void app.ActualitesMarquerVues().catch(() => undefined)
              }}
              surResumer={(article: ArticleActu) => {
                // Correction 13 : même chemin bloqué que les choix
                // (tour, autorisation, suite, Godmode) — le texte ne
                // part jamais comme mot de passe.
                if (enTour || autorisation !== null || suiteProposee || godmodeAttente) return
                ouvrirVolet(null)
                surChoix(texteResume(article))
              }}
              surActualiser={() => {
                app
                  .ActualitesActualiser()
                  .then((parti) => {
                    if (parti) setActuEtat((avant) => ({ ...avant, enCours: true }))
                  })
                  .catch(() => undefined)
              }}
              surOuvrirParametres={() => ouvrirSectionParametres('actualites')}
              ouvrirLiensSignal={ouvrirLiensSignal}
            />
            </Gel>
          </div>
        )}
        {pagePleine && banniereAlertes}
        {/* Lot 18-4 B : Mémoire page entière, hors de chat-contenu
            comme l'Agenda (sinon la page est inerte) ; volet en compact. */}
        {memoireMontee && (
          <Gel visible={panneau === 'memoire' || panneau === 'contexte' || panneau === 'corpus'}>
          <PanneauOnglets
            titre="Mémoire"
            visible={panneau === 'memoire' || panneau === 'contexte' || panneau === 'corpus'}
            actif={ongletMemoire}
            surOnglet={(cle) => ouvrirVolet(cle as OngletMemoire)}
            surFermer={reculer}
            pleine={!compact}
            style={compact ? { width: largeurPanneau } : undefined}
            avantEntete={compact ? (
            <PoigneeRedim
              label="Redimensionner le panneau"
              largeur={largeurPanneau}
              min={260}
              max={640}
              sens={-1}
              cote="gauche"
              surLargeur={changerLargeurPanneau}
            />
            ) : undefined}
            onglets={[
              { cle: 'memoire', icone: 'idee', nom: 'Mémoire', contenu: (
                <Memoire
                  items={memoire}
                  surMemoriser={memoriser}
                  surOublier={oublier}
                  ficheDemandee={ficheClasseurDemandee}
                  surFicheDemandeeConsommee={() => setFicheClasseurDemandee(null)}
                  messageLimite={limiteClasseur}
                  surFermerLimite={() => setLimiteClasseur('')}
                  version={classeurVersion}
                />
              ) },
              { cle: 'contexte', icone: 'contexte', nom: 'Contexte', contenu: (
                <Contexte info={contexte} surCompacter={compacter} />
              ) },
              { cle: 'corpus', icone: 'corpus', nom: 'Corpus', contenu: (
            <Corpus
              collectesActives={parametres.collectes_actives !== false}
              surCollectes={(oui) => changerParametre('collectes_actives', oui)}
              dossier={parametres.corpus_dossier ?? ''}
              etat={corpus}
              resultats={resultatsCorpus}
              surChoisirDossier={() => {
                void app
                  .ChoisirDossierCorpus()
                  .then((r) => {
                    if (r.erreur) {
                      const erreur = r.erreur
                      setCorpus((avant) => ({ ...(avant ?? (lireEtatCorpus({}) as EtatCorpus)), erreur }))
                    } else if (r.valeur) {
                      setResultatsCorpus(null)
                      setCorpus((avant) => (avant ? { ...avant, enCours: true, aJour: false, erreur: '' } : avant))
                      changerParametre('corpus_dossier', r.valeur)
                    }
                  })
                  .catch((e: unknown) => {
                    const erreur = e instanceof Error ? e.message : 'sélecteur de dossier indisponible'
                    setCorpus((avant) => ({ ...(avant ?? (lireEtatCorpus({}) as EtatCorpus)), erreur }))
                  })
              }}
              surRevenirDefaut={() => {
                setResultatsCorpus(null)
                setCorpus((avant) => (avant ? { ...avant, aJour: false, enCours: true, erreur: '' } : avant))
                changerParametre('corpus_dossier', '')
              }}
              surOuvrirDossier={() => {
                const chemin = corpus?.dossier || parametres.corpus_dossier || ''
                if (!chemin) return
                void app.OuvrirDossierCorpus(chemin).then((r) => {
                  if (r.erreur) {
                    const erreur = r.erreur
                    setCorpus((avant) => ({ ...(avant ?? (lireEtatCorpus({}) as EtatCorpus)), erreur }))
                  }
                })
              }}
              surReindexer={() => app.CorpusReindexer()}
              surChercher={(q, d) => app.CorpusChercher(q, d)}
              surEffacer={() => setResultatsCorpus(null)}
            />
              ) },
            ]}
          />
          </Gel>
        )}
        {/* Lot 18-4 A : l'Agenda, page pleine montée une fois. */}
        {agendaMontee && (
          <Gel visible={panneau === 'agenda' || panneau === 'taches' || panneau === 'rappels' || panneau === 'notes'}>
          <PanneauOnglets
            titre="Agenda"
            visible={panneau === 'agenda' || panneau === 'taches' || panneau === 'rappels' || panneau === 'notes'}
            actif={ongletAgenda}
            surOnglet={(cle) => ouvrirVolet(cle as OngletAgenda)}
            surFermer={reculer}
            pleine={!compact}
            nouveau={{ nom: 'Rendez-vous', surClic: () => {
              setDemandeAgenda({ cle: Date.now(), visite: { titre: '', type_rdv: 'autre' } })
              ouvrirVolet('agenda')
            } }}
            style={compact ? { width: largeurPanneau } : undefined}
            onglets={[
              { cle: 'agenda', icone: 'semaine', nom: 'Agenda', contenu: (
              <Agenda
                demandeExterne={demandeAgenda}
                surOuvrirDocument={(type, donnees) => {
                  setDemandeDocument({ cle: Date.now(), type, donnees })
                  ouvrirVolet('documents')
                }}
                surOuvrirBrouillon={(brouillonId) => {
                  setDemandeDocument({ cle: Date.now(), type: 'rapport', brouillonId })
                  ouvrirVolet('documents')
                }}
              />
            ) },
              { cle: 'taches', icone: 'faire', badge: taches.filter((t) => !t.fait).length, nom: 'Tâches', contenu: (
            <Taches
              taches={taches}
              resumeMatin={parametres.resume_matin !== false}
              surAjouter={(texte, date) => date
                ? app.AjouterTacheAvecDate(texte, date)
                : app.AjouterTache(texte)}
              surDate={(id, date) => app.DefinirDateTache(id, date)}
              surBasculer={(id) => app.BasculerTache(id)}
              surSupprimer={(id) => app.SupprimerTache(id)}
              surResumeMatin={(actif) => changerParametre('resume_matin', actif)}
              surLancerResume={() => app.LancerResumeMatin()}
            />
              ) },
              { cle: 'rappels', icone: 'alertes', badge: nombreRetardAgenda(rappels), retard: true, nom: 'Rappels', contenu: (
            <Rappels
              rappels={rappels}
              raccourci={raccourci.valeur}
              erreurRaccourci={raccourci.erreur}
              surAjouter={(quand, texte) => app.AjouterRappel(quand, texte)}
              surSupprimer={(id) => app.SupprimerRappel(id)}
              surRaccourci={(texte) => {
                lireBinding(() => app.DefinirRaccourci(texte))
                  .then((r) => setRaccourci({ valeur: r?.valeur ?? '', erreur: r?.erreur ?? '' }))
                  .catch((e: unknown) =>
                    setRaccourci((avant) => ({
                      ...avant,
                      erreur: e instanceof Error ? e.message : 'raccourci impossible',
                    })),
                  )
              }}
            />
              ) },
              { cle: 'notes', icone: 'notes', nom: 'Notes', contenu: <Notes /> },
            ]}
          />
          </Gel>
        )}
        {/* Lot 16A : la page « Mon PC », même mécanique qu'Actualités
            (pleine place, montée une fois puis cachée derrière le
            chat ; retour Accueil / session / « + » / autre panneau /
            Paramètres). */}
        {documentsMontee && (
          <div
            className={`page-documents${panneau === 'documents' ? '' : ' page-masquee'}`}
            inert={panneau !== 'documents'}
            aria-hidden={panneau !== 'documents' || undefined}
          >
            <Gel visible={panneau === 'documents'}>
            <Documents
              visible={panneau === 'documents'}
              surLireDocument={ouvrirApercu}
              surOuvrirAvec={ouvrirAvecFichier}
              surAfficherDossier={afficherFichierDossier}
              surDemanderSam={(texte, rester) => {
                if (enTour || autorisation !== null || suiteProposee || godmodeAttente) return false
                if (!rester) ouvrirVolet(null)
                setReponseSam('')
                envoyerMessage(texte)
                return true
              }}
              etatSam={{
                occupe: enTour,
                // Accord, suite ou Godmode : la décision se prend dans le chat.
                accord: autorisation !== null || suiteProposee || godmodeAttente,
                reponse: reponseSam,
                surVoir: () => ouvrirVolet(null),
              }}
              demandeExterne={demandeDocument}
              surMettreAgenda={(visite) => {
                setDemandeAgenda({ cle: Date.now(), visite })
                ouvrirVolet('agenda')
              }}
              propositionSam={propositionDocument}
              surPropositionSamTraitee={() => setPropositionDocument(null)}
            />
            </Gel>
          </div>
        )}
        {monpcMontee && (
          <div
            className={`page-monpc${panneau === 'monpc' ? '' : ' page-masquee'}`}
            inert={panneau !== 'monpc'}
            aria-hidden={panneau !== 'monpc' || undefined}
          >
            <Gel visible={panneau === 'monpc'}>
            <MonPC
              etat={monpcEtat}
              demandeBloquee={enTour || autorisation !== null || suiteProposee || godmodeAttente}
              visible={panneau === 'monpc'}
              surVerifier={verifierMonPC}
              surDemander={demanderMonPC}
              surIgnorerConseil={ignorerConseilMonPC}
            />
            </Gel>
          </div>
        )}
        {panneau === 'resumes' && (
          <div className="page-resumes">
            <ResumesMatin
              sessions={sessions}
              resume={resumePage}
              chargement={resumeChargement}
              erreur={resumeErreur}
              resumeNouveau={resumeNouveau}
              modulesEteints={modulesEteints}
              bloque={enTour || autorisation !== null || suiteProposee || godmodeAttente}
              surChoisir={demanderResume}
              surRefaire={() => {
                if (enTour || autorisation !== null || suiteProposee || godmodeAttente) return
                setResumeDemande(true)
                app.LancerResumeMatin()
              }}
              enPreparation={resumeDemande}
              surParler={(id) => {
                if (!id) return
                ouvrirSession(id)
                ouvrirVolet(null)
              }}
              surEcouter={(id, texte) => {
                if (texte) lireReponse(id, texte)
              }}
              surOuvrirAgenda={() => ouvrirVolet('agenda')}
              surOuvrirTaches={() => ouvrirVolet('taches')}
              surOuvrirMonPC={() => ouvrirVolet('monpc')}
            />
          </div>
        )}
      </main>
      {/* Lot 16C : bulle de présence, montée une fois, hors de la
          zone inerte des pages pleines (visible aussi sur
          Actualités / Mon PC), sous les modales et les volets
          d'autorisation. Pas en mode mini : la barre y est trop
          petite, Go n'y envoie rien d'utile. */}
      <PresenceBulle />
    </div>
  )
}
