// Lot 16A B1/B2/B3 : repli réel des longs blocs (24 lignes visibles,
// jamais cacher 6 lignes ou moins), coloration façon VS Code partout
// (huawei/json colorés, text ordinaire non coloré, heuristique réseau),
// même rendu pendant l'écriture. Contrastes : theme-contraste.test.ts.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import Conversation from './components/Conversation'
import { ApercuTexte } from './components/Apercu'
import { lignesCachees } from './code-montre'
import { colorerHtml, ressembleReseau } from './code-couleur'
import type { Bloc, EtatScrollback } from './scrollback/reducteur'

let copie: ReturnType<typeof vi.fn>

beforeEach(() => {
  copie = vi.fn(async () => undefined)
  Object.defineProperty(navigator, 'clipboard', {
    value: { writeText: copie },
    configurable: true,
  })
})

afterEach(() => {
  cleanup()
  vi.useRealTimers()
})

function rendre(blocs: Bloc[], enTour = false) {
  const etat: EtatScrollback = { blocs, suiviAuto: true, nonVus: 0 }
  return render(<Conversation etat={etat} envoyer={() => {}} enTour={enTour} />)
}

function assistant(contenu: string, fige = true): Bloc {
  return { id: 'message-1', genre: 'message', contenu, fige, role: 'assistant' }
}

const lignes = (n: number) => Array.from({ length: n }, (_, i) => `ligne ${i + 1}`).join('\n')

describe('lot 16A B1 : repli des longs blocs', () => {
  it('règle : 13, 24 et 30 lignes jamais repliées ; 31 → 7 cachées ; 40 → 16', () => {
    expect(lignesCachees(13)).toBe(0)
    expect(lignesCachees(24)).toBe(0)
    expect(lignesCachees(30)).toBe(0)
    expect(lignesCachees(31)).toBe(7)
    expect(lignesCachees(40)).toBe(16)
  })

  it.each([13, 30])('%i lignes : pas de bouton, rien de replié', (n) => {
    const vue = rendre([assistant('Exemple :\n~~~text\n' + lignes(n) + '\n~~~\nFin.')])
    expect(screen.queryByRole('button', { name: /Afficher les/ })).toBeNull()
    expect(vue.container.querySelector('pre.code-reduit')).toBeNull()
    expect(vue.container.querySelector('.code-bloc pre code')?.textContent).toBe(lignes(n))
  })

  it('40 lignes : bouton avec le bon nombre, repli réel, Copier complet', () => {
    const vue = rendre([assistant('Exemple :\n~~~text\n' + lignes(40) + '\n~~~\nFin.')])
    const bouton = screen.getByRole('button', { name: 'Afficher les 16 lignes restantes' })
    expect(vue.container.querySelector('pre.code-reduit')).toBeTruthy()
    // Copier copie tout, même replié.
    fireEvent.click(screen.getByRole('button', { name: 'Copier le code' }))
    expect(copie).toHaveBeenCalledWith(lignes(40))
    fireEvent.click(bouton)
    expect(vue.container.querySelector('pre.code-reduit')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Réduire' }))
    expect(vue.container.querySelector('pre.code-reduit')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Afficher les 16 lignes restantes' })).toBeTruthy()
  })

  it('étapes : code exécuté déplié coloré, même repli, Copier complet', () => {
    const code = ['# Étape : Compte', ...Array.from({ length: 39 }, (_, i) => `print(${i})`)].join('\n')
    const vue = rendre([assistant('Je compte.\n```python\n' + code + '\n```\nVoilà.')])
    fireEvent.click(screen.getByRole('button', { name: /1 étape(?!s)/ }))
    fireEvent.click(screen.getByRole('button', { name: /Compte/ }))
    const details = vue.container.querySelector('.etape-details')
    expect(details?.querySelector('.hljs-built_in')?.textContent).toBe('print')
    expect(details?.querySelector('pre.code-reduit')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Afficher les 16 lignes restantes' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Copier le code' }))
    expect(copie).toHaveBeenCalledWith(code)
  })

  it('sortie d’outil longue : même repli, Copier la sortie en entier, texte simple', () => {
    const sortie = lignes(40)
    const vue = rendre([
      assistant('Je regarde.\n```python\n# Étape : Lit\nprint(1)\n```\nVoilà.'),
      { id: 'sortie-0', genre: 'activite', contenu: sortie, fige: true },
    ])
    fireEvent.click(screen.getByRole('button', { name: /1 étape(?!s)/ }))
    fireEvent.click(screen.getByRole('button', { name: /Lit|Exécute du code/ }))
    const details = vue.container.querySelector('.etape-details')
    expect(details?.textContent).toContain('Sortie')
    expect(details?.querySelectorAll('pre.code-reduit').length).toBe(1)
    fireEvent.click(screen.getByRole('button', { name: 'Copier la sortie' }))
    expect(copie).toHaveBeenCalledWith(sortie)
  })
})

const HUAWEI = [
  'system-view',
  'sysname SW-CORE-01',
  'interface Vlanif10',
  ' ip address 192.168.10.1 255.255.255.0',
  'interface GigabitEthernet0/0/1',
  ' port link-type trunk',
  ' undo shutdown',
  '! port de liaison',
].join('\n')

