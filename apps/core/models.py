import re
from django.core.exceptions import ValidationError
from django.db import models
from .validators import validate_br_phone, validate_hex_color, whatsapp_digits


class StoreSettings(models.Model):
    store_name = models.CharField('Nome da Loja', max_length=100, default='Studio Moda')
    tagline = models.CharField(
        'Slogan / Subtítulo',
        max_length=180,
        blank=True,
        default='Curadoria essencial e modelagem contemporânea para o seu dia a dia.',
    )
    logo = models.ImageField('Logo da Loja', upload_to='store/', blank=True, null=True)
    whatsapp_number = models.CharField(
        'WhatsApp (DDI + DDD + Número)',
        max_length=20,
        default='5581999999999',
        validators=[validate_br_phone],
        help_text='Ex: (81) 99999-9999. O DDI 55 é adicionado automaticamente.',
    )
    instagram_handle = models.CharField(
        'Instagram (sem @)',
        max_length=50,
        blank=True,
        default='studiomoda',
    )
    primary_color = models.CharField(
        'Cor Principal (HEX)',
        max_length=7,
        default='#111111',
        validators=[validate_hex_color],
        help_text='Ex: #111111',
    )
    pickup_address = models.CharField(
        'Endereço para Retirada',
        max_length=255,
        blank=True,
        default='Retirada na loja física sob agendamento',
    )
    delivery_info = models.CharField(
        'Informações de Entrega',
        max_length=255,
        blank=True,
        default='Entrega rápida via motoboy na região e envio para todo o Brasil',
    )
    business_hours = models.CharField(
        'Horário de Atendimento',
        max_length=120,
        blank=True,
        default='Seg a Sáb, das 09h às 19h',
    )

    class Meta:
        verbose_name = 'Configuração da Loja'
        verbose_name_plural = 'Configurações da Loja'

    def __str__(self):
        return self.store_name

    def save(self, *args, **kwargs):
        # Garante que exista apenas uma instância de configuração (Singleton)
        self.pk = 1
        try:
            self.whatsapp_number = whatsapp_digits(self.whatsapp_number)
        except ValidationError:
            pass
        super().save(*args, **kwargs)

    @property
    def clean_whatsapp(self):
        return re.sub(r'\D', '', self.whatsapp_number or '')

    @property
    def whatsapp_link(self):
        return f'https://wa.me/{self.clean_whatsapp}'