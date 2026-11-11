# Modelagem do Banco de Dados
## Projeto Khoda

## 1. Objetivo

Este documento descreve a estrutura conceitual inicial do banco
de dados do Projeto Khoda.

O banco utilizará PostgreSQL e será responsável por armazenar
as informações comerciais, administrativas e operacionais da loja.

## 2. Princípios de modelagem

- Utilizar chaves primárias para identificar registros.
- Utilizar chaves estrangeiras para estabelecer relacionamentos.
- Aplicar restrições de integridade.
- Evitar duplicação desnecessária de informações.
- Preservar o histórico das operações comerciais.
- Utilizar transações nas operações críticas.
- Armazenar valores monetários com precisão decimal.
- Registrar datas e horários de forma consistente.
- Evitar exclusões físicas de registros históricos importantes.

## 3. Administração

### 3.1 Users

Armazena os usuários autorizados a acessar o painel administrativo.

Campos principais:

- id: chave primária.
- name: nome do usuário.
- email: endereço de e-mail único.
- password_hash: hash da senha.
- is_active: situação do usuário.
- created_at: data de criação.
- updated_at: data de atualização.

### 3.2 StoreSettings

Armazena as configurações comerciais da loja.

Campos principais:

- id: chave primária.
- store_name: nome da loja.
- description: descrição comercial.
- logo_path: localização da identidade visual.
- contact_email: e-mail de contato.
- contact_phone: telefone.
- currency: moeda utilizada.
- created_at: data de criação.
- updated_at: data de atualização.

O sistema será configurado inicialmente para uma única loja.

## 4. Catálogo de produtos

### 4.1 Categories

Armazena categorias e subcategorias.

Campos principais:

- id: chave primária.
- name: nome da categoria.
- description: descrição.
- parent_id: referência opcional à categoria superior.
- is_active: situação da categoria.
- created_at: data de criação.

### 4.2 Products

Armazena os produtos comercializados.

Campos principais:

- id: chave primária.
- category_id: referência à categoria.
- brand_id: referência opcional à marca normalizada.
- name: nome do produto.
- description: descrição.
- brand: texto de marca legado, mantido durante a migração dos registros existentes.
- base_price: preço de referência.
- is_active: situação do produto.
- created_at: data de criação.
- updated_at: data de atualização.

O preço de referência poderá ser sobrescrito pelo preço
específico de uma variação quando necessário.

### 4.3 Brands

Armazena as marcas do catálogo administrativo com identidade persistente.

Campos principais:

- id: chave primária permanente.
- name: nome da marca.
- slug: identificador textual único, atualizado quando o nome muda.
- is_active: situação da marca.
- created_at: data de criação.
- updated_at: data de atualização.

Desativar uma marca não remove seus vínculos com produtos. Os valores
textuais legados em `Products.brand` não são convertidos automaticamente;
um administrador poderá associar cada produto a uma marca após validação.

### 4.4 ProductVariants

Armazena as variações de cada produto.

Campos principais:

- id: chave primária.
- product_id: referência ao produto.
- sku: código único da variação.
- size: tamanho.
- color: cor.
- model: modelo ou característica adicional.
- price: preço de venda da variação.
- cost_price: custo de aquisição.
- barcode: código de barras.
- is_active: situação da variação.
- created_at: data de criação.
- updated_at: data de atualização.

Cada variação deverá possuir identificação própria.

O SKU deverá ser único no sistema.

### 4.5 ProductImages

Armazena as imagens dos produtos.

Campos principais:

- id: chave primária.
- product_id: referência ao produto.
- image_path: localização da imagem.
- alt_text: descrição alternativa.
- display_order: ordem de apresentação.
- is_primary: indica a imagem principal.
- created_at: data de criação.

Os arquivos de imagem serão armazenados fora do banco,
mantendo-se apenas suas referências.

## 5. Estoque

### 5.1 Inventory

Armazena o saldo de estoque de cada variação.

Campos principais:

- id: chave primária.
- variant_id: referência única à variação.
- quantity_on_hand: quantidade física registrada.
- quantity_reserved: quantidade reservada.
- updated_at: data de atualização.

