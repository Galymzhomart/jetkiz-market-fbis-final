# Jetkiz Market — one system, one database

FBIS final project (KBTU). **Jetkiz Market** is a *fictional, representative composite* small grocery delivery service in
Almaty with its own dark store (warehouse), ~8 main suppliers, couriers, packers, a dispatcher and a manager.
It grows out of our Endterm project *Jetkiz Delivery* (which delivered from restaurants).
**All data is synthetic (seed 42). Payment is TEST MODE only — no real money, no real cards.**

> Client's words: *"Our work is slow, our customers are not satisfied with our service and our competitors are growing."*
> The system fixes three problems: (1) slow manual orders and packing, (2) products run out / no reorder in time,
> (3) customers leave — no personal offers, late deliveries because of bad addresses.

**Live app:** https://jetkiz-market.streamlit.app  ·  Main file for deploy: `streamlit_app.py`

## Demo accounts

| Role | Username / password | What you see |
|---|---|---|
| Customer (regular) | `customer1` / `customer123` | shop, cart, orders, profile |
| Customer (**At risk** group) | `customer2` / `customer123` | same, plus the **COMEBACK15** promo (−15%) |
| Staff (warehouse + courier desk) | `staff1` / `staff123` | packing queue, couriers & delivery, warehouse |
| Manager | `manager1` / `manager123` | dashboard, supply chain, CRM, AI forecast, users |

Each role sees only its own pages, and every page checks the role again (not only the menu). New customers can register on the login page.

## Run locally

1. Install Python 3.12. Double-click **`start_demo.bat`** (first start installs libraries, 2–4 min), open http://localhost:8501.
   Manual way: `pip install -r requirements.txt` then `streamlit run streamlit_app.py`.
2. The database `db/jetkiz_market.db` is in the repo. If the file is missing, the app creates and fills it by itself (needs ~3 s).
3. **`reset_demo.bat`** (or `python db/generate_data.py`) resets all data to the starting demo state. Do this before every demo.
   On the cloud (no .bat): log in as `manager1` → **Demo tools** → tick "I understand" → **Reset demo data**. The database is shared by all users, so reset right before the defense.
4. On a phone in the same Wi-Fi: open the *Network URL* that Streamlit prints. Customer pages are made for a phone screen.
5. Tests: `pip install -r requirements-dev.txt` then `python -m pytest -q` (logic + every page for every role).

## Test the demo story (≈ 5 min, one story across all parts)

**Before you start:** log in as `manager1` → Demo tools → Reset demo data (customer2 must be *At risk*, Eggs just above the reorder point).

| # | Who | Do this | You should see |
|---|---|---|---|
| 1 | `customer2` (phone) | Log in | Promo banner **COMEBACK15 −15%** (group *At risk*) |
| 2 | `customer2` | Shop → search `Eggs` → badge "Only 37 left" → **Add** | Cart opens with promo discount line |
| 3 | `customer2` | Cart: quantity **8**, saved address, pay with **test card** `1111 …` → declined; then `4242 4242 4242 4242` | "TEST MODE" banner; order paid; stock of Eggs 37 → 29 |
| 4 | `staff1` | Warehouse & stock | 🔴 **LOW STOCK** list now contains Eggs (29 ≤ reorder point 31) — 4 items instead of 3 |
| 5 | `staff1` | Packing queue → **Start packing** → **Packed → ready** | Order status `packing` → `ready` |
| 6 | `staff1` | Couriers & delivery → **Assign recommended courier** → *Courier screen* → **Picked up** → **Delivered** | `ready` → `out_for_delivery` → `delivered` |
| 7 | `customer2` | My orders | Timeline with a time for every step, courier name |
| 8 | `manager1` | Dashboard | Revenue and orders up; **Low-stock items = 4**; "Promo codes used today = 1" |
| 9 | `manager1` | Supply chain → Reorder suggestions | Eggs: suggested quantity from the **AI forecast** + supplier. **Create purchase order** (draft) |
| 10 | `manager1` | Purchase orders → **Mark as sent** | PO `draft → sent` |
| 11 | `staff1` | Warehouse → **Receive goods** | Stock grows (movement `purchase_receipt`); the Eggs alert disappears |
| 12 | `manager1` | CRM & promos | Promo usage counter +1; customer2 moved from *At risk* to *Regular* |

## Requirement → where in the system

