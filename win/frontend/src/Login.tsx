// Écran de connexion (spec §4.1, référence login.png) : fond noir, carte sombre
// centrée avec logo, titre « MarexGen », sous-titre « Agent IA personnel », un
// champ Mot de passe (coffre.enc) et le bouton « Se connecter ». Pas de nom
// d'utilisateur. Mot de passe faux (ou pont absent) → message d'erreur discret
// EN DANS la carte — jamais de relance du pont en boucle (Review Focus 1).
import { useState } from 'react'
import type { FormEvent } from 'react'
import { app } from './wails'
import logo from './assets/logo-marexgen.png'

interface LoginProps {
  onReussite: () => void
}

export default function Login({ onReussite }: LoginProps) {
  const [motDePasse, setMotDePasse] = useState('')
  const [erreur, setErreur] = useState<string | null>(null)
  const [enCours, setEnCours] = useState(false)

  async function soumettre(evenement: FormEvent) {
    evenement.preventDefault()
    if (enCours) return
    setErreur(null)
    setEnCours(true)
    try {
      const rep = await app.Authentifier(motDePasse)
      if (rep?.nom === 'auth_ok') {
        onReussite()
      } else {
        setErreur(rep?.message?.trim() || 'Mot de passe refusé.')
      }
    } catch {
      setErreur('Connexion impossible : le pont ne répond pas.')
    } finally {
      setEnCours(false)
    }
  }

  return (
    <div className="ecran-login" data-theme="sombre">
      <div className="carte-login">
        <img src={logo} alt="Logo MarexGen" className="logo-login" />
        <h1>MarexGen</h1>
        <p className="sous-titre-login">Agent IA personnel</p>
        <form onSubmit={soumettre}>
          <label htmlFor="champ-mot-de-passe">Mot de passe</label>
          <input
            id="champ-mot-de-passe"
            type="password"
            autoComplete="current-password"
            autoFocus
            value={motDePasse}
            onChange={(e) => setMotDePasse(e.target.value)}
          />
          {erreur && (
            <p className="erreur-login" role="alert">
              {erreur}
            </p>
          )}
          <button type="submit" className="bouton-connexion" disabled={enCours}>
            {enCours ? 'Connexion…' : 'Se connecter'}
          </button>
        </form>
      </div>
    </div>
  )
}
