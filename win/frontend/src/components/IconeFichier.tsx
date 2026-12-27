// Lot 18-2 (correction 7) : vraie icône Windows du fichier (Word, PDF,
// Excel, dossier) demandée à Go (SHGetFileInfo, PNG transparent, cache
// mémoire par extension). Sans icône : icône simple au style de l'appli
// avec l'extension écrite — jamais un carré vide, aucun logo tiers.
// Lot 18-2 B : un échec (chaîne vide ou erreur) n'est JAMAIS mis en
// cache — sur le vrai Windows, .docx/.pdf restaient en repli pour toute
// la session. Le composant réessaie après un délai, et tout remontage
// redemande pour de vrai. Seuls les succès sont cachés.
import { useEffect, useState } from 'react'
import { app } from '../wails'

const cache = new Map<string, Promise<string>>()

function demanderIcone(extension: string, taillePx: number): Promise<string> {
  const cle = `${extension}|${taillePx}`
  let promesse = cache.get(cle)
  if (!promesse) {
    promesse = app
      .IconeFichier(extension, taillePx)
      .catch(() => '')
      .then((url) => {
        if (!url && cache.get(cle) === promesse) {
          cache.delete(cle)
        }
        return url
      })
    cache.set(cle, promesse)
  }
  return promesse
}

export function IconeOeil({ taille = 14 }: { taille?: number }) {
  return (
    <svg
      width={taille}
      height={taille}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className="icone-oeil"
    >
      <path d="M2.5 12S6 5 12 5s9.5 7 9.5 7-3.5 7-9.5 7-9.5-7-9.5-7Z" />
      <circle cx="12" cy="12" r="3" />
    </svg>
  )
}

// Lot 18-2 C point 11 : icônes SVG du projet pour la liste Documents,
// même taille et même trait (1,8) que l'œil de « Lire ».
function IconeAction({ taille = 18, chemins }: { taille?: number; chemins: string[] }) {
  return (
    <svg
      width={taille}
      height={taille}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {chemins.map((d, i) => (
        <path key={i} d={d} />
      ))}
    </svg>
  )
}

export function IconeCrayon({ taille = 18 }: { taille?: number }) {
  return (
    <IconeAction
      taille={taille}
      chemins={[
        'M16.5 4.5a2.1 2.1 0 0 1 3 3L8 19l-4 1 1-4Z',
        'm14.5 6.5 3 3',
      ]}
    />
  )
}

export function IconeDupliquer({ taille = 18 }: { taille?: number }) {
  return (
    <IconeAction
      taille={taille}
      chemins={[
        'M9 9h11v11H9z',
        'M5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1',
      ]}
    />
  )
}

// Lot 18-2 G : corbeille au bout de chaque ligne des listes, même
// taille et même trait que les autres icônes d'action.
export function IconeCorbeille({ taille = 18 }: { taille?: number }) {
  return (
    <IconeAction
      taille={taille}
      chemins={[
        'M4 7h16',
        'M9 7V4h6v3',
        'M6 7l1 13h10l1-13',
        'M10 11v5',
        'M14 11v5',
      ]}
    />
  )
}

export function IconeImprimerVierge({ taille = 18 }: { taille?: number }) {
  // Imprimante avec une feuille blanche qui sort.
  return (
    <IconeAction
      taille={taille}
      chemins={[
        'M7 8V3h10v5',
        'M5 8h14a2 2 0 0 1 2 2v6h-4',
        'M3 10a2 2 0 0 1 2-2',
        'M3 10v6h4',
        'M7 14h10v7H7z',
      ]}
    />
  )
}

export default function IconeFichier({
  extension,
  taille = 18,
}: {
  extension: string // '.docx' | '.pdf' | '.xlsx' | 'dossier'
  taille?: number
}) {
  const [url, setUrl] = useState('')
  useEffect(() => {
    let vivant = true
    let minuteur: number | undefined
    // Pixels réels : net à 100, 150 et 200 %.
    const pixels = Math.ceil(taille * (window.devicePixelRatio || 1))
    const essayer = (essai: number) => {
      void demanderIcone(extension, pixels).then((u) => {
        if (!vivant) return
        if (u) {
          setUrl(u)
        } else if (essai < 3) {
          // Échec non caché : nouvel essai après un délai croissant.
          minuteur = window.setTimeout(() => essayer(essai + 1), 700 * essai)
        }
      })
    }
    essayer(1)
    return () => {
      vivant = false
      if (minuteur !== undefined) window.clearTimeout(minuteur)
    }
  }, [extension, taille])
  if (url) {
    return (
      <img
        src={url}
        alt=""
        aria-hidden="true"
        className="icone-fichier"
        style={{ width: taille, height: taille }}
      />
    )
  }
  const texte =
    extension === 'dossier'
      ? 'DOSSIER'
      : extension.replace(/^\./, '').toUpperCase()
  return (
    <span
      className="icone-fichier-repli"
      aria-hidden="true"
      style={{ minWidth: taille, height: taille }}
    >
      {texte}
    </span>
  )
}
