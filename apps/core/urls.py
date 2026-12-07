from django.urls import path
from apps.catalog.views import catalog_home

app_name = 'core'

urlpatterns = [
    path('', catalog_home, name='home'),
]