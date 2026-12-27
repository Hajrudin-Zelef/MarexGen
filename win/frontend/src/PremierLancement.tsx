// Premier lancement portable (Task 4) : création du coffre dans l'UI —
// remplace setup_coffre.py CLI pour le collègue plug-and-play. Mêmes règles :
// mots de passe non vides, au moins une clé, jamais d'écrasement (le pont
// refuse si un coffre existe). Mêmes classes CSS que Login (carte sombre).
import { useState } from 'react'
import type { FormEvent } from 'react'
import { app } from './wails'
import logo from './assets/logo-marexgen.png'
import logoSombre from './assets/logo-marexgen-sombre.png'
import { paletteAmorce, themeAmorce } from './parametres'
import { Fond } from './components/panneaux/monpc-dessins'
import { RondChargement } from './Chargement'
import { avecDelai } from './delai'

interface PremierLancementProps {
  onReussite: () => void
}

export default function PremierLancement({ onReussite }: PremierLancementProps) {
  const [motDePasse, setMotDePasse] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [motDePasseApp, setMotDePasseApp] = useState('')
  const [openrouter, setOpenrouter] = useState('')
  const [deepseek, setDeepseek] = useState('')
  const [opencodeGo, setOpencodeGo] = useState('')
  const [erreur, setErreur] = useState<string | null>(null)
  const [enCours, setEnCours] = useState(false)

  async function soumettre(evenement: FormEvent) {
    evenement.preventDefault()
    if (enCours) return
    setErreur(null)
    if (!motDePasse) {
      setErreur('Le mot de passe du coffre ne peut pas être vide.')
      return
    }
    if (motDePasse !== confirmation) {
      setErreur('Les deux mots de passe du coffre diffèrent.')
      return
    }
    if (!motDePasseApp) {
      setErreur('Le mot de passe de l’application ne peut pas être vide.')
      return
    }
    if (!openrouter.trim() && !deepseek.trim() && !opencodeGo.trim()) {
      setErreur('Colle au moins une clé API (sinon le coffre ne servirait à rien).')
      return
    }
    setEnCours(true)
    try {
      const rep = await avecDelai(app.CreerCoffre(motDePasse, motDePasseApp, {
        openrouter_api_key: openrouter.trim(),
        deepseek_api_key: deepseek.trim(),
        opencode_go_api_key: opencodeGo.trim(),
      }))
      if (rep?.nom !== 'ok') {
        setErreur(rep?.message?.trim() || 'Création refusée.')
        return
      }
      const auth = await avecDelai(app.Authentifier(motDePasse))
      if (auth?.nom === 'auth_ok') {
        onReussite()
      } else {
        setErreur(auth?.message?.trim() || 'Coffre créé, mais connexion impossible — reviens te connecter.')
      }
    } catch {
      setErreur('Création impossible : le pont ne répond pas.')
    } finally {
      setEnCours(false)
    }
  }

  const theme = themeAmorce()
  return (
    <div className="ecran-login mp-theme" data-theme={theme} data-palette={paletteAmorce()}>
      <Fond />
      <div className="carte-login">
        <img src={theme === 'sombre' ? logoSombre : logo}
             alt="Logo MarexGen" className="logo-login" />
        <h1>MarexGen</h1>
        <p className="sous-titre-login">Agent IA personnel — premier lancement</p>
        <p className="sous-titre-login">Crée ton coffre : il gardera tes clés chiffrées sur ta machine.</p>
        <form onSubmit={soumettre}>
          <label htmlFor="champ-mdp-coffre">Mot de passe du coffre</label>
          <input
            id="champ-mdp-coffre"
            type="password"
            autoComplete="new-password"
            autoFocus
            value={motDePasse}
            onChange={(e) => setMotDePasse(e.target.value)}
            disabled={enCours}
          />
          <label htmlFor="champ-mdp-confirmation">Confirmer le mot de passe</label>
          <input
            id="champ-mdp-confirmation"
            type="password"
            autoComplete="new-password"
            value={confirmation}
            onChange={(e) => setConfirmation(e.target.value)}
            disabled={enCours}
          />
          <label htmlFor="champ-mdp-app">Mot de passe de l’application</label>
          <input
            id="champ-mdp-app"
            type="password"
            autoComplete="new-password"
            value={motDePasseApp}
            onChange={(e) => setMotDePasseApp(e.target.value)}
            disabled={enCours}
          />
          <label htmlFor="champ-cle-openrouter">Clé OpenRouter</label>
          <input
            id="champ-cle-openrouter"
            type="password"
            autoComplete="off"
            placeholder="sk-or-v1-… (optionnel)"
            value={openrouter}
            onChange={(e) => setOpenrouter(e.target.value)}
            disabled={enCours}
          />
          <label htmlFor="champ-cle-deepseek">Clé DeepSeek (directe)</label>
          <input
            id="champ-cle-deepseek"
            type="password"
            autoComplete="off"
            placeholder="sk-… (optionnel)"
            value={deepseek}
            onChange={(e) => setDeepseek(e.target.value)}
            disabled={enCours}
          />
          <label htmlFor="champ-cle-opencode">Clé OpenCode Go</label>
          <input
            id="champ-cle-opencode"
            type="password"
            autoComplete="off"
            placeholder="(optionnel)"
            value={opencodeGo}
            onChange={(e) => setOpencodeGo(e.target.value)}
            disabled={enCours}
          />
          {enCours && <RondChargement texte="Veuillez patienter…" />}
          {erreur && (
            <p className="erreur-login" role="alert">
              {erreur}
            </p>
          )}
          <button type="submit" className="bouton-connexion" disabled={enCours}>
            {enCours ? 'Création…' : 'Créer mon coffre'}
          </button>
        </form>
      </div>
    </div>
  )
}
