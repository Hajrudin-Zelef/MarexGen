// Écran de connexion (spec §4.1, référence login.png) : fond noir, carte sombre
// centrée avec logo, titre « MarexGen », sous-titre « Agent IA personnel », un
// champ Mot de passe (coffre.enc) et le bouton « Se connecter ». Pas de nom
// d'utilisateur. Mot de passe faux (ou pont absent) → message d'erreur discret
// EN DANS la carte — jamais de relance du pont en boucle (Review Focus 1).
import { useRef, useState } from 'react'
import type { CSSProperties, FormEvent } from 'react'
import { app } from './wails'
import logo from './assets/logo-marexgen.png'
import logoSombre from './assets/logo-marexgen-sombre.png'
import { paletteAmorce, themeAmorce } from './parametres'
import { RondChargement } from './Chargement'
import { avecDelai } from './delai'
import Robot from './components/Robot'
import { useEffetsMonPC } from './components/panneaux/monpc-effets'
import { Fond, Ondes } from './components/panneaux/monpc-dessins'

interface LoginProps {
  onReussite: () => void
}

export default function Login({ onReussite }: LoginProps) {
  const [motDePasse, setMotDePasse] = useState('')
  const [erreur, setErreur] = useState<string | null>(null)
  const [enCours, setEnCours] = useState(false)
  const [champActif, setChampActif] = useState(false)
  const ecran = useRef<HTMLDivElement | null>(null)
  useEffetsMonPC(ecran, true, enCours)

  async function soumettre(evenement: FormEvent) {
    evenement.preventDefault()
    if (enCours) return
    setErreur(null)
    setEnCours(true)
    try {
      const rep = await avecDelai(app.Authentifier(motDePasse))
      if (rep?.nom === 'auth_ok') {
        onReussite()
      } else {
        setErreur(rep?.message?.trim() || 'Mot de passe refusé.')
      }
    } catch {
      setErreur('Connexion impossible : SAM ne répond pas. Relance MarexGen.')
    } finally {
      setEnCours(false)
    }
  }

  const theme = themeAmorce()
  const logoTheme = theme === 'sombre' ? logoSombre : logo
  // Les yeux cachés seulement quand il y a quelque chose à ne pas regarder.
  const humeur = enCours ? 'travaille' : champActif && motDePasse ? 'cache' : erreur ? 'non' : 'repos'
  return (
    <div className="ecran-login mp-theme" ref={ecran} data-theme={theme} data-palette={paletteAmorce()}>
      <Fond />
      <div className="login-scene">
      <div className="login-robot"><Robot humeur={humeur} /></div>
      <div className={`carte-login monpc-lueur${erreur ? ' login-refus' : ''}`}>
        <span className="logo-anime" style={{ '--logo': `url("${logoTheme}")` } as CSSProperties}>
          <img src={logoTheme} alt="Logo MarexGen" className="logo-login" />
        </span>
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
            disabled={enCours}
            onChange={(e) => setMotDePasse(e.target.value)}
            onFocus={() => setChampActif(true)}
            onBlur={() => setChampActif(false)}
          />
          {enCours && <RondChargement texte="Veuillez patienter…" />}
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
      <Ondes />
    </div>
  )
}
