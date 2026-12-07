from decimal import Decimal
from apps.catalog.models import ProductVariant

CART_SESSION_ID = 'vitrine_moda_cart'


class Cart:
    def __init__(self, request):
        self.session = request.session
        cart = self.session.get(CART_SESSION_ID)
        if cart is None:
            cart = self.session[CART_SESSION_ID] = {}
        self.cart = cart

    def add(self, variant, quantity=1, override_quantity=False):
        variant_id = str(variant.id)
        current_qty = self.cart.get(variant_id, {}).get('quantity', 0)

        new_qty = quantity if override_quantity else current_qty + quantity

        if new_qty <= 0:
            self.remove(variant.id)
            return True, 'Item removido da sacola.'

        if new_qty > variant.stock_qty:
            return False, f'Estoque máximo disponível para esta variação: {variant.stock_qty} un.'

        self.cart[variant_id] = {'quantity': new_qty}
        self.save()
        return True, 'Peça adicionada à sacola.'

    def remove(self, variant_id):
        variant_id = str(variant_id)
        if variant_id in self.cart:
            del self.cart[variant_id]
            self.save()

    def clear(self):
        self.session[CART_SESSION_ID] = {}
        self.save()

    def save(self):
        self.session.modified = True

    def __len__(self):
        return sum(item['quantity'] for item in self.cart.values())

    def get_detailed_items(self):
        variant_ids = [int(vid) for vid in self.cart.keys()]
        variants = (
            ProductVariant.objects.filter(id__in=variant_ids, product__is_active=True)
            .select_related('product')
            .prefetch_related('product__images')
        )
        variants_map = {v.id: v for v in variants}

        items = []
        dirty = False
        for vid_str, data in list(self.cart.items()):
            vid = int(vid_str)
            variant = variants_map.get(vid)
            if not variant or variant.stock_qty <= 0:
                del self.cart[vid_str]
                dirty = True
                continue

            qty = min(data['quantity'], variant.stock_qty)
            if qty != data['quantity']:
                self.cart[vid_str]['quantity'] = qty
                dirty = True

            unit_price = variant.product.current_price
            items.append({
                'variant': variant,
                'product': variant.product,
                'quantity': qty,
                'unit_price': unit_price,
                'subtotal': unit_price * qty,
            })

        if dirty:
            self.save()

        return items

    @property
    def total_price(self):
        return sum((item['subtotal'] for item in self.get_detailed_items()), Decimal('0.00'))