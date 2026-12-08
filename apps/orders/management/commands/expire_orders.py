from django.core.management.base import BaseCommand

from apps.orders.services import expire_pending_orders


class Command(BaseCommand):
    help = 'Expira pedidos pendentes vencidos e devolve o estoque.'

    def handle(self, *args, **options):
        total = expire_pending_orders()
        self.stdout.write(f'{total} pedido(s) expirado(s).')