A quantidade disponível será calculada por:

quantity_available = quantity_on_hand - quantity_reserved

As quantidades não poderão ser negativas.

### 5.2 InventoryMovements

Registra todas as movimentações de estoque.

Campos principais:

- id: chave primária.
- variant_id: referência à variação.
- movement_type: tipo da movimentação.
- quantity: quantidade movimentada.
- reason: justificativa.
- reference_type: origem da operação.
- reference_id: identificação da origem.
- created_at: data da movimentação.

Exemplos de movimentação:

- Entrada por compra.
- Saída por venda.
- Ajuste de inventário.
- Entrada por devolução.

### 5.3 InventoryReservations

Controla reservas temporárias de estoque.

Campos principais:

- id: chave primária.
- order_id: referência ao pedido.
- variant_id: referência à variação.
- quantity: quantidade reservada.
- status: situação da reserva.
- expires_at: prazo de expiração.
- created_at: data de criação.

As reservas poderão ser confirmadas, liberadas ou expiradas.

## 6. Clientes

### 6.1 Customers

Armazena os dados cadastrais dos clientes.

Campos principais:

- id: chave primária.
- name: nome.
- email: endereço de e-mail.
- phone: telefone.
- document_number: documento, quando necessário.
- is_active: situação do cadastro.
- created_at: data de criação.
- updated_at: data de atualização.

O sistema deverá minimizar a coleta e a exposição
de dados pessoais.

### 6.2 CustomerAddresses

Armazena endereços associados aos clientes.

Campos principais:

- id: chave primária.
- customer_id: referência ao cliente.
- postal_code: CEP.
- street: logradouro.
- number: número.
- complement: complemento.
- neighborhood: bairro.
- city: cidade.
- state: estado.
- country: país.
- is_default: indica o endereço principal.
- created_at: data de criação.

## 7. Carrinho de compras

### 7.1 Carts

Armazena carrinhos de compras.

Campos principais:

- id: chave primária.
- customer_id: referência opcional ao cliente.
- session_token_hash: identificação protegida da sessão.
- status: situação do carrinho.
- expires_at: prazo de validade.
- created_at: data de criação.
- updated_at: data de atualização.

O carrinho poderá pertencer a um cliente identificado
ou a uma sessão de visitante.

### 7.2 CartItems

Armazena os produtos adicionados ao carrinho.

Campos principais:

- id: chave primária.
- cart_id: referência ao carrinho.
- variant_id: referência à variação.
- quantity: quantidade.
- created_at: data de criação.
- updated_at: data de atualização.

O preço definitivo será validado novamente durante
a finalização da compra.

## 8. Pedidos

### 8.1 Orders

Armazena os pedidos realizados.

Campos principais:

- id: chave primária.
- customer_id: referência opcional ao cliente.
- order_number: identificador público único.
- status: situação do pedido.
- payment_status: situação do pagamento.
- subtotal: valor dos produtos.
- discount_amount: valor dos descontos.
- shipping_amount: valor do frete.
- total_amount: valor total.
- currency: moeda da operação.
- created_at: data de criação.
- updated_at: data de atualização.

Os status do pedido e do pagamento serão controlados
separadamente.

### 8.2 OrderItems

Armazena os itens de cada pedido.

Campos principais:

- id: chave primária.
- order_id: referência ao pedido.
- variant_id: referência opcional à variação.
- product_name_snapshot: nome preservado na venda.
- sku_snapshot: SKU preservado na venda.
- size_snapshot: tamanho preservado na venda.
- color_snapshot: cor preservada na venda.
- unit_price: preço unitário na compra.
- unit_cost: custo unitário registrado, quando disponível.
- quantity: quantidade.
- subtotal: valor total do item.

Os dados históricos deverão permanecer disponíveis
mesmo quando houver alterações no catálogo.

### 8.3 OrderAddresses

Armazena cópias dos endereços utilizados no pedido.

Campos principais:

- id: chave primária.
- order_id: referência ao pedido.
- address_type: tipo do endereço.
- recipient_name: destinatário.
- postal_code: CEP.
- street: logradouro.
- number: número.
- complement: complemento.
- neighborhood: bairro.
- city: cidade.
- state: estado.
- country: país.

