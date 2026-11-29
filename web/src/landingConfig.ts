// Links shown on the landing page. Nothing here is hardcoded to one deployment:
// set the VITE_* variables at build time (names only in .env.example; values are public, never secrets).
const env = import.meta.env

const clean = (v: unknown) => (typeof v === 'string' && v.trim() ? v.trim() : null)

// The dashboard is this app. Without an override the button opens the dashboard view in-app.
export const WEB_APP_URL: string = clean(env.VITE_WEB_APP_URL) ?? '#tab=segments'

// The driver PWA is a separate deployment. In development it defaults to the documented dev server;
// in production no URL means no button (never a placeholder link).
export const MOBILE_APP_URL: string | null =
  clean(env.VITE_MOBILE_APP_URL) ?? (env.DEV ? 'http://localhost:5174/?vehicle=TRUCK_001' : null)

export const GITHUB_URL: string = clean(env.VITE_GITHUB_URL) ?? 'https://github.com/Pujith/batch-ao'

// The landing page shows when the URL has no dashboard state. Existing deep links such as #tab=routes still open the dashboard.
export const isLandingHash = (hash: string) => hash.replace(/^#/, '') === ''
