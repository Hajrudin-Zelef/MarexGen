// Lot 19-51 : le bloc sobre des agents dans la discussion — une ligne
// par agent (nom, état, temps), clic pour ouvrir le titre, le résumé
// et ses sources, boutons pendant le travail. Le temps avance seconde
// par seconde à l'écran seulement : aucun événement par seconde, et
// le minuteur s'arrête dès que le groupe a fini (aucune animation qui
// tourne sans fin d'état).
import { memo, useEffect, useState } from 'react'
import {
  LIBELLES_ETAT_AGENT, blocEnCours, dureeAffichee, formaterDuree,
  type BlocAgents as BlocAgentsDonnees, type LigneAgent,
} from '../agents'
import { app } from '../wails'
import './agents.css'

interface Props {
  bloc: BlocAgentsDonnees
  surRepondreMaintenant?: (groupeId: string) => void
  surArreter?: (groupeId: string) => void
}

function Ligne({ ligne, bloc, maintenant }: {
  ligne: LigneAgent
  bloc: BlocAgentsDonnees
  maintenant: number
}) {
  const [ouvert, setOuvert] = useState(false)
  const detailId = `agents-${bloc.groupe_id}-${ligne.cle}`
  const aDetail = Boolean(ligne.titre || ligne.resume || ligne.raison || ligne.sources.length > 0)
  return (
    <li className="agents-ligne">
      <button
        type="button"
        className="agents-ligne-bouton"
        aria-expanded={aDetail ? ouvert : undefined}
        aria-controls={aDetail ? detailId : undefined}
        onClick={() => aDetail && setOuvert((o) => !o)}
      >
        <span className={`agents-point agents-point-${ligne.etat}`} aria-hidden="true" />
        <span className="agents-nom">{ligne.nom}</span>
        <span className="agents-etat">{LIBELLES_ETAT_AGENT[ligne.etat]}</span>
        <span className="agents-temps">{formaterDuree(dureeAffichee(ligne, bloc, maintenant))}</span>
        {aDetail && <span className="agents-chevron" aria-hidden="true">{ouvert ? '▾' : '▸'}</span>}
      </button>
      {aDetail && ouvert && (
        <div className="agents-detail" id={detailId}>
          {ligne.titre && <p className="agents-detail-titre">{ligne.titre}</p>}
          {ligne.resume && <p className="agents-resume">{ligne.resume}</p>}
          {ligne.raison && <p className="agents-raison">{ligne.raison}</p>}
          {ligne.sources.length > 0 && (
            <div className="agents-sources" aria-label={`Sources de ${ligne.nom}`}>
              <span>Sources</span>
              {ligne.sources.map((source, i) => {
                const texte = source.date ? `${source.titre} · ${source.date}` : source.titre
                return /^https?:\/\//i.test(source.url) ? (
                  <button
                    key={i}
                    type="button"
                    className="source-pastille"
                    title={`${source.titre}\n${source.url}`}
                    onClick={() => void app.OuvrirLien(source.url)}
                  >
                    <span className="source-domaine">{texte}</span>
                  </button>
                ) : (
                  <span key={i} className="source-pastille" title={source.titre}>
                    <span className="source-domaine">{texte}</span>
                  </span>
                )
              })}
            </div>
          )}
        </div>
      )}
    </li>
  )
}

const BlocAgents = memo(function BlocAgents({ bloc, surRepondreMaintenant, surArreter }: Props) {
  const enCours = blocEnCours(bloc)
  const [maintenant, setMaintenant] = useState(() => Date.now())
  useEffect(() => {
    if (!enCours) return
    setMaintenant(Date.now())
    const minuteur = window.setInterval(() => setMaintenant(Date.now()), 1000)
    return () => window.clearInterval(minuteur)
  }, [enCours])
  return (
    <section className="bloc-agents" aria-label={bloc.titre ? `Agents : ${bloc.titre}` : 'Agents'}>
      {bloc.titre && <p className="agents-titre">{bloc.titre}</p>}
      <ul className="agents-lignes">
        {bloc.lignes.map((ligne) => (
          <Ligne key={ligne.cle} ligne={ligne} bloc={bloc} maintenant={maintenant} />
        ))}
      </ul>
      {bloc.ligne_forfait && <p className="agents-forfait">{bloc.ligne_forfait}</p>}
      {bloc.etat === 'arrete' && <p className="agents-arretes" role="status">Agents arrêtés</p>}
      {enCours && (
        <div className="agents-boutons">
          <button type="button" onClick={() => surRepondreMaintenant?.(bloc.groupe_id)}>
            Répondre maintenant
          </button>
          <button type="button" onClick={() => surArreter?.(bloc.groupe_id)}>
            Arrêter
          </button>
        </div>
      )}
    </section>
  )
})

export default BlocAgents