O endereço do pedido deverá preservar os dados
existentes no momento da compra.

## 9. Pagamentos e entregas

### 9.1 Payments

Registra pagamentos relacionados aos pedidos.

Campos principais:

- id: chave primária.
- order_id: referência ao pedido.
- provider: provedor utilizado.
- external_payment_id: identificador externo.
- idempotency_key: chave de idempotência.
- amount: valor do pagamento.
- currency: moeda.
- status: situação do pagamento.
- paid_at: data de confirmação.
- created_at: data de criação.
- updated_at: data de atualização.

Os dados completos de cartões não serão armazenados
no banco de dados da aplicação.

### 9.2 PaymentEvents

Registra eventos recebidos dos provedores de pagamento.

Campos principais:

- id: chave primária.
- provider: provedor de origem.
- external_event_id: identificador externo único.
- event_type: tipo do evento.
- payload_reference: referência ao conteúdo recebido.
- processed_at: data do processamento.
- created_at: data de recebimento.

A identificação única do evento permitirá evitar
o processamento duplicado de notificações.

### 9.3 Shipments

Armazena informações de envio.

Campos principais:

- id: chave primária.
- order_id: referência ao pedido.
- carrier: transportadora.
- tracking_code: código de rastreamento.
- shipping_status: situação da entrega.
- shipped_at: data do envio.
- delivered_at: data da entrega.
- created_at: data de criação.

## 10. Financeiro

### 10.1 FinancialEntries

Registra receitas e despesas da operação.

Campos principais:

- id: chave primária.
- entry_type: receita ou despesa.
- category: categoria financeira.
- description: descrição.
- amount: valor.
- due_date: vencimento.
- paid_at: data do pagamento ou recebimento.
- status: situação do lançamento.
- reference_type: origem do lançamento.
- reference_id: identificação da origem.
- created_at: data de criação.

Os lançamentos relacionados a vendas e pagamentos
deverão possuir referências para evitar duplicidade
na apuração dos resultados.

## 11. Fornecedores e compras

### 11.1 Suppliers

Armazena fornecedores.

Campos principais:

- id: chave primária.
- name: nome ou razão social.
- document_number: documento empresarial.
- email: e-mail.
- phone: telefone.
- is_active: situação do fornecedor.
- created_at: data de criação.

### 11.2 PurchaseOrders

Registra compras e pedidos de reposição.

Campos principais:

- id: chave primária.
- supplier_id: referência ao fornecedor.
- status: situação da compra.
- total_amount: valor total.
- expected_delivery_at: previsão de entrega.
- received_at: data de recebimento.
- created_at: data de criação.

### 11.3 PurchaseItems

Armazena os itens de cada compra.

Campos principais:

- id: chave primária.
- purchase_order_id: referência à compra.
- variant_id: referência à variação.
- quantity: quantidade adquirida.
- unit_cost: custo unitário.
- subtotal: valor total do item.

O recebimento de mercadorias deverá gerar
as movimentações correspondentes de estoque.

## 12. Marketing

### 12.1 Coupons

Armazena cupons de desconto.

Campos principais:

- id: chave primária.
- code: código do cupom único.
- discount_type: tipo de desconto.
- discount_value: valor do desconto.
- starts_at: início da validade.
- expires_at: fim da validade.
- usage_limit: limite de utilização.
- is_active: situação do cupom.

### 12.2 CouponUsages

Registra as utilizações de cupons.

Campos principais:

- id: chave primária.
- coupon_id: referência ao cupom.
- customer_id: referência opcional ao cliente.
- order_id: referência ao pedido.
- used_at: data de utilização.

## 13. Assistente inteligente

### 13.1 AssistantConversations

Armazena conversas do assistente.

Campos principais:

- id: chave primária.
- user_id: referência ao usuário administrativo.
- title: título da conversa.
- created_at: data de criação.
- updated_at: data de atualização.

### 13.2 AssistantMessages

Armazena mensagens das conversas.

Campos principais:

- id: chave primária.
- conversation_id: referência à conversa.
- role: origem da mensagem.
- content: conteúdo textual.
- created_at: data de criação.

