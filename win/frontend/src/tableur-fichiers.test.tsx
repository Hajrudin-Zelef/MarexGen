// Fermer, supprimer, ouvrir un fichier du PC, ruban replié, filigrane.
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import Tableur from './components/panneaux/Tableur'
import { app } from './wails'
import { formaterValeur } from './tableur'

vi.mock('./wails', () => ({ app: { TableurOutil: vi.fn(), TableurOuvrirPC: vi.fn(), IconeFichier: vi.fn() } }))
const outil = vi.mocked(app.TableurOutil)
const appels = (commande: string) => outil.mock.calls.filter((a) => a[0] === commande).map((a) => a[1] as Record<string, any>)
const case_ = (ref: string) => document.querySelector(`[data-ref="${ref}"]`) as HTMLElement
const bouton = (name: string | RegExp) => fireEvent.click(screen.getByRole('button', { name }))
const repondre = async (titre: RegExp, choix: string) => {
  const q = await screen.findByRole('alertdialog', { name: titre })
  fireEvent.click(within(q).getByRole('button', { name: choix }))
}
const ecrire = (ref: string, texte: string) => {
  fireEvent.mouseDown(case_(ref)); fireEvent.mouseUp(window)
  const barre = screen.getByLabelText('Barre de formule')
  fireEvent.change(barre, { target: { value: texte } })
  fireEvent.keyDown(barre, { key: 'Enter' })
}
const duPC = { classeur: { feuilles: [{ nom: 'F', cellules: { A1: { v: 'PC' } } }], feuilleActive: 0 }, nom: 'Budget.xlsx', avertissements: [], origine: 'id1', empreinte: 'e1', pertes: ['liens cliquables'] }

