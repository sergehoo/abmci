# Console d'administration Alliance Connect (React PWA)

Servie par Django sous `/console/` (même origine que l'ancien back-office, session Django + CSRF).
API utilisée : `/api/v2/console/…` (app Django `console`), droits : app `rbac`.

```bash
npm ci
npm run dev        # http://localhost:5173/console/ — relaie /api, /static, /admin… vers Django (DJANGO_URL, défaut :8000)
npm test           # Vitest
npm run build      # tsc + build dans dist/ (servie par Django via CONSOLE_DIST_DIR)
```

Principes : aucune donnée codée en dur (tout vient de l'API), droits contrôlés côté serveur (le client
ne fait qu'adapter l'affichage), aucune réponse d'API mise en cache par le service worker.
