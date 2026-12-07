from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.paginator import Paginator
from django.db import connection
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .forms import CheckoutForm, LoginForm, RegisterForm
from .models import Cart, CartItem, Category, Order, Product
from .services import StockError, place_order

SORT_OPTIONS = {
    "price_asc": ("price", "name"),
    "price_desc": ("-price", "name"),
    "name": ("name",),
}


def get_cart(user):
    cart, _ = Cart.objects.get_or_create(user=user)
    return cart


def safe_next(request, default):
    target = request.POST.get("next") or request.GET.get("next") or ""
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return target
    return default


# ---- Health checks (used by Kubernetes probes) -----------------------------
def healthz(request):
    """Liveness: the process is up. Does not touch the database."""
    return HttpResponse("ok", content_type="text/plain")


def readyz(request):
    """Readiness: the app can reach MySQL."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        return HttpResponse("database unavailable", status=503, content_type="text/plain")
    return HttpResponse("ready", content_type="text/plain")


# ---- Catalogue --------------------------------------------------------------
def home(request):
    products = Product.objects.select_related("category")
    context = {
        "categories": Category.objects.annotate(product_count=Count("products")),
        "featured": products.filter(featured=True)[:4],
        "trending": products.filter(trending=True)[:4],
    }
    return render(request, "store/home.html", context)


def product_list(request):
    query = request.GET.get("q", "").strip()
    category_slug = request.GET.get("category", "").strip()
    sort = request.GET.get("sort", "")

    products = Product.objects.select_related("category")
    if query:
        products = products.filter(name__icontains=query)
    active_category = None
    if category_slug:
        active_category = Category.objects.filter(slug=category_slug).first()
        products = products.filter(category__slug=category_slug)
    products = products.order_by(*SORT_OPTIONS.get(sort, SORT_OPTIONS["name"]))

    page = Paginator(products, 12).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    context = {
        "page": page,
        "query": query,
        "sort": sort,
        "active_category": active_category,
        "category_slug": category_slug,
        "categories": Category.objects.all(),
        "querystring": params.urlencode(),
    }
    return render(request, "store/products.html", context)


def product_detail(request, slug):
    product = get_object_or_404(Product.objects.select_related("category"), slug=slug)
    related = Product.objects.filter(category=product.category).exclude(pk=product.pk).select_related("category")[:4]
    return render(request, "store/product_detail.html", {"product": product, "related": related})


# ---- Cart -------------------------------------------------------------------
@require_POST
def add_to_cart(request, product_id):
    product = get_object_or_404(Product, pk=product_id)
    if not request.user.is_authenticated:
        messages.info(request, "Please log in to add items to your cart.")
        return redirect(f"{reverse('login')}?next={product.get_absolute_url()}")

    try:
        quantity = max(1, int(request.POST.get("quantity", 1)))
    except ValueError:
        quantity = 1

    cart = get_cart(request.user)
    item = CartItem.objects.filter(cart=cart, product=product).first()
    new_quantity = (item.quantity if item else 0) + quantity

    if product.stock < 1:
        messages.error(request, f"{product.name} is out of stock.")
    elif new_quantity > product.stock:
        messages.error(request, f"Only {product.stock} of {product.name} available (you already have {item.quantity if item else 0} in your cart).")
    else:
        if item:
            item.quantity = new_quantity
            item.save(update_fields=["quantity"])
        else:
            CartItem.objects.create(cart=cart, product=product, quantity=quantity)
        messages.success(request, f"Added {product.name} to your cart.")
    return redirect(safe_next(request, reverse("cart")))


@login_required
def cart_view(request):
    cart = get_cart(request.user)
    items = list(cart.items.select_related("product", "product__category"))
    has_problem = any(i.quantity > i.product.stock for i in items)
    return render(request, "store/cart.html", {"items": items, "total": sum(i.subtotal for i in items), "has_problem": has_problem})


@login_required
@require_POST
def update_cart(request, item_id):
    item = get_object_or_404(CartItem, pk=item_id, cart__user=request.user)
    action = request.POST.get("action")
    if action == "increase":
        if item.quantity + 1 > item.product.stock:
            messages.error(request, f"Only {item.product.stock} of {item.product.name} available.")
        else:
            item.quantity += 1
            item.save(update_fields=["quantity"])
    elif action == "decrease":
        if item.quantity <= 1:
            item.delete()
            messages.info(request, f"Removed {item.product.name} from your cart.")
        else:
            item.quantity -= 1
            item.save(update_fields=["quantity"])
    elif action == "remove":
        item.delete()
        messages.info(request, f"Removed {item.product.name} from your cart.")
    return redirect("cart")


# ---- Checkout and orders ----------------------------------------------------
@login_required
def checkout(request):
    cart = get_cart(request.user)
    items = list(cart.items.select_related("product"))
    if not items:
        messages.info(request, "Your cart is empty. Add something first.")
        return redirect("products")

    if request.method == "POST":
        form = CheckoutForm(request.POST)
        if form.is_valid():
            try:
                order = place_order(request.user, cart, form.cleaned_data)
            except StockError as exc:
                messages.error(request, str(exc))
                return redirect("cart")
            messages.success(request, "Your order has been placed.")
            return redirect("order_confirmation", order_id=order.order_id)
    else:
        form = CheckoutForm(initial={"full_name": request.user.get_full_name()})

    return render(request, "store/checkout.html", {"form": form, "items": items, "total": sum(i.subtotal for i in items)})


@login_required
def order_confirmation(request, order_id):
    order = get_object_or_404(Order.objects.prefetch_related("items"), order_id=order_id, user=request.user)
    return render(request, "store/order_detail.html", {"order": order, "confirmed": True})


@login_required
def order_detail(request, order_id):
    order = get_object_or_404(Order.objects.prefetch_related("items"), order_id=order_id, user=request.user)
    return render(request, "store/order_detail.html", {"order": order, "confirmed": False})


@login_required
def orders(request):
    return render(request, "store/orders.html", {"orders": Order.objects.filter(user=request.user).prefetch_related("items")})


@login_required
def dashboard(request):
    user_orders = Order.objects.filter(user=request.user)
    cart = get_cart(request.user)
    items = list(cart.items.select_related("product"))
    context = {
        "order_count": user_orders.count(),
        "recent_orders": user_orders.prefetch_related("items")[:5],
        "cart_items": items,
        "cart_total": sum(i.subtotal for i in items),
    }
    return render(request, "store/dashboard.html", context)


# ---- Accounts ---------------------------------------------------------------
def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Account created. You can log in now.")
            return redirect("login")
        messages.error(request, "Please fix the errors below.")
    else:
        form = RegisterForm()
    return render(request, "store/register.html", {"form": form})


class StoreLoginView(LoginView):
    template_name = "store/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def form_invalid(self, form):
        messages.error(self.request, "Wrong username/email or password.")
        return super().form_invalid(form)
