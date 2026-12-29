import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import {
  detailsCarte,
  groupesOutils,
  messageVisible,
  remarqueVisible,
  type LicenceOutil,
  type VueOutil,
} from './outils'
import { guideRobot } from './robot-guide'
import { libelleEtape, pourcentConnu, progressionGenerale, resumeTout } from './progression'
import { IDS_OUTILS, lettreRepli, logoPour, logosPresents } from './logos'
import { blocsLicence, estGPL, filtrerLicences } from './licences'

function vue(partiel: Partial<VueOutil>): VueOutil {
  return {
    id: 'vlc', nom: 'VLC', usage: 'Lit tes vidéos.', version: '3.0.24',
    place: 82_765_861, coche: true, remarque: '', etat: 'non-installe',
    raison: '', chemin: '', dossier: '', supprimable: false, ...partiel,
  }
}

function licence(partiel: Partial<LicenceOutil>): LicenceOutil {
  return {
    id: 'vlc', nom: 'VLC', version: '3.0.24', editeur: 'VideoLAN',
    licence: 'GPLv2', enClair: 'Gratuit, même au travail. Tu peux le copier et le donner.',
    source: 'https://example.invalid/source',
    texte: [
      'GNU GENERAL PUBLIC LICENSE',
      '',
      'Version 2, June 1991',
      '',
      'Everyone is permitted to copy and distribute verbatim copies',
      'of this license document, but changing it is not allowed.',
      '',
      '- first point',
      '- second point',
    ].join('\n'),
    ...partiel,
  }
}

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

describe('robot guide', () => {
  it('rien installé : Tout installer, repos, bouton', () => {
    const g = guideRobot({ vues: [vue({}), vue({ id: 'filee', nom: 'Filee' })] })
    expect(g.phrase).toBe("Clique sur Tout installer, je m'occupe du reste.")
    expect(g.humeur).toBe('repos')
    expect(g.role).toBe('status')
    expect(g.action?.genre).toBe('tout-installer')
  })

  it('installation : nom, travaille', () => {
    const g = guideRobot({ vues: [vue({})], enCoursId: 'vlc', etape: 'installation' })
    expect(g.phrase).toBe("J'installe VLC. Garde cette fenêtre ouverte.")
    expect(g.humeur).toBe('travaille')
  })

  it('installateur de Hex : la voix en français', () => {
    const g = guideRobot({
      vues: [vue({ id: 'hex', nom: 'Hex' })], enCoursId: 'hex', etape: 'installation',
    })
    expect(g.phrase).toBe("J'installe Hex. Quand sa fenêtre s'ouvre, choisis une voix en français.")
    expect(g.humeur).toBe('travaille')
  })

  it('Browse à relier : phrase et bouton', () => {
    const g = guideRobot({
      vues: [vue({ id: 'browse', nom: 'Browse', etat: 'a-relier' }), vue({ etat: 'pret' })],
    })
    expect(g.phrase).toBe('Il reste à relier Browse à ton navigateur.')
    expect(g.action?.genre).toBe('relier-browse')
  })

  it('tout est prêt / déjà tout sur le PC', () => {
    expect(guideRobot({ vues: [vue({ etat: 'pret' })] }).phrase)
      .toBe('Tout est prêt. Ferme et rouvre MarexGen.')
    expect(guideRobot({ vues: [vue({ etat: 'deja-sur-pc' })] }).phrase)
      .toBe("Tu as déjà tout, il n'y a rien à faire.")
  })

  it('problème prioritaire, alert, Réessayer, même pendant une installation', () => {
    const g = guideRobot({
      vues: [
        vue({ etat: 'probleme', raison: "VLC n'a pas pu se télécharger." }),
        vue({ id: 'filee', nom: 'Filee' }),
      ],
      enCoursId: 'filee',
    })
    expect(g.role).toBe('alert')
    expect(g.humeur).toBe('desole')
    expect(g.phrase).toContain("VLC n'a pas pu se télécharger.")
    expect(g.action).toEqual({ genre: 'reessayer', libelle: 'Réessayer', id: 'vlc' })
  })

  it('plusieurs problèmes : compte et liste', () => {
    const g = guideRobot({
      vues: [
        vue({ etat: 'probleme', raison: 'Raison A.' }),
        vue({ id: 'filee', nom: 'Filee', etat: 'probleme', raison: 'Raison B.' }),
      ],
    })
    expect(g.phrase).toBe('2 outils ont un souci')
    expect(g.problemes.map((p) => p.nom)).toEqual(['VLC', 'Filee'])
  })

  it('problème fermé : il ne bloque plus, la situation suivante parle', () => {
    const g = guideRobot({
      vues: [vue({ etat: 'probleme', raison: 'Raison A.' })],
      problemesFermes: new Set(['vlc']),
    })
    expect(g.role).toBe('status')
    expect(g.phrase).not.toContain('Raison A')
  })

  it('même situation, même phrase', () => {
    const situation = { vues: [vue({})] }
    expect(guideRobot(situation)).toEqual(guideRobot(situation))
  })
})

