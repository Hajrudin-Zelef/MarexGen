// Lot 16E « Gardien du PC » (partie écran + SAM) : bloc en haut de
// Mon PC, carte de panne partagée avec le chat, confirmation des
// actions non annulables, résultats exacts de Go, pause des mises à
// jour, inconnus « pas pu vérifier », cases Paramètres > Mon PC.
// Le contrat bindings est celui figé pour le lot (GardienEtat,
// GardienChercher, GardienAppliquer, GardienAnnuler, GardienPanne,
// événement « gardien:maj »).
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'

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

import { app, souscrire } from './wails'
import { BlocGardien } from './components/Gardien'
import { viserPanne } from './gardien-cible'
import { Carte } from './components/Cartes'
import ParametresMonPC from './components/panneaux/ParametresMonPC'
import {
  ETAT_GARDIEN_VIDE,
  REGLAGES_ALERTES_DEFAUT,
  dureeReparationLisible,
  libelleAdminGardien,
  libelleRetourArriere,
  normaliserEtatGardien,
  trierPannes,
} from './monpc'
import type { EtatGardien, PanneGardien } from './monpc'
import { carteValide } from './reponse'
import { reponsePartage } from './partage'
import { texteALire } from './voix'

const ecouteurs = new Map<string, (data: unknown) => void>()
const MAINTENANT = new Date().toISOString()

const PANNE_SPOOLER: PanneGardien = {
  id: 'imprimante-service-arrete',
  domaine: 'imprimante',
  gravite: 'rouge',
  titre: "Le service d'impression est arrêté",
  cause: "Le service Spooler ne tourne pas, Windows ne peut rien imprimer.",
  certitude: 'sûre',
  preuve: `Service Spooler lu arrêté le ${MAINTENANT}.`,
  solution: 'Redémarrer le service d’impression.',
  pageWindows: 'imprimantes',
  reparation: {
    id: 'spooler-demarrer',
    description: 'Démarrer le service d’impression (Spooler).',
    dureeSecondes: 20,
    admin: true,
    redemarrage: false,
    retourArriere: 'sans-objet',
    confirmation: false,
  },
}

const PANNE_FILE: PanneGardien = {
  id: 'imprimante-file-bloquee',
  domaine: 'imprimante',
  gravite: 'orange',
  titre: "Un travail d'impression est bloqué",
  cause: 'Le premier travail de la file bloque les suivants.',
  certitude: 'probable',
  preuve: 'Travail en attente depuis 40 min.',
  solution: 'Vider la file d’impression.',
  reparation: {
    id: 'file-vider',
    description: 'Vider toute la file d’impression.',
    dureeSecondes: 30,
    admin: true,
    redemarrage: false,
    retourArriere: 'non',
    confirmation: true,
  },
}

const PANNE_SON: PanneGardien = {
  id: 'son-muet',
  domaine: 'son',
  gravite: 'info',
  titre: 'Le son est coupé (muet)',
  cause: 'La sortie audio est en muet.',
  certitude: 'sûre',
  preuve: 'Sortie lue en muet.',
  solution: 'Enlever le muet et remettre le volume à 30.',
  reparation: {
    id: 'son-demuet',
    description: 'Enlever le muet, volume à 30.',
    dureeSecondes: 5,
    admin: false,
    redemarrage: false,
    retourArriere: 'oui',
    confirmation: false,
  },
}

function etatGardien(partiel: Partial<EtatGardien> = {}): EtatGardien {
  return {
    ...ETAT_GARDIEN_VIDE,
    diagnosticLe: MAINTENANT,
    pauseMaj: { connue: true, active: false },
    ...partiel,
  }
}

beforeEach(() => {
  ecouteurs.clear()
  vi.mocked(souscrire).mockImplementation((nom: string, cb: (data: unknown) => void) => {
    ecouteurs.set(nom, cb)
    return () => {
      ecouteurs.delete(nom)
    }
  })
  vi.mocked(app.GardienEtat).mockResolvedValue(etatGardien())
  vi.mocked(app.MonPCOuvrirPageWindows).mockResolvedValue({})
  vi.mocked(app.MonPCReglagesAlertes).mockResolvedValue({ ...REGLAGES_ALERTES_DEFAUT })
  vi.mocked(app.MonPCDefinirReglagesAlertes).mockImplementation(async (r) => r)
})

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

