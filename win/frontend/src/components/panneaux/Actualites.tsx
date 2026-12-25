// Panneau Actualités (lot 17) : onglets par sujet, sous-filtres en
// pastilles, grande carte à la une puis cartes à vignette arrondie,
// logo du site (16 px) à côté du nom de la source, bouton « N nouvelles »
// sans saut de liste, Résumer / Pas intéressé + Annuler 5 s.
// Présentationnel : l'état vient de Chat.tsx ; les actions ponctuelles
// (ouvrir, masquer, image d'une carte visible) passent par les bindings.
import { useEffect, useMemo, useRef, useState } from 'react'
import { app } from '../../wails'
import {
  ONGLETS,
  SOUS_FILTRES,
  filtrerArticles,
  heureMiseAJour,
  ilYA,
  ordonnerTout,
} from '../../actualites'
import type { ArticleActu, EtatActu, SourceActu } from '../../actualites'
import './actualites.css'

const FENETRE = 40 // articles rendus par tranche (défilement fluide à 800)

// Icônes des sujets (fond coloré si pas d'image) : traits simples.
const ICONES_SUJET: Record<string, string[]> = {
  tech: ['M8 8h8v8H8z', 'M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M19 5l-2 2M7 17l-2 2'],
  sciences: ['M10 3h4M11 3v6l-5 9a2 2 0 0 0 2 3h8a2 2 0 0 0 2-3l-5-9V3', 'M8 15h8'],
  sport: ['M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Z', 'M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18'],
  'ci-afrique': ['M12 21s-7-5.5-7-11a7 7 0 0 1 14 0c0 5.5-7 11-7 11Z', 'M12 12a2 2 0 1 0 0-4 2 2 0 0 0 0 4Z'],
  'monde-eco': ['M3 17l6-6 4 4 8-8', 'M15 7h6v6'],
  copieurs: ['M6 9V3h12v6', 'M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2', 'M6 14h12v7H6z'],
}

function IconeSujet({ sujet }: { sujet: string }) {
  const chemins = ICONES_SUJET[sujet] ?? ICONES_SUJET.tech ?? []
  return (
    <svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {chemins.map((d, i) => (
        <path key={i} d={d} />
      ))}
    </svg>
  )
}

// LogoSource : logo du site (16 px, coins arrondis) ou pastille ronde
// colorée avec la première lettre du site.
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

interface CarteProps {
  article: ArticleActu
  source?: SourceActu
  une: boolean
  maintenant: number
  resumeBloque: boolean
  surOuvrir: (article: ArticleActu) => void
  surResumer: (article: ArticleActu) => void
  surPasInteresse: (article: ArticleActu) => void
}

function Carte({ article, source, une, maintenant, resumeBloque, surOuvrir, surResumer, surPasInteresse }: CarteProps) {
  const [image, setImage] = useState(article.image ?? '')
  const [imageCassee, setImageCassee] = useState(false)
  const ref = useRef<HTMLElement | null>(null)
  const demande = useRef(false)

  const [imagePrecedente, setImagePrecedente] = useState(article.image)
  if (imagePrecedente !== article.image) {
    setImagePrecedente(article.image)
    if (article.image) setImage(article.image)
  }

  // Carte visible sans image : Go télécharge (candidates du flux, sinon
  // og:image une seule fois) et rend une adresse locale à jeton.
  useEffect(() => {
    if (image || demande.current) return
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
  }, [article.id, image])

  const afficheImage = image && !imageCassee
  return (
    <article ref={ref} className={`actu-carte${une ? ' actu-une' : ''}`}>
      <button
        type="button"
        className="actu-carte-principal"
        onClick={() => surOuvrir(article)}
        aria-label={`${article.titre} — ${article.source}, ${ilYA(article.date, maintenant)}`}
      >
        <span className={`actu-vignette sujet-${article.sujet}`}>
          {afficheImage ? (
            <img src={image} alt="" loading="lazy" onError={() => setImageCassee(true)} />
          ) : (
            <IconeSujet sujet={article.sujet} />
          )}
        </span>
        <span className={`actu-titre${article.ouvert ? ' actu-ouvert' : ''}`}>{article.titre}</span>
        {une && article.description && <span className="actu-description">{article.description}</span>}
        <span className="actu-meta">
          <LogoSource source={source} taille={16} />
          <span className="actu-source">{article.source}</span>
          {article.en && <span className="actu-en" title="Article en anglais">EN</span>}
          <span className="actu-date">{ilYA(article.date, maintenant)}</span>
        </span>
        {article.aussiSur && article.aussiSur.length > 0 && (
          <span className="actu-aussi">aussi sur : {article.aussiSur.join(', ')}</span>
        )}
      </button>
      <span className="actu-actions">
        <button
          type="button"
          disabled={resumeBloque}
          title={resumeBloque ? 'Indisponible pour le moment' : undefined}
          onClick={() => surResumer(article)}
        >
          Résumer
        </button>
        <button type="button" onClick={() => surPasInteresse(article)}>
          Pas intéressé
        </button>
      </span>
    </article>
  )
}

interface ActualitesProps {
  etat: EtatActu
  nouvelles: number // articles arrivés pendant la lecture
  resumeBloque: boolean
  surAfficherNouvelles: () => void
  surResumer: (article: ArticleActu) => void
  surActualiser: () => void
  surOuvrirParametres: () => void
}

