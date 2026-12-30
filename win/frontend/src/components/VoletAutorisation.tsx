// Volet d'accord (lot 19-5) : SAM demande seulement avant de supprimer,
// modifier un fichier existant de l'utilisateur, envoyer/engager, changer
// le PC ou une commande masquée. La carte dit en une phrase simple ce qui
// va se passer, liste les effets (et leurs cibles), et le code est replié
// derrière « Détails ». Boutons : Autoriser / Plus tard / Refuser — jamais
// d'accord de session ni d'élévation pour ces effets (§3 du brief).
// Hors effets (Plan/Build, écriture simple) : l'ancien volet reste, avec
// Autoriser une fois / cette session / élévation, plus « Plus tard »
// (étape mise de côté, représentée à la fin du travail).
// Présentationnel : la décision part via Chat.tsx (binding Autoriser).
// Échap = Refuser.
import { useEffect, useMemo, useRef } from 'react'
import { colorerHtml, echapperHtml, langueEffective } from '../code-couleur'

export interface EffetAutorisation {
  genre: string // supprimer | modifier | envoyer | pc | masquee…
  phrase: string
  cibles: string[]
}

export interface DemandeAutorisation {
  code: string
  langage: string
  permission: string
  mode: string
  sensible?: string // raison courte de l'action sensible
  phrase?: string // phrase simple calculée par le pont
  extrait?: string // ligne reconnue (200 car. max, secrets masqués)
  effets?: EffetAutorisation[] // lot 19-5 : effets §3, regroupés
}

interface VoletAutorisationProps {
  demande: DemandeAutorisation
  surReponse: (
    autoriser: boolean,
    session: boolean,
    elever: boolean,
    reporter?: boolean,
  ) => void
}

export default function VoletAutorisation({ demande, surReponse }: VoletAutorisationProps) {
  const lectureSeule = demande.permission === 'lecture'
  const modeChat = demande.mode === 'chat'
  const effets = demande.effets ?? []
  // Effets §3 (ou raison sensible) : accord ponctuel seulement, jamais de
  // session ni d'élévation de mode.
  const ponctuel = effets.length > 0 || Boolean(demande.sensible)
  const elever = !ponctuel && (lectureSeule || modeChat)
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
  // Plusieurs effets : la liste les dit déjà, pas besoin de tout répéter.
  if (effets.length > 1) {
    contexte = 'SAM a besoin de ton accord pour :'
  } else if (demande.phrase) {
    contexte = demande.phrase
  } else if (demande.sensible) {
    contexte = `Action sensible : ${demande.sensible}`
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
      {demande.phrase && demande.sensible && (
        <span className="volet-raison">{demande.sensible}</span>
      )}
      {(effets.length > 1 || effets.some((e) => e.cibles.length > 8)) && (
        <ul className="volet-effets">
          {effets.map((effet, i) => (
            <li key={`${effet.genre}-${i}`}>
              <span>{effet.phrase}</span>
              {effet.cibles.length > 8 && (
                <ul className="volet-cibles">
                  {effet.cibles.map((cible) => (
                    <li key={cible}>
                      <code>{cible}</code>
                    </li>
                  ))}
                </ul>
              )}
            </li>
          ))}
        </ul>
      )}
      {(demande.code || demande.extrait) && (
        <details className="volet-details">
          <summary>Détails</summary>
          {demande.extrait && <code className="volet-extrait">{demande.extrait}</code>}
          {demande.code && (
            <pre className="volet-code">
              <code
                className={`hljs${langueCode ? ` language-${langueCode}` : ''}`}
                dangerouslySetInnerHTML={{ __html: htmlCode ?? echapperHtml(demande.code) }}
              />
            </pre>
          )}
        </details>
      )}
      <div className="volet-boutons">
        <button
          type="button"
          className="bouton-continuer"
          onClick={() => surReponse(true, false, false)}
        >
          {ponctuel ? 'Autoriser' : 'Autoriser une fois'}
        </button>
        {!ponctuel && (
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
        <button type="button" onClick={() => surReponse(false, false, false, true)}>
          Plus tard
        </button>
        <button type="button" onClick={() => surReponse(false, false, false)}>
          Refuser
        </button>
      </div>
    </div>
  )
}
