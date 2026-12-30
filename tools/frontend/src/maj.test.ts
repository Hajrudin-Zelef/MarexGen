// Lot 19-4, section 5 : logique pure des cartes — Hex et Browse sans
// bouton de mise à jour, déjà-sur-PC et ta copie jamais touchés,
// taille affichée avant le clic.
import { describe, expect, it } from 'vitest'
import {
  aMettreAJour,
  actionCarte,
  libelleTelechargement,
  ligneAutoMaj,
  ligneMaj,
  tailleTelechargement,
  type VueOutil,
} from './outils'
import { libelleEtape, progressionGenerale, resumeTout } from './progression'
import { guideRobot } from './robot-guide'

function vue(partiel: Partial<VueOutil>): VueOutil {
  return {
    id: 'vlc', nom: 'VLC', usage: 'Lit tes vidéos.', version: '3.0.24',
    place: 82_765_861, coche: true, remarque: '', etat: 'non-installe',
    raison: '', chemin: '', dossier: '', supprimable: false,
    paquetPresent: true, autoMaj: false, origine: '', versionInstallee: '',
    distantVersion: '', distantTaille: 0, majVersion: '', majTaille: 0,
    ...partiel,
  }
}

describe('action de la carte', () => {
  it('paquet collé : Installer ; paquet absent : Télécharger', () => {
    expect(actionCarte(vue({}))).toBe('installer')
    expect(actionCarte(vue({ paquetPresent: false }))).toBe('telecharger')
    expect(actionCarte(vue({ paquetPresent: false, etat: 'probleme', chemin: 'C:\\Outils\\vlc\\vlc.exe' })))
      .toBe('telecharger')
  })

  it('installé par Tools avec version plus récente : Mettre à jour', () => {
    const v = vue({
      etat: 'pret', origine: 'tools', versionInstallee: '3.0.24',
      majVersion: '3.0.25', majTaille: 147_000_000,
    })
    expect(actionCarte(v)).toBe('mettre-a-jour')
    expect(ligneMaj(v)).toContain('Version 3.0.25')
    expect(ligneMaj(v)).toContain('147 Mo')
    expect(aMettreAJour([v, vue({})]).map((x) => x.id)).toEqual(['vlc'])
  })

  it('Hex et Browse : aucun bouton de mise à jour, une ligne le dit', () => {
    for (const [id, nom] of [['hex', 'Hex'], ['browse', 'Browse']] as const) {
      const v = vue({
        id, nom, etat: 'pret', autoMaj: true, origine: 'tools',
        versionInstallee: '1', distantVersion: '9', distantTaille: 10_000_000,
        // Même si le Go envoyait une mise à jour par erreur, l'écran
        // ne propose jamais les deux.
        majVersion: '9', majTaille: 10_000_000,
      })
      expect(actionCarte(v)).toBeNull()
      expect(ligneAutoMaj(v)).toBe(`${nom} se met à jour tout seul.`)
      expect(aMettreAJour([v])).toEqual([])
    }
    // Pas encore installés, paquet absent : le téléchargement initial
    // reste proposé (ce n'est pas une mise à jour).
    expect(actionCarte(vue({ id: 'hex', nom: 'Hex', autoMaj: true, paquetPresent: false })))
      .toBe('telecharger')
  })

  it('déjà sur ce PC et ta copie : jamais touchés', () => {
    expect(actionCarte(vue({ etat: 'deja-sur-pc', majVersion: '9' }))).toBeNull()
    expect(actionCarte(vue({ etat: 'copie', origine: 'copie', majVersion: '9' }))).toBeNull()
    expect(aMettreAJour([
      vue({ etat: 'deja-sur-pc', majVersion: '9' }),
      vue({ etat: 'copie', origine: 'copie', majVersion: '9' }),
    ])).toEqual([])
  })
})

describe('taille avant le clic', () => {
  it('libellé avec la taille signée', () => {
    expect(libelleTelechargement(vue({ distantTaille: 147_000_000 })))
      .toBe('Télécharger et installer (147 Mo)')
    expect(libelleTelechargement(vue({ distantTaille: 0 })))
      .toBe('Télécharger et installer')
    expect(tailleTelechargement(1_500_000_000)).toBe('1,5 Go')
    expect(tailleTelechargement(4_900_000)).toBe('5 Mo')
  })

  it('version à télécharger dite quand elle diffère du catalogue', () => {
    const v = vue({ paquetPresent: false, distantVersion: '3.0.25', distantTaille: 147_000_000 })
    expect(ligneMaj(v)).toBe('Version 3.0.25 à télécharger.')
    expect(ligneMaj(vue({ paquetPresent: false, distantVersion: '3.0.24' }))).toBe('')
  })
})

describe('progression du téléchargement et de Tout mettre à jour', () => {
  it('étape téléchargement en mots simples', () => {
    expect(libelleEtape('telechargement')).toBe('Je télécharge')
    const guide = guideRobot({
      vues: [vue({})], enCoursId: 'vlc', etape: 'telechargement',
    })
    expect(guide.phrase).toContain('Je télécharge VLC')
  })

  it('phrase et résumé de mise à jour', () => {
    const g = progressionGenerale(['vlc'], { vlc: 'VLC' }, 0,
      { id: 'vlc', pourcent: 40, etape: 'telechargement' }, 'je mets à jour')
    expect(g?.phrase).toBe('1 sur 1 : je mets à jour VLC')
    expect(g?.pourcent).toBe(40)
    const ok = { id: 'vlc', ok: true, etat: 'pret', message: '' }
    expect(resumeTout([ok], 'mettre-a-jour')?.texte).toBe('1 outil mis à jour')
    expect(resumeTout([ok, { ...ok, id: 'filee' }], 'mettre-a-jour')?.texte)
      .toBe('2 outils mis à jour')
  })
})