| Requirement (course topic) | Where |
|---|---|
| **Core data & ERP** — one DB: customers, products, suppliers, orders, stock; new order updates stock and sales | `db/schema.sql` (20 tables); `db_utils.place_order` writes off stock (`stock_movements` type `sale`) and sales totals appear on the dashboard at once; tests `test_market.py` |
| **Main business process** with a status | `orders.status` + `order_status_history` (time of each step): new → paid → packing → ready → out_for_delivery → delivered (+ cancelled). Pages: Packing queue, Couriers & delivery, customer tracking timeline |
| **Supply chain** — low-stock alert, reorder suggestion, supplier list with lead times | Warehouse (red alert) + dashboard badge; Manager → Supply chain: alerts, reorder suggestions, purchase orders draft → sent → received, suppliers (20 suppliers: 8 main + 12 backup) |
| **CRM** — groups, history per customer, automatic promo | Manager → CRM & promos: New / Regular / VIP / At risk (simple rules), customer page, promo `COMEBACK15` shown to the customer and applied in the cart; `orders.promo_code`; usage counter |
| **Customer screens** (e-commerce + mobile, test payment, tracking) | Customer pages: Shop (categories, search, stock labels), Cart & checkout (address check, promo, delivery fee by zone, TEST payment), My orders (tracking + rating); phone layout tested at 390×844 |
| **Dashboard** — 4 numbers + decision | Manager → Dashboard: Revenue; Orders + on-time rate; Low-stock items; Repeat-customer rate; each with "Decision it supports"; "Today (live)" block |
| **AI feature** | Manager → AI demand forecast: Gradient Boosting vs seasonal baseline per product, MAE on a time split, 14-day chart; the forecast feeds the reorder quantity (human decides) |
| **Users and roles** — login for 3 roles | `users` table (PBKDF2 hashed passwords), login/logout, `st.navigation` per role + `require_role` on every page |
| 3 slides, who did what | `slides/Jetkiz_Market_Final.pptx` (built by `slides/build_slides.py`), `docs/who_did_what.md` |

## How the numbers are defined

- **Available stock** = on hand − reserved. **Low stock** = available ≤ reorder point.
- **Reorder quantity** = forecast demand over (supplier lead time + 7 review days) + safety stock − available − already on order.
- **Groups:** At risk = no order for 30+ days; VIP = 20+ orders or 150 000 ₸+; Regular = 2+ orders; New = 0–1 orders.
- **Revenue** = total of orders that are paid and not cancelled. **On-time** = delivered within 45 min of ordering.
  **Repeat-customer rate** = share of customers with 2+ orders in the selected period.
- **AI:** time split, last 21 days = test. MAE (units per product per day) is shown next to the baseline. On this synthetic data the
  model is only slightly better than the baseline per product-day — sales are random around a weekly pattern; we show it honestly.

## Deploy to Streamlit Community Cloud (EN, short)

1. Push this folder to a **public GitHub repo** (the file `db/jetkiz_market.db` is committed).
2. Go to https://share.streamlit.io → **New app** → choose the repo → branch `main` → main file path `streamlit_app.py`.
3. **Advanced settings** → Python version **3.12** → **Deploy**. The live link is at the top of this README.
4. Note: on the cloud the database is reset when the app restarts, and all users share one database. Use **Demo tools → Reset demo data** (manager1) before the demo.

### Деплой (RU, кратко)
1. Залить папку в публичный репозиторий GitHub (база `db/jetkiz_market.db` уже в репозитории).
2. share.streamlit.io → **New app** → репозиторий → ветка `main` → файл `streamlit_app.py`.
3. **Advanced settings** → Python **3.12** → **Deploy**. Ссылка на приложение уже в начале README.
4. После перезапуска приложения база возвращается к исходной (заказы, сделанные на демо, не сохраняются) — для защиты это нормально.

## Honest notes

- Company, people, suppliers and phone numbers are fictional; numbers are estimates or synthetic. Competitor facts on slide 2 are qualitative, from public sources.
- Payment: only public test card numbers are accepted; Kaspi is a simulation; cash is "pay to the courier". No payment API is connected.
- Stock `reserved` is used for a short moment during checkout; payment converts the reservation into a sale.
- We used an AI assistant (Claude) to help write code and documents. The team reviewed and tested the result.

Repository map: see `CLAUDE.md`. ERD: `diagrams/erd.mmd`. Screenshots of the demo story: `screenshots/`.

<!-- FBIS final project -->
