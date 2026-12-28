// Lot 18-1 B : éditeur de modèles A4 (frontend) — logique pure,
// manipulation sur la page, historique, brouillon, questions Oui/Non,
// portée des réglages, avertissements. Backend simulé au contrat
// « modeles- » documenté dans EditeurModeles.tsx.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  alertesLisibilite,
  choisirCompactage,
  deplacerBloc,
  deplacerBlocPas,
  renommerCaseSignature,
  THEME_DEFAUT_EDITEUR,
  totauxCaches,
  type BlocModele,
} from './documents'
import EditeurModeles, {
  analyserListeModeles,
  retirerSignatureCachet,
} from './components/panneaux/EditeurModeles'
import { app } from './wails'

vi.mock('./wails', () => ({
  app: {
    DocumentsOutil: vi.fn(),
    DocumentsChoisirLogoModele: vi.fn(async () => ({})),
    DocumentsImporterModeles: vi.fn(async () => ({})),
    DocumentsExporterModeles: vi.fn(async () => ({})),
  },
}))
const outil = vi.mocked(app.DocumentsOutil)

const BLOCS: BlocModele[] = [
  { id: 'entete', genre: 'entete', visible: true, largeur: 'pleine', alignement: 'gauche' },
  { id: 'titre', genre: 'titre', titre: 'Devis', visible: true, largeur: 'pleine', alignement: 'gauche' },
  {
    id: 'informations', genre: 'informations', visible: true, largeur: 'pleine', alignement: 'gauche',
    champs: [
      { cle: 'client', libelle: 'Client' },
      { cle: 'date', libelle: 'Date' },
    ],
  },
  {
    id: 'lignes', genre: 'tableau', source: 'lignes', visible: true, largeur: 'pleine', alignement: 'gauche',
    champs: [
      { cle: 'designation', libelle: 'Désignation', largeur: 52 },
      { cle: 'quantite', libelle: 'Qté', largeur: 8 },
    ],
  },
  { id: 'totaux', genre: 'totaux', visible: true, largeur: 'demi', alignement: 'droite' },
  {
    id: 'signatures', genre: 'signatures', visible: true, largeur: 'pleine', alignement: 'gauche',
    champs: [{ libelle: 'Votre service', lignes: ['Nom, date et signature :'] }],
  },
  { id: 'pied', genre: 'pied', visible: true, largeur: 'pleine', alignement: 'gauche' },
]

const NOMS_TYPES = [
  { type: 'devis', nom: 'Devis' },
  { type: 'intervention', nom: "Fiche d'intervention" },
  { type: 'rapport', nom: 'Rapport hebdomadaire' },
  { type: 'reunion', nom: 'Compte rendu de réunion' },
  { type: 'visite', nom: 'Rapport de visite' },
]

function candidatComplet(blocs = BLOCS) {
  const types: any = {}
  for (const { type } of NOMS_TYPES) {
    types[type] = {
      utilise: 'principal',
      modeles:
        type === 'devis'
          ? [
              { id: 'principal', nom: 'Modèle principal', blocs },
              { id: 'copie-1', nom: 'Devis bleu', blocs },
            ]
          : [{ id: 'principal', nom: 'Modèle principal', blocs }],
    }
  }
  return {
    version: 1,
    theme: THEME_DEFAUT_EDITEUR,
    logo: { fichier: '', taille_mm: 52, position: 'gauche' },
    types,
  }
}

let brouillonSimule: any = null

