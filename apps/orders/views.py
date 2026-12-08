from decimal import Decimal
from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.db.models import F
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from apps.catalog.models import ProductVariant
from apps.core.models import StoreSettings
from .cart import Cart
from .forms import CheckoutForm
from .models import Order, OrderItem


def _safe_redirect_url(request, raw_url, fallback='/'):
    if raw_url and url_has_allowed_host_and_scheme(
        raw_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return raw_url
    return fallback


@require_POST
def cart_add(request):
    try:
        variant_id = int(request.POST.get('variant_id'))
    except (TypeError, ValueError):
        raise Http404('Variante inválida.')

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

    raw_next = request.POST.get('next') or request.META.get('HTTP_REFERER')
    return redirect(_safe_redirect_url(request, raw_next, fallback='/'))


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
    raw_next = request.POST.get('next') or request.META.get('HTTP_REFERER')
    return redirect(_safe_redirect_url(request, raw_next, fallback='/'))


def checkout(request):
    cart = Cart(request)
    before = {vid: data['quantity'] for vid, data in cart.cart.items()}
    items = cart.get_detailed_items()
    changed = before != {str(i['variant'].id): i['quantity'] for i in items}

    if not items:
        if changed:
            messages.warning(request, 'Os itens da sua sacola esgotaram enquanto você navegava.')
        else:
            messages.warning(request, 'Sua sacola está vazia. Escolha uma peça antes de finalizar.')
        return redirect('core:home')

    if changed:
        messages.warning(
            request,
            'A quantidade de um ou mais itens foi ajustada conforme o estoque atual. Revise antes de confirmar.',
        )

    if request.method == 'POST':
        form = CheckoutForm(request.POST)
        if form.is_valid() and not changed:
            try:
                with transaction.atomic():
                    order = form.save(commit=False)
                    order.status = 'PENDING'
                    order.total_amount = Decimal('0.00')
                    order.save()

                    total = Decimal('0.00')
                    for item in items:
                        qty = item['quantity']
                        variant = item['variant']

                        updated = ProductVariant.objects.filter(
                            pk=variant.pk,
                            stock_qty__gte=qty,
                        ).update(stock_qty=F('stock_qty') - qty)

                        if updated != 1:
                            raise ValueError(
                                f'Estoque insuficiente para {item["product"].name} ({variant.color_name} - {variant.size}).'
                            )

                        unit_price = variant.product.current_price
                        OrderItem.objects.create(
                            order=order,
                            variant=variant,
                            product_name_snapshot=variant.product.name,
                            variant_description_snapshot=f'{variant.color_name} · Tam. {variant.size} ({variant.sku})',
                            unit_price=unit_price,
                            quantity=qty,
                        )
                        total += unit_price * qty

                    order.total_amount = total
                    order.save(update_fields=['total_amount'])

                cart.clear()
                recent = request.session.get('my_orders', [])
                request.session['my_orders'] = (recent + [order.code])[-5:]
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
    if code not in request.session.get('my_orders', []):
        raise Http404('Pedido não encontrado nesta sessão.')

    order = get_object_or_404(
        Order.objects.prefetch_related('items'),
        code=code,
    )
    if order.status in ('CANCELED', 'EXPIRED'):
        messages.warning(request, 'Esta reserva não está mais ativa.')
        return redirect('core:home')

    store, _ = StoreSettings.objects.get_or_create(pk=1)
    whatsapp_url = order.build_whatsapp_url(store)
    return render(request, 'orders/order_success.html', {
        'order': order,
        'whatsapp_url': whatsapp_url,
        'reservation_hours': settings.ORDER_RESERVATION_HOURS,
    })