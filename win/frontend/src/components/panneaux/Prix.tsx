// Lot 18-9, refait au lot 19-56 : chercher chez les fournisseurs réglés
// (Paramètres > Documents > Fournisseurs), comparer, calculer, ajouter au
// devis. Les offres à gauche, le prix de vente à droite ; écran étroit : le
// calcul s'ouvre sous l'offre choisie.
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { app } from '../../wails'
import { LogoSite, useLogosSites } from './LogoSite'
import PrixCalcul, { type LigneDevisPrix, type SaisiesCalcul } from './PrixCalcul'
import { dateLisible, montant, nombre, saisir, type ReglagesPrix } from './prixFormat'
import {
  ajouterOffres, lancerRecherche, prixOutil, recherchesRecentes, useRecherche, type Offre, type SiteLu,
} from './prixRecherche'
import './prix.css'

export type { LigneDevisPrix }

interface Props {
  surAjouterDevis: (ligne: LigneDevisPrix) => void
  // Id du brouillon de devis ouvert dans l'édition, sinon ''.
  brouillonDevisId: string
}

const cleOffre = (o: Offre) => [o.fournisseur, o.url, o.designation, o.date?.slice(0, 10)].join('|')

const ouvrirLien = (url?: string) => {
  if (!url) return
  if (typeof app.OuvrirLien === 'function') void app.OuvrirLien(url)
  else window.open(url, '_blank', 'noopener')
}

const VU_VIDE = { site: '', url: '', designation: '', prix: '', devise: 'XOF', taxe: 'inconnu' }
const LARGEUR_DEUX_COLONNES = 780

