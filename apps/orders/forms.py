from django import forms
from apps.core.validators import format_br_phone
from .models import Order


class CheckoutForm(forms.ModelForm):
    class Meta:
        model = Order
        fields = [
            'customer_name',
            'customer_phone',
            'delivery_method',
            'delivery_address',
            'payment_method',
            'notes',
        ]
        widgets = {
            'customer_name': forms.TextInput(attrs={
                'placeholder': 'Seu nome completo',
                'class': 'w-full h-11 px-3.5 rounded-lg bg-white border border-hairline focus:border-ink text-sm outline-none transition',
            }),
            'customer_phone': forms.TextInput(attrs={
                'placeholder': '(81) 99999-9999',
                'class': 'w-full h-11 px-3.5 rounded-lg bg-white border border-hairline focus:border-ink text-sm outline-none transition',
            }),
            'delivery_method': forms.Select(attrs={
                'x-model': 'deliveryMethod',
                'class': 'w-full h-11 px-3.5 rounded-lg bg-white border border-hairline focus:border-ink text-sm outline-none transition',
            }),
            'delivery_address': forms.TextInput(attrs={
                'placeholder': 'Rua, número, bairro e ponto de referência',
                'class': 'w-full h-11 px-3.5 rounded-lg bg-white border border-hairline focus:border-ink text-sm outline-none transition',
            }),
            'payment_method': forms.Select(attrs={
                'class': 'w-full h-11 px-3.5 rounded-lg bg-white border border-hairline focus:border-ink text-sm outline-none transition',
            }),
            'notes': forms.Textarea(attrs={
                'rows': 2,
                'placeholder': 'Ex: Embrulhar para presente, horário preferido...',
                'class': 'w-full p-3.5 rounded-lg bg-white border border-hairline focus:border-ink text-sm outline-none transition',
            }),
        }

    def clean_customer_phone(self):
        return format_br_phone(self.cleaned_data['customer_phone'])

    def clean(self):
        cleaned_data = super().clean()
        delivery_method = cleaned_data.get('delivery_method')
        delivery_address = (cleaned_data.get('delivery_address') or '').strip()

        if delivery_method in ('LOCAL_DELIVERY', 'SHIPPING') and not delivery_address:
            self.add_error('delivery_address', 'Informe o endereço completo para entrega ou envio.')

        return cleaned_data