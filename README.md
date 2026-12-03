# Khoda

Plataforma de gestão e comércio eletrônico em desenvolvimento, voltada inicialmente para lojas de roupas, tênis, calçados e acessórios.

O Khoda combina ferramentas administrativas, gerenciamento operacional e um assistente inteligente para apoiar o planejamento e a tomada de decisões do negócio.

## Demonstração visual

### Tela de autenticação

Acesso administrativo protegido por autenticação.

![Tela de login do Khoda](docs/khoda-login.webp)

### Painel administrativo

Visão geral dos módulos de gestão disponíveis na plataforma.

![Painel administrativo do Khoda](docs/khoda-dashboard.webp)

## Objetivos

- Criar e administrar uma loja virtual própria.
- Gerenciar produtos, variantes, categorias e fornecedores.
- Controlar clientes, pedidos e estoque.
- Acompanhar movimentações e reservas de estoque.
- Consultar relatórios e indicadores comerciais.
- Automatizar tarefas administrativas com inteligência artificial.

## Tecnologias

- Python 3.12+
- FastAPI
- PostgreSQL 16
- SQLAlchemy 2
- Alembic
- Pydantic
- HTML5, CSS3 e JavaScript
- Jinja2
- Docker Compose
- Pytest
- Ruff

## Arquitetura

O projeto utiliza uma arquitetura de monólito modular, organizada por domínios funcionais.

### Estrutura principal

- `app/core/`: configurações e recursos centrais.
- `app/modules/`: módulos funcionais da aplicação.
- `app/static/`: arquivos CSS, JavaScript e imagens.
- `app/templates/`: páginas e componentes HTML.
- `app/web/`: rotas e funcionalidades da interface web.
- `docs/`: documentação técnica.
- `migrations/`: histórico de alterações do banco de dados.
- `scripts/`: scripts auxiliares.
- `tests/`: testes automatizados.

### Módulos

- `assistant`: assistente inteligente.
- `authentication`: autenticação e controle de acesso.
- `categories`: categorias e subcategorias.
- `customers`: gerenciamento de clientes.
- `finance`: gerenciamento financeiro.
- `inventory`: controle de estoque.
- `marketing`: ferramentas de marketing.
- `orders`: gerenciamento de pedidos.
- `payments`: processamento de pagamentos.
- `products`: catálogo de produtos.
- `reports`: relatórios e indicadores.
- `shipping`: logística e entregas.
- `store`: funcionalidades da loja virtual.
- `suppliers`: gerenciamento de fornecedores.

## Funcionalidades implementadas

### Autenticação
- Login e encerramento de sessão.
- Controle de acesso administrativo.
- Proteção contra CSRF.
- Armazenamento seguro de senhas.

### Produtos e categorias
- Cadastro, consulta e atualização de produtos.
- Produtos com múltiplas variantes e numerações.
- Controle de SKU, tamanho, cor e preços.
- Ativação e desativação de produtos.
- Cadastro de categorias e subcategorias.

### Clientes e fornecedores
- Cadastro e gerenciamento de clientes.
- Cadastro e gerenciamento de fornecedores.
- Associação de fornecedores às variantes.
- Controle de custos, prazos e ofertas.

### Estoque
- Controle de quantidades físicas, reservadas e disponíveis.
- Definição de estoque mínimo.
- Registro de entradas, saídas, ajustes e devoluções.
- Histórico de movimentações.
- Identificação de produtos com estoque baixo.

### Pedidos
- Criação e consulta de pedidos.
- Cálculo de subtotais, descontos, frete e total.
- Reserva automática de estoque próprio.
- Histórico de alterações de status.
- Cancelamento com liberação das reservas.
- Baixa de estoque no envio.
- Suporte a pedidos com envio direto por fornecedores.

Status disponíveis: `PENDING`, `CONFIRMED`, `PROCESSING`, `SHIPPED`, `DELIVERED` e `CANCELLED`.

### Relatórios
- Resumo de pedidos.
- Valor dos pedidos e ticket médio.
- Produtos mais vendidos.
- Posição atual do estoque.
- Filtros por período.
- Exportação de dados em CSV.

Os valores dos pedidos não representam necessariamente receita recebida ou lucro líquido.

### Assistente Khoda
- Estrutura de integração com provedores de inteligência artificial.
- Suporte ao Ollama.
- Configuração de modelo e parâmetros de geração.
- Recursos de assistência à gestão.

## Funcionalidades planejadas

- Gestão financeira completa.
- Integração com provedores de pagamento.
- Marketing e gerenciamento de campanhas.
- Integrações logísticas e acompanhamento de entregas.
- Vitrine pública e jornada de compra.
- Ampliação das automações do assistente inteligente.
- Recomendações para apoiar decisões comerciais.

Os módulos planejados podem já possuir diretórios na estrutura do projeto, mas suas funcionalidades ainda não estão concluídas.

## Requisitos do ambiente

