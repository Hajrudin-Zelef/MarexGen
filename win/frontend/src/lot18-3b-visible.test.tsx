// Lot 18-3 B : carte Visible (devant moi / copie, Arrêter), carte de fin
// (Enregistrer / Annuler sur clic) et carte Ouvrir. Aucun nom réel.
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import {
  CarteFichierVisibleModifie,
  CarteModifierFichier,
  CarteOuvrirFichier,
} from './components/CarteModification'
import {
  carteFichierVisibleModifieDe,
  carteModifierFichierDe,
  carteOuvrirFichierDe,
} from './pieces'

const mocks = vi.hoisted(() => ({
  officeProposition: vi.fn(),
  officeAccord: vi.fn(async () => ({ ok: true })),
  officeArreter: vi.fn(async () => ({ ok: true })),
  officeAction: vi.fn(async () => ({ ok: true, phrase: 'Enregistré.' })),
  officeOuvrir: vi.fn(async () => ({ ok: true })),
}))
vi.mock('./wails', () => ({
  app: {
    OfficeAccord: mocks.officeAccord,
    OfficeProposition: mocks.officeProposition,
    OfficeArreterVisible: mocks.officeArreter,
    OfficeVisibleAction: mocks.officeAction,
    OfficeOuvrir: mocks.officeOuvrir,
    IconeFichier: vi.fn(async () => ''),
  },
}))

const proposition = '0123456789abcdef'
const propositionCopie = 'fedcba9876543210'
const hash = 'a'.repeat(64)
const hashCopie = 'b'.repeat(64)

function sourceVisible(choixCopie = true) {
  mocks.officeProposition.mockResolvedValue({
    type: 'modifier-fichier',
    proposition,
    hash,
    nom: 'contrat.docx',
    total: 2,
    remplacer_original: false,
    visible: true,
    changements: [{ avant: '2026', apres: '2027' }],
    note: 'Ton fichier ouvert sera modifié directement.',
    ...(choixCopie
      ? { choix_copie: { proposition: propositionCopie, hash: hashCopie } }
      : {}),
  })
  return JSON.stringify({ type: 'modifier-fichier', proposition, nom: 'contrat.docx' })
}

describe('carte Visible', () => {
  it('ligne claire, choix devant moi ou copie', async () => {
    const surChoix = vi.fn()
    render(<CarteModifierFichier source={sourceVisible()} surChoix={surChoix} />)
    expect(
      await screen.findByText(/Ton fichier ouvert sera modifié directement/),
    ).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Faire une copie' }))
    await waitFor(() => expect(surChoix).toHaveBeenCalledTimes(1))
    expect(mocks.officeAccord).toHaveBeenCalledWith(propositionCopie, hashCopie)
    expect(surChoix.mock.calls[0]?.[0]).toContain(propositionCopie)
  })

  it('devant moi : bouton Arrêter pendant la modification', async () => {
    const surChoix = vi.fn()
    render(
      <CarteModifierFichier source={sourceVisible(false)} surChoix={surChoix} />,
    )
    fireEvent.click(await screen.findByRole('button', { name: 'Modifier' }))
    const arreter = await screen.findByRole('button', { name: 'Arrêter' })
    fireEvent.click(arreter)
    expect(mocks.officeArreter).toHaveBeenCalledWith(proposition)
    expect(await screen.findByText(/Arrêt demandé/)).toBeTruthy()
  })

  it('parseur : visible et choix copie contrôlés', () => {
    const carte = carteModifierFichierDe(
      JSON.stringify({
        type: 'modifier-fichier', proposition, hash, visible: true,
        choix_copie: { proposition: '../x', hash: hashCopie },
      }),
    )
    expect(carte?.visible).toBe(true)
    expect(carte?.choixCopie).toBeNull()
  })
})

describe('carte de fin Visible', () => {
  const source = JSON.stringify({
    type: 'fichier-visible-modifie',
    proposition,
    nom: 'contrat.docx',
    phrase: "C'est fait dans contrat.docx. Rien n'est enregistré.",
    faits: 2,
    total: 2,
  })

  it('Enregistrer seulement sur clic', async () => {
    render(<CarteFichierVisibleModifie source={source} />)
    expect(screen.getByText(/Rien n'est enregistré/)).toBeTruthy()
    expect(mocks.officeAction).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Enregistrer' }))
    await waitFor(() =>
      expect(mocks.officeAction).toHaveBeenCalledWith(
        'enregistrer',
        proposition,
      ),
    )
    expect(await screen.findByText('Enregistré.')).toBeTruthy()
  })

  it('proposition illisible refusée', () => {
    expect(
      carteFichierVisibleModifieDe(
        JSON.stringify({ type: 'fichier-visible-modifie', proposition: 'x' }),
      ),
    ).toBeNull()
  })
})

describe('carte Ouvrir', () => {
  it('bouton Ouvrir sur clic', async () => {
    const chemin = 'C:\\docs\\contrat.docx'
    const source = JSON.stringify({
      type: 'ouvrir-fichier',
      chemin,
      nom: 'contrat.docx',
      phrase: "contrat.docx n'est pas ouvert : ouvre-le.",
    })
    expect(carteOuvrirFichierDe(source)?.chemin).toBe(chemin)
    render(<CarteOuvrirFichier source={source} />)
    fireEvent.click(screen.getByRole('button', { name: 'Ouvrir' }))
    await waitFor(() => expect(mocks.officeOuvrir).toHaveBeenCalledWith(chemin))
  })
})
