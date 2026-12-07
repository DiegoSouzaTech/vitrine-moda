from django.contrib import admin
from .models import Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ('product_name_snapshot', 'variant_description_snapshot', 'unit_price', 'quantity')


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('code', 'customer_name', 'customer_phone', 'delivery_method', 'payment_method', 'total_amount', 'status', 'created_at')
    list_filter = ('status', 'delivery_method', 'payment_method')
    search_fields = ('code', 'customer_name', 'customer_phone')
    readonly_fields = ('code', 'status', 'total_amount', 'created_at')
    inlines = [OrderItemInline]