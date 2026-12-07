from io import BytesIO
import os
import uuid
from PIL import Image
from django.core.files.base import ContentFile
from django.db import models
from django.utils.text import slugify


class Category(models.Model):
    name = models.CharField('Nome da Categoria', max_length=80, unique=True)
    slug = models.SlugField('Slug', max_length=100, unique=True, blank=True)
    is_active = models.BooleanField('Ativa', default=True)
    display_order = models.PositiveIntegerField('Ordem de Exibição', default=0)

    class Meta:
        verbose_name = 'Categoria'
        verbose_name_plural = 'Categorias'
        ordering = ['display_order', 'name']

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)


class Product(models.Model):
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name='products',
        verbose_name='Categoria',
    )
    name = models.CharField('Nome da Peça', max_length=140)
    slug = models.SlugField('Slug', max_length=160, unique=True, blank=True)
    description = models.TextField('Descrição / Composição', blank=True)
    price = models.DecimalField('Preço (R$)', max_digits=10, decimal_places=2)
    promotional_price = models.DecimalField(
        'Preço Promocional (R$)',
        max_digits=10,
        decimal_places=2,
        blank=True,
        null=True,
        help_text='Deixe vazio se não estiver em promoção.',
    )
    is_active = models.BooleanField('Ativo na Vitrine', default=True)
    is_featured = models.BooleanField('Destaque', default=False)
    created_at = models.DateTimeField('Criado em', auto_now_add=True)
    updated_at = models.DateTimeField('Atualizado em', auto_now=True)

    class Meta:
        verbose_name = 'Produto'
        verbose_name_plural = 'Produtos'
        ordering = ['-is_featured', '-created_at']

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.name)
            slug = base_slug
            counter = 1
            while Product.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f'{base_slug}-{counter}'
                counter += 1
            self.slug = slug
        super().save(*args, **kwargs)

    @property
    def current_price(self):
        if self.promotional_price and self.promotional_price < self.price:
            return self.promotional_price
        return self.price

    @property
    def has_discount(self):
        return bool(self.promotional_price and self.promotional_price < self.price)

    @property
    def cover_image(self):
        cover = self.images.filter(is_cover=True).first()
        return cover or self.images.first()

    @property
    def total_stock(self):
        return sum(v.stock_qty for v in self.variants.all())

    @property
    def is_low_stock(self):
        stock = self.total_stock
        return 0 < stock <= 3

    @property
    def available_colors(self):
        """Retorna lista única de dicionários {'name': ..., 'hex': ...} com estoque > 0."""
        seen = set()
        colors = []
        for variant in self.variants.filter(stock_qty__gt=0):
            key = (variant.color_name.strip().lower(), variant.color_hex.upper())
            if key not in seen:
                seen.add(key)
                colors.append({
                    'name': variant.color_name,
                    'hex': variant.color_hex,
                })
        return colors

    @property
    def available_sizes(self):
        """Retorna tamanhos disponíveis na ordem lógica de vestuário."""
        size_order = {'PP': 1, 'P': 2, 'M': 3, 'G': 4, 'GG': 5, 'XG': 6, 'U': 7}
        sizes = set(
            self.variants.filter(stock_qty__gt=0).values_list('size', flat=True)
        )
        return sorted(sizes, key=lambda s: (size_order.get(s, 99), s))


class ProductImage(models.Model):
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name='images',
        verbose_name='Produto',
    )
    image = models.ImageField('Imagem', upload_to='products/%Y/%m/')
    color_tag = models.CharField(
        'Cor Relacionada (Opcional)',
        max_length=40,
        blank=True,
        help_text='Ex: Preto, Off-White (deve bater com o nome da cor na variante).',
    )
    is_cover = models.BooleanField('Foto de Capa', default=False)
    order = models.PositiveIntegerField('Ordem', default=0)

    class Meta:
        verbose_name = 'Imagem do Produto'
        verbose_name_plural = 'Imagens do Produto'
        ordering = ['-is_cover', 'order', 'id']

    def __str__(self):
        return f'Imagem de {self.product.name}'

    def save(self, *args, **kwargs):
        # Converte e redimensiona automaticamente para WebP antes de salvar
        if self.image and not str(self.image.name).lower().endswith('.webp'):
            img = Image.open(self.image)
            if img.mode in ('RGBA', 'P'):
                img = img.convert('RGB')

            max_width = 1200
            if img.width > max_width:
                ratio = max_width / float(img.width)
                new_height = int(float(img.height) * ratio)
                img = img.resize((max_width, new_height), Image.Resampling.LANCZOS)

            buffer = BytesIO()
            img.save(buffer, format='WEBP', quality=85, optimize=True)
            buffer.seek(0)

            base_name = os.path.splitext(os.path.basename(self.image.name))[0]
            new_filename = f'{slugify(base_name) or "peca"}-{uuid.uuid4().hex[:6]}.webp'
            self.image.save(new_filename, ContentFile(buffer.read()), save=False)

        super().save(*args, **kwargs)


class ProductVariant(models.Model):
    SIZE_CHOICES = [
        ('PP', 'PP'),
        ('P', 'P'),
        ('M', 'M'),
        ('G', 'G'),
        ('GG', 'GG'),
        ('XG', 'XG'),
        ('U', 'Tamanho Único'),
        ('36', '36'),
        ('38', '38'),
        ('40', '40'),
        ('42', '42'),
        ('44', '44'),
        ('46', '46'),
    ]

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name='variants',
        verbose_name='Produto',
    )
    color_name = models.CharField('Nome da Cor', max_length=40, default='Preto')
    color_hex = models.CharField(
        'Código HEX da Cor',
        max_length=7,
        default='#111111',
        help_text='Ex: #111111 para Preto, #F5F5F0 para Off-White',
    )
    size = models.CharField('Tamanho', max_length=10, choices=SIZE_CHOICES, default='M')
    stock_qty = models.PositiveIntegerField('Quantidade em Estoque', default=0)
    sku = models.CharField('Código SKU', max_length=50, unique=True, blank=True)

    class Meta:
        verbose_name = 'Variante (Cor/Tamanho)'
        verbose_name_plural = 'Variantes (Cor/Tamanho)'
        ordering = ['color_name', 'id']
        constraints = [
            models.UniqueConstraint(
                fields=['product', 'color_name', 'size'],
                name='unique_product_color_size',
            )
        ]

    def __str__(self):
        return f'{self.product.name} — {self.color_name} ({self.size}) [{self.stock_qty} un.]'

    def save(self, *args, **kwargs):
        if not self.sku:
            prefix = slugify(self.product.name)[:6].upper() or 'PROD'
            color_code = slugify(self.color_name)[:3].upper() or 'COR'
            random_part = uuid.uuid4().hex[:4].upper()
            self.sku = f'{prefix}-{color_code}-{self.size}-{random_part}'
        super().save(*args, **kwargs)