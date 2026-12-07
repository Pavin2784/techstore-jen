from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Cart, CartItem, Category, Order, Product
from .services import StockError, place_order

User = get_user_model()

SHIPPING = {"full_name": "Test Buyer", "phone": "9876543210", "address": "1 Test Street", "city": "Chennai", "postal_code": "600001"}


def make_product(name="Test Laptop", slug="test-laptop", price="1000.00", stock=5, category=None, **extra):
    category = category or Category.objects.get_or_create(name="Laptops", slug="laptops")[0]
    return Product.objects.create(category=category, name=name, slug=slug, description="desc", price=Decimal(price), stock=stock, **extra)


class HealthTests(TestCase):
    def test_liveness_and_readiness(self):
        self.assertEqual(self.client.get(reverse("healthz")).status_code, 200)
        self.assertEqual(self.client.get(reverse("readyz")).status_code, 200)


class CatalogueTests(TestCase):
    def setUp(self):
        laptops = Category.objects.create(name="Laptops", slug="laptops")
        phones = Category.objects.create(name="Smartphones", slug="smartphones")
        make_product("Alpha Laptop", "alpha", "900", category=laptops)
        make_product("Beta Laptop", "beta", "500", category=laptops)
        make_product("Gamma Phone", "gamma", "700", category=phones)

    def test_home_and_listing_load(self):
        self.assertEqual(self.client.get(reverse("home")).status_code, 200)
        response = self.client.get(reverse("products"))
        self.assertContains(response, "Alpha Laptop")
        self.assertContains(response, "Gamma Phone")

    def test_search_by_name(self):
        response = self.client.get(reverse("products"), {"q": "gamma"})
        self.assertContains(response, "Gamma Phone")
        self.assertNotContains(response, "Alpha Laptop")

    def test_filter_by_category(self):
        response = self.client.get(reverse("products"), {"category": "laptops"})
        self.assertContains(response, "Alpha Laptop")
        self.assertNotContains(response, "Gamma Phone")

    def test_sort_by_price(self):
        asc = [p.name for p in self.client.get(reverse("products"), {"sort": "price_asc"}).context["page"]]
        desc = [p.name for p in self.client.get(reverse("products"), {"sort": "price_desc"}).context["page"]]
        self.assertEqual(asc, ["Beta Laptop", "Gamma Phone", "Alpha Laptop"])
        self.assertEqual(desc, ["Alpha Laptop", "Gamma Phone", "Beta Laptop"])

    def test_no_results_message(self):
        response = self.client.get(reverse("products"), {"q": "zzzzzz"})
        self.assertContains(response, "No products found")

    def test_detail_page(self):
        self.assertContains(self.client.get(reverse("product_detail", args=["alpha"])), "Alpha Laptop")


class AuthTests(TestCase):
    def register(self, **overrides):
        data = {"full_name": "Asha Raman", "email": "asha@example.com", "username": "asha", "password1": "Str0ng-Pass-123", "password2": "Str0ng-Pass-123"}
        data.update(overrides)
        return self.client.post(reverse("register"), data)

    def test_register_creates_hashed_user(self):
        response = self.register()
        self.assertRedirects(response, reverse("login"))
        user = User.objects.get(username="asha")
        self.assertEqual(user.first_name, "Asha")
        self.assertNotEqual(user.password, "Str0ng-Pass-123")
        self.assertTrue(user.check_password("Str0ng-Pass-123"))

    def test_duplicate_username_and_email_rejected(self):
        self.register()
        self.assertContains(self.register(email="other@example.com"), "already taken")
        self.assertContains(self.register(username="other"), "already exists")
        self.assertEqual(User.objects.count(), 1)

    def test_password_mismatch_rejected(self):
        self.assertContains(self.register(password2="different"), "do not match")
        self.assertEqual(User.objects.count(), 0)

    def test_login_with_username_and_email(self):
        User.objects.create_user("asha", "asha@example.com", "Str0ng-Pass-123")
        for identifier in ("asha", "asha@example.com", "ASHA@example.com"):
            self.client.logout()
            response = self.client.post(reverse("login"), {"username": identifier, "password": "Str0ng-Pass-123"})
            self.assertRedirects(response, reverse("dashboard"))

    def test_bad_login_rejected(self):
        User.objects.create_user("asha", "asha@example.com", "Str0ng-Pass-123")
        response = self.client.post(reverse("login"), {"username": "asha", "password": "wrong"})
        self.assertEqual(response.status_code, 200)

    def test_logout(self):
        User.objects.create_user("asha", "asha@example.com", "pw-12345-xyz")
        self.client.login(username="asha", password="pw-12345-xyz")
        self.client.post(reverse("logout"))
        self.assertRedirects(self.client.get(reverse("cart")), f"{reverse('login')}?next={reverse('cart')}")

    def test_protected_pages_need_login(self):
        for name in ("cart", "checkout", "orders", "dashboard"):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 302, name)
            self.assertIn(reverse("login"), response["Location"])

    def test_add_to_cart_requires_login(self):
        product = make_product()
        response = self.client.post(reverse("add_to_cart", args=[product.id]))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])
        self.assertEqual(CartItem.objects.count(), 0)


class CartAndOrderTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("buyer", "buyer@example.com", "pw-12345-xyz")
        self.client.login(username="buyer", password="pw-12345-xyz")
        self.product = make_product(stock=3)

    def add(self, quantity=1):
        return self.client.post(reverse("add_to_cart", args=[self.product.id]), {"quantity": quantity})

    def test_add_and_quantity_controls(self):
        self.add()
        item = CartItem.objects.get()
        self.assertEqual(item.quantity, 1)
        self.client.post(reverse("update_cart", args=[item.id]), {"action": "increase"})
        item.refresh_from_db()
        self.assertEqual(item.quantity, 2)
        self.client.post(reverse("update_cart", args=[item.id]), {"action": "decrease"})
        item.refresh_from_db()
        self.assertEqual(item.quantity, 1)
        self.client.post(reverse("update_cart", args=[item.id]), {"action": "remove"})
        self.assertEqual(CartItem.objects.count(), 0)

    def test_cannot_exceed_stock(self):
        self.add(quantity=3)
        self.add(quantity=1)  # would make 4 > stock of 3
        self.assertEqual(CartItem.objects.get().quantity, 3)
        item = CartItem.objects.get()
        self.client.post(reverse("update_cart", args=[item.id]), {"action": "increase"})
        item.refresh_from_db()
        self.assertEqual(item.quantity, 3)

    def test_cart_total(self):
        self.add(quantity=2)
        response = self.client.get(reverse("cart"))
        self.assertEqual(response.context["total"], Decimal("2000.00"))

    def test_checkout_creates_order_updates_stock_and_clears_cart(self):
        self.add(quantity=2)
        response = self.client.post(reverse("checkout"), SHIPPING)
        order = Order.objects.get()
        self.assertRedirects(response, reverse("order_confirmation", args=[order.order_id]))
        self.assertTrue(order.order_id.startswith("TS-"))
        self.assertEqual(order.total, Decimal("2000.00"))
        self.assertEqual(order.items.get().quantity, 2)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 1)
        self.assertEqual(CartItem.objects.count(), 0)
        self.assertContains(self.client.get(reverse("orders")), order.order_id)
        self.assertContains(self.client.get(reverse("dashboard")), order.order_id)

    def test_failed_checkout_rolls_back(self):
        self.add(quantity=3)
        Product.objects.filter(pk=self.product.pk).update(stock=1)  # someone else bought it meanwhile
        cart = Cart.objects.get(user=self.user)
        with self.assertRaises(StockError):
            place_order(self.user, cart, SHIPPING)
        self.assertEqual(Order.objects.count(), 0)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 1)
        self.assertEqual(CartItem.objects.count(), 1)

    def test_empty_cart_cannot_checkout(self):
        self.assertRedirects(self.client.get(reverse("checkout")), reverse("products"))

    def test_users_cannot_see_each_others_orders(self):
        self.add()
        self.client.post(reverse("checkout"), SHIPPING)
        order = Order.objects.get()
        User.objects.create_user("other", "other@example.com", "pw-12345-xyz")
        self.client.login(username="other", password="pw-12345-xyz")
        self.assertEqual(self.client.get(reverse("order_detail", args=[order.order_id])).status_code, 404)
