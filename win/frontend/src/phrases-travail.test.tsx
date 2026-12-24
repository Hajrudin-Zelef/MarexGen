import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import Conversation from './components/Conversation'
import { estPhraseDeTravail } from './components/Etapes'
import type { Bloc, EtatScrollback } from './scrollback/reducteur'

const CTX = { suiviEtape: true, texteApres: true }

describe('lot 14h : règle exacte de la phrase de travail', () => {
  it('tournures de travail acceptées', () => {
    for (const t of [
      'Je relance correctement…',
      'Je vérifie la page…',
      "J'ouvre le navigateur.",
      "D'accord, je vérifie.",
      "D'accord, j'ouvre la page.",
      'OK je lance.',
      'Bien, je continue.',
      'Maintenant je vérifie.',
      'Ensuite je relance.',
      'Voyons ce résultat.',
      'Un instant, je vérifie.',
    ]) {
      expect(estPhraseDeTravail(t, CTX), t).toBe(true)
    }
  })

  it('cas refusés (au moindre doute le texte reste dans la réponse)', () => {
    const refuses = [
      'La page est prête.', // pas une tournure de travail
      'Je vérifie 2 pages.', // chiffre
      'Je vérifie ?', // point d'interrogation
      'Je vérifie **tout**.', // gras
      'Je lis src/web.py.', // chemin de fichier
      'Je supprime le fichier.', // mot interdit supprim
      'Je vérifie le risque.', // risque
      'Attention, je vérifie.', // pas tournure + mot interdit
      "Je vérifie, j'envoie.", // envoy
      "Je paye l'abonnement.", // pay
      'Je vérifie. Je contrôle. Je conclus.', // 3 phrases
      'Je vérifie\n- élément', // liste
      'Je vérifie\n# Titre', // titre
      'Je vérifie | tableau', // tableau
      'Je lis https://exemple.com', // lien
      'Je vérifie\n```python\nprint(1)\n```', // fence
      'Je vérifie\n:::carte {"type":"fiche"}', // carte
      'Je vérifie\nCHOIX : Oui | Non', // ligne CHOIX
      'Je vérifie\nTÂCHE PROPOSÉE : faire', // ligne TÂCHE
      'Je ' + 'x'.repeat(200), // > 200 caractères
    ]
    for (const t of refuses) {
      expect(estPhraseDeTravail(t, CTX), t).toBe(false)
    }
    expect(estPhraseDeTravail('Je vérifie…', { suiviEtape: false, texteApres: true })).toBe(false)
    expect(estPhraseDeTravail('Je vérifie…', { suiviEtape: true, texteApres: false })).toBe(false)
    expect(estPhraseDeTravail('Je vérifie…', { suiviEtape: true, texteApres: true, arrete: true })).toBe(false)
  })
})

function etatDe(contenu: string, opts: { fige?: boolean; arrete?: boolean } = {}): EtatScrollback {
  const blocs: Bloc[] = [
    { id: 'message-1', genre: 'message', contenu, fige: opts.fige ?? true, role: 'assistant' },
  ]
  if (opts.arrete) {
    blocs.push({ id: 'meta-1', genre: 'meta', contenu: '', fige: true, arrete: true })
  }
  return { blocs, suiviAuto: true, nonVus: 0 }
}

function rendre(etat: EtatScrollback, enTour = false) {
  return render(<Conversation etat={etat} envoyer={() => {}} enTour={enTour} />)
}

const REPONSE = "Je relance correctement…\n\n```python\nprint(1)\n```\n\nRéponse finale."

afterEach(() => cleanup())

