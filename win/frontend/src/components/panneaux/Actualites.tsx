// Page Actualités (lot 17, devenue page pleine au lot 17-bis ; cartes, une
// et recherche au lot 19-39) : une colonne centrée qui défile sur toute la
// hauteur, onglets et sous-filtres collés en haut, logo du site (32 px)
// dans la marge gauche de chaque article, bouton « N nouvelles » sans
// saut de liste, pages et affichage du lot 18-2 G, Résumer / « ... » > Pas intéressé + Annuler 5 s.
// Présentationnel : l'état vient de Chat.tsx ; le composant reste monté
// (caché) quand on quitte la page, donc onglet, sous-filtre et position
// de défilement sont retrouvés au retour. Les actions ponctuelles
// (ouvrir, masquer, image d'un article visible) passent par les bindings.
import RechercheWeb from './RechercheWeb'
import { memo, useDeferredValue, useEffect, useMemo, useRef, useState } from 'react'
import type { KeyboardEvent, RefObject } from 'react'
import { app } from '../../wails'
import {
  ONGLETS,
  SOUS_FILTRES,
  CATEGORIES_BLOGS,
  LIBELLES_SUJET,
  categorieBlog,
  chercherArticles,
  choisirUne,
  filtrerArticles,
  filtrerBlogs,
  heureMiseAJour,
  ilYA,
  indexerArticles,
  ordonnerTout,
} from '../../actualites'
import type { ArticleActu, ArticleLecture, EtatActu, SourceActu } from '../../actualites'
import { LectureArticle, LiensDuJour } from './LectureActualites'
import { ChoisirBlogs } from './BlogsActualites'
import { BarrePages, ChoixAffichage, useListe } from '../Listes'
import { formaterDateListe } from '../../listes'
import { Fond } from './monpc-dessins'
import { useEffetsMonPC, useEntree } from './monpc-effets'
import './actualites.css'

// LogoSource : logo du site (coins arrondis) ou pastille ronde colorée
// avec la première lettre du site. 32 px dans le fil, 20 px dans
// Paramètres > Actualités.
export function LogoSource({ source, taille = 16 }: { source?: SourceActu; taille?: number }) {
  const [casse, setCasse] = useState(false)
  const [logoPrecedent, setLogoPrecedent] = useState(source?.logo)
  if (logoPrecedent !== source?.logo) {
    setLogoPrecedent(source?.logo)
    setCasse(false)
  }
  if (source?.logo && !casse) {
    return (
      <img
        src={source.logo}
        alt=""
        width={taille}
        height={taille}
        className="actu-logo"
        style={{ width: taille, height: taille }}
        onError={() => setCasse(true)}
      />
    )
  }
  const lettre = (source?.nom ?? '?').trim().charAt(0).toUpperCase() || '?'
  return (
    <span
      className={`actu-logo-pastille sujet-${source?.sujet ?? 'tech'}`}
      style={{ width: taille, height: taille, fontSize: Math.round(taille * 0.62) }}
      aria-hidden="true"
    >
      {lettre}
    </span>
  )
}

