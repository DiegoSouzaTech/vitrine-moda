from decimal import Decimal
from io import BytesIO
from PIL import Image
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse
from apps.catalog.models import Category, Product, ProductImage, ProductVariant
from apps.core.models import StoreSettings
from apps.orders.models import Order


class VitrineModaFlowTests(TestCase):
    def setUp(self):
        self.store, _ = StoreSettings.objects.get_or_create(
            pk=1,
            defaults={
                'store_name': 'Loja Teste',
                'whatsapp_number': '5581988887777',
            },
        )
        self.category = Category.objects.create(name='Camisetas', display_order=1)
        self.product = Product.objects.create(
            category=self.category,
            name='Camiseta Essential',
            description='Algodão 100%',
            price=Decimal('100.00'),
            promotional_price=Decimal('80.00'),
            is_active=True,
        )
        self.variant_m = ProductVariant.objects.create(
            product=self.product,
            color_name='preto',
            color_hex='#111111',
            size='M',
            stock_qty=3,
        )
        self.variant_g = ProductVariant.objects.create(
            product=self.product,
            color_name='preto',
            color_hex='#111111',
            size='G',
            stock_qty=0,
        )

    def test_store_settings_singleton_and_whatsapp_link(self):
        self.assertEqual(self.store.whatsapp_link, 'https://wa.me/5581988887777')
        second = StoreSettings.objects.create(store_name='Outra Loja')
        self.assertEqual(second.pk, 1)
        self.assertEqual(StoreSettings.objects.count(), 1)

    def test_product_image_auto_converts_to_webp(self):
        raw_img = Image.new('RGB', (1600, 2000), color='#222222')
        buf = BytesIO()
        raw_img.save(buf, format='JPEG')
        uploaded = SimpleUploadedFile('foto_celular.jpg', buf.getvalue(), content_type='image/jpeg')

        p_img = ProductImage.objects.create(product=self.product, image=uploaded, is_cover=True)
        self.assertTrue(p_img.image.name.endswith('.webp'))

    def test_home_query_count_is_bounded(self):
        # Garante ausência de N+1 queries na home
        with self.assertNumQueries(6):
            res = self.client.get(reverse('core:home'))
        self.assertEqual(res.status_code, 200)

    def test_catalog_size_filter_only_shows_in_stock_variants(self):
        res_m = self.client.get(reverse('core:home'), {'tamanho': 'M'})
        self.assertContains(res_m, 'Camiseta Essential')

        res_g = self.client.get(reverse('core:home'), {'tamanho': 'G'})
        self.assertNotContains(res_g, 'Camiseta Essential')

    def test_cart_blocks_invalid_variant_and_external_next(self):
        res_invalid = self.client.post(reverse('orders:cart_add'), {'variant_id': 'abc'})
        self.assertEqual(res_invalid.status_code, 404)

        res_redirect = self.client.post(
            reverse('orders:cart_add'),
            {'variant_id': self.variant_m.id, 'quantity': 1, 'next': 'https://evil.com/phishing'},
        )
        self.assertRedirects(res_redirect, '/', fetch_redirect_response=False)

    def test_order_success_is_isolated_to_creator_session(self):
        self.client.post(reverse('orders:cart_add'), {'variant_id': self.variant_m.id, 'quantity': 1})
        self.client.post(reverse('orders:checkout'), {
            'customer_name': 'Diego Kauã',
            'customer_phone': '81999990000',
            'delivery_method': 'PICKUP',
            'payment_method': 'PIX',
        })
        order = Order.objects.get()

        # Sessão criadora acessa normalmente
        ok_res = self.client.get(reverse('orders:order_success', kwargs={'code': order.code}))
        self.assertEqual(ok_res.status_code, 200)

        # Outra sessão anônima recebe 404 (sem vazamento de dados)
        other_client = Client()
        forbidden_res = other_client.get(reverse('orders:order_success', kwargs={'code': order.code}))
        self.assertEqual(forbidden_res.status_code, 404)

    def test_double_cancel_does_not_double_restore_stock(self):
        self.client.post(reverse('orders:cart_add'), {'variant_id': self.variant_m.id, 'quantity': 2})
        self.client.post(reverse('orders:checkout'), {
            'customer_name': 'Cliente Teste',
            'customer_phone': '81988880000',
            'delivery_method': 'PICKUP',
            'payment_method': 'PIX',
        })
        order = Order.objects.get()

        staff = User.objects.create_user(username='lojista', password='123', is_staff=True)
        self.client.force_login(staff)

        cancel_url = reverse('dashboard:order_change_status', kwargs={'order_id': order.id})
        self.client.post(cancel_url, {'status': 'CANCELED'})
        self.client.post(cancel_url, {'status': 'CANCELED'})

        self.variant_m.refresh_from_db()
        self.assertEqual(self.variant_m.stock_qty, 3)

    def test_dashboard_product_create_without_and_with_image(self):
        staff = User.objects.create_user(username='lojista', password='123', is_staff=True)
        self.client.force_login(staff)

        payload = {
            'category': self.category.id,
            'name': 'Calça Cargo Teste',
            'description': 'Sarja',
            'price': '199.90',
            'is_active': 'on',
            'variants-TOTAL_FORMS': '1',
            'variants-INITIAL_FORMS': '0',
            'variants-MIN_NUM_FORMS': '0',
            'variants-MAX_NUM_FORMS': '1000',
            'variants-0-color_name': 'Areia',
            'variants-0-color_hex': '#C8B9A6',
            'variants-0-size': '40',
            'variants-0-stock_qty': '5',
            'images-TOTAL_FORMS': '1',
            'images-INITIAL_FORMS': '0',
            'images-MIN_NUM_FORMS': '0',
            'images-MAX_NUM_FORMS': '1000',
        }
        res = self.client.post(reverse('dashboard:product_create'), payload)
        self.assertRedirects(res, reverse('dashboard:product_list'))
        self.assertTrue(Product.objects.filter(name='Calça Cargo Teste').exists())