function installerBackend() {
  outil.mockImplementation(async (commande: string, donnees: any) => {
    switch (commande) {
      case 'modeles-lire': {
        const complet = candidatComplet()
        return {
          candidat: complet,
          applique: complet,
          brouillon: brouillonSimule
            ? { candidat: brouillonSimule, maj_le: '2026-12-27T00:00:00' }
            : null,
          types: NOMS_TYPES,
          originaux: { devis: BLOCS },
          avertissements: [],
        }
      }
      case 'modeles-apercu': {
        const modele = donnees.candidat.types[donnees.type].modeles.find(
          (m: any) => m.id === donnees.id,
        )
        const visibles = modele.blocs.filter((b: any) => b.visible)
        return {
          html:
            '<html><body>' +
            visibles.map((b: any) => `<div data-bloc="${b.id}">${b.titre ?? b.genre}</div>`).join('') +
            '<img class="img-signature-cachet" src="data:image/png;base64,AAAA">' +
            '</body></html>',
          blocs: modele.blocs.map((b: any) => ({
            id: b.id, genre: b.genre, titre: b.titre ?? '',
            visible: b.visible, cache: !b.visible,
          })),
          positions: visibles.map((b: any, i: number) => ({
            id: b.id, gauche: 0.07, haut: 0.05 + i * 0.12, largeur: 0.86, hauteur: 0.1,
          })),
          avertissements: [],
        }
      }
      case 'modeles-dupliquer': {
        const candidat = JSON.parse(JSON.stringify(donnees.candidat))
        const entree = candidat.types[donnees.type]
        const source = entree.modeles.find((m: any) => m.id === donnees.id)
        entree.modeles.push({
          ...JSON.parse(JSON.stringify(source)),
          id: 'principal-copie',
          nom: `${source.nom} (copie)`,
        })
        return { candidat, avertissements: [] }
      }
      case 'modeles-essai':
        return { essai: true, avertissements: [] }
      case 'modeles-valider':
        return {
          candidat: donnees.candidat,
          applique: donnees.candidat,
          brouillon: null,
          types: NOMS_TYPES,
          avertissements: [],
        }
      default:
        return { candidat: donnees.candidat, avertissements: [] }
    }
  })
}

function appels(commande: string) {
  return outil.mock.calls.filter(([c]) => c === commande)
}
// Modèle édité extrait du dernier candidat complet envoyé à l'aperçu.
function dernierCandidat() {
  const liste = appels('modeles-apercu')
  const charge = liste[liste.length - 1]?.[1] as any
  const complet = charge?.candidat
  const modele = complet?.types?.[charge?.type]?.modeles?.find(
    (m: any) => m.id === charge?.id,
  )
  return {
    blocs: modele?.blocs ?? [],
    theme: modele?.theme ?? complet?.theme,
    seulement_ce_modele: Boolean(modele?.theme || modele?.logo),
    logo: {
      place: (modele?.logo ?? complet?.logo)?.position,
      taille_mm: (modele?.logo ?? complet?.logo)?.taille_mm,
    },
  }
}

async function monter(surFermer = vi.fn()) {
  render(<EditeurModeles surFermer={surFermer} />)
  await screen.findByText('Modèles — Devis')
  await waitFor(() => expect(appels('modeles-apercu').length).toBeGreaterThan(0))
  return surFermer
}

beforeEach(() => {
  vi.clearAllMocks()
  brouillonSimule = null
  installerBackend()
})
afterEach(() => cleanup())

describe('logique pure', () => {
  it('déplacement borné par en-tête et pied', () => {
    const ids = (blocs: BlocModele[]) => blocs.map((b) => b.id)
    expect(ids(deplacerBloc(BLOCS, 'informations', 0))[0]).toBe('entete')
    expect(ids(deplacerBloc(BLOCS, 'informations', 99)).at(-1)).toBe('pied')
    expect(deplacerBloc(BLOCS, 'entete', 3)).toBe(BLOCS)
    expect(deplacerBloc(BLOCS, 'pied', 0)).toBe(BLOCS)
    expect(ids(deplacerBlocPas(BLOCS, 'titre', -1))).toEqual(ids(BLOCS))
    expect(ids(deplacerBlocPas(BLOCS, 'titre', 1))[1]).toBe('informations')
  })

  it('lisibilité signalée sans bloquer, totaux cachés', () => {
    expect(alertesLisibilite(THEME_DEFAUT_EDITEUR)).toEqual([])
    expect(
      alertesLisibilite({ ...THEME_DEFAUT_EDITEUR, couleur_texte: '#ffffff' })
        .length,
    ).toBeGreaterThan(0)
    expect(totauxCaches('devis', BLOCS)).toBe(false)
    expect(
      totauxCaches(
        'devis',
        BLOCS.map((b) => (b.genre === 'totaux' ? { ...b, visible: false } : b)),
      ),
    ).toBe(true)
    expect(totauxCaches('rapport', [])).toBe(false)
  })

  it('lecture tolérante de la liste et signature jamais montrée', () => {
    const liste = analyserListeModeles({
      candidat: candidatComplet(),
      types: NOMS_TYPES,
    })
    expect(liste).toHaveLength(11) // lot 18-6 : + fiche technique
    expect(liste[0]?.nom).toBe('Devis')
    expect(liste[0]?.modeles[0]).toMatchObject({
      id: 'principal',
      utilise: true,
      original: true,
    })
    expect(liste[0]?.modeles[1]?.nom).toBe('Devis bleu')
    const html = retirerSignatureCachet(
      '<img class="logo" src="data:,x"><img class="img-signature-cachet" src="data:,y">',
    )
    expect(html).toContain('class="logo"')
    expect(html).not.toContain('signature')
  })
})

