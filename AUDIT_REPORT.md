    # Smart Agric — PHASE 1 AUDIT REPORT

_Generated from a full read of the codebase plus live probes against the real MySQL database (read-only) and a seeded throw-away SQLite copy._

## 1. What the project actually is

| Area     | Reality                                                                                                                                                                                                  |
| -------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Django   | 6.0.7, venv `food/`, Python 3.14                                                                                                                                                                         |
| Apps     | `agric` (project) + `agricapp` (single app for everything)                                                                                                                                               |
| Database | **MySQL** `agric_db` — live, reachable, migrations `0001`–`0004` all applied, **no drift**. 10 users, 2 products, 1 order, 1 driver. Nothing to reset.                                                   |
| Frontend | **One SPA template** `agricapp/templates/index.html` (1,244 lines) + `static/script.js` (2,523 lines) + `static/Style.css`. All four role dashboards are `<section>`s toggled by `body[data-role]`.      |
| API      | DRF + SimpleJWT for the SPA (`/api/...`), plus a legacy `driver_views.py`/`forms.py` set of **classic server-rendered pages** under `/driver/` and `/transport/` that were never wired to the SPA.       |
| Auth     | Two parallel logins: `agricapp/auth_api.py` `api_login` (session + JWT, frontend uses this) and `agric/urls.py` `CustomTokenObtainPairView` (JWT only). `csrf_exempt` is applied to both auth endpoints. |
| Messages | `Message` model exists (sender/recipient/product/body/is_read). **`sendContact()` is undefined → JS exception** in production. Tests passed only because the QA probe called `sendContactMessage()`.     |

## 2. What is already WORKING (keep it, don't rebuild)

- Login/registration for **all three roles** with document uploads (`api_signup` handles FormData).
- Registration validation (email uniqueness, password length, role whitelist).
- Guest browsing of `/api/products/` (already returns 200 anonymously).
- Product create is farmer-only; buyer POST is correctly blocked (403). ✅ backend permission works.
- Order create is buyer-only; guest order returns 401. ✅
- Farmer sees only orders on their own products (`/api/orders/incoming/` is scoped).
- Admin API (`/api/admin/*`) returns 403 for non-admins. ✅
- Driver accept/decline of transport jobs with capacity check + row lock (`select_for_update`). ✅
- Token-based session restore, logout, toast, marketplace search/filter/sort, compare prices, farming tips, weather, disease detection, agronomist Q&A.
- Favorite farms, buyer insights, Chart.js sales chart.

## 3. What is BROKEN — evidence

