// Racine de l'app : routage minimal Login → Chat (Task 10) + reprise après
// actualisation : si une connexion était établie (marque locale) et que Go
// retient encore le mot de passe (processus survivant au reload), on revient
// directement au Chat — sinon Login. La marque seule ne prouve rien : seule
// la réponse Go fait foi.
import { useEffect, useState } from 'react'
import Login from './Login'
import Chat from './Chat'
import { app } from './wails'

const CLE_CONNECTE = 'marexgen:connecte'

function marquerConnexion() {
  localStorage.setItem(CLE_CONNECTE, '1')
}

function oublierConnexion() {
  localStorage.removeItem(CLE_CONNECTE)
  localStorage.removeItem('marexgen:session_active')
}

function marqueConnue(): boolean {
  try {
    return localStorage.getItem(CLE_CONNECTE) === '1'
  } catch {
    return false
  }
}

export default function App() {
  const [connecte, setConnecte] = useState(false)
  const [reprise, setReprise] = useState(() => marqueConnue())

  useEffect(() => {
    if (!reprise) return
    let vivant = true
    app
      .SessionRetenue()
      .then((ok) => {
        if (vivant && ok) setConnecte(true)
      })
      .catch(() => undefined)
      .finally(() => {
        if (vivant) setReprise(false)
      })
    return () => {
      vivant = false
    }
  }, [reprise])

  if (!connecte) {
    return (
      <Login
        onReussite={() => {
          marquerConnexion()
          setConnecte(true)
        }}
      />
    )
  }

  return (
    <Chat
      surDeconnexion={() => {
        oublierConnexion()
        setConnecte(false)
      }}
    />
  )
}
