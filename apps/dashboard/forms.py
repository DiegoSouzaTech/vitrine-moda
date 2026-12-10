from django import forms
from django.core.exceptions import ValidationError
from django.forms import inlineformset_factory
from apps.catalog.models import Category, Product, ProductImage, ProductVariant
from apps.core.models import StoreSettings

INPUT_CLASS = 'w-full h-11 px-3.5 rounded-lg bg-white border border-hairline focus:border-ink text-sm outline-none transition'
TEXTAREA_CLASS = 'w-full p-3.5 rounded-lg bg-white border border-hairline focus:border-ink text-sm outline-none transition'
SMALL_INPUT_CLASS = 'w-full h-10 px-3 rounded-lg bg-white border border-hairline focus:border-ink text-xs outline-none transition'


class StockConflict(Exception):
    pass


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = [
            'category',
            'name',
            'description',
            'price',
            'promotional_price',
            'is_active',
            'is_featured',
        ]
        widgets = {
            'category': forms.Select(attrs={'class': INPUT_CLASS}),
            'name': forms.TextInput(attrs={'placeholder': 'Ex: Camiseta Heavyweight Boxy', 'class': INPUT_CLASS}),
            'description': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Tecido, modelagem, detalhes...', 'class': TEXTAREA_CLASS}),
            'price': forms.NumberInput(attrs={'step': '0.01', 'placeholder': '119.90', 'class': INPUT_CLASS}),
            'promotional_price': forms.NumberInput(attrs={'step': '0.01', 'placeholder': 'Opcional', 'class': INPUT_CLASS}),
            'is_active': forms.CheckboxInput(attrs={'class': 'w-4 h-4 rounded border-hairline text-ink focus:ring-ink'}),
            'is_featured': forms.CheckboxInput(attrs={'class': 'w-4 h-4 rounded border-hairline text-ink focus:ring-ink'}),
        }


class ProductVariantForm(forms.ModelForm):
    stock_seen = forms.IntegerField(required=False, widget=forms.HiddenInput)

    class Meta:
        model = ProductVariant
        fields = ['color_name', 'color_hex', 'size', 'stock_qty']
        widgets = {
            'color_name': forms.TextInput(attrs={'placeholder': 'Ex: Preto', 'class': SMALL_INPUT_CLASS}),
            'color_hex': forms.TextInput(attrs={'type': 'color', 'class': 'w-12 h-10 p-1 rounded-lg border border-hairline bg-white cursor-pointer'}),
            'size': forms.Select(attrs={'class': SMALL_INPUT_CLASS}),
            'stock_qty': forms.NumberInput(attrs={'min': '0', 'class': SMALL_INPUT_CLASS}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.initial['stock_seen'] = self.instance.stock_qty

    def clean_color_name(self):
        return self.cleaned_data['color_name'].strip().title()

    def clean(self):
        cleaned = super().clean()
        if self.instance.pk and cleaned.get('stock_qty') is not None:
            seen = cleaned.get('stock_seen')
            if seen is None:
                raise ValidationError('Recarregue a página antes de salvar.')
            if cleaned['stock_qty'] != seen and self.instance.stock_qty != seen:
                raise ValidationError(
                    'O estoque desta variação mudou enquanto você editava. Recarregue a página.'
                )
        return cleaned

    def save(self, commit=True):
        if not self.instance.pk:
            return super().save(commit=commit)
        obj = super().save(commit=False)
        wanted = obj.stock_qty
        seen = self.cleaned_data.get('stock_seen')
        obj.save(update_fields=['color_name', 'color_hex', 'size'])
        if wanted != seen:
            changed = ProductVariant.objects.filter(pk=obj.pk, stock_qty=seen).update(stock_qty=wanted)
            if not changed:
                raise StockConflict()
        obj.refresh_from_db(fields=['stock_qty'])
        return obj


class ProductImageForm(forms.ModelForm):
    order = forms.IntegerField(
        required=False,
        initial=0,
        min_value=0,
        widget=forms.NumberInput(attrs={'min': '0', 'class': 'w-20 h-9 px-2.5 rounded-lg bg-white border border-hairline text-xs outline-none'}),
    )

    class Meta:
        model = ProductImage
        fields = ['image', 'color_tag', 'is_cover', 'order']
        widgets = {
            'image': forms.ClearableFileInput(attrs={'class': 'text-xs text-muted file:mr-3 file:py-2 file:px-3 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-subtle file:text-ink hover:file:bg-neutral-200'}),
            'color_tag': forms.TextInput(attrs={'placeholder': 'Cor (opcional)', 'class': SMALL_INPUT_CLASS}),
            'is_cover': forms.CheckboxInput(attrs={'class': 'w-4 h-4 rounded border-hairline text-ink'}),
        }

    def clean_order(self):
        return self.cleaned_data.get('order') or 0


ProductVariantFormSet = inlineformset_factory(
    Product,
    ProductVariant,
    form=ProductVariantForm,
    extra=3,
    can_delete=True,
)

ProductImageFormSet = inlineformset_factory(
    Product,
    ProductImage,
    form=ProductImageForm,
    extra=2,
    can_delete=True,
)


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ['name', 'display_order', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'Nome da categoria', 'class': INPUT_CLASS}),
            'display_order': forms.NumberInput(attrs={'min': '0', 'class': INPUT_CLASS}),
            'is_active': forms.CheckboxInput(attrs={'class': 'w-4 h-4 rounded border-hairline text-ink'}),
        }


class StoreSettingsForm(forms.ModelForm):
    class Meta:
        model = StoreSettings
        fields = [
            'store_name',
            'tagline',
            'logo',
            'whatsapp_number',
            'instagram_handle',
            'primary_color',
            'business_hours',
            'pickup_address',
            'delivery_info',
        ]
        widgets = {
            'store_name': forms.TextInput(attrs={'class': INPUT_CLASS}),
            'tagline': forms.TextInput(attrs={'class': INPUT_CLASS}),
            'logo': forms.ClearableFileInput(attrs={'class': 'text-xs text-muted file:mr-3 file:py-2 file:px-3 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-subtle file:text-ink'}),
            'whatsapp_number': forms.TextInput(attrs={'placeholder': '5581999999999', 'class': INPUT_CLASS}),
            'instagram_handle': forms.TextInput(attrs={'placeholder': 'sualoja', 'class': INPUT_CLASS}),
            'primary_color': forms.TextInput(attrs={'type': 'color', 'class': 'w-16 h-11 p-1 rounded-lg border border-hairline bg-white cursor-pointer'}),
            'business_hours': forms.TextInput(attrs={'class': INPUT_CLASS}),
            'pickup_address': forms.TextInput(attrs={'class': INPUT_CLASS}),
            'delivery_info': forms.TextInput(attrs={'class': INPUT_CLASS}),
        }