// Lot 19-55 : logo d'un site fournisseur, pris sur le site par prix.py et
// gardé sur le PC. Sans logo : l'initiale du nom, jamais une autre image.
import { useEffect, useState } from 'react'
import { app } from '../../wails'

type Logos = ReadonlyMap<string, string>

// Commun aux écrans Prix et Paramètres ; '' = site sans logo.
const connus = new Map<string, string>()
const demandes = new Set<string>()
const ecouteurs = new Set<() => void>()
let file: Promise<void> = Promise.resolve()

export const hoteSite = (adresse: string): string => {
  try {
    return new URL(adresse).hostname.toLowerCase().replace(/^www\./, '')
  } catch {
    return ''
  }
}

const recevoir = (r: Record<string, any>) => {
  for (const [hote, image] of Object.entries(r.logos ?? {}))
    connus.set(hote, typeof image === 'string' && image.startsWith('data:image/') ? image : '')
  ecouteurs.forEach((prevenir) => prevenir())
  return Array.isArray(r.manquants) ? r.manquants.filter((m): m is string => typeof m === 'string') : []
}

// D'abord ceux du PC, d'un coup ; puis les absents, 8 par 8, l'un après
// l'autre pour ne jamais gêner une recherche de prix.
const charger = async (adresses: string[]) => {
  if (typeof app.PrixOutil !== 'function') return
  const outil = app.PrixOutil
  const absents = recevoir(await outil('logos', { adresses }))
  for (let i = 0; i < absents.length; i += 8)
    recevoir(await outil('logos', { adresses: absents.slice(i, i + 8), lire: true }))
}

export function useLogosSites(adresses: string[], actif: boolean): Logos {
  const [, rafraichir] = useState(0)
  const cle = actif ? adresses.filter((a) => a.startsWith('https://')).join('\n') : ''
  useEffect(() => {
    const prevenir = () => rafraichir((n) => n + 1)
    ecouteurs.add(prevenir)
    return () => { ecouteurs.delete(prevenir) }
  }, [])
  useEffect(() => {
    const nouvelles = (cle ? cle.split('\n') : []).filter((adresse) => {
      const hote = hoteSite(adresse)
      if (!hote || demandes.has(hote)) return false
      demandes.add(hote)
      return true
    })
    if (nouvelles.length) file = file.then(() => charger(nouvelles)).catch(() => undefined)
  }, [cle])
  return connus
}

export function LogoSite({ nom, adresse, logos }: { nom: string; adresse: string; logos: Logos }) {
  const hote = hoteSite(adresse)
  const image = logos.get(hote)
  const [cassee, setCassee] = useState('')
  return (
    <span className="logo-site" aria-hidden="true">
      {image && image !== cassee
        ? <img src={image} alt="" onError={() => setCassee(image)} />
        : (nom || hote || '?').charAt(0).toUpperCase()}
    </span>
  )
}
