# Vitrine Moda — Catálogo Digital Transacional White-Label

> **Demonstração ao vivo:** [https://vitrine-moda-production.up.railway.app/](https://vitrine-moda-production.up.railway.app/) _(ambiente de demonstração — não informe dados pessoais reais)_

Plataforma web fullstack desenvolvida para lojas de vestuário estruturarem suas vendas digitais sem a complexidade operacional de um gateway bancário tradicional. O cliente navega pela vitrine responsiva, filtra pelo seu tamanho real em estoque, seleciona cor e numeração e gera um **pré-pedido com reserva atômica de estoque** diretamente conectado ao WhatsApp da loja.

---

## Principais Funcionalidades

- **Identidade White-Label (`core`):** Configuração centralizada (Singleton) de nome da loja, logotipo, cor primária HEX, WhatsApp, Instagram, horários e regras de entrega/retirada pelo painel administrativo.
- **Matriz Real de Grade & SKUs (`catalog`):** Modelagem relacional `Product` → `ProductVariant` controlando saldo individual por combinação de **Cor + Tamanho** (`PP` a `XG`, numeração `36` a `46` e `Tamanho Único`), com geração automática de SKU e prevenção de duplicidade.
- **Filtro "Meu Tamanho" & UX Editorial:** Filtro dinâmico que oculta peças esgotadas na numeração escolhida e página de produto interativa (Alpine.js) atualizando tamanhos disponíveis e fotos conforme a cor selecionada.
- **Otimização Automática de Mídia:** Interceptação de upload via `Pillow` corrigindo orientação EXIF de câmeras móveis, preservando transparência (`RGBA`) e convertendo automaticamente para `.webp` redimensionado.
- **Sacola Persistente & Checkout Transacional (`orders`):** Carrinho em sessão (gravado sob demanda apenas quando o cliente adiciona itens) com validação de saldo máximo e aviso caso o estoque mude antes da confirmação; criação de pedido (`Order` + `OrderItem` com snapshot de preços) protegida por `transaction.atomic()` e atualização atômica `F('stock_qty') - qty`; isolamento do recibo por sessão e geração de mensagem estruturada para WhatsApp (`wa.me`).
- **Dashboard Administrativo Customizado (`/painel/`):** Interface própria mobile-first para o lojista acompanhar KPIs, confirmar vendas ou cancelar pedidos (com **estorno atômico do estoque**), gerenciar produtos com formsets inline de variantes/fotos e ajustar configurações da loja.

---

## Capturas de Tela

|           Vitrine & Filtro por Tamanho           |        Página do Produto (Grade Dinâmica)        |
| :----------------------------------------------: | :----------------------------------------------: |
| ![Vitrine](docs/screenshots/vitrine-desktop.png) | ![Produto](docs/screenshots/produto-detalhe.png) |

|          Confirmação & Integração WhatsApp          |      Painel Administrativo (`/painel/`)      |
| :-------------------------------------------------: | :------------------------------------------: |
| ![Checkout](docs/screenshots/checkout-whatsapp.png) | ![Painel](docs/screenshots/painel-admin.png) |

---

## Decisões Técnicas

1. **Baixa Atômica via `F()` Expressions:** Em vez de ler o saldo em Python e subtrair (`variant.stock_qty -= qty`), o checkout executa `ProductVariant.objects.filter(pk=variant.pk, stock_qty__gte=qty).update(stock_qty=F('stock_qty') - qty)` dentro de `transaction.atomic()`, evitando condições de corrida mesmo em bancos sem `SELECT FOR UPDATE` (como SQLite).
2. **Eliminação de N+1 Queries e Sessões Ociosas:** A listagem da vitrine combina `select_related('category')` e `prefetch_related('images', 'variants')`, enquanto as `@property` de `Product` (`cover_image`, `available_colors`, `available_sizes`, `total_stock`) operam sobre o cache em memória já pré-carregado. Além disso, `Cart` não grava na sessão até a primeira adição de item, evitando writes desnecessários no banco durante a navegação anônima (validado com `assertNumQueries`).
3. **Isolamento de Pedidos sem Conta Obrigatória:** Para manter o checkout sem fricção de cadastro, cada pedido recebe um token hexadecimal (`secrets.token_hex(4)`) e sua página de confirmação fica vinculada aos códigos armazenados na sessão criadora (`my_orders`), bloqueando enumeração sequencial.

---

## Stack Tecnológica

- **Backend:** Python 3.13, Django 6.x, `django-environ`, `Pillow`, `WhiteNoise`, `Gunicorn`
- **Banco de Dados:** PostgreSQL em produção (`psycopg[binary]`) / SQLite em desenvolvimento e CI
- **Frontend:** Django Templates, Tailwind CSS, Alpine.js 3.x
- **Deploy & Infraestrutura:** Railway (Gunicorn + PostgreSQL + Volume persistente para mídia) + GitHub Actions CI

---

## Como Executar Localmente

```bash
# 1. Clone o repositório e acesse a pasta
git clone https://github.com/DiegoSouzaTech/vitrine-moda.git
cd vitrine-moda

# 2. Crie e ative o ambiente virtual
python -m venv venv
# Windows:
venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

# 3. Instale as dependências
pip install -r requirements.txt

# 4. Configure as variáveis de ambiente
# Windows:
copy .env.example .env
# Linux/macOS:
cp .env.example .env

# 5. Aplique as migrações e popule o catálogo inicial
python manage.py migrate
python manage.py seed_catalog

# 6. Crie um usuário administrador para acessar /painel/
python manage.py createsuperuser

# 7. Inicie o servidor
python manage.py runserver
```

---

## Limitações Conhecidas

- Pedidos pendentes reservam estoque e ainda não expiram automaticamente.
- Editar um produto durante uma venda pode regravar o estoque antigo.
- Telefone, WhatsApp e cor principal não são validados no servidor.
- O Tailwind é carregado via CDN, indicado apenas para desenvolvimento.
- As imagens são servidas pelo próprio Django, aceitável apenas na demonstração.
