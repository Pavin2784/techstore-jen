from decimal import Decimal

from django.db import transaction

from .models import Order, OrderItem, Product


class StockError(Exception):
    """Raised when an order cannot be placed (empty cart or not enough stock)."""


def place_order(user, cart, shipping):
    """
    Turn a cart into an order inside ONE database transaction.

    Product rows are locked (select_for_update) while stock is checked and reduced,
    so two people can't buy the last item at the same time. If anything fails the
    whole transaction rolls back: no order is created and stock is unchanged.
    """
    with transaction.atomic():
        items = list(cart.items.order_by("product_id"))
        if not items:
            raise StockError("Your cart is empty.")

        locked = {
            p.id: p
            for p in Product.objects.select_for_update()
            .filter(id__in=[i.product_id for i in items])
            .order_by("id")
        }

        for item in items:
            product = locked[item.product_id]
            if product.stock < 1:
                raise StockError(f"Sorry, {product.name} is now out of stock. Please remove it from your cart.")
            if item.quantity > product.stock:
                raise StockError(f"Only {product.stock} of {product.name} left. Please lower the quantity in your cart.")

        order = Order.objects.create(user=user, **shipping)
        total = Decimal("0")
        for item in items:
            product = locked[item.product_id]
            OrderItem.objects.create(
                order=order,
                product=product,
                product_name=product.name,
                price=product.price,
                quantity=item.quantity,
            )
            product.stock -= item.quantity
            product.save(update_fields=["stock"])
            total += product.price * item.quantity

        order.total = total
        order.save(update_fields=["total"])
        cart.items.all().delete()
        return order
