// Lot 18-2 G : composant commun des listes longues — choix
// d'affichage (Détail / Liste / Miniatures) dans la barre des filtres,
// pages (10/50/100/200, 50 au départ), icône corbeille au bout de
// Lot 18-1 B §4 : le menu « Afficher : 10, 50, 100, 200 » est en haut
// de chaque liste, à côté de Détail / Liste / Miniatures, toujours
// visible même pour une liste courte ; en bas, « 1 à 50 sur 132 » et
// les flèches seulement, au-delà de 10 lignes.
// chaque ligne et même question « Supprimer ? Oui / Non » partout
// (composant Question de TableurPanneaux, « Non » par défaut).
// Chaque volet garde ses choix (localStorage, par clé de liste).
import { useCallback, useEffect, useRef, useState } from 'react'
import {
  PAR_PAGE_CHOIX,
  ecrireChoixListe,
  lireChoixListe,
  paginer,
  tranchePage,
  type AffichageListe,
  type ChoixListe,
} from '../listes'
import { IconeCorbeille } from './IconeFichier'
import { Question } from './panneaux/TableurPanneaux'
import './listes.css'
import './panneaux/tableur.css'

export interface EtatListe<T> {
  affichage: AffichageListe
  setAffichage: (a: AffichageListe) => void
  parPage: number
  setParPage: (n: number) => void
  page: number
  setPage: (n: number) => void
  pages: number
  debut: number
  fin: number
  total: number
  pagesVisibles: boolean
  affiches: T[]
}

// État d'une liste : choix gardés par volet, retour à la page 1 quand
// la recherche, le filtre ou le tri change (cleFiltre), page bornée
// après une suppression (dernier élément d'une page -> page précédente).
export function useListe<T>(
  cle: string,
  items: T[],
  options: {
    miniatures?: boolean
    defaut?: AffichageListe
    cleFiltre?: string
  } = {},
): EtatListe<T> {
  const miniatures = options.miniatures ?? false
  const [choix, setChoix] = useState<ChoixListe>(() =>
    lireChoixListe(cle, miniatures, options.defaut ?? 'liste'),
  )
  const [page, setPage] = useState(1)
  const filtrePrecedent = useRef(options.cleFiltre ?? '')
  useEffect(() => {
    const filtre = options.cleFiltre ?? ''
    if (filtre !== filtrePrecedent.current) {
      filtrePrecedent.current = filtre
      setPage(1)
    }
  }, [options.cleFiltre])

  const majChoix = useCallback(
    (nouveau: ChoixListe) => {
      setChoix(nouveau)
      ecrireChoixListe(cle, nouveau)
    },
    [cle],
  )
  const setAffichage = useCallback(
    (affichage: AffichageListe) => {
      if (affichage === 'miniatures' && !miniatures) return
      majChoix({ ...choix, affichage })
    },
    [choix, majChoix, miniatures],
  )
  const setParPage = useCallback(
    (parPage: number) => {
      // Lot 18-1 B §4 : changer le nombre affiché ramène à la page 1.
      majChoix({ ...choix, parPage })
      setPage(1)
    },
    [choix, majChoix],
  )

  const affichage: AffichageListe =
    choix.affichage === 'miniatures' && !miniatures
      ? 'liste'
      : choix.affichage
  const p = paginer(items.length, page, choix.parPage)
  // Page bornée après suppression : on resynchronise l'état.
  useEffect(() => {
    if (page !== p.page) setPage(p.page)
  }, [page, p.page])

  return {
    affichage,
    setAffichage,
    parPage: choix.parPage,
    setParPage,
    page: p.page,
    setPage,
    pages: p.pages,
    debut: p.debut,
    fin: p.fin,
    total: p.total,
    pagesVisibles: p.visible,
    affiches: tranchePage(items, p.page, choix.parPage),
  }
}

const LIBELLES: Array<[AffichageListe, string]> = [
  ['detail', 'Détail'],
  ['liste', 'Liste'],
  ['miniatures', 'Miniatures'],
]

// Menu « Afficher : 10, 50, 100, 200 » (lot 18-1 B §4), en haut de
// chaque liste, toujours visible même avec 10 lignes ou moins. Sur le
// parPage de useListe : choix gardé pour chaque volet, retour page 1.
export function MenuAfficher<T>({
  etat,
  libelle = 'Affichage de la liste',
}: {
  etat: EtatListe<T>
  libelle?: string
}) {
  return (
    <label className="liste-afficher">
      Afficher :{' '}
      <select
        aria-label={`Éléments par page — ${libelle.replace(/^Affichage /, '')}`}
        value={etat.parPage}
        onChange={(e) => etat.setParPage(Number(e.target.value))}
      >
        {PAR_PAGE_CHOIX.map((n) => (
          <option key={n} value={n}>
            {n}
          </option>
        ))}
      </select>
    </label>
  )
}

