# Spec: Serve the SPA for every path on Vercel

## Objective

Loading or refreshing any client route on the production frontend, such as `/tags`, `/accounts`, or `/transactions?account_id=1`, returns a 404 from Vercel. Only `/` works, because it is the only path with a file behind it. Routing between pages works only through in-app links.

## Behavior

- `frontend/vercel.json` rewrites every path to `/index.html`, so React Router handles it.
- Vercel serves real files before applying rewrites, so built assets under `/assets/` and files from `public/` are unaffected.
- Unknown paths load the app, which redirects to `/` (the `*` route in `App.tsx`), instead of a Vercel 404.
- Local dev and compose are unaffected: the Vite dev server already falls back to `index.html`.

## Verification

After the preview deploy, `/tags`, `/profile`, and `/accounts` return 200 with the app's `index.html`, and an `/assets/*.js` file still returns JavaScript.
