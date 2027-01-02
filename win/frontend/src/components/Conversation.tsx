// Rendu de la conversation (spec §4.2 + §5.4, lot 11c rendu propre) : blocs
// du réducteur dans AutoFollow. Messages figés en markdown riche
// (react-markdown + remark-gfm + coloration maison code-couleur). Lot 16A :
// le bloc vivant rend le même markdown, throttlé à 5 fois/s (re-parser à
// ~20 deltas/s ferait janker) : même rendu pendant l'écriture, sans saut
// au gel. Lot 11c : bulle à droite pour
// l'utilisateur, réponse SAM sans bulle, appels repliables (code/sortie, en-tête
// corpus), ligne TÂCHE PROPOSÉE masquée à l'affichage, liens → navigateur
// par défaut, cartes ```carte, actions Copier/Relancer sous les réponses.
import { createContext, memo, useCallback, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { flushSync } from 'react-dom'
import AutoFollow, { type ApiDefilement } from '../scrollback/AutoFollow'
import MesDemandes, { libellesDemandes } from './MesDemandes'
import { formaterMeta, type Bloc, type EtatScrollback, type EvenementScrollback, type MetaCarte, type MetaTour } from '../scrollback/reducteur'
import { libelleMessageUtilisateur, masquerPropositions } from '../taches'
import { masquerPropositionDocument } from '../documents'
import { extraireChoix, masquerChoix } from '../choix'
import { carteDocumentDe, carteFichierDe, carteFichierEnAttente, carteFichierModifieDe, carteFichierVisibleModifieDe, carteModifierFichierDe, carteOuvrirFichierDe, carteYoutubeDe, estCarteVoix, estCarteYoutube, estImage, extraireBlocFichiers, type Fichier } from '../pieces'
import { estMedia } from '../media'
import CarteFichier from './CarteFichier'
import CarteDocument from './CarteDocument'
import { CarteFichierModifie, CarteFichierVisibleModifie, CarteModifierFichier, CarteOuvrirFichier } from './CarteModification'
import { CarteAgenda } from './CarteAgenda'
import { numeroPropositionAgenda } from '../agenda'
import CarteYoutube from './CarteYoutube'
import LecteurMedia from './LecteurMedia'
import { ImagesMessage, PieceFichier } from './FichierCarte'
import { app } from '../wails'
import { Carte, ContexteCartes, fichesCarte } from './Cartes'
import { carteValide, decouperCartes, masquerLigneSources } from '../reponse'
import { carteAideDe } from '../outils'
import { carteModuleEteintDe } from '../modules'
import { LECTURE_DIRECTE, texteALire, type EtatVoix } from '../voix'
export { masquerLigneSources } from '../reponse'
import { decouperEtapes, estPhraseDeTravail, ListeEtapes, NonVerifie, RangeeSources, SourcesReponse, siteDe, sourcesDesEtapes, texteSansEtapes, type Etape, type SourceConsultee } from './Etapes'
import { markdownPartage } from '../partage'
import NavigateurDirect, { type DirectEtat } from './NavigateurDirect'
import { nettoyerCopieCode } from '../code-montre'
import { rehypeCodeCouleur } from '../code-couleur'
import {
  INTERVALLE_RENDU, Journal, Span, nouveauSuivi, rehypeApparition, reprendreSuivi,
  useRevelation,
} from '../apparition'
import CodeBloc from './CodeBloc'
import type { GroupeNotesClasseur } from '../classeur'
import type { BlocAgents as BlocAgentsDonnees } from '../agents'
import BlocAgents from './BlocAgents'

interface ConversationProps {
  etat: EtatScrollback
  envoyer: (evenement: EvenementScrollback) => void
  enTour: boolean
  // Lot 14e : réponses en un clic (boutons sous la dernière réponse).
  surChoix?: (texte: string) => void
  choixActifs?: boolean
  choixBloques?: boolean
  surRelancer?: (question: string) => void
  lignesApercu?: number
  // Lot 14c : navigateur en direct (état éphémère du tour, jamais persisté).
  direct?: DirectEtat | null
  compact?: boolean
  surMasquerDirect?: () => void
  // Lot 14j-1 : pièces jointes des messages utilisateur (identifiants Go).
  fichiersConnus?: Record<string, Fichier>
  surApercuFichier?: (f: Fichier, images?: Fichier[]) => void
  surOuvrirAvec?: (f: Fichier) => void
  surAfficherDossier?: (f: Fichier) => void
  vlcDispo?: boolean
  lectureAuto?: boolean
  voixEtat?: EtatVoix
  surLireVoix?: (id: string, texte: string) => void
  surPauseVoix?: () => void
  surReprendreVoix?: () => void
  surArreterVoix?: () => void
  metaOuverte?: boolean
  surBasculerMeta?: () => void
  reactions?: Record<string, 1 | -1>
  surNoterReponse?: (id: string, valeur: number) => void
  raisonnements?: Record<string, { texte: string; duree?: number }>
  metas?: Record<string, MetaTour> // discussion rouverte : données gardées par réponse
  surOuvrirRaisonnement?: (cle: string) => void
  // Lot 19-2 : carte « outil manquant » / « recherche sans clé » de SAM,
  // bouton vers Paramètres > Outils ou Paramètres > Recherche web.
  surOuvrirSection?: (section: 'outils' | 'recherche') => void
  // Lot 19-20 : notes du classeur prises après la dernière réponse.
  notesClasseur?: GroupeNotesClasseur[]
  surOuvrirClasseur?: (cle: string) => void
  surAnnulerNote?: (noteId: string) => void
  // Lot 19-51 : blocs des agents de cette discussion, à leur place.
  blocsAgents?: BlocAgentsDonnees[]
  surRepondreMaintenantAgents?: (groupeId: string) => void
  surArreterAgents?: (groupeId: string) => void
}

function texteDe(noeud: unknown): string {
  if (typeof noeud === 'string' || typeof noeud === 'number') return String(noeud)
  if (Array.isArray(noeud)) return noeud.map(texteDe).join('')
  if (
    noeud !== null &&
    typeof noeud === 'object' &&
    'props' in (noeud as Record<string, unknown>) &&
    typeof (noeud as { props?: { children?: unknown } }).props === 'object'
  ) {
    return texteDe((noeud as { props: { children?: unknown } }).props.children)
  }
  return ''
}

// ── code en bloc : langue + Copier ; ```carte → carte riche ─────────────────
// Lot 17-bis : le markdown ne dit pas si un bloc vient d'une fence ~~~
// (code à montrer) ou ``` (code exécuté). Ce plugin remark le retrouve par
// la position du nœud dans le texte source et pose la classe code-montre :
// PreCode affiche alors un vrai bloc avec Copier, jamais replié comme du
// code exécuté, même en python/bash/powershell.
interface NoeudMd {
  type?: string
  lang?: string | null
  position?: { start?: { offset?: number } }
  data?: { hProperties?: Record<string, unknown> }
  children?: NoeudMd[]
}

function remarkBlocsMontres(source: string) {
  return (arbre: NoeudMd) => {
    const visiter = (noeud: NoeudMd) => {
      const debut = noeud.position?.start?.offset
      if (noeud.type === 'code' && debut !== undefined) {
        let i = debut
        while (i < source.length && /[ \t>]/.test(source[i] ?? '')) i += 1
        if (source[i] === '~') {
          // Garder language-xxx à côté de code-montre : sans elle,
          // l'étiquette du langage est vide et la coloration
          // (code-couleur) ne colore plus le bloc figé.
          const langue = noeud.lang?.trim()
          noeud.data = {
            ...(noeud.data ?? {}),
            hProperties: {
              ...(noeud.data?.hProperties ?? {}),
              className: [
                ...(langue ? [`language-${langue}`] : []),
                'code-montre',
              ],
            },
          }
        }
      }
      noeud.children?.forEach(visiter)
    }
    visiter(arbre)
  }
}

const LANGUES_EXECUTABLES = new Set([
  'python', 'py', 'shell', 'bash', 'sh', 'powershell', 'ps1', 'cmd',
  'javascript', 'js', 'node', 'typescript', 'ts', 'ruby', 'php', 'applescript',
])

// Lot 16A : pendant l'écriture, un bloc de code n'est jamais replié
// (on voit ce qui s'écrit) ; le repli vaut pour le rendu figé.
const ContexteEcriture = createContext(false)

function PreCode({ children }: { children?: ReactNode }) {
  const enEcriture = useContext(ContexteEcriture)
  const enfant = Array.isArray(children) ? children[0] : children
  const props =
    enfant !== null && typeof enfant === 'object' && 'props' in enfant
      ? ((enfant as { props: Record<string, unknown> }).props ?? {})
      : {}
  const classe = Array.isArray(props.className)
    ? props.className.join(' ')
    : typeof props.className === 'string'
      ? props.className
      : ''
  const langue = /language-([\w-]+)/.exec(classe)?.[1] ?? ''
  const montre = classe.split(/\s+/).includes('code-montre')
  const source = nettoyerCopieCode(texteDe(children).replace(/\n$/, ''))
  if (langue === 'carte' && carteValide(source)) return <Carte source={source} />
  // JSON invalide / type inconnu : bloc de code normal, jamais d'erreur.
  if (!montre && LANGUES_EXECUTABLES.has(langue.toLowerCase())) {
    return <CodeExecutable source={source} langue={langue} />
  }
  return (
    <CodeBloc source={source} etiquette={langue} montre={montre} enEcriture={enEcriture}>
      {children}
    </CodeBloc>
  )
}

// Code exécuté (lot 11c-bis) : appel repliable, replié une fois la réponse
// figée (ce composant ne vit que dans le rendu figé). Déplié : même bloc
// coloré et même règle de repli que partout (lot 16A), Copier complet.
// État local : le memo du bloc figé ne bloque pas le bascule au clic.
function CodeExecutable({ source, langue }: { source: string; langue: string }) {
  const [ouvert, setOuvert] = useState(false)
  const lignes = source.split('\n').length
  return (
    <div className="bloc-appel">
      <button
        type="button"
        className="appel-entete"
        aria-expanded={ouvert}
        onClick={() => setOuvert((o) => !o)}
      >
        <span aria-hidden="true">{ouvert ? '▾' : '▸'}</span> Code exécuté ({lignes} lignes)
      </button>
      {ouvert && <CodeBloc source={source} etiquette={langue} langue={langue} />}
    </div>
  )
}

function LienExterne({ href, children }: { href?: string; children?: ReactNode }) {
  return (
    <a
      href={href}
      onClick={(e) => {
        e.preventDefault() // jamais dans la WebView : elle quitterait MarexGen
        if (href) void app.OuvrirLien(href)
      }}
    >
      {children}
    </a>
  )
}

function ImageReponse({ src, alt }: { src?: string; alt?: string }) {
  const [pleine, setPleine] = useState(false)
  const [echec, setEchec] = useState(false)
  if (echec || !src || !/^https:\/\//.test(src)) return null
  return (
    <img
      className={pleine ? 'image-reponse pleine' : 'image-reponse'}
      src={src}
      alt={alt ?? ''}
      loading="lazy"
      title={pleine ? 'Réduire' : 'Taille réelle'}
      onClick={() => setPleine((p) => !p)}
      onError={() => setEchec(true)}
    />
  )
}

// Nombres alignés à droite dans les tableaux : cellule dont le texte est un
// nombre (avec espaces, virgule, %, €…) → classe .nombre.
function estNombre(texte: string): boolean {
  return /^[+-]?[\d\s.,]+(%|€|\$|FCFA)?$/.test(texte.trim()) && /\d/.test(texte)
}
function Cellule({ children, entete }: { children?: ReactNode; entete?: boolean }) {
  const classe = estNombre(texteDe(children)) ? 'nombre' : undefined
  return entete ? <th className={classe}>{children}</th> : <td className={classe}>{children}</td>
}

const COMPOSANTS_MD = {
  span: Span,
  pre: PreCode,
  a: LienExterne,
  img: ImageReponse,
  table: ({ children }: { children?: ReactNode }) => (
    <div className="tableau-defilant">
      <table>{children}</table>
    </div>
  ),
  th: ({ children }: { children?: ReactNode }) => <Cellule entete>{children}</Cellule>,
  td: ({ children }: { children?: ReactNode }) => <Cellule>{children}</Cellule>,
}

// Lot 19-35 : même rendu Markdown que les réponses du chat, sans
// animation ni carte interactive, pour la page « Résumés du matin ».
export function MarkdownChat({ contenu }: { contenu: string }) {
  return (
    <ReactMarkdown
      remarkPlugins={[remarkGfm, [remarkBlocsMontres, contenu]]}
      rehypePlugins={[rehypeCodeCouleur]}
      components={COMPOSANTS_MD}
    >
      {contenu}
    </ReactMarkdown>
  )
}

// ── messages ─────────────────────────────────────────────────────────────────
// Segments d'une réponse (texte markdown / cartes), même rendu figé et
// pendant l'écriture (lot 16A) : seule différence, une carte incomplète
// pendant l'écriture dit « en préparation » et le code n'est pas replié.
interface SegmentsProps {
  contenu: string
  masquerSources?: boolean
  enEcriture?: boolean
  fichiersConnus?: Record<string, Fichier>
  surApercuFichier?: (f: Fichier, images?: Fichier[]) => void
  surOuvrirAvec?: (f: Fichier) => void
  surAfficherDossier?: (f: Fichier) => void
  vlcDispo?: boolean
  lectureAuto?: boolean
  compact?: boolean
  // Lot 18-3 A : bouton Modifier de la carte « Modifier ce fichier ? ».
  surChoix?: (texte: string) => void
  surOuvrirSection?: (section: 'outils' | 'recherche') => void
  // Lot 19-26 : heures d'apparition des mots, pendant l'écriture seulement.
  journal?: Journal | null
  // Lot 19-57 : cartes de la réponse — finie ou en cours d'écriture,
  // meta.cartes du tour, rang de la première fiche « choix » et rang de
  // la première fiche de ce texte dans la réponse.
  cartesFini?: boolean
  metaCartes?: MetaCarte[]
  rangPremierChoix?: number
  rangDepartFiches?: number
}

// Lot 19-2 : carte d'aide de SAM — un outil manque, ou la clé de
// recherche. Le texte de SAM dit la phrase ; la carte ne fait qu'ouvrir
// la bonne page des Paramètres, elle n'installe et ne lance rien.
function CarteAide({ source, surOuvrirSection }: {
  source: string
  surOuvrirSection?: (section: 'outils' | 'recherche') => void
}) {
  const aide = carteAideDe(source)
  if (!aide) return null
  if (aide.genre === 'recherche-sans-cle') {
    return (
      <div className="carte carte-aide">
        <div className="carte-titre">Recherche web</div>
        <p>Il manque la clé de recherche pour chercher sur internet.</p>
        <button type="button" onClick={() => surOuvrirSection?.('recherche')}>
          Ouvrir Paramètres &gt; Recherche web
        </button>
      </div>
    )
  }
  return (
    <div className="carte carte-aide">
      <div className="carte-titre">{aide.outil.nom}</div>
      <p>Il manque {aide.outil.nom}, qui sert à {aide.outil.usage}.</p>
      <button type="button" onClick={() => surOuvrirSection?.('outils')}>
        Ouvrir Paramètres &gt; Outils
      </button>
    </div>
  )
}

// Lot 19-6 : carte « module éteint » de SAM, même forme que la carte
// outil-manquant. Le texte de SAM dit la phrase ; le bouton Allumer est
// le clic de l'utilisateur (SAM n'allume rien lui-même).
function CarteModuleEteint({ source }: { source: string }) {
  const carte = carteModuleEteintDe(source)
  const [etat, setEtat] = useState<'eteint' | 'encours' | 'allume' | 'erreur'>('eteint')
  if (!carte) return null
  const allumer = () => {
    setEtat('encours')
    void app
      .ModuleDefinir(carte.module, true)
      .then((r) => {
        const module = r.modules.find((m) => m.id === carte.module)
        setEtat(!r.erreur && module?.allume ? 'allume' : 'erreur')
      })
      .catch(() => setEtat('erreur'))
  }
  return (
    <div className="carte carte-aide">
      <div className="carte-titre">{carte.nom}</div>
      <p>Le module {carte.nom} est éteint.</p>
      {etat === 'allume' ? (
        <p role="status">
          {carte.module === 'chromium'
            ? 'Chromium se télécharge : suis la barre dans Paramètres > Modules.'
            : `Module ${carte.nom} allumé. Redemande-moi.`}
        </p>
      ) : (
        <button type="button" disabled={etat === 'encours'} onClick={allumer}>
          {etat === 'encours' ? 'J’allume…' : 'Allumer'}
        </button>
      )}
      {etat === 'erreur' && (
        <p role="alert">Je n'ai pas pu l'allumer. Essaie dans Paramètres &gt; Modules.</p>
      )}
    </div>
  )
}

const SegmentsAssistant = memo(function SegmentsAssistant({
  contenu,
  masquerSources = false,
  enEcriture = false,
  fichiersConnus,
  surApercuFichier,
  surOuvrirAvec,
  surAfficherDossier,
  vlcDispo = false,
  lectureAuto = false,
  compact = false,
  surChoix,
  surOuvrirSection,
  journal = null,
  cartesFini,
  metaCartes,
  rangPremierChoix,
  rangDepartFiches = 0,
}: SegmentsProps) {
  const maintenant = Date.now()
  let lu = 0
  const placer = (texte: string): number => {
    const place = contenu.indexOf(texte, lu)
    if (place < 0) return lu
    lu = place + texte.length
    return place
  }
  // Lot 19-57 : les cartes savent si la réponse est finie (photo, logo
  // et preuve seulement alors), la meta du tour, et le rang du premier
  // « choix ». Valeur stable : le memo des réponses figées tient.
  const fini = cartesFini ?? !enEcriture
  const contexteCartes = useMemo(
    () => ({ fini, meta: metaCartes, rangPremierChoix }),
    [fini, metaCartes, rangPremierChoix],
  )
  const segments = decouperCartes(contenu)
  // Rang de la première fiche de chaque segment dans la réponse.
  const rangs: number[] = []
  let rang = rangDepartFiches
  for (const segment of segments) {
    rangs.push(rang)
    if (segment.genre === 'carte') rang += fichesCarte(segment.contenu)?.length ?? 0
  }
  const rendreSegment = (segment: (typeof segments)[number], i: number) => (
        segment.genre === 'carte' ? (
          masquerSources && /"type"\s*:\s*"sources"/.test(segment.contenu) ? null :
          estCarteVoix(segment.contenu) ? null :
          carteAideDe(segment.contenu) ? (
            <CarteAide key={i} source={segment.contenu} surOuvrirSection={surOuvrirSection} />
          ) : carteModuleEteintDe(segment.contenu) ? (
            <CarteModuleEteint key={i} source={segment.contenu} />
          ) : numeroPropositionAgenda(segment.contenu) ? (
            <CarteAgenda key={i} source={segment.contenu} />
          ) : carteModifierFichierDe(segment.contenu) ? (
            <CarteModifierFichier
              key={i}
              source={segment.contenu}
              surChoix={surChoix}
            />
          ) : carteFichierVisibleModifieDe(segment.contenu) ? (
            <CarteFichierVisibleModifie key={i} source={segment.contenu} />
          ) : carteOuvrirFichierDe(segment.contenu) ? (
            <CarteOuvrirFichier key={i} source={segment.contenu} />
          ) : carteFichierModifieDe(segment.contenu) ? (
            <CarteFichierModifie
              key={i}
              source={segment.contenu}
              enAttente={enEcriture || undefined}
              fichiersConnus={fichiersConnus}
              surApercuFichier={surApercuFichier}
              surOuvrirAvec={surOuvrirAvec}
              surAfficherDossier={surAfficherDossier}
            />
          ) : carteDocumentDe(segment.contenu) ? (
            <CarteDocument
              key={i}
              source={segment.contenu}
              enAttente={enEcriture || undefined}
              fichiersConnus={fichiersConnus}
              surApercuFichier={surApercuFichier}
              surOuvrirAvec={surOuvrirAvec}
              surAfficherDossier={surAfficherDossier}
            />
          ) : carteFichierDe(segment.contenu) ? (
            <CarteFichier
              key={i}
              source={segment.contenu}
              enAttente={enEcriture || undefined}
              autoLire={enEcriture ? undefined : lectureAuto}
              vlcDispo={vlcDispo}
              compact={compact}
              fichiersConnus={fichiersConnus}
              surApercuFichier={surApercuFichier}
              surOuvrirAvec={surOuvrirAvec}
              surAfficherDossier={surAfficherDossier}
            />
          ) : carteYoutubeDe(segment.contenu) ? (
            <CarteYoutube
              key={i}
              info={carteYoutubeDe(segment.contenu)!}
              autoLire={enEcriture ? false : lectureAuto}
              compact={compact}
            />
          ) : estCarteYoutube(segment.contenu) ? null :
          carteValide(segment.contenu) ? (
            <Carte key={i} source={segment.contenu} groupe rangDepart={rangs[i]} />
          ) : enEcriture ? (
            <span key={i} className="carte-en-preparation">Carte en préparation…</span>
          ) : (
            <CodeBloc key={i} source={segment.contenu} etiquette="json" langue="json" />
          )
        ) : segment.genre === 'carte-en-cours' ? (
          estCarteVoix(segment.contenu) ? null :
          carteFichierEnAttente(segment.contenu) ? (
            <CarteFichier
              key={i}
              source={segment.contenu}
              enAttente
              fichiersConnus={fichiersConnus}
              surApercuFichier={surApercuFichier}
              surOuvrirAvec={surOuvrirAvec}
              surAfficherDossier={surAfficherDossier}
            />
          ) : (
            <p key={i} className="carte-en-preparation">Carte en préparation…</p>
          )
        ) : (
          <ReactMarkdown
            key={i}
            remarkPlugins={[remarkGfm, [remarkBlocsMontres, segment.contenu]]}
            rehypePlugins={journal
              ? [rehypeCodeCouleur, rehypeApparition(journal, placer(segment.contenu), maintenant)]
              : [rehypeCodeCouleur]}
            components={COMPOSANTS_MD}
          >
            {segment.contenu}
          </ReactMarkdown>
        )
  )
  // Lot 19-57 : les fiches à la suite partagent une grille (deux
  // colonnes seulement si chacune garde 300 px, voir cartes.css). Le
  // groupe garde la clé de sa première fiche : quand la suivante
  // arrive pendant l'écriture, la première ne se remonte pas.
  const noeuds: ReactNode[] = []
  let groupeFiches: ReactNode[] | null = null
  let groupeCle = ''
  const fermerGroupe = () => {
    if (groupeFiches) {
      noeuds.push(
        <div key={groupeCle} className="carte-liste">{groupeFiches}</div>,
      )
      groupeFiches = null
    }
  }
  segments.forEach((segment, i) => {
    if (segment.genre === 'carte' && fichesCarte(segment.contenu)) {
      if (!groupeFiches) {
        groupeFiches = []
        groupeCle = `fiches-${i}`
      }
      groupeFiches.push(rendreSegment(segment, i))
    } else {
      fermerGroupe()
      noeuds.push(rendreSegment(segment, i))
    }
  })
  fermerGroupe()
  return (
    <ContexteEcriture.Provider value={enEcriture}>
      <ContexteCartes.Provider value={contexteCartes}>
        {noeuds}
      </ContexteCartes.Provider>
    </ContexteEcriture.Provider>
  )
})

const BlocAssistantFige = memo(function BlocAssistantFige({
  contenu,
  masquerSources = false,
  fraiche = false,
  ...reste
}: SegmentsProps & { fraiche?: boolean }) {
  const affiche = masquerPropositionDocument(masquerPropositions(
    masquerSources ? masquerLigneSources(contenu) : contenu))
  const [suivi] = useState(() => reprendreSuivi(affiche, fraiche))
  const { visible, enCours, journal } = useRevelation(affiche, suivi)
  return (
    <div className={`bloc-message bloc-assistant${enCours ? ' en-revelation' : ''}`}>
      <SegmentsAssistant
        contenu={visible}
        journal={journal}
        enEcriture={enCours}
        masquerSources={masquerSources}
        {...reste}
      />
    </div>
  )
})

// Lot 16A : pendant l'écriture, même markdown que le figé mais re-rendu
// au plus 5 fois par seconde (200 ms), bloc en cours seulement : les
// deltas (~20/s) ne re-parsent ni ne recolorent à chaque fois, et le
// gel ne fait pas sauter la mise en page.
function useTexteThrottle(texte: string, delai = INTERVALLE_RENDU): string {
  const [affiche, setAffiche] = useState(texte)
  const dernier = useRef(0)
  const minuteur = useRef<number | null>(null)
  const enAttente = useRef(texte)
  useEffect(() => {
    enAttente.current = texte
    const maintenant = Date.now()
    const ecoule = maintenant - dernier.current
    if (ecoule >= delai) {
      dernier.current = maintenant
      setAffiche(texte)
    } else if (minuteur.current === null) {
      minuteur.current = window.setTimeout(() => {
        minuteur.current = null
        dernier.current = Date.now()
        setAffiche(enAttente.current)
      }, delai - ecoule)
    }
  }, [texte, delai])
  useEffect(() => () => {
    if (minuteur.current !== null) window.clearTimeout(minuteur.current)
  }, [])
  return affiche
}

function TexteVivant({ texte, masquerSources = false, ...reste }: Omit<SegmentsProps, 'contenu'> & { texte: string }) {
  const brut = useTexteThrottle(texte)
  const affiche = masquerSources ? masquerLigneSources(brut) : brut
  const [suivi] = useState(() => nouveauSuivi(affiche))
  const { visible, enCours, journal } = useRevelation(affiche, suivi)
  return (
    <div className={`bloc-message bloc-assistant bloc-vivant${enCours ? ' en-revelation' : ''}`}>
      <SegmentsAssistant
        contenu={visible}
        journal={journal}
        masquerSources={masquerSources}
        enEcriture
        {...reste}
      />
    </div>
  )
}

// Lot 14e : réponses en un clic — boutons natifs (Tab + lecteur d'écran),
// un seul envoi même en double-clic.
function RangeeChoix({ choix, surChoix }: { choix: string[]; surChoix?: (texte: string) => void }) {
  const envoye = useRef(false)
  if (!surChoix || choix.length === 0) return null
  return (
    <div className="rangee-choix" role="group" aria-label="Réponses suggérées">
      {choix.map((texte) => (
        <button
          key={texte}
          type="button"
          className="choix-pastille"
          onClick={() => {
            if (envoye.current) return
            envoye.current = true
            surChoix(texte)
          }}
        >
          {texte}
        </button>
      ))}
    </div>
  )
}

function IconeCopie() {
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
      <rect x="9" y="9" width="12" height="12" rx="2" />
      <path d="M5 15V5a2 2 0 0 1 2-2h10" />
    </svg>
  )
}
function IconeRelance() {
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
      <path d="M21 12a9 9 0 1 1-2.64-6.36" />
      <path d="M21 3v6h-6" />
    </svg>
  )
}
function IconePouce(haut: boolean) {
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <g transform={haut ? undefined : 'rotate(180 12 12)'}>
        <path d="M7 10v11H4V10h3Z" />
        <path d="M7 11l4-7a2 2 0 0 1 3 1.7V9h4.2a2 2 0 0 1 2 2.3l-1.3 7A2 2 0 0 1 17 20H7" />
      </g>
    </svg>
  )
}
function IconeHautParleur() {
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
      <path d="M11 5 6 9H3v6h3l5 4V5Z" />
      <path d="M15.5 8.5a5 5 0 0 1 0 7" />
      <path d="M18.5 5.5a9 9 0 0 1 0 13" />
    </svg>
  )
}
function IconePause() {
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
      <path d="M8 5v14M16 5v14" />
    </svg>
  )
}
function IconeLecture() {
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" aria-hidden="true">
      <path d="M8 5l11 7-11 7V5Z" />
    </svg>
  )
}
function IconeStop() {
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
      <rect x="6" y="6" width="12" height="12" rx="2" />
    </svg>
  )
}
function IconePartage() {
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="18" cy="5" r="2.5" />
      <circle cx="6" cy="12" r="2.5" />
      <circle cx="18" cy="19" r="2.5" />
      <path d="M8.2 10.8l7.6-4.4M8.2 13.2l7.6 4.4" />
    </svg>
  )
}
function IconeDonnees() {
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
      <ellipse cx="12" cy="6" rx="7" ry="3" />
      <path d="M5 6v6c0 1.7 3.1 3 7 3s7-1.3 7-3V6" />
      <path d="M5 12v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6" />
    </svg>
  )
}

