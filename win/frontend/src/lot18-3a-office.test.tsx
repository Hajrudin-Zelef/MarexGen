// Lot 18-3 A : carte « Modifier ce fichier ? » (avant/après, Modifier /
// Annuler, 20 premiers au-delà de 20) et ligne Microsoft Office des
// Réglages > Documents (Vérifier). Aucun nom réel.
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { CarteFichierModifie, CarteModifierFichier } from './components/CarteModification'
import { carteModifierFichierDe } from './pieces'

const { officeAccord, officeProposition } = vi.hoisted(() => ({
  officeProposition: vi.fn(),
  officeAccord: vi.fn(async () => ({ ok: true })),
}))
vi.mock('./wails', () => ({
  app: { OfficeAccord: officeAccord, OfficeProposition: officeProposition, IconeFichier: vi.fn(async () => '') },
}))

const proposition = '0123456789abcdef'
const hash = 'a'.repeat(64)

function sourceCarte(total = 1, remplacer = false) {
  const changements = Array.from({ length: Math.min(total, 25) }, (_, i) => ({
    avant: `avant ${i + 1}`,
    apres: `après ${i + 1}`,
  }))
  officeProposition.mockResolvedValue({
    type: 'modifier-fichier',
    proposition,
    hash,
    nom: 'contrat.docx',
    total,
    remplacer_original: remplacer,
    changements,
    note: "Ton fichier d'origine ne bougera pas.",
  })
  // SAM peut écrire n'importe quoi ici : seul le numéro compte.
  return JSON.stringify({
    type: 'modifier-fichier', proposition, hash: 'aaaa…aaaa', nom: 'autre',
    changements: [{ avant: 'faux', apres: 'faux' }],
  })
}

describe('carte Modifier ce fichier ?', () => {
  it('montre avant/après, Modifier note l\u2019accord puis envoie le message', async () => {
    const surChoix = vi.fn()
    render(<CarteModifierFichier source={sourceCarte()} surChoix={surChoix} />)
    expect(await screen.findByText(/Modifier ce fichier/)).toBeTruthy()
    expect(screen.queryByText('faux')).toBeNull()
    expect(screen.getByText('avant 1')).toBeTruthy()
    expect(screen.getByText('après 1')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Modifier' }))
    await waitFor(() => expect(surChoix).toHaveBeenCalledTimes(1))
    expect(officeAccord).toHaveBeenCalledWith(proposition, hash)
    expect(surChoix.mock.calls[0]?.[0]).toContain(proposition)
  })

  it('Annuler ne touche à rien', async () => {
    const surChoix = vi.fn()
    render(<CarteModifierFichier source={sourceCarte()} surChoix={surChoix} />)
    fireEvent.click(await screen.findByRole('button', { name: 'Annuler' }))
    expect(screen.getByText(/Modification annulée/)).toBeTruthy()
    expect(surChoix).not.toHaveBeenCalled()
  })

  it('au-delà de 20 : nombre total et 20 premiers', async () => {
    render(<CarteModifierFichier source={sourceCarte(25)} />)
    expect(await screen.findByText(/25 changements en tout/)).toBeTruthy()
    expect(screen.getByText('avant 20')).toBeTruthy()
    expect(screen.queryByText('avant 21')).toBeNull()
  })

  it('remplacement de l\u2019original dit en clair', async () => {
    render(<CarteModifierFichier source={sourceCarte(1, true)} />)
    expect(await screen.findByText(/l'original sera remplacé/)).toBeTruthy()
  })

  it('proposition illisible refusée', () => {
    expect(
      carteModifierFichierDe(
        JSON.stringify({ type: 'modifier-fichier', proposition: '../x', hash }),
      ),
    ).toBeNull()
  })
})

describe('carte fichier modifié', () => {
  it('Lire, Ouvrir, Ouvrir le dossier', () => {
    const chemin = 'C:\\data\\contrat_modifié.docx'
    const fichier = { id: '1', nom: 'contrat_modifié.docx', taille: 10, chemin }
    const surApercu = vi.fn()
    const surOuvrir = vi.fn()
    const surDossier = vi.fn()
    render(
      <CarteFichierModifie
        source={JSON.stringify({
          type: 'fichier-modifie',
          chemin,
          phrase: "J'ai créé contrat_modifié.docx.",
        })}
        fichiersConnus={{ [chemin]: fichier }}
        surApercuFichier={surApercu}
        surOuvrirAvec={surOuvrir}
        surAfficherDossier={surDossier}
      />,
    )
    expect(screen.getByText(/J'ai créé/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: /Lire/ }))
    fireEvent.click(screen.getByRole('button', { name: 'Ouvrir' }))
    fireEvent.click(screen.getByRole('button', { name: /Ouvrir le dossier/ }))
    expect(surApercu).toHaveBeenCalledTimes(1)
    expect(surOuvrir).toHaveBeenCalledTimes(1)
    expect(surDossier).toHaveBeenCalledTimes(1)
  })
})