export default function Actualites({
  etat,
  nouvelles,
  resumeBloque,
  surAfficherNouvelles,
  surResumer,
  surActualiser,
  surOuvrirParametres,
}: ActualitesProps) {
  const [onglet, setOnglet] = useState('tout')
  const [sousFiltre, setSousFiltre] = useState<string | null>(null)
  const [fenetre, setFenetre] = useState(FENETRE)
  const [masques, setMasques] = useState<Set<string>>(new Set())
  const [annulable, setAnnulable] = useState<ArticleActu | null>(null)
  const [ouverts, setOuverts] = useState<Set<string>>(new Set())
  const [maintenant, setMaintenant] = useState(() => Date.now())
  const minuteurAnnuler = useRef<number | null>(null)
  const sentinelle = useRef<HTMLDivElement | null>(null)
  // Correction 10 : présence de la sentinelle dans les dépendances de
  // l'observateur (sinon retour sur « Tout » = bloqué à 40 articles).
  const [sentinellePresente, setSentinellePresente] = useState(false)
  const zone = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    const id = window.setInterval(() => setMaintenant(Date.now()), 60000)
    return () => window.clearInterval(id)
  }, [])
  useEffect(() => () => {
    if (minuteurAnnuler.current) window.clearTimeout(minuteurAnnuler.current)
  }, [])

  const sourcesParId = useMemo(() => {
    const map = new Map<string, SourceActu>()
    for (const s of etat.sources) map.set(s.id, s)
    return map
  }, [etat.sources])

  const articles = useMemo(() => {
    const visibles = etat.articles
      .filter((a) => !masques.has(a.id))
      .map((a) => (ouverts.has(a.id) ? { ...a, ouvert: true } : a))
    const filtres = filtrerArticles(visibles, onglet, sousFiltre)
    return onglet === 'tout' ? ordonnerTout(filtres) : filtres
  }, [etat.articles, masques, ouverts, onglet, sousFiltre])

  // Chargement au défilement : fenêtre croissante, jamais tout le DOM.
  useEffect(() => {
    const element = sentinelle.current
    if (!element || typeof IntersectionObserver === 'undefined') return
    const observateur = new IntersectionObserver(
      (entrees) => {
        if (entrees.some((e) => e.isIntersecting)) {
          setFenetre((f) => f + FENETRE)
        }
      },
      { root: zone.current, rootMargin: '400px' },
    )
    observateur.observe(element)
    return () => observateur.disconnect()
  }, [articles.length, sentinellePresente])

  function choisirOnglet(id: string) {
    setOnglet(id)
    setSousFiltre(null)
    setFenetre(FENETRE)
    if (zone.current) zone.current.scrollTop = 0
  }

  function ouvrir(article: ArticleActu) {
    setOuverts((avant) => new Set(avant).add(article.id))
    void app.ActualitesOuvrir(article.id).catch(() => undefined)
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

  if (!etat.actif) {
    return (
      <div className="contenu-panneau actu-panneau">
        <p className="panneau-vide">Les actualités sont désactivées.</p>
        <button type="button" className="bouton-panneau" onClick={surOuvrirParametres}>
          Ouvrir Paramètres &gt; Actualités
        </button>
      </div>
    )
  }

  const rendus = articles.slice(0, fenetre)
  return (
    <div className="actu-panneau">
      <div className="actu-barre">
        <span className="actu-maj" role="status">
          {etat.enCours ? 'Mise à jour…' : heureMiseAJour(etat.dernierReleve)}
        </span>
        <button type="button" className="actu-actualiser" onClick={surActualiser} disabled={etat.enCours}>
          Actualiser
        </button>
      </div>
      <div className="actu-onglets" role="tablist" aria-label="Sujets des actualités">
        {ONGLETS.map((o) => (
          <button
            key={o.id}
            type="button"
            role="tab"
            aria-selected={onglet === o.id}
            className={`actu-onglet${onglet === o.id ? ' actif' : ''}`}
            onClick={() => choisirOnglet(o.id)}
          >
            {o.nom}
          </button>
        ))}
      </div>
      {(SOUS_FILTRES[onglet] ?? []).length > 0 && (
        <div className="actu-sous-filtres" role="group" aria-label="Sous-sujets">
          {(SOUS_FILTRES[onglet] ?? []).map((s) => (
            <button
              key={s.id}
              type="button"
              aria-pressed={sousFiltre === s.id}
              className={`actu-pastille${sousFiltre === s.id ? ' actif' : ''}`}
              onClick={() => {
                setSousFiltre(sousFiltre === s.id ? null : s.id)
                setFenetre(FENETRE)
              }}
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
      <div className="actu-zone" ref={zone}>
        {articles.length === 0 ? (
          <p className="panneau-vide">
            {etat.enCours
              ? 'Relevé des sources en cours…'
              : 'Aucun article pour le moment. Les nouvelles arrivent toutes seules, ou clique sur Actualiser.'}
          </p>
        ) : (
          <div className="actu-grille">
            {rendus.map((article, i) => (
              <Carte
                key={article.id}
                article={article}
                source={sourcesParId.get(article.sourceId)}
                une={i === 0}
                maintenant={maintenant}
                resumeBloque={resumeBloque}
                surOuvrir={ouvrir}
                surResumer={surResumer}
                surPasInteresse={pasInteresse}
              />
            ))}
          </div>
        )}
        {fenetre < articles.length && (
          <div
            ref={(element) => {
              sentinelle.current = element
              setSentinellePresente(element !== null)
            }}
            className="actu-sentinelle"
            aria-hidden="true"
          />
        )}
      </div>
      {annulable && (
        <div className="actu-annuler" role="status">
          <span>Article retiré.</span>
          <button type="button" onClick={annuler}>
            Annuler
          </button>
        </div>
      )}
    </div>
  )
}