const REMARQUES_POUCE_BAS = ['Trop long', "C'est faux", 'Pas ma question', 'Pas assez précis']

// Lot 14m (correction) : clé de réaction tirée de la demande, pas du numéro
// de bloc — en direct un tour avec code fait un bloc, à la réouverture
// plusieurs ; la demande, elle, est la même des deux côtés.
function normaliserDemande(texte: string): string {
  return libelleMessageUtilisateur(texte).replace(/\s+/g, ' ').trim()
}

function empreinteDemande(cible: string): string {
  let h1 = 0xdeadbeef
  let h2 = 0x41c6ce57
  for (let i = 0; i < cible.length; i++) {
    const c = cible.charCodeAt(i)
    h1 = Math.imul(h1 ^ c, 2654435761)
    h2 = Math.imul(h2 ^ c, 1597334677)
  }
  h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909)
  h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909)
  return (h2 >>> 0).toString(16).padStart(8, '0') + (h1 >>> 0).toString(16).padStart(8, '0')
}

export function cleReactionDemande(demandes: string[], rang: number): string {
  const cible = normaliserDemande(demandes[rang] ?? '')
  const occurrence = demandes.slice(0, rang + 1)
    .filter((d) => normaliserDemande(d) === cible).length
  return `d-${empreinteDemande(cible)}-${occurrence}`
}

