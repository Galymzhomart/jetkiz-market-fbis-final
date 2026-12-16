"""Reference data for Jetkiz Market (SYNTHETIC / fictional). Prices in KZT.

Jetkiz Market = a representative composite dark-store grocery delivery service in Almaty.
All supplier names, people and phone numbers are fictional.
"""
from datetime import date, timedelta

# The history ends yesterday, so "last 30 days" and "today (live)" on the dashboard are always meaningful.
HISTORY_END = date.today() - timedelta(days=1)
HISTORY_START = HISTORY_END - timedelta(days=90)          # 91 days = ~3 months
PROMISED_MIN = 45              # promised delivery time, minutes (estimate)
ORDERS_PER_COURIER_HOUR = 3    # courier experience: ~25 orders per 8-hour shift
REVIEW_PERIOD_DAYS = 7         # we review stock once a week -> used in the reorder formula

# zone_id: (name, area_type, address_difficulty, delivery_fee_kzt, center_lat, center_lon, demand_share)
ZONES = {
    1: ("Almaly", "central", 0.04, 700, 43.2520, 76.9120, 0.18),
    2: ("Bostandyk", "mixed", 0.06, 700, 43.2250, 76.9200, 0.19),
    3: ("Medeu", "mixed", 0.09, 800, 43.2400, 76.9600, 0.12),
    4: ("Auezov", "mixed", 0.07, 800, 43.2300, 76.8500, 0.16),
    5: ("Zhetysu", "mixed", 0.08, 900, 43.2900, 76.9300, 0.09),
    6: ("Turksib", "private_sector", 0.14, 1000, 43.3300, 76.9500, 0.07),
    7: ("Nauryzbay", "private_sector", 0.18, 1200, 43.1900, 76.8000, 0.07),
    8: ("Alatau", "new_residential", 0.16, 1100, 43.2800, 76.8300, 0.12),
}
FREE_DELIVERY_FROM_KZT = 15000

CATEGORIES = [  # (name, icon, main supplier lead time in days)
    ("Dairy & Eggs", "🥛"), ("Bakery", "🍞"), ("Fruits & Vegetables", "🍎"), ("Meat & Poultry", "🍗"),
    ("Grocery", "🍚"), ("Drinks", "🥤"), ("Snacks & Sweets", "🍫"), ("Household", "🧽"),
]