- Ubuntu 24.04 LTS ou Linux compatível.
- Python 3.12 ou superior.
- Docker e Docker Compose.
- Git.
- PostgreSQL 16, executado pelo Docker Compose.

## Instalação e configuração

### 1. Clonar o repositório

Execute `git clone https://github.com/ricardodiass/Khoda.git` e depois `cd Khoda`.

### 2. Criar o ambiente virtual

Execute `python3 -m venv .venv` e depois `source .venv/bin/activate`.

### 3. Instalar as dependências

Execute `python -m pip install --upgrade pip` e depois `pip install -e ".[dev]"`.

### 4. Configurar as variáveis de ambiente

Crie o arquivo `.env` na raiz do projeto com as seguintes variáveis:

- `POSTGRES_DB=khoda`
- `POSTGRES_USER=khoda`
- `POSTGRES_PASSWORD=SUA_SENHA`
- `DATABASE_URL=postgresql+psycopg://khoda:SUA_SENHA@127.0.0.1:5433/khoda`
- `ENVIRONMENT=development`
- `DEBUG=false`
- `AI_PROVIDER=disabled`

Substitua `SUA_SENHA` por uma senha de sua escolha e utilize a mesma senha nas duas configurações do PostgreSQL.

O arquivo `.env` contém informações sensíveis e não deve ser compartilhado nem enviado ao GitHub.

### 5. Iniciar o banco de dados

Execute `docker compose up -d db` para iniciar o PostgreSQL.

Para verificar o container, execute `docker compose ps`.

O banco de dados fica disponível em `127.0.0.1:5433`. Os dados são persistidos no volume Docker `loja_postgres_data`.

### 6. Aplicar as migrations

Execute `alembic upgrade head` para preparar a estrutura do banco de dados.

Para verificar a revisão atual, execute `alembic current`.

### 7. Criar o administrador inicial

Execute `python -m scripts.create_admin`.

O cadastro inicial é permitido somente quando ainda não existe usuário registrado.

### 8. Iniciar a aplicação

Execute `uvicorn app.main:app --reload`.

## Páginas e endpoints

### Painel administrativo

| Rota | Funcionalidade |
|---|---|
| `/` | Login |
| `/dashboard` | Visão geral |
| `/dashboard/products` | Produtos |
| `/dashboard/categories` | Categorias |
| `/dashboard/inventory` | Estoque |
| `/dashboard/suppliers` | Fornecedores |
| `/dashboard/orders` | Pedidos |
| `/dashboard/reports` | Relatórios |
| `/dashboard/assistant` | Assistente Khoda |

### Endpoints de suporte

| Endpoint | Funcionalidade |
|---|---|
| `/docs` | Documentação interativa da API |
| `/redoc` | Documentação alternativa da API |
| `/health` | Verificação de saúde da aplicação |
| `/health/database` | Verificação de conexão com o banco de dados |

As páginas administrativas exigem autenticação e as permissões apropriadas.

## Testes e qualidade do código

### Executar todos os testes

Use o comando: `pytest -q`.

### Executar testes de um módulo específico

Use o comando: `pytest tests/test_orders.py -q`.

### Verificar o código com Ruff

Use o comando: `ruff check app tests scripts migrations`.

### Verificar a formatação

Use o comando: `ruff format --check app tests scripts migrations`.

### Validar os arquivos JavaScript

Execute os seguintes comandos:

- `node --check app/static/js/products.js`
- `node --check app/static/js/inventory.js`
- `node --check app/static/js/orders.js`
- `node --check app/static/js/reports.js`

## Migrations do banco de dados

O projeto utiliza Alembic para controlar a evolução da estrutura do banco de dados.

- Criar uma migration: `alembic revision --autogenerate -m "describe the change"`.
- Aplicar migrations: `alembic upgrade head`.
- Consultar a revisão atual: `alembic current`.
- Reverter uma revisão: `alembic downgrade -1`.

As migrations geradas devem ser revisadas antes de serem aplicadas, especialmente em ambientes de produção.

## Documentação técnica

A documentação complementar está organizada no diretório `docs/`:

- `01-visao-geral.md`: visão geral do projeto.
- `02-requisitos-funcionais.md`: requisitos funcionais.
- `03-requisitos-nao-funcionais.md`: requisitos não funcionais.
- `04-arquitetura.md`: arquitetura da aplicação.
- `05-modelagem-banco.md`: modelagem do banco de dados.
- `06-plano-desenvolvimento.md`: planejamento do desenvolvimento.

## Repositório

GitHub: https://github.com/ricardodiass/Khoda

## Status do projeto

O Khoda está em desenvolvimento ativo. A estrutura principal, autenticação, produtos, categorias, clientes, fornecedores, estoque, pedidos, relatórios e estrutura do assistente já possuem implementação.

As próximas etapas envolvem aprimorar a interface administrativa, desenvolver a vitrine pública, implementar pagamentos, ampliar o módulo financeiro e evoluir as automações do assistente.