describe('fichiers du Tableur', () => {
  beforeEach(() => {
    vi.clearAllMocks(); localStorage.clear()
    outil.mockImplementation(async (c) => (c === 'enregistrer' ? { nom: 'x.xlsx', chemin: 'documents/tableurs/2027/x.xlsx', annee: 2027 } : c === 'enregistrer-original' ? { nom: 'Budget.xlsx', empreinte: 'e2' } : {}))
    vi.mocked(app.TableurOuvrirPC).mockResolvedValue(duPC as never)
    vi.mocked(app.IconeFichier).mockResolvedValue('')
    render(<Tableur visible surDemanderSam={() => true} propositionSam={null} surPropositionSamTraitee={vi.fn()} surCreerDevis={vi.fn()} />)
  })
  afterEach(cleanup)
  const fichier = () => fireEvent.click(screen.getByRole('tab', { name: 'Fichier' }))

  it('ruban replié au départ, ouvert par un onglet ; filigrane même sur feuille vide', () => {
    expect(document.querySelector('.ruban')).toBeNull()
    expect(document.querySelector('.tableur-etiquette-page')!.textContent).toBe('Page 1')
    fichier()
    expect(screen.getByRole('button', { name: 'Ouvrir depuis le PC…' }).textContent).toBe('Ouvrir un fichier')
  })
  it('fermer : Annuler garde tout, Non efface sans enregistrer, le brouillon part', async () => {
    ecrire('A1', 'x'); fichier()
    bouton('Fermer le classeur'); await repondre(/Sauvegarder/, 'Annuler')
    expect(case_('A1').textContent).toBe('x')
    bouton('Fermer le classeur'); await repondre(/Sauvegarder/, 'Non')
    await waitFor(() => expect(case_('A1').textContent).toBe(''))
    await waitFor(() => expect(appels('brouillon-supprimer')).toHaveLength(1))
    expect(appels('enregistrer')).toHaveLength(0)
  })
  it('fermer : Oui enregistre ; si l’enregistrement échoue, rien n’est fermé', async () => {
    ecrire('A1', 'x'); fichier()
    outil.mockResolvedValueOnce({ erreur: 'disque plein' })
    bouton('Fermer le classeur'); await repondre(/Sauvegarder/, 'Oui')
    await screen.findByText('disque plein')
    expect(case_('A1').textContent).toBe('x')
    bouton('Fermer le classeur'); await repondre(/Sauvegarder/, 'Oui')
    await waitFor(() => expect(case_('A1').textContent).toBe(''))
  })
  it('supprimer : avertissement, Non ne touche à rien, Oui supprime le fichier enregistré', async () => {
    ecrire('A1', 'x'); fichier()
    bouton('Enregistrer en Excel')
    await screen.findByText(/^Enregistré/)
    bouton('Supprimer le classeur'); await repondre(/Supprimer/, 'Non')
    expect(appels('supprimer')).toHaveLength(0)
    bouton('Supprimer le classeur'); await repondre(/Supprimer/, 'Oui')
    await waitFor(() => expect(appels('supprimer')).toEqual([{ chemin: 'documents/tableurs/2027/x.xlsx' }]))
    await waitFor(() => expect(case_('A1').textContent).toBe(''))
  })
  it('fichier du PC : ouvert directement, enregistré dans l’original après un seul accord', async () => {
    fichier(); bouton('Ouvrir depuis le PC…')
    await waitFor(() => expect(case_('A1').textContent).toBe('PC'))
    expect((screen.getByLabelText('Nom du classeur') as HTMLInputElement).value).toBe('Budget')
    ecrire('A2', '5'); bouton('Enregistrer en Excel')
    expect(await screen.findByText(/liens cliquables/)).toBeTruthy()
    await repondre(/fichier du PC/, 'Oui')
    await waitFor(() => expect(appels('enregistrer-original')[0]).toMatchObject({ origine: 'id1', empreinte: 'e1', premiere: true }))
    await screen.findByText(/Enregistré dans ton fichier/)
    ecrire('A3', '6'); bouton('Enregistrer en Excel')
    await waitFor(() => expect(appels('enregistrer-original')[1]).toMatchObject({ empreinte: 'e2', premiere: false }))
    expect(appels('enregistrer')).toHaveLength(0)
  })
  it('heures et durées affichées comme dans Excel', () => {
    const f = (valeur: number, format: 'heure' | 'duree' | 'date', codeExcel?: string) => formaterValeur({ valeur }, { format, codeExcel })
    expect([f(57.75 / 24, 'duree'), f(0, 'duree'), f(-0.5, 'duree'), f(8.5 / 24, 'heure'), f(1.5, 'duree', '[h]:mm:ss')]).toEqual(['57:45', '00:00', '-12:00', '08:30', '36:00:00'])
    expect(f(46000.5, 'date', 'dd/mm/yyyy hh:mm')).toBe('09/12/2025 12:00')
  })
  it('titres figés : au-dessus des lignes, sous les lettres, seulement après défilement', async () => {
    vi.mocked(app.TableurOuvrirPC).mockResolvedValue({ ...duPC, classeur: { feuilles: [{ ...duPC.classeur.feuilles[0], figerLigne: true }], feuilleActive: 0 } } as never)
    fichier(); bouton('Ouvrir depuis le PC…')
    await waitFor(() => expect(case_('A1').textContent).toBe('PC'))
    expect(document.querySelector('.tableur-fige-ligne')).toBeNull()
    const grille = document.querySelector('.tableur-grille') as HTMLElement
    grille.scrollTop = 240; fireEvent.scroll(grille)
    const fige = document.querySelector('.tableur-colle.haut .tableur-fige-ligne') as HTMLElement
    expect(fige.textContent).toBe('PC')
    expect(fige.style.top).toBe((document.querySelector('.tableur-colle.haut .tableur-entete-col') as HTMLElement).style.height)
  })
  it('fichier avec graphiques : copie proposée, jamais l’original', async () => {
    vi.mocked(app.TableurOuvrirPC).mockResolvedValue({ ...duPC, origine: undefined, avertissements: ['Graphiques non gardés'] } as never)
    fichier(); bouton('Ouvrir depuis le PC…')
    await repondre(/ne sera pas gardée/, 'Ouvrir une copie')
    await waitFor(() => expect((screen.getByLabelText('Nom du classeur') as HTMLInputElement).value).toBe('Budget (copie)'))
  })
})
