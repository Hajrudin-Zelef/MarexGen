import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import type { RefObject } from 'react'
import MesDemandes, { libellesDemandes } from './components/MesDemandes'
import { basculerRaisonnement, cleRaisonnement, etatRaisonnement } from './raisonnement'
import { demandePartage, markdownPartage, reponsePartage } from './partage'
import type { Modele } from './components/panneaux/Modeles'
import { MARQUEUR_JOINTS } from './pieces'

function modele(
  label: string,
  fournisseur: string,
  raisonnement?: Modele['raisonnement'],
): Modele {
  return { label, fournisseur, prioritaire: false, raisonnement }
}

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

describe('lot 14m : raisonnement (bouton cerveau)', () => {
  it('états par défaut et réglages par modèle (DeepSeek, OpenRouter, OpenCode Go)', () => {
    const ds = modele('deepseek-flash', 'DeepSeek')
    // Jamais cliqué : éteint, et le pont envoie bien l'ordre d'arrêt.
    expect(etatRaisonnement(ds, undefined)).toEqual({
      actif: false, disponible: true, titre: 'Raisonnement désactivé : plus rapide',
    })
    expect(etatRaisonnement(ds, { [cleRaisonnement(ds)]: true }).titre)
      .toBe('Raisonnement activé : plus réfléchi, plus lent')

    const ogg = modele('hy3', 'OpenCodeGo', { etat: 'inconnu', defaut: false })
    expect(etatRaisonnement(ogg, { [cleRaisonnement(ogg)]: true })).toMatchObject({
      actif: false, disponible: false, titre: 'Réglage non disponible chez ce fournisseur',
    })
    expect(basculerRaisonnement(ogg, {})).toBeNull()

    const orReglable = modele('a/b', 'OpenRouter', { etat: 'reglable', defaut: false })
    expect(etatRaisonnement(orReglable, {})).toMatchObject({ actif: false, disponible: true })
    expect(basculerRaisonnement(orReglable, { autre: true })).toEqual({
      autre: true, 'OpenRouter|a/b': true,
    })
    const orToujours = modele('a/tj', 'OpenRouter', { etat: 'toujours', defaut: true })
    expect(etatRaisonnement(orToujours, {})).toMatchObject({
      actif: true, disponible: false, titre: 'Ce modèle raisonne toujours',
    })
    expect(basculerRaisonnement(orToujours, {})).toBeNull()
    const orAucun = modele('a/non', 'OpenRouter', { etat: 'aucun', defaut: false })
    expect(etatRaisonnement(orAucun, {})).toMatchObject({
      actif: false, disponible: false, titre: 'Ce modèle ne raisonne pas',
    })
    const orInconnu = modele('a/inc', 'OpenRouter')
    expect(etatRaisonnement(orInconnu, {})).toMatchObject({
      actif: false, disponible: false, titre: 'Information pas encore disponible',
    })
    expect(etatRaisonnement(orInconnu, undefined)).toMatchObject({
      actif: false, disponible: false, titre: 'Information pas encore disponible',
    })
    expect(etatRaisonnement(null, {})).toMatchObject({ disponible: false })
  })
})

describe('lot 14m : partage (texte affiché seulement, Markdown)', () => {
  it('sans étapes, sans code exécuté, sans carte ni CHOIX, sources en liens, secret masqué intact', () => {
    const texte = [
      'Réponse **visible** avec clé sk-or-v1-••••abcd.',
      '',
      '```python',
      "import os",
      "print('secret')",
      '```',
      '',
      ':::carte {"type":"encadre","titre":"Ne pas partager","elements":[{"titre":"x","valeur":"1"}]} :::',
      '',
      ':::carte {"type":"sources","liens":[{"titre":"Source A","url":"https://exemple.com/a"}]} :::',
      '',
      'CHOIX : oui | non',
    ].join('\n')
    const md = markdownPartage('Ma demande', texte, [
      { titre: 'Source B', domaine: 'exemple.com', url: 'https://exemple.com/b' },
      { titre: 'Doublon', domaine: 'exemple.com', url: 'https://exemple.com/a' },
    ])
    expect(md).toContain('## Demande\n\nMa demande')
    expect(md).toContain('## Réponse\n\nRéponse **visible** avec clé sk-or-v1-••••abcd.')
    expect(md).toContain('[Source A](https://exemple.com/a)')
    expect(md).toContain('[Source B](https://exemple.com/b)')
    expect(md.match(/https:\/\/exemple\.com\/a/g)?.length).toBe(1)
    expect(md).not.toContain('import os')
    expect(md).not.toContain('print(')
    expect(md).not.toContain(':::carte')
    expect(md).not.toContain('Ne pas partager')
    expect(md).not.toContain('CHOIX')
    expect(md).not.toContain('"type"')

    // Une ligne « Sources : » d'origine sans pastilles n'est pas perdue.
    const simple = reponsePartage('Texte.\n\nSources : https://exemple.com/a')
    expect(simple).toContain('Sources : https://exemple.com/a')
  })

  it('demande avec fichiers joints : texte + noms des fichiers', () => {
    const brut = 'Lis ce document' + MARQUEUR_JOINTS + '- "C:\\\\docs\\\\rapport.pdf"]'
    expect(demandePartage(brut)).toBe('Lis ce document\n\nFichiers joints : rapport.pdf')
    const seul = MARQUEUR_JOINTS.trimStart() + '- "C:\\\\docs\\\\rapport.pdf"]'
    expect(demandePartage(seul)).toBe('Fichiers joints : rapport.pdf')
  })
})

