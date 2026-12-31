import { act, cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'
import { SaisieVivante, creerSaisie } from './saisie'

afterEach(cleanup)

it('la frappe redessine la saisie, pas la page autour', () => {
  const saisie = creerSaisie()
  let pages = 0
  function Page() {
    pages += 1
    return <SaisieVivante saisie={saisie}>{(texte) => <p>[{texte}]</p>}</SaisieVivante>
  }
  render(<Page />)
  act(() => saisie.ecrire('bon'))
  act(() => saisie.ecrire((avant) => `${avant}jour`))
  expect(screen.getByText('[bonjour]')).toBeTruthy()
  expect(saisie.lire()).toBe('bonjour')
  expect(pages).toBe(1)
})
