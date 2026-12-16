"""Reference data shared by the data generator and the Streamlit app.

All names here are fictional. Prices are in Kazakhstani tenge (KZT).
"""
from datetime import date

# Period of the synthetic history (1 Sep - 30 Nov 2026)
HISTORY_START = date(2026, 9, 1)
HISTORY_END = date(2026, 11, 30)
PROMISED_MIN = 45              # assumption C1
ORDERS_PER_COURIER_HOUR = 3    # assumption B2 (courier experience: ~25 orders per 8-hour shift)

# zone_id: (name, area_type, address_difficulty, delivery_fee_kzt, center_lat, center_lon, demand_share)
# address_difficulty = base probability of an address problem (assumption C3)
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

# Menus by cuisine (item name, price KZT)
MENUS = {
    "kazakh": [("Beshbarmak", 3900), ("Baursaks (10 pcs)", 900), ("Kuyrdak", 3400), ("Manti (5 pcs)", 2400), ("Kumys 0.5 L", 1200), ("Samsa", 650)],
    "uzbek": [("Plov", 2800), ("Lagman", 2600), ("Samsa", 600), ("Shashlyk (beef)", 3200), ("Achichuk salad", 1100), ("Green tea", 500)],
    "fast_food": [("Classic burger", 2300), ("Cheeseburger", 2500), ("Doner wrap", 1900), ("French fries", 900), ("Chicken nuggets", 1600), ("Cola 0.5 L", 500)],
    "pizza": [("Pizza Margherita", 3200), ("Pizza Pepperoni", 3700), ("Pizza Four Cheese", 3900), ("Garlic bread", 1100), ("Caesar salad", 2100), ("Lemonade", 800)],
    "asian": [("Philadelphia roll", 3600), ("California roll", 3100), ("Chicken wok", 2700), ("Tom yum soup", 2900), ("Spring rolls", 1500), ("Iced tea", 700)],
    "cafe": [("Cappuccino", 1100), ("Latte", 1200), ("Croissant", 900), ("Cheesecake", 1800), ("Club sandwich", 2200), ("Fresh orange juice", 1400)],
    "grocery": [("Bread", 250), ("Milk 1 L", 520), ("Eggs (10 pcs)", 900), ("Apples 1 kg", 850), ("Chicken fillet 1 kg", 2600), ("Rice 1 kg", 700),
                ("Tea 100 bags", 1500), ("Water 5 L", 600), ("Cheese 300 g", 1900), ("Butter 200 g", 1300)],
}

# Partners: (name, category, cuisine, zone_id, avg_prep_min)
PARTNERS = [
    ("Dastarkhan Kitchen", "restaurant", "kazakh", 1, 22),
    ("Baursak House", "restaurant", "kazakh", 4, 18),
    ("Plov Center", "restaurant", "uzbek", 2, 15),
    ("Lagman Express", "restaurant", "uzbek", 5, 17),
    ("Burger Point", "restaurant", "fast_food", 1, 12),
    ("Doner Station", "restaurant", "fast_food", 4, 10),
    ("Sushi Tau", "restaurant", "asian", 3, 25),
    ("Asia Wok Almaty", "restaurant", "asian", 2, 16),
    ("Pizza Alma", "restaurant", "pizza", 2, 20),
    ("Napoli Corner", "restaurant", "pizza", 8, 21),
    ("Kofe & Bake", "restaurant", "cafe", 1, 8),
    ("Green Bowl Cafe", "restaurant", "cafe", 3, 10),
    ("Manti Master", "restaurant", "kazakh", 7, 24),
    ("Shashlyk Bar Arman", "restaurant", "uzbek", 6, 28),
    ("Samsa Corner", "restaurant", "uzbek", 8, 12),
    ("Grill Steppe", "restaurant", "fast_food", 5, 14),
    ("Tokyo Box", "restaurant", "asian", 4, 23),
    ("Pizza Tau", "restaurant", "pizza", 6, 22),
    ("Breakfast Club Almaty", "restaurant", "cafe", 2, 11),
    ("Kazy Karta Grill", "restaurant", "kazakh", 3, 30),   # slow partner on purpose
    ("Fresh Market Almaly", "grocery", "grocery", 1, 9),
    ("Dala Mini-Market", "grocery", "grocery", 2, 8),
    ("Organic Basket", "grocery", "grocery", 3, 10),
    ("Auezov Grocery 24", "grocery", "grocery", 4, 7),
    ("Zhetysu Fresh", "grocery", "grocery", 5, 9),
    ("Turksib Market", "grocery", "grocery", 6, 11),
    ("Nauryzbay Store", "grocery", "grocery", 7, 12),
    ("Alatau Daily", "grocery", "grocery", 8, 9),
    ("Family Market Samal", "grocery", "grocery", 3, 8),
    ("Bazar Box", "grocery", "grocery", 1, 10),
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
    "good": ["Fast delivery, thank you!", "Food was hot, courier was polite.", "Всё отлично, спасибо!",
             "Быстро и вкусно", "Great service", "Курьер молодец", "On time, everything correct."],
    "ok": ["Normal, but a bit slow.", "Нормально", "Okay, one item was missing.", "Доставили, но долго ждал",
           "Average service."],
    "late": ["Very late, food was cold.", "Опоздали на 30 минут", "Courier could not find my house.",
             "Курьер долго искал адрес и звонил", "Late again, not happy.", "Холодная еда, долго"],
    "address": ["Courier called three times to find the entrance.", "Курьер не нашёл подъезд",
                "Hard to find our ЖК, maybe add map.", "Долго искали дом в частном секторе"],
}
