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
  it('résultats coupés avant « N résultat(s) » : pas une panne', () => {
    const rendre = (titre: string, code: string, sortie: string) => render(
      <LigneEtape
        etape={{ titre, code, langue: 'python', sortie, enCours: false } as never}
        lignesApercu={0}
      />,
    ).container.textContent ?? ''
    const extraits = '[1] Prix — a.fr\n    De 5 500 à 6 500 €\n[2] Easy error-free UPS — b.com\n    500 VA'
    expect(rendre('Recherché sur le web', 'run(["C:\\src\\web.py", "chercher"])', extraits)).toContain('✓')
    expect(rendre('Chercher le prix', 'x', 'SyntaxError: truncated\nRésultats du corpus pour « prix » (5) :\n\n[1] a')).toContain('✓')
    expect(rendre('Recherché sur le web', 'run(["web.py"])', 'Traceback\nValueError: clé absente')).toContain('✗')
  })
})
