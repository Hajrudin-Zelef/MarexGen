// Lot 19-51 partie C : écran des agents — bloc dans la discussion,
// pastilles non-lus, volet Paramètres > Agents, hook, méta Données.
import { act, cleanup, fireEvent, render, renderHook, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import BlocAgents from './components/BlocAgents'
import { ListeDiscussions } from './components/Discussions'
import Sidebar from './components/Sidebar'
import ParametresAgents from './components/panneaux/ParametresAgents'
import { lireBlocAgents, lignesDonneesAgents } from './agents'
import {
  PARAMETRES_DEFAUT, appliquerReglageAgents, resoudreAgents,
  type AgentsDefauts, type Parametres,
} from './parametres'
import { libelleMessageUtilisateur } from './taches'
import { formaterMeta, scrollbackReducer, etatInitial } from './scrollback/reducteur'
import { useAgents } from './chat/useAgents'
import type { SessionInfo } from './wails'

const abonnes = new Map<string, (d: Record<string, unknown>) => void>()
const commandes: Array<[string, ...unknown[]]> = []

vi.mock('./wails', () => ({
  souscrire: (nom: string, cb: (d: Record<string, unknown>) => void) => {
    abonnes.set(nom, cb)
    return () => abonnes.delete(nom)
  },
  app: {
    OuvrirLien: vi.fn(async () => undefined),
    AgentsRepondreMaintenant: vi.fn(async (id: string) => { commandes.push(['repondre', id]) }),
    AgentsArreter: vi.fn(async (id: string) => { commandes.push(['arreter', id]) }),
    AgentsEtat: vi.fn(async (s: string) => { commandes.push(['etat', s]) }),
    FenetreEtat: vi.fn(async (p: boolean, page: string, d: string) => {
      commandes.push(['fenetre', p, page, d])
    }),
    DiscussionLue: vi.fn(async (s: string) => { commandes.push(['lue', s]) }),
  },
}))

afterEach(() => {
  cleanup()
  abonnes.clear()
  commandes.length = 0
  vi.useRealTimers()
})

const blocBrut = {
  groupe_id: 'g1',
  session: 's1',
  titre: 'Prix et autonomie',
  etat: 'en_cours',
  apres_messages: 3,
  lance_le: 1_700_000_000,
  ligne_forfait: null,
  lignes: [
    {
      agent: 'acheteur', nom: 'Acheteur', titre: 'Prix onduleur', etat: 'travaille',
      duree_s: 12, modele: '', fournisseur: '', resume: '', sources: [],
      cout: null, raison: '',
    },
    {
      agent: 'energie', nom: 'Ingénieur énergie', titre: 'Autonomie', etat: 'fini',
      duree_s: 34, modele: 'fournisseur/modele-x', fournisseur: 'Fournisseur',
      resume: 'RÉPONSE : 2 heures.', cout: 0.0012, raison: '',
      sources: [{ titre: 'Fiche exemple', url: 'https://exemple.invalid/fiche', date: '2026' }],
    },
  ],
}

describe('bloc des agents dans la discussion', () => {
  it('une ligne par agent : nom, état, temps ; clic ouvre résumé et sources', () => {
    const bloc = lireBlocAgents(blocBrut)
    expect(bloc).not.toBeNull()
    render(<BlocAgents bloc={bloc!} />)
    expect(screen.getByText('Acheteur')).toBeTruthy()
    expect(screen.getByText('travaille')).toBeTruthy()
    expect(screen.getByText('a fini')).toBeTruthy()
    expect(screen.getByText('34 s')).toBeTruthy()
    const ligne = screen.getByRole('button', { name: /Ingénieur énergie/ })
    expect(ligne.getAttribute('aria-expanded')).toBe('false')
    expect(screen.queryByText(/RÉPONSE : 2 heures/)).toBeNull()
    fireEvent.click(ligne)
    expect(ligne.getAttribute('aria-expanded')).toBe('true')
    expect(screen.getByText('Autonomie')).toBeTruthy()
    expect(screen.getByText(/RÉPONSE : 2 heures/)).toBeTruthy()
    expect(screen.getByText(/Fiche exemple/)).toBeTruthy()
    fireEvent.click(ligne)
    expect(screen.queryByText(/RÉPONSE : 2 heures/)).toBeNull()
  })

  it('boutons Répondre maintenant et Arrêter pendant le travail', () => {
    const bloc = lireBlocAgents(blocBrut)!
    const repondre = vi.fn()
    const arreter = vi.fn()
    render(<BlocAgents bloc={bloc} surRepondreMaintenant={repondre} surArreter={arreter} />)
    fireEvent.click(screen.getByRole('button', { name: 'Répondre maintenant' }))
    fireEvent.click(screen.getByRole('button', { name: 'Arrêter' }))
    expect(repondre).toHaveBeenCalledWith('g1')
    expect(arreter).toHaveBeenCalledWith('g1')
  })

  it('groupe arrêté : ligne « Agents arrêtés », plus de boutons ; forfait dit', () => {
    const bloc = lireBlocAgents({
      ...blocBrut, etat: 'arrete',
      ligne_forfait: 'Forfait OpenCode épuisé, les agents passent sur DeepSeek.',
      lignes: blocBrut.lignes.map((l) => ({ ...l, etat: 'arrete' })),
    })!
    render(<BlocAgents bloc={bloc} />)
    expect(screen.getByText('Agents arrêtés')).toBeTruthy()
    expect(screen.getByText(/Forfait OpenCode épuisé/)).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Arrêter' })).toBeNull()
  })

  it('le temps avance à l’écran seulement, seconde par seconde', () => {
    vi.useFakeTimers()
    vi.setSystemTime(1_700_000_012_000)
    const bloc = lireBlocAgents(blocBrut)!
    render(<BlocAgents bloc={bloc} />)
    expect(screen.getByText('12 s')).toBeTruthy()
    act(() => { vi.advanceTimersByTime(3000) })
    expect(screen.getByText('15 s')).toBeTruthy()
  })

  it('un bloc illisible est refusé sans planter', () => {
    expect(lireBlocAgents(null)).toBeNull()
    expect(lireBlocAgents({ groupe_id: 'g' })).toBeNull()
    expect(lireBlocAgents({ ...blocBrut, lignes: [] })).toBeNull()
  })
})

describe('messages non lus', () => {
  const session = (id: string, titre: string, non_lus?: number): SessionInfo => ({
    id, titre, 'modifié': new Date().toISOString(), non_lus,
  })

  it('pastille avec le nombre, 99+ au-dessus, nom accessible', () => {
    render(
      <ListeDiscussions
        sessions={[session('a', 'Première', 3), session('b', 'Deuxième', 150), session('c', 'Troisième')]}
        surOuvrir={() => undefined}
        surSupprimer={() => undefined}
        surRenommer={() => undefined}
      />,
    )
    expect(screen.getByText('3')).toBeTruthy()
    expect(screen.getByText('99+')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Première, 3 messages non lus' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Troisième' })).toBeTruthy()
  })

  it('liste repliée : point sur le bouton discussions, nombre dit', () => {
    const { container } = render(
      <Sidebar
        sessions={[]}
        pageActive="accueil"
        surPage={() => undefined}
        surPanneau={() => undefined}
        surNouvelleSession={() => undefined}
        surOuvrirSession={() => undefined}
        surDemanderSuppression={() => undefined}
        surRenommerSession={() => undefined}
        modeleActif={null}
        relance={null}
        surDeconnexion={() => undefined}
        surActualiser={() => undefined}
        nonLusPoint
        nonLusTotal={3}
      />,
    )
    expect(container.querySelector('.nav-point-non-lus')).not.toBeNull()
    expect(screen.getByRole('button', { name: 'Parler à SAM, 3 messages non lus' })).toBeTruthy()
  })
})

