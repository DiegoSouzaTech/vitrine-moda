from decimal import Decimal
import secrets
from urllib.parse import quote
from django.db import models
from apps.catalog.models import ProductVariant


class Order(models.Model):
    DELIVERY_CHOICES = [
        ('PICKUP', 'Retirar na Loja'),
        ('LOCAL_DELIVERY', 'Entrega Local (Motoboy)'),
        ('SHIPPING', 'Envio (Correios / Transportadora)'),
    ]

    PAYMENT_CHOICES = [
        ('PIX', 'Pix'),
        ('CREDIT_CARD', 'Cartão de Crédito'),
        ('DEBIT_CARD', 'Cartão de Débito'),
        ('CASH', 'Dinheiro na Entrega/Retirada'),
    ]

    STATUS_CHOICES = [
        ('PENDING', 'Pendente (Aguardando WhatsApp)'),
        ('CONFIRMED', 'Venda Confirmada'),
        ('CANCELED', 'Cancelado (Estoque Estornado)'),
        ('EXPIRED', 'Expirado (Estoque Devolvido)'),
    ]

    code = models.CharField('Código do Pedido', max_length=20, unique=True, blank=True)
    customer_name = models.CharField('Nome do Cliente', max_length=120)
    customer_phone = models.CharField('WhatsApp do Cliente', max_length=25)
    delivery_method = models.CharField(
        'Forma de Recebimento',
        max_length=20,
        choices=DELIVERY_CHOICES,
        default='PICKUP',
    )
    delivery_address = models.CharField(
        'Endereço de Entrega',
        max_length=255,
        blank=True,
    )
    payment_method = models.CharField(
        'Forma de Pagamento Pretendida',
        max_length=20,
        choices=PAYMENT_CHOICES,
        default='PIX',
    )
    notes = models.TextField('Observações', blank=True)
    status = models.CharField(
        'Status',
        max_length=20,
        choices=STATUS_CHOICES,
        default='PENDING',
    )
    total_amount = models.DecimalField(
        'Valor Total (R$)',
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
    )
    created_at = models.DateTimeField('Criado em', auto_now_add=True)
    updated_at = models.DateTimeField('Atualizado em', auto_now=True)

    class Meta:
        verbose_name = 'Pedido'
        verbose_name_plural = 'Pedidos'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.code} — {self.customer_name}'

    @property
    def customer_whatsapp_digits(self):
        digits = ''.join(ch for ch in self.customer_phone if ch.isdigit())
        return f'55{digits}' if len(digits) in (10, 11) else digits

    def save(self, *args, **kwargs):
        if not self.code:
            while True:
                candidate = f'PED-{secrets.token_hex(4).upper()}'
                if not Order.objects.filter(code=candidate).exists():
                    self.code = candidate
                    break
        super().save(*args, **kwargs)

    def build_whatsapp_url(self, store):
        lines = [
            f'Olá, *{store.store_name}*! Acabei de montar um pedido no catálogo:',
            f'*Pedido:* #{self.code}',
            f'*Cliente:* {self.customer_name}',
            '',
            '*Itens selecionados:*',
        ]
        for item in self.items.all():
            subtotal = item.unit_price * item.quantity
            lines.append(
                f'• {item.quantity}x {item.product_name_snapshot} '
                f'({item.variant_description_snapshot}) — R$ {subtotal:.2f}'
            )

        lines.extend([
            '',
            f'*Total estimado:* R$ {self.total_amount:.2f}',
            f'*Recebimento:* {self.get_delivery_method_display()}',
        ])

        if self.delivery_address:
            lines.append(f'*Endereço:* {self.delivery_address}')

        lines.append(f'*Pagamento:* {self.get_payment_method_display()}')

        if self.notes:
            lines.append(f'*Obs.:* {self.notes}')

        message = '\n'.join(lines)
        return f'https://wa.me/{store.clean_whatsapp}?text={quote(message)}'


class OrderItem(models.Model):
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name='items',
        verbose_name='Pedido',
    )
    variant = models.ForeignKey(
        ProductVariant,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='order_items',
        verbose_name='Variante',
    )
    product_name_snapshot = models.CharField('Nome do Produto', max_length=140)
    variant_description_snapshot = models.CharField('Cor / Tamanho / SKU', max_length=120)
    unit_price = models.DecimalField('Preço Unitário (R$)', max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField('Quantidade', default=1)

    class Meta:
        verbose_name = 'Item do Pedido'
        verbose_name_plural = 'Itens do Pedido'

    def __str__(self):
        return f'{self.quantity}x {self.product_name_snapshot}'

    @property
    def subtotal(self):
        return self.unit_price * self.quantity