describe('lot 14h : phrases de travail dans les étapes (Conversation)', () => {
  it('phrase courte avant une étape → dans les étapes, réponse finale intacte', () => {
    rendre(etatDe(REPONSE))
    // à la fin du tour la liste est repliée : la phrase est repliée avec elle
    expect(document.querySelector('.etape-phrase')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: /étape/ }))
    expect(document.querySelector('.etape-phrase')?.textContent).toBe('Je relance correctement…')
    expect(document.querySelector('.bloc-assistant')?.textContent).toContain('Réponse finale.')
    expect(document.querySelector('.bloc-assistant')?.textContent).not.toContain('Je relance correctement')
  })

  it('prix, avertissement, question, liste, carte, lien → restent dans la réponse', () => {
    const phrases = [
      'Je vérifie le prix : 450 000 FCFA.',
      'Je supprime le fichier.',
      'Je vérifie ?',
      'Je vérifie : est-ce utile ?',
      'Je lis https://exemple.com',
      'Je vérifie\n- élément',
      'Je vérifie\n:::carte {"type":"fiche","titre":"X"}',
      'Je vérifie 3 pages.',
    ]
    for (const phrase of phrases) {
      cleanup()
      rendre(etatDe(`${phrase}\n\n\`\`\`python\nprint(1)\n\`\`\`\n\nRéponse finale.`))
      fireEvent.click(screen.getByRole('button', { name: /étape/ }))
      expect(document.querySelector('.etape-phrase'), phrase).toBeNull()
      expect(document.querySelector('.bloc-assistant')?.textContent).toContain(phrase.split('\n')[0])
    }
  })

  it('message finissant par CHOIX : les phrases de travail sont quand même déplacées', () => {
    const contenu = "Je vérifie la page…\n\n```python\nprint(1)\n```\n\nRéponse finale.\nCHOIX : Oui | Non"
    rendre(etatDe(contenu))
    fireEvent.click(screen.getByRole('button', { name: /étape/ }))
    expect(document.querySelector('.etape-phrase')?.textContent).toBe('Je vérifie la page…')
    expect(document.querySelector('.bloc-assistant')?.textContent).toContain('Réponse finale.')
  })

  it('réponse arrêtée → rien ne bouge ; sans texte après la dernière étape → rien ne bouge', () => {
    rendre(etatDe(REPONSE, { arrete: true }))
    fireEvent.click(screen.getByRole('button', { name: /étape/ }))
    expect(document.querySelector('.etape-phrase')).toBeNull()
    expect(document.querySelector('.bloc-assistant')?.textContent).toContain('Je relance correctement')

    cleanup()
    rendre(etatDe("Je relance correctement…\n\n```python\nprint(1)\n```\n"))
    fireEvent.click(screen.getByRole('button', { name: /étape/ }))
    expect(document.querySelector('.etape-phrase')).toBeNull()
    expect(document.querySelector('.bloc-assistant')?.textContent).toContain('Je relance correctement')
  })

  it('l’arrêt d’un tour suivant ne change pas une réponse déjà terminée', () => {
    const etat = etatDe(REPONSE)
    etat.blocs.push(
      { id: 'message-2', genre: 'message', contenu: 'Autre question', fige: true, role: 'user' },
      { id: 'message-3', genre: 'message', contenu: 'Début', fige: true, role: 'assistant' },
      { id: 'meta-1', genre: 'meta', contenu: '', fige: true, arrete: true },
    )
    rendre(etat)
    fireEvent.click(screen.getByRole('button', { name: /étape/ }))
    expect(document.querySelector('.etape-phrase')?.textContent).toBe('Je relance correctement…')
  })

  it('pendant le tour, rien ne change (pas de tri ni de déplacement)', () => {
    rendre(etatDe(REPONSE, { fige: false }), true)
    expect(document.querySelector('.bloc-vivant')?.textContent).toContain('Je relance correctement')
    expect(document.querySelector('.etape-phrase')).toBeNull()
  })

  it('session rouverte : même rendu ; Copier garde la phrase (affichage seulement)', async () => {
    const ecrire = vi.fn().mockResolvedValue(undefined)
    Object.assign(navigator, { clipboard: { writeText: ecrire } })
    const contenu = REPONSE
    const etat = etatDe(contenu)
    const { unmount } = rendre(etat)
    fireEvent.click(screen.getByRole('button', { name: /étape/ }))
    expect(document.querySelector('.etape-phrase')?.textContent).toBe('Je relance correctement…')
    fireEvent.click(screen.getByRole('button', { name: 'Copier la réponse' }))
    expect(ecrire).toHaveBeenCalledWith(contenu)
    expect(etat.blocs[0]?.contenu).toBe(contenu) // contenu/session inchangés
    unmount()

    rendre(etatDe(contenu)) // rouverte : mêmes blocs figés → même rendu
    fireEvent.click(screen.getByRole('button', { name: /étape/ }))
    expect(document.querySelector('.etape-phrase')?.textContent).toBe('Je relance correctement…')
    expect(document.querySelector('.bloc-assistant')?.textContent).toContain('Réponse finale.')
  })

  it('plusieurs phrases avant la même étape : ordre conservé au-dessus de l’étape', () => {
    const contenu = "Je vérifie la page…\n\nJ'attends le résultat.\n\n```python\nprint(1)\n```\n\nRéponse finale."
    rendre(etatDe(contenu))
    fireEvent.click(screen.getByRole('button', { name: /étape/ }))
    const phrase = document.querySelector('.etape-phrase')?.textContent ?? ''
    expect(phrase).toContain('Je vérifie la page…')
    expect(phrase).toContain("J'attends le résultat.")
  })
})