| #   | Problem                                                                                                                                                                                                                                                                                                                                                                          | Evidence                                                                          | Phase |
| --- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------- | ----- |
| B1  | **`/driver/dashboard/` and every `/driver/*` + `/transport/find-driver/` page crash**: `TemplateDoesNotExist` — the `templates/driver/` and `templates/transport/` folders do not exist (the `templates/` dir itself is empty). 21 `render()` calls in `driver_views.py` point at nothing. Dead code, but a real crash if anything links there.                                  | probe printed `TemplateDoesNotExist: driver/dashboard.html` for all 6 routes      | 8     |
| B2  | **Driver dashboard is read-only** — no vehicle add/edit/delete, no accept/reject button wired to a _vehicle selection_, no delivery status updates, no profile edit, no avatar upload. There is no `/api/vehicles/` endpoint (404).                                                                                                                                              | probe `Driver vehicles API exists -> 404`                                         | 8     |
| B3  | **Seller cannot reply to buyers.** `view-messages` renders every message as a flat list; there is no conversation view, no reply box. `sendContactMessage` is the only send path and it is buyer→farmer only.                                                                                                                                                                    | `script.js` 1384–1432                                                             | 5     |
| B4  | **Contact Farmer → "Send Message" button throws.** `sendContact()` is not defined anywhere → `Uncaught ReferenceError`; the modal does nothing. `sendContactMessage` exists but is never bound.                                                                                                                                                                                  | `index.html:1192 onclick="sendContact()"`; no `function sendContact` in script.js | 5     |
| B5  | **Seller "Mark paid" sets revenue without any payment.** `PATCH /api/orders/{id}/status/` accepts `paid` from a farmer; there is no transaction record, no paid_at, no double-count protection. Your revenue can be faked by the seller.                                                                                                                                         | probe: `Order status paid via farmer -> 200`                                      | 4     |
| B6  | **Sales analytics are thin and partly hardcoded.** Only 6-month income + top crop. No paid/pending/completed/cancelled counts, no best-sellers list, no recent transactions. "Demand Forecast ↑ Chilies Rising" is **hardcoded text**. Homepage "Settle Up" button just shows a fake toast.                                                                                      | `index.html:831`, `script.js:614`                                                 | 5     |
| B7  | **Product images are random.** `productThumb()` maps _any_ product name to Unsplash stock photos — spinach can show a cabbage, any unknown crop gets a random farm photo. No upload input in the Add Product form, no image validation, no placeholder. Both real products have **no image** (`Products with image: 0/2`).                                                       | `script.js:878–887`                                                               | 10    |
| B8  | **Products cannot be edited/deleted/stock-updated** from the seller UI. `My Products` is a bare table.                                                                                                                                                                                                                                                                           | `index.html:754`                                                                  | 5, 10 |
| B9  | **Generic default profile image.** `<img src="https://images.unsplash.com/photo-1633332755192-...">` is hardcoded in the top-right of every dashboard — a stranger's face on all accounts. No upload path anywhere.                                                                                                                                                              | `index.html:485`                                                                  | 10    |
| B10 | **"Find Driver" sends buyers to driver registration.** Hero button runs `scrollToAuth('signup'); pickRole('driver')`. `find_driver` view is `@login_required` and renders a non-existent template. There is **no buyer-facing way to browse verified drivers or request a delivery**.                                                                                            | `index.html:115`                                                                  | 9     |
| B11 | **No admin dashboard**. Admin sidebar points at 9 views that only render 4 counters, a raw `verify` toggle and CRUD lists. No revenue, no driver verification, no payment management, no order approval, no charts, no pagination, no deactivate/deactivate. No way to review uploaded ID documents in-app. No user in the DB can currently reach it (`role='admin'` count = 0). | `index.html:945`, `views.py:415`                                                  | 7     |
| B12 | **Login/registration notifications are wrong/absent.** Wrong password shows DRF-style validation JSON in a red box; success is a 3 s toast; no "Invalid credentials…" wording, no role-based redirect message for buyers. Admin is redirected to `/admin/` (Django admin), not the app admin dashboard.                                                                          | `script.js:674`, `auth_api.py:231`                                                | 11    |
| B13 | **Homepage**: phone mockup in the footer (`sa-phone-mockup`) — you asked for it removed; hero image is a fixed `min-height:455px` banner with narrow `max-width:550px` copy; `sa-container` capped at 1260 px; big dead gap under the hero on wide screens. No marketplace preview on the public page. "Find a Driver" and "Browse Farm Produce" are dead-ends.                  | `Style.css:542`, `index.html:440`                                                 | 11    |
| B14 | **`MEDIA_URL = 'media/'`** — missing leading slash → `image.url` becomes a _relative_ URL, so images break on `/api/…` or any nested route. `ALLOWED_HOSTS = []` (admin/debug pages break on LAN). `SECRET_KEY`, MySQL password hardcoded in `settings.py`.                                                                                                                      | `settings.py:128–132`                                                             | 2     |
| B15 | **No payment system at all.** No model, no endpoint, no callback, no delivery fee, no admin approval step. `Order.status='paid'` is both the payment flag and the workflow flag. `DriverEarning.payment_reference` says "M-Pesa transaction ID" but nothing writes it.                                                                                                           | whole codebase                                                                    | 3, 4  |
| B16 | **`csrf_exempt` on `/api/auth/signup/` and `/api/auth/login/`** → CSRF protection can be bypassed on session-authenticated requests.                                                                                                                                                                                                                                             | `auth_api.py:22,176`                                                              | 2     |
| B17 | Messages: `MessageViewSet` is a full `ModelViewSet` (PUT/DELETE/update allowed by DRF unless `http_method_names` — it _is_ limited to get/post/patch, good) but **there is no ownership check on `PATCH`**; any user can flip `is_read` on any message id.                                                                                                                       | `views.py:262`                                                                    | 5     |
| B18 | Legacy `/api/auth/login/` (SimpleJWT) `check` → probe `Legacy JWT login accepts email-as-username -> 400` (fails when the `username` field holds an email; it works only when `CustomTokenObtainPairSerializer` rewrites `attrs`). Confusing duplicate endpoint.                                                                                                                 | `views.py:60–89`                                                                  | 2     |
| B19 | `available_jobs` filters with `Sum("max_capacity_kg")` instead of `Max`, and `pickup_town=driver.town` exact match → most jobs invisibly disappear.                                                                                                                                                                                                                              | `driver_views.py:227–240`                                                         | 8     |
| B20 | `SafeDelete`: deleting a product uses `on_delete=PROTECT` on orders → a 500, not a friendly error. Deleting a vehicle used by an assignment → SET_NULL (ok) but no guard.                                                                                                                                                                                                        | `models.py:140`                                                                   | 5, 10 |

