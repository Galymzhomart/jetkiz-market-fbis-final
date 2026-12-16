# Jetkiz Market — who did what

Team of 5 · FBIS final project · every member can explain and change any part of the system.

| Member | Role | Part of the system (what they built / own) |
|---|---|---|
| **Alikhan Murat** | Data & ERP | Database design (`schema.sql`, 20 tables, ERD), 60 products and categories, inventory and stock movements, synthetic data generator (seed 42), order → stock write-off logic, tests of this logic |
| **Adiz Ashirbekov** | Business process & supply chain | Order statuses and timestamps (new → paid → packing → ready → out for delivery → delivered), packing queue, courier assignment, low-stock alert, reorder suggestion, supplier list, purchase orders (draft → sent → received) |
| **Galymzhomart Bekmuratov** | Customer side · demo lead | Login and 3 roles, catalog, cart, address check, TEST payment, order tracking, mobile layout, CRM screens and the automatic promo; leads the live demo |
| **Didar Bakir** | BI & AI | Dashboard (4 numbers, "decision it supports", today live), demand forecast model (Gradient Boosting vs baseline, MAE), forecast → reorder link |
| **Nuraslanbek Yessentur** | Business & presentation · team lead | 3 slides (company and problems, competitors, 12-month plan), speaker notes, defense planning |

**Use of AI:** we used an AI assistant (Claude, by Anthropic) to speed up writing code, tests and documents. The team reviewed,
ran and tested everything, and each member can explain their part. Data is synthetic; payment is in test mode.
