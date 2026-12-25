// Rendu de la conversation (spec §4.2 + §5.4, lot 11c rendu propre) : blocs
// du réducteur dans AutoFollow. Messages figés en markdown riche
// (react-markdown + remark-gfm + rehype-highlight), bloc vivant en texte brut
// (re-parser à ~20 deltas/s ferait janker). Lot 11c : bulle à droite pour
// l'utilisateur, réponse SAM sans bulle, appels repliables (code/sortie, en-tête
// corpus), ligne TÂCHE PROPOSÉE masquée à l'affichage, liens → navigateur
// par défaut, cartes ```carte, actions Copier/Relancer sous les réponses.
import { memo, useMemo, useRef, useState, type ReactNode } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeHighlight from 'rehype-highlight'
import AutoFollow from '../scrollback/AutoFollow'
import type { Bloc, EtatScrollback, EvenementScrollback } from '../scrollback/reducteur'
import { masquerPropositions } from '../taches'
import { extraireChoix, masquerChoix } from '../choix'
import { carteFichierDe, carteFichierEnAttente, carteYoutubeDe, estCarteVoix, estCarteYoutube, estImage, extraireBlocFichiers, type Fichier } from '../pieces'
import { estMedia } from '../media'
import CarteFichier from './CarteFichier'
import CarteYoutube from './CarteYoutube'
import LecteurMedia from './LecteurMedia'
import { ImagesMessage, PieceFichier } from './FichierCarte'
import { app } from '../wails'
import { Carte } from './Cartes'
import { carteValide, decouperCartes, masquerLigneSources } from '../reponse'
import { LECTURE_DIRECTE, texteALire, type EtatVoix } from '../voix'
export { masquerLigneSources } from '../reponse'
import { decouperEtapes, estPhraseDeTravail, ListeEtapes, RangeeSources, sourcesDesEtapes, texteSansEtapes, type Etape } from './Etapes'
import NavigateurDirect, { type DirectEtat } from './NavigateurDirect'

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
const SEUIL_LIGNES_CODE = 12

const LANGUES_EXECUTABLES = new Set([
  'python', 'py', 'shell', 'bash', 'sh', 'powershell', 'ps1', 'cmd',
  'javascript', 'js', 'node', 'typescript', 'ts', 'ruby', 'php', 'applescript',
])

function PreCode({ children }: { children?: ReactNode }) {
  const [copie, setCopie] = useState(false)
  const [ouvert, setOuvert] = useState(false)
  const enfant = Array.isArray(children) ? children[0] : children
  const props =
    enfant !== null && typeof enfant === 'object' && 'props' in enfant
      ? ((enfant as { props: Record<string, unknown> }).props ?? {})
      : {}
  const classe = typeof props.className === 'string' ? props.className : ''
  const langue = /language-([\w-]+)/.exec(classe)?.[1] ?? ''
  const source = texteDe(children).replace(/\n$/, '')
  if (langue === 'carte' && carteValide(source)) return <Carte source={source} />
  // JSON invalide / type inconnu : bloc de code normal, jamais d'erreur.
  const lignes = source.split('\n').length
  if (LANGUES_EXECUTABLES.has(langue.toLowerCase())) {
    return <CodeExecutable source={source} lignes={lignes} />
  }
  const pliable = lignes > SEUIL_LIGNES_CODE
  return (
    <div className="code-bloc">
      <div className="code-entete">
        <span className="code-langue">{langue}</span>
        <button
          type="button"
          className="bouton-copier-code"
          aria-label="Copier le code"
          onClick={() => {
            void navigator.clipboard?.writeText(source).then(() => {
              setCopie(true)
              setTimeout(() => setCopie(false), 1500)
            })
          }}
        >
          {copie ? 'Copié' : 'Copier'}
        </button>
      </div>
      <pre className={pliable && !ouvert ? 'code-reduit' : undefined}>{children}</pre>
      {pliable && (
        <button
          type="button"
          className="bouton-code-toggle"
          onClick={() => setOuvert((o) => !o)}
          aria-expanded={ouvert}
        >
          {ouvert ? '▲ réduire' : `▼ tout afficher (${lignes} lignes)`}
        </button>
      )}
    </div>
  )
}

