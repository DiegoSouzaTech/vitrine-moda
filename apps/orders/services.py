from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.catalog.models import ProductVariant
from .models import Order, OrderItem


def release_order(order_id, new_status, from_statuses):
    with transaction.atomic():
        updated = Order.objects.filter(pk=order_id, status__in=from_statuses).update(
            status=new_status, updated_at=timezone.now()
        )
        if updated != 1:
            return False
        for item in OrderItem.objects.filter(order_id=order_id, variant__isnull=False):
            ProductVariant.objects.filter(pk=item.variant_id).update(
                stock_qty=F('stock_qty') + item.quantity
            )
        return True


def expire_pending_orders():
    limit = timezone.now() - timedelta(hours=settings.ORDER_RESERVATION_HOURS)
    ids = list(
        Order.objects.filter(status='PENDING', created_at__lt=limit)
        .values_list('pk', flat=True)
    )
    return sum(release_order(pk, 'EXPIRED', ['PENDING']) for pk in ids)
