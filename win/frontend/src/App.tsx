// Racine de l'app : routage minimal Login → Chat. Le composant Chat arrive en
// Task 9/10 — placeholder volontaire ici (YAGNI).
import { useState } from 'react'
import Login from './Login'

export default function App() {
  const [connecte, setConnecte] = useState(false)

  if (!connecte) {
    return <Login onReussite={() => setConnecte(true)} />
  }

  return (
    <div className="ecran-chat" data-theme="clair">
      <h1>MarexGen</h1>
      <p>Chat — à construire (Task 9/10).</p>
    </div>
  )
}
