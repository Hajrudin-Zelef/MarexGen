// Lot 18-5 B : onglet Contrats — une ligne par contrat, avenants
// rangés dessous, visites et échéances vivantes. Le contrat signé ne
// change jamais : les clics écrivent dans le suivi, à côté.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { app } from '../../wails'
import { signalerAgenda } from '../../agenda'

export interface VisiteContrat {
  id: string
  date: string
  date_prevue: string
  site: string
  periode: string
  a_programmer: boolean
  etat: string
  fiche: string
  brouillon_id: string
  rdv_id: string
  rdv_date?: string
}

export interface ContratSuivi {
  id: string
  numero: string
  type: string
  type_libelle: string
  client: string
  debut: string
  fin: string
  preavis_limite: string
  montant_ttc: number
  reste_a_payer: number
  etat: string
  etat_base: string
  etat_libelle: string
  question_renouvellement: boolean
  resilie_le: string
  prochaine_visite: VisiteContrat | null
  prochaine_echeance: { date: string; montant: number } | null
  echeances_en_retard: number
  a_faire_bientot: boolean
  chemin_json: string
  avenants: Array<{
    numero: string
    etat_libelle: string
    chemin_json: string
  }>
  visites: VisiteContrat[]
  echeances: Array<{
    id: string
    numero: number
    date: string
    montant: number
    payee_le: string
    en_retard: boolean
  }>
  releves: Array<{
    id: string
    date: string
    copies: number
    forfait: number
    report_avant: number
    depassement: number
    devis_brouillon_id: string
    devis?: string
    formats?: string[]
    compteurs: Array<{ compteur: string; copies: number | null }>
  }>
}

const ETATS: Array<[string, string]> = [
  ['', 'Tous les états'],
  ['brouillon', 'Brouillon'],
  ['valide', 'Validé'],
  ['signe', 'Signé'],
  ['question', 'Renouvelé ou terminé ?'],
  ['termine', 'Terminé'],
  ['resilie', 'Résilié'],
]

const FORMATS: Array<[string, string]> = [
  ['noir_a4', 'Noir A4'],
  ['couleur_a4', 'Couleur A4'],
  ['noir_a3', 'Noir A3'],
  ['couleur_a3', 'Couleur A3'],
]

function dateFr(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || '')
  if (!m) return iso || '—'
  return `${m[3]}/${m[2]}/${m[1]}`
}

function montant(n: number): string {
  return `${Math.round(n || 0).toLocaleString('fr-FR')} F CFA`
}

