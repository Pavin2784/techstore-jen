from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from store.models import Category, Product

CATEGORIES = [
    ("Laptops", "laptops", "Work, study and play on powerful machines"),
    ("Smartphones", "smartphones", "Flagship cameras and all-day batteries"),
    ("Headphones", "headphones", "Noise cancelling, wireless and studio sound"),
    ("Smartwatches", "smartwatches", "Fitness, health and notifications on your wrist"),
    ("Accessories", "accessories", "Keyboards, mice, chargers and more"),
]

# (category slug, name, slug, description, price, stock, featured, trending)
PRODUCTS = [
    ("laptops", "Aero Book 14 Ultrabook", "aero-book-14", "14-inch ultralight laptop with a bright 2.8K display, 16 GB RAM, 512 GB SSD and a 12-hour battery.", "74999", 15, True, False),
    ("laptops", "Forge 16 Gaming Laptop", "forge-16-gaming", "16-inch 165 Hz gaming laptop with a dedicated GPU, 16 GB RAM and a 1 TB SSD.", "109999", 8, False, True),
    ("laptops", "Slate 13 Student Laptop", "slate-13-student", "Everyday 13-inch laptop with a fast SSD, a quiet keyboard and a full-day battery.", "42999", 25, False, False),
    ("laptops", "Pro Studio 15 Creator Laptop", "pro-studio-15", "Colour-accurate 15-inch OLED display, 32 GB RAM and a 1 TB SSD for editing and design.", "139999", 5, True, False),
    ("smartphones", "Nova X Pro 5G", "nova-x-pro-5g", "6.7-inch AMOLED 120 Hz display, triple camera system and 5000 mAh battery with fast charging.", "64999", 30, True, True),
    ("smartphones", "Pixelwave 8", "pixelwave-8", "Compact flagship with an outstanding camera, clean software and seven years of updates.", "58999", 20, False, True),
    ("smartphones", "Orbit Lite 5G", "orbit-lite-5g", "Budget 5G phone with a smooth 90 Hz screen and a two-day battery.", "17999", 50, False, False),
    ("smartphones", "Fold Z Flip", "fold-z-flip", "Pocket-sized foldable with a 6.7-inch inner display and a handy cover screen.", "89999", 6, True, False),
    ("headphones", "SoundCore ANC Pro", "soundcore-anc-pro", "Over-ear wireless headphones with adaptive noise cancelling and 40-hour battery life.", "12999", 40, True, True),
    ("headphones", "Pulse Buds 2", "pulse-buds-2", "True wireless earbuds with active noise cancelling and a compact charging case.", "6999", 60, False, True),
    ("headphones", "StudioMonitor 700", "studio-monitor-700", "Wired studio headphones with flat, detailed sound for mixing and listening.", "9499", 12, False, False),
    ("headphones", "Sprint Sport Earbuds", "sprint-sport-earbuds", "Sweat-resistant earbuds with secure ear hooks and 9 hours of playback.", "3499", 3, False, False),
    ("smartwatches", "Chrono Fit Watch S", "chrono-fit-watch-s", "Fitness smartwatch with GPS, heart-rate tracking and a 10-day battery.", "8999", 35, True, False),
    ("smartwatches", "Meridian Ultra Watch", "meridian-ultra-watch", "Rugged titanium smartwatch with dual-band GPS, depth rating and a 3-day battery.", "34999", 10, False, True),
    ("smartwatches", "Kids Safe Watch", "kids-safe-watch", "Colourful kids' smartwatch with calling and location sharing for parents.", "4499", 18, False, False),
    ("accessories", "Mechanica K75 Keyboard", "mechanica-k75-keyboard", "75% wireless mechanical keyboard with hot-swappable switches and RGB lighting.", "7499", 22, False, True),
    ("accessories", "Glide Pro Wireless Mouse", "glide-pro-mouse", "Ergonomic mouse with a 4000 DPI sensor and quiet clicks. Works on three devices.", "2499", 45, True, False),
    ("accessories", "GaN Charge 65W Charger", "gan-charge-65w", "Compact 65 W USB-C charger that powers a laptop and a phone together.", "2999", 70, False, False),
    ("accessories", "Voyager 20000 Power Bank", "voyager-20000-power-bank", "20000 mAh power bank with 45 W USB-C fast charging and a digital display.", "3299", 0, False, False),
    ("accessories", "Hub Max 8-in-1 USB-C Dock", "hub-max-8-in-1", "Adds HDMI, Ethernet, SD card and three USB ports to any USB-C laptop.", "4299", 28, False, False),
]


class Command(BaseCommand):
    help = "Insert sample categories and products. Safe to run repeatedly: existing rows are never overwritten."

    @transaction.atomic
    def handle(self, *args, **options):
        categories = {}
        for name, slug, description in CATEGORIES:
            category, _ = Category.objects.get_or_create(slug=slug, defaults={"name": name, "description": description})
            categories[slug] = category

        created = 0
        for cat_slug, name, slug, description, price, stock, featured, trending in PRODUCTS:
            _, was_created = Product.objects.get_or_create(
                slug=slug,
                defaults={
                    "category": categories[cat_slug],
                    "name": name,
                    "description": description,
                    "price": Decimal(price),
                    "stock": stock,
                    "featured": featured,
                    "trending": trending,
                },
            )
            created += was_created
        self.stdout.write(self.style.SUCCESS(f"Seed complete: {created} new product(s), {Product.objects.count()} total."))
