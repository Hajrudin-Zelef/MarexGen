// Lot 18-9 : écran Prix — recherche chez les fournisseurs réglés
// (Paramètres > Documents > Fournisseurs), offres comparées, prix de
// vente calculé par prix.py, ligne ajoutée au devis. Secret : la
// ligne du devis ne reçoit que désignation, détail, quantité et prix
// de vente HT — jamais l'achat, le transport, la douane, la marge
// ni le bénéfice.
import { useEffect, useRef, useState } from 'react'
import { app } from '../../wails'
import { LogoSite, useLogosSites } from './LogoSite'

// Ancienne appli sans le binding : erreur claire, pas d'exception.
const prixOutil = (
  commande: string, donnees: Record<string, unknown>,
): Promise<Record<string, any>> =>
  typeof app.PrixOutil === 'function'
    ? app.PrixOutil(commande, donnees)
    : Promise.resolve({ erreur: "Prix indisponibles dans cette version de l'application." })

export interface LigneDevisPrix {
  designation: string
  detail: string
  quantite: number
  prix_unitaire: number
}

interface Props {
  surAjouterDevis: (ligne: LigneDevisPrix) => void
  // Id du brouillon de devis ouvert dans l'édition, sinon ''.
  brouillonDevisId: string
}

interface Offre {
  id?: string
  cle?: string
  designation: string
  marque?: string
  reference?: string
  fournisseur?: string
  url?: string
  prix?: number | null
  devise?: string
  taxe?: string
  a_partir_de?: boolean
  a_choisir?: boolean
  a_verifier?: boolean
  stock?: string
  delai?: string
  date?: string
  lu_par?: string
  prix_xof?: number | null
  taux?: number | null
  taux_date?: string
  conversion_erreur?: string
  evolution_pct?: number | null
  a_reverifier?: boolean
}

interface ReglagesPrix {
  marge_pct?: number | ''
  marges_categories?: Array<{ categorie: string; marge_pct: number | '' }>
  arrondi?: number
  tva_achat_pct?: number
}

const nombre = (v: unknown): string =>
  typeof v === 'number' && Number.isFinite(v)
    ? v.toLocaleString('fr-FR', { maximumFractionDigits: 2 })
    : '—'

// Saisie française : « 1 250,50 » vaut 1250.5 ; vide reste vide
// (ce n'est pas 0, prix.py le dit dans les étapes).
function saisir(v: string): number | '' | null {
  const propre = v.replace(/[\s  ]/g, '').replace(',', '.')
  if (propre === '') return ''
  const n = Number(propre)
  return Number.isFinite(n) ? n : null
}

function dateLisible(brut?: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(brut ?? '')
  return m ? `${m[3]}/${m[2]}/${m[1]} ${m[4]}:${m[5]}` : (brut ?? '')
}

const taxeLisible = (taxe?: string): string =>
  taxe === 'ht' ? 'HT' : taxe === 'ttc' ? 'TTC' : 'HT ou TTC ?'

