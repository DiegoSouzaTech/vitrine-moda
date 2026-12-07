from decimal import Decimal
from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from apps.catalog.models import ProductVariant
from apps.core.models import StoreSettings
from .cart import Cart
from .forms import CheckoutForm
from .models import Order, OrderItem


@require_POST
def cart_add(request):
    variant_id = request.POST.get('variant_id')
    try:
        quantity = int(request.POST.get('quantity', 1))
    except (TypeError, ValueError):
        quantity = 1

    variant = get_object_or_404(
        ProductVariant.objects.select_related('product'),
        id=variant_id,
        product__is_active=True,
    )

    cart = Cart(request)
    success, msg = cart.add(variant, quantity=max(1, quantity))
    if success:
        request.session['open_cart_drawer'] = True
    else:
        messages.error(request, msg)

    next_url = request.POST.get('next') or request.META.get('HTTP_REFERER') or '/'
    return redirect(next_url)


@require_POST
def cart_update(request, variant_id):
    action = request.POST.get('action')
    cart = Cart(request)
    variant = get_object_or_404(ProductVariant, id=variant_id)

    current_qty = cart.cart.get(str(variant_id), {}).get('quantity', 0)

    if action == 'increase':
        success, msg = cart.add(variant, quantity=current_qty + 1, override_quantity=True)
        if not success:
            messages.error(request, msg)
    elif action == 'decrease':
        cart.add(variant, quantity=current_qty - 1, override_quantity=True)
    elif action == 'remove':
        cart.remove(variant_id)

    request.session['open_cart_drawer'] = True
    next_url = request.POST.get('next') or request.META.get('HTTP_REFERER') or '/'
    return redirect(next_url)


def checkout(request):
    cart = Cart(request)
    items = cart.get_detailed_items()

    if not items:
        messages.warning(request, 'Sua sacola está vazia. Escolha uma peça antes de finalizar.')
        return redirect('core:home')

    if request.method == 'POST':
        form = CheckoutForm(request.POST)
        if form.is_valid():
            try:
                with transaction.atomic():
                    # Bloqueia linhas das variantes para evitar corrida de estoque
                    variant_ids = [item['variant'].id for item in items]
                    locked_variants = {
                        v.id: v
                        for v in ProductVariant.objects.select_for_update()
                        .select_related('product')
                        .filter(id__in=variant_ids)
                    }

                    for item in items:
                        v = locked_variants.get(item['variant'].id)
                        if not v or v.stock_qty < item['quantity']:
                            raise ValueError(
                                f'Estoque insuficiente para {item["product"].name} ({item["variant"].color_name} - {item["variant"].size}).'
                            )

                    order = form.save(commit=False)
                    order.status = 'PENDING'
                    order.total_amount = Decimal('0.00')
                    order.save()

                    total = Decimal('0.00')
                    for item in items:
                        v = locked_variants[item['variant'].id]
                        unit_price = v.product.current_price
                        OrderItem.objects.create(
                            order=order,
                            variant=v,
                            product_name_snapshot=v.product.name,
                            variant_description_snapshot=f'{v.color_name} · Tam. {v.size} ({v.sku})',
                            unit_price=unit_price,
                            quantity=item['quantity'],
                        )
                        # Reserva imediatamente o estoque
                        v.stock_qty -= item['quantity']
                        v.save(update_fields=['stock_qty'])
                        total += unit_price * item['quantity']

                    order.total_amount = total
                    order.save(update_fields=['total_amount'])

                cart.clear()
                return redirect('orders:order_success', code=order.code)

            except ValueError as exc:
                messages.error(request, str(exc))
    else:
        form = CheckoutForm()

    return render(request, 'orders/checkout.html', {
        'form': form,
        'items': items,
        'total': sum(i['subtotal'] for i in items),
    })


def order_success(request, code):
    order = get_object_or_404(
        Order.objects.prefetch_related('items'),
        code=code,
    )
    store, _ = StoreSettings.objects.get_or_create(pk=1)
    whatsapp_url = order.build_whatsapp_url(store)
    return render(request, 'orders/order_success.html', {
        'order': order,
        'whatsapp_url': whatsapp_url,
    })