// Paramètres > Documents : société, service, responsable, logo, préfixe
// et prochain numéro de devis, « Imprimer vierge » (lot 18-1) et
// « Nos sites » pour les produits du devis (lot 18-2). Même style que
// les autres pages de Paramètres. L'éditeur de modèles A4 arrive ensuite.
import { useEffect, useState } from 'react'
import { app, type ReglagesDocuments } from '../../wails'
import type { Fichier } from '../../pieces'
import SignatureCachet from './SignatureCachet'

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
  const [sites, setSites] = useState<Array<Record<string, string>>>([])
  const [messageSites, setMessageSites] = useState('')
  const [signatureOuverte, setSignatureOuverte] = useState(false)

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
    void app.DocumentsOutil('sites-lire', {}).then((r) => {
      if (vivant && Array.isArray(r.sites)) setSites(r.sites)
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

  const enregistrerSites = async (nouveaux: Array<Record<string, string>>) => {
    setOccupe(true)
    const r = await app.DocumentsOutil('sites-ecrire', { sites: nouveaux })
    setOccupe(false)
    if (r.erreur) setMessageSites(r.erreur)
    else {
      setSites(r.sites ?? nouveaux)
      setMessageSites('Sites enregistrés. SAM cherchera les produits dessus, en lecture seule.')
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
    <section className="documents-parametres">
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
            ? 'Un logo est enregistré et paraît sur les documents.'
            : 'Aucun logo : « VOTRE LOGO » est affiché à la place.'}{' '}
          PNG ou JPEG, 2 Mo et 4000 px au plus.
        </p>
        <button type="button" className="parametres-bascule" disabled={occupe} onClick={() => void choisirLogo()}>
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
        <button type="button" className="parametres-bascule" disabled={occupe} onClick={() => void enregistrer()}>
          Enregistrer
        </button>
        <button type="button" className="parametres-bascule" disabled={occupe} onClick={() => void importerTheme()}>
          Importer un thème…
        </button>
      </div>

      <h4>Signature et cachet</h4>
      <p className="parametres-note">
        Ta signature et le cachet, posés seulement si tu coches la case
        avant de générer un document. La même page est dans Documents.
      </p>
      <div className="parametres-champ">
        <button
          type="button"
          className="parametres-bascule"
          aria-expanded={signatureOuverte}
          onClick={() => setSignatureOuverte((o) => !o)}
        >
          {signatureOuverte ? 'Fermer Signature et cachet' : 'Ouvrir Signature et cachet'}
        </button>
      </div>
      {signatureOuverte && <SignatureCachet />}

      <h4>Nos sites</h4>
      <p className="parametres-note">
        Les sites de la société où SAM cherche les produits du devis
        (« ajoute 3 … au devis »), en lecture seule : aucun panier, aucune
        commande, aucune connexion. Indique si les prix affichés sont HT
        ou TTC ; en cas de doute, laisse « Je ne sais pas » et SAM te le
        demandera avant d'ajouter la ligne.
      </p>
      {sites.map((site, i) => (
        <div className="documents-site" key={site.id ?? i}>
          <div className="parametres-champ">
            <label className="parametres-label">Adresse du site</label>
            <input
              type="text"
              placeholder="https://…"
              value={site.adresse ?? ''}
              onChange={(e) =>
                setSites((liste) =>
                  liste.map((s, j) => (j === i ? { ...s, adresse: e.target.value } : s)),
                )
              }
            />
          </div>
          <div className="parametres-champ">
            <label className="parametres-label">Nom du site</label>
            <input
              type="text"
              value={site.nom ?? ''}
              onChange={(e) =>
                setSites((liste) =>
                  liste.map((s, j) => (j === i ? { ...s, nom: e.target.value } : s)),
                )
              }
            />
          </div>
          <div className="documents-site-choix">
            <label className="parametres-label">
              Usage{' '}
              <select
                aria-label="Usage du site"
                value={site.usage ?? 'e-commerce'}
                onChange={(e) =>
                  setSites((liste) =>
                    liste.map((s, j) => (j === i ? { ...s, usage: e.target.value } : s)),
                  )
                }
              >
                <option value="vitrine">Vitrine</option>
                <option value="e-commerce">E-commerce</option>
                <option value="B2B">B2B</option>
              </select>
            </label>
            <label className="parametres-label">
              Prix affichés{' '}
              <select
                aria-label="Prix HT ou TTC"
                value={site.prix ?? 'inconnu'}
                onChange={(e) =>
                  setSites((liste) =>
                    liste.map((s, j) => (j === i ? { ...s, prix: e.target.value } : s)),
                  )
                }
              >
                <option value="ht">HT</option>
                <option value="ttc">TTC</option>
                <option value="inconnu">Je ne sais pas</option>
              </select>
            </label>
            <button
              type="button"
              className="parametres-bascule"
              disabled={occupe}
              onClick={() => {
                if (!window.confirm('Retirer ce site ?')) return
                void enregistrerSites(sites.filter((_, j) => j !== i))
              }}
            >
              Retirer
            </button>
          </div>
        </div>
      ))}
      <div className="parametres-champ documents-site-actions">
        <button
          type="button"
          className="parametres-bascule"
          disabled={occupe}
          onClick={() =>
            setSites((liste) => [
              ...liste,
              { adresse: '', nom: '', usage: 'e-commerce', prix: 'inconnu' },
            ])
          }
        >
          Ajouter un site
        </button>
        <button
          type="button"
          className="parametres-bascule"
          disabled={occupe}
          onClick={() => void enregistrerSites(sites)}
        >
          Enregistrer les sites
        </button>
      </div>
      {messageSites && (
        <p className="parametres-note" role="status">
          {messageSites}
        </p>
      )}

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
        <button type="button" className="parametres-bascule" disabled={occupe} onClick={() => void imprimerVierge()}>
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
