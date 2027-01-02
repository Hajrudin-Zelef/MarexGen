// Paramètres > Documents, un onglet par sujet (lot 19-53) : société,
// modèles, clients, fournisseurs, prix et marges, nos sites, fichiers.
// Société, service, responsable, logo, préfixe
// et prochain numéro de devis, « Imprimer vierge » (lot 18-1) et
// « Nos sites » pour les produits du devis (lot 18-2). Même style que
// les autres pages de Paramètres. L'éditeur de modèles A4 arrive ensuite.
import { useEffect, useMemo, useRef, useState } from 'react'
import { hoteSite, LogoSite, useLogosSites } from './LogoSite'
import { app, type ReglagesDocuments } from '../../wails'
import type { Fichier } from '../../pieces'
import SignatureCachet from './SignatureCachet'
import EditeurModeles from './EditeurModeles'
import OngletsVolet, { BarreEnregistrer } from './OngletsVolet'
import {
  BarrePages,
  BoutonCorbeille,
  ChoixAffichage,
  QuestionSuppression,
  useListe,
} from '../Listes'
import { correspondRecherche } from '../../listes'
import './documents.css'
import './logo-site.css'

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

// Lot 18-9 : sites fournisseurs (où l'on achète), marge, arrondi.
// Ancienne appli sans le binding : erreur claire, pas d'exception.
const prixOutil = (
  commande: string, donnees: Record<string, unknown>,
): Promise<Record<string, any>> =>
  typeof app.PrixOutil === 'function'
    ? app.PrixOutil(commande, donnees)
    : Promise.resolve({ erreur: "Prix indisponibles dans cette version de l'application." })

type SiteFournisseur = {
  id?: string; nom: string; adresse: string; recherche: string
  prix: string; devise: string; pays: string
  genre: string; rayons: string[]; mots: string[]
}

// Lot 19-54 : mêmes identifiants que src/prix_sites.py.
const FOURNISSEURS_MAX = 200
const GENRES_SITE: Array<[string, string]> = [
  ['boutique', 'Boutique : SAM y lit les prix'],
  ['contact', 'À contacter : devis, pas de prix lus'],
  ['occasion', 'Occasion : seulement si je la demande'],
  ['comparateur', 'Comparateur : en complément'],
]
const RAYONS_SITE: Array<[string, string]> = [
  ['informatique', 'Informatique'], ['telephonie', 'Téléphonie'], ['reseau', 'Réseau'],
  ['solaire', 'Solaire'], ['energie', 'Onduleurs et groupes'],
  ['electromenager', 'Électroménager'], ['bureau', 'Bureau'],
  ['batiment', 'Bâtiment et électricité'], ['services', 'Services'],
  ['generaliste', 'Généraliste'], ['divers', 'Divers'],
]
const nomRayon = (id: string) => RAYONS_SITE.find((r) => r[0] === id)?.[1] ?? id
const listeTextes = (v: unknown): string[] =>
  Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : []

// Saisie française ; vide reste vide (marge pas encore choisie).
const nombreOuVide = (v: string): number | '' | null => {
  const propre = v.replace(/[\s\u00a0\u202f]/g, '').replace(',', '.')
  if (propre === '') return ''
  const n = Number(propre)
  return Number.isFinite(n) ? n : null
}

