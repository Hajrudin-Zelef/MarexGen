// Lot 18-1 (patch A) : Paramètres > Documents, saisie minimale commune
// aux 5 modèles : société, service, responsable, logo, préfixe et prochain
// numéro de devis, bouton « Imprimer vierge ». L'éditeur de modèles A4
// (blocs, couleurs, glisser-déposer) arrive au patch B.
import { useEffect, useState } from 'react'
import { app, type ReglagesDocuments } from '../../wails'
import type { Fichier } from '../../pieces'

interface Props {
  surLireDocument?: (f: Fichier) => void
}

const CHAMPS_SOCIETE: Array<[string, string]> = [
  ['nom', 'Nom de la société'],
  ['activite', 'Activité'],
  ['telephone', 'Téléphone'],
  ['email', 'E-mail de la société (pied de page)'],
  ['adresse', 'Adresse'],
  ['rc', 'RC'],
  ['compte', 'Compte contribuable'],
  ['site', 'Site web'],
]

export default function ParametresDocuments({ surLireDocument }: Props) {
  const [etat, setEtat] = useState<ReglagesDocuments | null>(null)
  const [societe, setSociete] = useState<Record<string, string>>({})
  const [service, setService] = useState<Record<string, string>>({})
  const [responsable, setResponsable] = useState<Record<string, string>>({})
  const [prefixe, setPrefixe] = useState('DEV')
  const [prochain, setProchain] = useState('')
  const [typeVierge, setTypeVierge] = useState('devis')
  const [message, setMessage] = useState('')
  const [occupe, setOccupe] = useState(false)

  const appliquer = (r: ReglagesDocuments) => {
    setEtat(r)
    if (r.reglages) {
      setSociete({ ...r.reglages.societe })
      setService({ ...r.reglages.service })
      setResponsable({ ...r.reglages.responsable })
      setPrefixe(r.reglages.devis?.prefixe ?? 'DEV')
    }
    if (r.prochain_numero) {
      const m = /-(\d+)$/.exec(r.prochain_numero)
      setProchain(m ? String(Number(m[1])) : '')
    }
    if (r.erreur) setMessage(r.erreur)
  }

  useEffect(() => {
    let vivant = true
    void app.DocumentsLire().then((r) => {
      if (vivant) appliquer(r)
    })
    return () => {
      vivant = false
    }
  }, [])

  const enregistrer = async () => {
    if (!etat?.reglages) return
    setOccupe(true)
    setMessage('')
    const r = await app.DocumentsEnregistrer({
      reglages: {
        ...etat.reglages,
        societe,
        service,
        responsable,
        devis: { prefixe },
      },
      prochain_numero: prochain === '' ? undefined : Number(prochain),
      annee: etat.annee,
    })
    setOccupe(false)
    appliquer(r)
    if (!r.erreur) setMessage('Enregistré. Les prochains documents utiliseront ces réglages.')
  }

  const choisirLogo = async () => {
    setOccupe(true)
    const r = await app.DocumentsChoisirLogo()
    setOccupe(false)
    if (r.reglages) appliquer(r)
    setMessage(r.erreur ?? (r.reglages ? 'Logo enregistré.' : ''))
  }

  const importerTheme = async () => {
    setOccupe(true)
    const r = await app.DocumentsImporterTheme()
    setOccupe(false)
    if (r.reglages) appliquer(r)
    setMessage(r.erreur ?? (r.reglages ? 'Thème importé.' : ''))
  }

  const imprimerVierge = async () => {
    setOccupe(true)
    setMessage('')
    const r = await app.DocumentsVierge(typeVierge)
    setOccupe(false)
    if (r.erreur) {
      setMessage(r.erreur)
      return
    }
    if (r.note) setMessage(r.note)
    if (r.fichier?.id && surLireDocument) {
      surLireDocument({
        id: r.fichier.id,
        nom: r.fichier.nom,
        taille: r.fichier.taille,
        chemin: r.fichier.chemin,
      })
    } else if (r.chemin_pdf) {
      setMessage(`Modèle vierge créé : ${r.chemin_pdf}`)
    }
  }

  const champ = (
    libelle: string,
    valeur: string,
    surChange: (v: string) => void,
  ) => (
    <div className="parametres-champ" key={libelle}>
      <label className="parametres-label">{libelle}</label>
      <input
        type="text"
        value={valeur}
        onChange={(e) => surChange(e.target.value)}
      />
    </div>
  )

  if (!etat) {
    return (
      <section>
        <h3>Documents</h3>
        <p className="parametres-note">Chargement des réglages documents…</p>
      </section>
    )
  }

  return (
    <section>
      <h3>Documents</h3>
      <p className="parametres-note">
        Devis, fiche d'intervention, rapport hebdomadaire, compte rendu de
        réunion et rapport de visite. La société, le service et le
        responsable sont saisis une fois et servent aux 5 modèles. Un champ
        vide disparaît du document, sans trou ni séparateur. L'éditeur de
        modèles sur page A4 arrive ensuite.
      </p>
      {(etat.avertissements ?? []).map((a) => (
        <p className="parametres-note" role="alert" key={a}>
          {a}
        </p>
      ))}

      <h4>Société</h4>
      {CHAMPS_SOCIETE.map(([cle, libelle]) =>
        champ(libelle, societe[cle] ?? '', (v) =>
          setSociete((s) => ({ ...s, [cle]: v })),
        ),
      )}
      <div className="parametres-champ">
        <span className="parametres-label">Logo</span>
        <p className="parametres-note">
          {societe.logo
            ? `Logo actuel : ${societe.logo}`
            : 'Aucun logo : « VOTRE LOGO » est affiché à la place.'}{' '}
          PNG ou JPEG, 2 Mo et 4000 px au plus.
        </p>
        <button type="button" disabled={occupe} onClick={() => void choisirLogo()}>
          Choisir le logo…
        </button>
      </div>

      <h4>Service</h4>
      {champ('Nom du service (en gras dans l’en-tête)', service.nom ?? '', (v) =>
        setService((s) => ({ ...s, nom: v })),
      )}
      {champ('E-mail du service (en-tête)', service.email ?? '', (v) =>
        setService((s) => ({ ...s, email: v })),
      )}

      <h4>Responsable</h4>
      {champ('Nom du responsable', responsable.nom ?? '', (v) =>
        setResponsable((s) => ({ ...s, nom: v })),
      )}
      {champ('Fonction du responsable', responsable.fonction ?? '', (v) =>
        setResponsable((s) => ({ ...s, fonction: v })),
      )}
      {champ('E-mail du responsable (près de sa signature)', responsable.email ?? '', (v) =>
        setResponsable((s) => ({ ...s, email: v })),
      )}

      <h4>Numéro de devis</h4>
      <p className="parametres-note">
        Prochain numéro{etat.annee ? ` pour ${etat.annee}` : ''} :{' '}
        <strong>{etat.prochain_numero ?? '—'}</strong>. Le compteur repart à
        001 chaque année ; un numéro déjà utilisé n'est jamais redonné.
      </p>
      {champ('Préfixe (6 lettres au plus)', prefixe, setPrefixe)}
      <div className="parametres-champ">
        <label className="parametres-label">
          Prochain compteur (pour reprendre une numérotation)
        </label>
        <input
          type="number"
          min={1}
          value={prochain}
          onChange={(e) => setProchain(e.target.value)}
        />
      </div>

      <div className="parametres-champ">
        <button type="button" disabled={occupe} onClick={() => void enregistrer()}>
          Enregistrer
        </button>
        <button type="button" disabled={occupe} onClick={() => void importerTheme()}>
          Importer un thème…
        </button>
      </div>

      <h4>Modèle vierge</h4>
      <p className="parametres-note">
        Le modèle en Word et PDF, sans donnée d'exemple, avec logo et société
        et des lignes vides à remplir à la main.
      </p>
      <div className="parametres-champ documents-vierge">
        <select
          aria-label="Type de document vierge"
          value={typeVierge}
          onChange={(e) => setTypeVierge(e.target.value)}
        >
          {(etat.types ?? []).map((t) => (
            <option key={t.type} value={t.type}>
              {t.nom}
            </option>
          ))}
        </select>
        <button type="button" disabled={occupe} onClick={() => void imprimerVierge()}>
          Imprimer vierge
        </button>
      </div>
      {message && (
        <p className="parametres-note" role="status">
          {message}
        </p>
      )}
    </section>
  )
}
