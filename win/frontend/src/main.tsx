// Point d'entrée : police JetBrains Mono embarquée localement (paquet npm
// @fontsource/jetbrains-mono — AUCUN CDN), thème, puis l'app.
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
// Lot rapidité : sous-ensemble latin seul (accents français inclus) au lieu
// de tous les sous-ensembles (cyrillique, grec, vietnamien…) de 400/500/700.css.
import '@fontsource/jetbrains-mono/latin-400.css'
import '@fontsource/jetbrains-mono/latin-500.css'
import '@fontsource/jetbrains-mono/latin-700.css'
import './polices/source-serif-4.css'
import './theme.css'
import './effets.css'
import App from './App'
import './refonte.css'
import './components/barre.css'
import './components/panneaux/actualites-cartes.css'
import './components/accueil.css'
import './components/panneaux/recherche-web.css'
import './habit.css'
import { app } from './wails'
import { suivreLenteurs } from './lenteurs'
import { installerRepos } from './repos'

installerRepos()
suivreLenteurs()

// Icône de notification : signaler focus/visibilité à l'App Go, qui décide
// des bulles Windows (seulement si la fenêtre est cachée ou sans focus).
// visibilitychange couvre aussi la fermeture par le X (HideWindowOnClose).
window.addEventListener('focus', () => void app.DefinirFocus(true).catch(() => {}))
window.addEventListener('blur', () => void app.DefinirFocus(false).catch(() => {}))
document.addEventListener('visibilitychange', () => {
  void app.DefinirCache(document.hidden).catch(() => {})
  if (document.hidden) void app.DefinirFocus(false).catch(() => {})
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
