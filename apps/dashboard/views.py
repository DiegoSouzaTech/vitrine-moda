from decimal import Decimal
from functools import wraps
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from apps.catalog.models import Category, Product, ProductVariant
from apps.core.models import StoreSettings
from apps.orders.models import Order
from .forms import (
    CategoryForm,
    ProductForm,
    ProductImageFormSet,
    ProductVariantFormSet,
    StoreSettingsForm,
)


def staff_required(view_func):
    """Exige usuário autenticado e com permissão de equipe (is_staff)."""
    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_staff:
            messages.error(request, 'Acesso restrito à equipe da loja.')
            return redirect('core:home')
        return view_func(request, *args, **kwargs)
    return _wrapped


def dashboard_login(request):
    if request.user.is_authenticated and request.user.is_staff:
        return redirect('dashboard:index')

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        user = authenticate(request, username=username, password=password)
        if user is not None and user.is_staff:
            login(request, user)
            next_url = request.GET.get('next') or 'dashboard:index'
            return redirect(next_url)
        messages.error(request, 'Usuário ou senha inválidos.')

    return render(request, 'dashboard/login.html')


@require_POST
def dashboard_logout(request):
    logout(request)
    messages.info(request, 'Sessão encerrada com segurança.')
    return redirect('dashboard:login')


@staff_required
def dashboard_index(request):
    pending_orders = Order.objects.filter(status='PENDING').prefetch_related('items')[:8]
    pending_count = Order.objects.filter(status='PENDING').count()
    confirmed_count = Order.objects.filter(status='CONFIRMED').count()
    confirmed_revenue = (
        Order.objects.filter(status='CONFIRMED').aggregate(total=Sum('total_amount'))['total']
        or Decimal('0.00')
    )
    low_stock_variants = (
        ProductVariant.objects.filter(product__is_active=True, stock_qty__lte=2)
        .select_related('product')
        .order_by('stock_qty', 'product__name')[:10]
    )

    context = {
        'pending_orders': pending_orders,
        'pending_count': pending_count,
        'confirmed_count': confirmed_count,
        'confirmed_revenue': confirmed_revenue,
        'low_stock_variants': low_stock_variants,
        'active_products_count': Product.objects.filter(is_active=True).count(),
    }
    return render(request, 'dashboard/index.html', context)


@staff_required
def order_list(request):
    status_filter = request.GET.get('status', '').strip()
    orders = Order.objects.prefetch_related('items').all()
    if status_filter in ('PENDING', 'CONFIRMED', 'CANCELED'):
        orders = orders.filter(status=status_filter)

    return render(request, 'dashboard/order_list.html', {
        'orders': orders,
        'status_filter': status_filter,
    })


@staff_required
@require_POST
def order_change_status(request, order_id):
    new_status = request.POST.get('status')
    if new_status not in ('CONFIRMED', 'CANCELED'):
        messages.error(request, 'Ação inválida.')
        return redirect('dashboard:order_list')

    with transaction.atomic():
        order = get_object_or_404(
            Order.objects.select_for_update().prefetch_related('items__variant'),
            id=order_id,
        )

        if order.status == new_status:
            return redirect(request.META.get('HTTP_REFERER') or 'dashboard:order_list')

        # Se cancelar um pedido que estava Pendente ou Confirmado, devolve o estoque
        if new_status == 'CANCELED' and order.status in ('PENDING', 'CONFIRMED'):
            for item in order.items.all():
                if item.variant:
                    variant = ProductVariant.objects.select_for_update().get(pk=item.variant.pk)
                    variant.stock_qty += item.quantity
                    variant.save(update_fields=['stock_qty'])
            order.status = 'CANCELED'
            order.save(update_fields=['status', 'updated_at'])
            messages.warning(request, f'Pedido #{order.code} cancelado e estoque estornado.')

        # Se confirmar uma venda que estava Pendente (estoque já foi reservado na criação)
        elif new_status == 'CONFIRMED' and order.status == 'PENDING':
            order.status = 'CONFIRMED'
            order.save(update_fields=['status', 'updated_at'])
            messages.success(request, f'Venda #{order.code} confirmada!')

        # Caso reative um pedido que havia sido cancelado, abate novamente se houver saldo
        elif new_status == 'CONFIRMED' and order.status == 'CANCELED':
            for item in order.items.all():
                if item.variant:
                    variant = ProductVariant.objects.select_for_update().get(pk=item.variant.pk)
                    if variant.stock_qty < item.quantity:
                        messages.error(request, f'Sem estoque suficiente para reativar #{order.code}.')
                        return redirect(request.META.get('HTTP_REFERER') or 'dashboard:order_list')
                    variant.stock_qty -= item.quantity
                    variant.save(update_fields=['stock_qty'])
            order.status = 'CONFIRMED'
            order.save(update_fields=['status', 'updated_at'])
            messages.success(request, f'Venda #{order.code} reativada e confirmada!')

    return redirect(request.META.get('HTTP_REFERER') or 'dashboard:order_list')


