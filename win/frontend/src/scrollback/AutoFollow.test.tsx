import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import AutoFollow from './AutoFollow'
import { etatInitial, scrollbackReducer, type EtatScrollback } from './reducteur'

// jsdom n'implémente pas le layout : on câble des métriques de scroll fixes et
// observables (les champs restent mutables pour simuler l'évolution du layout).
function stubScroll(
  el: HTMLElement,
  metriques: { top: number; hauteur: number; client: number },
): { top: number; hauteur: number; client: number } {
  const valeurs = { ...metriques }
  Object.defineProperty(el, 'scrollTop', {
    configurable: true,
    get: () => valeurs.top,
    set: (v: number) => {
      valeurs.top = v
    },
  })
  Object.defineProperty(el, 'scrollHeight', { configurable: true, get: () => valeurs.hauteur })
  Object.defineProperty(el, 'clientHeight', { configurable: true, get: () => valeurs.client })
  return valeurs
}

function rendu(etat: EtatScrollback) {
  const envoyer = vi.fn()
  const vue = render(
    <AutoFollow etat={etat} envoyer={envoyer}>
      {etat.blocs.map((b) => (
        <div key={b.id}>{b.contenu}</div>
      ))}
    </AutoFollow>,
  )
  return { envoyer, vue, conteneur: screen.getByRole('log') }
}

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

describe('AutoFollow (câblage DOM du scrollback, spec §5)', () => {
  it('suivi auto : le conteneur est collé au bas au montage et à chaque arrivée de contenu', () => {
    const etat1 = scrollbackReducer(etatInitial(), { type: 'texteDelta', texte: 'bonjour' })
    const { vue, conteneur } = rendu(etat1)
    const metriques = stubScroll(conteneur, { top: 0, hauteur: 500, client: 100 })

    // le contenu grandit : l'effet doit replacer le bas de la vue
    metriques.hauteur = 700
    vue.rerender(
      <AutoFollow etat={scrollbackReducer(etat1, { type: 'texteDelta', texte: ' et suite' })} envoyer={vi.fn()}>
        <div>message-1</div>
      </AutoFollow>,
    )

    expect(metriques.top).toBe(700)
  })

  it('un scroll induit par un scroll programmatique n’émet RIEN (garde anti scroll-anchoring)', () => {
    const etat1 = scrollbackReducer(etatInitial(), { type: 'texteDelta', texte: 'x' })
    const { vue, conteneur, envoyer } = rendu(etat1)
    const metriques = stubScroll(conteneur, { top: 0, hauteur: 500, client: 100 })

    // l'effet de suivi colle la vue au bas (scroll programmatique)
    metriques.hauteur = 700
    vue.rerender(
      <AutoFollow etat={scrollbackReducer(etat1, { type: 'texteDelta', texte: ' y' })} envoyer={envoyer}>
        <div>x y</div>
      </AutoFollow>,
    )
    expect(metriques.top).toBe(700)

    // l'événement `scroll` induit par ce scroll programmatique est ignoré :
    // aucun utilisateurRemonte/retourAuBas parasite (compteur d'appels à 0)
    fireEvent.scroll(conteneur)
    expect(envoyer).not.toHaveBeenCalled()

    // la garde n'avale pas le geste suivant : un VRAI scroll utilisateur émet
    metriques.top = 100
    fireEvent.scroll(conteneur)
    expect(envoyer).toHaveBeenCalledTimes(1)
    expect(envoyer).toHaveBeenCalledWith({ type: 'utilisateurRemonte' })
  })

  it('remontée manuelle (scroll) → utilisateurRemonte', () => {
    const { conteneur, envoyer } = rendu(scrollbackReducer(etatInitial(), { type: 'texteDelta', texte: 'x' }))
    stubScroll(conteneur, { top: 0, hauteur: 500, client: 100 })

    fireEvent.scroll(conteneur)

    expect(envoyer).toHaveBeenCalledWith({ type: 'utilisateurRemonte' })
  })

  it('redescente au bas → retourAuBas', () => {
    const etat = { ...etatInitial(), suiviAuto: false, nonVus: 3 }
    const { conteneur, envoyer } = rendu(etat)
    stubScroll(conteneur, { top: 420, hauteur: 500, client: 100 })

    fireEvent.scroll(conteneur)

    expect(envoyer).toHaveBeenCalledWith({ type: 'retourAuBas' })
  })

  it('pas de retourAuBas tant que la vue n’est pas au bas', () => {
    const etat = { ...etatInitial(), suiviAuto: false, nonVus: 3 }
    const { conteneur, envoyer } = rendu(etat)
    stubScroll(conteneur, { top: 100, hauteur: 500, client: 100 })

    fireEvent.scroll(conteneur)

    expect(envoyer).not.toHaveBeenCalled()
  })

  it('molette vers le haut depuis le bas → utilisateurRemonte (départ immédiat)', () => {
    const { conteneur, envoyer } = rendu(scrollbackReducer(etatInitial(), { type: 'texteDelta', texte: 'x' }))
    stubScroll(conteneur, { top: 400, hauteur: 500, client: 100 })

    fireEvent.wheel(conteneur, { deltaY: -120 })

    expect(envoyer).toHaveBeenCalledWith({ type: 'utilisateurRemonte' })
  })

  it('texte court : la molette ne gèle rien, et un gel resté se lève', () => {
    const etat = scrollbackReducer(etatInitial(), { type: 'texteDelta', texte: 'x' })
    const { conteneur, envoyer, vue } = rendu(etat)
    stubScroll(conteneur, { top: 0, hauteur: 100, client: 100 })
    fireEvent.wheel(conteneur, { deltaY: -120 })
    expect(envoyer).not.toHaveBeenCalled()
    vue.rerender(<AutoFollow etat={{ ...etat, suiviAuto: false, nonVus: 4 }} envoyer={envoyer}><div>x</div></AutoFollow>)
    expect(envoyer).toHaveBeenCalledWith({ type: 'retourAuBas' })
  })

  it('bouton « Nouveau contenu ↓ (n) » quand gelé avec du non-vu ; clic → retourAuBas + saut au bas', () => {
    const etat = { ...etatInitial(), suiviAuto: false, nonVus: 2 }
    const { conteneur, envoyer } = rendu(etat)
    const metriques = stubScroll(conteneur, { top: 100, hauteur: 500, client: 100 })

    expect(screen.getByRole('button', { name: 'Nouveau contenu ↓ (2)' })).toBeTruthy()

    fireEvent.click(screen.getByRole('button'))

    expect(envoyer).toHaveBeenCalledWith({ type: 'retourAuBas' })
    expect(metriques.top).toBe(500)
  })

  it('pas de bouton quand le suivi auto est actif', () => {
    rendu(etatInitial())
    expect(screen.queryByRole('button')).toBeNull()
  })

  it('touche Fin → saut au bas + retourAuBas', () => {
    const etat = { ...etatInitial(), suiviAuto: false, nonVus: 1 }
    const { conteneur, envoyer } = rendu(etat)
    const metriques = stubScroll(conteneur, { top: 120, hauteur: 500, client: 100 })

    fireEvent.keyDown(conteneur, { key: 'End' })

    expect(envoyer).toHaveBeenCalledWith({ type: 'retourAuBas' })
    expect(metriques.top).toBe(500)
  })
})
