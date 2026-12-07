# ShopPulse Backend — Laravel 10 Modular Monolith

The backend powers the ShopPulse REST API, the Admin Dashboard, multi-gateway payments, RabbitMQ event workers, search, and the ML recommendation integration.

---

## Table of Contents

- [Architecture](#architecture)
- [Domain Modules](#domain-modules)
- [Shared Application Layer](#shared-application-layer)
- [Requirements](#requirements)
- [Installation](#installation)
- [Environment Configuration](#environment-configuration)
- [Database & Seeders](#database--seeders)
- [RabbitMQ Workers](#rabbitmq-workers)
- [Artisan Commands](#artisan-commands)
- [API Overview](#api-overview)
- [Payments](#payments)
- [ML Recommendations](#ml-recommendations)
- [Admin Dashboard](#admin-dashboard)
- [Troubleshooting](#troubleshooting)

---

## Architecture

The codebase follows a **Modular Monolith** design: each business domain lives in its own self-contained module under `modules/`, with its own migrations, seeders, controllers, requests, models, repositories, actions, services, routes, and Service Provider.

```text
backend/
├── app/                        # Shared kernel (storefront API, payments, messaging, search, ML client)
│   ├── Console/Commands/       # Workers, Elasticsearch indexing, benchmarks, load seeding
│   ├── Events/                 # Domain events (OrderCreated)
│   ├── Http/Controllers/API/   # Public storefront REST API
│   ├── Http/Resources/         # API Resources (JSON transformers)
│   ├── Models/                 # Canonical User model + thin compatibility aliases
│   ├── Providers/              # AppServiceProvider, AdminModulesServiceProvider, EventServiceProvider
│   ├── Repositories/           # Storefront API repositories (contracts + Eloquent)
│   └── Services/               # Payments, RabbitMQ, Search, Notifications, ML, Cart, Images
├── modules/                    # Domain modules (see below)
├── resources/views/admin/      # Admin Dashboard Blade views
├── routes/                     # api.php, admin.php, web.php, channels.php
└── database/seeders/           # DatabaseSeeder (orchestrates module seeders)
```

### Module Layout

Every module follows the same structure (folders are only present when needed):

```text
modules/<Domain>/
├── Actions/                    # Single-purpose business operations
├── Database/
│   ├── Migrations/
│   └── Seeders/
├── Http/
│   ├── Controllers/
│   └── Requests/               # Form Request validation
├── Listeners/
├── Models/
├── Providers/<Domain>ServiceProvider.php
├── Repositories/
│   ├── Contracts/
│   └── Eloquent/
├── routes/web.php
└── Services/
```

Modules are registered centrally by `App\Providers\AdminModulesServiceProvider`. Each module's Service Provider binds its repositories and loads its own routes and migrations — no shared base class, so every module stays independent.

---

## Domain Modules

| Module | Responsibility | Key Components |
|---|---|---|
| **Core** | Platform foundation: auth, site settings, content, visitors | `AuthController`, `SiteController`, `SiteSetting`, `SiteContent`, `Visitor`, platform migrations (users, OAuth, jobs, sessions, media) |
| **Dashboard** | Business analytics and growth tooling | `DashboardAnalyticsService`, `ExportSalesReportAction`, `LaunchFlashSaleAction` |
| **Catalog** | Products, categories, sections, sliders, images, specifications | `ProductService`, `ToggleProductStatusAction`, catalog repositories, product seeders |
| **Sales** | Orders, carts, order items, idempotent transactions | `OrderTimelineService`, `UpdateOrderStatusAction`, RabbitMQ order listeners |
| **Marketing** | Coupons, reviews, contacts, notifications | `ToggleCouponStatusAction`, contact & notification repositories |
| **Customers** | Customer management and lifetime statistics | `CustomerStatsService`, `ToggleCustomerStatusAction` |
| **AccessControl** | Role-based access control (Spatie Permission) | `RbacService`, `SyncRolePermissionsAction`, `Role`, `Permission` |

> [!NOTE]
> Legacy `App\Models\*` classes are kept as thin aliases extending the module models (e.g. `App\Models\Product` → `Modules\Catalog\Models\Product`) so existing API code, polymorphic relations, and queued jobs continue to work. `App\Models\User` remains canonical for Passport and Spatie Permission.

---

## Shared Application Layer

| Directory | Purpose |
|---|---|
| `app/Services/Payments/` | `PaymentGatewayFactory`, `StripeGateway`, `PaymobGateway`, `MyFatoorahGateway`, `PaymentProcessor`, `IdempotencyHandler`, `OrderSettlementService`, and the `Handlers/` chain (Validation, Retry, Logging) |
| `app/Services/RabbitMQ/` | Connection, configuration, producer, consumer, and `OrderEventProducer` |
| `app/Services/Notifications/` | `NotificationService`, `EmailService`, `RealtimeService` |
| `app/Services/Search/` | `ElasticsearchService` with MySQL fallback |
| `app/Services/ML/` | `RecommendationService` — FastAPI client with caching, timeout, and graceful fallback |
| `app/Services/Cart/` | `CartService` |
| `app/Services/` | `ImageService`, `ImageOptimizationService` |

---

## Requirements

- PHP **8.1+** with extensions: `pdo_mysql`, `mbstring`, `bcmath`, `gd`, `sockets`, `zip`, `exif`, `pcntl`
- Composer 2
- MySQL 8.0
- *(Optional)* RabbitMQ 3, Redis, Elasticsearch 8.11
- *(Optional)* ShopPulse ML Service on port `8001`

---

## Installation

```bash
cd backend
composer install
cp .env.example .env
php artisan key:generate
php artisan migrate --seed
php artisan passport:install
php artisan storage:link
php artisan serve
```

The API is now available at `http://127.0.0.1:8000/api` and the Admin Dashboard at `http://127.0.0.1:8000/admin`.

After adding or moving classes inside `modules/`, refresh the autoloader:

```bash
composer dump-autoload
```

---

## Environment Configuration

Key variables in `.env`:

```env
# Database
DB_CONNECTION=mysql
DB_HOST=127.0.0.1
DB_PORT=3306
DB_DATABASE=pwa-ecommrce
DB_USERNAME=root
DB_PASSWORD=

# Cache & Queue
CACHE_DRIVER=file            # use "redis" in production
QUEUE_CONNECTION=sync
REDIS_HOST=127.0.0.1
REDIS_PORT=6379

# RabbitMQ
RABBITMQ_HOST=127.0.0.1
RABBITMQ_PORT=5672
RABBITMQ_USERNAME=guest
RABBITMQ_PASSWORD=guest
RABBITMQ_VHOST=/

# Elasticsearch
ELASTICSEARCH_HOST=http://127.0.0.1:9200

# Payment Gateways
STRIPE_PUBLIC_KEY=
STRIPE_SECRET_KEY=
STRIPE_WEBHOOK_SECRET=
PAYMOB_SECRET_KEY=
PAYMOB_PUBLIC_KEY=
PAYMOB_INTEGRATION_ID=
PAYMOB_HMAC_SECRET=
MYFATOORAH_BASE_URL=https://apitest.myfatoorah.com
MYFATOORAH_API_KEY=
MYFATOORAH_WEBHOOK_SECRET=

# ML Recommendation Service
ML_SERVICE_URL=http://127.0.0.1:8001
ML_SERVICE_TIMEOUT=1.5
ML_RECOMMENDATION_CACHE_TTL=900
ML_RECOMMENDATION_ENABLED=true
```

Payment and ML settings are read through `config/services.php`.

---

## Database & Seeders

`php artisan migrate` automatically discovers migrations from every module's `Database/Migrations` folder.

`php artisan db:seed` runs `Database\Seeders\DatabaseSeeder`, which orchestrates the module seeders and produces an ML-ready dataset:

| Dataset | Volume |
|---|---|
| Published products (real names, brands, specs — no Lorem Ipsum) | 552 across 20 categories |
| Customers | 150 |
| Clean multi-item orders | 1,680 (5,038 order lines) |
| Flagged high-risk orders (fraud modeling) | 120 |
| Variants, images, tags, reviews, coupons, notifications | Seeded per product / customer |

For stress testing, generate a high-volume dataset:

```bash
php artisan db:seed-high-load --users=500 --products=5000 --orders=2000 --reviews=5000
```

---

## RabbitMQ Workers

Orders publish an `OrderCreated` event to RabbitMQ. Dedicated workers process each concern independently so checkout stays fast.

```bash
php artisan rabbitmq:setup              # Declare exchanges, queues, and bindings (run once)
```

| Command | Responsibility |
|---|---|
| `php artisan worker:order-email` | Order confirmation emails |
| `php artisan worker:order-inventory` | Stock deduction |
| `php artisan worker:order-invoice` | PDF invoice generation |
| `php artisan worker:order-analytics` | Sales analytics updates |
| `php artisan worker:order-admin` | Admin alerts for new orders |
| `php artisan worker:email` | Generic notification emails |
| `php artisan worker:sms` | SMS notifications |
| `php artisan worker:realtime` | Real-time / broadcast notifications |
| `php artisan worker:database` | Persist notification logs |

Run each worker in its own terminal (or under Supervisor in production).

---

## Artisan Commands

| Command | Description |
|---|---|
| `rabbitmq:setup` | Provision RabbitMQ topology |
| `worker:*` | Start a RabbitMQ consumer (see table above) |
| `elasticsearch:index-products {--fresh} {--chunk=500}` | Bulk-index products into Elasticsearch |
| `db:seed-high-load` | Generate large datasets for performance testing |
| `benchmark:endpoints {--iterations=10}` | Benchmark key API endpoints |

---

## API Overview

All routes are prefixed with `/api`. Protected routes require a Bearer token issued at login.

| Area | Endpoints |
|---|---|
| **Auth** | `POST /login`, `POST /register`, `POST /forget-password`, `POST /password-reset`, `GET /user` |
| **Catalog** | `GET /products`, `GET /product/{id}`, `GET /product-details/{id}`, `GET /latest-products`, `GET /products/homepage-sections`, `GET /products/category/{slug}`, `GET /product/{category_slug}/{subcategory_slug}`, `GET /products/section/{sectionId}`, `GET /products/remark/{remark}` |
| **Recommendations** | `GET /related-product/{id}` — ML-ranked with SQL fallback |
| **Search** | `GET /search/{query}`, `GET /products/search/{query}` |
| **Categories & Sliders** | `GET /categories`, `GET /sliders`, `GET /sliders/active`, `GET /sliders/featured` |
| **Cart** | `GET /cart`, `POST /cart/add`, `PATCH /cart/update/{id}`, `DELETE /cart/remove/{id}`, `POST /coupons/apply` |
| **Orders** | `GET /orders`, `GET /orders/{id}`, `GET /orders/{id}/invoice`, `POST /orders` |
| **Payments** | `POST /payment/charge`, `POST /payment/refund`, `POST /payment/webhook` |
| **Reviews** | `GET /products/{id}/reviews`, `POST /reviews`, `PATCH /reviews/{id}`, `DELETE /reviews/{id}` |
| **Notifications** | `GET /notifications`, `PUT /notifications/{id}/read`, `DELETE /notifications/{id}` |
| **Content & Settings** | `GET /settings`, `GET /content/{type}`, `POST /post-contact` |
| **Health** | `GET /health/notifications` |

Run `php artisan route:list --path=api` for the complete, authoritative list.

---

## Payments

```mermaid
flowchart LR
    REQ["POST /payment/charge"] --> FACT["PaymentGatewayFactory"]
    FACT --> GW{"Stripe · Paymob · MyFatoorah"}
    REQ --> CHAIN["PaymentProcessor<br/>Validation → Retry → Logging"]
    CHAIN --> GW
    HOOK["POST /payment/webhook"] --> IDEM["IdempotencyHandler"]
    IDEM --> SETTLE["OrderSettlementService"]
```

- **Gateway Factory** selects the provider per request.
- **Chain of Responsibility** handlers validate input, retry transient failures, and log every attempt.
- **Idempotency** (`idempotent_transactions` table) guarantees each webhook settles an order exactly once.

See [docs/PAYMENT_SYSTEM_ARCHITECTURE.md](../docs/PAYMENT_SYSTEM_ARCHITECTURE.md) for details.

---

## ML Recommendations

`GET /api/related-product/{id}` is powered by `App\Services\ML\RecommendationService`:

1. Returns cached recommendations when available (`ML_RECOMMENDATION_CACHE_TTL`).
2. Otherwise calls the FastAPI service with a strict `ML_SERVICE_TIMEOUT` (default 1.5 s).
3. Hydrates products in ML rank order and attaches a `recommendation` object (`match_pct`, `hybrid_score`, `content_score`, `copurchase_score`, `reason`).
4. Falls back to a same-category SQL query if the ML service is disabled, offline, or slow. Failures are never cached.

See [ml-service/README.md](../ml-service/README.md) and the [ML Recommendation Engine Guide](../docs/ML_RECOMMENDATION_ENGINE_GUIDE.md).

---

## Admin Dashboard

Available at `/admin` (authenticated admins only):

- Revenue KPIs with **7D / 30D / 90D** range switching and CSV sales export
- Order fulfillment funnel and payment gateway mix
- Abandoned cart radar, VIP customers (CLV) and repeat-purchase rate
- One-click **Flash Sale** coupon launcher and active coupon tracker
- Product, category, section, slider, and image management
- Orders with status timeline and PDF invoices
- Customers, reviews, contacts, and notifications
- Roles & permissions (RBAC)
- Global search, live notifications, and dark / light mode

---

## Troubleshooting

| Issue | Resolution |
|---|---|
| `Class "Modules\..." not found` | Run `composer dump-autoload`. |
| IDE reports `Undefined type Illuminate\...` | Open `backend/` as the workspace root, or point your PHP language server at `backend/vendor`. |
| `artisan` deprecation loops on PHP 8.4+ | Laravel 10 targets PHP 8.1–8.3. Use PHP 8.2/8.3, or run `composer dump-autoload --no-scripts`. |
| Related products lack a `recommendation` field | The ML service is offline or disabled — the SQL fallback is active. Check `http://127.0.0.1:8001/health`. |
| Workers cannot connect to RabbitMQ | Ensure RabbitMQ is running (`docker compose up -d rabbitmq`) and run `php artisan rabbitmq:setup`. |
| Search returns MySQL results only | Start Elasticsearch and run `php artisan elasticsearch:index-products --fresh`. |