# name, category index (0-based), price, unit, relative popularity
PRODUCTS = [
    ("Milk 1 L", 0, 520, "pcs", 20), ("Kefir 1 L", 0, 480, "pcs", 8), ("Ayran 0.5 L", 0, 350, "pcs", 5),
    ("Yogurt natural 400 g", 0, 430, "pcs", 7), ("Sour cream 20% 400 g", 0, 620, "pcs", 5),
    ("Butter 200 g", 0, 1300, "pcs", 5), ("Cottage cheese 300 g", 0, 900, "pcs", 4),
    ("Gouda cheese 300 g", 0, 1900, "pcs", 5), ("Eggs (10 pcs)", 0, 900, "pack", 18),
    ("White bread", 1, 250, "pcs", 22), ("Lavash 3 pcs", 1, 300, "pack", 6), ("Baguette", 1, 350, "pcs", 5),
    ("Samsa", 1, 650, "pcs", 4), ("Croissant", 1, 450, "pcs", 5),
    ("Apples 1 kg", 2, 850, "kg", 9), ("Bananas 1 kg", 2, 1100, "kg", 9), ("Tomatoes 1 kg", 2, 1200, "kg", 8),
    ("Cucumbers 1 kg", 2, 900, "kg", 8), ("Potatoes 1 kg", 2, 350, "kg", 12), ("Onions 1 kg", 2, 250, "kg", 9),
    ("Carrots 1 kg", 2, 300, "kg", 7), ("Lemons 500 g", 2, 800, "pack", 3), ("Oranges 1 kg", 2, 1200, "kg", 5),
    ("Fresh herbs bunch", 2, 300, "pcs", 4), ("Frozen vegetables 400 g", 2, 1100, "pack", 3),
    ("Chicken fillet 1 kg", 3, 2600, "kg", 10), ("Ground beef 1 kg", 3, 3800, "kg", 5),
    ("Lamb 1 kg", 3, 4200, "kg", 2), ("Doctor sausage 400 g", 3, 1700, "pcs", 5),
    ("Kazy horse sausage 500 g", 3, 4500, "pcs", 1), ("Frozen dumplings 1 kg", 3, 2100, "pack", 4),
    ("Rice 1 kg", 4, 700, "kg", 8), ("Buckwheat 800 g", 4, 900, "pack", 6), ("Pasta 400 g", 4, 450, "pack", 7),
    ("Flour 2 kg", 4, 800, "pack", 4), ("Sugar 1 kg", 4, 550, "kg", 7), ("Salt 1 kg", 4, 150, "kg", 3),
    ("Sunflower oil 1 L", 4, 1100, "pcs", 8), ("Tea 100 bags", 4, 1500, "pack", 6),
    ("Instant coffee 100 g", 4, 2200, "pcs", 3), ("Canned tuna 185 g", 4, 1000, "pcs", 3),
    ("Water 5 L", 5, 600, "pcs", 10), ("Water 1.5 L", 5, 200, "pcs", 9), ("Cola 1.5 L", 5, 650, "pcs", 6),
    ("Apple juice 1 L", 5, 750, "pcs", 5), ("Kumys 1 L", 5, 1200, "pcs", 2), ("Iced tea 0.5 L", 5, 400, "pcs", 4),
    ("Chocolate bar 100 g", 6, 650, "pcs", 7), ("Cookies 300 g", 6, 700, "pack", 5),
    ("Potato chips 150 g", 6, 900, "pack", 5), ("Nuts mix 200 g", 6, 1800, "pack", 2),
    ("Dried apricots 300 g", 6, 1500, "pack", 3), ("Halva 300 g", 6, 900, "pack", 2),
    ("Dish soap 500 ml", 7, 900, "pcs", 3), ("Laundry powder 3 kg", 7, 3200, "pack", 2),
    ("Toilet paper 8 rolls", 7, 1800, "pack", 4), ("Paper towels 2 rolls", 7, 700, "pack", 3),
    ("Trash bags 30 pcs", 7, 600, "pack", 3), ("Sponges 5 pcs", 7, 400, "pack", 2),
]

# 8 main suppliers (one per category) + 12 backup suppliers. All fictional.
# (name, category index or None, lead time days, tier)
SUPPLIERS = [
    ("Alatau Dairy LLP", 0, 2, "main"), ("Almaty Bread Factory", 1, 1, "main"),
    ("Zhetysu Fresh Farms", 2, 2, "main"), ("Steppe Meat Trade", 3, 3, "main"),
    ("Silk Road Grain & Oil", 4, 5, "main"), ("Tian Shan Beverages", 5, 4, "main"),
    ("Sweet Dala Confectionery", 6, 6, "main"), ("Clean Home Distribution", 7, 7, "main"),
    ("Kapchagay Dairy Co", 0, 3, "backup"), ("Baursak & Co Bakery", 1, 2, "backup"),
    ("Talgar Orchards", 2, 3, "backup"), ("Karasai Poultry", 3, 2, "backup"),
    ("Turkestan Wholesale Foods", 4, 4, "backup"), ("Issyk Springs Drinks", 5, 3, "backup"),
    ("Nut & Fruit Bazaar", 6, 5, "backup"), ("EcoHouse Supplies", 7, 5, "backup"),
    ("Almaty Cash&Carry Wholesale", None, 2, "backup"), ("Green Valley Greens", 2, 1, "backup"),
    ("Nomad Foods Distribution", None, 4, "backup"), ("Kok-Tobe Trading", None, 3, "backup"),
]

