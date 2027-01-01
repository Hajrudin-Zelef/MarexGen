// Lot 19-35 : page « Résumés du matin » — jours groupés par mois, plus
// récent ouvert seul, ancien résumé sans blocs, page vide, « Refaire »
// reste sur la page et affiche le nouveau à resume_pret.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'

vi.mock('./wails', () => {
  const cache = new Map<string, ReturnType<typeof vi.fn>>()
  const app = new Proxy(
    {},
    {
      get: (_cible, prop) => {
        if (typeof prop !== 'string') return undefined
        if (!cache.has(prop)) cache.set(prop, vi.fn(async () => undefined))
        return cache.get(prop)
      },
    },
  )
  return { app, souscrire: vi.fn(), surDepotFichiers: vi.fn() }
})

import Chat from './Chat'
import ResumesMatin from './components/panneaux/ResumesMatin'
import { app, souscrire } from './wails'
import type { SessionInfo } from './wails'
import { PARAMETRES_DEFAUT } from './parametres'
import { dateEnLettres, grouperParMois, joursResumes, type ResumePage } from './resumes'

const ecouteurs = new Map<string, (data: unknown) => void>()

function emettre(nomPont: string, data: Record<string, unknown> = {}): void {
  const cb = ecouteurs.get(`pont:${nomPont}`)
  if (!cb) throw new Error(`aucun abonné à pont:${nomPont}`)
  act(() => cb(data))
}

const SESSIONS: SessionInfo[] = [
  { id: 'r1', titre: 'Résumé du matin — 31/12/2026', 'modifié': '2026-12-31T06:00:00Z', resume: true },
  { id: 'r2', titre: 'Résumé du matin — 30/12/2026', 'modifié': '2026-12-30T06:00:00Z', resume: true },
  { id: 'd1', titre: 'Discussion normale', 'modifié': '2026-12-31T10:00:00Z' },
]

const RESUME: ResumePage = {
  id: 'r1',
  titre: 'Résumé du matin — 31/12/2026',
  date: '2026-12-31',
  priorite: 'Finir le devis',
  texte: 'Bonjour, voici **important** aujourd’hui.\n\n- Premier point',
  donnees: {
    date: '2026-12-31',
    rendez_vous: ['10:00 Rendez-vous'],
    taches: ['Tâche une', 'Tâche deux'],
    retards: ['Un retard'],
    semaine: [],
    rappels: ['15:00 Appeler'],
    alertes: [],
    pc: ['PC allumé', 'Disque C', 'Mémoire'],
  },
}