function aujourdhui(): string {
  const d = new Date()
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`
}

export default function Contrats({
  visible,
  surOuvrir,
  surAvenant,
  surNouveau,
  surBrouillon,
  surMettreAgenda,
}: {
  visible: boolean
  surOuvrir: (cheminJson: string) => void
  surAvenant: (cheminJson: string) => void
  surNouveau: (type: string, donnees: Record<string, unknown>) => void
  surBrouillon: (brouillonId: string) => void
  surMettreAgenda: (visite: Record<string, unknown>) => void
}) {
  const [contrats, setContrats] = useState<ContratSuivi[]>([])
  const [clients, setClients] = useState<string[]>([])
  const [avertissements, setAvertissements] = useState<string[]>([])
  const [filtreClient, setFiltreClient] = useState('')
  const [filtreEtat, setFiltreEtat] = useState('')
  const [bientot, setBientot] = useState(false)
  const [ouvert, setOuvert] = useState('')
  const [message, setMessage] = useState('')
  const [occupe, setOccupe] = useState(false)
  const [dates, setDates] = useState<Record<string, string>>({})
  const [repartitions, setRepartitions] =
    useState<Record<string, Record<string, string>>>({})
  const [aReporter, setAReporter] = useState('')
  const demande = useRef(0)

  const charger = useCallback(async () => {
    const numero = ++demande.current
    const rep = await app.DocumentsOutil('contrats-lister', {})
    if (numero !== demande.current) return // réponse tardive ignorée
    if (rep.erreur) {
      setMessage(String(rep.erreur))
      return
    }
    setContrats((rep.contrats as ContratSuivi[]) ?? [])
    setClients((rep.clients as string[]) ?? [])
    setAvertissements((rep.avertissements as string[]) ?? [])
  }, [])

  useEffect(() => {
    if (visible) void charger()
  }, [visible, charger])

  const affiches = useMemo(
    () =>
      contrats.filter(
        (c) =>
          (!filtreClient || c.client === filtreClient) &&
          (!filtreEtat || c.etat === filtreEtat) &&
          (!bientot || c.a_faire_bientot),
      ),
    [contrats, filtreClient, filtreEtat, bientot],
  )

  async function action(donnees: Record<string, unknown>, dit: string) {
    setOccupe(true)
    const rep = await app.DocumentsOutil('contrats-action', donnees)
    setOccupe(false)
    if (rep.erreur) {
      setMessage(String(rep.erreur))
      return
    }
    setContrats((rep.contrats as ContratSuivi[]) ?? [])
    setMessage(dit)
    signalerAgenda()
  }

  async function preparer(
    commande: string,
    donnees: Record<string, unknown>,
  ) {
    setOccupe(true)
    const rep = await app.DocumentsOutil(commande, donnees)
    setOccupe(false)
    if (rep.erreur) {
      setMessage(String(rep.erreur))
      return
    }
    if (rep.brouillon_id) surBrouillon(String(rep.brouillon_id))
    else if (rep.brouillon?.id) surBrouillon(String(rep.brouillon.id))
    else if (rep.type && rep.donnees) {
      surNouveau(String(rep.type), rep.donnees as Record<string, unknown>)
    }
  }

  function dateChoisie(cle: string): string {
    return dates[cle] || aujourdhui()
  }

  function champDate(cle: string, libelle: string) {
    return (
      <label className="contrats-date">
        {libelle}
        <input
          type="date"
          value={dateChoisie(cle)}
          onChange={(e) => setDates((d) => ({ ...d, [cle]: e.target.value }))}
        />
      </label>
    )
  }

  return (
    <div className="documents-liste contrats-volet">
      <div className="documents-filtres" aria-label="Filtres des contrats">
        <label>
          Client{' '}
          <select
            value={filtreClient}
            onChange={(e) => setFiltreClient(e.target.value)}
          >
            <option value="">Tous les clients</option>
            {clients.map((client) => (
              <option key={client} value={client}>
                {client}
              </option>
            ))}
          </select>
        </label>
        <label>
          État{' '}
          <select
            value={filtreEtat}
            onChange={(e) => setFiltreEtat(e.target.value)}
          >
            {ETATS.map(([valeur, nom]) => (
              <option key={valeur} value={valeur}>
                {nom}
              </option>
            ))}
          </select>
        </label>
        <label className="contrats-case">
          <input
            type="checkbox"
            checked={bientot}
            onChange={(e) => setBientot(e.target.checked)}
          />
          À faire bientôt
        </label>
        <button
          type="button"
          className="documents-bouton"
          onClick={() => void charger()}
        >
          Actualiser
        </button>
      </div>
      {avertissements.map((texte) => (
        <p key={texte} className="documents-alerte" role="alert">
          {texte}
        </p>
      ))}
      {message && (
        <p className="documents-note" role="status">
          {message}
        </p>
      )}
      {affiches.length === 0 && (
        <p className="documents-note">
          Aucun contrat ici. Crée un contrat dans Documents, puis
          reviens : il apparaîtra tout seul.
        </p>
      )}
      <ul className="documents-cartes">
        {affiches.map((contrat) => {
          const detail = ouvert === contrat.id
          // Brouillon ou contrat clos : on lit, on ne coche rien.
          const vivant =
            contrat.etat_base === 'signe' &&
            contrat.etat !== 'resilie' &&
            contrat.etat !== 'termine'
          return (
            <li key={contrat.id} className="contrats-carte">
              <div className="contrats-ligne">
                <div className="documents-carte-titre">
                  <strong>{contrat.client || 'Client à compléter'}</strong>{' '}
                  <span className="contrats-etat">{contrat.etat_libelle}</span>
                  <br />
                  <small>
                    {contrat.type_libelle} {contrat.numero} · du{' '}
                    {dateFr(contrat.debut)} au {dateFr(contrat.fin)} ·
                    préavis avant le {dateFr(contrat.preavis_limite)} ·{' '}
                    {montant(contrat.montant_ttc)} TTC
                    {contrat.reste_a_payer > 0 &&
                      ` · reste ${montant(contrat.reste_a_payer)}`}
                    <br />
                    Prochaine visite :{' '}
                    {contrat.prochaine_visite
                      ? `${dateFr(contrat.prochaine_visite.date)}${
                          contrat.prochaine_visite.site
                            ? ` (${contrat.prochaine_visite.site})`
                            : ''
                        }`
                      : '—'}{' '}
                    · Prochaine échéance :{' '}
                    {contrat.prochaine_echeance
                      ? `${dateFr(contrat.prochaine_echeance.date)} (${montant(
                          contrat.prochaine_echeance.montant,
                        )})`
                      : '—'}
                    {contrat.echeances_en_retard > 0 &&
                      ` · ${contrat.echeances_en_retard} en retard`}
                  </small>
                </div>
                <div className="documents-actions">
                  <button
                    type="button"
                    className="documents-bouton"
                    onClick={() => surOuvrir(contrat.chemin_json)}
                  >
                    Ouvrir
                  </button>
                  <button
                    type="button"
                    className="documents-bouton"
                    aria-expanded={detail}
                    onClick={() => setOuvert(detail ? '' : contrat.id)}
                  >
                    {detail ? 'Masquer' : 'Détail'}
                  </button>
                </div>
              </div>

              {contrat.question_renouvellement && (
                <p className="contrats-question" role="status">
                  Ce contrat est arrivé à sa fin. Renouvelé ou terminé ?{' '}
                  <button
                    type="button"
                    className="documents-bouton principal"
                    disabled={occupe}
                    onClick={() =>
                      void action(
                        { action: 'renouveler', contrat_id: contrat.id },
                        'Contrat renouvelé pour un an.',
                      )
                    }
                  >
                    Renouvelé
                  </button>{' '}
                  <button
                    type="button"
                    className="documents-bouton"
                    disabled={occupe}
                    onClick={() =>
                      void action(
                        { action: 'terminer', contrat_id: contrat.id },
                        'Contrat terminé.',
                      )
                    }
                  >
                    Terminé
                  </button>
                </p>
              )}

              {detail && (
                <div className="contrats-detail">
                  <div className="documents-actions">
                    {contrat.etat_base !== 'brouillon' && (
                      <button
                        type="button"
                        className="documents-bouton"
                        onClick={() => surAvenant(contrat.chemin_json)}
                      >
                        Créer un avenant
                      </button>
                    )}
                    <button
                      type="button"
                      className="documents-bouton"
                      disabled={occupe}
                      onClick={() =>
                        void preparer('contrats-preparer-planning', {
                          contrat_id: contrat.id,
                        })
                      }
                    >
                      Faire le planning
                    </button>
                    {contrat.type === 'contrat_location' && (
                      <button
                        type="button"
                        className="documents-bouton"
                        disabled={occupe}
                        onClick={() =>
                          void preparer('contrats-preparer-releve', {
                            contrat_id: contrat.id,
                          })
                        }
                      >
                        Faire un relevé
                      </button>
                    )}
                    {vivant && (
                      <>
                        {champDate(`resilier-${contrat.id}`, 'Résilier le')}
                        <button
                          type="button"
                          className="documents-bouton"
                          disabled={occupe}
                          onClick={() =>
                            void action(
                              {
                                action: 'resilier',
                                contrat_id: contrat.id,
                                date: dateChoisie(`resilier-${contrat.id}`),
                              },
                              'Contrat résilié. Le contrat signé ne change pas.',
                            )
                          }
                        >
                          Résilier
                        </button>
                      </>
                    )}
                    {contrat.etat === 'resilie' && (
                      <button
                        type="button"
                        className="documents-bouton"
                        disabled={occupe}
                        onClick={() =>
                          void action(
                            {
                              action: 'resiliation-annuler',
                              contrat_id: contrat.id,
                            },
                            'Résiliation annulée.',
                          )
                        }
                      >
                        Annuler la résiliation
                      </button>
                    )}
                  </div>

                  {contrat.avenants.length > 0 && (
                    <>
                      <h4>Avenants</h4>
                      <ul className="contrats-sous-liste">
                        {contrat.avenants.map((avenant) => (
                          <li key={avenant.numero}>
                            {avenant.numero} — {avenant.etat_libelle}{' '}
                            <button
                              type="button"
                              className="documents-lien"
                              onClick={() => surOuvrir(avenant.chemin_json)}
                            >
                              Ouvrir
                            </button>
                          </li>
                        ))}
                      </ul>
                    </>
                  )}

                  <h4>Visites</h4>
                  {contrat.visites.length === 0 && (
                    <p className="documents-note">Aucune visite prévue.</p>
                  )}
                  <ul className="contrats-sous-liste">
                    {contrat.visites.map((visite) => (
                      <li key={visite.id}>
                        <span>
                          {dateFr(visite.date)}
                          {visite.periode && ` (${visite.periode})`}
                          {visite.site && ` — ${visite.site}`}
                          {visite.a_programmer && ' · à programmer'}
                          {visite.etat === 'faite' && ' · faite'}
                          {visite.etat === 'reportee' &&
                            ` · reportée (prévue le ${dateFr(
                              visite.date_prevue,
                            )})`}
                          {visite.rdv_id &&
                            ` · dans l’agenda le ${dateFr(
                              visite.rdv_date || visite.date,
                            )}`}
                        </span>
                        <span className="documents-actions">
                          {vivant && !visite.rdv_id && visite.etat !== 'faite' && (
                            <button
                              type="button"
                              className="documents-bouton"
                              onClick={() =>
                                surMettreAgenda({
                                  contrat_id: contrat.id,
                                  visite_id: visite.id,
                                  titre: `Visite de contrat ${contrat.numero}`,
                                  client: contrat.client,
                                  lieu: visite.site,
                                  date: visite.date,
                                  // Une fiche d'intervention suit la visite.
                                  type_rdv: 'intervention',
                                })
                              }
                            >
                              Mettre dans l’agenda
                            </button>
                          )}
                          {vivant && visite.etat !== 'faite' && (
                            <button
                              type="button"
                              className="documents-bouton"
                              disabled={occupe}
                              onClick={() =>
                                void preparer('contrats-preparer-fiche', {
                                  contrat_id: contrat.id,
                                  visite_id: visite.id,
                                })
                              }
                            >
                              Préparer la fiche
                            </button>
                          )}
                          {visite.fiche && (
                            <button
                              type="button"
                              className="documents-bouton"
                              onClick={() => surOuvrir(visite.fiche)}
                            >
                              Voir la fiche
                            </button>
                          )}
                          {!vivant ? null : visite.etat !== 'faite' ? (
                            <>
                              <button
                                type="button"
                                className="documents-bouton"
                                disabled={occupe}
                                onClick={() =>
                                  void action(
                                    {
                                      action: 'visite-faite',
                                      contrat_id: contrat.id,
                                      visite_id: visite.id,
                                    },
                                    'Visite marquée faite.',
                                  )
                                }
                              >
                                Faite
                              </button>
                              {/* Dans l'agenda, c'est le rendez-vous
                                  qu'on déplace : la visite suit. */}
                              {!visite.rdv_id && aReporter !== visite.id && (
                                <button
                                  type="button"
                                  className="documents-bouton"
                                  onClick={() => {
                                    setDates((d) => ({
                                      ...d, [`report-${visite.id}`]: visite.date,
                                    }))
                                    setAReporter(visite.id)
                                  }}
                                >
                                  Reporter
                                </button>
                              )}
                              {!visite.rdv_id && aReporter === visite.id && (
                                <>
                                  {champDate(`report-${visite.id}`, 'Reporter au')}
                                  <button
                                    type="button"
                                    className="documents-bouton"
                                    disabled={occupe}
                                    onClick={() => {
                                      setAReporter('')
                                      void action(
                                        {
                                          action: 'visite-reportee',
                                          contrat_id: contrat.id,
                                          visite_id: visite.id,
                                          nouvelle_date: dateChoisie(
                                            `report-${visite.id}`,
                                          ),
                                        },
                                        'Visite reportée.',
                                      )
                                    }}
                                  >
                                    Valider
                                  </button>
                                </>
                              )}
                            </>
                          ) : (
                            !visite.fiche && (
                              <button
                                type="button"
                                className="documents-bouton"
                                disabled={occupe}
                                onClick={() =>
                                  void action(
                                    {
                                      action: 'visite-a-faire',
                                      contrat_id: contrat.id,
                                      visite_id: visite.id,
                                    },
                                    'Visite remise à faire.',
                                  )
                                }
                              >
                                Remettre à faire
                              </button>
                            )
                          )}
                        </span>
                      </li>
                    ))}
                  </ul>

                  <h4>Échéances</h4>
                  {contrat.echeances.length === 0 && (
                    <p className="documents-note">Aucune échéance calculée.</p>
                  )}
                  <ul className="contrats-sous-liste">
                    {contrat.echeances.map((echeance) => (
                      <li key={echeance.id}>
                        <span>
                          {dateFr(echeance.date)} — {montant(echeance.montant)}
                          {echeance.payee_le &&
                            ` · payée le ${dateFr(echeance.payee_le)}`}
                          {echeance.en_retard && ' · en retard'}
                        </span>
                        <span className="documents-actions">
                          {contrat.etat_base !== 'signe' ? null : !echeance.payee_le ? (
                            <>
                              {champDate(`payee-${echeance.id}`, 'Payée le')}
                              <button
                                type="button"
                                className="documents-bouton"
                                disabled={occupe}
                                onClick={() =>
                                  void action(
                                    {
                                      action: 'payee',
                                      contrat_id: contrat.id,
                                      echeance_id: echeance.id,
                                      date: dateChoisie(
                                        `payee-${echeance.id}`,
                                      ),
                                    },
                                    'Échéance marquée payée.',
                                  )
                                }
                              >
                                Payée
                              </button>
                            </>
                          ) : (
                            <button
                              type="button"
                              className="documents-bouton"
                              disabled={occupe}
                              onClick={() =>
                                void action(
                                  {
                                    action: 'payee-annuler',
                                    contrat_id: contrat.id,
                                    echeance_id: echeance.id,
                                  },
                                  'Paiement annulé.',
                                )
                              }
                            >
                              Annuler
                            </button>
                          )}
                        </span>
                      </li>
                    ))}
                  </ul>

                  {contrat.type === 'contrat_location' && (
                    <>
                      <h4>Relevés et copies</h4>
                      {contrat.releves.length === 0 && (
                        <p className="documents-note">
                          Aucun relevé pour ce contrat.
                        </p>
                      )}
                      <ul className="contrats-sous-liste">
                        {contrat.releves.map((releve) => {
                          const formats = FORMATS.filter(([cle]) =>
                            (releve.formats ?? []).includes(cle),
                          )
                          const repartition = repartitions[releve.id] ?? {}
                          return (
                            <li key={releve.id}>
                              <span>
                                {dateFr(releve.date)} — {releve.copies} copies,
                                forfait {releve.forfait}
                                {releve.report_avant > 0 &&
                                  ` + report ${releve.report_avant}`}
                                {releve.depassement > 0
                                  ? ` · dépassement ${releve.depassement} copies`
                                  : ' · dans le forfait'}
                              </span>
                              {releve.devis && ` · devis ${releve.devis}`}
                              {releve.depassement > 0 && !releve.devis && (
                                <span className="documents-actions">
                                  {formats.length > 1 &&
                                    formats.map(([cle, nom]) => (
                                      <label
                                        key={cle}
                                        className="contrats-date"
                                      >
                                        {nom}
                                        <input
                                          type="number"
                                          min={0}
                                          value={repartition[cle] ?? ''}
                                          onChange={(e) =>
                                            setRepartitions((r) => ({
                                              ...r,
                                              [releve.id]: {
                                                ...(r[releve.id] ?? {}),
                                                [cle]: e.target.value,
                                              },
                                            }))
                                          }
                                        />
                                      </label>
                                    ))}
                                  <button
                                    type="button"
                                    className="documents-bouton"
                                    disabled={occupe}
                                    onClick={() =>
                                      void preparer(
                                        'contrats-devis-depassement',
                                        {
                                          contrat_id: contrat.id,
                                          releve_id: releve.id,
                                          repartition: Object.fromEntries(
                                            Object.entries(repartition).map(
                                              ([cle, valeur]) => [
                                                cle,
                                                Number(valeur) || 0,
                                              ],
                                            ),
                                          ),
                                        },
                                      )
                                    }
                                  >
                                    {releve.devis_brouillon_id
                                      ? 'Ouvrir le devis'
                                      : 'Proposer un devis'}
                                  </button>
                                </span>
                              )}
                            </li>
                          )
                        })}
                      </ul>
                    </>
                  )}
                </div>
              )}
            </li>
          )
        })}
      </ul>
    </div>
  )
}