### 13.3 AssistantActions

Registra ações preparadas ou executadas pelo assistente.

Campos principais:

- id: chave primária.
- conversation_id: referência à conversa.
- action_type: tipo da ação.
- description: descrição.
- status: situação.
- requested_at: data da solicitação.
- approved_at: data da aprovação.
- executed_at: data da execução.
- approved_by: usuário responsável pela aprovação.

As ações sensíveis deverão exigir autorização
antes de sua execução.

## 14. Operação e auditoria

### 14.1 Tasks

Armazena tarefas administrativas.

Campos principais:

- id: chave primária.
- user_id: referência ao responsável.
- title: título.
- description: descrição.
- priority: prioridade.
- status: situação.
- due_date: prazo.
- created_at: data de criação.

### 14.2 AuditLogs

Registra operações administrativas relevantes.

Campos principais:

- id: chave primária.
- user_id: referência opcional ao usuário.
- action: operação realizada.
- entity_type: tipo de entidade.
- entity_id: identificação do registro.
- details: detalhes permitidos da operação.
- created_at: data do registro.

Informações sensíveis não deverão ser gravadas
indevidamente nos registros de auditoria.

## 15. Relacionamentos principais

- Uma categoria poderá possuir várias subcategorias.
- Uma categoria poderá possuir vários produtos.
- Um produto poderá possuir várias variações.
- Um produto poderá possuir várias imagens.
- Cada variação terá um registro de estoque.
- Cada variação poderá possuir várias movimentações.
- Um cliente poderá possuir vários endereços.
- Um cliente poderá realizar vários pedidos.
- Um pedido poderá possuir vários itens.
- Um pedido poderá possuir vários pagamentos, conforme as
  operações e tentativas realizadas.
- Um pedido poderá possuir vários envios.
- Um fornecedor poderá possuir várias compras.
- Uma compra poderá possuir vários itens.
- Uma conversa poderá possuir várias mensagens e ações.
- Um usuário poderá possuir várias tarefas e registros de auditoria.

## 16. Regras de integridade e armazenamento

### 16.1 Identificadores

As tabelas utilizarão chaves primárias e chaves estrangeiras.

Os identificadores externos de provedores deverão possuir
restrições de unicidade adequadas.

### 16.2 Valores monetários

Os valores financeiros deverão utilizar tipos decimais,
como NUMERIC(12,2), evitando imprecisão de ponto flutuante.

O código Python deverá utilizar Decimal para operações
monetárias.

A moeda deverá ser identificada explicitamente, utilizando
o padrão ISO 4217, inicialmente BRL.

### 16.3 Datas e horários

As datas e horários das operações deverão ser armazenados
com suporte a fuso horário, preferencialmente em UTC.

A apresentação utilizará o horário local apropriado.

### 16.4 Quantidades

As quantidades de produtos serão armazenadas em tipos
numéricos adequados ao controle de unidades.

### 16.5 Integridade comercial

- SKUs deverão ser únicos.
- Pedidos deverão preservar os valores da compra.
- Estoques não poderão possuir saldos negativos.
- Pagamentos deverão possuir identificação e rastreabilidade.
- Eventos externos deverão possuir controle de duplicidade.
- Operações críticas deverão utilizar transações.

### 16.6 Histórico

Registros importantes de vendas, pagamentos e movimentações
não deverão ser apagados indiscriminadamente.

Cancelamentos e correções deverão preservar o histórico
das operações.

## 17. Estratégia de implementação

A implementação do banco ocorrerá por etapas:

1. Administração e configurações.
2. Categorias e produtos.
3. Variações e estoque.
4. Clientes e endereços.
5. Carrinhos e pedidos.
6. Pagamentos e entregas.
7. Financeiro e fornecedores.
8. Marketing.
9. Assistente inteligente.
10. Auditoria e relatórios.

O SQLAlchemy será responsável pelo mapeamento das entidades.

O Alembic controlará as migrações do banco de dados.

## 18. Controle do documento

Documento: 05-modelagem-banco.md

Projeto: Khoda.

Versão: 1.0.

Situação: Especificação inicial.