// Choix d'affichage, dans la barre des filtres de chaque liste, avec le
// menu « Afficher » juste à côté. Miniatures seulement là où une image
// existe ou se fait sans ralentir.
export function ChoixAffichage({
  affichage,
  miniatures = false,
  surChoix,
  etat,
  libelle = 'Affichage de la liste',
  nomMiniatures = 'Miniatures',
}: {
  affichage: AffichageListe
  nomMiniatures?: string
  miniatures?: boolean
  surChoix: (a: AffichageListe) => void
  etat: EtatListe<unknown>
  libelle?: string
}) {
  return (
    <>
      <span className="liste-affichage" role="group" aria-label={libelle}>
        {LIBELLES.filter(([cle]) => cle !== 'miniatures' || miniatures).map(
          ([cle, nom]) => (
            <button
              key={cle}
              type="button"
              aria-pressed={affichage === cle}
              className={affichage === cle ? 'actif' : ''}
              onClick={() => surChoix(cle)}
            >
              {cle === 'miniatures' ? nomMiniatures : nom}
            </button>
          ),
        )}
      </span>
      <MenuAfficher etat={etat} libelle={libelle} />
    </>
  )
}

// Barre des pages du bas : « 1 à 50 sur 132 » et les flèches, rien
// quand la liste a 10 éléments ou moins. Le menu du nombre affiché
// est en haut (MenuAfficher), pas répété ici.
export function BarrePages<T>({
  etat,
  libelle = 'Pages de la liste',
}: {
  etat: EtatListe<T>
  libelle?: string
}) {
  const barre = useRef<HTMLDivElement>(null)
  if (!etat.pagesVisibles) return null
  // Nouvelle page : on repart du haut de la liste, pas de son bas. La marge
  // laisse la place aux onglets collés en haut de certains volets.
  const allerPage = (cible: number) => {
    etat.setPage(cible)
    requestAnimationFrame(() => {
      const liste = barre.current?.previousElementSibling as HTMLElement | null
      if (!liste) return
      liste.style.scrollMarginTop = '130px'
      liste.scrollIntoView?.({ block: 'start' })
    })
  }
  const bouton = (nom: string, cible: number, desactive: boolean) => (
    <button
      type="button"
      aria-label={nom}
      title={nom}
      disabled={desactive}
      onClick={() => allerPage(cible)}
    >
      {nom === 'Première page'
        ? '«'
        : nom === 'Page précédente'
          ? '‹'
          : nom === 'Page suivante'
            ? '›'
            : '»'}
    </button>
  )
  return (
    <div ref={barre} className="liste-pages" role="navigation" aria-label={libelle}>
      <span role="status">
        {`${etat.debut} à ${etat.fin} sur ${etat.total}`}
      </span>
      {bouton('Première page', 1, etat.page <= 1)}
      {bouton('Page précédente', etat.page - 1, etat.page <= 1)}
      <span aria-hidden="true">
        Page {etat.page} / {etat.pages}
      </span>
      {bouton('Page suivante', etat.page + 1, etat.page >= etat.pages)}
      {bouton('Dernière page', etat.pages, etat.page >= etat.pages)}
    </div>
  )
}

// Icône corbeille au bout de la ligne, même format partout.
export function BoutonCorbeille({
  nom,
  onClick,
  classe = '',
}: {
  nom: string
  onClick: () => void
  classe?: string
}) {
  return (
    <button
      type="button"
      className={`liste-corbeille ${classe}`.trim()}
      aria-label={`Supprimer ${nom}`}
      title={`Supprimer ${nom}`}
      onClick={onClick}
    >
      <IconeCorbeille taille={18} />
    </button>
  )
}

// Même question partout : « Supprimer ? » Oui / Non, avertissement,
// « Non » est le choix par défaut (danger : focus sur Non, Échap = rien).
export function QuestionSuppression({
  nom,
  avertissement,
  surReponse,
}: {
  nom: string
  avertissement: string
  surReponse: (oui: boolean) => void
}) {
  return (
    <Question
      titre="Supprimer ?"
      texte={`« ${nom} »`}
      sinon={avertissement}
      danger
      surReponse={(r) => surReponse(r === 'oui')}
    />
  )
}