// Code exécuté (lot 11c-bis) : appel repliable, replié une fois la réponse
// figée (ce composant ne vit que dans le rendu figé), Copier une fois déplié.
// État local : le memo du bloc figé ne bloque pas le bascule au clic.
function CodeExecutable({ source, lignes }: { source: string; lignes: number }) {
  const [ouvert, setOuvert] = useState(false)
  const [copie, setCopie] = useState(false)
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
      {ouvert && (
        <div className="code-bloc">
          <div className="code-entete">
            <span className="code-langue" />
            <button
              type="button"
              className="bouton-copier-code"
              aria-label="Copier le code"
              onClick={() => {
                void navigator.clipboard?.writeText(source).then(() => {
                  setCopie(true)
                  setTimeout(() => setCopie(false), 1500)
                })
              }}
            >
              {copie ? 'Copié' : 'Copier'}
            </button>
          </div>
          <pre>
            <code>{source}</code>
          </pre>
        </div>
      )}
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

// ── messages ─────────────────────────────────────────────────────────────────
const BlocAssistantFige = memo(function BlocAssistantFige({
  contenu,
  masquerSources = false,
  fichiersConnus,
  surApercuFichier,
  surOuvrirAvec,
  surAfficherDossier,
  vlcDispo = false,
  lectureAuto = false,
  compact = false,
}: {
  contenu: string
  masquerSources?: boolean
  fichiersConnus?: Record<string, Fichier>
  surApercuFichier?: (f: Fichier, images?: Fichier[]) => void
  surOuvrirAvec?: (f: Fichier) => void
  surAfficherDossier?: (f: Fichier) => void
  vlcDispo?: boolean
  lectureAuto?: boolean
  compact?: boolean
}) {
  const affiche = masquerSources ? masquerLigneSources(contenu) : contenu
  return (
    <div className="bloc-message bloc-assistant">
      {decouperCartes(masquerPropositions(affiche)).map((segment, i) =>
        segment.genre === 'carte' ? (
          masquerSources && /"type"\s*:\s*"sources"/.test(segment.contenu) ? null :
          estCarteVoix(segment.contenu) ? null :
          carteFichierDe(segment.contenu) ? (
            <CarteFichier
              key={i}
              source={segment.contenu}
              autoLire={lectureAuto}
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
              autoLire={lectureAuto}
              compact={compact}
            />
          ) : estCarteYoutube(segment.contenu) ? null :
          carteValide(segment.contenu) ? (
            <Carte key={i} source={segment.contenu} />
          ) : (
            <div key={i} className="code-bloc">
              <pre>
                <code>{segment.contenu}</code>
              </pre>
            </div>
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
            remarkPlugins={[remarkGfm]}
            rehypePlugins={[rehypeHighlight]}
            components={COMPOSANTS_MD}
          >
            {segment.contenu}
          </ReactMarkdown>
        ),
      )}
    </div>
  )
})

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

function ActionsReponse({
  idVoix,
  texteAffiche,
  contenu,
  question,
  derniere,
  enTour,
  surRelancer,
  voixEtat,
  surLireVoix,
  surPauseVoix,
  surReprendreVoix,
  surArreterVoix,
}: {
  idVoix: string
  texteAffiche: string
  contenu: string
  question: string
  derniere: boolean
  enTour: boolean
  surRelancer?: (question: string) => void
  voixEtat?: EtatVoix
  surLireVoix?: (id: string, texte: string) => void
  surPauseVoix?: () => void
  surReprendreVoix?: () => void
  surArreterVoix?: () => void
}) {
  const [copie, setCopie] = useState(false)
  const texteLu = useMemo(() => texteALire(texteAffiche), [texteAffiche])
  const enLecture = !!voixEtat && voixEtat.etat !== 'arret' &&
    (voixEtat.id === idVoix || (derniere && voixEtat.id === LECTURE_DIRECTE))
  const enPause = enLecture && voixEtat?.etat === 'pause'
  return (
    <div className={`actions-reponse${derniere ? ' toujours' : ''}`}>
      <button
        type="button"
        aria-label="Copier la réponse"
        title="Copier la réponse"
        onClick={() => {
          void navigator.clipboard?.writeText(masquerChoix(contenu)).then(() => {
            setCopie(true)
            setTimeout(() => setCopie(false), 1500)
          })
        }}
      >
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
          <rect x="9" y="9" width="12" height="12" rx="2" />
          <path d="M5 15V5a2 2 0 0 1 2-2h10" />
        </svg>
        {copie ? 'Copié' : ''}
      </button>
      {texteLu && !enLecture && (
        <button
          type="button"
          aria-label="Écouter"
          title="Écouter la réponse"
          onClick={() => surLireVoix?.(idVoix, texteLu)}
        >
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
            <path d="M11 5 6 9H3v6h3l5 4V5Z" />
            <path d="M15.5 8.5a5 5 0 0 1 0 7" />
            <path d="M18.5 5.5a9 9 0 0 1 0 13" />
          </svg>
          Écouter
        </button>
      )}
      {enLecture && !enPause && (
        <button type="button" aria-label="Pause" title="Mettre la lecture en pause" onClick={() => surPauseVoix?.()}>
          Pause
        </button>
      )}
      {enPause && (
        <button type="button" aria-label="Reprendre" title="Reprendre la lecture" onClick={() => surReprendreVoix?.()}>
          Reprendre
        </button>
      )}
      {enLecture && (
        <button type="button" aria-label="Arrêter" title="Arrêter la lecture" onClick={() => surArreterVoix?.()}>
          Arrêter
        </button>
      )}
      {question && surRelancer && (
        <button
          type="button"
          aria-label="Relancer"
          title="Relancer (nouveau tour, même question)"
          disabled={enTour}
          onClick={() => surRelancer(question)}
        >
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
            <path d="M21 12a9 9 0 1 1-2.64-6.36" />
            <path d="M21 3v6h-6" />
          </svg>
        </button>
      )}
    </div>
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
  return 'bloc-suite'
}

export default function Conversation({
  etat,
  envoyer,
  enTour,
  surChoix,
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
}: ConversationProps) {
  const blocs = etat.blocs
  const dernierAssistant = blocs.map((b) => b.genre === 'message' && b.role !== 'user').lastIndexOf(true)

  // Groupes assistant + sorties (lot 11d) : étapes reconstruites, sorties
  // rattachées à la dernière étape ouverte.
  type Groupe = { cle: string; messages: Bloc[]; sorties: Bloc[]; debut: number; fin: number }
  const items: Array<{ genre: 'bloc'; bloc: Bloc; index: number } | { genre: 'groupe'; groupe: Groupe }> = []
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
    } else {
      items.push({ genre: 'bloc', bloc, index: i })
    }
  }

  // Dernier méta, pas dernier bloc : un statut peut arriver après l'arrêt.
  const dernierArrete = [...blocs].reverse().find((b) => b.genre === 'meta')?.arrete === true
  // Dernière réponse = dernier groupe assistant, sans message de l'utilisateur après
  // (le méta de fin de tour qui suit ne compte pas).
  const dernierGroupeRang = items.map((it) => it.genre).lastIndexOf('groupe')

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
    const suite = blocs.slice(groupe.fin + 1)
    const tourSuivant = suite.findIndex((b) => b.genre === 'message' && b.role === 'user')
    const metaApres = (tourSuivant < 0 ? suite : suite.slice(0, tourSuivant)).find((b) => b.genre === 'meta')
    const groupeArrete = metaApres?.arrete === true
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
    const sourcesAffichees = sourcesDesEtapes(etapes).length > 0
    const directIci = estDernierGroupe && direct
      ? <NavigateurDirect direct={direct} compact={compact} questionEnAttente={choixBloques} surMasquer={surMasquerDirect} />
      : null
    if (vivant) {
      return (
        <div key={groupe.cle} className="reponse">
          {textes.map((texte, i) => (
            <div key={i} className="bloc-message bloc-assistant bloc-vivant">
              {decouperCartes(sourcesAffichees ? masquerLigneSources(texte) : texte).map((segment, j) =>
                segment.genre === 'texte' ? (
                  <span key={j}>{segment.contenu}</span>
                ) : segment.genre === 'carte' && estCarteVoix(segment.contenu) ? null :
                segment.genre === 'carte' && carteFichierDe(segment.contenu) ? (
                  <CarteFichier
                    key={j}
                    source={segment.contenu}
                    enAttente
                    fichiersConnus={fichiersConnus}
                    surApercuFichier={surApercuFichier}
                    surOuvrirAvec={surOuvrirAvec}
                    surAfficherDossier={surAfficherDossier}
                  />
                ) : segment.genre === 'carte' && carteYoutubeDe(segment.contenu) ? (
                  <CarteYoutube
                    key={j}
                    info={carteYoutubeDe(segment.contenu)!}
                    autoLire={false}
                    compact={compact}
                  />
                ) : segment.genre === 'carte' && estCarteYoutube(segment.contenu) ? null :
                segment.genre === 'carte-en-cours' && estCarteVoix(segment.contenu) ? null :
                segment.genre === 'carte-en-cours' && carteFichierEnAttente(segment.contenu) ? (
                  <CarteFichier
                    key={j}
                    source={segment.contenu}
                    enAttente
                    fichiersConnus={fichiersConnus}
                    surApercuFichier={surApercuFichier}
                    surOuvrirAvec={surOuvrirAvec}
                    surAfficherDossier={surAfficherDossier}
                  />
                ) : segment.genre === 'carte' && carteValide(segment.contenu) ? (
                  <Carte key={j} source={segment.contenu} />
                ) : (
                  <span key={j} className="carte-en-preparation">Carte en préparation…</span>
                ),
              )}
            </div>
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
        {textesFiges.map((texte, i) => (
          <BlocAssistantFige
            key={i}
            contenu={texte}
            masquerSources={sourcesAffichees}
            fichiersConnus={fichiersConnus}
            surApercuFichier={surApercuFichier}
            surOuvrirAvec={surOuvrirAvec}
            surAfficherDossier={surAfficherDossier}
            vlcDispo={vlcDispo}
            lectureAuto={lectureAuto && estDerniere && estDernierGroupe}
            compact={compact}
          />
        ))}
        {estDerniere && estDernierGroupe && !enTour && !choixBloques && choixActifs &&
          !dernierArrete && choix.length > 0 && (
          <RangeeChoix choix={choix} surChoix={surChoix} />
        )}
        {groupe.messages.length > 0 && (
          <ActionsReponse
            idVoix={groupe.cle}
            texteAffiche={texteSansEtapes(groupe.messages.map((m) => m.contenu))}
            contenu={contenuComplet}
            question={question}
            derniere={estDerniere}
            enTour={enTour}
            surRelancer={surRelancer}
            voixEtat={voixEtat}
            surLireVoix={surLireVoix}
            surPauseVoix={surPauseVoix}
            surReprendreVoix={surReprendreVoix}
            surArreterVoix={surArreterVoix}
          />
        )}
      </div>
    )
  }

  return (
    <div className="conversation">
      <AutoFollow etat={etat} envoyer={envoyer}>
        <div className={`flux${enTour ? ' en-generation' : ''}`}>
          {items.map((item, rang) => {
              if (item.genre === 'groupe') {
                const messageApres = items
                  .slice(rang + 1)
                  .some((it) => it.genre === 'bloc' && it.bloc.genre === 'message')
                return rendreGroupe(item.groupe, rang === dernierGroupeRang && !messageApres)
              }
              const bloc = item.bloc
              if (bloc.genre === 'message' && bloc.role === 'user') {
                return (
                  <div key={bloc.id} className="bloc-utilisateur">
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
    </div>
  )
}