describe('lot 16E : bloc Gardien de Mon PC', () => {
  it('pannes graves d’abord, carte complète avant le clic, preuve repliable', async () => {
    vi.mocked(app.GardienEtat).mockResolvedValue(
      etatGardien({ pannes: [PANNE_SON, PANNE_FILE, PANNE_SPOOLER] }),
    )
    render(<BlocGardien />)
    await screen.findByText("Le service d'impression est arrêté")

    const titres = Array.from(document.querySelectorAll('.gardien-panne-titre'))
      .map((e) => e.textContent)
    expect(titres).toEqual([
      "Le service d'impression est arrêté",
      "Un travail d'impression est bloqué",
      'Le son est coupé (muet)',
    ])
    // Gravité écrite, pas seulement la couleur.
    expect(screen.getByText('Grave')).toBeTruthy()
    expect(screen.getByText('Information')).toBeTruthy()
    // Cause + certitude, solution.
    expect(screen.getAllByText(/Cause \(sûre\)/).length).toBe(2)
    expect(screen.getByText(/Cause probable/)).toBeTruthy()
    // Preuve repliable (details fermé au départ).
    const preuve = document.querySelector('.gardien-preuve') as HTMLDetailsElement
    expect(preuve.open).toBe(false)
    expect(within(preuve).getByText(/Service Spooler lu arrêté/)).toBeTruthy()
    // Avant le clic : quoi, durée, droits, retour en arrière.
    expect(screen.getAllByText(/Ce que fera « Appliquer »/).length).toBe(3)
    expect(screen.getByText(/Démarrer le service d’impression \(Spooler\)/)).toBeTruthy()
    expect(screen.getByText('Durée : environ 20 s')).toBeTruthy()
    expect(screen.getAllByText('Windows demandera les droits administrateur').length)
      .toBeGreaterThan(0)
    expect(screen.getByText('Sans droits administrateur')).toBeTruthy()
    expect(screen.getByText(/Retour en arrière sans objet/)).toBeTruthy()
    expect(screen.getByText(/Retour en arrière possible/)).toBeTruthy()
    // « non » dit clairement.
    expect(screen.getByText(/Retour en arrière impossible/)).toBeTruthy()
    // Page Windows par clé fixe.
    fireEvent.click(screen.getByRole('button', { name: 'Ouvrir Imprimantes' }))
    expect(app.MonPCOuvrirPageWindows).toHaveBeenCalledWith('imprimantes')
  })

  it('Appliquer sans confirmation : un clic, identifiants seuls, résultat affiché', async () => {
    vi.mocked(app.GardienEtat).mockResolvedValue(etatGardien({ pannes: [PANNE_SPOOLER] }))
    vi.mocked(app.GardienAppliquer).mockResolvedValue({
      resultat: 'Réparé et vérifié',
      message: 'Le service tourne de nouveau.',
      etat: etatGardien({ pannes: [] }),
    })
    render(<BlocGardien />)
    fireEvent.click(
      await screen.findByRole('button', {
        name: "Appliquer la réparation : Le service d'impression est arrêté",
      }),
    )
    expect(app.GardienAppliquer).toHaveBeenCalledWith(
      'imprimante-service-arrete', 'spooler-demarrer',
    )
    expect(await screen.findByText('Réparé et vérifié')).toBeTruthy()
    expect(screen.getByText(/Le service tourne de nouveau/)).toBeTruthy()
    // État relu renvoyé par Go : la panne a disparu.
    expect(await screen.findByText('Aucune panne trouvée au dernier diagnostic.'))
      .toBeTruthy()
  })

  it('chaque résultat exact de Go est affiché tel quel', async () => {
    const resultats = [
      'Réparé et vérifié',
      'Fait, mais la panne est toujours là',
      'Refusé, rien n\'a changé',
      'Pas pu vérifier',
      'Rien fait',
    ]
    for (const resultat of resultats) {
      vi.mocked(app.GardienEtat).mockResolvedValue(etatGardien({ pannes: [PANNE_SON] }))
      vi.mocked(app.GardienAppliquer).mockResolvedValue({
        resultat, message: 'Détail de Go.', etat: etatGardien({ pannes: [PANNE_SON] }),
      })
      render(<BlocGardien />)
      fireEvent.click(
        await screen.findByRole('button', { name: /Appliquer la réparation/ }),
      )
      expect(await screen.findByText(resultat)).toBeTruthy()
      cleanup()
      vi.clearAllMocks()
      vi.mocked(souscrire).mockImplementation((nom: string, cb: (data: unknown) => void) => {
        ecouteurs.set(nom, cb)
        return () => ecouteurs.delete(nom)
      })
    }
  })

  it('confirmation seulement si non annulable : Retour ne lance rien, Confirmer lance', async () => {
    vi.mocked(app.GardienEtat).mockResolvedValue(etatGardien({ pannes: [PANNE_FILE] }))
    vi.mocked(app.GardienAppliquer).mockResolvedValue({
      resultat: 'Réparé et vérifié', message: '', etat: etatGardien(),
    })
    render(<BlocGardien />)
    fireEvent.click(await screen.findByRole('button', { name: /Appliquer la réparation/ }))
    // Deuxième confirmation, rien n'est encore lancé.
    expect(await screen.findByText(/Cette action ne peut pas être annulée/)).toBeTruthy()
    expect(app.GardienAppliquer).not.toHaveBeenCalled()
    // Focus sur le choix sûr.
    expect(document.activeElement?.textContent).toBe('Retour')
    fireEvent.click(screen.getByRole('button', { name: 'Retour' }))
    expect(app.GardienAppliquer).not.toHaveBeenCalled()
    expect(screen.queryByText(/Cette action ne peut pas être annulée/)).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: /Appliquer la réparation/ }))
    fireEvent.click(await screen.findByRole('button', { name: 'Confirmer et appliquer' }))
    expect(app.GardienAppliquer).toHaveBeenCalledWith(
      'imprimante-file-bloquee', 'file-vider',
    )
    expect(await screen.findByText('Réparé et vérifié')).toBeTruthy()
  })

  it('aucune panne : une ligne ; inconnus « pas pu vérifier » ; pause MAJ', async () => {
    vi.mocked(app.GardienEtat).mockResolvedValue(etatGardien({
      pannes: [],
      inconnus: ['le pilote audio', 'les écrans bleus'],
      pauseMaj: {
        connue: true, active: true,
        fin: new Date(Date.now() + 10 * 86400000).toISOString(),
      },
    }))
    render(<BlocGardien />)
    expect(await screen.findByText('Aucune panne trouvée au dernier diagnostic.'))
      .toBeTruthy()
    expect(screen.getByText('Pas pu vérifier : le pilote audio')).toBeTruthy()
    expect(screen.getByText('Pas pu vérifier : les écrans bleus')).toBeTruthy()
    expect(screen.getByText(/Mises à jour en pause jusqu'au/)).toBeTruthy()
    expect(screen.getByText(/corrections de sécurité attendent aussi/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Choisir une date' }))
    expect(app.MonPCOuvrirPageWindows).toHaveBeenCalledWith('windows-update')
  })

  it('pause MAJ : entreprise, lecture impossible, pas de pause', async () => {
    vi.mocked(app.GardienEtat).mockResolvedValue(etatGardien({
      pauseMaj: { connue: false, active: false, gereEntreprise: true },
    }))
    render(<BlocGardien />)
    expect(await screen.findByText(/gérées par ton entreprise/)).toBeTruthy()
    cleanup()

    vi.mocked(app.GardienEtat).mockResolvedValue(etatGardien({
      pauseMaj: { connue: false, active: false },
    }))
    render(<BlocGardien />)
    expect(await screen.findByText(/Pas pu vérifier si les mises à jour sont en pause/))
      .toBeTruthy()
    cleanup()

    vi.mocked(app.GardienEtat).mockResolvedValue(etatGardien({
      pauseMaj: { connue: true, active: false },
    }))
    render(<BlocGardien />)
    expect(await screen.findByText('Aucune pause des mises à jour en cours.')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Choisir une date' })).toBeTruthy()
  })

  it('réparation en cours : Appliquer désactivés, gardien:maj relit l’état', async () => {
    vi.mocked(app.GardienEtat).mockResolvedValue(etatGardien({
      pannes: [PANNE_SPOOLER, PANNE_SON],
      reparationEnCours: {
        panneId: PANNE_SPOOLER.id, reparationId: 'spooler-demarrer',
        titre: PANNE_SPOOLER.titre,
      },
    }))
    render(<BlocGardien />)
    expect(await screen.findByText(/Réparation en cours :/)).toBeTruthy()
    for (const bouton of screen.getAllByRole('button', { name: /Appliquer la réparation/ })) {
      expect((bouton as HTMLButtonElement).disabled).toBe(true)
    }
    // Fin de réparation signalée par Go : état relu, boutons réactivés.
    vi.mocked(app.GardienEtat).mockResolvedValue(etatGardien({ pannes: [PANNE_SON] }))
    const cb = ecouteurs.get('gardien:maj')
    if (!cb) throw new Error('aucun abonné à gardien:maj')
    act(() => cb(undefined))
    await waitFor(() => {
      const bouton = screen.getByRole('button', { name: /Appliquer la réparation/ })
      expect((bouton as HTMLButtonElement).disabled).toBe(false)
    })
    expect(screen.queryByText(/Réparation en cours :/)).toBeNull()
  })

  it('retour sur l’écran : état relu (fermé pendant une réparation)', async () => {
    vi.mocked(app.GardienEtat).mockResolvedValue(etatGardien({
      pannes: [PANNE_SPOOLER],
      reparationEnCours: {
        panneId: PANNE_SPOOLER.id, reparationId: 'spooler-demarrer',
        titre: PANNE_SPOOLER.titre,
      },
    }))
    const { rerender } = render(<BlocGardien visible />)
    expect(await screen.findByText(/Réparation en cours :/)).toBeTruthy()
    rerender(<BlocGardien visible={false} />)
    vi.mocked(app.GardienEtat).mockResolvedValue(etatGardien({ pannes: [] }))
    rerender(<BlocGardien visible />)
    expect(await screen.findByText('Aucune panne trouvée au dernier diagnostic.'))
      .toBeTruthy()
  })

  it('Chercher les pannes : binding appelé, bouton en cours', async () => {
    let terminer: (e: EtatGardien) => void = () => undefined
    vi.mocked(app.GardienChercher).mockImplementation(
      () => new Promise<EtatGardien>((resoudre) => { terminer = resoudre }),
    )
    render(<BlocGardien />)
    fireEvent.click(await screen.findByRole('button', { name: 'Chercher les pannes' }))
    expect(app.GardienChercher).toHaveBeenCalled()
    const bouton = await screen.findByRole('button', { name: 'Recherche en cours…' })
    expect((bouton as HTMLButtonElement).disabled).toBe(true)
    act(() => terminer(etatGardien({ pannes: [PANNE_SON] })))
    expect(await screen.findByText('Le son est coupé (muet)')).toBeTruthy()
  })

  it('dernières réparations : résultat + Annuler seulement si annulable', async () => {
    vi.mocked(app.GardienEtat).mockResolvedValue(etatGardien({
      dernieresReparations: [
        {
          date: MAINTENANT, panneId: 'son-muet', titre: 'Le son est coupé (muet)',
          reparationId: 'son-demuet', resultat: 'Réparé et vérifié', annulable: true,
        },
        {
          date: MAINTENANT, panneId: 'imprimante-file-bloquee',
          titre: "Un travail d'impression est bloqué",
          reparationId: 'file-vider', resultat: 'Réparé et vérifié', annulable: false,
        },
      ],
    }))
    vi.mocked(app.GardienAnnuler).mockResolvedValue({
      resultat: 'Annulé et vérifié', message: 'Muet remis.', etat: etatGardien(),
    })
    render(<BlocGardien />)
    expect(await screen.findByText('Dernières réparations')).toBeTruthy()
    expect(screen.getAllByText(/Réparé et vérifié/).length).toBe(2)
    const annuler = screen.getAllByRole('button', { name: /^Annuler/ })
    expect(annuler.length).toBe(1)
    fireEvent.click(annuler[0] as HTMLElement)
    expect(app.GardienAnnuler).toHaveBeenCalledWith('son-muet')
    expect(await screen.findByText('Annulé et vérifié')).toBeTruthy()
  })

  it('coffre verrouillé : aucune panne affichée, pas de Chercher actif', async () => {
    vi.mocked(app.GardienEtat).mockResolvedValue(etatGardien({
      verrouille: true, pannes: [PANNE_SPOOLER],
    }))
    render(<BlocGardien />)
    expect(await screen.findByText(/Coffre verrouillé/)).toBeTruthy()
    expect(screen.queryByText(PANNE_SPOOLER.titre)).toBeNull()
    expect((screen.getByRole('button', { name: 'Chercher les pannes' }) as HTMLButtonElement)
      .disabled).toBe(true)
  })
})

describe('lot 16E : relecture', () => {
  it('clic sur une bulle : la panne visée reçoit le focus, bloc ouvert ou non', async () => {
    vi.mocked(app.GardienEtat).mockResolvedValue(etatGardien({ pannes: [PANNE_SPOOLER, PANNE_SON] }))
    viserPanne('son-muet')
    render(<BlocGardien />)
    await waitFor(() => expect((document.activeElement as HTMLElement).dataset.panne).toBe('son-muet'))
    act(() => viserPanne('imprimante-service-arrete'))
    await waitFor(() => expect((document.activeElement as HTMLElement).dataset.panne)
      .toBe('imprimante-service-arrete'))
  })

  it('textes de Go sans répétition', async () => {
    vi.mocked(app.GardienEtat).mockResolvedValue(etatGardien({
      inconnus: ['Son : pas pu vérifier'],
      pauseMaj: { connue: true, active: true, fin: MAINTENANT, phrase: 'En pause jusqu’au 10 janvier.' },
    }))
    render(<BlocGardien />)
    expect(await screen.findByText('Son : pas pu vérifier')).toBeTruthy()
    expect(screen.getByText('En pause jusqu’au 10 janvier.')).toBeTruthy()
  })

  it('recherche jamais complète : pas de « aucune panne »', async () => {
    vi.mocked(app.GardienEtat).mockResolvedValue(etatGardien({ diagnosticLe: undefined }))
    render(<BlocGardien />)
    expect(await screen.findByText(/Pas encore de diagnostic/)).toBeTruthy()
  })
})

describe('lot 16E : carte de SAM', () => {
  it('valide : vraie panne de Go, texte de SAM ignoré, même Appliquer', async () => {
    vi.mocked(app.GardienPanne).mockResolvedValue({
      trouvee: true, panne: PANNE_SPOOLER,
      etat: etatGardien({ pannes: [PANNE_SPOOLER] }),
    })
    vi.mocked(app.GardienAppliquer).mockResolvedValue({
      resultat: 'Réparé et vérifié', message: '', etat: etatGardien(),
    })
    render(
      <Carte source={JSON.stringify({
        type: 'gardien', panne: 'imprimante-service-arrete',
        titre: 'Titre inventé par SAM', cause: 'Cause inventée',
      })} />,
    )
    expect(await screen.findByText(PANNE_SPOOLER.titre)).toBeTruthy()
    expect(screen.queryByText('Titre inventé par SAM')).toBeNull()
    expect(screen.queryByText(/Cause inventée/)).toBeNull()
    expect(app.GardienPanne).toHaveBeenCalledWith('imprimante-service-arrete')
    // Rien n'est lancé sans le clic humain.
    expect(app.GardienAppliquer).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: /Appliquer la réparation/ }))
    expect(app.GardienAppliquer).toHaveBeenCalledWith(
      'imprimante-service-arrete', 'spooler-demarrer',
    )
    expect(await screen.findByText('Réparé et vérifié')).toBeTruthy()
  })

  it('confirmation irréversible aussi dans la carte de SAM', async () => {
    vi.mocked(app.GardienPanne).mockResolvedValue({
      trouvee: true, panne: PANNE_FILE, etat: etatGardien({ pannes: [PANNE_FILE] }),
    })
    render(<Carte source='{"type":"gardien","panne":"imprimante-file-bloquee"}' />)
    fireEvent.click(await screen.findByRole('button', { name: /Appliquer la réparation/ }))
    expect(await screen.findByText(/Cette action ne peut pas être annulée/)).toBeTruthy()
    expect(app.GardienAppliquer).not.toHaveBeenCalled()
  })

  it('inconnue ou finie : « Cette panne n’est plus là »', async () => {
    vi.mocked(app.GardienPanne).mockResolvedValue({
      trouvee: false, etat: etatGardien(),
    })
    render(<Carte source='{"type":"gardien","panne":"inconnue"}' />)
    expect(await screen.findByText(/Cette panne n'est plus là/)).toBeTruthy()
    expect(screen.queryByRole('button', { name: /Appliquer/ })).toBeNull()
  })

  it('validation : gardien sans identifiant refusé, avec accepté', () => {
    expect(carteValide('{"type":"gardien","panne":"wifi-radio"}')).toBe(true)
    expect(carteValide('{"type":"gardien"}')).toBe(false)
    expect(carteValide('{"type":"gardien","panne":"  "}')).toBe(false)
    expect(carteValide('{"type":"gardien","panne":42}')).toBe(false)
    const { container } = render(<Carte source='{"type":"gardien"}' />)
    expect(container.textContent).toBe('')
  })

  it('partage et voix : la carte gardien ne casse rien, aucun titre lu', () => {
    const texte = 'Voici la panne.\n:::carte {"type":"gardien","panne":"son-muet","titre":"Titre SAM"} :::\nDis-moi.'
    const partage = reponsePartage(texte)
    expect(partage).toContain('Voici la panne.')
    expect(partage).not.toContain(':::carte')
    expect(partage).not.toContain('son-muet')
    const lu = texteALire(texte)
    expect(lu).toContain('Voici la panne.')
    expect(lu).not.toContain('Titre SAM')
    expect(lu).not.toContain('son-muet')
  })
})

describe('lot 16E : Paramètres > Mon PC, cases du Gardien', () => {
  it('une case par domaine, branchées sur les bindings', async () => {
    render(<ParametresMonPC />)
    const libelles = [
      'Gardien : Wi-Fi et réseau',
      'Gardien : imprimante',
      'Gardien : pilote en erreur',
      'Gardien : son',
      'Gardien : écran bleu ou noir',
    ]
    for (const libelle of libelles) {
      const case_ = await screen.findByRole('checkbox', { name: libelle })
      expect((case_ as HTMLInputElement).checked).toBe(true)
    }
    fireEvent.click(screen.getByRole('checkbox', { name: 'Gardien : son' }))
    expect(app.MonPCDefinirReglagesAlertes).toHaveBeenCalledWith(
      expect.objectContaining({ gardienSon: false, gardienWifi: true }),
    )
    // Tout couper coupe aussi le Gardien.
    fireEvent.click(screen.getByRole('checkbox', { name: 'Tout couper (aucune alerte Mon PC)' }))
    expect(app.MonPCDefinirReglagesAlertes).toHaveBeenCalledWith(
      expect.objectContaining({ toutCouper: true }),
    )
    expect((screen.getByRole('checkbox', { name: 'Gardien : son' }) as HTMLInputElement)
      .disabled).toBe(true)
  })

  it('ancien fichier de réglages sans les champs : cases activées', async () => {
    const ancien = { ...REGLAGES_ALERTES_DEFAUT } as Record<string, unknown>
    delete ancien.gardienWifi
    delete ancien.gardienImprimante
    delete ancien.gardienPilote
    delete ancien.gardienSon
    delete ancien.gardienPlantage
    vi.mocked(app.MonPCReglagesAlertes).mockResolvedValue(
      ancien as unknown as typeof REGLAGES_ALERTES_DEFAUT,
    )
    render(<ParametresMonPC />)
    const case_ = await screen.findByRole('checkbox', { name: 'Gardien : Wi-Fi et réseau' })
    expect((case_ as HTMLInputElement).checked).toBe(true)
  })
})

describe('lot 16E : helpers du Gardien', () => {
  it('tri rouge > orange > info, stable', () => {
    const triees = trierPannes([PANNE_SON, PANNE_FILE, PANNE_SPOOLER])
    expect(triees.map((p) => p.gravite)).toEqual(['rouge', 'orange', 'info'])
  })

  it('libellés retour en arrière, admin, durée', () => {
    expect(libelleRetourArriere('oui')).toMatch(/possible/)
    expect(libelleRetourArriere('non')).toMatch(/impossible/)
    expect(libelleRetourArriere('sans-objet')).toMatch(/sans objet/)
    expect(libelleRetourArriere('point-restauration')).toMatch(/point de restauration/)
    const base = PANNE_SPOOLER.reparation as NonNullable<PanneGardien['reparation']>
    expect(libelleAdminGardien(base)).toMatch(/demandera les droits/)
    expect(libelleAdminGardien({ ...base, admin: false })).toMatch(/Sans droits/)
    expect(libelleAdminGardien({ ...base, adminSelonWindows: true }))
      .toMatch(/peut demander/)
    expect(dureeReparationLisible(20)).toBe('environ 20 s')
    expect(dureeReparationLisible(180)).toBe('environ 3 min')
    expect(dureeReparationLisible(0)).toBe('quelques secondes')
  })

  it('normalisation : listes null de Go, état absent', () => {
    const e = normaliserEtatGardien({
      verrouille: false, enCours: false,
      pannes: null, inconnus: null, dernieresReparations: null, pauseMaj: null,
    })
    expect(e.pannes).toEqual([])
    expect(e.inconnus).toEqual([])
    expect(e.dernieresReparations).toEqual([])
    expect(e.pauseMaj).toEqual({ connue: false, active: false })
    expect(normaliserEtatGardien(undefined)).toEqual(ETAT_GARDIEN_VIDE)
    expect(normaliserEtatGardien(null)).toEqual(ETAT_GARDIEN_VIDE)
  })
})
