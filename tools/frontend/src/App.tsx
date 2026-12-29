import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { CSSProperties } from 'react'
import {
  aInstaller,
  avecEchecs,
  detailsCarte,
  estPret,
  groupesOutils,
  libelleEtat,
  messageVisible,
  remarqueVisible,
  toutInstaller,
  type LicenceOutil,
  type Progression,
  type Resultat,
  type VueOutil,
} from './outils'
import { pont, type VerdictLicence } from './wails'
import { Fond, Ondes, Robot, RondEtat, eclats, effetsCoupes, useCascade, useEffetsMonPC } from './repris'
import { guideRobot, type GuideRobot } from './robot-guide'
import { libelleEtape, pourcentConnu, progressionGenerale, resumeTout, type ResumeTout } from './progression'
import { lettreRepli, logoPour } from './logos'
import { blocsLicence, estGPL, filtrerLicences } from './licences'

type Page = 'outils' | 'licences' | 'browse'

interface Lot {
  ids: string[]
  finis: number
}

function sansCle<T>(objet: Record<string, T>, cle: string): Record<string, T> {
  if (!(cle in objet)) return objet
  const copie = { ...objet }
  delete copie[cle]
  return copie
}

export default function App() {
  const [page, setPage] = useState<Page>('outils')
  const [vuesGo, setVues] = useState<VueOutil[]>([])
  const [echecs, setEchecs] = useState<Record<string, string>>({})
  const vues = useMemo(() => avecEchecs(vuesGo, echecs), [vuesGo, echecs])
  const [messages, setMessages] = useState<Record<string, string>>({})
  const [progressions, setProgressions] = useState<Record<string, Progression>>({})
  const [enCours, setEnCours] = useState<Record<string, boolean>>({})
  const [finis, setFinis] = useState<Record<string, boolean>>({})
  const [lot, setLot] = useState<Lot | null>(null)
  const [resume, setResume] = useState<ResumeTout | null>(null)
  const [problemesFermes, setProblemesFermes] = useState<ReadonlySet<string>>(new Set())
  const [confirmation, setConfirmation] = useState<string | null>(null)
  const [journalOuvert, setJournalOuvert] = useState(false)
  const [journal, setJournal] = useState<string[]>([])
  const [licences, setLicences] = useState<LicenceOutil[]>([])
  const [liaison, setLiaison] = useState<'' | 'attente' | 'non'>('')
  // Lot 19-3 : licence relue régulièrement — dès qu'elle arrive de
  // MarexGen, Tools la voit sans être relancé.
  const [licence, setLicence] = useState<VerdictLicence | null>(null)
  const [licenceTexte, setLicenceTexte] = useState('')
  const [licenceMessage, setLicenceMessage] = useState('')
  const [numeroCopie, setNumeroCopie] = useState(false)
  useEffect(() => {
    let vivant = true
    const lire = async () => {
      const v = await pont.licenceEtat()
      if (vivant) setLicence(v)
    }
    void lire()
    const minuteur = window.setInterval(() => void lire(), 2000)
    return () => {
      vivant = false
      window.clearInterval(minuteur)
    }
  }, [])
  const licenceBloque = licence !== null && licence.etat !== 'valable'
  const vuesRef = useRef<VueOutil[]>([])
  vuesRef.current = vues
  const racine = useRef<HTMLDivElement | null>(null)
  const minuteurs = useRef<number[]>([])

  const unEnCours = Object.values(enCours).some(Boolean)
  // Fond vivant, lumière, onde, pause fenêtre cachée : les effets de Mon PC.
  useEffetsMonPC(racine, true, unEnCours)
  // Entrée en cascade, rejouée à chaque changement de page.
  useCascade(racine, page)

  useEffect(() => () => minuteurs.current.forEach((m) => window.clearTimeout(m)), [])

  const rafraichir = useCallback(async () => {
    const nouvelles = await pont.outils()
    setVues(nouvelles)
    // Browse relié : son message disparaît et ne revient pas.
    const browse = nouvelles.find((v) => v.id === 'browse')
    if (browse && estPret(browse)) {
      setMessages((m) => {
        if (!('browse' in m)) return m
        const copie = { ...m }
        delete copie.browse
        return copie
      })
    }
  }, [])

  useEffect(() => {
    void rafraichir()
    pont.surProgression((progression) => {
      setProgressions((p) => ({ ...p, [progression.id]: progression }))
    })
    pont.surJournal((ligne) => {
      setJournal((j) => [...j.slice(-499), ligne])
    })
  }, [rafraichir])

  const appliquerResultat = useCallback(
    async (resultat: Resultat) => {
      if (resultat.message) {
        setMessages((m) => ({ ...m, [resultat.id]: resultat.message }))
      }
      await rafraichir()
    },
    [rafraichir],
  )

  const ouvrirGuide = useCallback((resultat: Resultat) => {
    // Browse copié : on ouvre la page guide. La fermer n'est pas une
    // erreur, l'état reste « À relier ».
    if (resultat.id === 'browse' && resultat.etat === 'a-relier') {
      setPage('browse')
    }
  }, [])

  const installer = useCallback(
    async (id: string) => {
      setEnCours((c) => ({ ...c, [id]: true }))
      setResume(null)
      setEchecs((e) => sansCle(e, id))
      setMessages((m) => sansCle(m, id))
      setProgressions((p) => ({ ...p, [id]: { id, pourcent: -1, etape: 'verification' } }))
      setProblemesFermes((f) => {
        if (!f.has(id)) return f
        const copie = new Set(f)
        copie.delete(id)
        return copie
      })
      try {
        const resultat = await pont.installer(id)
        if (resultat.etat === 'probleme') {
          // La raison s'affiche une fois, comme problème, pas aussi en message.
          setEchecs((e) => ({ ...e, [id]: resultat.message || "L'installation n'a pas marché. Réessaie." }))
          await rafraichir()
        } else {
          await appliquerResultat(resultat)
        }
        if (resultat.ok && (resultat.etat === 'pret' || resultat.etat === 'copie')) {
          // Barre pleine et coche 2 secondes, éclats, sans bloquer la suite.
          setProgressions((p) => ({ ...p, [id]: { id, pourcent: 100, etape: 'pret' } }))
          setFinis((f) => ({ ...f, [id]: true }))
          minuteurs.current.push(
            window.setTimeout(() => eclats(racine.current), 60),
            window.setTimeout(() => {
              setFinis((f) => ({ ...f, [id]: false }))
              setProgressions((p) => {
                const copie = { ...p }
                delete copie[id]
                return copie
              })
            }, 2000),
          )
        } else {
          setProgressions((p) => {
            const copie = { ...p }
            delete copie[id]
            return copie
          })
        }
        return resultat
      } finally {
        setEnCours((c) => ({ ...c, [id]: false }))
      }
    },
    [appliquerResultat, rafraichir],
  )

  const tout = useCallback(async () => {
    // Un par un, dans l'ordre ; un échec n'arrête pas les autres.
    // La page de Browse s'ouvre à la fin, pas au milieu des autres.
    const ids = aInstaller(vuesRef.current).map((v) => v.id)
    if (ids.length === 0) return
    setResume(null)
    setLot({ ids, finis: 0 })
    try {
      const resultats = await toutInstaller(vuesRef.current, installer, () => {
        setLot((l) => (l ? { ...l, finis: Math.min(l.finis + 1, l.ids.length) } : l))
      })
      setResume(resumeTout(resultats))
      resultats.forEach(ouvrirGuide)
    } finally {
      setLot(null)
    }
  }, [installer, ouvrirGuide])

  const relier = useCallback(async () => {
    setLiaison('attente')
    const ok = await pont.relierBrowse()
    await rafraichir()
    setLiaison(ok ? '' : 'non')
    if (ok) setPage('outils')
  }, [rafraichir])

  const supprimer = useCallback(
    async (id: string) => {
      setConfirmation(null)
      const resultat = await pont.supprimer(id)
      await appliquerResultat(resultat)
    },
    [appliquerResultat],
  )

  const ouvrirLicences = useCallback(async () => {
    setLicences(await pont.licences())
    setPage('licences')
  }, [])

  const ouvrirJournal = useCallback(async () => {
    if (!journalOuvert) setJournal(await pont.journal())
    setJournalOuvert(!journalOuvert)
  }, [journalOuvert])

  const allerCarte = useCallback((id: string) => {
    const carte = document.getElementById(`carte-${id}`)
    carte?.scrollIntoView({ behavior: effetsCoupes() ? 'auto' : 'smooth', block: 'center' })
    carte?.focus({ preventScroll: true })
  }, [])

  const restantes = aInstaller(vues).length
  const browseARelier = vues.some((v) => v.id === 'browse' && v.etat === 'a-relier')
  const enCoursId =
    vues.find((v) => enCours[v.id])?.id ?? (lot ? lot.ids[Math.min(lot.finis, lot.ids.length - 1)] : null)
  const guideNormal = guideRobot({
    vues,
    enCoursId: enCoursId ?? null,
    etape: enCoursId ? progressions[enCoursId]?.etape : undefined,
    problemesFermes,
  })
  const guide: GuideRobot =
    licence && licence.etat !== 'valable' && licence.etat !== 'finie'
      ? {
          phrase: "Active d'abord MarexGen, je continue tout seul après.",
          humeur: 'desole',
          role: 'alert',
          problemes: [],
        }
      : licence?.etat === 'finie'
        ? { phrase: licence.message, humeur: 'desole', role: 'alert', problemes: [] }
        : guideNormal
  const noms = Object.fromEntries(vues.map((v) => [v.id, v.nom]))
  const generale = lot
    ? progressionGenerale(lot.ids, noms, lot.finis, progressions[lot.ids[lot.finis] ?? ''] ?? null)
    : null

  const actionRobot = useCallback(
    (g: GuideRobot) => {
      if (!g.action) return
      if (g.action.genre === 'tout-installer') void tout()
      else if (g.action.genre === 'relier-browse') setPage('browse')
      else if (g.action.id) void installer(g.action.id).then(ouvrirGuide)
    },
    [tout, installer, ouvrirGuide],
  )

  const titres: Record<Page, string> = {
    outils: 'Outils de MarexGen',
    licences: 'Licences des programmes',
    browse: 'Relier Browse à ton navigateur',
  }

  return (
    <div ref={racine} className="mp-theme outils-racine">
      <Fond />
      <header className="monpc-tetiere">
        <h1>{titres[page]}</h1>
        <div className="monpc-fin">
          {page === 'outils' ? (
            <button
              className="monpc-b monpc-fort"
              onClick={() => void tout()}
              disabled={unEnCours || restantes === 0 || licenceBloque}
            >
              {restantes === 0 && !browseARelier && vues.length > 0
                ? 'Tout est installé'
                : 'Tout installer'}
            </button>
          ) : (
            <button className="monpc-b" onClick={() => setPage('outils')}>
              ← Retour aux outils
            </button>
          )}
        </div>
      </header>

      <div key={page} className="monpc-ecran outils-page">
        {page === 'licences' && <PageLicences licences={licences} />}

        {page === 'browse' && (
          <section className="monpc-pile">
            <div className="monpc-carte carte-texte monpc-lueur">
              <p className="outils-intro">
                Browse est installé. Il reste à ajouter son extension à ton
                navigateur. Tu peux aussi le faire plus tard.
              </p>
              <ol className="etapes">
                <li>
                  Clique sur <strong>Relier mon navigateur</strong>&nbsp;: la page de
                  l'extension s'ouvre.
                </li>
                <li>
                  Dans cette page, clique sur <strong>Ajouter</strong>, puis accepte.
                </li>
                <li>Attends quelques secondes&nbsp;: cette page se ferme toute seule quand c'est relié.</li>
              </ol>
              {liaison === 'attente' && (
                <p className="message" role="status">J'attends ton navigateur…</p>
              )}
              {liaison === 'non' && (
                <p className="message" role="status">
                  Ce n'est pas encore relié. Vérifie que l'extension est ajoutée,
                  puis réessaie.
                </p>
              )}
              <div className="monpc-actions">
                <button
                  className="monpc-b monpc-fort"
                  disabled={liaison === 'attente'}
                  onClick={() => void relier()}
                >
                  {liaison === 'non' ? 'Réessayer' : 'Relier mon navigateur'}
                </button>
                <button
                  className="monpc-lien"
                  onClick={async () => {
                    await pont.confirmerLiaison('browse')
                    await rafraichir()
                    setPage('outils')
                  }}
                >
                  C'est déjà relié
                </button>
              </div>
            </div>
          </section>
        )}

        {page === 'outils' && (
          <>
            <p className="outils-intro monpc-sous-titre">
              Ces petits programmes aident MarexGen au quotidien&nbsp;: écouter ta
              voix, lire tes vidéos, agir dans ton navigateur. Tout est dans ce
              fichier. Internet sert seulement à deux choses&nbsp;: la voix de Hex
              et l'extension de Browse.
            </p>

            {licenceBloque && licence && (
              <section className="monpc-carte carte-texte monpc-lueur licence-tools">
                <p className="outils-intro">
                  {licence.etat === 'finie'
                    ? licence.message
                    : "Active d'abord MarexGen, je continue tout seul après."}
                </p>
                <p className="numero-pc-tools">
                  Numéro de ce PC&nbsp;: <strong>{licence.numero_pc}</strong>{' '}
                  <button
                    className="monpc-b"
                    onClick={() => {
                      void navigator.clipboard?.writeText(licence.numero_pc).then(() => {
                        setNumeroCopie(true)
                        window.setTimeout(() => setNumeroCopie(false), 2000)
                      })
                    }}
                  >
                    {numeroCopie ? 'Copié' : 'Copier'}
                  </button>
                </p>
                <label>
                  Ta licence
                  <textarea
                    className="monpc-champ licence-champ-tools"
                    value={licenceTexte}
                    onChange={(e) => setLicenceTexte(e.target.value)}
                    placeholder="MGX1-…"
                    autoComplete="off"
                  />
                </label>
                {licenceMessage && <p className="message">{licenceMessage}</p>}
                <div className="monpc-actions">
                  <button
                    className="monpc-b monpc-fort"
                    onClick={async () => {
                      const v = await pont.licenceActiver(licenceTexte)
                      setLicence(v)
                      setLicenceMessage(v.etat === 'valable' ? '' : v.message)
                      if (v.etat === 'valable') setLicenceTexte('')
                    }}
                  >
                    Activer
                  </button>
                </div>
              </section>
            )}

            <RobotGuide
              guide={guide}
              onAction={() => actionRobot(guide)}
              onReessayer={(id) => void installer(id).then(ouvrirGuide)}
              onFermer={() =>
                setProblemesFermes((f) => new Set([...f, ...guide.problemes.map((p) => p.id)]))
              }
            />

            {generale && (
              <div className="monpc-carte monpc-bandeau outils-bandeau monpc-lueur" role="status">
                <div className="ligne">
                  <span className="phrase">{generale.phrase}</span>
                  {generale.pourcent !== null && <span>{generale.pourcent} %</span>}
                </div>
                <Barre pourcent={generale.pourcent} libelle="Installation de tous les outils" />
              </div>
            )}

            {resume && !lot && (
              <div className="monpc-carte monpc-bandeau outils-bandeau monpc-lueur" role="status">
                <div className="ligne">
                  <span className="phrase">{resume.texte}</span>
                  {resume.aRevoir && (
                    <span className="monpc-actions">
                      <button className="monpc-b" onClick={() => allerCarte(resume.aRevoir!)}>
                        Voir l'outil à revoir
                      </button>
                    </span>
                  )}
                </div>
              </div>
            )}

            {groupesOutils(vues).map((groupe) => (
              <section key={groupe.titre} aria-label={groupe.titre}>
                <h2 className="monpc-sous-titre groupe-titre">{groupe.titre}</h2>
                <div className="grille monpc-pile">
                  {groupe.vues.map((vue) => (
                    <Carte
                      key={vue.id}
                      vue={vue}
                      message={messageVisible(vue, messages[vue.id])}
                      progression={progressions[vue.id]}
                      enCours={!!enCours[vue.id]}
                      fini={!!finis[vue.id]}
                      confirmation={confirmation === vue.id}
                      licenceBloque={licenceBloque}
                      onInstaller={() => void installer(vue.id).then(ouvrirGuide)}
                      onOuvrirDossier={async () => {
                        const resultat = await pont.ouvrirDossier(vue.id)
                        if (resultat.message) {
                          setMessages((m) => ({ ...m, [vue.id]: resultat.message }))
                        }
                      }}
                      onDemanderSuppression={() => setConfirmation(vue.id)}
                      onAnnulerSuppression={() => setConfirmation(null)}
                      onSupprimer={() => void supprimer(vue.id)}
                      onUtiliserMaCopie={async () => {
                        const resultat = await pont.utiliserMaCopie(vue.id)
                        if (resultat.message) await appliquerResultat(resultat)
                      }}
                      onGuideBrowse={() => setPage('browse')}
                    />
                  ))}
                </div>
              </section>
            ))}

            <footer className="pied monpc-suite">
              <button className="monpc-lien" onClick={() => void ouvrirJournal()}>
                {journalOuvert ? 'Masquer les détails' : 'Détails'}
              </button>
              <button className="monpc-lien" onClick={() => void ouvrirLicences()}>
                Licences des programmes
              </button>
            </footer>
            {journalOuvert && (
              <div className="journal" aria-label="Journal">
                {journal.length > 0 ? journal.join('\n') : 'Rien pour le moment.'}
              </div>
            )}
          </>
        )}
      </div>
      <Ondes />
    </div>
  )
}