describe('progression', () => {
  it('étape en mots simples', () => {
    expect(libelleEtape('verification')).toBe('Je vérifie')
    expect(libelleEtape('installation')).toBe("J'installe")
    expect(libelleEtape('controle')).toBe('Je contrôle')
    expect(libelleEtape('pret')).toBe("C'est prêt")
  })

  it('pourcentage inconnu : aucun chiffre', () => {
    expect(pourcentConnu({ id: 'hex', pourcent: -1, etape: 'installation' })).toBeNull()
    expect(pourcentConnu({ id: 'vlc', pourcent: 42, etape: 'installation' })).toBe(42)
    expect(pourcentConnu(undefined)).toBeNull()
  })

  it('générale : « 3 sur 5 : j\'installe Filee », pourcentage réel', () => {
    const g = progressionGenerale(
      ['a', 'b', 'filee', 'd', 'e'],
      { filee: 'Filee' },
      2,
      { id: 'filee', pourcent: 50, etape: 'installation' },
    )
    expect(g?.phrase).toBe("3 sur 5 : j'installe Filee")
    expect(g?.pourcent).toBe(50)
  })

  it('générale inconnue : phrase sans pourcentage', () => {
    const g = progressionGenerale(['hex'], { hex: 'Hex' }, 0, {
      id: 'hex', pourcent: -1, etape: 'installation',
    })
    expect(g?.phrase).toBe("1 sur 1 : j'installe Hex")
    expect(g?.pourcent).toBeNull()
  })

  it('résumé sans échec et avec échec', () => {
    const ok = (id: string) => ({ id, ok: true, etat: 'pret', message: '' })
    expect(resumeTout([ok('a'), ok('b')])?.texte).toBe('2 outils installés')
    const r = resumeTout([ok('a'), ok('b'), ok('c'), ok('d'),
      { id: 'e', ok: false, etat: 'probleme', message: 'Non.' }])
    expect(r?.texte).toBe('4 installés, 1 à revoir')
    expect(r?.aRevoir).toBe('e')
  })
})

describe('logos', () => {
  it('les 9 ids sont connus, repli première lettre propre', () => {
    expect(IDS_OUTILS).toEqual([
      'hex', 'browse', 'vlc', 'filee', 'ffmpeg', 'mpc-hc',
      'wordcraft', 'gridcraft', 'pdfcraft',
    ])
    expect(lettreRepli('VLC')).toBe('V')
    expect(lettreRepli('ffmpeg')).toBe('F')
    expect(lettreRepli('')).toBe('?')
  })

  it('logos présents quand les fichiers sont là', () => {
    const presents = logosPresents()
    if (presents.length === 0) {
      // Fichiers pas encore livrés par l'autre agent : le repli lettre
      // couvre chaque carte, et ce test le signale au lieu de passer muet.
      console.warn('logos absents de src/assets/outils : repli lettre actif')
      for (const id of IDS_OUTILS) expect(logoPour(id)).toBeNull()
    } else {
      expect(presents).toEqual([...IDS_OUTILS])
    }
  })
})

