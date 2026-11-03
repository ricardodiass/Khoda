# Arquitetura do Sistema
## Projeto Loja Inteligente

## 1. Objetivo

Este documento descreve a arquitetura técnica do Projeto Loja
Inteligente, incluindo tecnologias, componentes, responsabilidades,
comunicação e decisões arquiteturais.

## 2. Estilo arquitetural

O sistema utilizará uma arquitetura de monólito modular.

O backend será desenvolvido em uma única aplicação FastAPI,
organizada em módulos independentes por responsabilidade.

Essa abordagem permitirá desenvolver e manter os módulos
separadamente, sem a complexidade inicial de microsserviços.

## 3. Tecnologias

### 3.1 Backend

- Python 3.12.
- FastAPI.
- Pydantic.
- SQLAlchemy.
- Alembic.

Responsabilidades:

- Implementar regras de negócio.
- Disponibilizar endpoints HTTP.
- Validar informações recebidas.
- Gerenciar autenticação e autorização.
- Coordenar operações entre módulos.
- Integrar serviços externos.

### 3.2 Frontend

- HTML5.
- CSS3.
- JavaScript.
- Jinja2.

Responsabilidades:

- Apresentar a loja virtual.
- Disponibilizar o painel administrativo.
- Permitir interação com os usuários.
- Consumir os endpoints do backend.
- Apresentar informações e mensagens de validação.

Inicialmente, o frontend utilizará tecnologias nativas,
sem dependência de frameworks JavaScript.

### 3.3 Banco de dados

Tecnologia: PostgreSQL.

Responsabilidades:

- Armazenar produtos e suas variações.
- Registrar movimentações de estoque.
- Armazenar informações de clientes.
- Registrar pedidos e pagamentos.
- Armazenar informações financeiras.
- Registrar tarefas e atividades do assistente.

### 3.4 ORM e migrações

SQLAlchemy será utilizado para comunicação entre Python
e PostgreSQL.

Alembic será utilizado para controlar alterações
na estrutura do banco de dados.

### 3.5 Testes

Tecnologia principal: Pytest.

Os testes deverão validar:

- Regras de negócio.
- Endpoints da API.
- Operações no banco de dados.
- Autenticação e autorização.
- Integrações.
- Comportamento dos módulos.

## 4. Organização do backend

O backend será organizado em módulos de negócio.

Cada módulo poderá possuir:

- Rotas ou endpoints.
- Modelos de dados.
- Esquemas de validação.
- Serviços e regras de negócio.
- Repositórios de acesso a dados, quando necessários.
- Testes específicos.

Os módulos deverão evitar dependências desnecessárias
entre si.

## 5. Camadas da aplicação

### 5.1 Camada de apresentação

Responsável pelas páginas HTML, CSS e JavaScript.

### 5.2 Camada de API

Responsável por receber requisições HTTP, validar entradas
e encaminhar operações aos serviços apropriados.

### 5.3 Camada de serviços

Responsável pelas regras de negócio e pela coordenação
das operações do sistema.

### 5.4 Camada de persistência

Responsável pelo acesso ao PostgreSQL utilizando SQLAlchemy.

## 6. Módulos principais

O backend possuirá os seguintes módulos:

- Authentication: autenticação e controle de acesso.
- Store: configurações e identidade da loja.
- Products: cadastro e gerenciamento de produtos.
- Categories: categorias e subcategorias.
- Inventory: controle e movimentações de estoque.
- Customers: cadastro e gerenciamento de clientes.
- Orders: pedidos e seus respectivos estados.
- Payments: integração e confirmação de pagamentos.
- Shipping: cálculo e acompanhamento de entregas.
- Finance: receitas, despesas e indicadores.
- Marketing: cupons e promoções.
- Suppliers: fornecedores e compras.
- Assistant: inteligência artificial e automações.
- Reports: relatórios e indicadores administrativos.

## 7. Comunicação entre componentes

A comunicação seguirá o fluxo:

