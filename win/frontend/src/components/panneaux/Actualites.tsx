// Page Actualités (lot 17, devenue page pleine au lot 17-bis) : une
// seule colonne centrée (760 px au plus) qui défile sur toute la
// hauteur, onglets et sous-filtres collés en haut, logo du site (32 px)
// dans la marge gauche de chaque article, bouton « N nouvelles » sans
// saut de liste, pages et affichage du lot 18-2 G, Résumer / « ... » > Pas intéressé + Annuler 5 s.
// Présentationnel : l'état vient de Chat.tsx ; le composant reste monté
// (caché) quand on quitte la page, donc onglet, sous-filtre et position
// de défilement sont retrouvés au retour. Les actions ponctuelles
// (ouvrir, masquer, image d'un article visible) passent par les bindings.
import { useEffect, useMemo, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { app } from '../../wails'
import {
  ONGLETS,
  SOUS_FILTRES,
  CATEGORIES_BLOGS,
  LIBELLES_SUJET,
  categorieBlog,
  filtrerArticles,
  filtrerBlogs,
  heureMiseAJour,
  ilYA,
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

function Carte({ article, source, maintenant, resumeBloque, visible, miniature, surOuvrir, surResumer, surPasInteresse }: CarteProps) {
  const [image, setImage] = useState(article.image ?? '')
  const [imageCassee, setImageCassee] = useState(false)
  const ref = useRef<HTMLElement | null>(null)
  const demande = useRef(false)

  const [imagePrecedente, setImagePrecedente] = useState(article.image)
  if (imagePrecedente !== article.image) {
    setImagePrecedente(article.image)
    if (article.image) setImage(article.image)
  }

  // Article visible sans image : Go télécharge (candidates du flux,
  // sinon og:image une seule fois) et rend une adresse locale à jeton.
  // Page cachée (chat affiché) : aucune demande — l'observateur, lui,
  // verrait quand même la géométrie de la page masquée.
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
      { rootMargin: '200px' },
    )
    observateur.observe(element)
    return () => observateur.disconnect()
  }, [article.id, image, visible])

  const afficheImage = image && !imageCassee
  const ouvrir = () => surOuvrir(article)
  if (miniature) {
    return (
      <article ref={ref} className="liste-miniature">
        <div className="liste-miniature-image">
          {afficheImage ? (
            <img src={image} alt="" loading="lazy" onClick={ouvrir}
              onError={() => setImageCassee(true)} />
          ) : (
            <LogoSource source={source} taille={48} />
          )}
        </div>
        <span className="liste-miniature-titre">
          <button type="button" className={`actu-titre${article.ouvert ? ' actu-ouvert' : ''}`}
            onClick={ouvrir}
            aria-label={`${article.titre} — ${article.source}, ${ilYA(article.date, maintenant)}`}>
            {article.titre}
          </button>
          <small> {article.source} · {ilYA(article.date, maintenant)}</small>
        </span>
        <span className="liste-miniature-actions">
          <button type="button" disabled={resumeBloque}
            aria-label={`Résumer « ${article.titre} »`}
            onClick={() => surResumer(article)}>
            Résumer
          </button>
          <MenuPoints article={article} surPasInteresse={surPasInteresse} />
        </span>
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
        {afficheImage && (
          <img
            src={image}
            alt=""
            loading="lazy"
            className="actu-image"
            onClick={ouvrir}
            onError={() => setImageCassee(true)}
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
}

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
  const [vue, setVue] = useState<'liste' | 'lecture' | 'liens' | 'blogs'>('liste')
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

  const articles = useMemo(() => {
    const visibles = etat.articles
      .filter((a) => !masques.has(a.id))
      .map((a) => (ouverts.has(a.id) ? { ...a, ouvert: true } : a))
    if (onglet === 'blogs') return filtrerBlogs(visibles, etat.sources, sousFiltre)
    const filtres = filtrerArticles(visibles, onglet, sousFiltre)
    return onglet === 'tout' ? ordonnerTout(filtres) : filtres
  }, [etat.articles, etat.sources, masques, ouverts, onglet, sousFiltre])

  // Sous-filtres des blogs : seulement les catégories qui en ont un allumé.
  const sousFiltres = useMemo(() => {
    if (onglet !== 'blogs') return SOUS_FILTRES[onglet] ?? []
    const presentes = new Set(etat.sources.filter((s) => s.blog && s.actif).map(categorieBlog))
    return CATEGORIES_BLOGS.filter((c) => presentes.has(c))
      .map((id) => ({ id, nom: LIBELLES_SUJET[id] ?? id }))
  }, [onglet, etat.sources])

  // Lot 18-2 G : pages (10/50/100/200) et affichage gardés par volet ;
  // onglet ou sous-filtre : retour à la page 1.
  const etatListe = useListe('actualites', articles, {
    miniatures: true,
    cleFiltre: `${onglet}|${sousFiltre ?? ''}`,
  })

  function choisirOnglet(id: string) {
    setOnglet(id)
    setSousFiltre(null)
    if (zone.current) zone.current.scrollTop = 0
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

  const rendus = etatListe.affiches
  const indexLu = articleLu ? articles.findIndex((a) => a.id === articleLu.id) : -1
  return (
    <div className="actu-page" ref={page}>
      <Fond />
      {vue === 'blogs' && (
        <ChoisirBlogs sources={etat.sources} surRetour={() => { setSousFiltre(null); setVue('liste') }} />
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
                  aria-selected={onglet === o.id}
                  aria-controls="actu-fil"
                  className={`actu-onglet${onglet === o.id ? ' actif' : ''}`}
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
            {sousFiltres.length > 0 && (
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
                {etat.enCours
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
            ) : etatListe.affichage === 'miniatures' ? (
              <ul className="liste-miniatures">
                {rendus.map((article) => (
                  <li key={article.id} style={{ display: 'contents' }}>
                    <Carte
                      article={article}
                      source={sourcesParId.get(article.sourceId)}
                      maintenant={maintenant}
                      resumeBloque={resumeBloque}
                      visible={visible && vue === 'liste'}
                      miniature
                      surOuvrir={ouvrir}
                      surResumer={surResumer}
                      surPasInteresse={pasInteresse}
                    />
                  </li>
                ))}
              </ul>
            ) : (
              rendus.map((article) => (
                <Carte
                  key={article.id}
                  article={article}
                  source={sourcesParId.get(article.sourceId)}
                  maintenant={maintenant}
                  resumeBloque={resumeBloque}
                  visible={visible && vue === 'liste'}
                  surOuvrir={ouvrir}
                  surResumer={surResumer}
                  surPasInteresse={pasInteresse}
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