## 4. Data-integrity constraints I will respect

- **No destructive migration.** All schema changes will be additive (`null=True`/defaults), preserving every existing row.
- `Order.status` keeps its existing values; payment becomes a **separate** `payment_status` field, and approval a **separate** `approval_status` — exactly as you asked (payment ≠ approval).
- No product/order/user rows will be deleted by any migration.
- One data migration will set `paid_at`/`payment_status='paid'` for the **existing** order that is already `status='paid'` (it was placed before there was a payment record) so analytics stay correct. It is idempotent.

## 5. Build order (matches your PHASE list)

PHASE 2 config/security → PHASE 3 models+migration → PHASE 4 M-Pesa → PHASE 5 seller messaging/analytics/products → PHASE 6 public marketplace → PHASE 7 admin → PHASE 8 driver → PHASE 9 find driver → PHASE 10 images → PHASE 11 auth UX + homepage → PHASE 12 testing.

## 6. What I need from you for M-Pesa (do not invent)

I cannot generate these; the sandbox requires **your own app's** credentials from <https://developer.safaricom.co.ke>:

1. `MPESA_CONSUMER_KEY` — from your Daraja app's "Keys" tab.
2. `MPESA_CONSUMER_SECRET` — same tab.
3. `MPESA_PASSKEY` — Lipa na M-Pesa Online passkey (sandbox test passkey is documented per app).
4. `MPESA_SHORTCODE` — `174379` is the **standard Daraja sandbox test shortcode**; it works for STK Push **PayBill** in sandbox. It is **not** a production Till.
5. An **HTTPS callback URL**: run `ngrok http 8000` and paste the `https://xxxx.ngrok-free.app/api/payments/mpesa/callback/`.
6. A sandbox test MSISDN (e.g. `254708374149`).

Because `174379` is a PayBill sandbox shortcode, the STK transaction type will be **`CustomerPayBillOnline`** (Buy Goods/Till `CustomerBuyGoodsOnline` needs a real Till shortcode + its own passkey). The code will choose the type from one env var (`MPESA_TRANSACTION_TYPE`) and validate the shortcode, so switching to your real Till later is a one-line change.

Until keys are supplied, the app runs with `MPESA_MODE=simulate` — a **dev-only** emulator that posts a _realistic callback payload to the real callback endpoint_ so I can test the entire pipeline (dedupe, amount check, approval workflow). It refuses to run when `MPESA_ENVIRONMENT=production`.