1. O usuário interage com a interface.
2. A interface envia uma requisição HTTP.
3. A API recebe e valida os dados.
4. O serviço responsável executa as regras de negócio.
5. A camada de persistência acessa o banco quando necessário.
6. O resultado retorna pela API.
7. A interface apresenta o resultado.

As integrações externas serão realizadas pelo backend,
utilizando interfaces específicas para cada serviço.

## 8. Banco de dados

O PostgreSQL será o banco de dados principal.

As entidades deverão possuir relacionamentos definidos
e restrições para preservar a integridade dos dados.

Operações que envolvam pedidos, pagamentos e estoque
deverão utilizar transações quando necessário.

Os preços e demais informações comerciais de uma venda
deverão ser preservados no registro do pedido.

## 9. Integrações externas

O sistema poderá integrar:

- Provedores de pagamento.
- Serviços de frete.
- Serviços de e-mail.
- WhatsApp Business.
- Serviços de inteligência artificial.
- Ferramentas de análise de tráfego.

Cada integração deverá possuir uma implementação
independente das regras centrais do negócio.

Eventos recebidos de serviços externos deverão ser
validados e processados de maneira segura.

## 10. Arquitetura do assistente inteligente

O assistente será integrado ao módulo Assistant.

Sua arquitetura deverá contemplar:

- Recebimento de perguntas.
- Acesso controlado às informações da loja.
- Análise de dados autorizados.
- Geração de recomendações.
- Preparação de ações.
- Solicitação de aprovação quando necessária.
- Execução controlada de ações autorizadas.
- Registro das interações e operações.

O modelo de inteligência artificial não terá acesso
direto e irrestrito ao banco de dados.

As operações serão executadas por serviços internos
com validação de permissões e regras de negócio.

## 11. Infraestrutura

O ambiente de desenvolvimento utilizará Docker Compose.

Serviços previstos:

- Aplicação FastAPI.
- Banco de dados PostgreSQL.

O backend utilizará internamente a porta 8000.

O acesso pelo computador host utilizará inicialmente
a porta 8001.

O PostgreSQL utilizará internamente a porta 5432
e será disponibilizado no host pela porta 5433,
vinculada ao endereço local.

Essas portas foram escolhidas para evitar conflitos
com outros containers já utilizados no ambiente
de desenvolvimento.

O ambiente deverá possuir volumes persistentes
para os dados do banco.

## 12. Armazenamento de arquivos

As imagens dos produtos serão armazenadas separadamente
do banco de dados.

No ambiente de desenvolvimento poderá ser utilizado
armazenamento local.

Na produção poderá ser adotado um serviço de armazenamento
de objetos compatível com a infraestrutura escolhida.

## 13. Segurança

A arquitetura deverá considerar:

- Autenticação segura.
- Controle de permissões.
- Hash seguro de senhas.
- Proteção contra requisições maliciosas.
- Validação de entradas.
- HTTPS em produção.
- Proteção de credenciais e chaves de API.
- Registro de operações sensíveis.
- Backups e recuperação de dados.

A autenticação baseada em sessões protegidas por cookies
será considerada para a interface administrativa,
com mecanismos de proteção contra CSRF.

## 14. Qualidade e manutenção

O projeto utilizará:

- Git para controle de versões.
- GitHub para hospedagem do código.
- Pytest para testes automatizados.
- Documentação em Markdown.
- Docker para reprodução do ambiente.
- Padronização e revisão do código.

## 15. Estratégia de evolução

A implementação ocorrerá gradualmente.

Primeiro serão desenvolvidos os componentes centrais
e os módulos necessários para a operação básica da loja.

Depois serão incorporados pagamentos, frete, financeiro,
marketing, relatórios e recursos inteligentes.

A arquitetura deverá permitir essa evolução sem exigir
a substituição desnecessária dos componentes existentes.

## 16. Controle do documento

Documento: 04-arquitetura.md

Projeto: Loja Inteligente.

Versão: 1.0.

Situação: Especificação inicial.
