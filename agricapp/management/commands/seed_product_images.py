"""Seed the ProductImage library with real photos from Openverse (CC-licensed).

Idempotent: skips titles that already exist. Safe to re-run.

    py manage.py seed_product_images
"""
import re
import time

import requests
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand

from agricapp.models import ProductImage

# (title, category, search_query, keywords)
CATALOG = [
    # ---- Grains & Cereals ----
    ("Maize (Fresh Cob)", "grains", "maize corn cob", "maize, corn, mhogo, mahindi"),
    ("Dried Maize Kernels", "grains", "dried corn kernels", "maize, corn, grains"),
    ("Rice (White)", "grains", "white rice grains", "rice, mchele, wali"),
    ("Paddy Rice", "grains", "paddy rice field", "rice, paddy, mpunga"),
    ("Wheat", "grains", "wheat grains", "wheat, ngano"),
    ("Sorghum", "grains", "sorghum grain", "sorghum, mtama"),
    ("Millet", "grains", "millet grains", "millet, wimbi, uwele"),
    ("Finger Millet", "grains", "finger millet", "finger millet, wimbi, ragi"),
    ("Pearl Millet", "grains", "pearl millet", "pearl millet"),
    ("Barley", "grains", "barley grain", "barley, shayiri"),
    ("Oats", "grains", "oats grain", "oats"),
    # ---- Vegetables ----
    ("Sukuma Wiki", "vegetables", "sukuma wiki collard greens", "sukuma wiki, sukuma, collard greens"),
    ("Cabbage", "vegetables", "fresh cabbage head", "cabbage, mboga"),
    ("Spinach", "vegetables", "fresh spinach leaves", "spinach, mchicha"),
    ("Kale", "vegetables", "kale leaves", "kale, collard"),
    ("Tomatoes", "vegetables", "fresh tomatoes", "tomato, nyanya, matango"),
    ("Onions", "vegetables", "fresh onions", "onion, kitunguu"),
    ("Carrots", "vegetables", "fresh carrots", "carrot, karoti"),
    ("Capsicum / Green Pepper", "vegetables", "green bell pepper", "capsicum, pepper, pilipili hoho, ishowe"),
    ("Broccoli", "vegetables", "fresh broccoli", "broccoli"),
    ("Cauliflower", "vegetables", "fresh cauliflower", "cauliflower"),
    ("Lettuce", "vegetables", "fresh lettuce", "lettuce, saladi"),
    ("Managu (African Nightshade)", "vegetables", "managu african nightshade leaves", "managu, nightshade"),
    ("Terere (Amaranth)", "vegetables", "amaranth leaves", "terere, amaranth"),
    ("Kunde Leaves", "vegetables", "kunde cowpea leaves", "kunde, cowpea leaves"),
    ("Pumpkin Leaves", "vegetables", "pumpkin leaves", "pumpkin leaves"),
    ("Eggplant / Aubergine", "vegetables", "eggplant aubergine", "eggplant, aubergine, biringanya"),
    ("Cucumber", "vegetables", "fresh cucumber", "cucumber, tango"),
    ("Butternut Squash", "vegetables", "butternut squash", "butternut, squash"),
    ("Green Beans", "vegetables", "fresh green beans", "green beans, french beans"),
    ("Okra", "vegetables", "fresh okra", "okra, bamia"),
    ("Peas", "vegetables", "fresh peas pods", "peas, minji, njegere"),
    ("Pumpkin", "vegetables", "fresh pumpkin", "pumpkin, malenge"),
    # ---- Fruits ----
    ("Mangoes", "fruits", "ripe mangoes", "mango, maembe"),
    ("Bananas", "fruits", "ripe bananas", "banana, ndizi, mgomba"),
    ("Avocados", "fruits", "fresh avocados", "avocado, parachichi"),
    ("Oranges", "fruits", "fresh oranges", "orange, chungwa"),
    ("Watermelons", "fruits", "watermelon fruit", "watermelon, tikiti"),
    ("Pineapples", "fruits", "pineapple fruit", "pineapple, nanasi"),
    ("Pawpaw", "fruits", "pawpaw papaya fruit", "pawpaw, papaya"),
    ("Passion Fruits", "fruits", "passion fruit", "passion fruit, shada"),
    ("Lemons", "fruits", "fresh lemons", "lemon, ndimu"),
    ("Apples", "fruits", "fresh apples", "apple, tufaha"),
    ("Grapes", "fruits", "fresh grapes", "grapes, zabibu"),
    ("Strawberries", "fruits", "fresh strawberries", "strawberry"),
    ("Guavas", "fruits", "guava fruit", "guava, peresi"),
    ("Tree Tomatoes", "fruits", "tamarillo tree tomato", "tree tomato, tamarillo"),
    ("Jackfruit", "fruits", "jackfruit", "jackfruit"),
    ("Melons", "fruits", "melon fruit", "melon"),
    ("Tangerines", "fruits", "tangerine mandarin", "tangerine, mandarin"),
    ("Peaches", "fruits", "fresh peaches", "peach"),
    # ---- Legumes & Pulses ----
    ("Common Beans", "legumes", "dried beans", "beans, maharage, njugu"),
    ("Red Kidney Beans", "legumes", "red kidney beans", "kidney beans, red beans"),
    ("Rosecoco Beans", "legumes", "rosecoco beans", "rosecoco beans"),
    ("Yellow Beans", "legumes", "yellow beans dry", "yellow beans"),
    ("Black Beans", "legumes", "black beans dry", "black beans"),
    ("Green Grams", "legumes", "green grams mung beans", "green grams, ndengu"),
    ("Cowpeas", "legumes", "cowpeas black eyed peas", "cowpeas, kunde"),
    ("Pigeon Peas", "legumes", "pigeon peas", "pigeon peas, mbaazi"),
    ("Groundnuts / Peanuts", "legumes", "groundnuts peanuts", "groundnuts, peanuts, karanga"),
    ("Chickpeas", "legumes", "chickpeas", "chickpeas"),
    ("Lentils", "legumes", "lentils dry", "lentils"),
    ("Soya Beans", "legumes", "soybeans", "soybeans, soya beans"),
    # ---- Tubers & Roots ----
    ("Irish Potatoes", "tubers", "irish potatoes", "potatoes, viazi"),
    ("Sweet Potatoes", "tubers", "sweet potatoes", "sweet potato, viazi vitamu"),
    ("Cassava", "tubers", "cassava roots", "cassava, mihogo, muhoho"),
    ("Yams", "tubers", "yams tuber", "yams"),
    ("Arrowroots", "tubers", "arrowroot tuber", "arrowroot"),
    ("Ginger", "tubers", "fresh ginger root", "ginger, tangawizi"),
    ("Turmeric", "tubers", "turmeric root", "turmeric, manjano"),
    ("Beetroot", "tubers", "beetroot", "beetroot"),
    ("Radishes", "tubers", "fresh radishes", "radish, radishes"),
    # ---- Herbs & Spices ----
    ("Coriander / Dhania", "herbs", "fresh coriander cilantro", "coriander, dhania, cilantro"),
    ("Mint", "herbs", "fresh mint leaves", "mint, nanaa"),
    ("Basil", "herbs", "fresh basil leaves", "basil"),
    ("Rosemary", "herbs", "fresh rosemary", "rosemary"),
    ("Thyme", "herbs", "fresh thyme", "thyme"),
    ("Garlic", "herbs", "garlic bulbs", "garlic, kitunguu saumu"),
    ("Chillies", "herbs", "red chillies peppers", "chilli, chili, pilipili"),
    ("Black Pepper", "herbs", "black peppercorns", "black pepper"),
    ("Lemongrass", "herbs", "lemongrass stalks", "lemongrass"),
    # ---- Livestock & Animal Products ----
    ("Eggs", "livestock", "fresh eggs", "eggs, mayai"),
    ("Fresh Milk", "livestock", "fresh milk bottle", "milk, maziwa, dlait"),
    ("Beef", "livestock", "raw beef meat", "beef, nyama ya ng'ombe"),
    ("Goat Meat", "livestock", "goat meat", "goat meat, nyama ya mbuzi"),
    ("Chicken", "livestock", "whole chicken", "chicken, kuku"),
    ("Pork", "livestock", "raw pork meat", "pork, nyama ya nguruwe"),
    ("Fish", "livestock", "fresh fish", "fish, samaki"),
    ("Honey", "livestock", "honey jar", "honey, asali"),
    ("Yoghurt", "livestock", "yoghurt yogurt", "yoghurt, yogurt, mtindi"),
    ("Cheese", "livestock", "cheese", "cheese, jibini"),
    # ---- Farm Supplies ----
    ("Animal Feed", "supplies", "animal feed livestock", "animal feed, mchanga"),
    ("Poultry Feed", "supplies", "poultry feed chickens", "poultry feed, chicken feed"),
    ("Organic Manure", "supplies", "organic manure compost", "manure, mbolea, samadi"),
    ("Compost Manure", "supplies", "compost fertilizer", "compost"),
    ("Farm Seedlings", "supplies", "plant seedlings nursery", "seedlings, miche"),
    ("Tree Seedlings", "supplies", "tree seedlings", "tree seedlings"),
    ("Flower Seedlings", "supplies", "flower seedlings", "flower seedlings"),
    ("Fertiliser", "supplies", "fertilizer bag", "fertilizer, mbolea, DAP, CAN"),
]