@staff_required
def product_list(request):
    query = request.GET.get('q', '').strip()
    products = Product.objects.select_related('category').prefetch_related('images', 'variants').all()
    if query:
        products = products.filter(name__icontains=query)

    return render(request, 'dashboard/product_list.html', {
        'products': products,
        'query': query,
    })


@staff_required
def product_create(request):
    if request.method == 'POST':
        form = ProductForm(request.POST)
        variant_formset = ProductVariantFormSet(request.POST, prefix='variants')
        image_formset = ProductImageFormSet(request.POST, request.FILES, prefix='images')

        if form.is_valid() and variant_formset.is_valid() and image_formset.is_valid():
            with transaction.atomic():
                product = form.save()
                variant_formset.instance = product
                variant_formset.save()
                image_formset.instance = product
                image_formset.save()
            messages.success(request, f'Peça "{product.name}" cadastrada com sucesso!')
            return redirect('dashboard:product_list')
    else:
        form = ProductForm()
        variant_formset = ProductVariantFormSet(prefix='variants')
        image_formset = ProductImageFormSet(prefix='images')

    return render(request, 'dashboard/product_form.html', {
        'form': form,
        'variant_formset': variant_formset,
        'image_formset': image_formset,
        'is_edit': False,
    })


@staff_required
def product_edit(request, product_id):
    product = get_object_or_404(Product, id=product_id)

    if request.method == 'POST':
        form = ProductForm(request.POST, instance=product)
        variant_formset = ProductVariantFormSet(request.POST, instance=product, prefix='variants')
        image_formset = ProductImageFormSet(request.POST, request.FILES, instance=product, prefix='images')

        if form.is_valid() and variant_formset.is_valid() and image_formset.is_valid():
            with transaction.atomic():
                form.save()
                variant_formset.save()
                image_formset.save()
            messages.success(request, f'Peça "{product.name}" atualizada!')
            return redirect('dashboard:product_list')
    else:
        form = ProductForm(instance=product)
        variant_formset = ProductVariantFormSet(instance=product, prefix='variants')
        image_formset = ProductImageFormSet(instance=product, prefix='images')

    return render(request, 'dashboard/product_form.html', {
        'form': form,
        'variant_formset': variant_formset,
        'image_formset': image_formset,
        'product': product,
        'is_edit': True,
    })


@staff_required
@require_POST
def product_delete(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    name = product.name
    product.delete()
    messages.success(request, f'Peça "{name}" excluída.')
    return redirect('dashboard:product_list')


@staff_required
def category_list(request):
    categories = Category.objects.all()
    if request.method == 'POST':
        form = CategoryForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Categoria criada!')
            return redirect('dashboard:category_list')
    else:
        form = CategoryForm()

    return render(request, 'dashboard/category_list.html', {
        'categories': categories,
        'form': form,
    })


@staff_required
@require_POST
def category_delete(request, category_id):
    category = get_object_or_404(Category, id=category_id)
    if category.products.exists():
        messages.error(request, 'Não é possível excluir uma categoria que possui produtos vinculados.')
    else:
        category.delete()
        messages.success(request, 'Categoria removida.')
    return redirect('dashboard:category_list')


@staff_required
def store_settings_edit(request):
    store, _ = StoreSettings.objects.get_or_create(pk=1)
    if request.method == 'POST':
        form = StoreSettingsForm(request.POST, request.FILES, instance=store)
        if form.is_valid():
            form.save()
            messages.success(request, 'Configurações da loja atualizadas!')
            return redirect('dashboard:store_settings')
    else:
        form = StoreSettingsForm(instance=store)

    return render(request, 'dashboard/store_settings.html', {'form': form})