// Volet de confirmation d'écriture (lot 2, §4bis) : SAM veut exécuter un bloc
// de code qui écrit — le tour est gelé côté pont jusqu'à la réponse.
// Présentationnel : la décision part via Chat.tsx (binding Autoriser).
// Dans TOUS les modes : Autoriser une fois / cette session (sans changer la
// politique persistée), Passer en Build/Agent (élévation persistée, seulement
// quand la garde l'exige), Refuser. Échap = Refuser.
import { useEffect, useMemo, useRef } from 'react'
import { colorerHtml, echapperHtml, langueEffective } from '../code-couleur'
export interface DemandeAutorisation {
  code: string
  langage: string
  permission: string
  mode: string
  sensible?: string // lot 14g : action sensible (raison courte)
  phrase?: string // demande de souris en clair, calculée par le pont
  extrait?: string // lot 14g : ligne reconnue (200 car. max, secrets masqués)
}

interface VoletAutorisationProps {
  demande: DemandeAutorisation
  surReponse: (autoriser: boolean, session: boolean, elever: boolean) => void
}

export default function VoletAutorisation({ demande, surReponse }: VoletAutorisationProps) {
  const lectureSeule = demande.permission === 'lecture'
  const modeChat = demande.mode === 'chat'
  const sensible = Boolean(demande.sensible)
  const elever = !sensible && (lectureSeule || modeChat)
  const volet = useRef<HTMLDivElement>(null)

  // Focus sur le volet, aucun bouton choisi d'avance : Entrée ou Espace tapés
  // au moment où il s'ouvre ne refusent ni n'autorisent rien. Échap = Refuser.
  useEffect(() => {
    volet.current?.focus()
  }, [])

  function auClavier(e: React.KeyboardEvent) {
    if (e.key === 'Escape') {
      e.stopPropagation()
      surReponse(false, false, false)
    }
  }

  const htmlCode = useMemo(
    () => colorerHtml(demande.code, demande.langage || 'python'),
    [demande.code, demande.langage],
  )
  const langueCode = langueEffective(demande.langage || 'python', demande.code)

  let contexte: string
  if (sensible) {
    // Lot 14g : pour une action sensible, seulement « Action sensible : <raison> ».
    contexte = demande.phrase ?? `Action sensible : ${demande.sensible}`
  } else if (lectureSeule && modeChat) {
    contexte = 'SAM veut écrire, mais tu es en Plan et en mode Chat.'
  } else if (lectureSeule) {
    contexte = 'SAM veut écrire, mais tu es en Plan.'
  } else if (modeChat) {
    contexte = 'SAM veut exécuter du code, mais tu es en mode Chat.'
  } else {
    contexte = 'SAM veut exécuter ce code (écriture détectée).'
  }

  let labelElever = 'Passer en Build et autoriser'
  if (lectureSeule && modeChat) labelElever = 'Passer en Agent + Build et autoriser'
  else if (modeChat) labelElever = 'Passer en Agent et autoriser'

  return (
    <div
      className="volet-autorisation"
      ref={volet}
      tabIndex={-1}
      role="dialog"
      aria-modal="true"
      aria-label="Confirmation d’écriture"
      onKeyDown={auClavier}
    >
      <span className="volet-texte">{contexte}</span>
      {sensible && demande.extrait && (
        <code className="volet-extrait">{demande.extrait}</code>
      )}
      <pre className="volet-code">
        <code
          className={`hljs${langueCode ? ` language-${langueCode}` : ''}`}
          dangerouslySetInnerHTML={{ __html: htmlCode ?? echapperHtml(demande.code) }}
        />
      </pre>
      <div className="volet-boutons">
        <button
          type="button"
          className="bouton-continuer"
          onClick={() => surReponse(true, false, false)}
        >
          Autoriser une fois
        </button>
        {!sensible && (
          <button type="button" onClick={() => surReponse(true, true, false)}>
            Autoriser cette session
          </button>
        )}
        {elever && (
          <button
            type="button"
            className="bouton-continuer"
            onClick={() => surReponse(true, false, true)}
          >
            {labelElever}
          </button>
        )}
        <button type="button" onClick={() => surReponse(false, false, false)}>
          Refuser
        </button>
      </div>
    </div>
  )
}
