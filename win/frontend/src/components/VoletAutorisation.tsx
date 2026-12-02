// Volet de confirmation d'écriture (lot 2, §4bis) : SAM veut exécuter un bloc
// de code qui écrit — le tour est gelé côté pont jusqu'à la réponse.
// Présentationnel : la décision part via Chat.tsx (binding Autoriser).
// Dans TOUS les modes : Autoriser une fois / cette session (sans changer la
// politique persistée), Passer en Écriture/Agent (élévation persistée, seulement
// quand la garde l'exige), Refuser. Échap = Refuser.
import { useEffect, useRef } from 'react'
export interface DemandeAutorisation {
  code: string
  langage: string
  permission: string
  mode: string
}

interface VoletAutorisationProps {
  demande: DemandeAutorisation
  surReponse: (autoriser: boolean, session: boolean, elever: boolean) => void
}

export default function VoletAutorisation({ demande, surReponse }: VoletAutorisationProps) {
  const lectureSeule = demande.permission === 'lecture'
  const modeChat = demande.mode === 'chat'
  const elever = lectureSeule || modeChat
  const boutonRefuser = useRef<HTMLButtonElement>(null)

  // Focus initial sur Refuser (choix sûr) ; Échap = Refuser.
  useEffect(() => {
    boutonRefuser.current?.focus()
  }, [])

  function auClavier(e: React.KeyboardEvent) {
    if (e.key === 'Escape') {
      e.stopPropagation()
      surReponse(false, false, false)
    }
  }

  let contexte: string
  if (lectureSeule && modeChat) {
    contexte = 'SAM veut écrire, mais tu es en Lecture seule et en mode Chat.'
  } else if (lectureSeule) {
    contexte = 'SAM veut écrire, mais tu es en Lecture seule.'
  } else if (modeChat) {
    contexte = 'SAM veut exécuter du code, mais tu es en mode Chat.'
  } else {
    contexte = 'SAM veut exécuter ce code (écriture détectée).'
  }

  let labelElever = 'Passer en Écriture et autoriser'
  if (lectureSeule && modeChat) labelElever = 'Passer en Agent + Écriture et autoriser'
  else if (modeChat) labelElever = 'Passer en Agent et autoriser'

  return (
    <div
      className="volet-autorisation"
      role="dialog"
      aria-modal="true"
      aria-label="Confirmation d’écriture"
      onKeyDown={auClavier}
    >
      <span className="volet-texte">{contexte}</span>
      <pre className="volet-code">{demande.code}</pre>
      <div className="volet-boutons">
        <button
          type="button"
          className="bouton-continuer"
          onClick={() => surReponse(true, false, false)}
        >
          Autoriser une fois
        </button>
        <button type="button" onClick={() => surReponse(true, true, false)}>
          Autoriser cette session
        </button>
        {elever && (
          <button
            type="button"
            className="bouton-continuer"
            onClick={() => surReponse(true, false, true)}
          >
            {labelElever}
          </button>
        )}
        <button type="button" ref={boutonRefuser} onClick={() => surReponse(false, false, false)}>
          Refuser
        </button>
      </div>
    </div>
  )
}
