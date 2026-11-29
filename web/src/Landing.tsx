import { GITHUB_URL, MOBILE_APP_URL, MOBILE_DEMO_URL, WEB_APP_URL, WEB_DEMO_URL } from './landingConfig'

const FEATURES = [
  { icon: 'map', title: 'Live road map', text: 'Every road coloured good to poor.' },
  { icon: 'truck', title: 'Fleet in view', text: 'See each truck and where it drives.' },
  { icon: 'warn', title: 'Bad road alerts', text: 'Drivers hear about poor roads ahead.' },
  { icon: 'route', title: 'Smarter routes', text: 'Compare routes by cost and delay.' },
  { icon: 'clock', title: 'Delivery risk', text: 'Spot late deliveries before they happen.' },
  { icon: 'check', title: 'Honest data', text: 'Unknown or stale is never shown as good.' },
] as const

const STEPS = [
  { n: '1', title: 'Trucks send positions', text: 'Speed and location, as they drive.' },
  { n: '2', title: 'Roads get scored', text: 'Slow-downs reveal rough stretches.' },
  { n: '3', title: 'Everyone sees it', text: 'Managers get the map, drivers get warnings.' },
] as const

function Icon({ name }: { name: (typeof FEATURES)[number]['icon'] }) {
  const common = { width: 28, height: 28, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 1.8, strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': true } as const
  switch (name) {
    case 'map': return <svg {...common}><path d="M3 6l6-2 6 2 6-2v14l-6 2-6-2-6 2z" /><path d="M9 4v14M15 6v14" /></svg>
    case 'truck': return <svg {...common}><path d="M2 6h11v10H2zM13 10h5l3 3v3h-8z" /><circle cx="7" cy="17.5" r="1.8" /><circle cx="17" cy="17.5" r="1.8" /></svg>
    case 'warn': return <svg {...common}><path d="M12 3l10 18H2z" /><path d="M12 10v5M12 18v.01" /></svg>
    case 'route': return <svg {...common}><circle cx="6" cy="18" r="2" /><circle cx="18" cy="6" r="2" /><path d="M8 18h7a3 3 0 000-6H9a3 3 0 010-6h7" /></svg>
    case 'clock': return <svg {...common}><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></svg>
    case 'check': return <svg {...common}><path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z" /><path d="M8.5 12l2.5 2.5L16 9.5" /></svg>
  }
}

function Cta({ href, children, primary, demo }: { href: string; children: string; primary?: boolean; demo?: boolean }) {
  const external = /^https?:/.test(href) && new URL(href).origin !== window.location.origin
  return (
    <a className={`lp-btn${primary ? ' lp-btn-primary' : ''}${demo ? ' lp-btn-demo' : ''}`} href={href} {...(external ? { target: '_blank', rel: 'noopener noreferrer' } : {})}>
      {children}
    </a>
  )
}

export function Landing() {
  return (
    <div className="lp">
      <nav className="lp-nav" aria-label="Page">
        <span className="lp-logo">Batch-AO</span>
        <div className="lp-nav-links">
          <a href="#features" onClick={jump}>Features</a>
          <a href="#how" onClick={jump}>How it works</a>
          <a href={GITHUB_URL} target="_blank" rel="noopener noreferrer">GitHub</a>
        </div>
      </nav>

      <header className="lp-hero lp-wrap">
        <div className="lp-hero-text">
          <p className="lp-eyebrow">Road quality from fleet data</p>
          <h1>Know every road before your trucks do.</h1>
          <p className="lp-lead">Batch-AO scores roads from how trucks slow down, then warns drivers and flags risky deliveries.</p>
          <div className="lp-ctas">
            <Cta href={WEB_APP_URL} primary>Open Web App</Cta>
            {MOBILE_APP_URL && <Cta href={MOBILE_APP_URL} primary>Open Driver App</Cta>}
            <a className="lp-btn" href="#demo" onClick={jump}>Try the demo ↓</a>
          </div>
        </div>
        <figure className="lp-hero-shot">
          <img src="/landing/web-dashboard.png" alt="Fleet manager dashboard: road map coloured by quality, summary tiles and a list of road segments." width={1440} height={900} />
        </figure>
      </header>

      <section id="demo" className="lp-section lp-wrap" aria-labelledby="d-h">
        <div className="lp-demo">
          <p className="lp-eyebrow">See it in action</p>
          <h2 id="d-h">Try the demo</h2>
          <p>Explore every feature with sample trucks, roads and deliveries. Nothing to install and no sign-in.</p>
          <div className="lp-ctas">
            <Cta href={WEB_DEMO_URL} primary>Web Demo</Cta>
            {MOBILE_DEMO_URL && <Cta href={MOBILE_DEMO_URL} primary>Mobile Demo</Cta>}
          </div>
        </div>
      </section>

      <section id="features" className="lp-section lp-wrap" aria-labelledby="f-h">
        <h2 id="f-h">What you get</h2>
        <ul className="lp-grid">
          {FEATURES.map((f) => (
            <li key={f.title} className="lp-card">
              <span className="lp-icon"><Icon name={f.icon} /></span>
              <h3>{f.title}</h3>
              <p>{f.text}</p>
            </li>
          ))}
        </ul>
      </section>

      <section id="how" className="lp-section lp-wrap" aria-labelledby="h-h">
        <h2 id="h-h">How it works</h2>
        <ol className="lp-steps">
          {STEPS.map((s) => (
            <li key={s.n} className="lp-step">
              <span className="lp-step-n num">{s.n}</span>
              <h3>{s.title}</h3>
              <p>{s.text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section id="try" className="lp-section lp-wrap lp-apps" aria-labelledby="a-h">
        <h2 id="a-h">Two apps, one pipeline</h2>
        <div className="lp-apps-grid">
          <article className="lp-app">
            <img src="/landing/web-dashboard.png" alt="Fleet manager dashboard on a desktop screen." loading="lazy" width={1440} height={900} />
            <h3>Fleet manager</h3>
            <p>Map, routes, deliveries and alerts. Built for the desk.</p>
            <Cta href={WEB_APP_URL} primary>Open Web App</Cta>
          </article>
          <article className="lp-app lp-app-phone">
            <img src="/landing/driver-app.png" alt="Driver app on a phone showing a bad road warning and the road ahead." loading="lazy" width={390} height={844} />
            <h3>Driver app</h3>
            <p>One simple screen with warnings. Installs like an app.</p>
            {MOBILE_APP_URL ? <Cta href={MOBILE_APP_URL} primary>Open Driver App</Cta> : <span className="lp-soon">Link not configured</span>}
          </article>
        </div>
      </section>

      <section className="lp-section lp-wrap lp-hack" aria-labelledby="hk-h">
        <h2 id="hk-h">Built for the hackathon</h2>
        <p>Made for the hackathon organised by <strong>Ziliot</strong> and <strong>Bosch</strong>.</p>
      </section>

      <footer className="lp-footer lp-wrap">
        <span>Batch-AO</span>
        <span className="lp-footer-links">
          <a href={WEB_APP_URL}>Web app</a>
          {MOBILE_APP_URL && <a href={MOBILE_APP_URL}>Driver app</a>}
          <a href={GITHUB_URL} target="_blank" rel="noopener noreferrer">GitHub</a>
        </span>
      </footer>
    </div>
  )
}

// In-page links use the hash, which also selects the dashboard, so scroll manually instead of navigating.
function jump(e: React.MouseEvent<HTMLAnchorElement>) {
  e.preventDefault()
  const id = e.currentTarget.getAttribute('href')!.slice(1)
  document.getElementById(id)?.scrollIntoView({ behavior: 'smooth' })
}
