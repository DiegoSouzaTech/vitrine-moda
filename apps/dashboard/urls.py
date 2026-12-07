from django.urls import path
from . import views

app_name = 'dashboard'

urlpatterns = [
    path('entrar/', views.dashboard_login, name='login'),
    path('sair/', views.dashboard_logout, name='logout'),
    path('', views.dashboard_index, name='index'),
    path('pedidos/', views.order_list, name='order_list'),
    path('pedidos/<int:order_id>/status/', views.order_change_status, name='order_change_status'),
    path('produtos/', views.product_list, name='product_list'),
    path('produtos/novo/', views.product_create, name='product_create'),
    path('produtos/<int:product_id>/editar/', views.product_edit, name='product_edit'),
    path('produtos/<int:product_id>/excluir/', views.product_delete, name='product_delete'),
    path('categorias/', views.category_list, name='category_list'),
    path('categorias/<int:category_id>/excluir/', views.category_delete, name='category_delete'),
    path('configuracoes/', views.store_settings_edit, name='store_settings'),
]