FIRST_NAMES = [
    "Aigerim", "Aruzhan", "Dana", "Madina", "Aliya", "Zhanna", "Saule", "Asel", "Kamila", "Dinara", "Anel", "Tomiris",
    "Anna", "Olga", "Elena", "Yulia", "Daniyar", "Yerlan", "Nurlan", "Arman", "Askar", "Bauyrzhan", "Timur", "Azamat",
    "Alibek", "Sanzhar", "Dias", "Miras", "Ruslan", "Marat", "Dmitry", "Sergey", "Igor", "Alexey", "Rustem", "Yerbol",
]
LAST_NAMES = [
    "Akhmetov", "Seitkali", "Nurlanov", "Zhaksylyk", "Omarov", "Bekov", "Ismailov", "Tulegenov", "Abenov", "Kassym",
    "Sadykov", "Mukhamedov", "Karimov", "Ivanov", "Petrov", "Kim", "Li", "Utegenov", "Zhumabay", "Serikbay",
    "Temirkhan", "Yessenov", "Baimukhamet", "Smagulov", "Kuanysh",
]

STREETS = {
    1: ["Abylai Khan ave", "Tole Bi st", "Zheltoksan st", "Kazybek Bi st", "Bogenbai Batyr st"],
    2: ["Al-Farabi ave", "Timiryazev st", "Rozybakiev st", "Zhandosov st", "Satpayev st"],
    3: ["Dostyk ave", "Kunaev st", "Samal-2 mkr", "Medeu st", "Kok-Tobe st"],
    4: ["Abay ave", "Altynsarin ave", "Aksai-2 mkr", "Zhubanov st", "Momyshuly st"],
    5: ["Suyunbai ave", "Raimbek ave", "Kudryavtsev st", "Ermekov st", "Bekmakhanov st"],
    6: ["Turksib st", "Kazybaev st", "Sholokhov st", "Zhansugurov st", "Bekov st"],
    7: ["Shugyla mkr", "Kalkaman-2", "Altyn Besik st", "Nauryzbay Batyr st", "Akzhar st"],
    8: ["Shanyrak-2 mkr", "Alatau ave", "Duman-2 mkr", "Akshamy st", "New City RC"],
}
LANDMARKS = ["green gate", "next to the school", "white two-floor house", "opposite the pharmacy",
             "behind the mosque", "blue fence", "near the bus stop", "corner shop on the left"]

REVIEW_TEXTS = {
    "good": ["Fast delivery, thank you!", "Fresh products, polite courier.", "Всё отлично, спасибо!",
             "Быстро и свежее", "Great service", "Курьер молодец", "On time, everything correct."],
    "ok": ["Normal, but a bit slow.", "Нормально", "Okay, one item was missing.", "Доставили, но долго ждал",
           "Average service."],
    "late": ["Very late, milk was warm.", "Опоздали на 30 минут", "Courier could not find my house.",
             "Курьер долго искал адрес и звонил", "Late again, not happy.", "Долго ждали"],
    "address": ["Courier called three times to find the entrance.", "Курьер не нашёл подъезд",
                "Hard to find our ЖК, maybe add map.", "Долго искали дом в частном секторе"],
    "short": ["One item was out of stock.", "Не хватило одного товара", "Missing item in the order."],
}

# Products that tell the demo story (names must match PRODUCTS)
DEMO_PRODUCT = "Eggs (10 pcs)"                       # a bit above reorder point -> the demo order triggers the alert
LOW_STOCK_PRODUCTS = {                               # name -> available relative to reorder_point
    "Sunflower oil 1 L": -6, "Buckwheat 800 g": -3, "Tea 100 bags": 0, "Yogurt natural 400 g": 3,
}
DEMO_ACCOUNTS = [  # username, password, role, customer_id, display name
    ("customer1", "customer123", "customer", 1, "Aigerim Seitkali"),
    ("customer2", "customer123", "customer", 2, "Daniyar Omarov"),
    ("staff1", "staff123", "staff", None, "Marat Warehouse (staff)"),
    ("manager1", "manager123", "manager", None, "Saule Manager"),
]
