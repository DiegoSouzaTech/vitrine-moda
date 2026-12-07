from .models import StoreSettings


def store_settings(request):
    store, _ = StoreSettings.objects.get_or_create(pk=1)
    return {'store': store}