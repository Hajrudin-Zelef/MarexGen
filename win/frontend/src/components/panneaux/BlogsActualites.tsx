// Actualités > Blogs > Choisir mes blogs : catalogue rangé par catégorie,
// un clic allume ou éteint un site. Un site éteint n'est jamais relevé.
import { useEffect, useMemo, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { app } from '../../wails'
import { CATEGORIES_BLOGS, LIBELLES_SUJET, categorieBlog, etatSource } from '../../actualites'
import type { EtatActu, SourceActu } from '../../actualites'
import { correspondRecherche } from '../../listes'
import { LogoSource } from './Actualites'

export function ChoisirBlogs({ sources: recues, surRetour }: {
  sources: SourceActu[]
  surRetour: () => void
}) {
  // État rendu par Go après un clic, avant le prochain état général.
  const [sources, setSources] = useState(recues)
  const [precedentes, setPrecedentes] = useState(recues)
  if (precedentes !== recues) {
    setPrecedentes(recues)
    setSources(recues)
  }
  const [recherche, setRecherche] = useState('')
  const [allumes, setAllumes] = useState(false)
  const [adresse, setAdresse] = useState('')
  const [occupe, setOccupe] = useState(false)
  const [message, setMessage] = useState('')
  const [maintenant] = useState(() => Date.now())
  const titre = useRef<HTMLHeadingElement | null>(null)
  const fichier = useRef<HTMLInputElement | null>(null)

  useEffect(() => titre.current?.focus({ preventScroll: true }), [])

  const blogs = useMemo(() => sources.filter((s) => s.blog), [sources])
  const groupes = useMemo(() => {
    const visibles = blogs.filter(
      (s) => (!allumes || s.actif) && correspondRecherche(s.nom, recherche),
    )
    return CATEGORIES_BLOGS.map((id) => ({
      id, sites: visibles.filter((s) => categorieBlog(s) === id),
    })).filter((g) => g.sites.length > 0)
  }, [blogs, allumes, recherche])

  const prendre = (etat?: EtatActu | null) => {
    if (etat?.sources) setSources(etat.sources)
  }

  function basculer(source: SourceActu, actif: boolean) {
    setSources((avant) => avant.map((s) => (s.id === source.id ? { ...s, actif } : s)))
    setMessage('')
    app.ActualitesSourceActif(source.id, actif).then(prendre).catch(() => {
      setSources((avant) => avant.map((s) => (s.id === source.id ? { ...s, actif: !actif } : s)))
      setMessage('Changement impossible pour le moment.')
    })
  }

  function ajouter(evenement: FormEvent) {
    evenement.preventDefault()
    if (!adresse.trim() || occupe) return
    setOccupe(true)
    setMessage('')
    app.ActualitesAjouterSource(adresse.trim(), 'blogs')
      .then((r) => {
        prendre(r.etat)
        setMessage(r.erreur ? `Site non ajouté : ${r.erreur}.` : 'Site ajouté et allumé.')
        if (!r.erreur) setAdresse('')
      })
      .catch(() => setMessage('Ajout impossible pour le moment.'))
      .finally(() => setOccupe(false))
  }

  async function importer(choisi: File | undefined) {
    if (!choisi || occupe) return
    setOccupe(true)
    setMessage('')
    try {
      const r = await app.ActualitesImporterBlogs(await choisi.text())
      prendre(r.etat)
      setMessage(r.erreur
        ? `Liste non importée : ${r.erreur}.`
        : `${r.ajoutes} site(s) ajouté(s), éteint(s). ${r.presents} déjà dans la liste.`)
    } catch {
      setMessage('Import impossible pour le moment.')
    } finally {
      setOccupe(false)
      if (fichier.current) fichier.current.value = ''
    }
  }

  return (
    <div
      className="actu-zone"
      onKeyDown={(e) => {
        if (e.key === 'Escape') {
          e.preventDefault()
          surRetour()
        }
      }}
    >
      <div className="actu-colonne">
        <div className="actu-lecture-barre">
          <button type="button" className="actu-lecture-bouton" onClick={surRetour}>← Retour</button>
          <h1 ref={titre} tabIndex={-1} className="actu-titre-page">Choisir mes blogs</h1>
        </div>
        <p className="actu-lecture-meta">
          {blogs.filter((s) => s.actif).length} allumés sur {blogs.length}. Un site éteint n’est pas chargé.
        </p>
        <div className="actu-blogs-outils">
          <input
            type="search"
            aria-label="Trouver un site"
            placeholder="Trouver un site"
            value={recherche}
            onChange={(e) => setRecherche(e.target.value)}
          />
          <button
            type="button"
            className="actu-lecture-bouton"
            aria-pressed={allumes}
            onClick={() => setAllumes((v) => !v)}
          >
            {allumes ? 'Voir tous les sites' : 'Voir mes sites allumés'}
          </button>
        </div>
        {message && <p className="actu-lecture-avis" role="status">{message}</p>}
        {groupes.length === 0 && <p className="panneau-vide">Aucun site trouvé.</p>}
        {groupes.map((g) => (
          <section key={g.id} className="actu-blogs-groupe" aria-label={LIBELLES_SUJET[g.id]}>
            <h2>{LIBELLES_SUJET[g.id]}</h2>
            {g.sites.map((source) => (
              <div key={source.id} className="actu-param-source">
                <label>
                  <input
                    type="checkbox"
                    checked={source.actif}
                    onChange={(e) => basculer(source, e.target.checked)}
                  />
                  <LogoSource source={source} taille={20} />
                  <span className="actu-param-nom">{source.nom}</span>
                  {source.actif && (
                    <span className="actu-param-etat">{etatSource(source, maintenant)}</span>
                  )}
                </label>
                {source.manuel && (
                  <button
                    type="button"
                    className="actu-param-retirer"
                    aria-label={`Retirer ${source.nom}`}
                    onClick={() => {
                      app.ActualitesRetirerSource(source.id)
                        .then((r) => {
                          prendre(r.etat)
                          if (r.erreur) setMessage(r.erreur)
                        })
                        .catch(() => setMessage('Retrait impossible pour le moment.'))
                    }}
                  >
                    Retirer
                  </button>
                )}
              </div>
            ))}
          </section>
        ))}
        <section className="actu-blogs-groupe" aria-label="Ajouter des sites">
          <h2>Ajouter des sites</h2>
          <form className="actu-blogs-outils" onSubmit={ajouter}>
            <input
              type="url"
              aria-label="Adresse du flux du blog"
              placeholder="https://exemple.fr/feed"
              value={adresse}
              onChange={(e) => setAdresse(e.target.value)}
            />
            <button type="submit" className="actu-lecture-bouton" disabled={!adresse.trim() || occupe}>
              Tester et ajouter
            </button>
          </form>
          <p>
            <button
              type="button"
              className="actu-lecture-bouton"
              disabled={occupe}
              onClick={() => fichier.current?.click()}
            >
              Importer une liste (.opml)
            </button>
            <input
              ref={fichier}
              type="file"
              accept=".opml,.xml"
              hidden
              aria-label="Fichier de la liste de sites"
              onChange={(e) => void importer(e.target.files?.[0])}
            />
          </p>
        </section>
      </div>
    </div>
  )
}
