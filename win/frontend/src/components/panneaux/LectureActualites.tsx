// Page de lecture d'un article et « Liens du jour » (lot lecture
// Actualités). Blocs texte seulement : aucun HTML du site, aucune
// adresse distante d'image — Go sert les images en local à jeton.
import { Fragment, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { app, souscrire } from '../../wails'
import type { ArticleActu, ArticleLecture, BlocLecture, JourLiens, SegmentLecture } from '../../actualites'
import { formaterDateListe } from '../../listes'

// Lien dans le texte : un vrai mot de la phrase (il passe à la ligne comme
// les autres), ouvert dans le navigateur, jamais dans l'appli.
function LienTexte({ adresse, children }: { adresse: string; children: ReactNode }) {
  const ouvrir = () => void app.OuvrirLien(adresse).catch(() => undefined)
  return (
    <span
      role="link"
      tabIndex={0}
      className="actu-lecture-lien"
      title={adresse}
      onClick={ouvrir}
      onKeyDown={(e) => {
        if (e.key === 'Enter') ouvrir()
      }}
    >
      {children}
    </span>
  )
}

function Segments({ segments }: { segments?: SegmentLecture[] }) {
  if (!segments) return null
  return (
    <>
      {segments.map((s, i) => {
        let contenu: ReactNode = s.texte
        if (s.code) contenu = <code>{contenu}</code>
        if (s.italique) contenu = <em>{contenu}</em>
        if (s.fort) contenu = <strong>{contenu}</strong>
        return s.lien
          ? <LienTexte key={i} adresse={s.lien}>{contenu}</LienTexte>
          : <Fragment key={i}>{contenu}</Fragment>
      })}
    </>
  )
}

function ImageBloc({ articleId, bloc, visible }: { articleId: string; bloc: BlocLecture; visible: boolean }) {
  const [adresse, setAdresse] = useState('')
  const [cassee, setCassee] = useState(false)
  const ref = useRef<HTMLSpanElement | null>(null)
  const demande = useRef(false)
  useEffect(() => {
    if (!visible || adresse || demande.current || !bloc.imageId) return
    const charger = () => {
      if (demande.current) return
      demande.current = true
      app
        .ActualitesImageLecture(articleId, bloc.imageId ?? '')
        .then((r) => {
          if (r?.valeur) setAdresse(r.valeur)
        })
        .catch(() => undefined)
    }
    if (typeof IntersectionObserver === 'undefined' || !ref.current) {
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
      { rootMargin: '600px' },
    )
    observateur.observe(ref.current)
    return () => observateur.disconnect()
  }, [articleId, bloc.imageId, adresse, visible])
  if (!adresse || cassee) return <span ref={ref} aria-hidden="true" />
  return (
    <span ref={ref} className="actu-lecture-image">
      <img src={adresse} alt={bloc.alt ?? ''} decoding="async" onError={() => setCassee(true)} />
    </span>
  )
}

function Bloc({ articleId, bloc, visible }: { articleId: string; bloc: BlocLecture; visible: boolean }) {
  switch (bloc.type) {
    case 'titre': {
      const niveau = Math.min(4, Math.max(2, bloc.niveau ?? 2))
      const Balise = (`h${niveau}`) as 'h2' | 'h3' | 'h4'
      return <Balise className="actu-lecture-titre-bloc">{bloc.texte}</Balise>
    }
    case 'liste':
    {
      const Liste = bloc.numerotee ? 'ol' : 'ul'
      return (
        <Liste className="actu-lecture-liste">
          {(bloc.elements ?? []).map((e, i) => (
            <li key={i}>
              <Segments segments={e} />
            </li>
          ))}
        </Liste>
      )
    }
    case 'citation':
      return (
        <blockquote className="actu-lecture-citation">
          <Segments segments={bloc.segments} />
          {!bloc.segments && bloc.texte}
        </blockquote>
      )
    case 'code':
      return <pre className="actu-lecture-code">{bloc.texte}</pre>
    case 'tableau':
      return (
        <div className="actu-lecture-tableau-zone">
          <table className="actu-lecture-tableau">
            <tbody>
              {(bloc.lignes ?? []).map((ligne, i) => (
                <tr key={i}>
                  {ligne.map((cellule, j) => (
                    <td key={j}>{cellule}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )
    case 'image':
      return <ImageBloc articleId={articleId} bloc={bloc} visible={visible} />
    default:
      return (
        <p className="actu-lecture-paragraphe">
          <Segments segments={bloc.segments} />
          {!bloc.segments && bloc.texte}
        </p>
      )
  }
}

const CLE_TAILLE = 'marexgen:actualites:taille-lecture'

function tailleInitiale(): number {
  try {
    const v = Number(localStorage.getItem(CLE_TAILLE))
    if (v >= 13 && v <= 22) return v
  } catch {
    /* stockage indisponible */
  }
  return 15
}

export interface LectureProps {
  article: ArticleActu
  lecture: ArticleLecture | null
  chargement: boolean
  visible: boolean
  resumeBloque: boolean
  precedent: ArticleActu | null
  suivant: ArticleActu | null
  surRetour: () => void
  surResumer: (article: ArticleActu) => void
  surOuvrirArticle: (article: ArticleActu) => void
  demandeCorpus?: boolean
  surRepondreCorpus: (accepte: boolean) => void
}

export function LectureArticle({
  article, lecture, chargement, visible, resumeBloque, precedent, suivant,
  surRetour, surResumer, surOuvrirArticle, demandeCorpus, surRepondreCorpus,
}: LectureProps) {
  const [taille, setTaille] = useState(tailleInitiale)
  const [francais, setFrancais] = useState(false)
  const [traductionEnCours, setTraductionEnCours] = useState(false)
  const [traductionLocale, setTraductionLocale] = useState<BlocLecture[] | null>(null)
  const [jusquaLocal, setJusquaLocal] = useState<number | null>(null)
  const [message, setMessage] = useState('')
  const [avancement, setAvancement] = useState('')
  const titre = useRef<HTMLHeadingElement | null>(null)
  const zone = useRef<HTMLDivElement | null>(null)
  const demande = useRef(0)

  useEffect(() => {
    setFrancais(false)
    setTraductionLocale(null)
    setMessage('')
    if (zone.current) zone.current.scrollTop = 0
    titre.current?.focus({ preventScroll: true })
  }, [article.id])

  useEffect(() => {
    try {
      return souscrire('actualites:traduction', (d: { id?: string; fait?: number; total?: number }) => {
        if (d?.id === article.id && d.total) {
          setAvancement(`Traduction ${d.fait ?? 0}/${d.total}…`)
        }
      })
    } catch {
      return undefined
    }
  }, [article.id])

  useEffect(() => {
    try {
      localStorage.setItem(CLE_TAILLE, String(taille))
    } catch {
      /* stockage indisponible */
    }
  }, [taille])

  const traduction = traductionLocale ?? lecture?.traduction
  // Traduction arrêtée avant la fin : la suite reste à demander.
  const incomplete = !!traduction && (jusquaLocal ?? lecture?.traductionJusqua ?? 0) > 0
  const blocs = francais && traduction ? traduction : lecture?.blocs ?? []
  const anglais = article.en || (lecture?.langue && lecture.langue !== 'fr')

  async function traduire() {
    if (traduction && !(incomplete && francais)) {
      setFrancais((v) => !v)
      return
    }
    const jeton = ++demande.current
    const id = article.id
    setTraductionEnCours(true)
    setMessage('')
    try {
      const rep = await app.ActualitesTraduire(id)
      if (demande.current !== jeton) return // autre article ouvert entre-temps
      if (rep?.traduction?.length) {
        setTraductionLocale(rep.traduction)
        setJusquaLocal(rep.traductionJusqua ?? 0)
        setFrancais(true)
        if (rep.traductionJusqua) setMessage('Traduction arrêtée avant la fin. La suite est encore en anglais.')
      } else {
        setMessage('Traduction impossible pour le moment. L’original reste là.')
      }
    } catch {
      if (demande.current === jeton) {
        setMessage('Traduction impossible pour le moment. L’original reste là.')
      }
    } finally {
      if (demande.current === jeton) setTraductionEnCours(false)
    }
  }

  return (
    <div
      className="actu-zone"
      ref={zone}
      onKeyDown={(e) => {
        if (e.key === 'Escape') {
          e.preventDefault()
          surRetour()
        }
      }}
    >
      <div className="actu-lecture-colonne">
        <div className="actu-lecture-barre">
          <button type="button" className="actu-lecture-bouton" onClick={surRetour}>
            ← Retour
          </button>
          <button
            type="button"
            className="actu-lecture-bouton"
            disabled={resumeBloque}
            onClick={() => surResumer(article)}
          >
            Résumer
          </button>
          {anglais && (
            <button
              type="button"
              className="actu-lecture-bouton"
              disabled={traductionEnCours || (resumeBloque && (!traduction || (incomplete && francais)))}
              onClick={() => void traduire()}
            >
              {traductionEnCours
                ? avancement || 'Traduction…'
                : !francais ? (traduction ? 'Français' : 'Traduire')
                  : incomplete ? 'Traduire la suite' : 'Original'}
            </button>
          )}
          {anglais && incomplete && francais && !traductionEnCours && (
            <button type="button" className="actu-lecture-bouton" onClick={() => setFrancais(false)}>
              Original
            </button>
          )}
          {traductionEnCours && (
            <button
              type="button"
              className="actu-lecture-bouton"
              onClick={() => {
                setAvancement('Arrêt après ce passage…')
                void app.ActualitesTraductionArreter(article.id).catch(() => undefined)
              }}
            >
              Arrêter
            </button>
          )}
          <span className="actu-lecture-taille" role="group" aria-label="Taille du texte">
            <button type="button" aria-label="Texte plus petit" onClick={() => setTaille((t) => Math.max(13, t - 1))}>
              −
            </button>
            <button type="button" aria-label="Texte plus grand" onClick={() => setTaille((t) => Math.min(22, t + 1))}>
              +
            </button>
          </span>
          <button
            type="button"
            className="actu-lecture-bouton"
            onClick={() => void app.ActualitesOuvrirNavigateur(article.id).catch(() => undefined)}
          >
            Ouvrir dans le navigateur
          </button>
        </div>

        <h1 ref={titre} tabIndex={-1} className="actu-lecture-titre">
          {lecture?.titre ?? article.titre}
        </h1>
        <p className="actu-lecture-meta">
          {article.source}
          {lecture?.auteur ? ` · ${lecture.auteur}` : ''}
          {article.date ? ` · ${formaterDateListe(article.date)}` : ''}
          {lecture?.tempsMinutes ? ` · ${lecture.tempsMinutes} min de lecture` : ''}
        </p>
        {demandeCorpus && (
          <div className="actu-lecture-avis" role="status">
            <p>Garder les articles lus dans ton dossier de corpus, dans un sous-dossier « actualites » ?</p>
            <button type="button" onClick={() => surRepondreCorpus(true)}>Oui, les garder</button>{' '}
            <button type="button" onClick={() => surRepondreCorpus(false)}>Non</button>
          </div>
        )}
        {message && <p className="actu-lecture-avis" role="status">{message}</p>}
        {chargement && <p className="panneau-vide" role="status">Lecture de l’article…</p>}
        {!chargement && lecture?.image && (
          <img className="actu-lecture-image-principale" src={lecture.image} alt="" decoding="async" />
        )}
        {!chargement && lecture && lecture.statut === 'non-disponible' && (
          <div className="actu-lecture-indisponible">
            {article.description && <p>{article.description}</p>}
            <p>{lecture.message ?? 'Ce site ne permet pas la lecture ici.'}</p>
            <button
              type="button"
              className="bouton-panneau"
              onClick={() => void app.ActualitesOuvrirNavigateur(article.id).catch(() => undefined)}
            >
              Ouvrir dans le navigateur
            </button>
          </div>
        )}
        {!chargement && lecture && lecture.statut !== 'non-disponible' && (
          <div className="actu-lecture-texte" style={{ fontSize: taille }}>
            {lecture.message && <p className="actu-lecture-avis" role="status">{lecture.message}</p>}
            {blocs.map((bloc, i) => (
              <Bloc key={i} articleId={article.id} bloc={bloc} visible={visible} />
            ))}
            <p className="actu-lecture-actions-bas">
              <button
                type="button"
                className="actu-lecture-bouton"
                onClick={() => {
                  void app.ActualitesRetirerCorpus(article.id)
                    .then((r) => setMessage(
                      r?.erreur ? 'Retrait impossible pour le moment.'
                        : r?.valeur ? 'Retiré du corpus, dans la corbeille de Windows.'
                          : 'Cet article n’est pas dans le corpus.'))
                    .catch(() => setMessage('Retrait impossible pour le moment.'))
                }}
              >
                Retirer du corpus
              </button>
            </p>
          </div>
        )}
        <nav className="actu-lecture-nav" aria-label="Articles précédent et suivant">
          {precedent ? (
            <button type="button" onClick={() => surOuvrirArticle(precedent)}>
              ← Précédent : {precedent.titre}
            </button>
          ) : <span />}
          {suivant && (
            <button type="button" onClick={() => surOuvrirArticle(suivant)}>
              Suivant : {suivant.titre} →
            </button>
          )}
        </nav>
      </div>
    </div>
  )
}

export function LiensDuJour({ surRetour }: { surRetour: () => void }) {
  const [jours, setJours] = useState<JourLiens[]>([])
  const [jourChoisi, setJourChoisi] = useState('')
  const [message, setMessage] = useState('')
  const [aMarquer, setAMarquer] = useState<string | null>(null)
  const [dernierMarque, setDernierMarque] = useState<string | null>(null)

  useEffect(() => {
    app.ActualitesLiensJours()
      .then((liste) => {
        setJours(liste ?? [])
        if (liste?.length) setJourChoisi((avant) => avant || liste[0]?.jour || '')
      })
      .catch(() => setMessage('Liste illisible pour le moment.'))
  }, [])

  const jour = jours.find((j) => j.jour === jourChoisi)
  const enAttente = jours.reduce(
    (total, j) => total + j.entrees.filter((e) => !e.envoye).length, 0,
  )

  async function copier(cible: string, format: string) {
    try {
      const rep = await app.ActualitesLiensCopie(cible, format)
      const texte = rep?.valeur ?? ''
      if (!texte) {
        setMessage('Rien à copier.')
        return
      }
      await navigator.clipboard.writeText(texte)
      setMessage('Copié.')
      setAMarquer(cible)
    } catch {
      setMessage('Copie impossible ici.')
    }
  }

  async function marquer(cible: string, envoye: boolean) {
    try {
      const liste = await app.ActualitesLiensMarquer(cible, envoye)
      setJours(liste ?? [])
      setAMarquer(null)
      setDernierMarque(envoye ? cible : null)
      setMessage(envoye ? 'Marqué comme envoyé.' : 'Remis à envoyer.')
    } catch {
      setMessage('Impossible pour le moment.')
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
          <button type="button" className="actu-lecture-bouton" onClick={surRetour}>
            ← Retour
          </button>
          <h1 className="actu-titre-page">Liens du jour</h1>
        </div>
        <p className="actu-lecture-meta">
          Les articles ouverts, prêts à envoyer à ton agent de collecte. L’appli n’envoie rien.
        </p>
        {message && <p className="actu-lecture-avis" role="status">{message}</p>}
        {aMarquer && (
          <p className="actu-lecture-avis" role="status">
            Marquer comme envoyé ?{' '}
            <button type="button" onClick={() => void marquer(aMarquer, true)}>Oui</button>{' '}
            <button type="button" onClick={() => setAMarquer(null)}>Non</button>
          </p>
        )}
        {dernierMarque && (
          <p className="actu-lecture-avis" role="status">
            <button type="button" onClick={() => void marquer(dernierMarque, false)}>
              Annuler l’envoi marqué
            </button>
          </p>
        )}
        {enAttente > 0 && (
          <p>
            <button type="button" className="bouton-panneau" onClick={() => void copier('tout', 'liens')}>
              Copier tout ce qui reste à envoyer ({enAttente})
            </button>
          </p>
        )}
        {jours.length === 0 ? (
          <p className="panneau-vide">Aucun article ouvert pour le moment.</p>
        ) : (
          <>
            <ul className="actu-liens-jours">
              {jours.map((j) => (
                <li key={j.jour}>
                  <button
                    type="button"
                    aria-pressed={j.jour === jourChoisi}
                    className={j.jour === jourChoisi ? 'actif' : ''}
                    onClick={() => setJourChoisi(j.jour)}
                  >
                    {j.libelle} · {j.nombre} article{j.nombre > 1 ? 's' : ''} ·{' '}
                    {j.envoye ? 'Envoyé' : 'À envoyer'}
                  </button>
                </li>
              ))}
            </ul>
            {jour && (
              <>
                <p className="actu-liens-actions">
                  <button type="button" onClick={() => void copier(jour.jour, 'liens')}>
                    Copier les liens
                  </button>
                  <button type="button" onClick={() => void copier(jour.jour, 'fiche')}>
                    Copier la fiche complète
                  </button>
                  <button
                    type="button"
                    onClick={() => void app.ActualitesLiensDossier().catch(() => undefined)}
                  >
                    Ouvrir le dossier
                  </button>
                </p>
                <ul className="actu-liens-liste">
                  {jour.entrees.map((e) => (
                    <li key={e.url}>
                      <span>
                        {e.titre} <small>· {e.source} · texte {e.texte}{e.envoye ? ' · envoyé' : ''}</small>
                      </span>
                      <button
                        type="button"
                        aria-label={`Retirer « ${e.titre} » de la liste`}
                        onClick={() => {
                          void app.ActualitesLiensRetirer(jour.jour, e.url)
                            .then((liste) => setJours(liste ?? []))
                            .catch(() => undefined)
                        }}
                      >
                        Retirer de la liste
                      </button>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </>
        )}
      </div>
    </div>
  )
}
