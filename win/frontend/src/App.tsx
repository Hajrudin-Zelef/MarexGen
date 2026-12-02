// Racine de l'app : routage minimal Login → Chat (Task 10).
import { useState } from 'react'
import Login from './Login'
import Chat from './Chat'

export default function App() {
  const [connecte, setConnecte] = useState(false)

  if (!connecte) {
    return <Login onReussite={() => setConnecte(true)} />
  }

  return <Chat surDeconnexion={() => setConnecte(false)} />
}
