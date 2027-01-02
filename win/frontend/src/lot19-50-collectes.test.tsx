import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import Corpus from './components/panneaux/Corpus'
import { NonVerifie, SourcesReponse } from './components/Etapes'
import { lireEtatCorpus } from './corpus'
import { etatInitial, scrollbackReducer, type MetaTour } from './scrollback/reducteur'

const rien = () => undefined
function montrer(collectes: unknown, actives = true, surCollectes: (o: boolean) => void = rien) {
  return render(
    <Corpus collectesActives={actives} surCollectes={surCollectes} dossier="" resultats={null}
      etat={lireEtatCorpus({ a_jour: true, collectes })} surChoisirDossier={rien} surRevenirDefaut={rien}
      surOuvrirDossier={rien} surReindexer={rien} surChercher={rien} surEffacer={rien} />,
  )
}

describe('Mes collectes (lot 19-50)', () => {
  afterEach(cleanup)

  it('montre le nombre de fiches, la date, et se coupe', () => {
    const surCollectes = vi.fn()
    montrer({ presentes: true, prete: true, fiches: 31831, mise_a_jour: '2027-01-01T22:00:00+0000' }, true, surCollectes)
    expect(screen.getByLabelText('Mes collectes').textContent).toMatch(/31.831 fiches, mises à jour le/)
    fireEvent.click(screen.getByRole('button', { name: 'SAM s’en sert' }))
    expect(surCollectes).toHaveBeenCalledWith(false)
  })

  it('montre l’avancement de la première préparation, et la panne sans bloquer', () => {
    montrer({ presentes: true, en_cours: true, total: 1000, reste: 400 })
    expect(screen.getByText(/600 fiches sur 1.000/)).toBeTruthy()
    cleanup()
    montrer({ presentes: true, prete: true, fiches: 5, erreur: 'mise à jour impossible' })
    expect(screen.getByText(/SAM garde la copie actuelle/)).toBeTruthy()
  })

  it('reste invisible sans copie sur le PC', () => {
    montrer({ presentes: false })
    expect(screen.queryByLabelText('Mes collectes')).toBeNull()
  })

  it('dit les valeurs sans preuve (lot 19-52), gardées après la fin du tour', () => {
    render(<NonVerifie valeurs={['48 V', '4,82 M XOF']} />)
    expect(screen.getByRole('note').textContent).toContain('Non vérifié : 48 V, 4,82 M XOF.')
    const etat = scrollbackReducer(etatInitial(), { type: 'tourFin', meta: { repondu: true, temps: 1, non_verifie: ['48 V'] } as MetaTour })
    expect(etat.blocs.at(-1)?.nonVerifie).toEqual(['48 V'])
  })

  it('montre les sources de la réponse, cliquables seulement avec une adresse', () => {
    render(<SourcesReponse sources={[
      { titre: 'Onduleurs (2026-12-18)', url: 'https://www.aopl.tech/a' }, { titre: 'Guide UPS', url: '' }]} />)
    expect(screen.getAllByRole('button')).toHaveLength(1)
    expect(screen.getByRole('button').textContent).toBe('aopl.tech · Onduleurs (2026-12-18)')
    expect(screen.getByText('Guide UPS')).toBeTruthy()
  })
})