describe('lot 14m : volet Mes demandes', () => {
  it('libellés : libelleMessageUtilisateur et premier fichier si demande de fichiers seule', () => {
    const brut = MARQUEUR_JOINTS.trimStart() + '- "C:\\\\docs\\\\premier.pdf"\n- "C:\\\\docs\\\\second.pdf"]'
    const libelles = libellesDemandes([
      { id: 'm-1', role: 'assistant', contenu: 'ignoré' },
      { id: 'm-2', role: 'user', contenu: 'RÉSUMÉ DU MATIN — 25/12/2026' },
      { id: 'm-3', role: 'user', contenu: brut },
    ])
    expect(libelles).toEqual([
      { id: 'm-2', texte: 'Résumé du matin' },
      { id: 'm-3', texte: 'premier.pdf' },
    ])
  })

  it('500 demandes : tirets resserrés, liste complète, un seul calcul visible par image', () => {
    let rappels = 0
    vi.spyOn(window, 'requestAnimationFrame').mockImplementation(() => {
      rappels += 1
      return rappels
    })
    vi.spyOn(window, 'cancelAnimationFrame').mockImplementation(() => {})
    const zone = document.createElement('div')
    document.body.appendChild(zone)
    Object.defineProperty(zone, 'scrollHeight', { configurable: true, value: 50_000 })
    Object.defineProperty(zone, 'clientHeight', { configurable: true, value: 600 })
    Object.defineProperty(zone, 'scrollTop', { configurable: true, writable: true, value: 0 })
    const zoneRef = { current: zone } as RefObject<HTMLDivElement | null>
    const demandes = Array.from({ length: 500 }, (_, i) => ({
      id: `m-${i}`,
      texte: `Demande numéro ${i}`,
    }))
    const surAller = vi.fn()
    const { container } = render(
      <MesDemandes demandes={demandes} zoneRef={zoneRef} surAller={surAller} />,
    )
    const racine = container.querySelector('.mes-demandes') as HTMLElement
    expect(racine.className).toContain('dense')
    expect(container.querySelectorAll('.mes-demande-tiret')).toHaveLength(500)

    fireEvent.click(screen.getByRole('button', { name: 'Mes demandes' }))
    const options = container.querySelectorAll('.mes-demandes-liste [role="option"]')
    expect(options).toHaveLength(500)
    expect(options[499]?.textContent).toBe('Demande numéro 499')
    fireEvent.click(options[499] as HTMLElement)
    expect(surAller).toHaveBeenCalledWith('m-499', 499, true)

    // Plusieurs événements scroll dans la même image → un seul calcul planifié.
    rappels = 0
    fireEvent.scroll(zone)
    fireEvent.scroll(zone)
    fireEvent.scroll(zone)
    expect(rappels).toBe(1)
    zone.remove()
  })
})

import Conversation from './components/Conversation'
import { etatInitial, scrollbackReducer as reducteur, type Bloc } from './scrollback/reducteur'
import { within } from '@testing-library/react'

