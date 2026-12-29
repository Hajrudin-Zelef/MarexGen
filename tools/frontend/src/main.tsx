import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import './theme.css'
// Même habit que Mon PC : fichiers repris tels quels, puis la mise en page.
import './repris/components/panneaux/monpc.css'
import './repris/components/panneaux/monpc-effets.css'
import './repris/components/robot.css'
import './outils.css'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
