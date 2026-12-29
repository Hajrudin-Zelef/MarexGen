// Lot 19-3 : licence obligatoire — numéro de ce PC, écran « Il te
// faut une licence », Ma licence, Donner une licence (vendeur).
// L'écran explique seulement : les refus sont côté Go et pont Python.
import { useCallback, useEffect, useState } from 'react'
import { app, type EntreeRegistreLicence, type VerdictLicence } from './wails'
import { Fond } from './components/panneaux/monpc-dessins'
import { paletteAmorce, themeAmorce } from './parametres'
import './licence.css'

// Émis quand une licence est posée : App relit et retire son bandeau.
export const EVENEMENT_LICENCE = 'marexgen:licence'

export function libelleTypeLicence(type: string): string {
  if (type === 'vie') return 'À vie'
  if (type === 'annuelle') return 'Annuelle'
  return type
}

export function formaterDateLicence(iso: string): string {
  if (!iso) return ''
  const [a, m, j] = iso.split('-')
  if (!a || !m || !j) return iso
  return `${j}/${m}/${a}`
}

export function BoutonCopier({ texte, libelle = 'Copier' }: { texte: string; libelle?: string }) {
  const [copie, setCopie] = useState(false)
  return (
    <button
      type="button"
      className="licence-copier"
      disabled={!texte}
      onClick={() => {
        void navigator.clipboard?.writeText(texte).then(() => {
          setCopie(true)
          window.setTimeout(() => setCopie(false), 2000)
        })
      }}
    >
      {copie ? 'Copié' : libelle}
    </button>
  )
}

// Numéro de ce PC, en grand, avec Copier — premier lancement étape 2,
// écran licence, Ma licence.
export function NumeroPC({ verdict }: { verdict: VerdictLicence | null }) {
  return (
    <div className="numero-pc">
      <p className="numero-pc-titre">Numéro de ce PC</p>
      <p className="numero-pc-valeur">{verdict?.numero_pc || '…'}</p>
      <p className="numero-pc-phrase">
        Envoie ce numéro à la personne qui te donne MarexGen.
      </p>
      <BoutonCopier texte={verdict?.numero_pc ?? ''} />
    </div>
  )
}

// Écran licence seulement : pas de licence valable, tout le reste non.
// Rien n'est effacé. Si la licence arrive de MarexGen-Tools, l'écran
// la voit tout seul (relecture régulière), sans relancer.
export function EcranLicence({
  verdict,
  surVerdict,
}: {
  verdict: VerdictLicence
  surVerdict: (v: VerdictLicence) => void
}) {
  const [texte, setTexte] = useState('')
  const [message, setMessage] = useState(verdict.message)
  const [donner, setDonner] = useState(false)

  const relire = useCallback(async () => {
    const v = await app.LicenceEtat()
    if (v.etat === 'valable' || v.etat === 'finie') surVerdict(v)
  }, [surVerdict])

  useEffect(() => {
    const minuteur = window.setInterval(() => void relire(), 3000)
    return () => window.clearInterval(minuteur)
  }, [relire])

  const activer = async () => {
    const v = await app.LicenceActiver(texte)
    if (v.etat === 'valable' || v.etat === 'finie') {
      surVerdict(v)
    } else {
      setMessage(v.message)
    }
  }

  return (
    <main className="ecran-login mp-theme" data-theme={themeAmorce()} data-palette={paletteAmorce()}>
      <Fond />
      <section className="carte-login">
        <h1>Il te faut une licence</h1>
        <NumeroPC verdict={verdict} />
        <ChampLicence id="licence-ecran" libelle="Ta licence" texte={texte} surTexte={setTexte} />
        {message && <p className="licence-message erreur" role="alert">{message}</p>}
        <button
          type="button"
          className="bouton-connexion"
          disabled={!texte.trim()}
          onClick={() => void activer()}
        >
          Activer
        </button>
        {verdict.vendeur && (
          <div className="liens-etape-login">
            <button type="button" className="lien-discret" onClick={() => setDonner((d) => !d)}>
              Donner une licence
            </button>
          </div>
        )}
        {donner && <DonnerLicence numeroInitial={verdict.numero_pc} />}
      </section>
    </main>
  )
}

