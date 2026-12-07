from .cart import Cart


def cart_context(request):
    cart = Cart(request)
    items = cart.get_detailed_items()
    return {
        'cart_items': items,
        'cart_count': sum(i['quantity'] for i in items),
        'cart_total': sum(i['subtotal'] for i in items),
        'open_cart_drawer': request.session.pop('open_cart_drawer', False),
    }