describe('lot 14m corrections : pouces et rangée', () => {
  const bloc = (id: string, genre: Bloc['genre'], contenu: string, role?: Bloc['role'], arrete?: boolean): Bloc =>
    ({ id, genre, contenu, fige: true, role, arrete })
  const rendre = (blocs: Bloc[], reactions: Record<string, 1 | -1> = {}, noter = vi.fn()) =>
    render(<Conversation etat={{ blocs, suiviAuto: true, nonVus: 0 }} envoyer={vi.fn()}
      enTour={false} reactions={reactions} surNoterReponse={noter} surRelancer={vi.fn()} />)

  it('pouce : même clé en direct (un bloc) et à la réouverture (transcript découpé)', () => {
    const noter = vi.fn()
    const direct = rendre([
      bloc('message-1', 'message', 'Première demande', 'user'),
      bloc('message-2', 'message', 'Je regarde.\n```python\nprint(1)\n```\nRéponse un.', 'assistant'),
      bloc('meta-1', 'meta', '↳ M · 1.0s'),
      bloc('message-3', 'message', 'Deuxième demande', 'user'),
      bloc('message-4', 'message', 'Réponse deux.', 'assistant'),
      bloc('meta-2', 'meta', '↳ M · 1.0s'),
    ], {}, noter)
    const reponses = direct.container.querySelectorAll('.reponse')
    fireEvent.click(within(reponses[0] as HTMLElement).getByRole('button', { name: 'Pouce haut' }))
    fireEvent.click(within(reponses[1] as HTMLElement).getByRole('button', { name: 'Pouce bas' }))
    const cles = noter.mock.calls.map((c) => c[0] as string)
    expect(cles[0]).toMatch(/^d-[0-9a-f]{16}-1$/)
    expect(cles[1]).toMatch(/^d-[0-9a-f]{16}-1$/)
    expect(cles[0]).not.toBe(cles[1])
    direct.unmount()
    // Réouverture : forme transcript_de (texte, code, sortie, texte séparés).
    const etat = reducteur(etatInitial(), { type: 'chargerTranscript', messages: [
      { role: 'user', content: 'Première demande' },
      { role: 'assistant', content: 'Je regarde.' },
      { role: 'assistant', content: '```python\nprint(1)\n```' },
      { role: 'computer', content: '1\n' },
      { role: 'assistant', content: 'Réponse un.' },
      { role: 'user', content: 'Deuxième demande' },
      { role: 'assistant', content: 'Réponse deux.' },
    ] })
    const rouvert = render(<Conversation etat={etat} envoyer={vi.fn()} enTour={false}
      reactions={{ [cles[0]!]: 1, [cles[1]!]: -1 }} surNoterReponse={vi.fn()} surRelancer={vi.fn()} />)
    const apres = rouvert.container.querySelectorAll('.reponse')
    expect(within(apres[0] as HTMLElement).getByRole('button', { name: 'Pouce haut' })
      .getAttribute('aria-pressed')).toBe('true')
    expect(within(apres[0] as HTMLElement).getByRole('button', { name: 'Pouce bas' })
      .getAttribute('aria-pressed')).toBe('false')
    expect(within(apres[1] as HTMLElement).getByRole('button', { name: 'Pouce bas' })
      .getAttribute('aria-pressed')).toBe('true')
    expect(within(apres[1] as HTMLElement).getByRole('button', { name: 'Pouce haut' })
      .getAttribute('aria-pressed')).toBe('false')
  })

  it('rangée présente après arrêt, erreur, refus et carte seule ; ↳ selon le cas', () => {
    const cas: Array<[Bloc[], boolean]> = [
      [[bloc('message-1', 'message', 'Q', 'user'),
        bloc('message-2', 'message', 'Partiel.', 'assistant'),
        bloc('meta-1', 'meta', '↳ M · 1.0s · Arrêté', undefined, true)], true],
      [[bloc('message-1', 'message', 'Q', 'user'),
        bloc('message-2', 'message', 'Partiel.', 'assistant'),
        bloc('meta-1', 'meta', '↳ M · 1.0s'),
        bloc('erreur-1', 'activite', 'Erreur réseau')], true],
      [[bloc('message-1', 'message', 'Q', 'user'),
        bloc('message-2', 'message', 'Je ne peux pas.', 'assistant'),
        bloc('meta-1', 'meta', '↳ M · 1.0s'),
        bloc('refus-1', 'activite', 'Refusé')], false],
      [[bloc('message-1', 'message', 'Q', 'user'),
        bloc('message-2', 'message',
          ':::carte {"type":"encadre","titre":"T","elements":[{"titre":"x","valeur":"1"}]} :::', 'assistant'),
        bloc('meta-1', 'meta', '↳ M · 1.0s')], false],
    ]
    for (const [blocs, metaEnEntier] of cas) {
      const vue = rendre(blocs)
      expect(screen.getByRole('button', { name: 'Copier la réponse' })).toBeTruthy()
      expect(screen.getByRole('button', { name: 'Relancer' })).toBeTruthy()
      if (metaEnEntier) {
        expect(vue.container.querySelector('.bloc-meta')?.textContent).toContain('↳')
        expect(screen.queryByRole('button', { name: 'Données' })).toBeNull()
      } else {
        expect(screen.getByRole('button', { name: 'Données' })).toBeTruthy()
        expect(vue.container.querySelector('.bloc-meta')).toBeNull()
      }
      vue.unmount()
    }
  })
})

import { cleReactionDemande, clesReaction } from './components/Conversation'

describe('lot 14m retouche : clés en un passage', () => {
  it('500 demandes (avec doublons) : mêmes clés que cleReactionDemande', () => {
    const demandes = Array.from({ length: 500 }, (_, i) =>
      i % 7 === 0 ? 'Demande répétée' : `Demande numéro ${i}  avec   espaces`)
    const blocs: Bloc[] = []
    demandes.forEach((d, i) => {
      blocs.push({ id: `message-${2 * i + 1}`, genre: 'message', contenu: d, fige: true, role: 'user' })
      blocs.push({ id: `message-${2 * i + 2}`, genre: 'message', contenu: `Réponse ${i}`, fige: true, role: 'assistant' })
    })
    const cles = clesReaction(blocs)
    for (let i = 0; i < 500; i++) {
      expect(cles.get(2 * i + 1)).toBe(cleReactionDemande(demandes, i))
    }
  })
})
