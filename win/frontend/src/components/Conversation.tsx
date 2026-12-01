// Rendu de la conversation (spec §4.2 + §5.4) : les blocs du réducteur Task 9
// sont affichés dans AutoFollow (suivi auto OpenCode). Les blocs « message »
// sont rendus en markdown riche (react-markdown + remark-gfm +
// rehype-highlight, thème clair github) ; les blocs d'activité/meta en texte
// mono dense. Présentationnel : l'état et le dispatch viennent de Chat.tsx.
import { memo } from 'react'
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

// BlocMessage : markdown riche. memo — les blocs figés gardent leur identité
// d'objet, seul le bloc vivant du tour en cours est re-rendu à chaque delta.
const BlocMessage = memo(function BlocMessage({ contenu }: { contenu: string }) {
  return (
    <div className="bloc-message">
      <ReactMarkdown remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeHighlight]}>
        {contenu}
      </ReactMarkdown>
    </div>
  )
})

function BlocVue({ bloc }: { bloc: Bloc }) {
  if (bloc.genre === 'message') return <BlocMessage contenu={bloc.contenu} />
  if (bloc.genre === 'meta') return <div className="bloc-meta">{bloc.contenu}</div>
  return <div className={classeActivite(bloc)}>{bloc.contenu}</div>
}

export default function Conversation({
  etat,
  envoyer,
  surRaccourci,
  surNouvelleSession,
  surContexte,
}: ConversationProps) {
  return (
    <div className="conversation">
      <AutoFollow etat={etat} envoyer={envoyer}>
        <div className="flux">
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
