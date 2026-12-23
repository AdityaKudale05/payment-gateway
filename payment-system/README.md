# Payments API — multi-merchant Stripe Connect

A small, production-minded payment service built with **FastAPI + PostgreSQL +
Stripe**, with a **React** storefront and merchant console.

It supports **one-time payments**, **refunds**, and **subscriptions** across
**multiple merchants** (Stripe Connect destination charges) and **multiple
currencies**. Raw card data never touches this server — the frontend uses
**Stripe Elements** (tokenized/hosted fields), so you stay out of PCI scope.

---

## Table of contents

1. [Try it without a Stripe account](#try-it-without-a-stripe-account)
2. [Architecture & design decisions](#architecture--design-decisions)
3. [Project structure](#project-structure)
4. [Prerequisites](#prerequisites)
5. [Local setup](#local-setup)
6. [Seed data & run the flow](#seed-data--run-the-flow)
7. [Merchant console](#merchant-console)
8. [Testing the webhook with the Stripe CLI](#testing-the-webhook-with-the-stripe-cli)
9. [Subscriptions](#subscriptions)
10. [Refunds](#refunds)
11. [Running the tests](#running-the-tests)
12. [How the non-functional requirements are met](#how-the-non-functional-requirements-are-met)
13. [API reference](#api-reference)

---

## Try it without a Stripe account

Demo mode simulates Stripe, so checkout, declines, refunds and subscriptions all
work offline. Nothing is charged, and the app shows a banner saying so.

Follow [Local setup](#local-setup) with these values in `.env`:

```bash
DATABASE_URL=sqlite:///./payments.db
ADMIN_API_KEY=<any secret of 16+ characters>
DEMO_MODE=true
```

Then fill the empty database with sample merchants, products and past orders:

```bash
alembic upgrade head
python -m app.seed_demo
```

A simulated payment sends the same events through the same webhook handler that
real ones use; only the call to Stripe is replaced (`app/services/demo_gateway.py`).
The API refuses to start in demo mode with `APP_ENV=production` or a live key.

**Moving to real Stripe test keys:** set `DEMO_MODE=false` and start with a fresh
database. The sample merchants have made-up account ids that Stripe will reject.

---

## Architecture & design decisions

| Concern | Choice | Why |
|---|---|---|
| Tenancy | **Multi-merchant** via Stripe Connect **destination charges** | Funds settle to the merchant's connected account; the platform keeps an application fee. |
| Currency | **Multi-currency**, each product/order carries an ISO code | Zero-/three-decimal currencies handled in `app/utils/money.py`. |
| Money | **Integer minor units** (cents/paise) everywhere | Never floats — no rounding drift. |
| Card data | **Stripe Elements + PaymentIntents** | We only ever see a `client_secret`; card data goes straight to Stripe. |
| Idempotency | `processed_events` ledger + Stripe idempotency keys | Safe against Stripe's at-least-once webhook retries. |
| Transactions | State change + idempotency record commit **atomically** | No half-applied webhooks. |
| Admin access | One shared secret, `ADMIN_API_KEY`, sent as a bearer token | Guards refunds, catalogue edits and customer data; customer endpoints stay public. |
| Errors | Domain exceptions mapped centrally to HTTP codes | Services stay HTTP-agnostic. |
| Logging | **Structured JSON** with a per-request correlation id | Greppable, aggregator-friendly. |

The layers are cleanly separated:

```
routes/     HTTP layer — validation (Pydantic) + status codes only
services/   business logic + Stripe calls + transaction boundaries
models/     SQLAlchemy ORM entities
db/         engine, session, declarative base
schemas/    Pydantic request/response models
utils/      money & currency helpers
```

### The checkout flow

```
React → POST /checkout ─────────────► create pending Order + Stripe PaymentIntent
      ◄── client_secret + publishable_key
React → Stripe.js confirmPayment ───► card data goes DIRECTLY to Stripe (not us)
Stripe → POST /webhooks/stripe ─────► verify signature → mark Order paid/failed
React → GET /orders/{id} ───────────► authoritative status (set by the webhook)
```

The client **never sends a price**. The server always charges the amount stored
on the trusted `products` row, so a tampered request cannot change what is
charged.

---

## Project structure

```
payment-system/
├── app/
│   ├── main.py                 # FastAPI app: middleware, error handlers, routers
│   ├── config.py               # env-driven settings (pydantic-settings)
│   ├── logging_config.py       # structured JSON logging + request id
│   ├── errors.py               # domain exceptions
│   ├── security.py             # admin key check
│   ├── seed_demo.py            # sample data for demo mode
│   ├── db/                     # base, engine, session
│   ├── models/                 # merchant, product, order, refund, customer, subscription, processed_event
│   ├── schemas/                # Pydantic models
│   ├── services/               # stripe_client, demo_gateway, checkout, order, product, refund, stats, subscription, webhook
│   ├── routes/                 # products, checkout, orders, refunds, subscriptions, webhooks, admin, demo, health
│   └── utils/money.py          # integer-money + currency helpers
├── alembic/                    # migration environment + migrations
├── tests/                      # pytest suite (Stripe mocked)
├── frontend/src/               # React + Vite
│   ├── pages/                  # store, checkout, receipt
│   ├── pages/admin/            # merchant console
│   └── components/             # shared UI, revenue chart
├── requirements.txt
├── alembic.ini
├── pytest.ini
├── .env.example
└── README.md
```

---

## Prerequisites

- **Python 3.11+** (tested on 3.13 and 3.14)
- **PostgreSQL 13+**, or SQLite for trying it out
- **Node 20+** (for the React frontend)

For real payments you also need:

- A **Stripe account** in test mode + the **Stripe CLI**
  (<https://docs.stripe.com/stripe-cli>)
- For Connect testing, at least one **connected account** id (`acct_...`). In
  test mode you can create one quickly with:
  ```bash
  stripe accounts create --type=express
  ```

---

## Local setup

### 1. Backend

```bash
cd payment-system

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env             # then edit .env with your real values
```

Fill in `.env`:

- `DATABASE_URL` — e.g. `postgresql+psycopg://payments:payments@localhost:5432/payments`
- `STRIPE_SECRET_KEY`, `STRIPE_PUBLISHABLE_KEY` — from the Stripe Dashboard (test mode)
- `STRIPE_WEBHOOK_SECRET` — from `stripe listen` (see below)
- `PLATFORM_FEE_PERCENT` — application-fee % the platform keeps (e.g. `10`)
- `ADMIN_API_KEY` — a long random secret; you sign in to the console with it

Create the database and run migrations:

```bash
createdb payments                # or use your own Postgres tooling
alembic upgrade head
```

Run the API:

```bash
uvicorn app.main:app --reload
# → http://localhost:8000  (interactive docs at /docs)
```

### 2. Frontend

```bash
cd frontend
npm install
cp .env.example .env             # VITE_API_BASE_URL=http://localhost:8000
npm run dev
# → http://localhost:5173
```

---

## Seed data & run the flow

Create a merchant (uses an existing Connect account id) and a product. You can do
both in the [merchant console](#merchant-console), or with the API:

```bash
export ADMIN_API_KEY=...         # the value from .env

# 1) Register a merchant
curl -s localhost:8000/merchants -H "authorization: Bearer $ADMIN_API_KEY" \
  -H 'content-type: application/json' -d '{
  "name": "Acme Co",
  "stripe_account_id": "acct_123YOURCONNECTEDACCOUNT",
  "default_currency": "usd"
}'

# 2) Create a product ($20.00 = 2000 minor units) — use the merchant id above
curl -s localhost:8000/products -H "authorization: Bearer $ADMIN_API_KEY" \
  -H 'content-type: application/json' -d '{
  "merchant_id": "<MERCHANT_ID>",
  "name": "Premium Widget",
  "amount_minor": 2000,
  "currency": "usd"
}'
```

Now open <http://localhost:5173>, pick the product, and pay with a Stripe test
card (`4242 4242 4242 4242`, any future expiry, any CVC). The page confirms the
payment with Stripe, then polls `GET /orders/{id}` — which flips to `paid` once
the webhook lands.

---

## Merchant console

Open <http://localhost:5173/admin> and sign in with `ADMIN_API_KEY`. The key is
kept in the tab's session storage and is gone when the tab closes.

- **Overview**: sales, refunds, payment success rate and top products over 7, 30
  or 90 days. Currencies are never added together; pick one to view.
- **Orders**: search and filter, open an order, refund all or part of it.
- **Products**: add, edit, archive and restore. Archived products leave the store
  but stay on past orders.
- **Subscriptions**: see who is subscribed to what, and cancel.
- **Merchants**: register connected Stripe accounts.

---

## Testing the webhook with the Stripe CLI

The webhook must receive **raw** Stripe events and verify their signature. Use
the Stripe CLI to forward live test events to your local server:

```bash
# 1) Log in once
stripe login

# 2) Forward events to the local webhook endpoint.
#    This prints a signing secret (whsec_...). Put it in .env as
#    STRIPE_WEBHOOK_SECRET, then restart uvicorn.
stripe listen --forward-to localhost:8000/webhooks/stripe

# 3) In another terminal, trigger events:
stripe trigger payment_intent.succeeded
stripe trigger payment_intent.payment_failed
stripe trigger charge.refunded
```

You can also replay a real payment end-to-end by paying through the React page
while `stripe listen` is running — the CLI relays the genuine
`payment_intent.succeeded` for your PaymentIntent.

**Idempotency check:** re-send the same event (the CLI's `Resend` in the
Dashboard, or replaying the same id). The endpoint returns
`{"status": "duplicate"}` and the order is **not** processed twice.

> Note on Connect: subscription and connected-account events are delivered as
> Connect events (they carry an `account` field). Point the same
> `stripe listen --forward-to ...` at this endpoint; handlers look records up by
> Stripe id regardless of account, so they work for both platform and connected
> events.

---

## Subscriptions

Subscriptions run on the merchant's **connected account**. Create a product with a
`billing_interval` of `month` or `year` and the API creates the matching recurring
**Price** in Stripe, so the advertised price is always the one charged:

```bash
curl -s localhost:8000/products -H "authorization: Bearer $ADMIN_API_KEY" \
  -H 'content-type: application/json' -d '{
  "merchant_id": "<MERCHANT_ID>",
  "name": "Pro plan",
  "amount_minor": 900,
  "currency": "usd",
  "billing_interval": "month"
}'
```

It then appears in the store with a Subscribe button. To start a subscription
yourself, pass the `stripe_price_id` from the response:

```bash
curl -s localhost:8000/subscriptions -H 'content-type: application/json' -d '{
  "merchant_id": "<MERCHANT_ID>",
  "customer_email": "buyer@example.com",
  "stripe_price_id": "price_123..."
}'
```

The response includes a `client_secret` for the first invoice's PaymentIntent —
confirm it on the frontend exactly like a one-time payment. Subscription status
is then kept in sync by the `customer.subscription.*` and `invoice.*` webhooks.

A customer who already has the plan gets a `409` instead of being billed twice.
Cancel with `POST /subscriptions/{id}/cancel` (admin); it takes effect right away.

---

## Refunds

Refund a paid order (full when `amount_minor` is omitted, else partial):

```bash
# Full refund
curl -s localhost:8000/refunds -H "authorization: Bearer $ADMIN_API_KEY" \
  -H 'content-type: application/json' -d '{
  "order_id": "<ORDER_ID>"
}'

# Partial refund of 500 minor units
curl -s localhost:8000/refunds -H "authorization: Bearer $ADMIN_API_KEY" \
  -H 'content-type: application/json' -d '{
  "order_id": "<ORDER_ID>", "amount_minor": 500
}'
```

For Connect, the refund reverses the transfer to the connected account and
refunds the application fee, so both platform and merchant are made whole. A
full refund sets the order to `refunded`; the follow-up `charge.refunded`
webhook is idempotent and won't double-apply.

**Multiple partial refunds are safe.** The order tracks a cumulative
`refunded_amount_minor`, so refunds can never exceed the order total, and two
distinct partial refunds of the same amount never collide (each gets a unique
Stripe idempotency key). Pass an optional `client_request_id` to make a network
*retry* of one logical refund idempotent:

```bash
curl -s localhost:8000/refunds -H "authorization: Bearer $ADMIN_API_KEY" \
  -H 'content-type: application/json' -d '{
  "order_id": "<ORDER_ID>", "amount_minor": 500, "client_request_id": "req-abc-123"
}'
```

Each refund is stored in the `refunds` table. If Stripe rejects one it is marked
`failed` and the amount is available again. If Stripe never answers (a timeout),
the money may already be moving, so it stays `pending` with the amount held until
you retry it, either from the order page or with the same `client_request_id`.

---

## Running the tests

The suite mocks all Stripe calls, so **no network or Stripe account is needed**.
It uses an in-memory SQLite database.

```bash
pip install -r requirements.txt      # includes pytest
pytest
```

Covered:

- **Order creation** (`tests/test_checkout.py`) — pending order + PaymentIntent,
  correct amount/fee, unknown product → 404, bad quantity → 422, status lookup.
- **Webhook handling** (`tests/test_webhook.py`) — succeeded/failed/refunded
  transitions, **duplicate event ignored**, `failed` never overrides `paid`,
  missing/invalid signature → 400, unknown event type still recorded.
- **Refunds** (`tests/test_refunds.py`) — full/partial, over-refund → 422,
  refunding a pending/refunded order → 409, retries counted once, rejected vs
  unconfirmed refunds.
- **Subscriptions** (`tests/test_subscriptions.py`) — creation, no double billing,
  cancel and re-subscribe, out-of-order events.
- **Admin** (`tests/test_admin.py`) — every privileged endpoint rejects missing and
  wrong keys, catalogue edits, order search, dashboard figures.
- **Demo mode** (`tests/test_demo.py`) — complete flows, off by default, and never
  able to touch a real payment.
- **Money/currency** (`tests/test_money.py`) — normalization, zero-/three-decimal
  rules, positive-amount and bool-rejection edge cases.

---

## How the non-functional requirements are met

- **Idempotency** — every webhook writes its `evt_...` id into `processed_events`
  (primary key) inside the same transaction that mutates state. A duplicate
  delivery hits the PK constraint and is skipped. Stripe mutating calls also pass
  explicit idempotency keys. State transitions are written to be idempotent
  (e.g. re-applying `paid` or `refunded` is a no-op; a stray `failed` never
  downgrades a `paid` order).
- **Transactions** — order/subscription state changes and the idempotency record
  commit atomically; any handler error rolls back and returns non-2xx so Stripe
  retries. Order rows are locked with `SELECT ... FOR UPDATE` to serialize
  concurrent webhook/refund access. The refund path *reserves* the amount under a
  short lock and releases it **before** the Stripe network call (compensating on
  failure), so the lock is never held across I/O.
- **Out-of-order events** — subscription webhooks carry Stripe's `created`
  timestamp; a stale event older than the last one applied is dropped, so a late
  `updated` can't resurrect a canceled subscription. The webhook endpoint runs
  its blocking DB work in a threadpool so it never stalls the event loop.
- **Money as integers** — amounts are `BigInteger` minor units end-to-end;
  fee math is integer-only (basis points). Currency decimal rules live in one
  place.
- **Structured logging & error handling** — JSON logs with a per-request
  correlation id; domain exceptions are mapped to HTTP codes in one place;
  internal errors never leak details to the client.
- **Input validation** — Pydantic v2 models validate every request body, with a
  custom currency validator and positive-amount constraints.
- **Access control** — refunds, catalogue changes, cancellations and all listings
  need the admin key, compared in constant time. The public order lookup leaves out
  the customer's email.
- **Secrets** — all secrets come from environment variables via
  `pydantic-settings`; nothing is hardcoded. `.env` is git-ignored;
  `.env.example` documents every variable.

---

## API reference

| Method | Path | Purpose |
|---|---|---|
| `GET`  | `/health`, `/health/ready` | Liveness / readiness |
| `GET`  | `/config` | Whether demo mode is on |
| `POST` | `/merchants` 🔒 | Register a merchant (connected account) |
| `GET`  | `/products` | List active products (`?merchant_id=` optional) |
| `GET`  | `/products/{id}` | Look up one active product |
| `POST` | `/products` 🔒 | Create a product (price in minor units) |
| `PATCH` | `/products/{id}` 🔒 | Edit, archive or restore a product |
| `POST` | `/checkout` | Create pending order + PaymentIntent, return client secret |
| `GET`  | `/orders/{id}` | Look up an order's status |
| `POST` | `/refunds` 🔒 | Refund an order (full or partial) |
| `POST` | `/subscriptions` | Create a subscription, return first-payment secret |
| `GET`  | `/subscriptions/{id}` | Look up a subscription |
| `POST` | `/subscriptions/{id}/cancel` 🔒 | Cancel a subscription immediately |
| `POST` | `/webhooks/stripe` | Receive & verify Stripe events (idempotent) |
| `GET`  | `/admin/stats` 🔒 | Dashboard figures (`?days=`, `?currency=`) |
| `GET`  | `/admin/orders`, `/admin/orders/{id}` 🔒 | Search orders; one order with its refunds |
| `GET`  | `/admin/products`, `/admin/merchants`, `/admin/subscriptions` 🔒 | Full listings |
| `POST` | `/demo/orders/{id}/pay`, `/demo/subscriptions/{id}/pay` | Simulated payment (404 unless `DEMO_MODE=true`) |

🔒 needs `Authorization: Bearer <ADMIN_API_KEY>`.

Interactive OpenAPI docs are served at `/docs` when the app is running.