const DEFAUTS: AgentsDefauts = {
  actifs: true,
  mode_chat: 'necessaire',
  monnaie: 'XOF',
  agents: Object.fromEntries(
    ['web', 'corpus', 'lecteur', 'logs', 'acheteur', 'reseau', 'energie',
      'copieurs', 'appels_offres', 'verificateur'].map((id) => [id, {
      id,
      actif: true,
      nom: `Agent ${id}`,
      quand: `quand ${id}`,
      instructions: `Instructions ${id}`,
      sources: id === 'verificateur' ? [] : ['internet'],
      mots_max: 150,
      modele: 'automatique',
    }]),
  ) as AgentsDefauts['agents'],
}

describe('réglages des agents : seulement les changements', () => {
  it('résolution : défauts, changement gardé, valeur fausse reprise', () => {
    const resolus = resoudreAgents(
      {
        monnaie: 'EUR',
        agents: {
          acheteur: { actif: false, nom: 'Prix maison', mots_max: 99999, inconnu: 1 },
          inconnu: { actif: false },
        },
      } as never,
      DEFAUTS, undefined, ['XOF', 'EUR'],
    )
    expect(resolus.monnaie).toBe('EUR')
    expect(resolus.agents).toHaveLength(10)
    expect(resolus.agents[0]?.id).toBe('web')
    const acheteur = resolus.agents.find((a) => a.id === 'acheteur')!
    expect(acheteur.actif).toBe(false)
    expect(acheteur.nom).toBe('Prix maison')
    expect(acheteur.mots_max).toBe(150) // fausse : défaut repris
    expect(resolus.modifies.acheteur).toEqual(['actif', 'nom'])
  })

  it('remettre la valeur d’origine efface le changement', () => {
    const changements = appliquerReglageAgents(
      {}, DEFAUTS, ['agents', 'web', 'nom'], 'Chercheur maison')
    expect(changements).toEqual({ agents: { web: { nom: 'Chercheur maison' } } })
    const retour = appliquerReglageAgents(
      changements, DEFAUTS, ['agents', 'web', 'nom'], 'Agent web')
    expect(retour).toEqual({})
    const faux = appliquerReglageAgents({}, DEFAUTS, ['agents', 'web', 'mots_max'], 10)
    expect(faux).toEqual({})
  })
})