export default function Prix({ surAjouterDevis, brouillonDevisId }: Props) {
  const [mots, setMots] = useState('')
  const [occupe, setOccupe] = useState(false)
  const [erreur, setErreur] = useState('')
  const [message, setMessage] = useState('')
  const [avertissements, setAvertissements] = useState<string[]>([])
  const [nombreSites, setNombreSites] = useState<number | null>(null)
  const [reglages, setReglages] = useState<ReglagesPrix>({})
  const [offres, setOffres] = useState<Offre[]>([])
  const [aOuvrir, setAOuvrir] = useState<Array<{ site: string; url: string }>>([])
  const [sitesLus, setSitesLus] = useState<{ noms: string[]; total: number }>({ noms: [], total: 0 })
  const [aContacter, setAContacter] = useState<Array<{ site: string; url: string }>>([])
  const [erreursSites, setErreursSites] = useState<Array<{ site: string; erreur: string }>>([])
  const [vu, setVu] = useState({
    ouvert: '', designation: '', prix: '', devise: 'EUR', taxe: 'ttc', url: '',
  })
  const [cherche, setCherche] = useState(false)
  const [choisie, setChoisie] = useState<number | null>(null)
  const [quantite, setQuantite] = useState('1')
  const [transport, setTransport] = useState('')
  const [douane, setDouane] = useState('')
  const [marge, setMarge] = useState('')
  const [categorie, setCategorie] = useState('')
  const [tvaAchat, setTvaAchat] = useState('')
  const [taxeChoisie, setTaxeChoisie] = useState('')
  const [calcul, setCalcul] = useState<any>(null)
  const [ajoutOccupe, setAjoutOccupe] = useState(false)
  const [historique, setHistorique] = useState<Offre[] | null>(null)
  const [confirmationOublier, setConfirmationOublier] = useState('')
  const [texteFournisseur, setTexteFournisseur] = useState('')
  const compteurCalcul = useRef(0)
  const zoneTexte = useRef<HTMLTextAreaElement | null>(null)

  // Au montage : réglages (marge, arrondi, TVA achat) et sites réglés.
  useEffect(() => {
    let vivant = true
    void prixOutil('fournisseurs-lire', {}).then((r) => {
      if (!vivant) return
      if (r.erreur) {
        setErreur(String(r.erreur))
        return
      }
      setNombreSites(Array.isArray(r.sites) ? r.sites.length : 0)
      const reg = (r.reglages ?? {}) as ReglagesPrix
      setReglages(reg)
      if (typeof reg.tva_achat_pct === 'number') {
        setTvaAchat(String(reg.tva_achat_pct))
      }
      setAvertissements(Array.isArray(r.avertissements) ? r.avertissements : [])
    }).catch(() => {
      if (vivant) setErreur('Prix indisponibles pour le moment.')
    })
    return () => {
      vivant = false
    }
  }, [])

  const logosSites = useLogosSites([
    ...offres.map((o) => o.url ?? ''), ...aOuvrir.map((s) => s.url), ...aContacter.map((s) => s.url),
  ], cherche)
  const offre = choisie !== null ? offres[choisie] : undefined

  // Chaque prix lu entre dans l'historique, qui rend la hausse ou la baisse.
  const garder = async (trouvees: Offre[]): Promise<Offre[]> => {
    const complets = trouvees.filter((o) => typeof o.prix === 'number' && o.url && o.devise)
    if (complets.length === 0) return trouvees
    const r = await prixOutil('noter', { offres: complets }).catch(() => ({}) as Record<string, any>)
    if (!Array.isArray(r.offres) || r.offres.length !== complets.length) return trouvees
    return trouvees.map((o) => {
      const i = complets.indexOf(o)
      return i < 0 ? o : { ...o, evolution_pct: r.offres[i].evolution_pct }
    })
  }

  const chercher = async () => {
    const demande = mots.trim()
    if (!demande || occupe) return
    setOccupe(true)
    setErreur('')
    setMessage('')
    try {
      // Réglages relus : ils ont pu changer dans Paramètres entre-temps.
      const [r, reg] = await Promise.all([
        prixOutil('chercher', { mots: demande }), prixOutil('fournisseurs-lire', {}),
      ])
      if (Array.isArray(reg.sites)) {
        setNombreSites(reg.sites.length)
        setReglages((reg.reglages ?? {}) as ReglagesPrix)
      }
      if (r.erreur) {
        setErreur(String(r.erreur))
        return
      }
      const trouvees: Offre[] = Array.isArray(r.offres) ? r.offres : []
      setOffres(await garder(trouvees))
      setAOuvrir(Array.isArray(r.a_ouvrir) ? r.a_ouvrir : [])
      setSitesLus({ noms: Array.isArray(r.sites_lus) ? r.sites_lus : [], total: Number(r.sites_total) || 0 })
      setAContacter(Array.isArray(r.a_contacter) ? r.a_contacter : [])
      setErreursSites(Array.isArray(r.erreurs) ? r.erreurs : [])
      setCherche(true)
      setChoisie(null)
      setCalcul(null)
      setHistorique(null)
      setTexteFournisseur('')
    } catch {
      setErreur('La recherche a échoué, réessaie.')
    } finally {
      setOccupe(false)
    }
  }

  const choisir = (index: number) => {
    setChoisie(index)
    setMessage('')
    setTaxeChoisie('')
    setCategorie('')
    setMarge(
      typeof reglages.marge_pct === 'number' ? String(reglages.marge_pct) : '',
    )
    // La TVA réglée est celle du pays : pas pour un prix en euros ou en dollars.
    setTvaAchat(
      (offres[index]?.devise ?? 'XOF') === 'XOF' && typeof reglages.tva_achat_pct === 'number'
        ? String(reglages.tva_achat_pct)
        : '',
    )
    setHistorique(null)
    setTexteFournisseur('')
  }

  // Site qui refuse la lecture : l'utilisateur l'ouvre et saisit le prix vu.
  const ajouterPrixVu = async (site: { site: string; url: string }) => {
    const prix = saisir(vu.prix)
    if (typeof prix !== 'number' || prix <= 0 || !vu.designation.trim()) {
      setErreur('Indique le produit et un prix valable.')
      return
    }
    setErreur('')
    const r = await prixOutil('noter', {
      offres: [{
        designation: vu.designation.trim(), fournisseur: site.site,
        url: vu.url.trim() || site.url, prix, devise: vu.devise, taxe: vu.taxe,
        lu_par: 'utilisateur',
      }],
    })
    if (r.erreur || !Array.isArray(r.offres)) {
      setErreur(String(r.erreur ?? "Le prix n'a pas pu être ajouté."))
      return
    }
    setOffres((liste) => [...liste, ...r.offres])
    setVu({ ...vu, ouvert: '', prix: '', url: '' })
  }

  const changerCategorie = (v: string) => {
    setCategorie(v)
    const trouvee = (reglages.marges_categories ?? []).find(
      (m) => m.categorie.trim().toLowerCase() === v.trim().toLowerCase(),
    )
    if (trouvee && typeof trouvee.marge_pct === 'number') {
      setMarge(String(trouvee.marge_pct))
    } else if (v.trim() === '') {
      setMarge(
        typeof reglages.marge_pct === 'number' ? String(reglages.marge_pct) : '',
      )
    }
  }

  // Prix de vente recalculé à chaque changement ; une réponse tardive
  // (compteur dépassé) est ignorée.
  useEffect(() => {
    if (!offre || offre.prix === null || offre.prix === undefined) {
      setCalcul(null)
      return
    }
    const taxe = offre.taxe === 'ht' || offre.taxe === 'ttc'
      ? offre.taxe
      : taxeChoisie
    if (!taxe) {
      setCalcul(null)
      return
    }
    const valeurs = [transport, douane, marge, tvaAchat].map(saisir)
    if (valeurs.some((v) => v === null)) {
      setCalcul({ erreur: 'Vérifie les nombres saisis.' })
      return
    }
    const [transportN, douaneN, margeN, tvaN] = valeurs as Array<number | ''>
    const numero = ++compteurCalcul.current
    void prixOutil('calculer', {
      achat: offre.prix,
      devise: offre.devise ?? '',
      taxe,
      tva_achat_pct: tvaN,
      transport: transportN,
      douane_pct: douaneN,
      marge_pct: margeN,
      categorie: categorie.trim(),
      arrondi: reglages.arrondi ?? 100,
    }).then((r) => {
      if (compteurCalcul.current === numero) setCalcul(r)
    }).catch(() => {
      if (compteurCalcul.current === numero) {
        setCalcul({ erreur: 'Calcul impossible pour le moment.' })
      }
    })
  }, [offre, taxeChoisie, transport, douane, marge, categorie, tvaAchat, reglages])

  // Moins chère marquée seulement si toutes les offres sont
  // comparables : même taxe (HT ou TTC), prix en FCFA connu,
  // aucun prix « à choisir sur le site ».
  const moinsChere = (() => {
    if (offres.length < 2) return null
    const taxe = offres[0]?.taxe
    if (taxe !== 'ht' && taxe !== 'ttc') return null
    if (!offres.every((o) =>
      o.taxe === taxe && !o.a_choisir
      && typeof o.prix_xof === 'number')) return null
    return Math.min(...offres.map((o) => o.prix_xof as number))
  })()

  const quantiteN = Number(quantite)
  const quantiteValide = Number.isInteger(quantiteN) && quantiteN > 0
  const venteHt = typeof calcul?.vente_ht === 'number' ? calcul.vente_ht : null

  const ajouterAuDevis = async () => {
    if (!offre || venteHt === null || !quantiteValide || ajoutOccupe) return
    setAjoutOccupe(true)
    setErreur('')
    try {
      const r = await prixOutil('noter', {
        offres: [{
          ...offre,
          lien_devis: {
            brouillon_id: brouillonDevisId,
            designation: offre.designation,
            quantite: quantiteN,
            prix_unitaire: venteHt,
          },
        }],
      })
      if (r.erreur) {
        setErreur(String(r.erreur))
        return
      }
      // La ligne du devis, et rien d'autre : pas d'achat, pas de marge.
      surAjouterDevis({
        designation: offre.designation,
        detail: [offre.marque, offre.reference ? `Réf. ${offre.reference}` : '']
          .filter(Boolean)
          .join(' · '),
        quantite: quantiteN,
        prix_unitaire: venteHt,
      })
      setMessage(`Ligne ajoutée au devis : ${offre.designation}.`)
    } catch {
      setErreur("La ligne n'a pas pu être ajoutée, réessaie.")
    } finally {
      setAjoutOccupe(false)
    }
  }

  const voirHistorique = async () => {
    if (!offre) return
    setErreur('')
    const r = await prixOutil(
      'historique',
      offre.cle ? { cle: offre.cle } : { mots: offre.designation },
    )
    if (r.erreur) setErreur(String(r.erreur))
    else setHistorique(Array.isArray(r.offres) ? r.offres : [])
  }

  const oublier = async (id: string) => {
    setConfirmationOublier('')
    const r = await prixOutil('oublier', { id })
    if (r.erreur) setErreur(String(r.erreur))
    else {
      setHistorique((h) => (h ?? []).filter((o) => o.id !== id))
      setMessage('Prix oublié.')
    }
  }

  const preparerMessage = () => {
    if (!offre) return
    const reference = offre.reference ? ` (référence ${offre.reference})` : ''
    setTexteFournisseur(
      `Bonjour,\nJe cherche : ${offre.designation}${reference}. ` +
      `Quantité : ${quantiteValide ? quantiteN : 1}.\n` +
      'Pouvez-vous m’indiquer votre prix (HT ou TTC), le délai et le coût ' +
      'de livraison ?\nMerci d’avance.',
    )
    setMessage('')
  }

  const copier = async () => {
    try {
      await navigator.clipboard.writeText(texteFournisseur)
      setMessage('Message copié : colle-le où tu veux. Rien n’est envoyé.')
    } catch {
      zoneTexte.current?.select()
      setMessage('Texte sélectionné : copie-le avec Ctrl+C. Rien n’est envoyé.')
    }
  }

  const ouvrirLien = (url?: string) => {
    if (!url) return
    try {
      if (typeof app.OuvrirLien !== 'function') throw new Error('absent')
      void app.OuvrirLien(url)
    } catch {
      window.open(url, '_blank', 'noopener')
    }
  }

  const champNombre = (
    id: string, libelle: string, valeur: string,
    surChange: (v: string) => void,
  ) => (
    <div className="prix-champ">
      <label htmlFor={id}>{libelle}</label>
      <input
        id={id}
        type="text"
        inputMode="decimal"
        value={valeur}
        onChange={(e) => surChange(e.target.value)}
      />
    </div>
  )

  return (
    <div className="prix-volet">
      <h2>Prix</h2>
      <p className="documents-note">
        Cherche un produit chez tes fournisseurs, compare, puis ajoute
        la ligne au devis au prix de vente calculé.
      </p>
      {avertissements.map((a) => (
        <p className="documents-alerte" role="alert" key={a}>{a}</p>
      ))}
      {nombreSites === 0 && (
        <p className="documents-alerte" role="status">
          Aucun site fournisseur n’est réglé pour le moment. Ajoute-les
          dans Paramètres &gt; Documents &gt; Fournisseurs, puis reviens
          chercher ici.
        </p>
      )}

      <form
        className="prix-recherche"
        onSubmit={(e) => {
          e.preventDefault()
          void chercher()
        }}
      >
        <label className="prix-recherche-label" htmlFor="prix-mots">
          Produit cherché
        </label>
        <input
          id="prix-mots"
          type="search"
          placeholder="Ex. : switch 24 ports PoE"
          value={mots}
          onChange={(e) => setMots(e.target.value)}
        />
        <button
          type="submit"
          className="documents-bouton principal"
          disabled={occupe || mots.trim() === ''}
        >
          {occupe ? 'Recherche…' : 'Chercher'}
        </button>
      </form>
      {erreur && <p className="documents-alerte" role="alert">{erreur}</p>}
      {message && <p className="documents-note" role="status">{message}</p>}

      {cherche && offres.length === 0 && aOuvrir.length === 0 && (
        <p className="documents-note" role="status">
          Rien trouvé chez tes fournisseurs pour cette recherche.
        </p>
      )}

      {offres.length > 0 && (
        <div className="prix-table-zone">
          <table className="prix-table">
            <thead>
              <tr>
                <th aria-label="Choisir" />
                <th>Produit</th>
                <th>Fournisseur</th>
                <th>Prix</th>
                <th>Prix FCFA</th>
                <th>Taxe</th>
                <th>Stock</th>
                <th>Date</th>
                <th>Lien</th>
              </tr>
            </thead>
            <tbody>
              {offres.map((o, i) => (
                <tr
                  key={`${o.fournisseur}-${o.url}-${i}`}
                  className={i === choisie ? 'prix-choisie' : undefined}
                  onClick={() => choisir(i)}
                >
                  <td>
                    <input
                      type="radio"
                      name="prix-offre"
                      aria-label={`Choisir ${o.designation}`}
                      checked={i === choisie}
                      onChange={() => choisir(i)}
                    />
                  </td>
                  <td>
                    <span className="prix-designation">{o.designation}</span>
                    {(o.marque || o.reference) && (
                      <small>
                        {[o.marque, o.reference].filter(Boolean).join(' · ')}
                      </small>
                    )}
                    {o.a_partir_de && <small>à partir de</small>}
                    {o.a_choisir && <small>à choisir sur le site</small>}
                    {(o.a_verifier || o.lu_par === 'sam') && (
                      <small>à vérifier</small>
                    )}
                    {moinsChere !== null && o.prix_xof === moinsChere && (
                      <span className="prix-badge">La moins chère</span>
                    )}
                  </td>
                  <td>
                    <span className="prix-fournisseur">
                      {o.url && <LogoSite nom={o.fournisseur ?? ''} adresse={o.url} logos={logosSites} />}
                      <strong>{o.fournisseur || '—'}</strong>
                    </span>
                  </td>
                  <td>
                    {typeof o.prix === 'number'
                      ? `${nombre(o.prix)} ${o.devise ?? ''}`.trim()
                      : '—'}
                  </td>
                  <td>
                    {typeof o.prix_xof === 'number'
                      ? `${nombre(o.prix_xof)} FCFA`
                      : (o.conversion_erreur || '—')}
                    {typeof o.evolution_pct === 'number' && o.evolution_pct !== 0 && (
                      <small>
                        {o.evolution_pct > 0 ? 'hausse de ' : 'baisse de '}
                        {nombre(Math.abs(o.evolution_pct))} %
                      </small>
                    )}
                    {typeof o.taux === 'number' && o.devise !== 'XOF' && (
                      <small>
                        taux {nombre(o.taux)}
                        {o.taux_date ? ` (${o.taux_date})` : ''}
                      </small>
                    )}
                  </td>
                  <td>{taxeLisible(o.taxe)}</td>
                  <td>
                    {o.stock || '—'}
                    {o.delai && <small>{o.delai}</small>}
                  </td>
                  <td>{dateLisible(o.date) || '—'}</td>
                  <td>
                    {o.url && (
                      <button
                        type="button"
                        className="documents-lien"
                        onClick={(e) => {
                          e.stopPropagation()
                          ouvrirLien(o.url)
                        }}
                      >
                        Voir
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {aOuvrir.length > 0 && (
        <div className="prix-bloc">
          <h3>Sites à ouvrir toi-même</h3>
          {aOuvrir.map((s) => (
            <div key={s.url}>
              <p className="documents-note prix-site-ligne">
                <LogoSite nom={s.site} adresse={s.url} logos={logosSites} />
                <span><strong>{s.site}</strong> refuse la lecture automatique.</span>{' '}
                <button
                  type="button"
                  className="documents-bouton"
                  onClick={() => ouvrirLien(s.url)}
                >
                  Ouvrir dans le navigateur
                </button>{' '}
                <button
                  type="button"
                  className="documents-bouton"
                  aria-expanded={vu.ouvert === s.url}
                  onClick={() => setVu((v) => ({
                    ...v, ouvert: v.ouvert === s.url ? '' : s.url, designation: mots.trim(),
                  }))}
                >
                  J’ai vu un prix
                </button>
              </p>
              {vu.ouvert === s.url && (
                <form
                  className="prix-champs"
                  onSubmit={(e) => {
                    e.preventDefault()
                    void ajouterPrixVu(s)
                  }}
                >
                  {([['designation', 'Produit'], ['prix', 'Prix'], ['url', 'Lien (facultatif)']] as const).map(
                    ([cle, libelle]) => (
                      <div className="prix-champ" key={cle}>
                        <label htmlFor={`prix-vu-${cle}`}>{libelle}</label>
                        <input
                          id={`prix-vu-${cle}`}
                          type="text"
                          value={vu[cle]}
                          onChange={(e) => setVu((v) => ({ ...v, [cle]: e.target.value }))}
                        />
                      </div>
                    ),
                  )}
                  <div className="prix-champ">
                    <label htmlFor="prix-vu-devise">Devise</label>
                    <select id="prix-vu-devise" value={vu.devise}
                      onChange={(e) => setVu((v) => ({ ...v, devise: e.target.value }))}>
                      {['EUR', 'XOF', 'USD', 'GBP', 'CNY'].map((d) => <option key={d}>{d}</option>)}
                    </select>
                  </div>
                  <div className="prix-champ">
                    <label htmlFor="prix-vu-taxe">Taxe</label>
                    <select id="prix-vu-taxe" value={vu.taxe}
                      onChange={(e) => setVu((v) => ({ ...v, taxe: e.target.value }))}>
                      <option value="ttc">TTC</option>
                      <option value="ht">HT</option>
                      <option value="inconnu">Je ne sais pas</option>
                    </select>
                  </div>
                  <button type="submit" className="documents-bouton principal">Ajouter</button>
                </form>
              )}
            </div>
          ))}
        </div>
      )}
      {cherche && sitesLus.noms.length > 0 && sitesLus.total > sitesLus.noms.length && (
        <p className="documents-note">
          Sites choisis pour ce produit ({sitesLus.noms.length} sur {sitesLus.total}) :{' '}
          {sitesLus.noms.join(', ')}.
        </p>
      )}
      {aContacter.length > 0 && (
        <div className="prix-bloc">
          <h3>À contacter pour un devis</h3>
          {aContacter.map((s) => (
            <p className="documents-note prix-site-ligne" key={s.url}>
              <LogoSite nom={s.site} adresse={s.url} logos={logosSites} />
              <strong>{s.site}</strong>{' '}
              <button type="button" className="documents-bouton" onClick={() => ouvrirLien(s.url)}>
                Ouvrir le site de {s.site}
              </button>
            </p>
          ))}
        </div>
      )}
      {erreursSites.map((e) => (
        <p className="documents-alerte" role="status" key={`${e.site}-${e.erreur}`}>
          {e.site} : {e.erreur}
        </p>
      ))}

      {offre && (
        <div className="prix-bloc">
          <h3>{offre.designation}</h3>
          <p className="documents-note">Visible par toi seul.</p>
          <div className="prix-champs">
            <div className="prix-champ">
              <label htmlFor="prix-quantite">Quantité</label>
              <input
                id="prix-quantite"
                type="number"
                min={1}
                value={quantite}
                onChange={(e) => setQuantite(e.target.value)}
              />
            </div>
            {champNombre('prix-transport', 'Transport (FCFA)', transport, setTransport)}
            {champNombre('prix-douane', 'Douane %', douane, setDouane)}
            {champNombre('prix-marge', 'Marge %', marge, setMarge)}
            <div className="prix-champ">
              <label htmlFor="prix-categorie">Catégorie (facultatif)</label>
              <input
                id="prix-categorie"
                type="text"
                list="prix-categories"
                value={categorie}
                onChange={(e) => changerCategorie(e.target.value)}
              />
              <datalist id="prix-categories">
                {(reglages.marges_categories ?? []).map((m) => (
                  <option key={m.categorie} value={m.categorie} />
                ))}
              </datalist>
            </div>
            {champNombre('prix-tva', 'TVA achat %', tvaAchat, setTvaAchat)}
          </div>

          {offre.taxe !== 'ht' && offre.taxe !== 'ttc' && (
            <fieldset className="prix-taxe">
              <legend>Ce prix est HT ou TTC ?</legend>
              {(['ht', 'ttc'] as const).map((t) => (
                <label key={t}>
                  <input
                    type="radio"
                    name="prix-taxe"
                    value={t}
                    checked={taxeChoisie === t}
                    onChange={() => setTaxeChoisie(t)}
                  />{' '}
                  {t.toUpperCase()}
                </label>
              ))}
              {!taxeChoisie && (
                <p className="documents-note">
                  Choisis HT ou TTC pour calculer le prix de vente.
                </p>
              )}
            </fieldset>
          )}

          {calcul?.erreur && (
            <p className="documents-alerte" role="alert">{String(calcul.erreur)}</p>
          )}
          {venteHt !== null && (
            <p className="prix-vente" role="status">
              Prix de vente HT : {nombre(venteHt)} FCFA
            </p>
          )}
          {Array.isArray(calcul?.etapes) && calcul.etapes.length > 0 && (
            <ul className="prix-etapes">
              {calcul.etapes.map((etape: string) => (
                <li key={etape}>{etape}</li>
              ))}
            </ul>
          )}
          {(calcul?.avertissements ?? []).map((a: string) => (
            <p className="documents-alerte" role="status" key={a}>{a}</p>
          ))}

          <div className="prix-actions">
            <button
              type="button"
              className="documents-bouton principal"
              disabled={venteHt === null || !quantiteValide || ajoutOccupe}
              onClick={() => void ajouterAuDevis()}
            >
              Ajouter au devis
            </button>
            <button
              type="button"
              className="documents-bouton"
              onClick={() => void voirHistorique()}
            >
              Historique des prix
            </button>
            <button
              type="button"
              className="documents-bouton"
              onClick={preparerMessage}
            >
              Écrire au fournisseur
            </button>
          </div>

          {texteFournisseur && (
            <div className="prix-message">
              <label htmlFor="prix-message-fournisseur">
                Message à copier (rien n’est envoyé)
              </label>
              <textarea
                id="prix-message-fournisseur"
                ref={zoneTexte}
                rows={5}
                value={texteFournisseur}
                onChange={(e) => setTexteFournisseur(e.target.value)}
              />
              <button
                type="button"
                className="documents-bouton"
                onClick={() => void copier()}
              >
                Copier
              </button>
            </div>
          )}

          {historique !== null && (
            <div className="prix-historique">
              <h3>Historique des prix</h3>
              {historique.length === 0 ? (
                <p className="documents-note">
                  Aucun prix gardé pour ce produit pour le moment.
                </p>
              ) : (
                <div className="prix-table-zone">
                  <table className="prix-table">
                    <thead>
                      <tr>
                        <th>Date</th>
                        <th>Fournisseur</th>
                        <th>Prix</th>
                        <th>Évolution</th>
                        <th aria-label="Actions" />
                      </tr>
                    </thead>
                    <tbody>
                      {historique.map((o, i) => (
                        <tr key={o.id ?? i}>
                          <td>{dateLisible(o.date) || '—'}</td>
                          <td>{o.fournisseur || '—'}</td>
                          <td>
                            {typeof o.prix === 'number'
                              ? `${nombre(o.prix)} ${o.devise ?? ''}`.trim()
                              : '—'}{' '}
                            {taxeLisible(o.taxe)}
                            {o.a_reverifier && <small>à revérifier</small>}
                            {(o.a_verifier || o.lu_par === 'sam') && (
                              <small>à vérifier</small>
                            )}
                          </td>
                          <td>
                            {typeof o.evolution_pct === 'number'
                              ? `${o.evolution_pct > 0 ? '+' : ''}` +
                                `${nombre(o.evolution_pct)} % ` +
                                (o.evolution_pct > 0
                                  ? '(hausse)'
                                  : o.evolution_pct < 0
                                    ? '(baisse)'
                                    : '(stable)')
                              : '—'}
                          </td>
                          <td>
                            {o.id && (confirmationOublier === o.id ? (
                              <>
                                Oublier ce prix ?{' '}
                                <button
                                  type="button"
                                  className="documents-lien"
                                  onClick={() => void oublier(o.id as string)}
                                >
                                  Oui
                                </button>{' '}
                                <button
                                  type="button"
                                  className="documents-lien"
                                  onClick={() => setConfirmationOublier('')}
                                >
                                  Non
                                </button>
                              </>
                            ) : (
                              <button
                                type="button"
                                className="documents-lien"
                                onClick={() => setConfirmationOublier(o.id as string)}
                              >
                                Oublier
                              </button>
                            ))}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
