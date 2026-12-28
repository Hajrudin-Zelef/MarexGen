import { useCallback, useEffect, useRef, useState } from 'react'
import {
  aInstaller,
  estPret,
  libelleEtat,
  placeLisible,
  toutInstaller,
  type LicenceOutil,
  type Resultat,
  type VueOutil,
} from './outils'
import { pont } from './wails'

type Page = 'outils' | 'licences' | 'browse'

export default function App() {
  const [page, setPage] = useState<Page>('outils')
  const [vues, setVues] = useState<VueOutil[]>([])
  const [messages, setMessages] = useState<Record<string, string>>({})
  const [progressions, setProgressions] = useState<Record<string, number>>({})
  const [enCours, setEnCours] = useState<Record<string, boolean>>({})
  const [confirmation, setConfirmation] = useState<string | null>(null)
  const [journalOuvert, setJournalOuvert] = useState(false)
  const [journal, setJournal] = useState<string[]>([])
  const [licences, setLicences] = useState<LicenceOutil[]>([])
  const [liaison, setLiaison] = useState<'' | 'attente' | 'non'>('')
  const vuesRef = useRef<VueOutil[]>([])
  vuesRef.current = vues

  const rafraichir = useCallback(async () => {
    setVues(await pont.outils())
  }, [])

  useEffect(() => {
    void rafraichir()
    pont.surProgression((id, pourcent) => {
      setProgressions((p) => ({ ...p, [id]: pourcent }))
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
      setProgressions((p) => ({ ...p, [id]: 0 }))
      try {
        const resultat = await pont.installer(id)
        await appliquerResultat(resultat)
        return resultat
      } finally {
        setEnCours((c) => ({ ...c, [id]: false }))
      }
    },
    [appliquerResultat],
  )

  const tout = useCallback(async () => {
    // Un par un, dans l'ordre ; un échec n'arrête pas les autres.
    // La page de Browse s'ouvre à la fin, pas au milieu des autres.
    const resultats = await toutInstaller(vuesRef.current, installer, () => {})
    resultats.forEach(ouvrirGuide)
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

  if (page === 'licences') {
    return (
      <main className="page page-texte">
        <button className="discret" onClick={() => setPage('outils')}>
          ← Retour aux outils
        </button>
        <h1>Licences</h1>
        <p>
          Chaque outil vient de son éditeur, sous sa propre licence. La même
          licence est copiée à côté de l'outil quand tu l'installes.
        </p>
        {licences.map((licence) => (
          <section key={licence.nom}>
            <h2>
              {licence.nom} {licence.version}
            </h2>
            <pre>{licence.texte}</pre>
          </section>
        ))}
      </main>
    )
  }

  if (page === 'browse') {
    return (
      <main className="page page-texte">
        <button className="discret" onClick={() => setPage('outils')}>
          ← Retour aux outils
        </button>
        <h1>Relier Browse à ton navigateur</h1>
        <p>
          Browse est installé. Il reste à ajouter son extension à ton
          navigateur. Tu peux aussi le faire plus tard.
        </p>
        <ol className="etapes">
          <li>
            Clique sur <strong>Relier mon navigateur</strong> : la page de
            l'extension s'ouvre.
          </li>
          <li>
            Dans cette page, clique sur <strong>Ajouter</strong>, puis accepte.
          </li>
          <li>Attends quelques secondes : cette page se ferme toute seule quand c'est relié.</li>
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
        <div className="actions">
          <button className="principal" disabled={liaison === 'attente'} onClick={() => void relier()}>
            {liaison === 'non' ? 'Réessayer' : 'Relier mon navigateur'}
          </button>
          <button
            className="discret"
            onClick={async () => {
              await pont.confirmerLiaison('browse')
              await rafraichir()
              setPage('outils')
            }}
          >
            C'est déjà relié
          </button>
        </div>
      </main>
    )
  }

  const restantes = aInstaller(vues).length
  const unEnCours = Object.values(enCours).some(Boolean)

  return (
    <main className="page">
      <header className="entete">
        <div>
          <h1>Outils de MarexGen</h1>
          <p>
            Ces petits programmes aident MarexGen au quotidien : écouter ta
            voix, lire tes vidéos, agir dans ton navigateur. Tout est dans ce
            fichier. Internet sert seulement à deux choses : la voix de Hex
            et l'extension de Browse.
          </p>
        </div>
        <button
          className="principal"
          onClick={() => void tout()}
          disabled={unEnCours || restantes === 0}
        >
          {restantes === 0 ? 'Tout est installé' : 'Tout installer'}
        </button>
      </header>

      <div className="grille">
        {vues.map((vue) => (
          <Carte
            key={vue.id}
            vue={vue}
            message={messages[vue.id]}
            progression={progressions[vue.id]}
            enCours={!!enCours[vue.id]}
            confirmation={confirmation === vue.id}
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

      <footer className="pied">
        <button className="discret" onClick={() => void ouvrirJournal()}>
          {journalOuvert ? 'Masquer les détails' : 'Détails'}
        </button>
        <button className="discret" onClick={() => void ouvrirLicences()}>
          Licences
        </button>
      </footer>
      {journalOuvert && (
        <div className="journal" aria-label="Journal">
          {journal.length > 0 ? journal.join('\n') : 'Rien pour le moment.'}
        </div>
      )}
    </main>
  )
}

function classePoint(vue: VueOutil, enCours: boolean): string {
  if (enCours) return 'point attente'
  if (estPret(vue)) return 'point pret'
  if (vue.etat === 'probleme') return 'point probleme'
  if (vue.etat === 'a-relier') return 'point attente'
  return 'point'
}

interface ProprietesCarte {
  vue: VueOutil
  message?: string
  progression?: number
  enCours: boolean
  confirmation: boolean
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
  return (
    <article className="carte">
      <div className="ligne-nom">
        <h2>{vue.nom}</h2>
        <span className="etat">
          <span className={classePoint(vue, p.enCours)} aria-hidden="true" />
          {p.enCours ? 'Installation…' : libelleEtat(vue)}
        </span>
      </div>
      <p className="usage">{vue.usage}</p>
      <p className="details">
        Version {vue.version} · {placeLisible(vue.place)} sur ton disque
        {vue.coche ? ' · dans « Tout installer »' : ''}
      </p>
      {vue.remarque && <p className="remarque">{vue.remarque}</p>}
      {vue.etat === 'probleme' && vue.raison && <p className="raison">{vue.raison}</p>}
      {vue.etat === 'deja-sur-pc' && (
        <p className="message">Il est déjà sur ce PC : je n'y touche pas.</p>
      )}
      {p.message && <p className="message">{p.message}</p>}
      {p.enCours && (
        <div className="barre" role="progressbar" aria-valuenow={p.progression ?? 0}
          aria-valuemin={0} aria-valuemax={100} aria-label={`Installation de ${vue.nom}`}>
          <div style={{ width: `${p.progression ?? 0}%` }} />
        </div>
      )}
      {p.confirmation ? (
        <div className="confirmation">
          Supprimer {vue.nom} de ce PC ? Tes fichiers à toi ne sont pas touchés.
          <div className="actions">
            <button className="danger" onClick={p.onSupprimer}>
              Oui, supprimer
            </button>
            <button onClick={p.onAnnulerSuppression}>Non, le garder</button>
          </div>
        </div>
      ) : (
        <div className="actions">
          {!pret && vue.etat !== 'a-relier' && (
            <button className="principal" onClick={p.onInstaller} disabled={p.enCours}>
              {vue.etat === 'probleme' ? 'Réinstaller' : 'Installer'}
            </button>
          )}
          {vue.etat === 'a-relier' && (
            <button className="principal" onClick={p.onGuideBrowse}>
              Terminer la liaison
            </button>
          )}
          {pret && vue.dossier && (
            <button onClick={p.onOuvrirDossier}>Ouvrir le dossier</button>
          )}
          {vue.supprimable && (
            <button className="danger" onClick={p.onDemanderSuppression} disabled={p.enCours}>
              Supprimer
            </button>
          )}
          {!pret && (
            <button className="discret" onClick={p.onUtiliserMaCopie} disabled={p.enCours}>
              Utiliser ma copie…
            </button>
          )}
        </div>
      )}
    </article>
  )
}
