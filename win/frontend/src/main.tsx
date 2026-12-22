// Point d'entrée : police JetBrains Mono embarquée localement (paquet npm
// @fontsource/jetbrains-mono — AUCUN CDN), thème, puis l'app.
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
// Lot rapidité : sous-ensemble latin seul (accents français inclus) au lieu
// de tous les sous-ensembles (cyrillique, grec, vietnamien…) de 400/500/700.css.
import '@fontsource/jetbrains-mono/latin-400.css'
import '@fontsource/jetbrains-mono/latin-500.css'
import '@fontsource/jetbrains-mono/latin-700.css'
import './theme.css'
import './effets.css'
import App from './App'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
