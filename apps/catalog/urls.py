from django.urls import path
from . import views

app_name = 'catalog'

urlpatterns = [
    path('peca/<slug:slug>/', views.product_detail, name='product_detail'),
]