// Toutes les clés en UN passage : index de bloc -> clé de la dernière
// demande avant lui (mêmes clés que cleReactionDemande, comptage par Map).
export function clesReaction(blocs: Bloc[]): Map<number, string> {
  const cles = new Map<number, string>()
  const occurrences = new Map<string, number>()
  let courante: string | null = null
  for (let i = 0; i < blocs.length; i++) {
    const bloc = blocs[i] as Bloc
    if (bloc.genre === 'message' && bloc.role === 'user') {
      const cible = normaliserDemande(bloc.contenu)
      const occurrence = (occurrences.get(cible) ?? 0) + 1
      occurrences.set(cible, occurrence)
      courante = `d-${empreinteDemande(cible)}-${occurrence}`
    } else if (courante !== null) {
      cles.set(i, courante)
    }
  }
  return cles
}

function ActionsReponse({
  idVoix,
  idReaction,
  texteAffiche,
  contenu,
  question,
  derniere,
  enTour,
  relancerBloque = false,
  surRelancer,
  voixEtat,
  surLireVoix,
  surPauseVoix,
  surReprendreVoix,
  surArreterVoix,
  metaTexte,
  metaOuverte = false,
  surBasculerMeta,
  reaction = 0,
  surNoterReponse,
  sources,
}: {
  idVoix: string
  idReaction: string
  texteAffiche: string
  contenu: string
  question: string
  derniere: boolean
  enTour: boolean
  relancerBloque?: boolean
  surRelancer?: (question: string) => void
  voixEtat?: EtatVoix
  surLireVoix?: (id: string, texte: string) => void
  surPauseVoix?: () => void
  surReprendreVoix?: () => void
  surArreterVoix?: () => void
  metaTexte?: string | null
  metaOuverte?: boolean
  surBasculerMeta?: () => void
  reaction?: 1 | -1 | 0
  surNoterReponse?: (id: string, valeur: number) => void
  sources?: SourceConsultee[]
}) {
  const texteLu = useMemo(() => texteALire(texteAffiche), [texteAffiche])
  const enLecture = !!voixEtat && voixEtat.etat !== 'arret' &&
    (voixEtat.id === idVoix || (derniere && voixEtat.id === LECTURE_DIRECTE))
  const enPause = enLecture && voixEtat?.etat === 'pause'
  const [menuPartage, setMenuPartage] = useState(false)
  const [avisPartage, setAvisPartage] = useState<string | null>(null)
  const zonePartage = useRef<HTMLDivElement>(null)
  const markdown = useMemo(
    () => (menuPartage ? markdownPartage(question, texteAffiche, sources ?? []) : ''),
    [menuPartage, question, texteAffiche, sources],
  )
  useEffect(() => {
    if (!menuPartage) return
    const dehors = (e: MouseEvent) => {
      if (!zonePartage.current?.contains(e.target as Node)) setMenuPartage(false)
    }
    const clavier = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      e.preventDefault()
      e.stopPropagation()
      setMenuPartage(false)
    }
    document.addEventListener('mousedown', dehors)
    document.addEventListener('keydown', clavier, true)
    return () => {
      document.removeEventListener('mousedown', dehors)
      document.removeEventListener('keydown', clavier, true)
    }
  }, [menuPartage])
  const copierReponse = () => {
    void navigator.clipboard?.writeText(nettoyerCopieCode(masquerChoix(contenu))).then(() => {
      setAvisPartage('Copié')
      setTimeout(() => setAvisPartage(null), 1500)
    })
  }
  const copierPartage = () => {
    void navigator.clipboard?.writeText(markdown).then(() => {
      setMenuPartage(false)
      setAvisPartage('Copié')
      setTimeout(() => setAvisPartage(null), 1500)
    })
  }
  const enregistrerPartage = () => {
    setMenuPartage(false)
    void Promise.resolve().then(() => app.EnregistrerPartage(markdown, question)).then((r) => {
      if (r?.erreur) setAvisPartage(r.erreur)
      else if (r?.valeur) setAvisPartage('Enregistré')
    }).catch(() => setAvisPartage('Enregistrement impossible'))
  }
  const noter = (valeur: 1 | -1) => {
    const nouvelle = reaction === valeur ? 0 : valeur
    surNoterReponse?.(idReaction, nouvelle)
  }
  return (
    <>
      <div className={`actions-reponse${derniere ? ' toujours' : ''}`}>
        <button type="button" aria-label="Copier la réponse" title="Copier la réponse" onClick={copierReponse}>
          <IconeCopie />
        </button>
        {question && surRelancer && (
          <button
            type="button"
            aria-label="Relancer"
            title="Relancer (nouveau tour, même question)"
            disabled={enTour || relancerBloque}
            onClick={() => surRelancer(question)}
          >
            <IconeRelance />
          </button>
        )}
        <button
          type="button"
          className={reaction === 1 ? 'actif' : undefined}
          aria-label="Pouce haut"
          title="Bonne réponse"
          aria-pressed={reaction === 1}
          onClick={() => noter(1)}
        >
          {IconePouce(true)}
        </button>
        <button
          type="button"
          className={reaction === -1 ? 'actif' : undefined}
          aria-label="Pouce bas"
          title="Réponse à améliorer"
          aria-pressed={reaction === -1}
          onClick={() => noter(-1)}
        >
          {IconePouce(false)}
        </button>
        {texteLu && !enLecture && (
          <button
            type="button"
            aria-label="Écouter"
            title="Écouter la réponse"
            onClick={() => surLireVoix?.(idVoix, texteLu)}
          >
            <IconeHautParleur />
          </button>
        )}
        {enLecture && !enPause && (
          <button type="button" aria-label="Pause" title="Mettre la lecture en pause" onClick={() => surPauseVoix?.()}>
            <IconePause />
          </button>
        )}
        {enPause && (
          <button type="button" aria-label="Reprendre" title="Reprendre la lecture" onClick={() => surReprendreVoix?.()}>
            <IconeLecture />
          </button>
        )}
        {enLecture && (
          <button type="button" aria-label="Arrêter" title="Arrêter la lecture" onClick={() => surArreterVoix?.()}>
            <IconeStop />
          </button>
        )}
        <div className="zone-partage" ref={zonePartage}>
          <button
            type="button"
            aria-label="Partager"
            title="Partager"
            aria-haspopup="menu"
            aria-expanded={menuPartage}
            onClick={() => setMenuPartage((o) => !o)}
          >
            <IconePartage />
          </button>
          {menuPartage && (
            <div className="menu-partage" role="menu" aria-label="Partager">
              <button type="button" role="menuitem" onClick={copierPartage}>
                Copier la demande et la réponse
              </button>
              <button type="button" role="menuitem" onClick={enregistrerPartage}>
                Enregistrer en fichier
              </button>
            </div>
          )}
        </div>
        {metaTexte && (
          <button
            type="button"
            aria-label="Données"
            title={metaTexte}
            aria-expanded={metaOuverte}
            onClick={() => surBasculerMeta?.()}
          >
            <IconeDonnees />
          </button>
        )}
        {avisPartage && <span className="avis-partage" role="status">{avisPartage}</span>}
      </div>
      {derniere && reaction === -1 && question && surRelancer && (
        <div className="raisons-pouce-bas" role="group" aria-label="Pourquoi cette réponse ne convient pas">
          {REMARQUES_POUCE_BAS.map((raison) => (
            <button
              key={raison}
              type="button"
              disabled={enTour || relancerBloque}
              onClick={() => surRelancer(`${question}\n\n${raison}`)}
            >
              {raison}
            </button>
          ))}
        </div>
      )}
    </>
  )
}