beforeEach(() => {
  localStorage.clear()
  ecouteurs.clear()
  vi.mocked(souscrire).mockImplementation((nom: string, cb: (data: unknown) => void) => {
    ecouteurs.set(nom, cb)
    return () => {
      ecouteurs.delete(nom)
    }
  })
  vi.mocked(app.ListerSessions).mockResolvedValue(SESSIONS)
  vi.mocked(app.ParametresLire).mockResolvedValue({ ...PARAMETRES_DEFAUT })
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

async function ouvrirChat(): Promise<void> {
  render(<Chat surDeconnexion={vi.fn()} />)
  await screen.findByText('Discussions')
  fireEvent.click(screen.getByRole('button', { name: 'Demander à SAM' })) // de l’Accueil au chat
  await waitFor(() => expect(ecouteurs.has('pont:erreur')).toBe(true))
}

function rendrePage(extra: Partial<Parameters<typeof ResumesMatin>[0]> = {}) {
  const surChoisir = vi.fn()
  const surRefaire = vi.fn()
  const surParler = vi.fn()
  const surEcouter = vi.fn()
  const surOuvrirAgenda = vi.fn()
  const surOuvrirTaches = vi.fn()
  const surOuvrirMonPC = vi.fn()
  render(
    <ResumesMatin
      sessions={SESSIONS}
      resume={RESUME}
      surChoisir={surChoisir}
      surRefaire={surRefaire}
      surParler={surParler}
      surEcouter={surEcouter}
      surOuvrirAgenda={surOuvrirAgenda}
      surOuvrirTaches={surOuvrirTaches}
      surOuvrirMonPC={surOuvrirMonPC}
      {...extra}
    />,
  )
  return { surChoisir, surRefaire, surParler, surEcouter, surOuvrirAgenda, surOuvrirTaches, surOuvrirMonPC }
}

describe('lot 19-35 : logique des jours et mois', () => {
  it('même jour : montrer le plus récent, sans supprimer les autres', () => {
    const sessions: SessionInfo[] = [
      { id: 'vieux', titre: 'Résumé du matin — 31/12/2026', 'modifié': '2026-12-31T06:00:00Z', resume: true },
      { id: 'recent', titre: 'Résumé du matin — 31/12/2026', 'modifié': '2026-12-31T09:00:00Z', resume: true },
      { id: 'autre', titre: 'Résumé du matin — 30/12/2026', 'modifié': '2026-12-30T06:00:00Z', resume: true },
      { id: 'normale', titre: 'Discussion', 'modifié': '2026-12-31T11:00:00Z' },
    ]
    const jours = joursResumes(sessions)
    expect(jours.map((j) => [j.date, j.session.id])).toEqual([
      ['2026-12-31', 'recent'],
      ['2026-12-30', 'autre'],
    ])
    expect(sessions).toHaveLength(4) // rien n'est supprimé
    expect(grouperParMois(jours)[0]?.jours).toHaveLength(2)
    expect(dateEnLettres('2026-12-31')).toBe('jeudi 31 décembre 2026')
  })
})

describe('lot 19-35 : écran Résumés du matin', () => {
  it('liste les jours, date en lettres, priorité, markdown et blocs depuis donnees', () => {
    const actions = rendrePage()
    expect(screen.getAllByText('décembre 2026').length).toBeGreaterThan(0)
    expect(screen.getAllByText('31 décembre 2026').length).toBeGreaterThan(0)
    expect(screen.getAllByText('30 décembre 2026').length).toBeGreaterThan(0)
    expect(screen.getByText('jeudi 31 décembre 2026').tagName).toBe('TIME')
    expect(screen.getByText('Priorité')).toBeTruthy()
    expect(screen.getByText('Finir le devis')).toBeTruthy()
    expect(screen.getByText('important').tagName).toBe('STRONG')

    const rdv = screen.getByRole('button', { name: /Rendez-vous/ })
    expect(rdv.textContent).toContain('1')
    const taches = screen.getByRole('button', { name: /Tâches et retards/ })
    expect(taches.textContent).toContain('3')
    expect(taches.textContent).toContain('En retard : Un retard')
    expect(taches.textContent).toContain('Tâche deux')
    const pc = screen.getByRole('button', { name: /Ton PC/ })
    expect(pc.textContent).toContain('Disque C')
    fireEvent.click(rdv)
    expect(actions.surOuvrirAgenda).toHaveBeenCalled()
    fireEvent.click(taches)
    expect(actions.surOuvrirTaches).toHaveBeenCalled()
    fireEvent.click(pc)
    expect(actions.surOuvrirMonPC).toHaveBeenCalled()

    fireEvent.click(screen.getByRole('button', { name: 'Refaire le résumé' }))
    expect(actions.surRefaire).toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'En parler avec SAM' }))
    expect(actions.surParler).toHaveBeenCalledWith('r1')
    fireEvent.click(screen.getByRole('button', { name: 'Écouter' }))
    expect(actions.surEcouter).toHaveBeenCalledWith('r1', RESUME.texte)
    fireEvent.click(screen.getByRole('button', { name: /30 décembre 2026/ }))
    expect(actions.surChoisir).toHaveBeenCalledWith('r2')
  })

  it('ancien résumé : pas de priorité, pas de blocs', () => {
    rendrePage({
      resume: {
        ...RESUME, priorite: '', donnees: null, texte: 'Texte ancien.',
      },
    })
    expect(screen.getByText('Texte ancien.')).toBeTruthy()
    expect(screen.queryByText('Priorité')).toBeNull()
    expect(screen.queryByText('Rendez-vous')).toBeNull()
    expect(screen.queryByText('Tâches et retards')).toBeNull()
    expect(screen.queryByText('Ton PC')).toBeNull()
  })

  it('page vide : une phrase et « Faire le résumé maintenant »', () => {
    const actions = rendrePage({ sessions: [], resume: null })
    expect(screen.getByText("Aucun résumé du matin pour l'instant.")).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Faire le résumé maintenant' }))
    expect(actions.surRefaire).toHaveBeenCalled()
  })

  it('chargement et erreur : phrases claires, jamais une page blanche', () => {
    rendrePage({ sessions: [], resume: null, chargement: true })
    expect(screen.getByText('Chargement du résumé…')).toBeTruthy()
    cleanup()
    rendrePage({ sessions: [], resume: null, erreur: "Le résumé n'a pas pu être lu." })
    expect(screen.getByRole('alert').textContent).toContain("Le résumé n'a pas pu être lu.")
    cleanup()
    rendrePage({ modulesEteints: ['agenda'] })
    expect(screen.queryByText('Rendez-vous')).toBeNull()
    expect(screen.queryByText('Tâches et retards')).toBeNull()
    expect(screen.getByText('Ton PC')).toBeTruthy()
    cleanup()
    rendrePage({ modulesEteints: ['monpc'] })
    expect(screen.getByText('Rendez-vous')).toBeTruthy()
    expect(screen.queryByText('Ton PC')).toBeNull()
  })

  it('suites en un clic et tâches proposées absentes du texte, listes bornées comptées', () => {
    rendrePage({ resume: {
      ...RESUME, texte: 'Voilà.\n\nTÂCHE PROPOSÉE : Appeler\n\nOn commence ?\nCHOIX : Oui | Non | Plus tard',
      donnees: { ...RESUME.donnees!, taches: [], retards: ['a', 'b', 'c', 'd', '… et 4 de plus'] },
    } })
    expect(screen.queryByText(/CHOIX|TÂCHE PROPOSÉE/)).toBeNull()
    const bloc = screen.getByRole('button', { name: /Tâches et retards/ })
    expect(bloc.textContent).toContain('8')
    expect(bloc.textContent).toContain('et 5 de plus')
  })

  it('préparation en cours : dite sur le bouton, qui se bloque', () => {
    rendrePage({ enPreparation: true })
    expect((screen.getByRole('button', { name: 'SAM prépare le résumé…' }) as HTMLButtonElement).disabled).toBe(true)
  })

  it('point sur le résumé pas encore lu', () => {
    rendrePage({ resumeNouveau: true })
    expect(screen.getByRole('img', { name: 'Résumé pas encore lu' })).toBeTruthy()
    cleanup()
    rendrePage({ resumeNouveau: false })
    expect(screen.queryByRole('img', { name: 'Résumé pas encore lu' })).toBeNull()
  })
})

