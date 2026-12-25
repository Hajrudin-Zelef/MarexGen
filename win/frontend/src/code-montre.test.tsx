// Lot 17-bis, point 5c : un bloc ~~~ est toujours un vrai bloc de code
// avec Copier (jamais replié comme du code exécuté), pendant l'écriture,
// après rechargement d'une session, dans le partage ; la voix ne le lit pas.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import Conversation from './components/Conversation'
import { decouperEtapes, texteSansEtapes } from './components/Etapes'
import { decouperCartes } from './reponse'
import { markdownPartage, reponsePartage } from './partage'
import { texteALire } from './voix'
import { etatInitial, scrollbackReducer, type Bloc, type EtatScrollback } from './scrollback/reducteur'

const HUAWEI =
  'Voici les commandes :\n~~~python\nsystem-view\nsysname SW-CORE-01\n' +
  'interface Vlanif10\n ip address 192.168.10.1 24\n~~~\nEnsuite, sauvegarde avec save.'
const COMMANDES =
  'system-view\nsysname SW-CORE-01\ninterface Vlanif10\n ip address 192.168.10.1 24'

let copie: ReturnType<typeof vi.fn>

beforeEach(() => {
  copie = vi.fn(async () => undefined)
  Object.defineProperty(navigator, 'clipboard', {
    value: { writeText: copie },
    configurable: true,
  })
})

afterEach(() => cleanup())

function rendre(contenu: string, fige = true) {
  const blocs: Bloc[] = [
    { id: 'message-1', genre: 'message', contenu, fige, role: 'assistant' },
  ]
  const etat: EtatScrollback = { blocs, suiviAuto: true, nonVus: 0 }
  return render(<Conversation etat={etat} envoyer={() => {}} enTour={!fige} />)
}

