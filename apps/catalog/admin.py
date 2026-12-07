from django.contrib import admin
from .models import Category, Product, ProductImage, ProductVariant


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1
    fields = ('image', 'color_tag', 'is_cover', 'order')


class ProductVariantInline(admin.TabularInline):
    model = ProductVariant
    extra = 2
    fields = ('color_name', 'color_hex', 'size', 'stock_qty', 'sku')
    readonly_fields = ('sku',)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'display_order', 'is_active')
    list_editable = ('display_order', 'is_active')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('name', 'category', 'price', 'promotional_price', 'total_stock', 'is_featured', 'is_active')
    list_filter = ('category', 'is_active', 'is_featured')
    search_fields = ('name', 'description', 'variants__sku')
    list_editable = ('is_featured', 'is_active')
    prepopulated_fields = {'slug': ('name',)}
    inlines = [ProductImageInline, ProductVariantInline]

    @admin.display(description='Estoque Total')
    def total_stock(self, obj):
        return f'{obj.total_stock} un.'