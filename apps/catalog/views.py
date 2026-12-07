import json
from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404, render
from .models import Category, Product, ProductImage, ProductVariant


def catalog_home(request):
    selected_category = request.GET.get('categoria', '').strip()
    selected_size = request.GET.get('tamanho', '').strip()
    search_query = request.GET.get('q', '').strip()

    categories = Category.objects.filter(is_active=True)

    size_order = {'PP': 1, 'P': 2, 'M': 3, 'G': 4, 'GG': 5, 'XG': 6, 'U': 7}
    raw_sizes = set(
        ProductVariant.objects.filter(
            product__is_active=True,
            stock_qty__gt=0,
        ).values_list('size', flat=True)
    )
    available_filter_sizes = sorted(raw_sizes, key=lambda s: (size_order.get(s, 99), s))

    products = (
        Product.objects.filter(is_active=True, category__is_active=True)
        .select_related('category')
        .prefetch_related(
            Prefetch('images', queryset=ProductImage.objects.order_by('-is_cover', 'order', 'id')),
            Prefetch('variants', queryset=ProductVariant.objects.order_by('color_name', 'id')),
        )
    )

    if selected_category:
        products = products.filter(category__slug=selected_category)

    if selected_size:
        products = products.filter(
            variants__size=selected_size,
            variants__stock_qty__gt=0,
        ).distinct()

    if search_query:
        products = products.filter(
            Q(name__icontains=search_query)
            | Q(description__icontains=search_query)
            | Q(category__name__icontains=search_query)
        )

    context = {
        'products': products,
        'categories': categories,
        'available_filter_sizes': available_filter_sizes,
        'selected_category': selected_category,
        'selected_size': selected_size,
        'search_query': search_query,
        'has_active_filters': bool(selected_category or selected_size or search_query),
    }
    return render(request, 'core/home.html', context)


def product_detail(request, slug):
    product = get_object_or_404(
        Product.objects.select_related('category').prefetch_related('images', 'variants'),
        slug=slug,
        is_active=True,
    )

    images = list(product.images.all())
    variants = list(product.variants.all())

    variants_payload = [
        {
            'id': v.id,
            'color_name': v.color_name,
            'color_hex': v.color_hex,
            'size': v.size,
            'stock_qty': v.stock_qty,
            'sku': v.sku,
        }
        for v in variants
    ]

    images_payload = [
        {
            'id': img.id,
            'url': img.image.url,
            'color_tag': (img.color_tag or '').strip().lower(),
        }
        for img in images
    ]

    related_products = (
        Product.objects.filter(category=product.category, is_active=True)
        .exclude(pk=product.pk)
        .select_related('category')
        .prefetch_related('images', 'variants')[:4]
    )

    context = {
        'product': product,
        'images': images,
        'variants_json': json.dumps(variants_payload),
        'images_json': json.dumps(images_payload),
        'related_products': related_products,
    }
    return render(request, 'catalog/product_detail.html', context)