// Saisies pas encore enregistrées, gardées le temps que l'appli reste
// ouverte : quitter la page puis revenir ne perd rien.
interface Saisies {
  societe: {
    societe: Record<string, string>
    service: Record<string, string>
    responsable: Record<string, string>
    prefixe: string
    prefixeCmt: string
    prefixeClm: string
    prochain: string
  }
  sites: Array<Record<string, string>>
  prix: {
    fournisseurs: SiteFournisseur[]
    margeGenerale: string
    margesCategories: Array<{ categorie: string; marge_pct: string }>
    arrondiPrix: string
    tvaAchat: string
  }
}
let gardees: Partial<Saisies> = {}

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
  // Lot 18-9 : fournisseurs, marge générale et par catégorie, arrondi.
  const [fournisseurs, setFournisseurs] = useState<SiteFournisseur[]>([])
  const [margeGenerale, setMargeGenerale] = useState('')
  const [margesCategories, setMargesCategories] =
    useState<Array<{ categorie: string; marge_pct: string }>>([])
  const [arrondiPrix, setArrondiPrix] = useState('100')
  const [tvaAchat, setTvaAchat] = useState('18')
  const [messageFournisseurs, setMessageFournisseurs] = useState('')
  const [fournisseursOccupe, setFournisseursOccupe] = useState(false)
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
  const [onglet, setOnglet] = useState('societe')
  const [adressesLues, setAdressesLues] = useState<string[]>([])
  const [rechercheFournisseurs, setRechercheFournisseurs] = useState('')
  const [fournisseurOuvert, setFournisseurOuvert] = useState<number | null>(null)
  // Dernier état enregistré de chaque partie, pour dire ce qui a changé.
  const [reference, setReference] = useState({ societe: '', sites: '', prix: '' })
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

  const poserSociete = (v: Saisies['societe']) => {
    setSociete(v.societe)
    setService(v.service)
    setResponsable(v.responsable)
    setPrefixe(v.prefixe)
    setPrefixeCmt(v.prefixeCmt)
    setPrefixeClm(v.prefixeClm)
    setProchain(v.prochain)
  }
  const poserPrix = (v: Saisies['prix']) => {
    setFournisseurs(v.fournisseurs)
    setMargeGenerale(v.margeGenerale)
    setMargesCategories(v.margesCategories)
    setArrondiPrix(v.arrondiPrix)
    setTvaAchat(v.tvaAchat)
  }

  // `garder` : la réponse vient du logo ou du thème, pas du bouton
  // Enregistrer ; les champs en cours de saisie ne bougent pas.
  const appliquer = (r: ReglagesDocuments, garder = false) => {
    setEtat(r)
    if (r.reglages) {
      const numero = /-(\d+)$/.exec(r.prochain_numero ?? '')
      const lu: Saisies['societe'] = {
        societe: { ...r.reglages.societe },
        service: { ...r.reglages.service },
        responsable: { ...r.reglages.responsable },
        prefixe: r.reglages.devis?.prefixe ?? 'DEV',
        prefixeCmt:
          r.reglages.contrat_maintenance?.prefixe ??
          (r.reglages as any).contrats?.maintenance?.prefixe ??
          'CMT',
        prefixeClm:
          r.reglages.contrat_location?.prefixe ??
          (r.reglages as any).contrats?.location?.prefixe ??
          'CLM',
        prochain: numero ? String(Number(numero[1])) : '',
      }
      setReference((p) => ({ ...p, societe: JSON.stringify(lu) }))
      if (garder) setSociete((s) => ({ ...s, logo: lu.societe.logo ?? '' }))
      else poserSociete(lu)
    }
    if (r.erreur) setMessage(r.erreur)
  }

  const appliquerSites = (liste: Array<Record<string, string>>) => {
    setSites(liste)
    setReference((p) => ({ ...p, sites: JSON.stringify(liste) }))
  }

  const appliquerFournisseurs = (r: Record<string, any>) => {
    const reg = r.reglages ?? {}
    setAdressesLues((Array.isArray(r.sites) ? r.sites : []).map((s: any) => String(s.adresse ?? '')))
    const lu: Saisies['prix'] = {
      fournisseurs: (Array.isArray(r.sites) ? r.sites : []).map((site: any) => ({
        id: site.id ?? undefined,
        nom: String(site.nom ?? ''),
        adresse: String(site.adresse ?? ''),
        recherche: String(site.recherche ?? ''),
        prix: String(site.prix ?? 'inconnu'),
        devise: String(site.devise ?? 'XOF'),
        pays: String(site.pays ?? ''),
        genre: String(site.genre ?? 'boutique'),
        rayons: listeTextes(site.rayons),
        mots: listeTextes(site.mots),
      })),
      margeGenerale: typeof reg.marge_pct === 'number' ? String(reg.marge_pct) : '',
      margesCategories:
        (Array.isArray(reg.marges_categories) ? reg.marges_categories : [])
          .map((m: any) => ({
            categorie: String(m.categorie ?? ''),
            marge_pct: typeof m.marge_pct === 'number' ? String(m.marge_pct) : '',
          })),
      arrondiPrix: String(reg.arrondi ?? 100),
      tvaAchat: String(reg.tva_achat_pct ?? 18),
    }
    poserPrix(lu)
    setReference((p) => ({ ...p, prix: JSON.stringify(lu) }))
    if (Array.isArray(r.avertissements) && r.avertissements.length > 0) {
      setMessageFournisseurs(r.avertissements.join(' '))
    }
  }

  const saisies: Saisies = {
    societe: { societe, service, responsable, prefixe, prefixeCmt, prefixeClm, prochain },
    sites,
    prix: { fournisseurs, margeGenerale, margesCategories, arrondiPrix, tvaAchat },
  }
  const change = (cle: keyof Saisies) =>
    reference[cle] !== '' && JSON.stringify(saisies[cle]) !== reference[cle]
  const modifie = { societe: change('societe'), sites: change('sites'), prix: change('prix') }
  // Seulement les adresses enregistrées : rien ne part pendant la frappe.
  const logosSites = useLogosSites(adressesLues, onglet === 'fournisseurs')
  const aGarder = useRef<Partial<Saisies>>({})
  useEffect(() => {
    aGarder.current = {
      ...(modifie.societe ? { societe: saisies.societe } : {}),
      ...(modifie.sites ? { sites: saisies.sites } : {}),
      ...(modifie.prix ? { prix: saisies.prix } : {}),
    }
  })

  useEffect(() => {
    let vivant = true
    const retrouvees = gardees
    void prixOutil('fournisseurs-lire', {}).then((r) => {
      if (!vivant) return
      if (r.erreur) setMessageFournisseurs(String(r.erreur))
      else {
        appliquerFournisseurs(r)
        if (retrouvees.prix) poserPrix(retrouvees.prix)
      }
    }).catch(() => undefined)
    void app.DocumentsLire().then((r) => {
      if (!vivant) return
      appliquer(r)
      if (r.reglages && retrouvees.societe) poserSociete(retrouvees.societe)
    })
    void app.DocumentsOutil('sites-lire', {}).then((r) => {
      if (!vivant || !Array.isArray(r.sites)) return
      appliquerSites(r.sites)
      if (retrouvees.sites) setSites(retrouvees.sites)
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
      gardees = aGarder.current
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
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
    // Refusé : rien de ce qui est saisi ne se perd.
    if (r.erreur) setMessage(r.erreur)
    else appliquer(r)
    if (!r.erreur) setMessage('Enregistré. Les prochains documents utiliseront ces réglages.')
  }

  const choisirLogo = async () => {
    setOccupe(true)
    const r = await app.DocumentsChoisirLogo()
    setOccupe(false)
    if (r.reglages) appliquer(r, modifie.societe)
    setMessage(r.erreur ?? (r.reglages ? 'Logo enregistré.' : ''))
  }

  const importerTheme = async () => {
    setOccupe(true)
    const r = await app.DocumentsImporterTheme()
    setOccupe(false)
    if (r.reglages) appliquer(r, modifie.societe)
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
      appliquerSites(r.sites ?? nouveaux)
      setMessageSites('Sites enregistrés. SAM cherchera les produits dessus, en lecture seule.')
    }
  }

  const enregistrerFournisseurs = async () => {
    const marge = nombreOuVide(margeGenerale)
    const arrondi = nombreOuVide(arrondiPrix)
    const tva = nombreOuVide(tvaAchat)
    const categories = margesCategories.map((m) => ({
      categorie: m.categorie.trim(),
      marge_pct: nombreOuVide(m.marge_pct),
    }))
    if (marge === null || arrondi === null || arrondi === ''
      || tva === null || tva === ''
      || categories.some((m) => m.marge_pct === null)) {
      setMessageFournisseurs('Vérifie les nombres saisis (marge, arrondi, TVA).')
      return
    }
    setFournisseursOccupe(true)
    setMessageFournisseurs('')
    const r = await prixOutil('fournisseurs-ecrire', {
      sites: fournisseurs.map((site) => ({
        ...site,
        nom: site.nom.trim(),
        adresse: site.adresse.trim(),
        recherche: site.recherche.trim(),
        devise: site.devise.trim().toUpperCase(),
        pays: site.pays.trim(),
        mots: site.mots.map((m) => m.trim()).filter(Boolean),
      })),
      reglages: {
        marge_pct: marge,
        marges_categories: categories.filter((m) => m.categorie !== ''),
        arrondi,
        tva_achat_pct: tva,
      },
    })
    setFournisseursOccupe(false)
    if (r.erreur) setMessageFournisseurs(String(r.erreur))
    else {
      appliquerFournisseurs(r)
      setMessageFournisseurs(
        'Fournisseurs enregistrés. Cherche leurs prix dans Documents > Prix.',
      )
    }
  }

  const deplacerFournisseur = (index: number, sens: number) => {
    setFournisseurs((liste) => {
      const copie = [...liste]
      const cible = index + sens
      if (cible < 0 || cible >= copie.length) return liste
      const a = copie[index]
      const b = copie[cible]
      if (!a || !b) return liste
      copie[index] = b
      copie[cible] = a
      return copie
    })
    setFournisseurOuvert((o) => (o === index ? index + sens : o === index + sens ? index : o))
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

  const pageSociete = (
    <>
      <p className="parametres-note">
        Saisis une fois, repris dans tous tes documents. Un champ vide
        disparaît du document, sans trou ni séparateur.
      </p>
      <BarreEnregistrer
        nom="Enregistrer"
        modifie={modifie.societe}
        occupe={occupe}
        surEnregistrer={() => void enregistrer()}
      >
        <button type="button" disabled={occupe} onClick={() => void importerTheme()}>
          Importer un thème…
        </button>
      </BarreEnregistrer>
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
    </>
  )

  const pageModeles = (
    <>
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
    </>
  )

  const pageClients = (
    <>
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
    </>
  )

  const pageFournisseurs = (
    <>
      <p className="parametres-note">
        Les sites où tu achètes, pour chercher leurs prix dans
        Documents &gt; Prix, en lecture seule : aucun panier, aucune
        commande, aucune connexion. Tu peux en mettre {FOURNISSEURS_MAX} : SAM lit
        seulement ceux qui vendent le produit cherché, 8 au plus par recherche.
        L’adresse de recherche est facultative : mets {'{mots}'} là où
        les mots cherchés doivent aller.
      </p>
      <BarreEnregistrer
        nom="Enregistrer les fournisseurs"
        modifie={modifie.prix}
        occupe={fournisseursOccupe}
        surEnregistrer={() => void enregistrerFournisseurs()}
      >
        <button
          type="button"
          disabled={fournisseurs.length >= FOURNISSEURS_MAX}
          onClick={() => {
            setRechercheFournisseurs('')
            setFournisseurOuvert(fournisseurs.length)
            setFournisseurs((liste) => [
              ...liste,
              {
                nom: '', adresse: '', recherche: '',
                prix: 'inconnu', devise: 'XOF', pays: '',
                genre: 'boutique', rayons: [], mots: [],
              },
            ])
          }}
        >
          Ajouter un fournisseur
        </button>
      </BarreEnregistrer>
      {fournisseurs.length === 0 && (
        <p className="parametres-note">
          Aucun fournisseur pour le moment. Clique sur « Ajouter un fournisseur ».
        </p>
      )}
      {fournisseurs.length >= FOURNISSEURS_MAX && (
        <p className="parametres-note">{FOURNISSEURS_MAX} fournisseurs au plus.</p>
      )}
      {fournisseurs.length > 8 && (
        <input
          type="search"
          className="volet-recherche"
          aria-label="Rechercher un fournisseur"
          placeholder={`Rechercher parmi ${fournisseurs.length} fournisseurs (nom, rayon, produit)…`}
          value={rechercheFournisseurs}
          onChange={(e) => setRechercheFournisseurs(e.target.value)}
        />
      )}
      {fournisseurs.map((site, i) => fournisseurOuvert !== i && !correspondRecherche(
        [site.nom, site.adresse, ...site.rayons.map(nomRayon), ...site.mots].join(' '),
        rechercheFournisseurs,
      ) ? null : (
        <div className="documents-site prix-site" key={site.id ?? i}>
          <div className="volet-ligne">
            <LogoSite nom={site.nom} adresse={site.adresse} logos={logosSites} />
            <span className="volet-ligne-texte">
              <strong>{site.nom || 'Nouveau fournisseur'}</strong>
              <small>
                {[
                  hoteSite(site.adresse) || site.adresse || 'Adresse à remplir',
                  site.rayons.slice(0, 3).map(nomRayon).join(', '),
                  site.genre === 'contact' ? 'à contacter'
                    : site.prix === 'inconnu' ? 'HT ou TTC à préciser' : site.prix.toUpperCase(),
                ].filter(Boolean).join(' · ')}
              </small>
            </span>
            <button
              type="button"
              className="parametres-bascule"
              aria-expanded={fournisseurOuvert === i}
              aria-label={`${fournisseurOuvert === i ? 'Fermer' : 'Modifier'} ${site.nom || 'ce fournisseur'}`}
              onClick={() => setFournisseurOuvert((o) => (o === i ? null : i))}
            >
              {fournisseurOuvert === i ? 'Fermer' : 'Modifier'}
            </button>
          </div>
          {fournisseurOuvert === i && (
          <>
          <div className="parametres-champ">
            <label className="parametres-label">Nom du fournisseur</label>
            <input
              type="text"
              value={site.nom}
              onChange={(e) =>
                setFournisseurs((liste) =>
                  liste.map((f, j) => (j === i ? { ...f, nom: e.target.value } : f)),
                )
              }
            />
          </div>
          <div className="parametres-champ">
            <label className="parametres-label">Adresse du site</label>
            <input
              type="text"
              placeholder="https://…"
              value={site.adresse}
              onChange={(e) =>
                setFournisseurs((liste) =>
                  liste.map((f, j) => (j === i ? { ...f, adresse: e.target.value } : f)),
                )
              }
            />
          </div>
          <div className="parametres-champ">
            <label className="parametres-label">
              Adresse de recherche (facultatif, avec {'{mots}'})
            </label>
            <input
              type="text"
              placeholder="https://…/recherche?q={mots}"
              value={site.recherche}
              onChange={(e) =>
                setFournisseurs((liste) =>
                  liste.map((f, j) => (j === i ? { ...f, recherche: e.target.value } : f)),
                )
              }
            />
          </div>
          <div className="documents-site-choix">
            <label className="parametres-label">
              Prix affichés{' '}
              <select
                aria-label="Prix fournisseur HT ou TTC"
                value={site.prix}
                onChange={(e) =>
                  setFournisseurs((liste) =>
                    liste.map((f, j) => (j === i ? { ...f, prix: e.target.value } : f)),
                  )
                }
              >
                <option value="ht">HT</option>
                <option value="ttc">TTC</option>
                <option value="inconnu">Je ne sais pas</option>
              </select>
            </label>
            <label className="parametres-label">
              Devise{' '}
              <input
                type="text"
                aria-label="Devise du fournisseur"
                list="prix-devises"
                maxLength={8}
                value={site.devise}
                onChange={(e) =>
                  setFournisseurs((liste) =>
                    liste.map((f, j) => (j === i ? { ...f, devise: e.target.value } : f)),
                  )
                }
              />
            </label>
            <label className="parametres-label">
              Pays{' '}
              <input
                type="text"
                aria-label="Pays du fournisseur"
                value={site.pays}
                onChange={(e) =>
                  setFournisseurs((liste) =>
                    liste.map((f, j) => (j === i ? { ...f, pays: e.target.value } : f)),
                  )
                }
              />
            </label>
          </div>
          <div className="parametres-champ">
            <label className="parametres-label" htmlFor={`fournisseur-genre-${i}`}>Genre de site</label>
            <select
              id={`fournisseur-genre-${i}`}
              value={site.genre}
              onChange={(e) =>
                setFournisseurs((liste) =>
                  liste.map((f, j) => (j === i ? { ...f, genre: e.target.value } : f)),
                )
              }
            >
              {GENRES_SITE.map(([id, nom]) => <option key={id} value={id}>{nom}</option>)}
            </select>
          </div>
          <div className="parametres-champ">
            <span className="parametres-label">Rayons (le premier coché est le principal)</span>
            <div className="fournisseur-rayons">
              {RAYONS_SITE.map(([id, nom]) => (
                <label key={id}>
                  <input
                    type="checkbox"
                    checked={site.rayons.includes(id)}
                    onChange={(e) =>
                      setFournisseurs((liste) =>
                        liste.map((f, j) => (j !== i ? f : {
                          ...f,
                          rayons: e.target.checked
                            ? [...f.rayons, id]
                            : f.rayons.filter((r) => r !== id),
                        })),
                      )
                    }
                  />
                  {nom}
                </label>
              ))}
            </div>
          </div>
          <div className="parametres-champ">
            <label className="parametres-label" htmlFor={`fournisseur-mots-${i}`}>
              Produits et marques (séparés par des virgules)
            </label>
            <input
              id={`fournisseur-mots-${i}`}
              type="text"
              value={site.mots.join(',')}
              onChange={(e) =>
                setFournisseurs((liste) =>
                  liste.map((f, j) => (j === i
                    ? { ...f, mots: e.target.value ? e.target.value.split(',') : [] }
                    : f)),
                )
              }
            />
          </div>
          <div className="documents-site-choix prix-site-actions">
            <button
              type="button"
              className="parametres-bascule"
              aria-label={`Monter ${site.nom || 'ce fournisseur'}`}
              disabled={i === 0}
              onClick={() => deplacerFournisseur(i, -1)}
            >
              Monter
            </button>
            <button
              type="button"
              className="parametres-bascule"
              aria-label={`Descendre ${site.nom || 'ce fournisseur'}`}
              disabled={i === fournisseurs.length - 1}
              onClick={() => deplacerFournisseur(i, 1)}
            >
              Descendre
            </button>
            <button
              type="button"
              className="parametres-bascule"
              onClick={() => {
                setFournisseurs((liste) => liste.filter((_, j) => j !== i))
                setFournisseurOuvert(null)
              }}
            >
              Retirer
            </button>
          </div>
          </>
          )}
        </div>
      ))}
      <datalist id="prix-devises">
        <option value="XOF" />
        <option value="EUR" />
        <option value="USD" />
      </datalist>
    </>
  )

  const pagePrix = (
    <>
      <p className="parametres-note">
        Ce que SAM applique pour passer d’un prix d’achat à un prix de vente.
      </p>
      <BarreEnregistrer
        nom="Enregistrer les prix et marges"
        modifie={modifie.prix}
        occupe={fournisseursOccupe}
        surEnregistrer={() => void enregistrerFournisseurs()}
      />
      <div className="prix-reglages">
        <div className="parametres-champ">
          <label className="parametres-label">
            Marge générale % (vide = à choisir à chaque prix)
          </label>
          <input
            type="text"
            inputMode="decimal"
            value={margeGenerale}
            onChange={(e) => setMargeGenerale(e.target.value)}
          />
        </div>
        <div className="parametres-champ">
          <label className="parametres-label">Arrondi du prix de vente (FCFA)</label>
          <input
            type="text"
            inputMode="decimal"
            value={arrondiPrix}
            onChange={(e) => setArrondiPrix(e.target.value)}
          />
        </div>
        <div className="parametres-champ">
          <label className="parametres-label">TVA achat %</label>
          <input
            type="text"
            inputMode="decimal"
            value={tvaAchat}
            onChange={(e) => setTvaAchat(e.target.value)}
          />
        </div>
      </div>
      <p className="parametres-note">
        Marge par catégorie (facultatif) : elle remplace la marge
        générale pour les produits de cette catégorie.
      </p>
      {margesCategories.map((m, i) => (
        <div className="documents-site-choix prix-categorie" key={i}>
          <label className="parametres-label">
            Catégorie{' '}
            <input
              type="text"
              aria-label="Catégorie de marge"
              value={m.categorie}
              onChange={(e) =>
                setMargesCategories((liste) =>
                  liste.map((c, j) =>
                    j === i ? { ...c, categorie: e.target.value } : c),
                )
              }
            />
          </label>
          <label className="parametres-label">
            Marge %{' '}
            <input
              type="text"
              inputMode="decimal"
              aria-label="Marge de la catégorie"
              value={m.marge_pct}
              onChange={(e) =>
                setMargesCategories((liste) =>
                  liste.map((c, j) =>
                    j === i ? { ...c, marge_pct: e.target.value } : c),
                )
              }
            />
          </label>
          <button
            type="button"
            className="parametres-bascule"
            onClick={() =>
              setMargesCategories((liste) => liste.filter((_, j) => j !== i))
            }
          >
            Retirer
          </button>
        </div>
      ))}
      <div className="parametres-champ documents-site-actions">
        <button
          type="button"
          className="parametres-bascule"
          onClick={() =>
            setMargesCategories((liste) => [
              ...liste, { categorie: '', marge_pct: '' },
            ])
          }
        >
          Ajouter une catégorie
        </button>
      </div>
    </>
  )

  const pageSites = (
    <>
      <p className="parametres-note">
        Les sites de la société où SAM cherche les produits du devis
        (« ajoute 3 … au devis »), en lecture seule : aucun panier, aucune
        commande, aucune connexion. Indique si les prix affichés sont HT
        ou TTC ; en cas de doute, laisse « Je ne sais pas » et SAM te le
        demandera avant d'ajouter la ligne.
      </p>
      <BarreEnregistrer
        nom="Enregistrer les sites"
        modifie={modifie.sites}
        occupe={occupe}
        surEnregistrer={() => void enregistrerSites(sites)}
      >
        <button
          type="button"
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
      </BarreEnregistrer>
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
    </>
  )

  const pageFichiers = (
    <>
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
    </>
  )

  // Un seul message, celui de l'onglet ouvert.
  const messageOnglet =
    onglet === 'fournisseurs' || onglet === 'prix' ? messageFournisseurs
      : onglet === 'sites' ? messageSites
        : message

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
        Tout ce qui sert à tes devis, tes fiches et tes rapports.
      </p>
      {(etat.avertissements ?? []).map((a) => (
        <p className="parametres-note" role="alert" key={a}>
          {a}
        </p>
      ))}
      {messageOnglet && (
        <p className="parametres-note" role="status">
          {messageOnglet}
        </p>
      )}
      <OngletsVolet
        volet="documents"
        nom="Parties de Documents"
        actif={onglet}
        surChange={(id) => {
          setOnglet(id)
          setMessage('')
        }}
        onglets={[
          { id: 'societe', nom: 'Société', contenu: pageSociete },
          { id: 'modeles', nom: 'Modèles', contenu: pageModeles },
          { id: 'clients', nom: 'Clients', contenu: pageClients },
          { id: 'fournisseurs', nom: 'Fournisseurs', contenu: pageFournisseurs },
          { id: 'prix', nom: 'Prix et marges', contenu: pagePrix },
          { id: 'sites', nom: 'Nos sites', contenu: pageSites },
          { id: 'fichiers', nom: 'Fichiers', contenu: pageFichiers },
        ]}
      />
    </section>
  )
}