// Lot 14j-1 : bulle utilisateur — le bloc technique [Fichiers joints …] exact
// en fin de message est masqué et remplacé par les vignettes/cartes ; le
// contenu stocké (Copier, Relancer, session) reste intact.
function BulleUtilisateur({
  contenu,
  fichiersConnus,
  surApercuFichier,
  surOuvrirAvec,
  surAfficherDossier,
  vlcDispo = false,
  compact = false,
}: {
  contenu: string
  fichiersConnus?: Record<string, Fichier>
  surApercuFichier?: (f: Fichier, images?: Fichier[]) => void
  surOuvrirAvec?: (f: Fichier) => void
  surAfficherDossier?: (f: Fichier) => void
  vlcDispo?: boolean
  compact?: boolean
}) {
  const extrait = extraireBlocFichiers(contenu)
  if (!extrait) return <div className="bulle-utilisateur">{contenu}</div>
  const fichiers = extrait.fichiers.map((f) => {
    const connu = f.chemin ? fichiersConnus?.[f.chemin] : undefined
    return {
      ...f,
      id: connu?.id ?? f.id,
      taille: connu?.taille ?? f.taille,
      executable: connu?.executable ?? f.executable,
      dossier: connu?.dossier ?? f.dossier,
      erreur: connu?.erreur,
    }
  })
  const images = fichiers.filter((f) => !f.dossier && estImage(f.nom))
  const autres = fichiers.filter((f) => f.dossier || !estImage(f.nom))
  return (
    <div className="bulle-utilisateur bulle-fichiers">
      {extrait.texte.trim() && <div className="bulle-texte">{extrait.texte}</div>}
      {images.length > 0 && (
        <ImagesMessage
          images={images}
          surApercu={surApercuFichier}
          surOuvrirAvec={surOuvrirAvec}
          surAfficherDossier={surAfficherDossier}
        />
      )}
      {autres.length > 0 && (
        <div className="fichiers-message">
          {autres.map((f, i) => (
            estMedia(f.nom) && !f.dossier ? (
              <LecteurMedia
                key={`${f.chemin ?? f.nom}-${i}`}
                fichier={f}
                vlcDispo={vlcDispo}
                compact={compact}
                surOuvrirAvec={surOuvrirAvec}
                surAfficherDossier={surAfficherDossier}
              />
            ) : (
              <PieceFichier
                key={`${f.chemin ?? f.nom}-${i}`}
                fichier={f}
                variante="message"
                surApercu={(x) => surApercuFichier?.(x)}
                surOuvrirAvec={surOuvrirAvec}
                surAfficherDossier={surAfficherDossier}
              />
            )
          ))}
        </div>
      )}
    </div>
  )
}

