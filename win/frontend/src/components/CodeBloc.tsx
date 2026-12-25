// Lot 16A B1/B2 : bloc de code unique partout (bloc montré, code exécuté
// déplié, étapes, sorties d'outils). Repli réel au-delà de 24 lignes
// visibles, jamais pour cacher 6 lignes ou moins (bloc de 30 lignes ou
// moins : jamais replié, pas de bouton). Le bouton n'existe que si du
// code est réellement caché : hauteur mesurée sur le <pre>, revue au
// redimensionnement (ResizeObserver). Copier copie toujours tout.
import {
  useLayoutEffect, useMemo, useRef, useState, type ReactNode,
} from 'react'
import { colorerHtml, echapperHtml, langueEffective } from '../code-couleur'
import { LIGNES_VISIBLES_CODE, lignesCachees } from '../code-montre'

interface CodeBlocProps {
  // Texte exact copié par Copier (toujours en entier, replié ou non).
  source: string
  // Étiquette affichée (langage ou « Sortie ») ; vide = pas d'étiquette.
  etiquette?: string
  // Langage de coloration quand le contenu est fourni en texte brut.
  langue?: string
  // Contenu déjà rendu (markdown figé/vivant : <code> coloré par rehype).
  children?: ReactNode
  montre?: boolean
  // Pendant l'écriture : jamais replié (on voit ce qui s'écrit).
  enEcriture?: boolean
  // Sortie d'outil : texte simple, jamais coloré comme du code.
  texteSimple?: boolean
  libelleCopie?: string
}

export default function CodeBloc({
  source, etiquette = '', langue = '', children, montre = false,
  enEcriture = false, texteSimple = false, libelleCopie = 'Copier le code',
}: CodeBlocProps) {
  const [copie, setCopie] = useState(false)
  const [ouvert, setOuvert] = useState(false)
  // Hauteur réelle du contenu vs hauteur visible repliée, mesurées sur le
  // <pre>. null = pas encore mesuré (ou pas de mise en page, ex. jsdom) :
  // on se fie alors au nombre de lignes.
  const [cacheReel, setCacheReel] = useState<boolean | null>(null)
  const preRef = useRef<HTMLPreElement>(null)

  const lignes = source === '' ? 0 : source.split('\n').length
  const cachees = enEcriture ? 0 : lignesCachees(lignes)
  const pliable = cachees > 0 && cacheReel !== false
  const replie = pliable && !ouvert

  useLayoutEffect(() => {
    const pre = preRef.current
    if (!pre || cachees === 0) return
    const mesurer = () => {
      const hauteur = pre.scrollHeight
      if (!hauteur) return // pas de mise en page : règle des lignes seule
      const style = getComputedStyle(pre)
      const ligne = parseFloat(style.lineHeight) || parseFloat(style.fontSize) * 1.6
      const padding = parseFloat(style.paddingTop) + parseFloat(style.paddingBottom)
      const visible = LIGNES_VISIBLES_CODE * ligne + padding
      // Bouton seulement si du code est vraiment caché (marge d'1 px).
      setCacheReel(hauteur > visible + 1)
    }
    mesurer()
    if (typeof ResizeObserver === 'undefined') {
      window.addEventListener('resize', mesurer)
      return () => window.removeEventListener('resize', mesurer)
    }
    const observateur = new ResizeObserver(mesurer)
    observateur.observe(pre)
    return () => observateur.disconnect()
  }, [cachees, source])

  const html = useMemo(() => {
    if (children !== undefined || texteSimple) return null
    return colorerHtml(source, langue)
  }, [children, texteSimple, source, langue])
  const effective = texteSimple ? null : langueEffective(langue, source)

  return (
    <div className="code-bloc" data-code-montre={montre || undefined}>
      <div className="code-entete">
        <span className="code-langue">{etiquette}</span>
        <button
          type="button"
          className="bouton-copier-code"
          aria-label={libelleCopie}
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
      <pre ref={preRef} className={replie ? 'code-reduit' : undefined}>
        {children !== undefined ? children : (
          <code
            className={`hljs${effective ? ` language-${effective}` : ''}`}
            dangerouslySetInnerHTML={{ __html: html ?? echapperHtml(source) }}
          />
        )}
      </pre>
      {pliable && (
        <button
          type="button"
          className="bouton-code-toggle"
          aria-expanded={ouvert}
          onClick={() => setOuvert((o) => !o)}
        >
          {ouvert ? 'Réduire' : `Afficher les ${cachees} lignes restantes`}
        </button>
      )}
    </div>
  )
}
