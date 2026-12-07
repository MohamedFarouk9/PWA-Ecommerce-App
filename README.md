# ShopPulse — Full-Stack PWA E-Commerce Platform

A production-style e-commerce platform built as a **Laravel Modular Monolith** API, a **React Progressive Web App** storefront, and a **Python FastAPI machine-learning microservice** — connected through **RabbitMQ** event-driven workers, **Redis** caching, and **Elasticsearch** search.

![Laravel](https://img.shields.io/badge/Laravel-10-FF2D20?logo=laravel&logoColor=white)
![PHP](https://img.shields.io/badge/PHP-8.1%2B-777BB4?logo=php&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)
![MySQL](https://img.shields.io/badge/MySQL-8.0-4479A1?logo=mysql&logoColor=white)
![RabbitMQ](https://img.shields.io/badge/RabbitMQ-3-FF6600?logo=rabbitmq&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

---

## Table of Contents

- [Highlights](#highlights)
- [System Architecture](#system-architecture)
- [Repository Structure](#repository-structure)
- [Technology Stack](#technology-stack)
- [Getting Started](#getting-started)
- [Services & Ports](#services--ports)
- [Documentation](#documentation)
- [CI/CD](#cicd)
- [Roadmap](#roadmap)
- [Contributing](#contributing)

---

## Highlights

| Area | What's Implemented |
|---|---|
| **Architecture** | Laravel **Modular Monolith** (`backend/modules/`) with 7 domain modules, Repository Pattern, Action classes, Form Requests, and per-module Service Providers. |
| **Payments** | Multi-gateway checkout (**Stripe**, **Paymob**, **MyFatoorah**) via a Gateway Factory, a **Chain of Responsibility** pipeline (Validation → Retry → Logging), and idempotent webhook handling. |
| **Event-Driven** | `OrderCreated` events published to **RabbitMQ**, consumed by dedicated workers for email, inventory, invoices, analytics, admin alerts, SMS, and real-time notifications. |
| **Machine Learning** | **Hybrid Recommendation Engine** (TF-IDF content similarity + item-item co-purchase collaborative filtering + diversity re-ranking) served by FastAPI, with cached, timeout-guarded Laravel integration and automatic SQL fallback. |
| **Search** | **Elasticsearch** full-text fuzzy search with a resilient MySQL fallback. |
| **Admin Dashboard** | Revenue analytics (7D/30D/90D), order fulfillment funnel, payment gateway mix, abandoned cart radar, VIP customer CLV, one-click flash-sale coupons, CSV sales export, RBAC (roles & permissions), and global search. |
| **Storefront (PWA)** | Installable, offline-capable React app with service-worker caching, persistent cart, protected routes, and multi-gateway checkout. |
| **Realistic Data** | ML-ready seeders: **552 real products** across 20 categories, **150 customers**, **1,680 multi-item orders**, and **120 flagged high-risk orders** for fraud modeling. |

---

## System Architecture

```mermaid
flowchart LR
    subgraph Client
        PWA["React 18 PWA<br/>Service Worker + Offline Cache"]
        ADMIN["Admin Dashboard<br/>Blade + Chart.js"]
    end

    subgraph Backend["Laravel 10 — Modular Monolith"]
        API["REST API<br/>Passport / Sanctum"]
        MODS["Domain Modules<br/>Core · Dashboard · Catalog · Sales<br/>Marketing · Customers · AccessControl"]
        PAY["Payment Processor<br/>Stripe · Paymob · MyFatoorah"]
        RECS["RecommendationService<br/>Cache + 1.5s Timeout + SQL Fallback"]
    end

    subgraph Data
        MYSQL[("MySQL 8.0")]
        REDIS[("Redis")]
        ES[("Elasticsearch")]
    end

    subgraph Async["Event-Driven Workers"]
        MQ{{"RabbitMQ"}}
        WORKERS["Email · Inventory · Invoice<br/>Analytics · Admin · SMS · Realtime"]
    end

    ML["FastAPI ML Service :8001<br/>Hybrid Recommender"]

    PWA --> API
    ADMIN --> MODS
    API --> MODS
    MODS --> PAY
    MODS --> RECS
    RECS --> ML
    MODS --> MYSQL
    MODS --> REDIS
    MODS --> ES
    MODS -- "OrderCreated" --> MQ
    MQ --> WORKERS
    ML -. "nightly / on-demand training" .-> MYSQL
```

---

## Repository Structure

```text
PWA-Ecommerce-App/
├── backend/                 # Laravel 10 API + Admin Dashboard (Modular Monolith)
│   ├── app/                 # Shared kernel: API controllers, payments, RabbitMQ, search, ML client
│   ├── modules/             # Domain modules (Core, Dashboard, Catalog, Sales, Marketing, Customers, AccessControl)
│   ├── resources/views/     # Admin Blade views
│   └── routes/              # api.php, admin.php, web.php
├── frontend/                # React 18 Progressive Web App storefront
├── ml-service/              # Python 3.12 FastAPI ML microservice (Hybrid Recommender)
├── docs/                    # Architecture & implementation guides
├── .github/workflows/       # GitHub Actions CI pipeline
└── docker-compose.yml       # Local infrastructure (MySQL, RabbitMQ, Redis, Elasticsearch, Meilisearch)
```

Each application has its own detailed README:

| Application | README |
|---|---|
| Laravel API & Admin | [backend/README.md](backend/README.md) |
| React PWA Storefront | [frontend/README.md](frontend/README.md) |
| ML Recommendation Service | [ml-service/README.md](ml-service/README.md) |

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Backend** | Laravel 10, PHP 8.1+, Laravel Passport & Sanctum, Spatie Laravel Permission, php-amqplib, Guzzle, Intervention Image |
| **Frontend** | React 18, React Router 6, React Query 3, Axios, Bootstrap 5 / React-Bootstrap, Framer Motion, React Toastify |
| **Machine Learning** | Python 3.12, scikit-learn, pandas, NumPy, SciPy, joblib, FastAPI, Uvicorn |
| **Data & Messaging** | MySQL 8.0, Redis, RabbitMQ 3, Elasticsearch 8.11, Meilisearch 1.5 |
| **Payments** | Stripe, Paymob, MyFatoorah |
| **DevOps** | Docker, Docker Compose, GitHub Actions |

---

## Getting Started

### Prerequisites

- **PHP 8.1+** and **Composer**
- **Node.js 20+** and **npm**
- **Python 3.12+** (for the ML service)
- **MySQL 8.0** (local or via Docker)
- **Docker Desktop** (recommended for RabbitMQ, Redis, and Elasticsearch)

### Option A — Docker Compose (Infrastructure + Apps)

```bash
git clone https://github.com/MohamedFarouk9/PWA-Ecommerce-App.git
cd PWA-Ecommerce-App
docker compose up -d --build
```

Then run migrations and seeders inside the backend container:

```bash
docker compose exec backend php artisan key:generate
docker compose exec backend php artisan migrate --seed
docker compose exec backend php artisan passport:install
```

### Option B — Local Development

**1. Backend API**

```bash
cd backend
composer install
cp .env.example .env
php artisan key:generate
php artisan migrate --seed
php artisan passport:install
php artisan serve                     # http://127.0.0.1:8000
```

**2. Frontend PWA**

```bash
cd frontend
cp .env.example .env
npm install --legacy-peer-deps
npm start                             # http://localhost:3000
```

**3. ML Recommendation Service** (optional — Laravel falls back to SQL if offline)

```bash
cd ml-service
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt       # Windows
# source .venv/bin/activate && pip install -r requirements.txt   # macOS / Linux
.venv/Scripts/python train_recommender.py
.venv/Scripts/uvicorn main:app --host 127.0.0.1 --port 8001 --reload
```

**4. RabbitMQ Workers** (optional — for asynchronous order processing)

```bash
cd backend
php artisan rabbitmq:setup
php artisan worker:order-email
php artisan worker:order-inventory
php artisan worker:order-invoice
```

See [backend/README.md](backend/README.md#rabbitmq-workers) for the complete worker list.

---

## Services & Ports

| Service | URL | Notes |
|---|---|---|
| React PWA Storefront | http://localhost:3000 | Customer-facing app |
| Laravel API | http://127.0.0.1:8000/api | REST endpoints |
| Admin Dashboard | http://127.0.0.1:8000/admin | Requires an admin account |
| ML Service (FastAPI) | http://127.0.0.1:8001/docs | Interactive Swagger docs |
| RabbitMQ Management | http://localhost:15672 | `guest` / `guest` (local only) |
| Elasticsearch | http://localhost:9200 | Single-node, security disabled (local only) |
| Meilisearch | http://localhost:7700 | Local development |
| MySQL | `localhost:3306` | |
| Redis | `localhost:6379` | |

> [!WARNING]
> Credentials in `docker-compose.yml` are for **local development only**. Never reuse them in staging or production.

---

## Documentation

| Guide | Description |
|---|---|
| [ML Recommendation Engine Guide](docs/ML_RECOMMENDATION_ENGINE_GUIDE.md) | Concepts, training pipeline, FastAPI service, Laravel integration, testing runbook |
| [Payment System Architecture](docs/PAYMENT_SYSTEM_ARCHITECTURE.md) | Gateway factory, Chain of Responsibility, idempotency, webhooks |
| [Translating Payment Docs to Code](docs/HOW_TO_TRANSLATE_PAYMENT_DOCS_TO_CODE.md) | How gateway documentation maps to the implementation |
| [RabbitMQ Event-Driven Architecture](docs/RABBITMQ_EVENT_DRIVEN_ARCHITECTURE.md) | Exchanges, queues, producers, and workers |
| [Notification Flow](docs/NOTIFICATION_FLOW_DOCUMENTATION.md) | Multi-channel notification pipeline |
| [Frontend Architecture](frontend/ARCHITECTURE.md) | React application structure and data flow |

---

## CI/CD

GitHub Actions ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs on every push and pull request to `master` / `main`:

- **Backend:** PHP 8.1 setup with MySQL & RabbitMQ service containers, Composer install, and backend checks.
- **Frontend:** Node.js 20 install, test run, and production build.

---

## Roadmap

- [x] Laravel Modular Monolith refactor
- [x] Multi-gateway payments with idempotent webhooks
- [x] RabbitMQ event-driven order workers
- [x] Admin business-growth dashboard
- [x] Hybrid ML recommender — training, diversity re-ranking, FastAPI service, Laravel integration
- [ ] Admin ML Recommender Inspector (score breakdown chart + one-click retrain)
- [ ] Storefront recommendation badges (match % and reason)
- [ ] Real-time payment fraud & order risk scoring
- [ ] Kubernetes (Helm) deployment and Terraform-managed AWS infrastructure

---

## Contributing

1. Create a feature branch: `git checkout -b feature/your-feature`
2. Commit using [Conventional Commits](https://www.conventionalcommits.org/): `git commit -m "feat(catalog): add product comparison"`
3. Push the branch and open a Pull Request against `master`.

---

## License

No license has been specified yet. All rights reserved by the repository owner unless a `LICENSE` file is added.