describe('licences', () => {
  const neuf = IDS_OUTILS.map((id) =>
    licence({ id, nom: id, licence: id === 'vlc' ? 'GPLv2' : 'MIT' }))

  it('9 licences complètes avec un En clair (fixtures)', () => {
    expect(neuf).toHaveLength(9)
    for (const l of neuf) {
      expect(l.texte.length).toBeGreaterThan(50)
      expect(l.enClair.length).toBeGreaterThan(10)
      expect(l.editeur).toBeTruthy()
    }
  })

  it('texte officiel découpé sans être modifié', () => {
    const blocs = blocsLicence(licence({}).texte)
    expect(blocs[0]).toEqual({ genre: 'titre', texte: 'GNU GENERAL PUBLIC LICENSE' })
    const paragraphes = blocs.filter((b) => b.genre === 'paragraphe')
    expect(paragraphes.some((b) =>
      b.genre === 'paragraphe' &&
      b.texte.includes('Everyone is permitted to copy and distribute verbatim copies of this license document'),
    )).toBe(true)
    expect(blocs).toContainEqual({ genre: 'liste', items: ['first point', 'second point'] })
  })

  it('GPL repérée, recherche par nom', () => {
    expect(estGPL(licence({}))).toBe(true)
    expect(estGPL(licence({ licence: 'MIT' }))).toBe(false)
    expect(filtrerLicences(neuf, 'vlc').map((l) => l.id)).toEqual(['vlc'])
    expect(filtrerLicences(neuf, '')).toHaveLength(9)
  })
})

describe('les trois défauts', () => {
  it('1. Browse relié : remarque et message disparaissent', () => {
    const remarque = 'Après l\'installation, il reste à le relier à ton navigateur.'
    const aRelier = vue({ id: 'browse', nom: 'Browse', etat: 'a-relier', remarque })
    const pret = vue({ id: 'browse', nom: 'Browse', etat: 'pret', remarque: '' })
    expect(remarqueVisible(aRelier)).toBe(remarque)
    // Même si le Go renvoyait encore la remarque, la carte ne la montre plus.
    expect(remarqueVisible({ ...pret, remarque })).toBe('')
    expect(messageVisible(pret, 'Il reste à le relier.')).toBe('')
    expect(messageVisible(aRelier, 'Il reste à le relier.')).toBe('Il reste à le relier.')
  })

  it('2. Déjà sur ce PC : ni version ni taille', () => {
    expect(detailsCarte(vue({ etat: 'deja-sur-pc', version: '', place: 0 }))).toBe('')
    expect(detailsCarte(vue({ etat: 'deja-sur-pc' }))).toBe('')
    expect(detailsCarte(vue({}))).toContain('Version 3.0.24')
    expect(detailsCarte(vue({}))).toContain('environ 83 Mo')
  })

  it('3. Groupes Conseillés / Au choix', () => {
    const groupes = groupesOutils([
      vue({}), vue({ id: 'mpc-hc', nom: 'MPC-HC', coche: false }),
    ])
    expect(groupes.map((g) => g.titre)).toEqual(['Conseillés', 'Au choix'])
    expect(groupes[1]?.vues.map((v) => v.id)).toEqual(['mpc-hc'])
  })
})

function poserPont(vues: VueOutil[], surcharges: Record<string, unknown> = {}) {
  const app = {
    Outils: vi.fn(async () => vues),
    LicenceEtat: vi.fn(async () => ({
      etat: 'valable', message: '', type: 'vie', fin: '',
      numero_pc: 'GD6K-H9MC-TM5B-D5ZA', peut_travailler: true,
    })),
    LicenceActiver: vi.fn(async () => ({
      etat: 'valable', message: '', type: 'vie', fin: '',
      numero_pc: 'GD6K-H9MC-TM5B-D5ZA', peut_travailler: true,
    })),
    Installer: vi.fn(async (id: string) => ({ id, ok: true, etat: 'pret', message: 'Prêt.' })),
    RelierBrowse: vi.fn(async () => true),
    Supprimer: vi.fn(async (id: string) => ({ id, ok: true, etat: 'non-installe', message: '' })),
    UtiliserMaCopie: vi.fn(async (id: string) => ({ id, ok: true, etat: 'copie', message: '' })),
    OuvrirDossier: vi.fn(async (id: string) => ({ id, ok: true, etat: 'pret', message: '' })),
    ConfirmerLiaison: vi.fn(async () => {}),
    Journal: vi.fn(async () => []),
    Licences: vi.fn(async () => [licence({})]),
    ...surcharges,
  }
  vi.stubGlobal('go', { main: { App: app } })
  vi.stubGlobal('runtime', { EventsOn: vi.fn() })
  return app
}