describe('lot 19-35 : page dans Chat, plus récent ouvert seul, Refaire reste', () => {
  it('ouvre le plus récent et affiche le résumé reçu', async () => {
    await ouvrirChat()
    fireEvent.click(screen.getByRole('button', { name: 'Suivi' }))
    fireEvent.click(screen.getByRole('button', { name: /Résumés du matin/ }))
    await waitFor(() => expect(app.LireResume).toHaveBeenCalledWith('r1'))
    expect(document.querySelector('.page-resumes')).toBeTruthy()
    expect(document.querySelector('.chat-contenu')?.className).toContain('chat-masque')
    emettre('ok', { resume_page: RESUME })
    expect(await screen.findByText('Finir le devis')).toBeTruthy()
    expect(screen.getByText('jeudi 31 décembre 2026')).toBeTruthy()
  })

  it('Refaire le résumé reste sur la page et affiche le nouveau à resume_pret', async () => {
    await ouvrirChat()
    fireEvent.click(screen.getByRole('button', { name: 'Suivi' }))
    fireEvent.click(screen.getByRole('button', { name: /Résumés du matin/ }))
    await waitFor(() => expect(app.LireResume).toHaveBeenCalledWith('r1'))
    emettre('ok', { resume_page: RESUME })
    await screen.findByText('Finir le devis')
    fireEvent.click(screen.getByRole('button', { name: 'Refaire le résumé' }))
    expect(app.LancerResumeMatin).toHaveBeenCalledTimes(1)
    expect(document.querySelector('.page-resumes')).toBeTruthy()
    emettre('resume_pret', { session: 'r3', titre: 'Résumé du matin — 31/12/2026', discret: false })
    await waitFor(() => expect(app.LireResume).toHaveBeenCalledWith('r3'))
    emettre('ok', {
      resume_page: { ...RESUME, id: 'r3', texte: 'Nouveau résumé prêt.', priorite: 'Nouvelle priorité' },
    })
    expect(await screen.findByText('Nouveau résumé prêt.')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Refaire le résumé' })).toBeTruthy()
    expect(document.querySelector('.chat-contenu')?.className).toContain('chat-masque')
  })

  it('lecture refusée : dite sur la page, pas dans la discussion', async () => {
    await ouvrirChat()
    fireEvent.click(screen.getByRole('button', { name: 'Suivi' }))
    fireEvent.click(screen.getByRole('button', { name: /Résumés du matin/ }))
    await waitFor(() => expect(app.LireResume).toHaveBeenCalledWith('r1'))
    emettre('erreur', { id: 9, message: 'résumé introuvable' })
    expect(screen.getByRole('alert').textContent).toBe('résumé introuvable')
    expect(screen.getAllByText('résumé introuvable')).toHaveLength(1)
  })

  it('la carte de l’accueil « Ton résumé du matin » ouvre la page', async () => {
    const d = new Date()
    const aujourdhui = `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}/${d.getFullYear()}`
    vi.mocked(app.ListerSessions).mockResolvedValue([
      { id: 'r-jour', titre: `Résumé du matin — ${aujourdhui}`, 'modifié': new Date().toISOString(), resume: true },
    ])
    await ouvrirChat()
    fireEvent.click(screen.getByRole('button', { name: 'Accueil' }))
    const carte = await screen.findByRole('button', { name: /Ton résumé du matin/ })
    fireEvent.click(carte)
    await waitFor(() => expect(app.LireResume).toHaveBeenCalledWith('r-jour'))
    expect(document.querySelector('.page-resumes')).toBeTruthy()
  })
})