function Logo({ id, nom }: { id: string; nom: string }) {
  const logo = logoPour(id)
  return (
    <span className={id === 'ffmpeg' ? 'logo-outil logo-large' : 'logo-outil'} aria-hidden="true">
      {logo ? <img src={logo} alt="" /> : <span className="logo-lettre">{lettreRepli(nom)}</span>}
    </span>
  )
}

function Barre({ pourcent, libelle }: { pourcent: number | null; libelle: string }) {
  if (pourcent === null) {
    // Inconnu : ça ondule, sans chiffre.
    return (
      <div className="barre barre-inconnue" role="progressbar" aria-label={libelle}>
        <i />
      </div>
    )
  }
  return (
    <div
      className="barre"
      role="progressbar"
      aria-valuenow={pourcent}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-label={libelle}
    >
      <i style={{ width: `${pourcent}%` }} />
    </div>
  )
}

function RobotGuide({
  guide,
  onAction,
  onReessayer,
  onFermer,
}: {
  guide: GuideRobot
  onAction: () => void
  onReessayer: (id: string) => void
  onFermer: () => void
}) {
  return (
    <div className="robot-guide monpc-carte monpc-bandeau monpc-lueur">
      <Robot humeur={guide.humeur} />
      <div className="robot-bulle" key={guide.phrase} role={guide.role}>
        <div>
          {guide.phrase.replace(/ :/g, '\u00a0:').split(' ').map((mot, i) => (
            <span key={i} style={{ '--m': i } as CSSProperties}>
              {mot}{' '}
            </span>
          ))}
        </div>
        {guide.problemes.length > 1 && (
          <ul className="robot-problemes">
            {guide.problemes.map((p) => (
              <li key={p.id}>
                <strong>{p.nom}</strong>
                <div className="raison">{p.raison}</div>
                <button className="monpc-b" onClick={() => onReessayer(p.id)}>
                  Réessayer
                </button>
              </li>
            ))}
          </ul>
        )}
        {(guide.action || guide.role === 'alert') && (
          <div className="monpc-actions">
            {guide.action && (
              <button className="monpc-b monpc-fort" onClick={onAction}>
                {guide.action.libelle}
              </button>
            )}
            {guide.role === 'alert' && (
              <button className="monpc-lien" onClick={onFermer}>
                Fermer
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  )
}

function niveauEtat(vue: VueOutil, enCours: boolean): string {
  if (enCours || vue.etat === 'a-relier' || vue.etat === 'installation') return 'orange'
  if (estPret(vue)) return 'vert'
  if (vue.etat === 'probleme') return 'rouge'
  return 'info'
}

interface ProprietesCarte {
  vue: VueOutil
  message: string
  progression?: Progression
  enCours: boolean
  fini: boolean
  confirmation: boolean
  licenceBloque: boolean
  onInstaller: () => void
  onOuvrirDossier: () => void
  onDemanderSuppression: () => void
  onAnnulerSuppression: () => void
  onSupprimer: () => void
  onUtiliserMaCopie: () => void
  onGuideBrowse: () => void
}

function Carte(p: ProprietesCarte) {
  const { vue } = p
  const pret = estPret(vue)
  const niveau = niveauEtat(vue, p.enCours)
  const details = detailsCarte(vue)
  const remarque = remarqueVisible(vue)
  const connu = pourcentConnu(p.progression)
  return (
    <article
      id={`carte-${vue.id}`}
      tabIndex={-1}
      className={`monpc-carte carte-outil monpc-lueur monpc-penche${p.fini ? ' monpc-reussi' : ''}`}
    >
      <div className="ligne-nom">
        <Logo id={vue.id} nom={vue.nom} />
        <h3>{vue.nom}</h3>
        <span className={`monpc-pill monpc-n-${niveau}`}>
          <span className={`monpc-pt monpc-n-${niveau}`} aria-hidden="true" />{' '}
          {p.enCours ? 'Installation…' : libelleEtat(vue)}
        </span>
      </div>
      <p className="usage">{vue.usage}</p>
      {details && <p className="details">{details}</p>}
      {remarque && <p className="remarque">{remarque}</p>}
      {vue.etat === 'probleme' && vue.raison && <p className="raison">{vue.raison}</p>}
      {vue.etat === 'deja-sur-pc' && (
        <p className="message">Il est déjà sur ce PC&nbsp;: je n'y touche pas.</p>
      )}
      {p.message && <p className="message">{p.message}</p>}
      {(p.enCours || p.fini) && (
        <div className="etape-ligne">
          {p.fini ? (
            <>
              <span className="coche">
                <RondEtat niveau="vert" />
              </span>
              <span>C'est prêt</span>
            </>
          ) : (
            <span>
              {libelleEtape(p.progression?.etape ?? '')}
              {connu !== null ? ` · ${connu} %` : ''}
            </span>
          )}
          <Barre
            pourcent={p.fini ? 100 : connu}
            libelle={`Installation de ${vue.nom}`}
          />
        </div>
      )}
      {p.confirmation ? (
        <div className="confirmation">
          Supprimer {vue.nom} de ce PC ? Tes fichiers à toi ne sont pas touchés.
          <div className="actions">
            <button className="monpc-b danger" onClick={p.onSupprimer}>
              Oui, supprimer
            </button>
            <button className="monpc-b" onClick={p.onAnnulerSuppression}>
              Non, le garder
            </button>
          </div>
        </div>
      ) : (
        <div className="actions">
          {!pret && vue.etat !== 'a-relier' && (
            <button className="monpc-b monpc-fort" onClick={p.onInstaller} disabled={p.enCours || p.licenceBloque}>
              {vue.etat !== 'probleme' ? 'Installer' : vue.chemin ? 'Réinstaller' : 'Réessayer'}
            </button>
          )}
          {vue.etat === 'a-relier' && (
            <button className="monpc-b monpc-fort" onClick={p.onGuideBrowse} disabled={p.licenceBloque}>
              Terminer la liaison
            </button>
          )}
          {pret && vue.dossier && (
            <button className="monpc-b" onClick={p.onOuvrirDossier}>
              Ouvrir le dossier
            </button>
          )}
          {vue.supprimable && (
            <button className="monpc-b danger" onClick={p.onDemanderSuppression} disabled={p.enCours}>
              Supprimer
            </button>
          )}
          {!pret && (
            <button className="monpc-lien" onClick={p.onUtiliserMaCopie} disabled={p.enCours || p.licenceBloque}>
              Utiliser ma copie…
            </button>
          )}
        </div>
      )}
    </article>
  )
}

function PageLicences({ licences }: { licences: LicenceOutil[] }) {
  const [recherche, setRecherche] = useState('')
  const [ouverte, setOuverte] = useState<string | null>(null)
  const [copie, setCopie] = useState<string | null>(null)
  const visibles = filtrerLicences(licences, recherche)

  const copier = async (licence: LicenceOutil) => {
    try {
      await navigator.clipboard.writeText(licence.texte)
    } catch {
      const zone = document.createElement('textarea')
      zone.value = licence.texte
      document.body.append(zone)
      zone.select()
      document.execCommand('copy')
      zone.remove()
    }
    setCopie(licence.id)
    window.setTimeout(() => setCopie((c) => (c === licence.id ? null : c)), 2000)
  }

  return (
    <>
      <p className="outils-intro monpc-sous-titre">
        Ces 9 programmes sont faits par d'autres équipes. Voici ce que leur
        licence te permet. MarexGen ne met aucune condition sur VLC, Filee
        et les autres programmes&nbsp;: leur licence est la leur.
      </p>
      <input
        className="monpc-champ licences-recherche"
        type="search"
        value={recherche}
        onChange={(e) => setRecherche(e.target.value)}
        placeholder="Rechercher par nom"
        aria-label="Rechercher un outil par son nom"
      />
      <div className="licences-liste monpc-pile">
        {visibles.map((licence) => {
          const deplie = ouverte === licence.id
          return (
            <section key={licence.id} className="monpc-carte carte-licence monpc-lueur">
              <div className="ligne-nom">
                <Logo id={licence.id} nom={licence.nom} />
                <h3>{licence.nom}</h3>
                <span className="qui">
                  {[licence.version, licence.editeur].filter(Boolean).join(' · ')}
                </span>
                {licence.licence && <span className="monpc-pill">{licence.licence}</span>}
              </div>
              {licence.enClair && (
                <p className="en-clair">
                  <strong>En clair&nbsp;:</strong> {licence.enClair}
                </p>
              )}
              <p className="seul-officiel">Seul le texte officiel compte.</p>
              <div className="actions">
                <button
                  className="monpc-b"
                  aria-expanded={deplie}
                  onClick={() => setOuverte(deplie ? null : licence.id)}
                >
                  {deplie ? 'Masquer le texte officiel' : 'Lire le texte officiel'}
                </button>
                <button className="monpc-b" onClick={() => void copier(licence)}>
                  {copie === licence.id ? 'Copié' : 'Copier'}
                </button>
                {licence.source && (
                  <a
                    className="source"
                    href={licence.source}
                    onClick={(e) => {
                      e.preventDefault()
                      pont.ouvrirPage(licence.source)
                    }}
                  >
                    {estGPL(licence) ? 'Voir le code source' : "Site de l'éditeur"}
                  </a>
                )}
              </div>
              {deplie && (
                <div className="texte-officiel">
                  {blocsLicence(licence.texte).map((bloc, i) => {
                    if (bloc.genre === 'titre') return <h4 key={i}>{bloc.texte}</h4>
                    if (bloc.genre === 'liste')
                      return (
                        <ul key={i}>
                          {bloc.items.map((item, j) => (
                            <li key={j}>{item}</li>
                          ))}
                        </ul>
                      )
                    if (bloc.genre === 'brut') return <pre key={i}>{bloc.texte}</pre>
                    return <p key={i}>{bloc.texte}</p>
                  })}
                </div>
              )}
            </section>
          )
        })}
        {visibles.length === 0 && <p className="outils-intro">Aucun outil de ce nom.</p>}
      </div>
    </>
  )
}
