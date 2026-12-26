import { render } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { LigneEtape, titreEtape } from './Etapes'

const ligne = (sortie: string) =>
  render(
    <LigneEtape
      etape={{ titre: 'Lit fr.wikipedia.org', code: '', langue: 'python', sortie, enCours: false } as never}
      lignesApercu={0}
    />,
  ).container.textContent ?? ''

describe('Etapes — page web lue', () => {
  it('un nombre 500 dans le texte de la page n’est pas une panne', () => {
    const texte = ligne('Page ouverte.\nTexte, partie 1 sur 17 :\n1 500 habitants, status, Error de date\n')
    expect(texte).toContain('✓')
    expect(texte).not.toContain('✗')
  })
  it('une vraie erreur HTTP reste signalée', () => {
    expect(ligne('HTTP 500 : erreur du serveur')).toContain('✗')
  })
  it('la recherche sur un site a un titre clair', () => {
    expect(
      titreEtape('print(subprocess.run([sys.executable, r"C:\\x\\page.py", "chercher", "wikipedia", "Yamoussoukro"]).stdout)', 'python'),
    ).toBe('Cherche « Yamoussoukro » sur wikipedia')
  })
})
