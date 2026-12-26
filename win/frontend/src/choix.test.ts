import { describe, expect, it } from 'vitest'
import { extraireChoix, masquerChoix } from './choix'

describe('lot 14e : lecture de la ligne CHOIX', () => {
  it('ligne finale reconnue, texte retiré, choix dans l’ordre', () => {
    const r = extraireChoix('Voici la réponse.\nCHOIX : Oui, ouvre la page | Non merci')
    expect(r.choix).toEqual(['Oui, ouvre la page', 'Non merci'])
    expect(r.texte).not.toContain('CHOIX')
    expect(r.texte).toContain('Voici la réponse.')
  })

  it('accents, casse, puces et gras tolérés', () => {
    const r = extraireChoix('Réponse.\n\n• **choix :** **Oui, ouvre la page** | Non, plus tard')
    expect(r.choix).toEqual(['Oui, ouvre la page', 'Non, plus tard'])
    expect(masquerChoix('Réponse.\n- **CHOIX :** Oui | Non')).not.toContain('CHOIX')
  })

  it('filtre : vides, doublons, > 60 caractères, « / », lien ; 3 gardés au plus', () => {
    const long = 'x'.repeat(61)
    const r = extraireChoix(
      'R.\nCHOIX : | Oui | oui | /compact | Voir https://x.fr | www.site.fr | ' + long + ' | A | B | C | D')
    expect(r.choix).toEqual(['Oui', 'A', 'B'])
  })

  it('une question entière façon Copilot est gardée', () => {
    const r = extraireChoix('R.\nCHOIX : Le sucre des fruits est-il bon pour la santé ? | Quels fruits sont les plus sucrés ?')
    expect(r.choix).toEqual(['Le sucre des fruits est-il bon pour la santé ?', 'Quels fruits sont les plus sucrés ?'])
  })

  it('aucun choix valable = aucun bouton, ligne retirée quand même', () => {
    const r = extraireChoix('R.\nCHOIX : /compact | https://x.fr')
    expect(r.choix).toEqual([])
    expect(r.texte).not.toContain('CHOIX')
  })

  it('sans « | » : une vraie phrase n’est ni cachée ni un choix', () => {
    const texte = 'R.\nChoix : garder le C3530.'
    expect(extraireChoix(texte).choix).toEqual([])
    expect(masquerChoix(texte)).toBe(texte)
  })

  it('ligne au milieu du texte ou dans un bloc de code : ignorée', () => {
    const milieu = 'CHOIX : A | B\nSuite après la ligne.'
    expect(extraireChoix(milieu).choix).toEqual([])
    expect(masquerChoix(milieu)).toBe(milieu)
    const code = 'Exemple :\n```\nCHOIX : A | B\n```'
    expect(extraireChoix(code).choix).toEqual([])
    expect(masquerChoix(code)).toBe(code)
    const codeOuvert = 'Exemple :\n```\nCHOIX : A | B'
    expect(extraireChoix(codeOuvert).choix).toEqual([])
  })

  it('TÂCHE PROPOSÉE après CHOIX : reconnue après masquerPropositions', () => {
    const texte = 'R.\nCHOIX : Oui | Non\nTÂCHE PROPOSÉE : ranger le dossier'
    const r = extraireChoix(texte)
    expect(r.choix).toEqual(['Oui', 'Non'])
    expect(r.texte).not.toContain('CHOIX')
    expect(r.texte).not.toContain('TÂCHE PROPOSÉE')
  })

  it('flux : ligne incomplète en dernière ligne cachée ; « Choisis… » affiché', () => {
    expect(masquerChoix('Texte\nCHO', { flux: true })).toBe('Texte')
    expect(masquerChoix('Texte\nCHOIX : Oui', { flux: true })).toBe('Texte')
    expect(masquerChoix('Texte\nChoisis une option', { flux: true })).toBe('Texte\nChoisis une option')
    expect(masquerChoix('Texte\nCHO', { flux: false })).toBe('Texte\nCHO')
    expect(masquerChoix('Texte\nCHOIX : Oui', { flux: false })).toBe('Texte\nCHOIX : Oui')
    // ligne incomplète au milieu : jamais masquée
    expect(masquerChoix('CHO\nsuite', { flux: true })).toBe('CHO\nsuite')
  })
})