describe('lot 17-bis : blocs de code à montrer (~~~)', () => {
  it('~~~python figé : vrai bloc avec Copier, pas replié, copie exacte', async () => {
    const vue = rendre(HUAWEI)
    const bloc = vue.container.querySelector('[data-code-montre]')
    expect(bloc).toBeTruthy()
    expect(bloc?.querySelector('pre code')?.textContent).toContain('system-view')
    expect(screen.queryByText(/Code exécuté/)).toBeNull()
    expect(screen.queryByRole('button', { name: /étape/ })).toBeNull()
    expect(screen.getByText(/Ensuite, sauvegarde avec save\./)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Copier le code' }))
    expect(copie).toHaveBeenCalledWith(COMMANDES)
  })

  it.each(['bash', 'powershell', 'shell'])('~~~%s non replié non plus', (langue) => {
    const vue = rendre(`Exemple :\n~~~${langue}\necho bonjour\n~~~\nFin.`)
    expect(vue.container.querySelector('[data-code-montre] pre code')?.textContent)
      .toContain('echo bonjour')
    expect(screen.queryByText(/Code exécuté/)).toBeNull()
    expect(screen.getByRole('button', { name: 'Copier le code' })).toBeTruthy()
  })

  it('```python exécuté reste une étape repliée (contraste)', () => {
    rendre('Je regarde.\n```python\n# Étape : Lit\nprint(1)\n```\nRéponse.')
    expect(screen.getByRole('button', { name: /1 étape(?!s)/ })).toBeTruthy()
    expect(screen.queryByText(/print\(1\)/)).toBeNull()
  })

  it('pendant l’écriture (bloc vivant, non fermé) : déjà un bloc avec Copier', () => {
    const vue = rendre('Voici :\n~~~python\nsystem-view\nsysname SW', false)
    const bloc = vue.container.querySelector('.bloc-vivant [data-code-montre]')
    expect(bloc).toBeTruthy()
    expect(bloc?.querySelector('pre code')?.textContent).toBe('system-view\nsysname SW')
    fireEvent.click(screen.getByRole('button', { name: 'Copier le code' }))
    expect(copie).toHaveBeenCalledWith('system-view\nsysname SW')
  })

  it('session rechargée : le bloc ~~~ reste un bloc montré', () => {
    const etat = scrollbackReducer(etatInitial(), {
      type: 'chargerTranscript',
      messages: [
        { role: 'user', content: 'commandes pour un switch' },
        { role: 'assistant', content: HUAWEI },
      ],
    })
    const vue = render(<Conversation etat={etat} envoyer={() => {}} enTour={false} />)
    expect(vue.container.querySelector('[data-code-montre] pre code')?.textContent)
      .toContain('sysname SW-CORE-01')
    expect(screen.queryByRole('button', { name: /étape/ })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Copier le code' }))
    expect(copie).toHaveBeenCalledWith(COMMANDES)
  })

  it('un ```python cité dans un bloc ~~~ ne devient pas une étape', () => {
    const contenu = 'Exemple markdown :\n~~~~markdown\n```python\nprint(1)\n```\n~~~~\nFin.'
    const segments = decouperEtapes(contenu)
    expect(segments.every((s) => s.genre === 'texte')).toBe(true)
    expect(texteSansEtapes([contenu])).toContain('```python')
    const vue = rendre(contenu)
    expect(vue.container.querySelector('[data-code-montre]')).toBeTruthy()
    expect(screen.queryByRole('button', { name: /étape/ })).toBeNull()
  })

  it('un :::carte cité dans un bloc ~~~ reste du code', () => {
    const contenu = '~~~text\n:::carte {"type":"fiche","titre":"X"} :::\n~~~\nFin.'
    expect(decouperCartes(contenu).every((s) => s.genre === 'texte')).toBe(true)
  })

  it('partage/export : bloc ~~~ gardé tel quel, code exécuté retiré', () => {
    const texte = HUAWEI + '\n```python\n# Étape : Interne\nprint(1)\n```'
    const partage = markdownPartage('commandes pour un switch', texte)
    expect(partage).toContain('~~~python\n' + COMMANDES + '\n~~~')
    expect(partage).toContain('Ensuite, sauvegarde avec save.')
    expect(partage).not.toContain('print(1)')
    expect(reponsePartage('~~~cisco\nshow vlan\n```\nshow int\n~~~\nFin.'))
      .toContain('~~~cisco\nshow vlan\n```\nshow int\n~~~\nFin.')
  })

  it('voix : le contenu du bloc ~~~ n’est pas lu, le reste oui', () => {
    const lu = texteALire(HUAWEI)
    expect(lu).toContain('Voici les commandes')
    expect(lu).toContain('Ensuite, sauvegarde avec save.')
    expect(lu).not.toContain('system-view')
    expect(lu).not.toContain('sysname')
    // Un ``` intérieur ne rouvre pas la lecture.
    const lu2 = texteALire('Avant.\n~~~cisco\nshow vlan\n```\nshow int\n~~~\nAprès.')
    expect(lu2).toContain('Avant.')
    expect(lu2).toContain('Après.')
    expect(lu2).not.toContain('show')
  })
})

describe('lot 17-bis v2 : corrections blocs montrés', () => {
  it('~~~json figé : étiquette json, classe hljs, copie exacte', () => {
    const vue = rendre('Exemple :\n~~~json\n{"vlan": 10}\n~~~\nFin.')
    const bloc = vue.container.querySelector('[data-code-montre]')
    expect(bloc?.querySelector('.code-langue')?.textContent).toBe('json')
    const code = bloc?.querySelector('pre code')
    expect(code?.className).toContain('language-json')
    expect(code?.className).toContain('hljs')
    expect(code?.className).toContain('code-montre')
    fireEvent.click(screen.getByRole('button', { name: 'Copier le code' }))
    expect(copie).toHaveBeenCalledWith('{"vlan": 10}')
  })

  it('« > » hors citation gardé pendant l’écriture, retiré en citation', () => {
    const hors = rendre('Commandes :\n~~~cisco\n> show run\n> show vlan', false)
    const blocHors = hors.container.querySelector('.bloc-vivant [data-code-montre]')
    expect(blocHors?.querySelector('pre code')?.textContent)
      .toBe('> show run\n> show vlan')
    fireEvent.click(screen.getByRole('button', { name: 'Copier le code' }))
    expect(copie).toHaveBeenCalledWith('> show run\n> show vlan')
    cleanup()

    const cite = rendre('> ~~~cisco\n> show run\n> show vlan', false)
    const blocCite = cite.container.querySelector('.bloc-vivant [data-code-montre]')
    expect(blocCite?.querySelector('pre code')?.textContent)
      .toBe('show run\nshow vlan')
    fireEvent.click(screen.getByRole('button', { name: 'Copier le code' }))
    expect(copie).toHaveBeenCalledWith('show run\nshow vlan')
  })

  it('appel cassé par le pont : copie et partage rendent l’original', () => {
    const casse = '<\u200binvoke name="python">print(1)</invoke>'
    const original = '<invoke name="python">print(1)</invoke>'
    rendre(`Exemple :\n~~~xml\n${casse}\n~~~\nFin.`)
    fireEvent.click(screen.getByRole('button', { name: 'Copier le code' }))
    expect(copie).toHaveBeenCalledWith(original)
    const partage = markdownPartage('exemple', `~~~xml\n${casse}\n~~~\nFin.`)
    expect(partage).toContain(original)
    expect(partage).not.toContain('\u200b')
  })
})
