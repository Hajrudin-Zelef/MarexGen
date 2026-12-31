// Pied de sidebar : avatar cliquable + menu déroulant (s'ouvre vers le haut).
import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import Robot from './Robot'
import { TEXTES_ROBOT, type HumeurRobot } from '../etat-robot'
import type { Panneau } from '../Chat'

interface AvatarMenuProps {
  modeleActif: string | null
  relance: number | null
  surPanneau: (panneau: Panneau) => void
  surDeconnexion: () => void
  humeur?: HumeurRobot // lot 19-30 : ce que fait SAM, dans tous les volets
  majPrete?: boolean // lot 19-4 : pastille discrète près du nom de SAM
  children?: ReactNode // bouton Actualiser, à droite de l'état
}

const ENTREES: Array<{ nom: string; cible: Exclude<Panneau, null> }> = [
  { nom: 'Paramètres', cible: 'parametres' },
  { nom: 'Profil', cible: 'profil' },
  { nom: 'Préférences', cible: 'preferences' },
  { nom: 'À propos de MarexGen', cible: 'apropos' },
]

export default function AvatarMenu({ modeleActif, relance, surPanneau, surDeconnexion, majPrete, humeur = 'repos', children }: AvatarMenuProps) {
  const [ouvert, setOuvert] = useState(false)
  const zone = useRef<HTMLElement>(null)

  useEffect(() => {
    if (!ouvert) return
    const dehors = (e: MouseEvent) => {
      if (!zone.current?.contains(e.target as Node)) setOuvert(false)
    }
    const clavier = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOuvert(false)
    }
    document.addEventListener('mousedown', dehors)
    document.addEventListener('keydown', clavier)
    return () => {
      document.removeEventListener('mousedown', dehors)
      document.removeEventListener('keydown', clavier)
    }
  }, [ouvert])

  return (
    <header className={`profil-pied${ouvert ? ' ouvert' : ''}`} ref={zone}>
      <div className="profil-panneau">
      {ouvert && (
        <div className="menu-avatar">
          {ENTREES.map((entree) => (
            <button
              key={entree.cible}
              type="button"
              className="menu-entree"
              onClick={() => {
                setOuvert(false)
                surPanneau(entree.cible)
              }}
            >
              {entree.nom}
            </button>
          ))}
          <hr className="menu-separateur" />
          <button
            type="button"
            className="menu-entree danger"
            onClick={() => {
              setOuvert(false)
              surDeconnexion()
            }}
          >
            Déconnexion
          </button>
        </div>
      )}
      <div className="statut-ligne-bas">
        <div className="statut-pont">
          <span className="modele-actif">Modèle : {modeleActif ?? '—'}</span>
          <span>{relance === null ? 'SAM est prêt' : `SAM redémarre (essai ${relance})`}</span>
        </div>
        {children}
      </div>
      </div>
      <button
        type="button"
        className="profil-ligne profil-declencheur"
        aria-haspopup="menu"
        aria-expanded={ouvert}
        onClick={() => setOuvert((o) => !o)}
      >
        <span className="avatar-cadre">
          <span role="img" aria-label="Avatar SAM" className="avatar-robot"><Robot humeur={humeur} fixe /></span>
          <span className={`pastille${relance === null ? '' : ' alerte'}`} />
        </span>
        <span className="profil-noms">
          <span className="profil-nom">
            SAM
            {majPrete && (
              <span className="pastille-maj" role="status" aria-label="Mise à jour prête" title="Une mise à jour est prête" />
            )}
          </span>
          <span className="profil-role">{relance === null ? TEXTES_ROBOT[humeur].etat : 'SAM redémarre'}</span>
        </span>
      </button>
    </header>
  )
}