describe('lot 16A B2 : code coloré façon VS Code', () => {
  it('bloc huawei figé : commandes, interfaces, IP et commentaire colorés', () => {
    const vue = rendre([assistant('Commandes :\n~~~huawei\n' + HUAWEI + '\n~~~\nFin.')])
    const bloc = vue.container.querySelector('[data-code-montre]')
    expect(bloc?.querySelector('.code-langue')?.textContent).toBe('huawei')
    const textes = (sel: string) =>
      [...(bloc?.querySelectorAll(sel) ?? [])].map((n) => n.textContent)
    expect(textes('.hljs-keyword')).toContain('system-view')
    expect(textes('.hljs-type')).toContain('Vlanif10')
    expect(textes('.hljs-type')).toContain('GigabitEthernet0/0/1')
    expect(textes('.hljs-number')).toContain('192.168.10.1')
    expect(textes('.hljs-comment')).toContain('! port de liaison')
    expect(textes('.hljs-controle')).toContain('undo')
    expect(bloc?.querySelector('pre code')?.textContent).toBe(HUAWEI)
  })

  it.each(['cisco', 'vrp', 'ios', 'aruba', 'comware', 'mikrotik', 'fortios'])(
    'alias %s : grammaire réseau',
    (langue) => {
      expect(colorerHtml('show vlan 10', langue)).toContain('hljs-keyword')
    },
  )

  it('bloc json figé : clés, chaînes et nombres colorés', () => {
    const vue = rendre([assistant('Exemple :\n~~~json\n{"vlan": 10, "nom": "core"}\n~~~\nFin.')])
    const code = vue.container.querySelector('[data-code-montre] pre code')
    expect(code?.className).toContain('language-json')
    expect(code?.querySelector('.hljs-attr')?.textContent).toBe('"vlan"')
    expect(code?.querySelector('.hljs-string')?.textContent).toBe('"core"')
    expect(code?.querySelector('.hljs-number')?.textContent).toBe('10')
  })

  it('bloc text ordinaire : non coloré, texte exact', () => {
    const texte = 'Bonjour le monde\nCeci est un texte simple.\nRien à colorer ici.'
    const vue = rendre([assistant('Note :\n~~~text\n' + texte + '\n~~~\nFin.')])
    const code = vue.container.querySelector('[data-code-montre] pre code')
    expect(code?.querySelectorAll('span[class*="hljs-"]').length).toBe(0)
    expect(code?.textContent).toBe(texte)
    expect(ressembleReseau(texte)).toBe(false)
  })

  it('bloc text qui ressemble à de la config réseau : grammaire réseau', () => {
    const vue = rendre([assistant('Config :\n~~~text\n' + HUAWEI + '\n~~~\nFin.')])
    const bloc = vue.container.querySelector('[data-code-montre]')
    expect(bloc?.querySelector('.code-langue')?.textContent).toBe('reseau')
    expect(bloc?.querySelector('.hljs-keyword')?.textContent).toBe('system-view')
    expect(ressembleReseau(HUAWEI)).toBe(true)
  })

  it('python : contrôle en violet (hljs-controle), def en mot-clé', () => {
    const html = colorerHtml('def f(x):\n    if x:\n        return 1', 'python') ?? ''
    expect(html).toContain('<span class="hljs-keyword">def</span>')
    expect(html).toContain('<span class="hljs-controle">if</span>')
    expect(html).toContain('<span class="hljs-controle">return</span>')
  })

  it('aperçu fichier : config .txt colorée réseau, json coloré, texte simple non', () => {
    const vue = render(<ApercuTexte texte={HUAWEI} nom="config.txt" />)
    expect(vue.container.querySelector('.hljs-keyword')?.textContent).toBe('system-view')
    cleanup()
    const vueJson = render(<ApercuTexte texte={'{\n  "vlan": 10\n}'} nom="vlan.json" />)
    expect(vueJson.container.querySelector('.hljs-attr')?.textContent).toBe('"vlan"')
    cleanup()
    const vueTexte = render(<ApercuTexte texte={'Bonjour\nTexte simple.'} nom="note.txt" />)
    expect(vueTexte.container.querySelectorAll('span[class*="hljs-"]').length).toBe(0)
  })
})

describe('lot 16A B3 : même rendu pendant l’écriture', () => {
  it('vivant : titres et gras rendus, bloc huawei coloré et jamais replié', () => {
    const contenu = '## Résultat\nLe **VLAN 10** est prêt.\n~~~huawei\n' +
      Array.from({ length: 40 }, (_, i) => `vlan ${i + 1}`).join('\n')
    const vue = rendre([assistant(contenu, false)], true)
    const vivant = vue.container.querySelector('.bloc-vivant')
    expect(vivant?.querySelector('h2')?.textContent).toBe('Résultat')
    expect(vivant?.querySelector('strong')?.textContent).toBe('VLAN 10')
    expect(vivant?.querySelector('[data-code-montre] .hljs-keyword')).toBeTruthy()
    expect(vivant?.querySelector('pre.code-reduit')).toBeNull()
    expect(screen.queryByRole('button', { name: /Afficher les/ })).toBeNull()
  })

  it('vivant throttlé : au plus 5 re-rendus par seconde', () => {
    vi.useFakeTimers()
    const etat = (contenu: string): EtatScrollback => ({
      blocs: [assistant(contenu, false)], suiviAuto: true, nonVus: 0,
    })
    const vue = render(<Conversation etat={etat('Premier')} envoyer={() => {}} enTour />)
    expect(vue.container.textContent).toContain('Premier')
    vue.rerender(<Conversation etat={etat('Premier deuxième')} envoyer={() => {}} enTour />)
    // Delta immédiat : pas encore re-rendu (throttle 200 ms).
    expect(vue.container.textContent).not.toContain('deuxième')
    act(() => { vi.advanceTimersByTime(200) })
    expect(vue.container.textContent).toContain('deuxième')
  })
})
