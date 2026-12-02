// Panneau Contexte (spec §4.2 : ports de /contexte, /compacter). L'état vient
// du pont (pont:ok {utilise, fenetre, pourcentage, modele, plafond, seuil,
// tokens_systeme}) ; Compacter est délégué à Chat.tsx.

// InfoContexte : miroir exact des champs de la réponse context_info de
// src/bridge.py, consommé aussi par Chat.tsx.
export interface InfoContexte {
  utilise: number
  fenetre: number
  pourcentage: number
  modele: string
  plafond: number
  seuil: number
  tokens_systeme: number
  systeme_reel?: number
}

interface ContexteProps {
  info: InfoContexte | null
  surCompacter: () => void
}

export default function Contexte({ info, surCompacter }: ContexteProps) {
  if (!info) {
    return (
      <div className="contenu-panneau">
        <p className="panneau-vide">Chargement du contexte…</p>
      </div>
    )
  }
  return (
    <div className="contenu-panneau">
      <p className="item-texte">{info.modele}</p>
      <p className="item-texte">
        {info.utilise.toLocaleString('fr-FR')} / {info.fenetre.toLocaleString('fr-FR')} tokens (
        {info.pourcentage} %)
      </p>
      <div className="jauge-contexte">
        <div style={{ width: `${Math.min(100, Math.max(0, info.pourcentage))}%` }} />
      </div>
      <p className="detail-contexte">
        Plafond {info.plafond.toLocaleString('fr-FR')} tokens · seuil de compactage{' '}
        {info.seuil.toLocaleString('fr-FR')} · prompt système {info.tokens_systeme.toLocaleString('fr-FR')}{' '}
        tokens
        {info.systeme_reel !== undefined && (
          <> (mesuré : {info.systeme_reel.toLocaleString('fr-FR')} tokens)</>
        )}
      </p>
      <button type="button" className="bouton-panneau" onClick={surCompacter}>
        Compacter
      </button>
    </div>
  )
}
