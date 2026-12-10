from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from PIL import Image
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from apps.catalog.models import Category, Product, ProductImage, ProductVariant
from apps.core.models import StoreSettings
from apps.core.validators import format_br_phone, normalize_br_phone, validate_hex_color
from apps.orders.models import Order
from apps.orders.services import expire_pending_orders


def _make_test_image(name='peca.jpg', color='#222222'):
    raw_img = Image.new('RGB', (800, 1000), color=color)
    buf = BytesIO()
    raw_img.save(buf, format='JPEG')
    return SimpleUploadedFile(name, buf.getvalue(), content_type='image/jpeg')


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
        with self.assertRaises(IntegrityError), transaction.atomic():
            StoreSettings.objects.create(store_name='Outra Loja')
        self.assertEqual(StoreSettings.objects.count(), 1)

    def test_product_image_auto_converts_to_webp(self):
        uploaded = _make_test_image('foto_celular.jpg')
        p_img = ProductImage.objects.create(product=self.product, image=uploaded, is_cover=True)
        self.assertTrue(p_img.image.name.endswith('.webp'))

    def test_home_query_count_scales_without_n_plus_1(self):
        for idx in range(5):
            prod = Product.objects.create(
                category=self.category,
                name=f'Peça Extra {idx}',
                price=Decimal('120.00'),
                is_active=True,
            )
            ProductImage.objects.create(
                product=prod,
                image=_make_test_image(f'extra_{idx}.jpg'),
                is_cover=True,
            )
            ProductVariant.objects.create(
                product=prod,
                color_name='Branco',
                color_hex='#FFFFFF',
                size='M',
                stock_qty=4,
            )

        with self.assertNumQueries(6):
            res = self.client.get(reverse('core:home'))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Peça Extra 4')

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

    def test_checkout_warns_and_blocks_submit_if_stock_dropped(self):
        self.client.post(reverse('orders:cart_add'), {'variant_id': self.variant_m.id, 'quantity': 3})

        self.variant_m.stock_qty = 1
        self.variant_m.save(update_fields=['stock_qty'])

        res = self.client.post(reverse('orders:checkout'), {
            'customer_name': 'Cliente Teste',
            'customer_phone': '81999990000',
            'delivery_method': 'PICKUP',
            'payment_method': 'PIX',
        })
        self.assertEqual(res.status_code, 200)
        self.assertEqual(Order.objects.count(), 0)
        self.assertContains(res, 'ajustada conforme o estoque atual')

    def test_order_success_is_isolated_to_creator_session(self):
        self.client.post(reverse('orders:cart_add'), {'variant_id': self.variant_m.id, 'quantity': 1})
        self.client.post(reverse('orders:checkout'), {
            'customer_name': 'Diego Kauã',
            'customer_phone': '81999990000',
            'delivery_method': 'PICKUP',
            'payment_method': 'PIX',
        })
        order = Order.objects.get()

        ok_res = self.client.get(reverse('orders:order_success', kwargs={'code': order.code}))
        self.assertEqual(ok_res.status_code, 200)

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

    def test_dashboard_product_create_without_and_with_image_and_duplicate_color_case(self):
        staff = User.objects.create_user(username='lojista', password='123', is_staff=True)
        self.client.force_login(staff)

        payload_no_img = {
            'category': self.category.id,
            'name': 'Calça Cargo Sem Foto',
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
            'images-0-order': '0',
        }
        res_no_img = self.client.post(reverse('dashboard:product_create'), payload_no_img)
        self.assertRedirects(res_no_img, reverse('dashboard:product_list'))
        self.assertTrue(Product.objects.filter(name='Calça Cargo Sem Foto').exists())

        payload_with_img = {
            'category': self.category.id,
            'name': 'Jaqueta Jeans Com Foto',
            'description': 'Denim',
            'price': '249.90',
            'is_active': 'on',
            'variants-TOTAL_FORMS': '2',
            'variants-INITIAL_FORMS': '0',
            'variants-MIN_NUM_FORMS': '0',
            'variants-MAX_NUM_FORMS': '1000',
            'variants-0-color_name': 'Preto',
            'variants-0-color_hex': '#111111',
            'variants-0-size': 'M',
            'variants-0-stock_qty': '2',
            'variants-1-color_name': 'preto',
            'variants-1-color_hex': '#111111',
            'variants-1-size': 'M',
            'variants-1-stock_qty': '3',
            'images-TOTAL_FORMS': '1',
            'images-INITIAL_FORMS': '0',
            'images-MIN_NUM_FORMS': '0',
            'images-MAX_NUM_FORMS': '1000',
            'images-0-image': _make_test_image('jaqueta.jpg'),
            'images-0-is_cover': 'on',
            'images-0-order': '0',
        }
        res_dup = self.client.post(reverse('dashboard:product_create'), payload_with_img)
        self.assertEqual(res_dup.status_code, 200)
        self.assertFalse(Product.objects.filter(name='Jaqueta Jeans Com Foto').exists())

        payload_with_img['variants-1-color_name'] = 'Azul'
        payload_with_img['images-0-image'] = _make_test_image('jaqueta_ok.jpg')
        res_ok = self.client.post(reverse('dashboard:product_create'), payload_with_img)
        self.assertRedirects(res_ok, reverse('dashboard:product_list'))
        created = Product.objects.get(name='Jaqueta Jeans Com Foto')
        self.assertTrue(created.images.first().image.name.endswith('.webp'))

    def test_login_is_locked_after_five_failures(self):
        User.objects.create_user(username='lojista', password='Senha-Forte-123', is_staff=True)
        url = reverse('dashboard:login')
        wrong = {'username': 'lojista', 'password': 'errada'}
        for _ in range(4):
            self.assertEqual(self.client.post(url, wrong).status_code, 200)
        self.assertEqual(self.client.post(url, wrong).status_code, 429)
        right = {'username': 'lojista', 'password': 'Senha-Forte-123'}
        self.assertEqual(self.client.post(url, right).status_code, 429)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_expired_order_restores_stock_only_once(self):
        self.client.post(reverse('orders:cart_add'), {'variant_id': self.variant_m.id, 'quantity': 2})
        self.client.post(reverse('orders:checkout'), {
            'customer_name': 'Cliente Teste',
            'customer_phone': '81999990000',
            'delivery_method': 'PICKUP',
            'payment_method': 'PIX',
        })
        order = Order.objects.get()
        self.assertEqual(expire_pending_orders(), 0)
        Order.objects.filter(pk=order.pk).update(created_at=timezone.now() - timedelta(hours=25))
        self.assertEqual(expire_pending_orders(), 1)
        self.assertEqual(expire_pending_orders(), 0)
        order.refresh_from_db()
        self.variant_m.refresh_from_db()
        self.assertEqual(order.status, 'EXPIRED')
        self.assertEqual(self.variant_m.stock_qty, 3)

    def _edit_payload(self, m_stock, m_seen, price='110.00'):
        return {
            'category': self.category.id, 'name': self.product.name, 'description': 'x',
            'price': price, 'is_active': 'on',
            'variants-TOTAL_FORMS': '2', 'variants-INITIAL_FORMS': '2',
            'variants-MIN_NUM_FORMS': '0', 'variants-MAX_NUM_FORMS': '1000',
            'variants-0-id': self.variant_m.id, 'variants-0-color_name': 'Preto',
            'variants-0-color_hex': '#111111', 'variants-0-size': 'M',
            'variants-0-stock_qty': str(m_stock), 'variants-0-stock_seen': str(m_seen),
            'variants-1-id': self.variant_g.id, 'variants-1-color_name': 'Preto',
            'variants-1-color_hex': '#111111', 'variants-1-size': 'G',
            'variants-1-stock_qty': '0', 'variants-1-stock_seen': '0',
            'images-TOTAL_FORMS': '0', 'images-INITIAL_FORMS': '0',
            'images-MIN_NUM_FORMS': '0', 'images-MAX_NUM_FORMS': '1000',
        }

    def test_product_edit_keeps_concurrent_sale_when_stock_untouched(self):
        self.client.force_login(User.objects.create_user(username='lojista', password='123', is_staff=True))
        url = reverse('dashboard:product_edit', args=[self.product.id])
        ProductVariant.objects.filter(pk=self.variant_m.pk).update(stock_qty=1)
        res = self.client.post(url, self._edit_payload(m_stock=3, m_seen=3))
        self.assertRedirects(res, reverse('dashboard:product_list'))
        self.variant_m.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(self.variant_m.stock_qty, 1)
        self.assertEqual(self.product.price, Decimal('110.00'))

    def test_product_edit_rejects_stock_change_over_stale_value(self):
        self.client.force_login(User.objects.create_user(username='lojista', password='123', is_staff=True))
        url = reverse('dashboard:product_edit', args=[self.product.id])
        ProductVariant.objects.filter(pk=self.variant_m.pk).update(stock_qty=1)
        res = self.client.post(url, self._edit_payload(m_stock=10, m_seen=3))
        self.assertEqual(res.status_code, 200)
        self.variant_m.refresh_from_db()
        self.assertEqual(self.variant_m.stock_qty, 1)

    def test_product_edit_applies_stock_change_when_fresh(self):
        self.client.force_login(User.objects.create_user(username='lojista', password='123', is_staff=True))
        url = reverse('dashboard:product_edit', args=[self.product.id])
        res = self.client.post(url, self._edit_payload(m_stock=8, m_seen=3))
        self.assertRedirects(res, reverse('dashboard:product_list'))
        self.variant_m.refresh_from_db()
        self.assertEqual(self.variant_m.stock_qty, 8)

    def test_br_phone_and_hex_validators(self):
        self.assertEqual(normalize_br_phone('+55 (81) 99999-0000'), '81999990000')
        self.assertEqual(normalize_br_phone('5581999990000'), '81999990000')
        self.assertEqual(format_br_phone('8133221100'), '(81) 3322-1100')
        for bad in [
            '', 'abc', '12345', '(81) 89999-0000', '(01) 99999-0000',
            '(81) 99999-9999', '(81) 1234-5678',
        ]:
            with self.assertRaises(ValidationError, msg=bad):
                normalize_br_phone(bad)
        validate_hex_color('#1a2B3c')
        for bad in ['red', '#12345', '#GGGGGG', '']:
            with self.assertRaises(ValidationError, msg=bad):
                validate_hex_color(bad)

    def test_checkout_rejects_invalid_phone_and_formats_valid_one(self):
        self.client.post(reverse('orders:cart_add'), {'variant_id': self.variant_m.id, 'quantity': 1})
        data = {
            'customer_name': 'Cliente Teste',
            'customer_phone': '123',
            'delivery_method': 'PICKUP',
            'payment_method': 'PIX',
        }
        res = self.client.post(reverse('orders:checkout'), data, follow=True)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(Order.objects.count(), 0)

        data['customer_phone'] = '81999990000'
        res_ok = self.client.post(reverse('orders:checkout'), data, follow=True)
        self.assertEqual(res_ok.status_code, 200)
        self.assertEqual(Order.objects.get().customer_phone, '(81) 99999-0000')

    def test_store_settings_validates_and_adds_ddi(self):
        self.client.force_login(User.objects.create_user(username='lojista', password='123', is_staff=True))
        url = reverse('dashboard:store_settings')
        base = {
            'store_name': 'Loja Teste',
            'tagline': '',
            'whatsapp_number': '(81) 98888-7777',
            'instagram_handle': 'lojateste',
            'primary_color': '#112233',
            'business_hours': '',
            'pickup_address': '',
            'delivery_info': '',
        }
        self.assertEqual(self.client.post(url, dict(base, primary_color='red')).status_code, 200)
        self.assertEqual(self.client.post(url, dict(base, whatsapp_number='123')).status_code, 200)
        self.assertRedirects(self.client.post(url, base), url)
        self.store.refresh_from_db()
        self.assertEqual(self.store.whatsapp_number, '5581988887777')
        self.assertEqual(self.store.primary_color, '#112233')

    def test_variant_hex_is_validated_on_server(self):
        variant = ProductVariant(
            product=self.product,
            color_name='Azul',
            color_hex='azul',
            size='P',
            stock_qty=1,
        )
        with self.assertRaises(ValidationError) as ctx:
            variant.full_clean()
        self.assertIn('color_hex', ctx.exception.message_dict)