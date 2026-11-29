import { StrictMode, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './app.css'
import './landing.css'
import App from './App'
import { Landing } from './Landing'
import { isLandingHash } from './landingConfig'

// No router: the empty hash is the landing page, any dashboard state (#tab=...) opens the dashboard.
function Root() {
  const [landing, setLanding] = useState(() => isLandingHash(window.location.hash))
  useEffect(() => {
    const on = () => setLanding(isLandingHash(window.location.hash))
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  return landing ? <Landing /> : <App />
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Root />
  </StrictMode>,
)