// MenuPoints : bouton « ... » de l'article et son menu (« Pas
// intéressé »). Clavier : flèches dans le menu, Échap referme et rend
// le focus au bouton ; clic dehors referme.
function MenuPoints({
  article,
  surPasInteresse,
}: {
  article: ArticleActu
  surPasInteresse: (article: ArticleActu) => void
}) {
  const [ouvert, setOuvert] = useState(false)
  const bouton = useRef<HTMLButtonElement | null>(null)
  const menu = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    if (!ouvert) return
    menu.current?.querySelector<HTMLElement>('[role="menuitem"]')?.focus()
    const auClic = (e: MouseEvent) => {
      if (!menu.current?.contains(e.target as Node) && e.target !== bouton.current) {
        setOuvert(false)
      }
    }
    document.addEventListener('mousedown', auClic)
    return () => document.removeEventListener('mousedown', auClic)
  }, [ouvert])

  function auClavier(evenement: KeyboardEvent<HTMLDivElement>) {
    const items = Array.from(
      menu.current?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? [],
    )
    const index = items.indexOf(document.activeElement as HTMLElement)
    if (evenement.key === 'Escape') {
      evenement.preventDefault()
      setOuvert(false)
      bouton.current?.focus()
    } else if (evenement.key === 'ArrowDown' || evenement.key === 'ArrowUp') {
      evenement.preventDefault()
      const pas = evenement.key === 'ArrowDown' ? 1 : -1
      items[(index + pas + items.length) % items.length]?.focus()
    } else if (evenement.key === 'Home') {
      evenement.preventDefault()
      items[0]?.focus()
    } else if (evenement.key === 'End') {
      evenement.preventDefault()
      items[items.length - 1]?.focus()
    } else if (evenement.key === 'Tab') {
      setOuvert(false)
    }
  }

  return (
    <span className="actu-menu-points">
      <button
        ref={bouton}
        type="button"
        className="actu-points"
        aria-haspopup="menu"
        aria-expanded={ouvert}
        aria-label={`Plus d'actions pour « ${article.titre} »`}
        onClick={() => setOuvert((v) => !v)}
      >
        …
      </button>
      {ouvert && (
        <div ref={menu} className="actu-menu" role="menu" onKeyDown={auClavier}>
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              setOuvert(false)
              surPasInteresse(article)
            }}
          >
            Pas intéressé
          </button>
        </div>
      )}
    </span>
  )
}

interface CarteProps {
  article: ArticleActu
  source?: SourceActu
  maintenant: number
  resumeBloque: boolean
  visible: boolean
  miniature?: boolean
  surOuvrir: (article: ArticleActu) => void
  surResumer: (article: ArticleActu) => void
  surPasInteresse: (article: ArticleActu) => void
}

// Photo d'un article : demandée seulement quand il approche de l'écran (Go
// la télécharge, flux puis og:image une seule fois, et rend une adresse
// locale à jeton). Page cachée : aucune demande — l'observateur, lui,
// verrait quand même la géométrie de la page masquée.
function useImageArticle(article: ArticleActu, visible: boolean, ref: RefObject<HTMLElement | null>) {
  const [image, setImage] = useState(article.image ?? '')
  const [cherchee, setCherchee] = useState(Boolean(article.image)) // réponse connue, photo ou non
  const demande = useRef(false)
  const [imagePrecedente, setImagePrecedente] = useState(article.image)
  if (imagePrecedente !== article.image) {
    setImagePrecedente(article.image)
    if (article.image) setImage(article.image)
  }
  useEffect(() => {
    if (!visible || image || demande.current) return
    const element = ref.current
    if (!element) return
    const charger = () => {
      if (demande.current) return
      demande.current = true
      app
        .ActualitesImage(article.id)
        .then((r) => {
          if (r.valeur) setImage(r.valeur)
        })
        .catch(() => undefined)
        .finally(() => setCherchee(true))
    }
    if (typeof IntersectionObserver === 'undefined') {
      charger()
      return
    }
    const observateur = new IntersectionObserver(
      (entrees) => {
        if (entrees.some((e) => e.isIntersecting)) {
          observateur.disconnect()
          charger()
        }
      },
      { rootMargin: '400px' },
    )
    observateur.observe(element)
    return () => observateur.disconnect()
  }, [article.id, image, visible, ref])
  return { image, attendue: !image && !cherchee, oublier: () => { setImage(''); setCherchee(true) } }
}

// À la une : les photos des cinq articles sont prêtes, on ne fait que
// changer laquelle se voit. Elle ne tourne jamais toute seule.
function PhotoUne({ article, visible, active, surOuvrir }: {
  article: ArticleActu; visible: boolean; active: boolean; surOuvrir: () => void
}) {
  const ref = useRef<HTMLDivElement | null>(null)
  const { image, oublier } = useImageArticle(article, visible, ref)
  return (
    <div ref={ref} className={`actu-une-photo${active ? ' active' : ''}`} onClick={surOuvrir}>
      {image && <img src={image} alt="" decoding="async" onError={oublier} />}
    </div>
  )
}

