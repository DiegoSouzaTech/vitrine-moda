from django.urls import path
from . import views

app_name = 'orders'

urlpatterns = [
    path('sacola/adicionar/', views.cart_add, name='cart_add'),
    path('sacola/atualizar/<int:variant_id>/', views.cart_update, name='cart_update'),
    path('finalizar-pedido/', views.checkout, name='checkout'),
    path('pedido/<str:code>/confirmado/', views.order_success, name='order_success'),
]