function ChampLicence({ id, libelle, texte, surTexte }: {
  id: string
  libelle: string
  texte: string
  surTexte: (t: string) => void
}) {
  return (
    <div className="parametres-champ">
      <label className="parametres-label" htmlFor={id}>{libelle}</label>
      <textarea
        id={id}
        className="licence-champ"
        value={texte}
        onChange={(e) => surTexte(e.target.value)}
        placeholder="MGX1-…"
        autoComplete="off"
        spellCheck={false}
      />
    </div>
  )
}

// Paramètres « Ma licence » : type, fin, numéro de ce PC, Copier,
// nouvelle licence (remplace seulement si valable et finit plus tard,
// décidé côté Go).
export function MaLicence() {
  const [verdict, setVerdict] = useState<VerdictLicence | null>(null)
  const [texte, setTexte] = useState('')
  const [message, setMessage] = useState('')

  useEffect(() => {
    void app.LicenceEtat().then(setVerdict)
  }, [])

  const activer = async () => {
    const v = await app.LicenceActiver(texte)
    setVerdict(v)
    // « valable » avec un message : l'ancienne, plus longue, est gardée.
    const posee = v.etat === 'valable' && !v.message
    setMessage(posee ? 'Licence activée. Merci !' : v.message)
    if (posee) {
      setTexte('')
      window.dispatchEvent(new Event(EVENEMENT_LICENCE))
    }
  }

  return (
    <div>
      <h2>Ma licence</h2>
      {verdict && (
        <>
          <p>
            Type : {libelleTypeLicence(verdict.type) || '—'}
            {verdict.fin && <> · jusqu'au {formaterDateLicence(verdict.fin)}</>}
          </p>
          <NumeroPC verdict={verdict} />
        </>
      )}
      <ChampLicence id="licence-nouvelle" libelle="Nouvelle licence" texte={texte} surTexte={setTexte} />
      {message && <p className="licence-message" role="status">{message}</p>}
      <div className="fournisseur-actions">
        <button type="button" disabled={!texte.trim()} onClick={() => void activer()}>
          Activer
        </button>
      </div>
    </div>
  )
}

// Paramètres « Donner une licence » : visible seulement si la clé
// secrète du vendeur est sur ce PC (décidé côté Go/pont). Le mot de
// passe de la clé est demandé une fois par session ; la secrète ne
// revient jamais à l'écran.
export function DonnerLicence({ numeroInitial = '' }: { numeroInitial?: string }) {
  const [deverrouille, setDeverrouille] = useState(false)
  const [motDePasse, setMotDePasse] = useState('')
  const [nom, setNom] = useState('')
  const [numero, setNumero] = useState(numeroInitial)
  const [type, setType] = useState('annuelle')
  const [resultat, setResultat] = useState('')
  const [registre, setRegistre] = useState<EntreeRegistreLicence[]>([])
  const [recherche, setRecherche] = useState('')
  const [message, setMessage] = useState('')

  const chargerRegistre = useCallback(async () => {
    const r = await app.LicenceVendeurRegistre()
    if (r.registre) setRegistre(r.registre)
    if (r.erreur) setMessage(r.erreur)
  }, [])

  useEffect(() => {
    void app.LicenceVendeurEtat().then((r) => {
      if (r.deverrouille) {
        setDeverrouille(true)
        void chargerRegistre()
      }
    })
  }, [chargerRegistre])

  const deverrouiller = async () => {
    const r = await app.LicenceVendeurDeverrouiller(motDePasse)
    setMotDePasse('')
    if (r.erreur) {
      setMessage(r.erreur)
      return
    }
    setDeverrouille(true)
    setMessage('')
    if (r.registre) setRegistre(r.registre)
  }

  const creer = async () => {
    const r = await app.LicenceVendeurCreer(nom, numero, type)
    if (r.erreur) {
      setMessage(r.erreur)
      return
    }
    setMessage('')
    setResultat(r.licence ?? '')
    if (r.registre) setRegistre(r.registre)
  }

  const renouveler = async (id: string) => {
    const r = await app.LicenceVendeurRenouveler(id)
    if (r.erreur) {
      setMessage(r.erreur)
      return
    }
    setMessage('')
    setResultat(r.licence ?? '')
    if (r.registre) setRegistre(r.registre)
  }

  if (!deverrouille) {
    return (
      <div>
        <h2>Donner une licence</h2>
        <div className="parametres-champ">
          <label className="parametres-label" htmlFor="licence-mdp-cle">Mot de passe de ta clé</label>
          <input
            id="licence-mdp-cle"
            type="password"
            value={motDePasse}
            onChange={(e) => setMotDePasse(e.target.value)}
            autoComplete="off"
          />
        </div>
        {message && <p className="licence-message erreur" role="alert">{message}</p>}
        <div className="fournisseur-actions">
          <button type="button" disabled={!motDePasse} onClick={() => void deverrouiller()}>
            Ouvrir
          </button>
        </div>
      </div>
    )
  }

  const visibles = registre.filter((e) =>
    (e.nom + ' ' + e.numero).toLowerCase().includes(recherche.trim().toLowerCase()),
  )

  return (
    <div>
      <h2>Donner une licence</h2>
      <div className="parametres-champ">
        <label className="parametres-label" htmlFor="licence-nom">Nom de la personne</label>
        <input id="licence-nom" value={nom} onChange={(e) => setNom(e.target.value)} autoComplete="off" />
      </div>
      <div className="parametres-champ">
        <label className="parametres-label" htmlFor="licence-numero">Numéro de son PC</label>
        <input
          id="licence-numero"
          value={numero}
          onChange={(e) => setNumero(e.target.value)}
          placeholder="XXXX-XXXX-XXXX-XXXX"
          autoComplete="off"
        />
      </div>
      <div className="parametres-champ">
        <label className="parametres-label" htmlFor="licence-type">Licence</label>
        <select id="licence-type" value={type} onChange={(e) => setType(e.target.value)}>
          <option value="annuelle">Annuelle (365 jours)</option>
          <option value="vie">À vie</option>
        </select>
      </div>
      {message && <p className="licence-message erreur" role="alert">{message}</p>}
      <div className="fournisseur-actions">
        <button type="button" onClick={() => void creer()}>Créer la licence</button>
      </div>
      {resultat && (
        <div className="parametres-champ">
          <label className="parametres-label" htmlFor="licence-resultat">Licence à envoyer</label>
          <textarea id="licence-resultat" className="licence-champ licence-resultat" value={resultat} readOnly />
          <div className="fournisseur-actions">
            <BoutonCopier texte={resultat} />
          </div>
        </div>
      )}
      <h3>Licences données</h3>
      {registre.length > 0 ? (
        <div className="parametres-champ">
          <label className="parametres-label" htmlFor="licence-chercher">Chercher</label>
          <input id="licence-chercher" value={recherche} onChange={(e) => setRecherche(e.target.value)} autoComplete="off" />
        </div>
      ) : (
        <p className="parametres-note">Aucune licence donnée pour le moment.</p>
      )}
      <ul className="licence-registre">
        {visibles.map((e) => (
          <li key={e.id}>
            <span>
              <strong>{e.nom}</strong>
              <small>
                {e.numero} · {libelleTypeLicence(e.type)}
                {e.fin && <> · jusqu'au {formaterDateLicence(e.fin)}</>}
              </small>
            </span>
            {e.type === 'annuelle' && (
              <button type="button" onClick={() => void renouveler(e.id)}>
                Renouveler
              </button>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}
