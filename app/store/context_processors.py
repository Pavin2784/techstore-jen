from django.conf import settings
from django.db.models import Sum

from .models import CartItem, Category


def site(request):
    """Values every template needs: branding, nav categories and cart count."""
    cart_count = 0
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        cart_count = CartItem.objects.filter(cart__user=user).aggregate(n=Sum("quantity"))["n"] or 0
    return {
        "SITE_NAME": settings.SITE_NAME,
        "SITE_TAGLINE": settings.SITE_TAGLINE,
        "CURRENCY": settings.CURRENCY_SYMBOL,
        "cart_count": cart_count,
        "nav_categories": Category.objects.all(),
    }