describe('volet Paramètres > Agents', () => {
  const parametres = (agents?: Parametres['agents']): Parametres => ({
    ...PARAMETRES_DEFAUT,
    agents: agents ?? {},
    agents_defauts: DEFAUTS,
    agents_monnaies: ['XOF', 'EUR', 'USD'],
  })

  it('haut du volet : interrupteur, mode Chat, monnaie, lien sites existant', () => {
    const surParametre = vi.fn()
    const surSection = vi.fn()
    render(
      <ParametresAgents
        parametres={parametres()}
        surParametre={surParametre}
        modeles={[{ label: 'Modèle X', fournisseur: 'Fournisseur', prioritaire: true, ref: 'fournisseur/modele-x' }]}
        surSection={surSection}
      />,
    )
    expect(screen.getByRole('button', { name: 'Agents allumés' }).getAttribute('aria-pressed')).toBe('true')
    fireEvent.click(screen.getByRole('tab', { name: 'Réglages' }))
    fireEvent.click(screen.getByRole('button', { name: 'Seulement si je le demande' }))
    expect(surParametre).toHaveBeenCalledWith('agents', { mode_chat: 'demande' })
    fireEvent.change(screen.getByLabelText('Monnaie des prix'), { target: { value: 'EUR' } })
    expect(surParametre).toHaveBeenCalledWith('agents', { monnaie: 'EUR' })
    expect(screen.getByRole('option', { name: 'FCFA (XOF)' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Voir les sites fournisseurs' }))
    expect(surSection).toHaveBeenCalledWith('documents')
    // Les 10 agents sont là, vérificateur sans source par défaut.
    fireEvent.click(screen.getByRole('tab', { name: 'Les 10 agents' }))
    expect(screen.getByRole('button', { name: /^▸ Agent verificateur$/ })).toBeTruthy()
  })

  it('un agent : éteindre, sources, modèle, retour à l’original confirmé', () => {
    const surParametre = vi.fn()
    render(
      <ParametresAgents
        parametres={parametres({ agents: { acheteur: { nom: 'Prix maison' } } })}
        surParametre={surParametre}
        modeles={[{ label: 'Modèle X', fournisseur: 'Fournisseur', prioritaire: true, ref: 'fournisseur/modele-x' }]}
        surSection={() => undefined}
      />,
    )
    fireEvent.click(screen.getByRole('button', { name: /^▸ Prix maison$/ }))
    expect(screen.getByLabelText('Nom')).toBeTruthy()
    expect(screen.getByLabelText('Quand l’appeler')).toBeTruthy()
    expect(screen.getByLabelText('Instructions')).toBeTruthy()
    fireEvent.click(screen.getByLabelText('Collectes'))
    expect(surParametre).toHaveBeenCalledWith('agents', {
      agents: { acheteur: { nom: 'Prix maison', sources: ['internet', 'collectes'] } },
    })
    fireEvent.change(screen.getByLabelText(/Modèle/), { target: { value: 'fournisseur/modele-x' } })
    expect(surParametre).toHaveBeenCalledWith('agents', {
      agents: { acheteur: { nom: 'Prix maison', modele: 'fournisseur/modele-x' } },
    })
    // Retour à l'original : confirmation d'abord, rien avant.
    surParametre.mockClear()
    fireEvent.click(screen.getByRole('button', { name: 'Revenir à l’original' }))
    expect(surParametre).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Oui, revenir à l’original' }))
    expect(surParametre).toHaveBeenCalledWith('agents', {})
  })

  it('valeur fausse : dite, rien d’enregistré', () => {
    const surParametre = vi.fn()
    render(
      <ParametresAgents
        parametres={parametres()}
        surParametre={surParametre}
        modeles={[]}
        surSection={() => undefined}
      />,
    )
    fireEvent.click(screen.getByRole('button', { name: /^▸ Agent web$/ }))
    const nom = screen.getByLabelText('Nom')
    fireEvent.change(nom, { target: { value: '   ' } })
    fireEvent.blur(nom)
    expect(screen.getByRole('alert')).toBeTruthy()
    expect(surParametre).not.toHaveBeenCalled()
  })
})

describe('données, libellé et correction', () => {
  it('meta agents : temps, modèle, coût, total, inconnu jamais zéro', () => {
    const lignes = lignesDonneesAgents([
      { nom: 'Acheteur', titre: 'Prix', etat: 'fini', duree_s: 34, modele: 'f/m', fournisseur: 'F', cout: 0.0012 },
      { nom: 'Énergie', etat: 'pas_fini', duree_s: 300, cout: null },
    ], 0.0012, true)
    expect(lignes.join('\n')).toContain('Acheteur (Prix) : a fini · 34 s · f/m · F')
    expect(lignes.join('\n')).toContain('coût inconnu')
    expect(lignes.join('\n')).toContain('au moins (un coût est inconnu)')
    const meta = formaterMeta({
      repondu: true, code_execute: false, temps: 5,
      agents: [{ nom: 'Acheteur', etat: 'fini', duree_s: 3, cout: null }],
      agents_cout_total: 0, agents_cout_inconnu: true,
    })
    expect(meta).toContain('Agents :')
    expect(meta).not.toContain('$0.00000\n')
  })

  it('marque résultat : écran seulement « Résultat : titre »', () => {
    expect(libelleMessageUtilisateur('[RÉSULTAT AGENTS — Prix onduleur]\nLe travail…'))
      .toBe('Résultat : Prix onduleur')
    expect(libelleMessageUtilisateur('Bonjour')).toBe('Bonjour')
  })

  it('correction : la réponse en cours disparaît, la figée reste', () => {
    let etat = etatInitial()
    etat = scrollbackReducer(etat, { type: 'messageUtilisateur', texte: 'Question' })
    etat = scrollbackReducer(etat, { type: 'texteDelta', texte: 'Ancienne réponse' })
    etat = scrollbackReducer(etat, { type: 'retirerDerniereReponse' })
    expect(etat.blocs.map((b) => b.contenu)).toEqual(['Question'])
    etat = scrollbackReducer(etat, { type: 'texteDelta', texte: 'Réponse corrigée' })
    etat = scrollbackReducer(etat, {
      type: 'tourFin', meta: { repondu: true, code_execute: false, temps: 1 },
    })
    const avant = etat.blocs.length
    etat = scrollbackReducer(etat, { type: 'retirerDerniereReponse' })
    expect(etat.blocs).toHaveLength(avant)
  })
})

describe('hook useAgents', () => {
  it('événements : bloc, non-lus, correction, fenêtre signalée', () => {
    const sessions: SessionInfo[] = [
      { id: 's1', titre: 'Une', 'modifié': '', non_lus: 0 },
      { id: 's2', titre: 'Deux', 'modifié': '', non_lus: 2 },
    ]
    let sessionsCourantes = sessions
    const envoyer = vi.fn()
    const texteTour = { current: 'ancien' }
    const { result } = renderHook(() => useAgents({
      sessionActive: 's1',
      panneau: null,
      pagePleine: false,
      sessions: sessionsCourantes,
      setSessions: (suite) => {
        sessionsCourantes = typeof suite === 'function'
          ? (suite as (a: SessionInfo[]) => SessionInfo[])(sessionsCourantes)
          : suite
      },
      envoyer,
      texteTour,
      ouvrirSession: vi.fn(),
      allerAuChat: vi.fn(),
    }))
    // Fenêtre signalée, discussion ouverte lue.
    expect(commandes).toContainEqual(['fenetre', true, 'chat', 's1'])
    expect(commandes).toContainEqual(['lue', 's1'])
    act(() => { abonnes.get('pont:agents_etat')?.(blocBrut) })
    expect(result.current.blocsAgents).toHaveLength(1)
    expect(result.current.blocsAgents[0]?.groupe_id).toBe('g1')
    act(() => { abonnes.get('pont:non_lus')?.({ session: 's2', nombre: 5 }) })
    expect(sessionsCourantes.find((s) => s.id === 's2')?.non_lus).toBe(5)
    // Correction dans une autre discussion : rien ne bouge ici.
    act(() => { abonnes.get('pont:agents_correction')?.({ session: 's2', raison: 'chiffres' }) })
    expect(envoyer).not.toHaveBeenCalled()
    act(() => { abonnes.get('pont:agents_correction')?.({ session: 's1', raison: 'chiffres' }) })
    expect(envoyer).toHaveBeenCalledWith({ type: 'retirerDerniereReponse' })
    expect(texteTour.current).toBe('')
    // Résultat prêt dans une autre discussion : ligne discrète.
    act(() => {
      abonnes.get('pont:agents_resultat_pret')?.(
        { session: 's2', groupe_id: 'g9', titre: 'Prix', texte: 'Résultat prêt : Prix' })
    })
    expect(result.current.avisAgents).not.toBeNull()
  })
})
