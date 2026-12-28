import { describe, expect, it } from 'vitest'
import {
  aInstaller,
  libelleEtat,
  placeLisible,
  toutInstaller,
  type Resultat,
  type VueOutil,
} from './outils'

function vue(partiel: Partial<VueOutil>): VueOutil {
  return {
    id: 'vlc', nom: 'VLC', usage: 'Lit tes vidéos.', version: '1',
    place: 82_765_861, coche: true, remarque: '', etat: 'non-installe',
    raison: '', chemin: '', dossier: '', supprimable: false,
    ...partiel,
  }
}

describe('libellés et places', () => {
  it('nomme chaque état simplement', () => {
    expect(libelleEtat(vue({ etat: 'pret' }))).toBe('Prêt')
    expect(libelleEtat(vue({ etat: 'non-installe' }))).toBe('Non installé')
    expect(libelleEtat(vue({ etat: 'deja-sur-pc' }))).toBe('Déjà sur ce PC')
    expect(libelleEtat(vue({ etat: 'a-relier' }))).toBe('À relier')
    expect(libelleEtat(vue({ etat: 'probleme' }))).toBe('Problème')
  })

  it('dit la place en mots simples', () => {
    expect(placeLisible(82_765_861)).toBe('environ 83 Mo')
    expect(placeLisible(1_500_000_000)).toBe('environ 1,5 Go')
  })
})

describe('tout installer', () => {
  it('ne prend que les cochés pas encore là', () => {
    const vues = [
      vue({ id: 'a' }),
      vue({ id: 'b', etat: 'pret' }),
      vue({ id: 'c', coche: false }),
      vue({ id: 'd', etat: 'deja-sur-pc' }),
      vue({ id: 'e', etat: 'a-relier' }),
    ]
    expect(aInstaller(vues).map((v) => v.id)).toEqual(['a'])
  })

  it("l'échec d'un outil n'arrête pas les autres", async () => {
    const vues = [vue({ id: 'a', nom: 'A' }), vue({ id: 'b', nom: 'B' })]
    const installer = async (id: string): Promise<Resultat> => {
      if (id === 'a') throw new Error('coupé')
      return { id, ok: true, etat: 'pret', message: 'B est prêt.' }
    }
    const vus: string[] = []
    const resultats = await toutInstaller(vues, installer, (r) => vus.push(r.id))
    expect(resultats.map((r) => r.ok)).toEqual([false, true])
    expect(vus).toEqual(['a', 'b'])
    expect(resultats[0]?.message).toContain('A')
  })
})