function classeActivite(bloc: Bloc): string {
  if (bloc.id.startsWith('statut-')) return 'bloc-statut'
  if (bloc.id.startsWith('erreur-')) return 'bloc-erreur'
  if (bloc.id.startsWith('refus-')) return 'bloc-refus'
  if (bloc.id.startsWith('crash-')) return 'bloc-crash'
  if (bloc.id.startsWith('relais-')) return 'bloc-relais'
  return 'bloc-suite'
}

// Lot 19-57 : les fiches d'une réponse, dans l'ordre — rang de la
// première fiche « choix » (-1 si aucune, seule la première compte) et
// rang de départ de chaque texte. Même découpage que l'écran : une
// carte citée dans un bloc de code ne compte pas.
export function rangsFiches(textes: string[]): {
  rangPremierChoix: number
  departs: number[]
} {
  let rang = 0
  let rangPremierChoix = -1
  const departs: number[] = []
  for (const texte of textes) {
    departs.push(rang)
    if (!texte.includes(':::carte')) continue
    for (const segment of decouperCartes(texte)) {
      if (segment.genre !== 'carte') continue
      for (const fiche of fichesCarte(segment.contenu) ?? []) {
        if (fiche.choix === true && rangPremierChoix < 0) rangPremierChoix = rang
        rang += 1
      }
    }
  }
  return { rangPremierChoix, departs }
}

