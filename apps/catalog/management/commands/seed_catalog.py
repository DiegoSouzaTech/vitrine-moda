from decimal import Decimal
from io import BytesIO
from PIL import Image, ImageDraw
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from apps.catalog.models import Category, Product, ProductImage, ProductVariant


def generate_placeholder_image(bg_hex, label_text):
    """Gera uma imagem editorial vertical 3:4 limpa para testes locais."""
    img = Image.new('RGB', (900, 1200), color=bg_hex)
    draw = ImageDraw.Draw(img)
    # Moldura interna minimalista
    draw.rectangle([48, 48, 852, 1152], outline='#E5E5E3', width=3)
    draw.text((90, 1060), label_text.upper(), fill='#111111' if bg_hex != '#1C1C1E' else '#F8F8F7')
    buffer = BytesIO()
    img.save(buffer, format='WEBP', quality=85)
    buffer.seek(0)
    return ContentFile(buffer.read(), name='seed.webp')


class Command(BaseCommand):
    help = 'Popula o banco de dados com categorias, produtos e variantes de moda.'

    def handle(self, *args, **options):
        self.stdout.write('Criando categorias...')
        categories_data = [
            ('Camisetas', 1),
            ('Calças & Alfaiataria', 2),
            ('Moletons & Jaquetas', 3),
            ('Acessórios', 4),
        ]
        categories = {}
        for name, order in categories_data:
            cat, _ = Category.objects.get_or_create(
                name=name,
                defaults={'display_order': order, 'is_active': True},
            )
            categories[name] = cat

        products_data = [
            {
                'category': categories['Camisetas'],
                'name': 'Camiseta Heavyweight Boxy',
                'description': 'Malha 100% algodão penteado 240g/m² com modelagem boxy estruturada e gola canelada reforçada.',
                'price': Decimal('119.90'),
                'promotional_price': Decimal('99.90'),
                'is_featured': True,
                'bg_hex': '#EAE8E3',
                'variants': [
                    ('Preto Ônix', '#111111', 'P', 4),
                    ('Preto Ônix', '#111111', 'M', 6),
                    ('Preto Ônix', '#111111', 'G', 2),
                    ('Preto Ônix', '#111111', 'GG', 0),
                    ('Off-White', '#F5F4EF', 'P', 3),
                    ('Off-White', '#F5F4EF', 'M', 5),
                    ('Off-White', '#F5F4EF', 'G', 4),
                ],
            },
            {
                'category': categories['Camisetas'],
                'name': 'Camiseta Essencial Pima',
                'description': 'Toque ultra macio em algodão peruano com caimento slim contemporâneo.',
                'price': Decimal('139.90'),
                'promotional_price': None,
                'is_featured': True,
                'bg_hex': '#DDE2DC',
                'variants': [
                    ('Verde Sálvia', '#6B7F6E', 'P', 2),
                    ('Verde Sálvia', '#6B7F6E', 'M', 5),
                    ('Verde Sálvia', '#6B7F6E', 'G', 3),
                    ('Branco Puro', '#FFFFFF', 'M', 4),
                    ('Branco Puro', '#FFFFFF', 'G', 4),
                ],
            },
            {
                'category': categories['Calças & Alfaiataria'],
                'name': 'Calça Cargo Sarja Relaxed',
                'description': 'Sarja encorpada com bolsos utilitários laterais e ajuste discreto na barra.',
                'price': Decimal('229.90'),
                'promotional_price': Decimal('189.90'),
                'is_featured': True,
                'bg_hex': '#DFD8CE',
                'variants': [
                    ('Areia', '#C8B9A6', '38', 2),
                    ('Areia', '#C8B9A6', '40', 4),
                    ('Areia', '#C8B9A6', '42', 3),
                    ('Preto Carvão', '#1C1C1E', '40', 5),
                    ('Preto Carvão', '#1C1C1E', '42', 1),
                ],
            },
            {
                'category': categories['Calças & Alfaiataria'],
                'name': 'Calça Chino Alfaiataria Leve',
                'description': 'Corte reto versátil que transita entre o casual e o escritório com elastano confortável.',
                'price': Decimal('219.90'),
                'promotional_price': None,
                'is_featured': False,
                'bg_hex': '#D5DCE4',
                'variants': [
                    ('Azul Marinho', '#1E293B', '38', 3),
                    ('Azul Marinho', '#1E293B', '40', 3),
                    ('Azul Marinho', '#1E293B', '44', 2),
                ],
            },
            {
                'category': categories['Moletons & Jaquetas'],
                'name': 'Moletom Canguru Minimal',
                'description': 'Moletom peluciado 3 cabos de alta gramatura, sem estampas frontais e capuz duplo.',
                'price': Decimal('259.90'),
                'promotional_price': None,
                'is_featured': True,
                'bg_hex': '#E4E4E7',
                'variants': [
                    ('Cinza Mescla', '#9CA3AF', 'P', 1),
                    ('Cinza Mescla', '#9CA3AF', 'M', 2),
                    ('Cinza Mescla', '#9CA3AF', 'G', 0),
                    ('Preto Ônix', '#111111', 'G', 3),
                    ('Preto Ônix', '#111111', 'GG', 2),
                ],
            },
            {
                'category': categories['Acessórios'],
                'name': 'Boné Dad Hat Sarja Lavada',
                'description': 'Aba curva estruturada com fecho traseiro em fivela metálica ajustável.',
                'price': Decimal('79.90'),
                'promotional_price': Decimal('59.90'),
                'is_featured': False,
                'bg_hex': '#E7E2D8',
                'variants': [
                    ('Cáqui', '#B5A68E', 'U', 8),
                    ('Preto Ônix', '#111111', 'U', 5),
                ],
            },
        ]

        for item in products_data:
            product, created = Product.objects.get_or_create(
                name=item['name'],
                defaults={
                    'category': item['category'],
                    'description': item['description'],
                    'price': item['price'],
                    'promotional_price': item['promotional_price'],
                    'is_featured': item['is_featured'],
                    'is_active': True,
                },
            )
            if created:
                img_file = generate_placeholder_image(item['bg_hex'], item['name'])
                ProductImage.objects.create(
                    product=product,
                    image=img_file,
                    is_cover=True,
                    order=1,
                )
                for color_name, color_hex, size, qty in item['variants']:
                    ProductVariant.objects.create(
                        product=product,
                        color_name=color_name,
                        color_hex=color_hex,
                        size=size,
                        stock_qty=qty,
                    )
                self.stdout.write(self.style.SUCCESS(f'Produto criado: {product.name}'))

        self.stdout.write(self.style.SUCCESS('Seed concluído com sucesso!'))