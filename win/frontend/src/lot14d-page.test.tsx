import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import Parametres from './components/panneaux/Parametres'
import { PARAMETRES_DEFAUT, type Parametres as ParametresType } from './parametres'

vi.mock('./wails', () => ({
  app: { LicenceVendeurEtat: async () => ({ visible: false }),
    MoteurStatut: vi.fn(async () => ({})),
    MoteursStatut: vi.fn(async () => ({ etat: {} })),
    ChoisirDossierCorpus: vi.fn(async () => ({})),
    CacheVider: vi.fn(async () => undefined),
  },
  souscrire: vi.fn(),
}))

afterEach(() => cleanup())

function rendreRecherche(parametres: ParametresType, surParametre = vi.fn()) {
  render(
    <Parametres
      parametres={parametres}
      surParametre={surParametre}
      modeles={null}
      competences={null}
      surChoisirModele={vi.fn()}
      surBasculerSkill={vi.fn()}
      depenses={null}
      coffre={true}
      cache={null}
      navigateurs={null}
      browse={null}
      dictee={{ disponible: false }}
      partage={null}
      surPartager={vi.fn()}
      surArreterPartage={vi.fn()}
      section="recherche"
      surSection={vi.fn()}
    />,
  )
  return surParametre
}

describe('lot 14d : réglage « Lire les pages sans ouvrir de fenêtre »', () => {
  it('défaut activé, bascule éteint puis rallume', () => {
    expect(PARAMETRES_DEFAUT.page_sans_fenetre).toBe(true)
    const surParametre = rendreRecherche({ ...PARAMETRES_DEFAUT })
    const bouton = screen.getByRole('button', {
      name: 'Lire les pages sans ouvrir de fenêtre',
    })
    expect(bouton.getAttribute('aria-pressed')).toBe('true')
    expect((bouton as HTMLButtonElement).disabled).toBe(false)
    fireEvent.click(bouton)
    expect(surParametre).toHaveBeenCalledWith('page_sans_fenetre', false)
    cleanup()
    const surParametre2 = rendreRecherche({
      ...PARAMETRES_DEFAUT,
      page_sans_fenetre: false,
    })
    const bouton2 = screen.getByRole('button', {
      name: 'Lire les pages sans ouvrir de fenêtre',
    })
    expect(bouton2.getAttribute('aria-pressed')).toBe('false')
    fireEvent.click(bouton2)
    expect(surParametre2).toHaveBeenCalledWith('page_sans_fenetre', true)
  })

  it('absent des paramètres reçus = activé (ancien fichier)', () => {
    const { page_sans_fenetre: _ignore, ...sansCle } = PARAMETRES_DEFAUT
    rendreRecherche(sansCle)
    const bouton = screen.getByRole('button', {
      name: 'Lire les pages sans ouvrir de fenêtre',
    })
    expect(bouton.getAttribute('aria-pressed')).toBe('true')
  })

  it('grisée avec cause quand la recherche web est éteinte', () => {
    const surParametre = rendreRecherche({
      ...PARAMETRES_DEFAUT,
      web_defaut: false,
    })
    const bouton = screen.getByRole('button', {
      name: 'Lire les pages sans ouvrir de fenêtre',
    }) as HTMLButtonElement
    expect(bouton.disabled).toBe(true)
    expect(bouton.title).toContain('Recherche web désactivée')
    expect(screen.getByText(/sans effet tant qu'elle reste éteinte/)).toBeTruthy()
    fireEvent.click(bouton)
    expect(surParametre).not.toHaveBeenCalledWith(
      'page_sans_fenetre',
      expect.anything(),
    )
  })
})
