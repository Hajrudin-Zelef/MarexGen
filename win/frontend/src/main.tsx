// Point d'entrée : police JetBrains Mono embarquée localement (paquet npm
// @fontsource/jetbrains-mono — AUCUN CDN), thème, puis l'app.
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource/jetbrains-mono/400.css'
import '@fontsource/jetbrains-mono/500.css'
import '@fontsource/jetbrains-mono/700.css'
import './theme.css'
import './effets.css'
import App from './App'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
