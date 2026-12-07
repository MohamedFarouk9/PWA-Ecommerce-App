# ShopPulse Frontend — React 18 Progressive Web App

The customer-facing storefront for ShopPulse: an installable, offline-capable React PWA that consumes the Laravel REST API.

---

## Table of Contents

- [Features](#features)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
- [Environment Variables](#environment-variables)
- [Available Scripts](#available-scripts)
- [Architecture Notes](#architecture-notes)
- [Progressive Web App](#progressive-web-app)
- [Docker](#docker)
- [Troubleshooting](#troubleshooting)

---

## Features

- **Catalog browsing** — homepage sections, sliders, categories, subcategories, and product details with image galleries, specifications, variants, and ratings
- **Search** — full-text product search backed by Elasticsearch
- **Recommendations** — "You may also like" products ranked by the ML recommendation engine
- **Cart & Checkout** — persistent cart, coupon codes, and multi-gateway payments (Stripe, Paymob, MyFatoorah)
- **Accounts** — registration, login, password reset, profile, and order history with invoices
- **Notifications** — in-app user notifications
- **PWA** — installable on mobile and desktop with offline app-shell caching
- **Responsive UI** — mobile-first layouts with smooth Framer Motion transitions

---

## Tech Stack

| Concern | Library |
|---|---|
| UI | React 18 |
| Routing | React Router 6 (with protected routes) |
| Server state | React Query 3 |
| Client state | Context API (`AuthContext`, `CartContext`) |
| HTTP | Axios (shared `apiClient` with token injection) |
| Styling | Bootstrap 5, React-Bootstrap, Animate.css |
| Motion | Framer Motion |
| UX | React Loading Skeleton, React Toastify, React Slick |
| Tooling | Create React App (`react-scripts` 5), Jest & React Testing Library |

---

## Project Structure

```text
frontend/
├── public/
│   ├── manifest.json               # PWA manifest (name, icons, theme)
│   ├── service-worker.js           # Offline caching strategy
│   └── icons/
└── src/
    ├── assets/                     # CSS and images
    ├── components/                 # Feature components
    │   ├── Auth/  Cart/  categories/  common/  content/
    │   ├── home/  ProductDetails/  Products/  profile/  ui/  Admin/
    ├── hooks/                      # useProducts, useCategories, useSliders, useSiteContent, useSiteSettings
    ├── layouts/                    # ResponsiveLayout
    ├── pages/                      # HomePage, ProductDetailsPage, SearchPage, OrdersPage, ProfilePage, AdminDashboardPage
    ├── routes/                     # AppRoutes, ProtectedAuthRoute
    ├── services/                   # apiClient, productService, categoryService, sliderService
    ├── toast-messages/             # Centralised toast helpers
    ├── utils/                      # AppURL, AuthContext, CartContext, htmlParser
    ├── validation/                 # Form validation rules
    ├── serviceWorkerRegistration.js
    ├── App.js
    └── index.js
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for a deeper walkthrough of data flow and component design.

---

## Getting Started

### Prerequisites

- Node.js **20+** and npm
- The ShopPulse backend running at `http://127.0.0.1:8000` (see [backend/README.md](../backend/README.md))

### Installation

```bash
cd frontend
cp .env.example .env
npm install --legacy-peer-deps
npm start
```

The app opens at **http://localhost:3000**.

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `REACT_APP_API_BASE_URL` | `http://localhost:8000` | Base URL of the Laravel API |

> [!NOTE]
> Create React App embeds `REACT_APP_*` variables at **build time**. Restart `npm start` or rebuild after changing them.

---

## Available Scripts

| Command | Description |
|---|---|
| `npm start` | Start the development server with hot reload (clears the Babel cache first) |
| `npm test` | Run tests in interactive watch mode |
| `npm run build` | Create an optimized production build in `build/` |

---

## Architecture Notes

- **API layer** — all HTTP calls go through `services/apiClient.js`, which applies the base URL and attaches the auth token. Domain services (`productService`, `categoryService`, `sliderService`) wrap individual endpoints.
- **Server state** — custom hooks (`useProducts`, `useCategories`, …) use React Query for caching, background refetching, and loading/error states.
- **Client state** — `AuthContext` manages the session; `CartContext` manages the cart and keeps it in sync with the API.
- **Routing** — `routes/AppRoutes.jsx` defines all routes; `ProtectedAuthRoute` guards authenticated pages.
- **Endpoints** — API paths are centralised in `utils/AppURL.jsx`.

---

## Progressive Web App

- `public/manifest.json` defines the app name, icons, and theme so the storefront can be installed on the home screen.
- `public/service-worker.js` caches the app shell and static assets for offline use.
- `src/serviceWorkerRegistration.js` registers the worker in production builds.

To test PWA behaviour locally, run a production build and serve it:

```bash
npm run build
npx serve -s build
```

Then use Chrome DevTools → **Application** → **Service Workers / Manifest** and Lighthouse.

---

## Docker

A multi-stage `Dockerfile` builds the app with Node 20 and serves it via Nginx on port `3000`, with SPA fallback routing.

```bash
docker build -t shoppulse-frontend .
docker run -p 3000:3000 shoppulse-frontend
```

Or start the full stack from the repository root with `docker compose up -d --build`.

---

## Troubleshooting

| Issue | Resolution |
|---|---|
| Network / CORS errors | Confirm the backend is running and `REACT_APP_API_BASE_URL` points to it. |
| Stale UI after deploy | The service worker may be serving cached assets — hard-reload or unregister it in DevTools. |
| Dependency conflicts on install | Use `npm install --legacy-peer-deps`. |
| Env changes not applied | Restart `npm start` (variables are embedded at build time). |