function Une({ articles, sources, maintenant, visible, resumeBloque, surOuvrir, surResumer, surPasInteresse }: {
  articles: ArticleActu[]
  sources: Map<string, SourceActu>
  maintenant: number
  visible: boolean
  resumeBloque: boolean
  surOuvrir: (article: ArticleActu) => void
  surResumer: (article: ArticleActu) => void
  surPasInteresse: (article: ArticleActu) => void
}) {
  const [rang, setRang] = useState(0)
  const n = Math.min(rang, articles.length - 1)
  const article = articles[n]
  if (!article) return null
  const aller = (pas: number) => setRang((n + pas + articles.length) % articles.length)
  return (
    <section className="actu-une" aria-label="À la une">
      {articles.map((a, i) => (
        <PhotoUne key={a.id} article={a} visible={visible} active={i === n} surOuvrir={() => surOuvrir(a)} />
      ))}
      <div className="actu-une-texte">
        <p className="actu-une-source">
          <LogoSource source={sources.get(article.sourceId)} taille={20} />
          {article.source}, {ilYA(article.date, maintenant)}
        </p>
        <h2 aria-live="polite">
          <button type="button" className="actu-une-titre" onClick={() => surOuvrir(article)}>
            {article.titre}
          </button>
        </h2>
        <div className="actu-une-bas">
          <span className="actu-actions">
            <button type="button" disabled={resumeBloque} aria-label={`Résumer « ${article.titre} »`}
              onClick={() => surResumer(article)}>
              Résumer
            </button>
          </span>
          <MenuPoints article={article} surPasInteresse={surPasInteresse} />
          <span className="actu-une-rang">{n + 1} sur {articles.length}</span>
          <button type="button" className="actu-une-fleche" aria-label="Article précédent" onClick={() => aller(-1)}>
            <Fleche sens="gauche" />
          </button>
          <button type="button" className="actu-une-fleche" aria-label="Article suivant" onClick={() => aller(1)}>
            <Fleche sens="droite" />
          </button>
        </div>
      </div>
    </section>
  )
}

function Fleche({ sens }: { sens: 'gauche' | 'droite' }) {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={sens === 'gauche' ? 'M15 5l-7 7 7 7' : 'M9 5l7 7-7 7'} />
    </svg>
  )
}

// memo : taper une recherche ou ouvrir un menu ne redessine pas les autres.
const Carte = memo(function Carte({ article, source, maintenant, resumeBloque, visible, miniature, surOuvrir, surResumer, surPasInteresse }: CarteProps) {
  const ref = useRef<HTMLElement | null>(null)
  const { image, attendue, oublier } = useImageArticle(article, visible, ref)
  const ouvrir = () => surOuvrir(article)
  if (miniature) {
    return (
      <article ref={ref} className={`actu-carte${image || attendue ? '' : ' sans-photo'}`}>
        {(image || attendue) && (
          <div className="actu-carte-photo" onClick={ouvrir}>
            {image && <img src={image} alt="" loading="lazy" decoding="async" className="actu-image" onError={oublier} />}
          </div>
        )}
        <div className="actu-carte-corps">
          <p className="actu-meta">
            <LogoSource source={source} taille={18} />
            <span className="actu-source">{article.source}</span>
            <time dateTime={article.date}>{ilYA(article.date, maintenant)}</time>
            {article.en && <span className="actu-en" title="Article en anglais">EN</span>}
          </p>
          <h2 className="actu-titre-ligne">
            <button type="button" className={`actu-titre${article.ouvert ? ' actu-ouvert' : ''}`}
              onClick={ouvrir}
              aria-label={`${article.titre} — ${article.source}, ${ilYA(article.date, maintenant)}`}>
              {article.titre}
            </button>
          </h2>
          {article.description && (
            <p className="actu-description" onClick={ouvrir}>{article.description}</p>
          )}
          {article.aussiSur && article.aussiSur.length > 0 && (
            <p className="actu-aussi">aussi sur : {article.aussiSur.join(', ')}</p>
          )}
          <span className="actu-actions">
            <button type="button" disabled={resumeBloque}
              aria-label={`Résumer « ${article.titre} »`}
              title={resumeBloque ? 'Indisponible pour le moment' : undefined}
              onClick={() => surResumer(article)}>
              Résumer
            </button>
            <MenuPoints article={article} surPasInteresse={surPasInteresse} />
          </span>
        </div>
      </article>
    )
  }
  return (
    <article ref={ref} className="actu-article monpc-lueur doc-anime">
      <span className="actu-logo-colonne">
        <LogoSource source={source} taille={32} />
      </span>
      <div className="actu-article-corps">
        <div className="actu-article-tete">
          <h2 className="actu-titre-ligne">
            <button
              type="button"
              className={`actu-titre${article.ouvert ? ' actu-ouvert' : ''}`}
              onClick={ouvrir}
              aria-label={`${article.titre} — ${article.source}, ${ilYA(article.date, maintenant)}`}
            >
              {article.titre}
            </button>
          </h2>
          <time className="actu-date" dateTime={article.date}>
            {ilYA(article.date, maintenant)}
          </time>
          <MenuPoints article={article} surPasInteresse={surPasInteresse} />
        </div>
        <p className="actu-meta">
          <span className="actu-source">{article.source}</span>
          {article.en && <span className="actu-en" title="Article en anglais">EN</span>}
          {article.aussiSur && article.aussiSur.length > 0 && (
            <span className="actu-aussi">aussi sur : {article.aussiSur.join(', ')}</span>
          )}
        </p>
        {article.description && (
          // Clic souris seulement : au clavier et au lecteur d'écran,
          // l'action est le titre (même ouverture), pas de doublon.
          <p className="actu-description" onClick={ouvrir}>
            {article.description}
          </p>
        )}
        {image && (
          <img
            src={image}
            alt=""
            loading="lazy"
            decoding="async"
            className="actu-image"
            onClick={ouvrir}
            onError={oublier}
          />
        )}
        <span className="actu-actions">
          <button
            type="button"
            disabled={resumeBloque}
            aria-label={`Résumer « ${article.titre} »`}
            title={resumeBloque ? 'Indisponible pour le moment' : undefined}
            onClick={() => surResumer(article)}
          >
            Résumer
          </button>
        </span>
      </div>
    </article>
  )
})