export default function Prix({ surAjouterDevis, brouillonDevisId }: Props) {
  const recherche = useRecherche()
  const { occupe, faite, offres, sites, contacter, erreur } = recherche
  const [mots, setMots] = useState(recherche.mots)
  const [avertissements, setAvertissements] = useState<string[]>([])
  const [nombreSites, setNombreSites] = useState<number | null>(null)
  const [reglages, setReglages] = useState<ReglagesPrix>({})
  const [choisie, setChoisie] = useState('')
  const [saisies, setSaisies] = useState<SaisiesCalcul>({ quantite: '1', transport: '', douane: '' })
  const [vu, setVu] = useState(VU_VIDE)
  const [erreurVu, setErreurVu] = useState('')
  const [etroit, setEtroit] = useState(false)
  const cadre = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    if (!cadre.current || typeof ResizeObserver === 'undefined') return
    const observateur = new ResizeObserver(([e]) => {
      // Volet caché : largeur 0, on garde la disposition.
      if (e && e.contentRect.width > 0) setEtroit(e.contentRect.width < LARGEUR_DEUX_COLONNES)
    })
    observateur.observe(cadre.current)
    return () => observateur.disconnect()
  }, [])

  // Réglages relus à chaque recherche : ils ont pu changer entre-temps.
  useEffect(() => {
    let vivant = true
    void prixOutil('fournisseurs-lire', {}).then((r) => {
      if (!vivant || r.erreur) return
      setNombreSites(Array.isArray(r.sites) ? r.sites.length : 0)
      setReglages((r.reglages ?? {}) as ReglagesPrix)
      setAvertissements(Array.isArray(r.avertissements) ? r.avertissements : [])
    }).catch(() => undefined)
    return () => { vivant = false }
  }, [recherche.mots])

  const chercher = (demande: string) => {
    setMots(demande)
    setChoisie('')
    setVu(VU_VIDE)
    void lancerRecherche(demande)
  }

  // Prix déjà vus : seulement chez ceux qui n'ont pas redonné de prix.
  const frais = new Set(offres.map((o) => o.fournisseur))
  const anciennes = recherche.anciennes.filter((o) => !frais.has(o.fournisseur))
  const exactes = offres.filter((o) => o.exacte !== false)
  const proches = offres.filter((o) => o.exacte === false)
  const offre = [...offres, ...anciennes].find((o) => cleOffre(o) === choisie)
  const logos = useLogosSites(
    [...sites, ...contacter, ...anciennes.map((o) => ({ url: o.url ?? '' }))].map((s) => s.url)
      .concat(offres.map((o) => o.url ?? '')),
    occupe || faite)

  const repondus = sites.filter((s) => s.etat !== 'attente').length
  const sansPrix = sites.filter((s) => s.etat !== 'attente' && s.etat !== 'prix')
  const chiffrees = exactes.filter((o) => typeof o.prix_xof === 'number')
  const taxes = new Set(chiffrees.map((o) => o.taxe))
  // « La moins chère » seulement entre prix comparables (même taxe connue).
  const comparables = taxes.size === 1 && (taxes.has('ht') || taxes.has('ttc')) && chiffrees.length === exactes.length
  const plusBas = !occupe && chiffrees.length > 1 && taxes.size === 1
    ? Math.min(...chiffrees.map((o) => o.prix_xof as number)) : null

  const envoyerVu = async (e: FormEvent) => {
    e.preventDefault()
    const prix = saisir(vu.prix)
    if (typeof prix !== 'number' || prix <= 0 || !vu.designation.trim()) {
      setErreurVu('Indique le produit et un prix valable.')
      return
    }
    setErreurVu('')
    const r = await prixOutil('noter', {
      offres: [{
        designation: vu.designation.trim(), fournisseur: vu.site, url: vu.url,
        prix, devise: vu.devise, taxe: vu.taxe, lu_par: 'utilisateur',
      }],
    }).catch(() => ({}) as Record<string, any>)
    if (r.erreur || !Array.isArray(r.offres)) {
      setErreurVu(String(r.erreur ?? "Le prix n'a pas pu être ajouté."))
      return
    }
    ajouterOffres(r.offres)
    setVu(VU_VIDE)
  }

  const calcul = offre && (
    <PrixCalcul
      key={cleOffre(offre)} offre={offre} reglages={reglages} brouillonDevisId={brouillonDevisId}
      logos={logos} saisies={saisies} surSaisies={setSaisies} surAjouterDevis={surAjouterDevis}
    />
  )

  const ligne = (o: Offre, i: number, ancienne = false) => {
    const cle = cleOffre(o)
    const actif = cle === choisie
    const autreDevise = o.devise !== 'XOF' && typeof o.prix === 'number' && typeof o.prix_xof === 'number'
    return (
      <li key={`${cle}-${i}`} className={actif ? 'pv-offre choisie' : 'pv-offre'}>
        <div className="pv-offre-ligne">
          <label>
            <input
              type="radio" name="prix-offre" aria-label={`Choisir ${o.designation}`}
              checked={actif} onChange={() => setChoisie(cle)}
            />
            <LogoSite nom={o.fournisseur ?? ''} adresse={o.url ?? ''} logos={logos} />
            <span className="pv-offre-nom">
              <strong>{o.designation}</strong>
              <small>
                <b>{o.fournisseur || 'Fournisseur inconnu'}</b>
                {[
                  o.marque, o.reference, o.stock, o.delai,
                  ancienne ? `vu le ${dateLisible(o.date)}` : '',
                  o.a_verifier || o.lu_par === 'sam' ? 'à vérifier' : '',
                ].filter(Boolean).map((t) => ` · ${t}`).join('')}
              </small>
            </span>
            <span className="pv-offre-prix">
              <strong>{o.a_partir_de && typeof o.prix === 'number' ? 'dès ' : ''}{montant(o)}</strong>
              <small>
                {[
                  typeof o.prix !== 'number' ? '' : o.taxe === 'ht' ? 'HT' : o.taxe === 'ttc' ? 'TTC' : 'HT ou TTC ?',
                  autreDevise ? `${nombre(o.prix)} ${o.devise}` : '',
                  o.conversion_erreur ?? '',
                  typeof o.evolution_pct === 'number' && o.evolution_pct !== 0
                    ? `${o.evolution_pct > 0 ? 'hausse' : 'baisse'} de ${nombre(Math.abs(o.evolution_pct))} %` : '',
                ].filter(Boolean).join(' · ')}
              </small>
              {!ancienne && o.exacte !== false && plusBas !== null && o.prix_xof === plusBas && (
                <em>{comparables ? 'La moins chère' : 'Prix affiché le plus bas'}</em>
              )}
            </span>
          </label>
          {o.url && (
            <button type="button" className="documents-lien" aria-label={`Voir ${o.designation} sur le site`} onClick={() => ouvrirLien(o.url)}>
              Voir
            </button>
          )}
        </div>
        {etroit && actif && calcul}
      </li>
    )
  }

  const ligneSite = (s: SiteLu) => (
    <li key={s.site}>
      <LogoSite nom={s.site} adresse={s.url} logos={logos} />
      <span><strong>{s.site}</strong><small>{s.raison}</small></span>
      {s.url && (
        <>
          <button type="button" className="documents-lien" aria-label={`Ouvrir ${s.site}`} onClick={() => ouvrirLien(s.url)}>Ouvrir</button>
          <button
            type="button" className="documents-lien" aria-expanded={vu.site === s.site}
            onClick={() => {
              setErreurVu('')
              setVu(vu.site === s.site ? VU_VIDE : {
                ...VU_VIDE, site: s.site, url: s.url, designation: recherche.mots,
                ...(/^https:\/\/[^/]+\.(fr|eu|de|be|es|it)(\/|$)/.test(s.url) ? { devise: 'EUR', taxe: 'ttc' } : {}),
              })
            }}
          >
            J’ai vu un prix
          </button>
        </>
      )}
      {vu.site === s.site && (
        <form className="pv-champs pv-vu" onSubmit={(e) => void envoyerVu(e)}>
          {([['designation', 'Produit'], ['prix', 'Prix']] as const).map(([cle, libelle]) => (
            <div className="pv-champ" key={cle}>
              <label htmlFor={`prix-vu-${cle}`}>{libelle}</label>
              <input
                id={`prix-vu-${cle}`} type="text" value={vu[cle]}
                onChange={(e) => setVu((v) => ({ ...v, [cle]: e.target.value }))}
              />
            </div>
          ))}
          <div className="pv-champ">
            <label htmlFor="prix-vu-devise">Devise</label>
            <select id="prix-vu-devise" value={vu.devise} onChange={(e) => setVu((v) => ({ ...v, devise: e.target.value }))}>
              {['XOF', 'EUR', 'USD', 'GBP', 'CNY'].map((d) => <option key={d}>{d}</option>)}
            </select>
          </div>
          <div className="pv-champ">
            <label htmlFor="prix-vu-taxe">Taxe</label>
            <select id="prix-vu-taxe" value={vu.taxe} onChange={(e) => setVu((v) => ({ ...v, taxe: e.target.value }))}>
              <option value="inconnu">Je ne sais pas</option>
              <option value="ttc">TTC</option>
              <option value="ht">HT</option>
            </select>
          </div>
          {erreurVu && <p className="pv-alerte" role="alert">{erreurVu}</p>}
          <button type="submit" className="documents-bouton principal">Ajouter</button>
        </form>
      )}
    </li>
  )

  const recentes = recherchesRecentes().filter((m) => m !== recherche.mots)

  return (
    <div className="pv">
      <div className="pv-cadre" ref={cadre}>
        <h2>Prix</h2>
        <form className="pv-recherche" role="search" onSubmit={(e) => { e.preventDefault(); chercher(mots) }}>
          <label className="pv-cache" htmlFor="prix-mots">Produit cherché</label>
          <input
            id="prix-mots" type="search" autoComplete="off" value={mots}
            placeholder="Cherche un produit : onduleur 10 kVA, switch 24 ports PoE…"
            onChange={(e) => setMots(e.target.value)}
          />
          <button type="submit" className="documents-bouton principal">Chercher</button>
        </form>
        {recentes.length > 0 && (
          <p className="pv-recentes">
            <span>Déjà cherchés :</span>
            {recentes.map((m) => <button type="button" key={m} onClick={() => chercher(m)}>{m}</button>)}
          </p>
        )}
        {avertissements.map((a) => <p className="pv-alerte" role="alert" key={a}>{a}</p>)}
        {nombreSites === 0 && (
          <p className="pv-note" role="status">
            Aucun fournisseur réglé. Ajoute-les dans Paramètres &gt; Documents &gt; Fournisseurs.
          </p>
        )}
        {erreur && <p className="pv-alerte" role="alert">{erreur}</p>}

        {(occupe || faite) && (
          <div className={etroit ? 'pv-colonnes etroit' : 'pv-colonnes'}>
            <div className="pv-gauche">
              <div className="pv-etat" role="status">
                <strong>{offres.length === 0 && !occupe ? 'Aucun prix trouvé' : `${offres.length} offre${offres.length > 1 ? 's' : ''}`}</strong>
                <span>
                  {occupe
                    ? sites.length ? `${repondus} site${repondus > 1 ? 's' : ''} sur ${sites.length}…` : 'Recherche…'
                    : [
                      sites.length && recherche.total > sites.length ? `${sites.length} sites choisis sur ${recherche.total}` : '',
                      dateLisible(recherche.date),
                    ].filter(Boolean).join(' · ')}
                </span>
              </div>
              {occupe && <progress className="pv-avance" aria-label="Sites lus" max={sites.length || 1} value={repondus} />}
              {taxes.size > 1 && !occupe && (
                <p className="pv-note">Certains prix sont HT, d’autres TTC ou non précisés : vérifie avant de comparer.</p>
              )}
              {exactes.length > 0 && <ul className="pv-offres" aria-label="Offres">{exactes.map((o, i) => ligne(o, i))}</ul>}
              {proches.length > 0 && (
                <>
                  <h3>Proches de ta demande</h3>
                  <ul className="pv-offres" aria-label="Offres proches">{proches.map((o, i) => ligne(o, i))}</ul>
                </>
              )}
              {anciennes.length > 0 && (
                <>
                  <h3>Déjà vus avant</h3>
                  <ul className="pv-offres" aria-label="Prix déjà vus">{anciennes.map((o, i) => ligne(o, i, true))}</ul>
                </>
              )}
              {sansPrix.length > 0 && (
                <>
                  <h3>Sites sans prix</h3>
                  <ul className="pv-sites">{sansPrix.map(ligneSite)}</ul>
                </>
              )}
              {contacter.length > 0 && (
                <>
                  <h3>À contacter pour un devis</h3>
                  <ul className="pv-contacts">
                    {contacter.map((s) => (
                      <li key={s.url}>
                        <button type="button" aria-label={`Ouvrir le site de ${s.site}`} onClick={() => ouvrirLien(s.url)}>
                          <LogoSite nom={s.site} adresse={s.url} logos={logos} />
                          {s.site}
                        </button>
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </div>
            {!etroit && (
              <aside className="pv-droite">
                {calcul ?? <p className="pv-vide">Choisis une offre pour calculer ton prix de vente.</p>}
              </aside>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