// Une longue discussion n'affiche d'abord que sa fin : 200 échanges mis en
// page d'un coup figeaient l'écran près d'une seconde. Le reste vient en
// remontant, sans déplacer ce qu'on lit.
const ITEMS_PAR_PAGE = 30

export default function Conversation({
  etat,
  envoyer,
  enTour,
  surChoix: surChoixActuel,
  choixActifs = true,
  choixBloques = false,
  surRelancer,
  lignesApercu = 3,
  direct = null,
  compact = false,
  surMasquerDirect,
  fichiersConnus,
  surApercuFichier,
  surOuvrirAvec,
  surAfficherDossier,
  vlcDispo = false,
  lectureAuto = false,
  voixEtat,
  surLireVoix,
  surPauseVoix,
  surReprendreVoix,
  surArreterVoix,
  metaOuverte = false,
  surBasculerMeta,
  reactions,
  surNoterReponse,
  raisonnements,
  metas,
  surOuvrirRaisonnement,
  surOuvrirSection,
  notesClasseur,
  surOuvrirClasseur,
  surAnnulerNote,
  blocsAgents = [],
  surRepondreMaintenantAgents,
  surArreterAgents,
}: ConversationProps) {
  const blocs = etat.blocs
  // Référence stable : surChoix change à chaque début et fin de tour, et
  // toutes les réponses déjà figées se remettaient en page pour rien.
  const surChoixRef = useRef(surChoixActuel)
  surChoixRef.current = surChoixActuel
  const surChoix = useCallback((texte: string) => surChoixRef.current?.(texte), [])
  const clesReactions = useMemo(() => clesReaction(blocs), [blocs])
  const zoneDefilement = useRef<HTMLDivElement>(null)
  const apiDefilement = useRef<ApiDefilement | null>(null)
  const [demandeSurlignee, setDemandeSurlignee] = useState<string | null>(null)
  const minuteurSurlignage = useRef<number | null>(null)
  useEffect(() => () => {
    if (minuteurSurlignage.current !== null) window.clearTimeout(minuteurSurlignage.current)
  }, [])
  const demandes = useMemo(() => libellesDemandes(blocs), [blocs])
  // Premier élément affiché. null = pas encore choisi pour cette discussion.
  const [debutChoisi, setDebut] = useState<number | null>(null)
  const surAllerDemande = useCallback((id: string, _index: number, dernier: boolean) => {
    const zone = zoneDefilement.current
    if (!zone) return
    const chercher = () => Array.from(zone.querySelectorAll<HTMLElement>('[data-demande-id]'))
      .find((n) => n.dataset.demandeId === id)
    let cible = chercher()
    if (!cible) {
      flushSync(() => setDebut(0))
      cible = chercher()
    }
    if (!cible) return
    const dejaEnBas = apiDefilement.current?.estAuBas() ?? true
    if (!(dernier && dejaEnBas)) envoyer({ type: 'utilisateurRemonte' })
    const y = cible.getBoundingClientRect().top - zone.getBoundingClientRect().top + zone.scrollTop - 8
    apiDefilement.current?.defilerVers(y)
    setDemandeSurlignee(id)
    if (minuteurSurlignage.current !== null) window.clearTimeout(minuteurSurlignage.current)
    minuteurSurlignage.current = window.setTimeout(() => {
      setDemandeSurlignee(null)
      minuteurSurlignage.current = null
    }, 1000)
  }, [envoyer])
  const dernierAssistant = blocs.map((b) => b.genre === 'message' && b.role !== 'user').lastIndexOf(true)

  // Groupes assistant + sorties (lot 11d) : étapes reconstruites, sorties
  // rattachées à la dernière étape ouverte.
  type Groupe = { cle: string; messages: Bloc[]; sorties: Bloc[]; debut: number; fin: number; meta?: Bloc }
  type Item = { genre: 'bloc'; bloc: Bloc; index: number }
    | { genre: 'groupe'; groupe: Groupe }
    | { genre: 'agents'; bloc: BlocAgentsDonnees }
  const items: Item[] = []
  for (let i = 0; i < blocs.length; i++) {
    const bloc = blocs[i] as Bloc
    const estAssistant = bloc.genre === 'message' && bloc.role !== 'user'
    const estSortie = bloc.id.startsWith('sortie-')
    if (estAssistant || estSortie) {
      let dernier = items[items.length - 1]
      // Lot 14c : une sortie console tardive après un refus appartient au
      // groupe d'avant le refus (une seule ligne « 1 étape »).
      if (estSortie && dernier?.genre === 'bloc' && dernier.bloc.id.startsWith('refus-')) {
        let j = items.length - 1
        while (j >= 0) {
          const it = items[j]
          if (it?.genre === 'bloc' && it.bloc.id.startsWith('refus-')) {
            j -= 1
            continue
          }
          break
        }
        const avant = items[j]
        if (avant?.genre === 'groupe') {
          avant.groupe.sorties.push(bloc)
          avant.groupe.fin = i
          dernier = avant
        }
      }
      if (dernier?.genre === 'groupe') {
        if (estAssistant) dernier.groupe.messages.push(bloc)
        else dernier.groupe.sorties.push(bloc)
        dernier.groupe.fin = i
      } else {
        items.push({
          genre: 'groupe',
          groupe: {
            cle: bloc.id,
            messages: estAssistant ? [bloc] : [],
            sorties: estSortie ? [bloc] : [],
            debut: i,
            fin: i,
          },
        })
      }
    } else if (bloc.genre === 'meta' && items.length > 0 &&
               items[items.length - 1]?.genre === 'groupe') {
      const dernierGroupe = items[items.length - 1] as { genre: 'groupe'; groupe: Groupe }
      if (!dernierGroupe.groupe.meta) {
        dernierGroupe.groupe.meta = bloc
        continue
      }
      items.push({ genre: 'bloc', bloc, index: i })
    } else {
      items.push({ genre: 'bloc', bloc, index: i })
    }
  }

  // Lot 19-51 : chaque bloc d'agents reste à sa place — ancre
  // apres_messages (messages de la discussion au lancement, système
  // compris) convertie en rang d'items affichés.
  if (blocsAgents.length > 0) {
    const poids = (item: Item): number => item.genre === 'groupe'
      ? item.groupe.messages.length + item.groupe.sorties.length
      : item.genre === 'bloc' && item.bloc.genre !== 'meta' ? 1 : 0
    const tries = [...blocsAgents].sort((a, b) =>
      (a.apres_messages ?? Number.MAX_SAFE_INTEGER) - (b.apres_messages ?? Number.MAX_SAFE_INTEGER)
      || (a.lance_le ?? 0) - (b.lance_le ?? 0))
    for (const blocAgents of tries) {
      const cible = blocAgents.apres_messages === null
        ? Number.MAX_SAFE_INTEGER
        : Math.max(0, blocAgents.apres_messages - 1)
      let cumul = 0
      let rang = items.length
      for (let i = 0; i < items.length; i++) {
        const item = items[i] as Item
        if (item.genre === 'agents') continue
        cumul += poids(item)
        if (cumul >= cible) {
          rang = i + 1
          break
        }
      }
      items.splice(rang, 0, { genre: 'agents', bloc: blocAgents })
    }
  }

  // Autre discussion (ou discussion raccourcie) : on repart de la fin.
  const premier = blocs[0]
  const cleDiscussion = premier ? `${premier.id}|${premier.contenu.slice(0, 200)}` : ''
  const suivi = useRef({ cle: '', nombre: 0, debut: 0 })
  if (suivi.current.cle !== cleDiscussion || items.length < suivi.current.nombre) {
    suivi.current = { cle: cleDiscussion, nombre: items.length,
      debut: Math.max(0, items.length - ITEMS_PAR_PAGE) }
  } else {
    suivi.current.nombre = items.length
    if (debutChoisi !== null) suivi.current.debut = Math.min(suivi.current.debut, debutChoisi)
  }
  const debut = suivi.current.debut
  useEffect(() => { setDebut(null) }, [cleDiscussion])
  const hauteurAvant = useRef<{ hauteur: number; haut: number } | null>(null)
  const voirAvant = useCallback(() => {
    const zone = zoneDefilement.current
    if (zone) hauteurAvant.current = { hauteur: zone.scrollHeight, haut: zone.scrollTop }
    setDebut(Math.max(0, suivi.current.debut - ITEMS_PAR_PAGE))
  }, [])
  useLayoutEffect(() => {
    const zone = zoneDefilement.current
    const avant = hauteurAvant.current
    hauteurAvant.current = null
    if (zone && avant) zone.scrollTop = zone.scrollHeight - avant.hauteur + avant.haut
  }, [debut])
  useEffect(() => {
    const zone = zoneDefilement.current
    if (!zone || debut === 0) return
    const surDefilement = () => { if (zone.scrollTop < 300) voirAvant() }
    zone.addEventListener('scroll', surDefilement, { passive: true })
    return () => zone.removeEventListener('scroll', surDefilement)
  }, [debut, voirAvant])

  // Dernier méta, pas dernier bloc : un statut peut arriver après l'arrêt.
  const dernierArrete = [...blocs].reverse().find((b) => b.genre === 'meta')?.arrete === true
  // Dernière réponse = dernier groupe assistant, sans message de l'utilisateur après
  // (le méta de fin de tour qui suit ne compte pas).
  const dernierGroupeRang = items.map((it) => it.genre).lastIndexOf('groupe')

  // La réponse vient d'arriver (et non une discussion qu'on rouvre).
  const tour = useRef({ actif: enTour, fin: 0 })
  if (tour.current.actif && !enTour) tour.current.fin = Date.now()
  tour.current.actif = enTour
  const tourRecent = enTour || Date.now() - tour.current.fin < 1500

  const rendreGroupe = (groupe: Groupe, estDernierGroupe: boolean) => {
    const vivant = groupe.messages.some((m) => !m.fige) || groupe.sorties.some((b) => !b.fige)
    const etapes: Etape[] = []
    const textes: string[] = []
    type SegmentRendu = { genre: 'texte'; contenu: string; idx: number } | { genre: 'etape'; etape: Etape }
    const segments: SegmentRendu[] = []
    for (const message of groupe.messages) {
      for (const segment of decouperEtapes(masquerChoix(message.contenu, { flux: !message.fige }))) {
        if (segment.genre === 'etape') {
          const etape = { ...segment.etape }
          etapes.push(etape)
          segments.push({ genre: 'etape', etape })
        } else if (segment.contenu.trim()) {
          const idx = textes.length
          textes.push(segment.contenu)
          segments.push({ genre: 'texte', contenu: segment.contenu, idx })
        }
      }
    }
    for (const sortie of groupe.sorties) {
      const cible = etapes[etapes.length - 1]
      if (cible) {
        cible.sortie += sortie.contenu
        if (sortie.fige) cible.enCours = false
      } else {
        etapes.push({
          titre: sortie.contenu.startsWith('Résultats du corpus')
            ? 'Cherche dans tes documents'
            : 'Sortie',
          code: '',
          langue: '',
          sortie: sortie.contenu,
          enCours: !sortie.fige,
          erreur: '',
        })
      }
    }
    if (vivant && etapes.length > 0 && !etapes.some((e) => e.enCours)) {
      const derniere = etapes[etapes.length - 1] as Etape
      if (!groupe.sorties.length || groupe.sorties.some((b) => !b.fige)) derniere.enCours = true
    }
    const contenuComplet = groupe.messages.map((m) => m.contenu).join('\n')
    const question =
      [...blocs.slice(0, groupe.debut)].reverse().find((b) => b.genre === 'message' && b.role === 'user')
        ?.contenu ?? ''
    // Lot 14h : tri des phrases de travail, seulement quand la réponse est
    // figée ET non arrêtée, et seulement s'il reste du texte après la dernière
    // étape (la vraie réponse). Affichage seulement : contenu/session intacts.
    // Pied de page de CE tour seulement (absent d'une session rouverte).
    const cleReaction = clesReactions.get(groupe.debut) ?? groupe.cle
    const metaGardee = metas?.[cleReaction]
    const metaBloc = groupe.meta ?? (metaGardee
      ? { contenu: formaterMeta(metaGardee), arrete: metaGardee.arrete === true, sources: metaGardee.sources, nonVerifie: metaGardee.non_verifie, cartes: metaGardee.cartes } : null)
    const suite = blocs.slice(groupe.fin + 1)
    const tourSuivant = suite.findIndex((b) => b.genre === 'message' && b.role === 'user')
    const blocsApres = tourSuivant < 0 ? suite : suite.slice(0, tourSuivant)
    const erreurTour = blocsApres.some((b) =>
      b.id.startsWith('erreur-') || b.id.startsWith('crash-'))
    const groupeArrete = metaBloc?.arrete === true
    let textesFiges = textes
    if (!vivant && !groupeArrete) {
      const dernierEtape = segments.map((s) => s.genre).lastIndexOf('etape')
      const texteApres = dernierEtape >= 0 && segments
        .slice(dernierEtape + 1)
        .some((s) => s.genre === 'texte' && s.contenu.trim().length > 0)
      if (dernierEtape >= 0 && texteApres) {
        const deplaces = new Set<number>()
        for (let i = 0; i < segments.length; i++) {
          const segment = segments[i]
          if (!segment || segment.genre !== 'texte' || i >= dernierEtape) continue
          const suivante = segments.slice(i + 1).find((s) => s.genre === 'etape')
          if (!suivante || suivante.genre !== 'etape') continue
          const phrase = estPhraseDeTravail(segment.contenu, { suiviEtape: true, texteApres: true })
          if (!phrase) continue
          const propre = segment.contenu.trim()
          suivante.etape.phraseAvant = suivante.etape.phraseAvant
            ? `${suivante.etape.phraseAvant}\n${propre}`
            : propre
          deplaces.add(segment.idx)
        }
        if (deplaces.size > 0) textesFiges = textes.filter((_, i) => !deplaces.has(i))
      }
    }
    const estDerniere = groupe.messages.some((m) => blocs.indexOf(m) === dernierAssistant)
    const choix = extraireChoix(contenuComplet).choix
    const sourcesListe = sourcesDesEtapes(etapes)
    const sourcesAffichees = sourcesListe.length > 0
    const rangeePresente = groupe.messages.length > 0
    // Arrêté ou en erreur : ligne ↳ en entier sous la rangée, sans icône
    // Données. Refus = fin normale : repliée derrière Données.
    const metaEnEntier = groupeArrete || erreurTour
    const metaTexte = metaEnEntier ? null : (metaBloc?.contenu ?? null)
    const questionDemande = question
    const sourcesReponse = metaBloc?.sources ?? []
    const sourcesConversation = [...sourcesListe, ...sourcesReponse
      .filter((s) => siteDe(s.url))
      .map((s) => ({ ...s, domaine: siteDe(s.url) }))]
    const directIci = estDernierGroupe && direct
      ? <NavigateurDirect direct={direct} compact={compact} questionEnAttente={choixBloques} surMasquer={surMasquerDirect} />
      : null
    // Lot 19-57 : pendant l'écriture, icône seule, ni logo demandé ni
    // preuve ; à la fin du tour (groupe figé, meta arrivée ou discussion
    // rouverte), photo, logo et preuve arrivent d'un coup. Ancienne
    // discussion sans meta.cartes : pas de preuve, pas d'erreur.
    const rangs = rangsFiches(vivant ? textes : textesFiges)
    if (vivant) {
      return (
        <div key={groupe.cle} className="reponse">
          {textes.map((texte, i) => (
            <TexteVivant
              key={i}
              texte={texte}
              masquerSources={sourcesAffichees}
              fichiersConnus={fichiersConnus}
              surApercuFichier={surApercuFichier}
              surOuvrirAvec={surOuvrirAvec}
              surAfficherDossier={surAfficherDossier}
              vlcDispo={vlcDispo}
              compact={compact}
              surChoix={surChoix}
              surOuvrirSection={surOuvrirSection}
              cartesFini={false}
              rangPremierChoix={rangs.rangPremierChoix}
              rangDepartFiches={rangs.departs[i]}
            />
          ))}
          <ListeEtapes etapes={etapes} lignesApercu={lignesApercu} repliee={false} />
          <RangeeSources etapes={etapes} />
          {directIci}
        </div>
      )
    }
    return (
      <div key={groupe.cle} className="reponse">
        <ListeEtapes etapes={etapes} lignesApercu={lignesApercu} repliee={true} />
        <RangeeSources etapes={etapes} />
        {directIci}
        {raisonnements?.[cleReaction]?.texte && (
          <button type="button" className="bouton-raisonnement-reponse" data-raisonnement={cleReaction}
            onClick={() => surOuvrirRaisonnement?.(cleReaction)}>
            Réflexion{raisonnements[cleReaction]?.duree !== undefined
              ? ` · ${Math.round(raisonnements[cleReaction].duree)} s` : ''}
          </button>
        )}
        {textesFiges.map((texte, i) => (
          <BlocAssistantFige
            key={i}
            contenu={texte}
            fraiche={tourRecent && estDerniere && estDernierGroupe && i === textesFiges.length - 1}
            masquerSources={sourcesAffichees}
            fichiersConnus={fichiersConnus}
            surApercuFichier={surApercuFichier}
            surOuvrirAvec={surOuvrirAvec}
            surAfficherDossier={surAfficherDossier}
            vlcDispo={vlcDispo}
            lectureAuto={lectureAuto && estDerniere && estDernierGroupe}
            compact={compact}
            surChoix={surChoix}
            surOuvrirSection={surOuvrirSection}
            cartesFini
            metaCartes={metaBloc?.cartes}
            rangPremierChoix={rangs.rangPremierChoix}
            rangDepartFiches={rangs.departs[i]}
          />
        ))}
        {(metaBloc?.nonVerifie?.length ?? 0) > 0 && <NonVerifie valeurs={metaBloc?.nonVerifie ?? []} />}
        {sourcesReponse.length > 0 && <SourcesReponse sources={sourcesReponse} />}
        {rangeePresente && (
          <ActionsReponse
            idVoix={groupe.cle}
            idReaction={cleReaction}
            texteAffiche={texteSansEtapes(groupe.messages.map((m) => m.contenu))}
            contenu={contenuComplet}
            question={questionDemande}
            derniere={estDerniere && estDernierGroupe}
            enTour={enTour}
            relancerBloque={choixBloques}
            surRelancer={surRelancer}
            voixEtat={voixEtat}
            surLireVoix={surLireVoix}
            surPauseVoix={surPauseVoix}
            surReprendreVoix={surReprendreVoix}
            surArreterVoix={surArreterVoix}
            metaTexte={metaTexte}
            metaOuverte={metaOuverte}
            surBasculerMeta={surBasculerMeta}
            reaction={reactions?.[cleReaction] ?? 0}
            surNoterReponse={surNoterReponse}
            sources={sourcesConversation}
          />
        )}
        {estDerniere && estDernierGroupe && notesClasseur && notesClasseur.length > 0 && (
          <div className="notes-classeur-reponse">
            {notesClasseur.flatMap((groupeNotes) =>
              groupeNotes.notes.map((note) => (
                <span key={`${groupeNotes.note_id}-${note.cle}`} className="note-classeur-ligne">
                  <button
                    type="button"
                    className="note-classeur-ouvrir"
                    onClick={() => surOuvrirClasseur?.(note.cle)}
                  >
                    📝 Noté dans : {note.titre}
                  </button>
                  <button
                    type="button"
                    className="note-classeur-annuler"
                    onClick={() => surAnnulerNote?.(groupeNotes.note_id)}
                  >
                    Annuler
                  </button>
                </span>
              )),
            )}
          </div>
        )}
        {metaBloc && (metaEnEntier || !rangeePresente || metaOuverte) && (
          <div className={`bloc-meta${rangeePresente ? ' meta-ouverte' : ''}`}>{metaBloc.contenu}</div>
        )}
        {estDerniere && estDernierGroupe && !enTour && rangeePresente && (
          <p className="avis-ia">SAM est une IA et peut commettre des erreurs.</p>
        )}
        {estDerniere && estDernierGroupe && !enTour && !choixBloques && choixActifs &&
          !dernierArrete && choix.length > 0 && (
          <RangeeChoix choix={choix} surChoix={surChoix} />
        )}
      </div>
    )
  }

  return (
    <div className="conversation">
      <AutoFollow etat={etat} envoyer={envoyer} zoneRef={zoneDefilement} apiRef={apiDefilement}>
        <div className={`flux${enTour ? ' en-generation' : ''}`}>
          {debut > 0 && (
            <button type="button" className="voir-avant" onClick={voirAvant}>
              Voir les messages précédents
            </button>
          )}
          {items.slice(debut).map((item, decalage) => {
              const rang = debut + decalage
              if (item.genre === 'groupe') {
                const messageApres = items
                  .slice(rang + 1)
                  .some((it) => it.genre === 'bloc' && it.bloc.genre === 'message')
                return rendreGroupe(item.groupe, rang === dernierGroupeRang && !messageApres)
              }
              if (item.genre === 'agents') {
                return (
                  <BlocAgents
                    key={`agents-${item.bloc.groupe_id}`}
                    bloc={item.bloc}
                    surRepondreMaintenant={surRepondreMaintenantAgents}
                    surArreter={surArreterAgents}
                  />
                )
              }
              const bloc = item.bloc
              if (bloc.genre === 'message' && bloc.role === 'user') {
                return (
                  <div
                    key={bloc.id}
                    data-demande-id={bloc.id}
                    className={`bloc-utilisateur${demandeSurlignee === bloc.id ? ' demande-surlignee' : ''}`}
                  >
                    <BulleUtilisateur
                      contenu={bloc.contenu}
                      fichiersConnus={fichiersConnus}
                      surApercuFichier={surApercuFichier}
                      surOuvrirAvec={surOuvrirAvec}
                      surAfficherDossier={surAfficherDossier}
                      vlcDispo={vlcDispo}
                      compact={compact}
                    />
                  </div>
                )
              }
              if (bloc.genre === 'meta') {
                return (
                  <div key={bloc.id} className="bloc-meta">
                    {bloc.contenu}
                  </div>
                )
              }
              return (
                <div key={bloc.id} className={classeActivite(bloc)}>
                  {bloc.contenu}
                </div>
              )
            })}
        </div>
      </AutoFollow>
      <MesDemandes
        demandes={demandes}
        compact={compact}
        zoneRef={zoneDefilement}
        surAller={surAllerDemande}
      />
    </div>
  )
}