function IconeReglages() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="12" cy="12" r="3.2" />
      <path d="M12 2.8v3M12 18.2v3M2.8 12h3M18.2 12h3M5.5 5.5l2.1 2.1M16.4 16.4l2.1 2.1M18.5 5.5l-2.1 2.1M7.6 16.4l-2.1 2.1" />
    </svg>
  )
}

interface ActualitesProps {
  etat: EtatActu
  nouvelles: number // articles arrivés pendant la lecture
  resumeBloque: boolean
  // false quand le chat est affiché : la page reste montée (onglet,
  // sous-filtre, position conservés) mais ne demande aucune image.
  visible?: boolean
  surAfficherNouvelles: () => void
  surResumer: (article: ArticleActu) => void
  surActualiser: () => void
  surOuvrirParametres: () => void
  ouvrirLiensSignal?: number
}

export default function Actualites({
  etat,
  nouvelles,
  resumeBloque,
  visible = true,
  surAfficherNouvelles,
  surResumer,
  surActualiser,
  surOuvrirParametres,
  ouvrirLiensSignal = 0,
}: ActualitesProps) {
  const [onglet, setOnglet] = useState('tout')
  const [sousFiltre, setSousFiltre] = useState<string | null>(null)
  const [masques, setMasques] = useState<Set<string>>(new Set())
  const [annulable, setAnnulable] = useState<ArticleActu | null>(null)
  const [ouverts, setOuverts] = useState<Set<string>>(new Set())
  const [maintenant, setMaintenant] = useState(() => Date.now())
  const minuteurAnnuler = useRef<number | null>(null)
  const zone = useRef<HTMLDivElement | null>(null)
  const page = useRef<HTMLDivElement | null>(null)
  useEffetsMonPC(page, visible, etat.enCours)
  const titrePage = useRef<HTMLHeadingElement | null>(null)
  const boutonAnnuler = useRef<HTMLButtonElement | null>(null)
  const [vue, setVue] = useState<'liste' | 'lecture' | 'liens' | 'blogs' | 'web'>('liste')
  const [articleLu, setArticleLu] = useState<ArticleActu | null>(null)
  const [lecture, setLecture] = useState<ArticleLecture | null>(null)
  const [lectureEnCours, setLectureEnCours] = useState(false)
  const demandeLecture = useRef(0)
  useEntree(page, `${vue}|${onglet}|${sousFiltre ?? ''}|${articleLu?.id ?? ''}`, visible)

  useEffect(() => {
    const id = window.setInterval(() => setMaintenant(Date.now()), 60000)
    return () => window.clearInterval(id)
  }, [])
  useEffect(() => () => {
    if (minuteurAnnuler.current) window.clearTimeout(minuteurAnnuler.current)
  }, [])

  // Arrivée sur la page (navigation) : le focus va au titre, le lecteur
  // d'écran annonce la page. preventScroll : le titre défile avec la
  // page, un focus ordinaire ramènerait le fil en haut au retour.
  useEffect(() => {
    if (visible && vue === 'liste') titrePage.current?.focus({ preventScroll: true })
  }, [visible, vue])
  useEffect(() => {
    if (ouvrirLiensSignal > 0) setVue('liens')
  }, [ouvrirLiensSignal])

  // « Pas intéressé » : l'article disparaît sous le focus — on le pose
  // sur Annuler, le temps des 5 s.
  useEffect(() => {
    if (annulable) boutonAnnuler.current?.focus()
  }, [annulable])

  const sourcesParId = useMemo(() => {
    const map = new Map<string, SourceActu>()
    for (const s of etat.sources) map.set(s.id, s)
    return map
  }, [etat.sources])

  // Recherche dans tout ce qui est déjà reçu, tous sujets et blogs. La frappe
  // passe avant la liste, qui suit dès que l'écran est libre.
  const [recherche, setRecherche] = useState('')
  const demandee = useDeferredValue(recherche.trim())
  const [questionWeb, setQuestionWeb] = useState('')
  const champRecherche = useRef<HTMLInputElement | null>(null)
  const enRecherche = demandee !== ''
  const index = useMemo(() => (enRecherche ? indexerArticles(etat.articles) : []), [enRecherche, etat.articles])
  const articles = useMemo(() => {
    const visibles = (demandee ? chercherArticles(etat.articles, index, demandee) : etat.articles)
      .filter((a) => !masques.has(a.id))
      .map((a) => (ouverts.has(a.id) ? { ...a, ouvert: true } : a))
    if (demandee) return visibles
    if (onglet === 'blogs') return filtrerBlogs(visibles, etat.sources, sousFiltre)
    const filtres = filtrerArticles(visibles, onglet, sousFiltre)
    return onglet === 'tout' ? ordonnerTout(filtres) : filtres
  }, [etat.articles, etat.sources, masques, ouverts, onglet, sousFiltre, demandee, index])

  // Sous-filtres des blogs : seulement les catégories qui en ont un allumé.
  const sousFiltres = useMemo(() => {
    if (onglet !== 'blogs') return SOUS_FILTRES[onglet] ?? []
    const presentes = new Set(etat.sources.filter((s) => s.blog && s.actif).map(categorieBlog))
    return CATEGORIES_BLOGS.filter((c) => presentes.has(c))
      .map((id) => ({ id, nom: LIBELLES_SUJET[id] ?? id }))
  }, [onglet, etat.sources])

  // Lot 18-2 G : pages (10/50/100/200) et affichage gardés par volet ;
  // onglet ou sous-filtre : retour à la page 1.
  // Clé neuve au lot 19-39 : la page s'ouvre en cartes pour tout le monde.
  const etatListe = useListe('actualites-cartes', articles, {
    miniatures: true,
    defaut: 'miniatures',
    cleFiltre: `${onglet}|${sousFiltre ?? ''}|${demandee}`,
  })

  function choisirOnglet(id: string) {
    setOnglet(id)
    setSousFiltre(null)
    setRecherche('')
    if (zone.current) zone.current.scrollTop = 0
  }

  function chercherSurLeWeb() {
    const question = recherche.trim()
    if (!question) return
    setQuestionWeb(question)
    setVue('web')
  }

  // Onglets au clavier : flèches / Début / Fin déplacent et activent.
  function ongletsAuClavier(evenement: KeyboardEvent<HTMLDivElement>) {
    if (!['ArrowRight', 'ArrowLeft', 'Home', 'End'].includes(evenement.key)) return
    const onglets = Array.from(
      evenement.currentTarget.querySelectorAll<HTMLButtonElement>('[role="tab"]'),
    )
    const index = onglets.indexOf(document.activeElement as HTMLButtonElement)
    if (index === -1) return
    evenement.preventDefault()
    const cible =
      evenement.key === 'Home'
        ? 0
        : evenement.key === 'End'
          ? onglets.length - 1
          : (index + (evenement.key === 'ArrowRight' ? 1 : -1) + onglets.length) % onglets.length
    onglets[cible]?.focus()
    onglets[cible]?.click()
  }

  function ouvrir(article: ArticleActu) {
    setOuverts((avant) => new Set(avant).add(article.id))
    setArticleLu(article)
    setLecture(null)
    setVue('lecture')
    setLectureEnCours(true)
    const jeton = ++demandeLecture.current
    app
      .ActualitesLire(article.id)
      .then((rep) => {
        if (demandeLecture.current !== jeton) return
        setLecture(rep ?? null)
      })
      .catch(() => {
        if (demandeLecture.current === jeton) setLecture(null)
      })
      .finally(() => {
        if (demandeLecture.current === jeton) setLectureEnCours(false)
      })
  }

  function pasInteresse(article: ArticleActu) {
    setMasques((avant) => new Set(avant).add(article.id))
    setAnnulable(article)
    void app.ActualitesMasquer(article.id, true).catch(() => undefined)
    if (minuteurAnnuler.current) window.clearTimeout(minuteurAnnuler.current)
    minuteurAnnuler.current = window.setTimeout(() => setAnnulable(null), 5000)
  }

  function annuler() {
    if (!annulable) return
    const id = annulable.id
    setMasques((avant) => {
      const copie = new Set(avant)
      copie.delete(id)
      return copie
    })
    setAnnulable(null)
    if (minuteurAnnuler.current) window.clearTimeout(minuteurAnnuler.current)
    void app.ActualitesMasquer(id, false).catch(() => undefined)
  }

  // Mêmes fonctions d'un rendu à l'autre, sinon memo ne sert à rien.
  const derniers = useRef({ ouvrir, surResumer, pasInteresse })
  useEffect(() => {
    derniers.current = { ouvrir, surResumer, pasInteresse }
  })
  const actions = useMemo(() => ({
    surOuvrir: (a: ArticleActu) => derniers.current.ouvrir(a),
    surResumer: (a: ArticleActu) => derniers.current.surResumer(a),
    surPasInteresse: (a: ArticleActu) => derniers.current.pasInteresse(a),
  }), [])

  const entete = (
    <header className="actu-entete">
      <div className="actu-entete-texte">
        <h1 ref={titrePage} tabIndex={-1} className="actu-titre-page">
          Actualités
        </h1>
        <span className="actu-maj" role="status">
          {etat.enCours ? 'Mise à jour…' : heureMiseAJour(etat.dernierReleve)}
        </span>
      </div>
      <form className="actu-recherche" role="search" onSubmit={(e) => {
        e.preventDefault()
        chercherSurLeWeb()
      }}>
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
          strokeLinecap="round" aria-hidden="true">
          <path d="M10.5 4a6.5 6.5 0 1 1 0 13 6.5 6.5 0 0 1 0-13M15.5 15.5 20 20" />
        </svg>
        <input
          ref={champRecherche}
          type="search"
          value={recherche}
          placeholder="Chercher ici, Entrée pour le web"
          aria-label="Chercher dans les actualités"
          onChange={(e) => {
            setRecherche(e.target.value)
            if (zone.current) zone.current.scrollTop = 0
          }}
          onKeyDown={(e) => {
            if (e.key !== 'Escape' || !recherche) return
            e.preventDefault()
            setRecherche('')
          }}
        />
      </form>
      <span className="actu-entete-actions">
        <button type="button" className="actu-actualiser" onClick={() => setVue('liens')}>
          Liens du jour
          {(etat.reglagesLecture?.liensEnAttente ?? 0) > 0
            ? ` (${etat.reglagesLecture?.liensEnAttente})`
            : ''}
        </button>
        <button type="button" className="actu-actualiser" onClick={surActualiser} disabled={etat.enCours}>
          Actualiser
        </button>
        <button
          type="button"
          className="actu-reglages"
          aria-label="Réglages des actualités"
          title="Paramètres > Actualités"
          onClick={surOuvrirParametres}
        >
          <IconeReglages />
        </button>
      </span>
    </header>
  )

  if (!etat.actif && vue === 'liste') {
    return (
      <div className="actu-zone" ref={zone}>
        <div className="actu-colonne">
          {entete}
          <p className="panneau-vide">Les actualités sont désactivées.</p>
          <button type="button" className="bouton-panneau" onClick={surOuvrirParametres}>
            Ouvrir Paramètres &gt; Actualités
          </button>
        </div>
      </div>
    )
  }

  const enCartes = etatListe.affichage === 'miniatures'
  const une = enCartes && !demandee && etatListe.page === 1 ? choisirUne(etatListe.affiches) : []
  const rendus = une.length > 0 ? etatListe.affiches.filter((a) => !une.includes(a)) : etatListe.affiches
  const indexLu = articleLu ? articles.findIndex((a) => a.id === articleLu.id) : -1
  return (
    <div className="actu-page" ref={page}>
      <Fond />
      {vue === 'blogs' && (
        <ChoisirBlogs sources={etat.sources} surRetour={() => { setSousFiltre(null); setVue('liste') }} />
      )}
      {vue === 'web' && (
        <RechercheWeb depart={questionWeb} visible={visible} surFermer={() => setVue('liste')} />
      )}
      {vue === 'liens' && <LiensDuJour surRetour={() => setVue('liste')} />}
      {vue === 'lecture' && articleLu && (
        <LectureArticle
          key={articleLu.id}
          article={articleLu}
          lecture={lecture}
          chargement={lectureEnCours}
          visible={visible}
          resumeBloque={resumeBloque}
          precedent={indexLu > 0 ? articles[indexLu - 1] ?? null : null}
          suivant={indexLu >= 0 && indexLu < articles.length - 1 ? articles[indexLu + 1] ?? null : null}
          surRetour={() => setVue('liste')}
          surResumer={surResumer}
          surOuvrirArticle={ouvrir}
          demandeCorpus={etat.reglagesLecture?.demandeCorpus}
          surRepondreCorpus={(accepte) => {
            void app.ActualitesRepondreCorpus(accepte).catch(() => undefined)
          }}
        />
      )}
      <div
        className={`actu-liste-enveloppe${vue === 'liste' ? '' : ' cachee'}`}
        aria-hidden={vue !== 'liste' || undefined}
        inert={vue !== 'liste'}
      >
      {/* Le conteneur qui défile fait toute la largeur : la molette
          marche aussi dans les marges, la colonne est centrée dedans. */}
      <div className="actu-zone" ref={zone}>
        <div className="actu-colonne">
          {entete}
          <div className="actu-collant">
            <div
              className="actu-onglets"
              role="tablist"
              aria-label="Sujets des actualités"
              onKeyDown={ongletsAuClavier}
            >
              {ONGLETS.map((o) => (
                <button
                  key={o.id}
                  type="button"
                  role="tab"
                  aria-selected={!demandee && onglet === o.id}
                  aria-controls="actu-fil"
                  className={`actu-onglet${!demandee && onglet === o.id ? ' actif' : ''}`}
                  onClick={() => choisirOnglet(o.id)}
                >
                  {o.nom}
                </button>
              ))}
            </div>
            <div className="documents-filtres" style={{ margin: '6px 0 0' }}>
              <ChoixAffichage
                affichage={etatListe.affichage}
                miniatures
                nomMiniatures="Cartes"
                surChoix={etatListe.setAffichage}
                etat={etatListe}
                libelle="Affichage des actualités"
              />
              {onglet === 'blogs' && (
                <button type="button" className="actu-actualiser" onClick={() => setVue('blogs')}>
                  Choisir mes blogs
                </button>
              )}
            </div>
            {demandee && (
              <p className="actu-trouves" role="status">
                {articles.length === 0 ? 'Aucun article' : `${articles.length} article${articles.length > 1 ? 's' : ''}`} pour « {demandee} »
                <button type="button" onClick={() => {
                  setRecherche('')
                  champRecherche.current?.focus()
                }}>
                  Effacer
                </button>
                <button type="button" onClick={chercherSurLeWeb}>Chercher sur le web</button>
              </p>
            )}
            {!demandee && sousFiltres.length > 0 && (
              <div className="actu-sous-filtres" role="group" aria-label="Sous-sujets">
                {sousFiltres.map((s) => (
                  <button
                    key={s.id}
                    type="button"
                    aria-pressed={sousFiltre === s.id}
                    className={`actu-pastille${sousFiltre === s.id ? ' actif' : ''}`}
                    onClick={() => setSousFiltre(sousFiltre === s.id ? null : s.id)}
                  >
                    {s.nom}
                  </button>
                ))}
              </div>
            )}
            {nouvelles > 0 && (
              <button
                type="button"
                className="actu-nouvelles"
                onClick={() => {
                  surAfficherNouvelles()
                  if (zone.current) zone.current.scrollTop = 0
                }}
              >
                {nouvelles} nouvelle{nouvelles > 1 ? 's' : ''}
              </button>
            )}
          </div>
          <div
            className="actu-fil"
            id="actu-fil"
            role="tabpanel"
            aria-label={ONGLETS.find((o) => o.id === onglet)?.nom ?? 'Actualités'}
          >
            {articles.length === 0 ? (
              <p className="panneau-vide">
                {demandee
                  ? 'Essaie un autre mot, ou un mot plus court.'
                  : etat.enCours
                  ? 'Relevé des sources en cours…'
                  : onglet === 'blogs'
                    ? 'Aucun billet pour le moment. Allume des sites avec « Choisir mes blogs ».'
                    : 'Aucun article pour le moment. Les nouvelles arrivent toutes seules, ou clique sur Actualiser.'}
              </p>
            ) : etatListe.affichage === 'detail' ? (
              <div className="liste-detail-zone">
                <table className="liste-detail">
                  <thead>
                    <tr>
                      <th>Titre</th>
                      <th>Source</th>
                      <th>Date</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rendus.map((article) => (
                      <tr key={article.id}>
                        <td>
                          <button
                            type="button"
                            className={`actu-titre${article.ouvert ? ' actu-ouvert' : ''}`}
                            onClick={() => ouvrir(article)}
                            aria-label={`${article.titre} — ${article.source}, ${ilYA(article.date, maintenant)}`}
                          >
                            {article.titre}
                          </button>
                        </td>
                        <td>{article.source}</td>
                        <td>{formaterDateListe(article.date)}</td>
                        <td className="liste-detail-actions">
                          <button
                            type="button"
                            disabled={resumeBloque}
                            aria-label={`Résumer « ${article.titre} »`}
                            onClick={() => surResumer(article)}
                          >
                            Résumer
                          </button>{' '}
                          <MenuPoints article={article} surPasInteresse={pasInteresse} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : enCartes ? (
              <>
                <Une
                  key={`${onglet}|${sousFiltre ?? ''}`}
                  articles={une}
                  sources={sourcesParId}
                  maintenant={maintenant}
                  visible={visible && vue === 'liste'}
                  resumeBloque={resumeBloque}
                  {...actions}
                />
                <div className="actu-cartes">
                  {rendus.map((article) => (
                    <Carte
                      key={article.id}
                      article={article}
                      source={sourcesParId.get(article.sourceId)}
                      maintenant={maintenant}
                      resumeBloque={resumeBloque}
                      visible={visible && vue === 'liste'}
                      miniature
                      {...actions}
                    />
                  ))}
                </div>
              </>
            ) : (
              rendus.map((article) => (
                <Carte
                  key={article.id}
                  article={article}
                  source={sourcesParId.get(article.sourceId)}
                  maintenant={maintenant}
                  resumeBloque={resumeBloque}
                  visible={visible && vue === 'liste'}
                  {...actions}
                />
              ))
            )}
          </div>
          <BarrePages etat={etatListe} libelle="Pages des actualités" />
        </div>
      </div>
      </div>
      {annulable && vue === 'liste' && (
        <div className="actu-annuler" role="status">
          <span>Article retiré.</span>
          <button ref={boutonAnnuler} type="button" onClick={annuler}>
            Annuler
          </button>
        </div>
      )}
    </div>
  )
}
