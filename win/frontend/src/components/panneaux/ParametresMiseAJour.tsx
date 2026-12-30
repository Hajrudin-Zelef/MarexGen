// Paramètres > Mises à jour (lot 19-4) : version actuelle, nouveautés,
// Chercher maintenant, Mettre à jour (taille avant le clic), barre de
// téléchargement + Annuler, attente si SAM travaille, case « Me
// prévenir », explication si dossier de développement. Rien ne se
// télécharge ni ne s'installe sans clic ; l'état vient de Go.
import { useEffect, useState } from 'react'
import { app, souscrire, type EtatMiseAJour } from '../../wails'
import { ETAT_MAJ_VIDE, formaterTailleMAJ, lireEtatMAJ } from '../../mise-a-jour'

export default function ParametresMiseAJour() {
  const [etat, setEtat] = useState<EtatMiseAJour>(ETAT_MAJ_VIDE)
  const [cherche, setCherche] = useState(false)

  useEffect(() => {
    let vivant = true
    void lireEtatMAJ().then((e) => {
      if (vivant) setEtat(e)
    })
    // Barre de téléchargement : événements Go maj:etat, sondage
    // lent en secours (écrans sans événement).
    let desabonner: (() => void) | undefined
    try {
      desabonner = souscrire('maj:etat', (d: EtatMiseAJour) => {
        if (vivant && d) setEtat({ ...ETAT_MAJ_VIDE, ...d })
      })
    } catch {
      desabonner = undefined
    }
    const minuteur = window.setInterval(() => {
      void lireEtatMAJ().then((e) => {
        if (vivant) setEtat(e)
      })
    }, 2000)
    return () => {
      vivant = false
      desabonner?.()
      window.clearInterval(minuteur)
    }
  }, [])

  const agir = async (action: () => Promise<EtatMiseAJour>) => {
    try {
      setEtat({ ...ETAT_MAJ_VIDE, ...(await action()) })
    } catch {
      // L'état relu au prochain sondage dira la vérité.
    }
  }

  const chercher = async () => {
    setCherche(true)
    try {
      await agir(() => app.MiseAJourChercher())
    } finally {
      setCherche(false)
    }
  }

  const pourcent =
    etat.taille > 0 ? Math.min(100, Math.round((etat.recu / etat.taille) * 100)) : 0

  return (
    <section>
      <h3>Mises à jour</h3>
      <p className="parametres-note">
        Version actuelle : <strong>{etat.version_actuelle || '—'}</strong>
      </p>

      {!etat.installee && (
        <p className="parametres-note" role="status">
          MarexGen tourne depuis un dossier de développement : les mises à jour
          ne sont pas proposées ici. Sur un PC où MarexGen est installé, une
          nouvelle version se propose toute seule, sans clé USB.
        </p>
      )}
      {etat.installee && !etat.licence_ok && (
        <p className="parametres-note" role="status">
          Il te faut une licence (valable ou finie) pour mettre à jour.
        </p>
      )}

      {etat.message_a_jour && (
        <div role="status">
          <p className="parametres-note">{etat.message_a_jour}</p>
          {(etat.nouveautes_montrees ?? []).length > 0 && (
            <ul className="maj-nouveautes">
              {(etat.nouveautes_montrees ?? []).map((n) => (
                <li key={n}>{n}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      {etat.disponible && (
        <div className="fournisseur-carte">
          <p className="parametres-note">
            <strong>
              Version {etat.version_disponible} prête
              {etat.taille > 0 ? ` (${formaterTailleMAJ(etat.taille)})` : ''}
            </strong>
            {etat.complet
              ? ' — mise à jour complète (Python et navigateur compris).'
              : ' — mise à jour légère.'}
          </p>
          {etat.nouveautes.length > 0 && (
            <ul className="maj-nouveautes">
              {etat.nouveautes.map((n) => (
                <li key={n}>{n}</li>
              ))}
            </ul>
          )}
          {etat.ecartee && (
            <p className="parametres-note">
              Cette version ne s’était pas bien installée la dernière fois :
              elle n’est plus proposée toute seule. Tu peux réessayer ici.
            </p>
          )}
        </div>
      )}

      {etat.telechargement && (
        <div className="parametres-champ">
          <span className="parametres-label">
            Téléchargement… {formaterTailleMAJ(etat.recu)}
            {etat.taille > 0 ? ` sur ${formaterTailleMAJ(etat.taille)}` : ''}
          </span>
          <div
            className="maj-barre"
            role="progressbar"
            aria-valuenow={pourcent}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-label="Téléchargement de la mise à jour"
          >
            <div className="maj-barre-remplie" style={{ width: `${pourcent}%` }} />
          </div>
          <div className="fournisseur-actions">
            <button type="button" onClick={() => void agir(() => app.MiseAJourAnnuler())}>
              Annuler
            </button>
          </div>
          <p className="parametres-note">
            Annuler ne perd rien : le téléchargement reprendra où il s’est arrêté.
          </p>
        </div>
      )}

      {etat.sam_en_cours && etat.disponible && !etat.telechargement && (
        <p className="parametres-note" role="status">
          SAM est en train de travailler : la mise à jour ne le coupera pas.
          {etat.attente_sam
            ? ' Elle se fera toute seule à la fin de son travail.'
            : ''}
        </p>
      )}

      {etat.message && (
        <p className="parametres-note" role="status">
          {etat.message}
        </p>
      )}
      {etat.erreur && (
        <p className="parametres-note" role="alert">
          {etat.erreur}
        </p>
      )}

      <div className="fournisseur-actions">
        <button
          type="button"
          disabled={cherche || etat.telechargement || !etat.installee}
          onClick={() => void chercher()}
        >
          {cherche ? 'Recherche…' : 'Chercher maintenant'}
        </button>
        {etat.disponible && !etat.telechargement && (
          <button
            type="button"
            onClick={() => void agir(() => app.MiseAJourAppliquer(false))}
          >
            Mettre à jour
            {etat.taille > 0 ? ` (${formaterTailleMAJ(etat.taille)})` : ''}
          </button>
        )}
        {etat.disponible && etat.sam_en_cours && !etat.attente_sam && !etat.telechargement && (
          <button
            type="button"
            onClick={() => void agir(() => app.MiseAJourAppliquer(true))}
          >
            Attendre la fin, puis mettre à jour
          </button>
        )}
      </div>

      <div className="parametres-champ">
        <label className="maj-case">
          <input
            type="checkbox"
            checked={etat.prevenir}
            onChange={(e) => void agir(() => app.MiseAJourPrevenir(e.target.checked))}
          />{' '}
          Me prévenir quand une mise à jour est prête
        </label>
        <p className="parametres-note">
          MarexGen vérifie tout seul au démarrage, puis une fois par jour, en
          lisant un fichier public. Rien n’est téléchargé ni installé sans ton
          clic, et tes données ne bougent jamais. Si la nouvelle version ne
          démarre pas, l’ancienne revient toute seule.
        </p>
      </div>
    </section>
  )
}