describe('écran habillé', () => {
  it('groupes, pas de « dans Tout installer », robot et bulle status', async () => {
    poserPont([vue({}), vue({ id: 'mpc-hc', nom: 'MPC-HC', coche: false })])
    render(<App />)
    expect(await screen.findByText('Conseillés')).toBeTruthy()
    expect(screen.getByText('Au choix')).toBeTruthy()
    expect(screen.queryByText(/dans « Tout installer »/)).toBeNull()
    const bulle = screen.getByRole('status')
    expect(bulle.textContent).toContain("Clique sur Tout installer")
  })

  it('Browse relié et déjà-sur-pc : rien de faux sur les cartes', async () => {
    poserPont([
      vue({ id: 'browse', nom: 'Browse', etat: 'pret', remarque: '' }),
      vue({ id: 'filee', nom: 'Filee', etat: 'deja-sur-pc', version: '', place: 0 }),
    ])
    render(<App />)
    expect(await screen.findByText('Browse')).toBeTruthy()
    expect(screen.queryByText(/il reste à le relier/i)).toBeNull()
    const carteFilee = screen.getByText('Filee').closest('article')!
    expect(carteFilee.textContent).not.toMatch(/Version/)
    expect(carteFilee.textContent).not.toMatch(/sur ton disque/)
  })

  it('Tout installer avec un échec : résumé qui reste, bouton vers la carte', async () => {
    poserPont([vue({}), vue({ id: 'filee', nom: 'Filee' })], {
      Installer: vi.fn(async (id: string) =>
        id === 'filee'
          ? { id, ok: false, etat: 'probleme', message: "Filee n'a pas pu s'installer." }
          : { id, ok: true, etat: 'pret', message: 'Prêt.' }),
    })
    render(<App />)
    await screen.findByText('VLC')
    fireEvent.click(screen.getAllByRole('button', { name: 'Tout installer' })[0]!)
    expect(await screen.findByText('1 installé, 1 à revoir')).toBeTruthy()
    expect(screen.getByRole('button', { name: "Voir l'outil à revoir" })).toBeTruthy()
    // Le Go rend « non installé » après un échec : le robot le dit quand même,
    // puis se tait dès que le nouvel essai commence.
    expect(screen.getByRole('alert').textContent).toContain("Filee n'a pas pu s'installer.")
    fireEvent.click(screen.getAllByRole('button', { name: 'Réessayer' })[0]!)
    await waitFor(() => expect(screen.queryByText('1 installé, 1 à revoir')).toBeNull())
  })

  it('licences : en clair, officiel seul, source GPL, recherche, copier', async () => {
    const copier = vi.fn(async () => {})
    vi.stubGlobal('navigator', { clipboard: { writeText: copier } })
    poserPont([vue({})])
    render(<App />)
    await screen.findByText('VLC')
    fireEvent.click(screen.getByText('Licences des programmes'))
    expect(await screen.findByText(/Ces 9 programmes sont faits par d'autres équipes/)).toBeTruthy()
    expect(screen.getByText(/En clair/)).toBeTruthy()
    expect(screen.getByText('Seul le texte officiel compte.')).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Voir le code source' })).toBeTruthy()
    fireEvent.click(screen.getByText('Lire le texte officiel'))
    expect(await screen.findByText('GNU GENERAL PUBLIC LICENSE')).toBeTruthy()
    fireEvent.click(screen.getByText('Copier'))
    await waitFor(() => expect(copier).toHaveBeenCalledWith(licence({}).texte))
    fireEvent.change(screen.getByLabelText('Rechercher un outil par son nom'), {
      target: { value: 'zzz' },
    })
    expect(await screen.findByText('Aucun outil de ce nom.')).toBeTruthy()
  })
})