MAX_IMAGES_PER_ITEM = 2
PER_PAGE = 5


def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60]


class Command(BaseCommand):
    help = "Populate the ProductImage library with CC-licensed photos from Openverse."

    def handle(self, *args, **options):
        created = skipped = failed = 0
        total = len(CATALOG)
        for idx, (title, category, query, keywords) in enumerate(CATALOG, 1):
            if ProductImage.objects.filter(title__startswith=title).exists():
                skipped += 1
                self.stdout.write(f"[{idx}/{total}] SKIP {title}")
                continue

            results = self.fetch_images(query)
            n = 0
            for res in results:
                if n >= MAX_IMAGES_PER_ITEM:
                    break
                url = res.get("url") or ""
                path = url.lower().split("?")[0]
                if not path.endswith((".jpg", ".jpeg", ".png", ".webp")):
                    continue
                try:
                    img = requests.get(url, timeout=30, headers={"User-Agent": "SmartAgric/1.0"})
                    img.raise_for_status()
                    if len(img.content) < 15000:
                        continue
                    ct = img.headers.get("Content-Type", "")
                    ext = ".png" if "png" in ct else ".webp" if "webp" in ct else ".jpg"
                    fname = f"{slugify(title)}-{n + 1}{ext}"
                    pi = ProductImage(
                        title=f"{title} #{n + 1}",
                        category=category,
                        keywords=keywords,
                        source="Openverse",
                        license_note=(res.get("license") or "")[:200],
                        attribution=(res.get("creator") or "")[:200],
                    )
                    pi.image.save(fname, ContentFile(img.content), save=True)
                    created += 1
                    n += 1
                    self.stdout.write(self.style.SUCCESS(f"[{idx}/{total}] OK {pi.title}"))
                except Exception as e:  # noqa: BLE001
                    failed += 1
                    self.stdout.write(self.style.WARNING(f"  download failed: {e}"))
            if n == 0:
                self.stdout.write(self.style.WARNING(f"[{idx}/{total}] NONE FOUND: {title} ({query})"))
            time.sleep(0.4)

        self.stdout.write(self.style.SUCCESS(
            f"Done. created={created} skipped={skipped} failed={failed} total={ProductImage.objects.count()}"
        ))

    def fetch_images(self, query):
        try:
            r = requests.get(
                "https://api.openverse.org/v1/images/",
                params={"q": query, "page_size": PER_PAGE, "license_type": "commercial"},
                timeout=25,
            )
            r.raise_for_status()
            return r.json().get("results", [])
        except Exception as e:  # noqa: BLE001
            self.stdout.write(self.style.WARNING(f"  query failed for '{query}': {e}"))
            return []
