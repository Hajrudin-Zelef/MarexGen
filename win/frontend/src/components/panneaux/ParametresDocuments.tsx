// Paramètres > Documents : société, service, responsable, logo, préfixe
// et prochain numéro de devis, « Imprimer vierge » (lot 18-1) et
// « Nos sites » pour les produits du devis (lot 18-2). Même style que
// les autres pages de Paramètres. L'éditeur de modèles A4 arrive ensuite.
import { useEffect, useMemo, useState } from 'react'
import { app, type ReglagesDocuments } from '../../wails'
import type { Fichier } from '../../pieces'
import SignatureCachet from './SignatureCachet'
import EditeurModeles from './EditeurModeles'
import {
  BarrePages,
  BoutonCorbeille,
  ChoixAffichage,
  QuestionSuppression,
  useListe,
} from '../Listes'
import { correspondRecherche } from '../../listes'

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
  // Lot 18-5 A : préfixes des contrats, à côté de celui du devis.
  const [prefixeCmt, setPrefixeCmt] = useState('CMT')
  const [prefixeClm, setPrefixeClm] = useState('CLM')
  const [prochain, setProchain] = useState('')
  const [typeVierge, setTypeVierge] = useState('devis')
  const [message, setMessage] = useState('')
  const [occupe, setOccupe] = useState(false)
  const [sites, setSites] = useState<Array<Record<string, string>>>([])
  const [messageSites, setMessageSites] = useState('')
  const [signatureOuverte, setSignatureOuverte] = useState(false)
  // Lot 18-3 A : Microsoft Office, cherché seulement au clic Vérifier.
  const [office, setOffice] = useState<string | null>(null)
  const [officeOccupe, setOfficeOccupe] = useState(false)
  // Lot 18-3 B : fichier ouvert (demander / devant moi / copie) et Filee.
  const [fichierOuvert, setFichierOuvert] = useState('demander')
  const [filee, setFilee] = useState<Record<string, any> | null>(null)
  const [fileeOccupe, setFileeOccupe] = useState(false)
  const [messageFilee, setMessageFilee] = useState('')
  const [modelesOuvert, setModelesOuvert] = useState(false)
  // Lot 18-2 G : liste des clients (proposés à la saisie des documents).
  const [clients, setClients] = useState<any[]>([])
  const [rechercheClients, setRechercheClients] = useState('')
  const [suppression, setSuppression] = useState<{
    genre: 'client' | 'site'
    nom: string
    client?: any
    indexSite?: number
  } | null>(null)
  const clientsFiltres = useMemo(
    () =>
      clients.filter((c) =>
        correspondRecherche(
          `${c.nom} ${c.contact ?? ''} ${c.telephone ?? ''} ${c.adresse ?? ''}`,
          rechercheClients,
        ),
      ),
    [clients, rechercheClients],
  )
  const etatClients = useListe('clients', clientsFiltres, {
    cleFiltre: rechercheClients,
  })

  const appliquer = (r: ReglagesDocuments) => {
    setEtat(r)
    if (r.reglages) {
      setSociete({ ...r.reglages.societe })
      setService({ ...r.reglages.service })
      setResponsable({ ...r.reglages.responsable })
      setPrefixe(r.reglages.devis?.prefixe ?? 'DEV')
      setPrefixeCmt(
        r.reglages.contrat_maintenance?.prefixe ??
          (r.reglages as any).contrats?.maintenance?.prefixe ??
          'CMT',
      )
      setPrefixeClm(
        r.reglages.contrat_location?.prefixe ??
          (r.reglages as any).contrats?.location?.prefixe ??
          'CLM',
      )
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
    void app.DocumentsOutil('clients-lister', {}).then((r) => {
      if (vivant && Array.isArray(r.clients)) setClients(r.clients)
    })
    void app.ParametresLire?.()
      .then((r) => {
        if (vivant && r?.office_fichier_ouvert)
          setFichierOuvert(r.office_fichier_ouvert)
      })
      .catch(() => undefined)
    void app.FileeVerifier?.()
      .then((r) => {
        if (vivant) setFilee(r)
      })
      .catch(() => undefined)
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
        contrat_maintenance: {
          ...(etat.reglages.contrat_maintenance ?? {}),
          prefixe: prefixeCmt,
        },
        contrat_location: {
          ...(etat.reglages.contrat_location ?? {}),
          prefixe: prefixeClm,
        },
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

  const confirmerSuppression = async () => {
    const cible = suppression
    setSuppression(null)
    if (!cible) return
    if (cible.genre === 'site') {
      void enregistrerSites(sites.filter((_, j) => j !== cible.indexSite))
      return
    }
    const r = await app.DocumentsOutil('client-supprimer', {
      id: cible.client.id,
      confirme: true,
    })
    if (r.erreur) setMessage(r.erreur)
    else {
      setClients((liste) => liste.filter((c) => c.id !== cible.client.id))
      setMessage(`Client « ${cible.nom} » supprimé de la liste proposée.`)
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

  // Lot 18-1 B : l'éditeur de modèles prend toute la place du volet.
  if (modelesOuvert) {
    return (
      <EditeurModeles
        surFermer={() => setModelesOuvert(false)}
        surLireDocument={surLireDocument}
      />
    )
  }

  return (
    <section className="documents-parametres">
      {suppression && (
        <QuestionSuppression
          nom={suppression.nom}
          avertissement={
            suppression.genre === 'client'
              ? 'Attention : ce client ne sera plus proposé à la saisie. ' +
                'Les documents déjà créés ne bougent pas.'
              : 'Attention : SAM ne cherchera plus les produits sur ce site.'
          }
          surReponse={(oui) => {
            if (oui) void confirmerSuppression()
            else setSuppression(null)
          }}
        />
      )}
      <h3>Documents</h3>
      <p className="parametres-note">
        Devis, fiche d'intervention, rapport hebdomadaire, compte rendu de
        réunion et rapport de visite. La société, le service et le
        responsable sont saisis une fois et servent aux 5 modèles. Un champ
        vide disparaît du document, sans trou ni séparateur. L'éditeur de
        modèles sur page A4 se règle avec le bouton Modèles.
      </p>
      <div className="parametres-champ">
        <span className="parametres-label">Modèles de documents</span>
        <p className="parametres-note">
          Présentation des 5 modèles directement sur la page A4 : blocs,
          couleurs, police, marges et logo. Rien n’est appliqué avant
          « Valider ».
        </p>
        <button type="button" className="parametres-bascule" onClick={() => setModelesOuvert(true)}>
          Modèles
        </button>
      </div>
      {(etat.avertissements ?? []).map((a) => (
        <p className="parametres-note" role="alert" key={a}>
          {a}
        </p>
      ))}

      <h4>Microsoft Office</h4>
      <div className="parametres-champ">
        <p className="parametres-note" role="status">
          {office ?? 'Microsoft Office : à vérifier'}
        </p>
        <button
          type="button"
          className="parametres-bascule"
          disabled={officeOccupe}
          onClick={() => {
            setOfficeOccupe(true)
            void app.OfficeVerifier().then((r) => {
              setOfficeOccupe(false)
              setOffice(r.phrase ?? r.erreur ?? 'Microsoft Office : absent')
            })
          }}
        >
          Vérifier
        </button>
      </div>

      <div className="parametres-champ">
        <label className="parametres-label">
          Quand un fichier est ouvert{' '}
          <select
            aria-label="Quand un fichier est ouvert"
            value={fichierOuvert}
            onChange={(e) => {
              setFichierOuvert(e.target.value)
              void app.ParametresEcrire(
                'office_fichier_ouvert',
                e.target.value,
              )
            }}
          >
            <option value="demander">Me demander</option>
            <option value="visible">Le modifier devant moi</option>
            <option value="copie">Faire une copie</option>
          </select>
        </label>
        <p className="parametres-note">
          Dans tous les cas, SAM te montre les changements et attend ton
          accord avant de modifier. Il n'enregistre jamais sans ton clic.
        </p>
      </div>

      <h4>Filee</h4>
      <div className="parametres-champ">
        <p className="parametres-note" role="status">
          {filee
            ? String(filee.phrase ?? filee.erreur ?? 'Filee : absent')
            : 'Filee : à vérifier'}
        </p>
        <div className="documents-site-actions">
          <button
            type="button"
            className="parametres-bascule"
            disabled={fileeOccupe}
            onClick={() => {
              setFileeOccupe(true)
              void app.FileeVerifier().then((r) => {
                setFileeOccupe(false)
                setFilee(r)
              })
            }}
          >
            Vérifier
          </button>
          <button
            type="button"
            className="parametres-bascule"
            disabled={fileeOccupe}
            onClick={() => {
              void app.FileeChoisirDossier().then(async (r) => {
                if (r.erreur) {
                  setMessageFilee(r.erreur)
                  return
                }
                if (!r.valeur) return
                await app.ParametresEcrire('filee_dossier', r.valeur)
                await app.ParametresEcrire('filee_confirme', '')
                setFilee(await app.FileeVerifier())
                setMessageFilee('Dossier enregistré. Confirme Filee ci-dessous pour que SAM l\u2019utilise.')
              })
            }}
          >
            Choisir le dossier
          </button>
          {filee?.trouve && !filee?.confirme && (
            <button
              type="button"
              className="parametres-bascule"
              disabled={fileeOccupe}
              onClick={() => {
                void app
                  .ParametresEcrire('filee_confirme', String(filee.chemin))
                  .then(async () => {
                    setFilee(await app.FileeVerifier())
                    setMessageFilee('Filee confirmé : SAM peut convertir avec lui.')
                  })
              }}
            >
              Confirmer Filee
            </button>
          )}
        </div>
        {messageFilee && (
          <p className="parametres-note" role="status">{messageFilee}</p>
        )}
      </div>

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
      {champ('Préfixe du devis (6 lettres au plus)', prefixe, setPrefixe)}
      {champ(
        'Préfixe du contrat de maintenance (6 lettres au plus)',
        prefixeCmt,
        setPrefixeCmt,
      )}
      {champ(
        'Préfixe du contrat de location (6 lettres au plus)',
        prefixeClm,
        setPrefixeClm,
      )}
      <p className="parametres-note">
        Exemples : {prefixeCmt || 'CMT'}2027-001 pour un contrat de
        maintenance, {prefixeClm || 'CLM'}2027-001 pour un contrat de
        location. Un numéro supprimé n’est jamais réutilisé.
      </p>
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
              onClick={() =>
                setSuppression({
                  genre: 'site',
                  nom: site.nom || site.adresse || 'ce site',
                  indexSite: i,
                })
              }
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

      <h4>Clients</h4>
      <p className="parametres-note">
        Les clients proposés à la saisie d'un document (nom, contact,
        téléphone, adresse repris tout seuls). Ils sont ajoutés quand un
        document est créé.
      </p>
      <div className="documents-filtres">
        <input
          type="search"
          aria-label="Rechercher un client"
          placeholder="Rechercher…"
          value={rechercheClients}
          onChange={(e) => setRechercheClients(e.target.value)}
        />
        <ChoixAffichage
          affichage={etatClients.affichage}
          surChoix={etatClients.setAffichage}
          etat={etatClients}
          libelle="Affichage des clients"
        />
      </div>
      {etatClients.total === 0 ? (
        <p className="parametres-note">
          {rechercheClients
            ? 'Aucun client pour cette recherche.'
            : 'Aucun client pour le moment.'}
        </p>
      ) : etatClients.affichage === 'detail' ? (
        <div className="liste-detail-zone">
          <table className="liste-detail">
            <thead>
              <tr>
                <th>Nom</th>
                <th>Contact</th>
                <th>Téléphone</th>
                <th>Adresse</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {etatClients.affiches.map((c) => (
                <tr key={c.id ?? c.nom}>
                  <td>{c.nom}</td>
                  <td>{c.contact || '—'}</td>
                  <td>{c.telephone || '—'}</td>
                  <td>{c.adresse || '—'}</td>
                  <td className="liste-detail-actions">
                    <BoutonCorbeille
                      nom={c.nom}
                      onClick={() =>
                        setSuppression({ genre: 'client', nom: c.nom, client: c })
                      }
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <ul className="documents-cartes">
          {etatClients.affiches.map((c) => (
            <li key={c.id ?? c.nom} className="documents-carte">
              <span className="documents-carte-titre">
                {c.nom}
                <small>
                  {c.contact ? ` · ${c.contact}` : ''}
                  {c.telephone ? ` · ${c.telephone}` : ''}
                </small>
              </span>
              <BoutonCorbeille
                nom={c.nom}
                onClick={() =>
                  setSuppression({ genre: 'client', nom: c.nom, client: c })
                }
              />
            </li>
          ))}
        </ul>
      )}
      <BarrePages etat={etatClients} libelle="Pages des clients" />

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
