// Rendu de la conversation (spec §4.2 + §5.4) : les blocs du réducteur Task 9
// sont affichés dans AutoFollow (suivi auto OpenCode). Les blocs « message »
// FIGÉS sont rendus en markdown riche (react-markdown + remark-gfm +
// rehype-highlight, thème clair github) ; le bloc VIVANT du tour en cours se
// rend en texte brut mono (revue finale : re-parser markdown + coloration à
// ~20 deltas/s ferait janker les longues réponses — le rendu riche s'applique
// au gel, tour_fin). Les blocs d'activité/meta restent en texte mono dense.
// Présentationnel : l'état et le dispatch viennent de Chat.tsx.
import { memo, useState, type ReactNode } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import rehypeHighlight from 'rehype-highlight'
import AutoFollow from '../scrollback/AutoFollow'
import type { Bloc, EtatScrollback, EvenementScrollback } from '../scrollback/reducteur'
import Accueil from './Accueil'

interface ConversationProps {
  etat: EtatScrollback
  envoyer: (evenement: EvenementScrollback) => void
  surRaccourci: (texte: string) => void
  surNouvelleSession: () => void
  surContexte: () => void
  enTour: boolean
}

// classe CSS d'un bloc d'activité, déduite de son id sémantique (préfixes
// posés par le réducteur : statut-, sortie-, erreur-, crash-, suite-).
function classeActivite(bloc: Bloc): string {
  if (bloc.id.startsWith('statut-')) return 'bloc-statut'
  if (bloc.id.startsWith('sortie-')) return 'bloc-console'
  if (bloc.id.startsWith('erreur-')) return 'bloc-erreur'
  if (bloc.id.startsWith('crash-')) return 'bloc-crash'
  return 'bloc-suite'
}

// ── blocs de code pliables (retour test Win11 : un long bloc de code casse la
// fluidité du chat) ── SEUIL_LIGNES_CODE : au-delà, le bloc est replié par
// défaut avec un bouton discret « tout afficher / réduire ». Seuil en LIGNES
// de contenu (pas de layout) : mesurable en jsdom et stable avec la
// coloration rehype-highlight (le texte est extrait récursivement des spans).
const SEUIL_LIGNES_CODE = 12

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

function PrePliable({ children }: { children?: ReactNode }) {
  const lignes = texteDe(children).split('\n').length
  const [ouvert, setOuvert] = useState(false)
  if (lignes <= SEUIL_LIGNES_CODE) {
    return <pre>{children}</pre>
  }
  return (
    <div className="code-pliable">
      <pre className={ouvert ? undefined : 'code-reduit'}>{children}</pre>
      <button
        type="button"
        className="bouton-code-toggle"
        onClick={() => setOuvert((o) => !o)}
        aria-expanded={ouvert}
      >
        {ouvert ? '▲ réduire' : `▼ tout afficher (${lignes} lignes)`}
      </button>
    </div>
  )
}

// BlocMessageFige : markdown riche — UNIQUEMENT pour les blocs figés. memo —
// les blocs figés gardent leur identité d'objet, ils ne se re-rendent jamais.
const BlocMessageFige = memo(function BlocMessageFige({ contenu }: { contenu: string }) {
  return (
    <div className="bloc-message">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        rehypePlugins={[rehypeHighlight]}
        components={{ pre: PrePliable }}
      >
        {contenu}
      </ReactMarkdown>
    </div>
  )
})

// BlocMessageVivant : le bloc en cours de rédaction (deltas à ~20/s + sortie
// d'exécution) se rend en texte brut mono, sans react-markdown. Le rendu
// markdown + coloration est appliqué au gel (tour_fin → fige=true).
function BlocMessageVivant({ contenu }: { contenu: string }) {
  return <div className="bloc-message bloc-vivant">{contenu}</div>
}

function BlocVue({ bloc }: { bloc: Bloc }) {
  if (bloc.genre === 'message') {
    return bloc.fige ? (
      <BlocMessageFige contenu={bloc.contenu} />
    ) : (
      <BlocMessageVivant contenu={bloc.contenu} />
    )
  }
  if (bloc.genre === 'meta') return <div className="bloc-meta">{bloc.contenu}</div>
  return <div className={classeActivite(bloc)}>{bloc.contenu}</div>
}

export default function Conversation({
  etat,
  envoyer,
  surRaccourci,
  surNouvelleSession,
  surContexte,
  enTour,
}: ConversationProps) {
  return (
    <div className="conversation">
      <AutoFollow etat={etat} envoyer={envoyer}>
        <div className={`flux${enTour ? ' en-generation' : ''}`}>
          {etat.blocs.length === 0 ? (
            <Accueil surRaccourci={surRaccourci} surNouvelleSession={surNouvelleSession} surContexte={surContexte} />
          ) : (
            etat.blocs.map((bloc) => <BlocVue key={bloc.id} bloc={bloc} />)
          )}
        </div>
      </AutoFollow>
    </div>
  )
}