describe('éditeur', () => {
  it('11 types à gauche (18-6), page A4 isolée, zones de blocs, signature retirée', async () => {
    await monter()
    const nomsTypes = [...document.querySelectorAll('.em-type-nom')].map(
      (el) => el.textContent,
    )
    expect(nomsTypes).toEqual([
      'Devis',
      "Fiche d'intervention",
      'Rapport hebdomadaire',
      'Compte rendu de réunion',
      'Rapport de visite',
      'Contrat de maintenance',
      'Contrat de location',
      'Devis de contrat',
      'Planning annuel',
      'Relevé de compteur',
      'Fiche technique',
    ])
    expect(screen.getByText('Devis bleu')).toBeTruthy()
    expect(screen.getByText('utilisé')).toBeTruthy()
    const cadre = document.querySelector('iframe') as HTMLIFrameElement
    expect(cadre.getAttribute('sandbox')).not.toContain('allow-scripts')
    await waitFor(() =>
      expect(document.querySelector('[data-bloc-zone="totaux"]')).toBeTruthy(),
    )
    expect(cadre.getAttribute('srcdoc') ?? '').not.toContain('img-signature')
  })

  it('cacher les totaux avertit ; Ctrl+Z annule, Ctrl+Y refait', async () => {
    await monter()
    await waitFor(() =>
      expect(document.querySelector('[data-bloc-zone="totaux"]')).toBeTruthy(),
    )
    fireEvent.pointerDown(
      document.querySelector('[data-bloc-zone="totaux"]') as Element,
    )
    fireEvent.click(screen.getByRole('button', { name: 'Cacher' }))
    expect(await screen.findByText(/totaux du devis sont cachés/)).toBeTruthy()
    const racine = document.querySelector('.em-racine') as Element
    fireEvent.keyDown(racine, { key: 'z', ctrlKey: true })
    await waitFor(() =>
      expect(screen.queryByText(/totaux du devis sont cachés/)).toBeNull(),
    )
    fireEvent.keyDown(racine, { key: 'y', ctrlKey: true })
    expect(await screen.findByText(/totaux du devis sont cachés/)).toBeTruthy()
  })

  it('Alt + flèche déplace, double-clic titre Entrée valide, Échap annule', async () => {
    await monter()
    await waitFor(() =>
      expect(document.querySelector('[data-bloc-zone="informations"]')).toBeTruthy(),
    )
    fireEvent.keyDown(
      document.querySelector('[data-bloc-zone="informations"]') as Element,
      { key: 'ArrowDown', altKey: true },
    )
    await waitFor(() => {
      const ids = dernierCandidat().blocs.map((b: any) => b.id)
      expect(ids.indexOf('informations')).toBeGreaterThan(ids.indexOf('lignes'))
    })
    fireEvent.doubleClick(
      document.querySelector('[data-bloc-zone="titre"]') as Element,
    )
    const champTitre = await waitFor(() => {
      const el = document.querySelector('.em-edition input')
      if (!el) throw new Error('édition absente')
      return el as HTMLInputElement
    })
    fireEvent.change(champTitre, { target: { value: 'Devis travaux' } })
    fireEvent.keyDown(champTitre, { key: 'Enter' })
    await waitFor(() =>
      expect(
        dernierCandidat().blocs.find((b: any) => b.id === 'titre').titre,
      ).toBe('Devis travaux'),
    )
    fireEvent.doubleClick(
      document.querySelector('[data-bloc-zone="titre"]') as Element,
    )
    const champ2 = await waitFor(() => {
      const el = document.querySelector('.em-edition input')
      if (!el) throw new Error('édition absente')
      return el as HTMLInputElement
    })
    fireEvent.change(champ2, { target: { value: 'Perdu' } })
    fireEvent.keyDown(champ2, { key: 'Escape' })
    await waitFor(() =>
      expect(document.querySelector('.em-edition')).toBeNull(),
    )
    expect(
      dernierCandidat().blocs.find((b: any) => b.id === 'titre').titre,
    ).toBe('Devis travaux')
  })

  it('champs : décocher, ordre, largeur de colonne, demi-page', async () => {
    await monter()
    fireEvent.click(screen.getByRole('button', { name: 'Informations' }))
    fireEvent.click(screen.getByLabelText('Afficher Date'))
    await waitFor(() => {
      const bloc = dernierCandidat().blocs.find((b: any) => b.id === 'informations')
      expect(bloc.champs.map((c: any) => c.cle)).toEqual(['client'])
    })
    fireEvent.change(screen.getByLabelText('Largeur'), {
      target: { value: 'demi' },
    })
    await waitFor(() =>
      expect(
        dernierCandidat().blocs.find((b: any) => b.id === 'informations')
          .largeur,
      ).toBe('demi'),
    )
    fireEvent.click(screen.getByRole('button', { name: 'Tableau' }))
    fireEvent.change(screen.getByLabelText(/Largeur Désignation/), {
      target: { value: '60' },
    })
    await waitFor(() => {
      const bloc = dernierCandidat().blocs.find((b: any) => b.id === 'lignes')
      expect(bloc.champs[0].largeur).toBe(60)
    })
    fireEvent.click(screen.getByLabelText('Descendre Désignation'))
    await waitFor(() => {
      const bloc = dernierCandidat().blocs.find((b: any) => b.id === 'lignes')
      expect(bloc.champs.map((c: any) => c.cle)).toEqual([
        'quantite',
        'designation',
      ])
    })
  })

  it('page : couleur illisible signalée, portée seulement ce modèle, logo', async () => {
    await monter()
    fireEvent.change(screen.getByLabelText('Couleur du texte'), {
      target: { value: '#ffffff' },
    })
    expect(await screen.findByText(/illisible/)).toBeTruthy()
    fireEvent.click(screen.getByLabelText('Seulement ce modèle'))
    fireEvent.click(screen.getByLabelText('Au centre'))
    await waitFor(() => {
      const c = dernierCandidat()
      expect(c.seulement_ce_modele).toBe(true)
      expect(c.logo.place).toBe('centre')
      expect(c.theme.couleur_texte).toBe('#ffffff')
    })
  })

  it('décocher « Seulement ce modèle » reprend les réglages communs', async () => {
    await monter()
    fireEvent.click(screen.getByLabelText('Seulement ce modèle'))
    fireEvent.change(screen.getByLabelText('Couleur du texte'), {
      target: { value: '#ffffff' },
    })
    fireEvent.click(screen.getByLabelText('Seulement ce modèle'))
    expect(
      (screen.getByLabelText('Couleur du texte') as HTMLInputElement).value,
    ).not.toBe('#ffffff')
  })

  it('page resserrée par paliers comme le PDF, sinon mise en page normale', () => {
    expect(choisirCompactage((n) => 1200 - n * 60, 1123, 3)).toBe(2)
    expect(choisirCompactage(() => 1100, 1123, 3)).toBe(0)
    expect(choisirCompactage(() => 2000, 1123, 3)).toBeNull()
  })

  it('renommer une case de signature ne touche que celle-ci et garde son rôle', () => {
    const r = renommerCaseSignature(
      [{ libelle: 'Technicien' }, { libelle: 'Client' }], 1, 'Le directeur')
    expect(r).toEqual([
      { libelle: 'Technicien', cle: 'nous' },
      { libelle: 'Le directeur', cle: 'autre' },
    ])
  })

  it('valider seulement après changement ; essai Word', async () => {
    await monter()
    const valider = screen.getByRole('button', { name: 'Valider' })
    expect((valider as HTMLButtonElement).disabled).toBe(true)
    fireEvent.click(screen.getByRole('button', { name: 'Essai Word' }))
    await waitFor(() =>
      expect(appels('modeles-essai')[0]?.[1]).toMatchObject({ format: 'word' }),
    )
    fireEvent.click(screen.getByLabelText('Seulement ce modèle'))
    await waitFor(() =>
      expect(
        (screen.getByRole('button', { name: 'Valider' }) as HTMLButtonElement)
          .disabled,
      ).toBe(false),
    )
    fireEvent.click(screen.getByRole('button', { name: 'Valider' }))
    await waitFor(() => expect(appels('modeles-valider')).toHaveLength(1))
    expect(await screen.findByText(/Modèle validé/)).toBeTruthy()
  })

  it('brouillon proposé à la reprise', async () => {
    brouillonSimule = candidatComplet(
      BLOCS.map((b) => (b.id === 'titre' ? { ...b, titre: 'Devis repris' } : b)),
    )
    await monter()
    expect(await screen.findByText('Brouillon retrouvé')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Reprendre le brouillon' }))
    await waitFor(() =>
      expect(
        dernierCandidat().blocs.find((b: any) => b.id === 'titre').titre,
      ).toBe('Devis repris'),
    )
    expect(screen.getByText(/non validé/)).toBeTruthy()
  })

  it('import Oui/Non avec Non par défaut ; rétablir idem ; utilisé non supprimable', async () => {
    await monter()
    expect(
      (screen.getByRole('button', { name: 'Supprimer' }) as HTMLButtonElement)
        .disabled,
    ).toBe(true)
    expect(
      (
        screen.getByRole('button', {
          name: 'Utiliser ce modèle',
        }) as HTMLButtonElement
      ).disabled,
    ).toBe(true)
    fireEvent.click(screen.getByRole('button', { name: 'Importer…' }))
    expect(await screen.findByText(/Importer le thème/)).toBeTruthy()
    expect(document.activeElement?.textContent).toBe('Non')
    fireEvent.click(screen.getByRole('button', { name: 'Non' }))
    expect(app.DocumentsImporterModeles).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Rétablir l’original' }))
    expect(await screen.findByText('Supprimer ?')).toBeTruthy()
    expect(document.activeElement?.textContent).toBe('Non')
    fireEvent.click(screen.getByRole('button', { name: 'Non' }))
    expect(appels('modeles-retablir')).toHaveLength(0)
  })

  it('dupliquer puis renommer ; quitter garde le brouillon', async () => {
    const surFermer = await monter()
    fireEvent.click(screen.getByRole('button', { name: 'Dupliquer' }))
    await waitFor(() => expect(appels('modeles-dupliquer')).toHaveLength(1))
    expect(await screen.findByLabelText('Nom du modèle')).toBeTruthy()
    fireEvent.keyDown(screen.getByLabelText('Nom du modèle'), { key: 'Escape' })
    // Changement puis retour : question garder / abandonner.
    fireEvent.click(screen.getByLabelText('Seulement ce modèle'))
    fireEvent.click(screen.getByRole('button', { name: '← Retour' }))
    expect(await screen.findByText('Changements non validés')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Garder le brouillon' }))
    await waitFor(() => expect(surFermer).toHaveBeenCalled())
    expect(appels('modeles-brouillon-ecrire').length).toBeGreaterThan(0)
  })

  it('ajouter, dupliquer et retirer un bloc ; signatures expliquées', async () => {
    await monter()
    fireEvent.click(screen.getByRole('button', { name: 'Ajouter' }))
    await waitFor(() =>
      expect(
        dernierCandidat().blocs.some((b: any) => b.titre === 'Nouveau bloc'),
      ).toBe(true),
    )
    fireEvent.click(screen.getByRole('button', { name: 'Dupliquer le bloc' }))
    await waitFor(() =>
      expect(
        dernierCandidat().blocs.filter((b: any) => b.titre === 'Nouveau bloc'),
      ).toHaveLength(2),
    )
    fireEvent.click(screen.getByRole('button', { name: 'Retirer le bloc' }))
    await waitFor(() =>
      expect(
        dernierCandidat().blocs.filter((b: any) => b.titre === 'Nouveau bloc'),
      ).toHaveLength(1),
    )
    fireEvent.click(screen.getByRole('button', { name: 'Signatures' }))
    expect(
      await screen.findByText(/case de l’entreprise/),
    ).toBeTruthy()
  })
})
