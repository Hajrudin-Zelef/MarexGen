import { describe, expect, it } from 'vitest'
import type { Modele } from './components/panneaux/Modeles'
import { PARAMETRES_DEFAUT } from './parametres'
import {
  SAMAGENT_DEFAUT, basculerReflexion, choixModeles, etatReflexion, mettreEnTete, modeleDeLAlias,
  niveauAffiche, niveauxProposes, nomModele,
} from './samagent'

const modele = (ref: string, niveaux: string[] = ['eteinte', 'defaut']): Modele =>
  ({ label: ref, fournisseur: '', prioritaire: false, ref, niveaux })

describe('lot 19-33 : alias', () => {
  it('le premier modèle qui a une clé répond', () => {
    const secours = modele('opencode/hy4-flash')
    expect(modeleDeLAlias(SAMAGENT_DEFAUT.chat.nano, [secours])).toBe(secours)
    expect(modeleDeLAlias(SAMAGENT_DEFAUT.chat.nano, [])).toBeNull()
  })

  it('nouveau principal : l’ancien devient secours, 4 au plus, sans doublon', () => {
    expect(mettreEnTete(['a', 'b', 'c'], 'c')).toEqual(['c', 'a', 'b'])
    expect(mettreEnTete(['a', 'b', 'c', 'd'], 'e')).toEqual(['e', 'a', 'b', 'c'])
  })

  it('Auto seulement en Chat ; un niveau inconnu du modèle s’affiche Défaut', () => {
    const m = modele('x/y', ['eteinte', 'defaut', 'high'])
    expect(niveauxProposes(m, 'chat')).toEqual(['eteinte', 'auto', 'defaut', 'high'])
    expect(niveauxProposes(m, 'agent')).toEqual(['eteinte', 'defaut', 'high'])
    expect(niveauAffiche('max', niveauxProposes(m, 'chat'))).toBe('defaut')
  })

  it('cerveau : éteint puis revient au réglage de départ de l’alias', () => {
    const eteint = basculerReflexion(SAMAGENT_DEFAUT, 'chat')
    expect(eteint.chat.nano.reflexion).toBe('eteinte')
    expect(eteint.agent).toBe(SAMAGENT_DEFAUT.agent)
    expect(basculerReflexion(eteint, 'chat').chat.nano.reflexion).toBe('auto')
    expect(etatReflexion(eteint.chat.nano, modele('x/y'), 'chat')).toMatchObject({ actif: false, disponible: true })
  })

  it('catalogue : FreeAI et FreeLLMAPI partis, modèles sans clé marqués', () => {
    const choix = choixModeles(PARAMETRES_DEFAUT, [modele('deepseek/deepseek-flash')])
    expect(choix.filter((c) => c.pret).map((c) => c.ref)).toEqual(['deepseek/deepseek-flash'])
    expect(new Set(choix.map((c) => c.fournisseur))).toEqual(new Set(['deepseek', 'openrouter', 'opencode']))
    expect(choix).toHaveLength(14)
    expect(nomModele('openrouter/deepseek/deepseek-v4.1-flash-1214')).toBe('DeepSeek V4.1 Flash 1214')
  })
})
