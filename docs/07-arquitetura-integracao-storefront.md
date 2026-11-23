# Contrato de Integração: Administrativo Khoda e Khoda Storefront

## 1. Objetivo e status deste documento

Este documento define uma proposta de contrato técnico entre o sistema administrativo Khoda (repositório `loja-inteligente`) e a loja pública Khoda Storefront (repositório `khoda-storefront`). Os bancos são independentes; não devem compartilhar tabelas nem depender de IDs numéricos locais.

O contrato é uma referência para implementação futura, não uma descrição de endpoints já disponíveis. No levantamento atual, o administrativo possui APIs administrativas de produtos, variantes, categorias, estoque e fornecedores. A Storefront possui modelos de catálogo, carrinho e conformidade de fornecedores, bem como serviço interno de publicação; não foi identificado endpoint máquina a máquina para importar catálogo. Nenhuma funcionalidade de integração é considerada implementada por este documento.

## 2. Arquitetura de comunicação

Para catálogo, disponibilidade, publicação, retirada e alterações de ofertas/vínculos, a comunicação proposta é HTTP JSON sobre HTTPS, iniciada pelo backend administrativo para uma API privada da Storefront. Para reservas de estoque, o fluxo é inverso: a Storefront chama uma API M2M do administrativo, que valida e reserva em seu próprio banco. O navegador não recebe credenciais M2M.

```text
Administrador
   │ sessão administrativa + CSRF
   ▼
Painel Khoda ──► API/serviço administrativo ──► armazenamento externo de imagens
                         │                              │ URLs assinadas temporárias
                         │ HTTPS + autenticação M2M    ▼
                         └──────────────────────► API de integração Storefront
                                                       │ valida conformidade
                                                       ▼
                                                Banco Storefront
                                                       │
                                                       ▼
                                                Catálogo público
                         ◄──── API M2M de estoque ─────┘
                         chamadas de reserva iniciadas pela Storefront
```

A integração não deve depender de uma requisição web aberta durante todo o processamento. Salvar alterações administrativas e solicitar publicação registram intenções locais; um trabalhador separado as processa e o painel consulta o resultado. Recomenda-se uma Outbox transacional no banco administrativo, gravada na mesma transação que atualiza o catálogo. Outbox e trabalhador são componentes futuros, não existentes hoje. A Storefront deve processar cada operação de forma idempotente.

Arquivos binários não trafegam no JSON de catálogo. O processo de transferência autenticada e controlada por ambos os serviços está descrito na seção 8; URLs de upload temporárias não são URLs de mídia para a Storefront.

## 3. Responsabilidades dos sistemas

### Sistema administrativo Khoda

- É a fonte de verdade para cadastro e edição administrativa, preços propostos, variantes, categorias/marcas administrativas, imagens e disponibilidade calculada pelo estoque próprio.
- Autentica administradores por sessão e protege operações de escrita com CSRF. A autorização de publicação deve exigir privilégio administrativo.
- Valida os dados e arquivos recebidos, mantém fotografias em armazenamento externo ao Git e ao banco relacional, prepara prévia e solicita publicação/sincronização.
- Mantém IDs externos, estado e histórico de sincronização, erros e tentativas sem substituir o estado administrativo do produto.
- Não pode marcar um item como publicado apenas por ter enviado a requisição; deve aguardar confirmação da Storefront.
- Permanece como fonte autoritativa para estoque próprio. Valida e cria reservas atomicamente no seu banco quando recebe chamadas M2M iniciadas pela Storefront.

### Khoda Storefront

- É a fonte de verdade para a experiência pública, slug e página pública, persistência do catálogo local, carrinho e elegibilidade final de publicação.
- Resolve IDs externos para registros locais, aplica as validações do seu domínio e mantém sua própria cópia dos dados sincronizados.
- Deve aplicar as regras de conformidade de fornecedor antes de tornar o produto visível. Uma resposta de recebimento/sincronização não pode ser interpretada como aprovação de conformidade.
- Mantém decisões de conformidade, auditoria, evidências e estado público em seu banco.
- Inicia solicitações de reserva, confirmação e liberação de estoque próprio chamando a API M2M administrativa; só conclui a compra após confirmação da reserva.

## 4. Situação real dos modelos e mapeamento proposto

Os nomes da coluna “Administrativo atual” representam o código analisado. “Storefront atual” representa os modelos existentes. O mapeamento da última coluna é uma proposta de contrato e pode exigir ajustes nos dois projetos.

| Conceito | Administrativo atual | Storefront atual | Mapeamento proposto |
|---|---|---|---|
| Produto ID | `products.id` inteiro | `products.id` UUID | `source.product_id` string; a origem é derivada pelo receptor a partir do cliente M2M autenticado. A Storefront mantém seu UUID próprio e vínculo único com o ID externo. |
| Nome | `Product.name` | `Product.name` | `product.name`; obrigatório e aparado. |
| Slug | Não há campo no modelo administrativo | `Product.slug` único | A Storefront gera slug localmente, salvo decisão futura de sincronização. Slug não é chave de identidade. |
| Descrição curta | Não há campo separado | `short_description` até 280 caracteres | Opcional no contrato; pode ser derivada manualmente da descrição apenas se o administrador fornecer/confirmar, sem truncamento silencioso. |
| Descrição | `Product.description` | `Product.description` | `product.description`; texto validado conforme limites acordados. |
| Marca | `Brand` com ID inteiro persistente, `name`, `slug`, `is_active`; `Product.brand_id` opcional. O campo textual legado `Product.brand` é preservado e não é associado automaticamente. | `Brand` com UUID, `name`, `slug`, `is_active` | Sincronizar por operação explícita usando o ID externo persistente e manter o UUID local da Storefront separado. O snapshot de produto só referencia ID já mapeado. A associação do texto legado ao novo `brand_id` exige validação administrativa; não inferir vínculo por nome. |
| Categoria | `Product.category_id` para categoria hierárquica numérica | `Category` com UUID, `parent_id`, `name`, `slug`, `description`, `is_active` | Sincronizar por operação explícita usando ID externo persistente; não usar nome ou slug como identidade. O snapshot de produto só referencia ID já mapeado na Storefront. |
| Variante ID | `ProductVariant.id` inteiro | `ProductVariant.id` UUID | ID externo persistente da variante, associado à origem identificada pelo cliente M2M autenticado; SKU é atributo comercial, nunca chave de integração. |
| SKU | Único, maiúsculo e normalizado | Único, maiúsculo | `sku`, manter regra de normalização. Conflito com SKU de outro registro retorna erro explícito; não reassociar automaticamente. |
| Tamanho | Texto livre opcional | `size_system` (`BR`, `US`, `EU`, `UK`) e `size_value` decimal obrigatório | Enviar `size.system` e `size.value` explícitos. A migração do texto administrativo requer normalização/validação; valor desconhecido não pode ser convertido por suposição. |
| Cor | Texto opcional | Texto obrigatório | `color` obrigatório na publicação da Storefront; variante sem cor deve receber valor aprovado ou não ser elegível. |
| Preço | `Product.base_price`; `Variant.price` opcional | `Variant.price` obrigatório e maior que zero | Toda variante enviada para publicação precisa conter preço explícito positivo. `base_price` nunca é fallback automático. Variante sem preço explícito bloqueia a solicitação de publicação. |
| Promoção | Não há modelo específico | `compare_at_price` opcional, >= `price` | Representar preço vigente em `price` e preço original em `compare_at_price`; não enviar promoção ativa com preço efetivo ausente ou inválido. Agendamento ainda não existe no modelo da Storefront. |
| Moeda | Sem moeda no modelo de produtos administrativo | `currency`, padrão `BRL` | Enviar moeda ISO 4217 explicitamente; restringir a `BRL` até haver suporte multi-moeda aprovado. |
| Disponibilidade | Estoque próprio por variante e `fulfillment_mode` (`OWN_STOCK`, `SUPPLIER_DIRECT`) | Variante tem `is_active`; não há estoque de catálogo | Extensão proposta: estado efetivo e confirmações de oferta trafegam em `availability_sync` e alimentam uma projeção operacional separada do snapshot. Não garantem saldo futuro; estoque próprio é revalidado/reservado no checkout pelo administrativo. |
| Fornecedor/oferta | `Supplier` e `SupplierVariant` associam fornecedor às variantes; há SKU fornecedor, custo, prazo, preferência e atividade. `fulfillment_mode` está na variante | `Supplier`, `ProductSupplier`, avaliações e evidências; modelo de oferta por variante depende de extensão | Enviar fornecedor externo, vínculo produto-fornecedor e ofertas por variante com referências. Enviar `fulfillment_mode` uma única vez na variante, como no modelo administrativo atual. Não confundir custo/preço de aquisição com preço de venda. Resolver fornecedor local aprovado sem criar conformidade. |
| Imagem | Não há entidade de imagem no módulo atual | `ProductImage`: UUID, `storage_key`, `alt_text`, `sort_order`, `is_primary` | Manifesto estável com ID externo, texto alternativo, ordem, principal, tipo/tamanho/checksum. Autorização/URL temporária de transferência é envelope separado, fora do snapshot canônico e de seu hash. |
| Estado administrativo | Produto possui `is_active` | — | Não mapear diretamente para publicação; `is_active` administrativo não é estado público. |
| Estado Storefront | — | `draft`, `under_review`, `published`, `archived` | Mantido exclusivamente pela Storefront e retornado como resultado/status separado. |

## 5. Identificação entre bancos

Cada entidade sincronizável deve carregar identidade de origem explícita, por exemplo:

```json
{"id": "product:123"}
```

Regras:

1. O par (cliente M2M autenticado, `source_id`) deve ser único na Storefront para produtos, marcas, categorias e variantes. O sistema receptor deriva a origem da credencial; requisições e rotas não escolhem `source_system`.
2. A Storefront gera e mantém seus próprios UUIDs; o ID administrativo não deve ocupar a chave primária local.
3. O administrativo registra o UUID/ID de destino devolvido pela Storefront, quando houver, para consulta e reconciliação. O vínculo externo na Storefront é a referência de identidade; a repetição de comandos é deduplicada pelo cabeçalho `Idempotency-Key`.
4. SKU, nome, slug, caminho de imagem e posição na galeria são atributos mutáveis e não servem como chaves de identidade.
5. Produto, variante, marca e categoria mantêm IDs externos persistentes. SKU nunca é chave de integração. Marcas e categorias são sincronizadas por operações explícitas e independentes antes de referenciá-las num snapshot de produto.
6. Exclusões não devem apagar os vínculos nem reciclar IDs; usar retirada de publicação/tombstone com histórico.
7. Uma categoria que já tenha uma operação de sincronização persistida na Outbox não pode ser excluída fisicamente. O endpoint DELETE deve retornar `409 Conflict`. A desativação usa `is_active=false`, gera novo comando com a próxima `category_sequence` e preserva a identidade externa e o histórico. A proteção também se aplica a operações ainda pendentes de entrega ou reconciliação.

## 6. Payload JSON proposto

Versão inicial sugerida do esquema do payload: `schema_version: "1.0"`. A canonicalização do snapshot possui versão independente, identificada por `snapshot_hash_version: "khoda-product-snapshot-v1"`. Valores monetários trafegam como strings decimais para evitar arredondamento binário. Datas usam RFC 3339 em UTC. O produto é um snapshot completo, para que a remoção de variantes e imagens seja explícita. Disponibilidade e confirmações de oferta são dados operacionais separados e não fazem parte desse snapshot.
### Sincronização explícita de marcas e categorias

As marcas e categorias são sincronizadas em operações independentes, antes de serem referenciadas nos snapshots de produtos.

Marca — `PUT /api/integrations/v1/brands/{source_brand_id}`:

```json
{
  "schema_version": "1.0",
  "operation": "catalog_sync",
  "brand_sequence": 1,
  "name": "Nike",
  "slug": "nike",
  "is_active": true
}
```

Categoria raiz — `PUT /api/integrations/v1/categories/{source_category_id}`:

```json
{
  "schema_version": "1.0",
  "operation": "catalog_sync",
  "category_sequence": 1,
  "name": "Calçados",
  "description": "Tênis, sapatos e botas",
  "parent": null,
  "is_active": true
}
```

Para categoria filha, `parent` recebe `{"source_id": "category:12"}`, usando o ID administrativo da categoria pai representado como string. O pai deve ser sincronizado antes da filha. O slug de categoria não é enviado: a Storefront gera-o na criação pela regra `khoda-category-slug-v1` e preserva o valor nas atualizações de nome. Colisões resultam em `409 Conflict`.

`brand_sequence` e `category_sequence` são inteiros positivos, contíguos, iniciados em `1` e independentes de `product_sequence`. Cada cursor pertence a uma entidade de origem. Cada novo comando recebe a próxima sequência, mesmo sem alteração dos dados. Retentativas da mesma operação reutilizam a mesma `Idempotency-Key` e a mesma sequência.

A canonicalização usa `khoda-product-snapshot-v1`. O campo obrigatório `snapshot_hash_version` identifica a versão e é separado de `schema_version`. O SHA-256 é calculado exclusivamente sobre o objeto `product`.

Regras normativas:
- Objetos: ordenar recursivamente as chaves em ordem lexicográfica Unicode.
- JSON compacto: `ensure_ascii=False`, `sort_keys=True`, `separators=(",", ":")` e `allow_nan=False`.
- Codificação UTF-8, sem normalização Unicode.
- Arrays preservam exatamente a ordem recebida.
- Tipos aceitos: objeto com chaves string, array, string, inteiro, booleano e `null`.
- `float`, `Decimal` como objeto Python, tuplas e outros tipos não JSON são proibidos. Decimais comerciais trafegam como strings.
- SHA-256 em hexadecimal minúsculo, com 64 caracteres.

Strings são preservadas literalmente. Representações como `"38"` e `"38.00"` produzem hashes diferentes. Cada campo decimal deve ter representação textual validada igualmente pelos dois schemas. O hash exclui o envelope, `snapshot_hash_version`, `schema_version`, `operation`, `product_sequence`, `snapshot_sha256`, `source.revision`, timestamps do envelope, disponibilidade, UUIDs locais, URLs temporárias e dados de auditoria.

```json
{
  "schema_version": "1.0",
  "snapshot_hash_version": "khoda-product-snapshot-v1",
  "operation": "catalog_sync",
  "product_sequence": 108,
  "snapshot_sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "source": {
    "product_id": "123",
    "revision": 8,
    "updated_at": "2026-11-11T15:30:00Z"
  },
  "product": {
    "name": "Tênis Exemplo",
    "short_description": "Descrição curta revisada",
    "description": "Descrição completa do produto.",
    "brand": {"source_id": "brand:khoda-01"},
    "category": {
      "source_id": "category:42"
    },
    "supplier_relationships": [
      {
        "source_id": "product-supplier:123:77",
        "supplier": {
          "source_id": "supplier:77"
        },
        "is_active": true,
        "variant_offers": [
          {
            "variant_source_id": "variant:456",
            "offer_source_id": "supplier-offer:456:77",
            "offer_type": "direct_fulfillment",
            "is_active": true,
            "supplier_sku": "REF-ABC-40",
            "lead_time_days": 5
          }
        ]
      }
    ],
    "variants": [
      {
        "source_id": "variant:456",
        "sku": "TENIS-EXEMPLO-40-PRETO",
        "size": {"system": "BR", "value": "40"},
        "color": "Preto",
        "fulfillment_mode": "SUPPLIER_DIRECT",
        "price": {"amount": "499.90", "currency": "BRL"},
        "compare_at_price": {"amount": "599.90", "currency": "BRL"},
        "is_active": true
      }
    ],
    "images": [
      {
        "source_id": "image:9001",
        "alt_text": "Tênis preto visto de frente",
        "sort_order": 0,
        "is_primary": true,
        "media_type": "image/webp",
        "size_bytes": 248731,
        "sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      }
    ]
  }
}
```

A disponibilidade é enviada em comando separado, fora do snapshot canônico:

```json
{
  "schema_version": "1.0",
  "operation": "availability_sync",
  "product_sequence": 109,
  "source": {
    "product_id": "123",
    "revision": 8
  },
  "variants": [
    {
      "source_id": "variant:456",
      "fulfillment_mode": "SUPPLIER_DIRECT",
      "offers": [
        {
          "offer_source_id": "supplier-offer:456:77",
          "availability_confirmation": {
            "status": "available",
            "checked_at": "2026-11-11T15:20:00Z",
            "valid_until": "2026-11-11T15:50:00Z",
            "source_reference_id": "CONF-2026-000184"
          }
        }
      ]
    },
    {
      "source_id": "variant:457",
      "fulfillment_mode": "OWN_STOCK",
      "availability": {"status": "out_of_stock"}
    }
  ]
}
```

Marcas e categorias são operações explícitas e independentes, anteriores ao snapshot. Exemplos de referências nos endpoints próprios são `PUT /api/integrations/v1/brands/{source_brand_id}` e `PUT /api/integrations/v1/categories/{source_category_id}`. O snapshot de produto contém apenas os IDs externos persistentes de marca e categoria já mapeados na Storefront; não cria, atualiza nem resolve esses registros implicitamente. A Storefront associa cada ID externo ao seu registro local.

Para `OWN_STOCK`, `availability` contém somente `in_stock` ou `out_of_stock`, calculado pelo administrativo; não transmite quantidades físicas. Para `SUPPLIER_DIRECT`, o comando envia confirmações individuais por oferta e a Storefront calcula a disponibilidade agregada a partir das ofertas elegíveis. `source.revision` identifica a revisão do snapshot que contém as identidades estáveis de produto, variante e oferta; não indica que a disponibilidade alterou essa revisão. O comando não leva `snapshot_sha256` e não altera o hash do snapshot. A origem (`source_system`) é derivada pelo receptor do cliente M2M autenticado, não é campo deste payload.

Autorização de transferência é enviada em envelope separado da representação canônica:

```json
{
  "operation_id": "uuid-da-operacao",
  "product_sequence": 108,
  "image_transfers": [
    {
      "image_source_id": "image:9001",
      "read_url": "https://storage.example.com/signed-temporary-object-url",
      "expires_at": "2026-11-11T15:35:00Z"
    }
  ]
}
```

O envelope de transferência pertence à mesma operação de catálogo: reutiliza o mesmo `Idempotency-Key` e `product_sequence`, inclusive quando uma URL temporária precisa ser renovada. URLs assinadas, tokens de autorização e prazos de expiração são informações voláteis de autorização; não alteram a identidade semântica do comando nem podem alterar seu fingerprint ou provocar conflito idempotente. A identidade dos arquivos é determinada por metadados estáveis do manifesto, como ID externo, SHA-256 e tamanho esperado. A renovação não cria comando nem sequência novos.

Este JSON é ilustrativo e não deve ser tratado como payload já aceito pela Storefront. Os identificadores de produto, variante, marca, categoria, fornecedor, vínculo, oferta e imagem são IDs externos persistentes do administrativo; `source_system` é obtido da credencial autenticada. A relação de fornecedor, `offer_type` e `variant_offers` devem ser suportados explicitamente no contrato. O mapeamento de fornecedor para registro local é mantido pela Storefront e não exige enviar UUID local no snapshot. Neste exemplo, a relação e a oferta são destinadas ao atendimento direto ao cliente; uma oferta de aquisição/reposição de estoque próprio usa `offer_type: "replenishment"` e não é origem de atendimento ao consumidor. O snapshot canônico inclui manifesto de imagens estável, nunca `read_url`, `expires_at`, tokens de autorização ou outra informação operacional temporária. A identidade dos arquivos no manifesto usa metadados estáveis, como ID externo, SHA-256 e tamanho esperado (`size_bytes`); a Storefront compara o tamanho declarado com os bytes recebidos antes de aceitar a imagem. O Administrativo calcula `snapshot_sha256` e a Storefront recalcula e valida o hash usando a mesma canonicalização versionada e SHA-256. O hash não depende de UUIDs locais, disponibilidade, sequência ou URLs temporárias. A canonicalização segue `khoda-product-snapshot-v1`, conforme as regras da seção 6. A representação decimal textual de cada campo deve ser validada igualmente pelos dois sistemas. Todo comando usa o cabeçalho HTTP `Idempotency-Key`, repetido com o mesmo valor e sequência em cada tentativa da mesma operação. O fingerprint idempotente representa o conteúdo semântico do comando e seus metadados estáveis; URLs assinadas, tokens e prazos de expiração de autorização de transferência são voláteis e não mudam esse fingerprint. Assim, renovar autorização permite repetir a mesma operação com a mesma chave e sequência, sem alterar o `snapshot_sha256` nem criar conflito. Não existe `idempotency_key` no JSON.

`product_sequence` é metadado de ordenação dos comandos de produto, não parte do snapshot canônico nem do cálculo de `snapshot_sha256`. É independente de `source.revision`: a revisão muda somente quando o snapshot comercial muda; cada comando de produto recebe a próxima `product_sequence`. Marcas e categorias usam, respectivamente, `brand_sequence` e `category_sequence`, independentes de `product_sequence`. Cada fluxo começa em `1` e possui cursor persistente por `(source_system, source_id)`. Publicação, retirada, disponibilidade e alterações operacionais de ofertas/vínculos recebem nova sequência de produto, mas só geram nova revisão se alterarem o snapshot comercial.

As identidades de fornecedor, vínculo e oferta, a finalidade `offer_type` e os atributos estáveis da oferta pertencem ao snapshot. Mudanças estruturais nesses dados alteram o conteúdo, exigem nova `revision` e novo `snapshot_sha256`. Estados de disponibilidade e confirmações individuais pertencem ao comando operacional separado.

O comando `availability_sync` leva a confirmação individual de cada oferta `SUPPLIER_DIRECT`: `status` aceita `available` ou `unavailable`; `checked_at` e `valid_until` são instantes RFC 3339 em UTC e `source_reference_id` é opcional quando a origem não fornecer referência. A disponibilidade agregada da variante é derivada das ofertas elegíveis na projeção operacional. Oferta sem confirmação válida e vigente não contribui para `in_stock`. A Storefront deve preservar no carrinho e pedido a oferta escolhida para atendimento e a referência da confirmação. Essa confirmação não substitui a confirmação efetiva do atendimento. Como ainda não existe integração confiável com fornecedores, `SUPPLIER_DIRECT` não permite concluir a compra, mesmo com uma confirmação válida recebida.

Resposta de sucesso sugerida:

```json
{
  "source": {"product_id": "123", "revision": 8},
  "storefront": {"product_id": "uuid-da-storefront", "slug": "tenis-exemplo", "catalog_status": "draft"},
  "result": "synced",
  "sequence": {"received": 108, "completed": 108},
  "publication": {"status": "not_requested"},
  "received_at": "2026-11-11T15:30:02Z"
}
```

`synced` significa que o cadastro foi persistido; nunca solicita nem executa publicação. Quando ainda não houve solicitação, a publicação permanece `not_requested`; quando já existe estado público, a sincronização apenas o reporta e não o altera implicitamente. A solicitação de publicação e a retirada usam operações e respostas próprias na seção 10.

## 7. Preços, promoções e disponibilidade

- Toda variante incluída numa solicitação de publicação deve possuir `price` explícito, numérico, positivo e em moeda suportada. Não usar `Product.base_price` como fallback automático. Variante ativa sem preço é erro de validação e bloqueia a publicação até correção.
- Mapear preço de venda vigente para `price` e preço original para `compare_at_price`. A Storefront exige `compare_at_price >= price`; sem promoção, enviar `null`. Com promoção, `price` é o preço promocional atual e `compare_at_price` o original.
- Na primeira versão, promoção é somente um par de preços vigente no momento da sincronização. Nem o administrativo nem a Storefront modelam janela de início/fim; não haverá promessa de agendamento ou ativação automática futura. Alterar preço exige nova sincronização.
- Não arredondar silenciosamente; exigir duas casas decimais para BRL, valores positivos para venda e mesma moeda entre preço e comparação.
- Para `OWN_STOCK`, o Administrativo só transmite `in_stock` ou `out_of_stock`, sem quantidades físicas. Para a projeção de `SUPPLIER_DIRECT`, a Storefront agrega as confirmações individuais de ofertas e pode manter `in_stock`, `out_of_stock` ou `unknown`; `unknown` nunca equivale a disponível. `available_on_request` só poderá ser usado se a Storefront implementar e aprovar um fluxo explícito de confirmação; até lá, não autoriza compra e não é estado enviado para `OWN_STOCK`.
- O estado efetivo de disponibilidade pertence à projeção operacional da Storefront, fora de `variants[]` e do snapshot canônico. O snapshot mantém `fulfillment_mode` uma única vez na variante, conforme o modelo administrativo atual. Ofertas distinguem sua finalidade por `offer_type`: `replenishment` identifica aquisição/reposição de estoque próprio e não representa atendimento direto ao cliente; `direct_fulfillment` identifica uma oferta candidata a atendimento `SUPPLIER_DIRECT`. Ofertas carregam identidade, SKU do fornecedor, atividade e, se acordado, prazo. As confirmações individuais de disponibilidade de ofertas `direct_fulfillment` são enviadas em `availability_sync`, não no snapshot. Nenhuma oferta define preço de venda ao cliente. Se a integração precisar propagar preço de aquisição, esse dado é comercial interno e exige campo/contrato separado; nunca sobrescrever `price` ou `compare_at_price` de varejo com `cost_price`.
- A finalidade da oferta deve ser coerente com o modo da variante: `OWN_STOCK` usa relações/ofertas de aquisição ou reposição (`replenishment`); `SUPPLIER_DIRECT` usa ofertas de atendimento direto (`direct_fulfillment`). Uma mesma relação de fornecedor não deve ser interpretada como atendimento direto apenas por existir.
- Para `OWN_STOCK`, o administrativo calcula a disponibilidade efetiva a partir do saldo próprio: saldo disponível positivo produz `in_stock`; saldo zero produz `out_of_stock`. O comando `availability_sync` transmite somente esse estado efetivo, nunca `quantity_on_hand`, `quantity_reserved` ou outra quantidade física. É uma fotografia informativa, não garantia de saldo no checkout; reserva confirmada pelo administrativo continua obrigatória.
- Para `SUPPLIER_DIRECT`, a Storefront calcula a disponibilidade efetiva na projeção operacional, agregando as ofertas da variante. `in_stock` somente quando existe ao menos uma oferta `direct_fulfillment` ativa, vinculada à variante, associada a uma origem comercial elegível e com confirmação individual `status="available"` ainda vigente. `out_of_stock` somente quando todas as ofertas elegíveis têm confirmação vigente de indisponibilidade. Se não houver oferta elegível ou confirmação confiável vigente, usar `unknown` e bloquear a compra. Uma oferta ativa, por si só, não comprova disponibilidade nem conformidade; ofertas de `replenishment` não contribuem para essa agregação.
- A projeção agregada da variante serve para exibição e seleção preliminar; não identifica qual oferta atenderá a compra. Ao selecionar uma variante para `SUPPLIER_DIRECT`, a implementação futura deve escolher uma oferta específica que satisfaça os critérios acima e preservar seu `offer_source_id`/vínculo local e a referência da confirmação no carrinho, pedido e solicitação de atendimento. A confirmação efetiva junto à origem deve usar essa mesma oferta, e a confirmação de disponibilidade não a substitui. Não há atualmente integração confiável com fornecedores para confirmar ou atender essas ofertas; até existir, `SUPPLIER_DIRECT` não permite concluir a compra, mesmo que a projeção operacional exiba disponibilidade confirmada.
- A elegibilidade de atendimento é avaliada por variante. A Storefront deve filtrar ou identificar variantes não compráveis na seleção pública. O servidor deve revalidar estado, oferta/origem e disponibilidade ao adicionar ou alterar item no carrinho e novamente antes do checkout. A implementação atual não possui essas regras de disponibilidade.
- Mudanças de estoque e de confirmação de ofertas devem enfileirar `availability_sync`. A Storefront atualiza sua projeção operacional e agrega as ofertas elegíveis sem modificar o snapshot do produto, `revision` ou `snapshot_sha256`. Cada atualização recebe nova `product_sequence`. Somente reserva confirmada pelo sistema administrativo pode autorizar conclusão da compra de estoque próprio.

### Reserva futura de estoque próprio

A Storefront mantém disponibilidade de catálogo apenas para seleção preliminar; não é autoridade do saldo `OWN_STOCK`. Antes de confirmar/concluir a compra, ela chama a API M2M do administrativo com chave idempotente estável (por exemplo, pedido/checkout + variante), quantidade, IDs de produto/variante de origem e prazo de expiração. O administrativo valida e reserva o estoque atomicamente no próprio banco e responde `reserved`, com ID e validade, ou `rejected`, com motivo (`insufficient_stock`, `inactive_variant`, entre outros). Timeout exige consulta ou repetição com a mesma chave; nunca se deve criar reserva paralela.

A Storefront só conclui o fluxo de compra depois de receber confirmação explícita de reserva para todas as linhas OWN_STOCK, na quantidade solicitada. Se qualquer reserva for rejeitada ou não confirmada, não conclui a compra; libera/cancela as reservas parciais já confirmadas. Reservas vencidas ou pedidos abandonados devem ser liberados por operação idempotente. Confirmação final do pedido consome/converte a reserva no administrativo segundo contrato futuro. Uma disponibilidade sincronizada `in_stock` não substitui esse protocolo.

Exemplo de requisição futura: corpo `{"source_product_id":"123", "source_variant_id":"456", "quantity":1, "expires_at":"2026-11-11T16:00:00Z"}` com `Idempotency-Key: storefront:checkout:abc:variant:456`. A resposta positiva inclui `status="reserved"`, ID da reserva administrativa e validade; saldo insuficiente retorna `status="rejected"`. O contrato final também deve definir confirmação de pedido, cancelamento, expiração e reconciliação de respostas perdidas.

Para `SUPPLIER_DIRECT`, a reserva própria não se aplica; será necessário contrato de confirmação/reserva com fornecedor ou regra de atendimento separada antes de permitir conclusão de compra. Até isso existir, não tratar esse modo como saldo próprio reservado.

## 8. Fotografias e armazenamento

Fotografias nunca devem ser versionadas no GitHub nem armazenadas como BLOB no PostgreSQL. O administrativo mantém o original em object storage. Recomenda-se transferência direta autenticada entre backends, com a Storefront copiando o arquivo para armazenamento sob sua governança:

1. O trabalhador administrativo solicita ao seu storage uma URL temporária de leitura, limitada a um objeto imutável, com expiração curta e escopo mínimo. Em alternativa, a Storefront pode solicitar uma URL assinada por endpoint M2M autenticado.
2. O snapshot canônico contém somente o manifesto estável: ID externo, tamanho esperado (`size_bytes`), SHA-256, tipo, ordem, imagem principal e texto alternativo. A autorização temporária (`read_url`, validade) é enviada em envelope de transferência separado, associado ao ID da operação e da imagem; nunca é persistida como `storage_key` nem exibida ao navegador.
3. A Storefront valida autorização e validade da operação, baixa o objeto por cliente HTTP restrito e grava em bucket próprio. Se a URL expirar durante a transferência, a Storefront retorna erro transitório identificável; o trabalhador solicita URL nova e repete a mesma imagem/operação idempotente.
4. Antes de persistir, a Storefront valida o tipo real pelo conteúdo (assinatura/magic bytes), decodifica a imagem em biblioteca segura, rejeita conteúdo que não corresponda a formatos permitidos e compara `size_bytes` e SHA-256 declarados com os valores calculados a partir dos bytes efetivamente recebidos. Também valida dimensões/pixels. O MIME informado não é prova suficiente.
5. Aplicar limites configuráveis e iguais nos dois lados para bytes, dimensões e número de imagens por produto. Proposta inicial a aprovar: JPEG, PNG e WebP; rejeitar SVG e arquivos animados até uma política explícita. Respostas de limite devem identificar a imagem, sem persistência parcial do conjunto.
6. Ao concluir ingestão, a Storefront salva seu `storage_key` local e devolve IDs externos/local, checksum verificado e resultado por imagem. O produto só conclui a sincronização do snapshot quando todas as imagens exigidas foram importadas; arquivos órfãos de uma tentativa incompleta entram em limpeza posterior segura.

Para publicação, requisito inicial: pelo menos uma imagem válida precisa estar associada ao produto e exatamente uma imagem do manifesto deve estar marcada `is_primary=true`. A Storefront valida que a imagem principal foi importada, corresponde ao checksum e está íntegra antes de aceitar a publicação. O catálogo administrativo pode sincronizar rascunhos sem imagem principal, mas a operação de publicação fica bloqueada até corrigir a galeria.

Proteções contra abuso: aceitar somente HTTPS e hosts/buckets previamente autorizados; não aceitar URL livre fornecida pelo usuário final. Validar hostname e DNS/IP no momento da conexão, bloquear loopback, link-local, redes privadas, endereços de metadata de cloud e redirecionamentos para esses destinos (proteção SSRF). Limitar redirecionamentos e impedir que um redirect contorne allowlist. A URL assinada não concede acesso a outros objetos e não deve aparecer em logs.

Falhas de rede, `408`, `429`, `5xx` e expiração de URL são retentáveis com backoff; falha de checksum, tipo real, política de host ou limite é definitiva até correção/reenvio. Repetições reutilizam ID externo e checksum, não criam cópias duplicadas e renovam URL temporária quando necessário. Remoção da imagem no snapshot desassocia-a após sincronização confirmada; exclusão física segue retenção e não ocorre antes de confirmação.

## 9. Autenticação máquina a máquina

Na primeira versão, todos os comandos usam `Authorization: Bearer <credential>` com credenciais M2M. OAuth e HMAC ficam fora dessa versão. Não reutilizar cookies de administrador nem tokens CSRF. O cliente autenticado determina a identidade da origem no sistema receptor; `source_system` não é aceito do corpo nem da rota. HTTPS, validação de certificado e rotação segura das credenciais são obrigatórios.

Requisitos mínimos:

- credenciais em secret manager/variáveis seguras de runtime, nunca no código ou Git;
- HTTPS obrigatório, validação de certificado e rotação documentada;
- escopo restrito conforme a operação;
- limitação de requisições e tamanho de payload, auditoria de chamadas e mascaramento de segredos;
- separação de credenciais por ambiente;
- endpoint privado/restrito por rede quando viável.

Para chamadas Administrativo → Storefront, a Storefront autentica a credencial administrativa e autoriza os comandos com `catalog:sync`, `catalog:publish` e `availability:sync`: sincronização de marcas, categorias, produtos e ofertas usa `catalog:sync`; publicação/retirada usa `catalog:publish`; disponibilidade usa `availability:sync`. As consultas de operação usam o escopo de leitura `operations:read`, independentemente do escopo usado para executar o comando. A inclusão de `operations:read` exige sua adição futura à configuração de escopos permitidos no receptor Storefront; esse escopo não substitui nem altera os escopos de execução.

O fluxo inverso é independente: para reserva, confirmação e liberação Storefront → Administrativo, o Administrativo precisa autenticar uma credencial M2M própria da Storefront e autorizar as operações de estoque no receptor administrativo. São credenciais e regras de autorização distintas das credenciais/escopos que a Storefront recebe para catálogo; a existência de autenticação na Storefront não implementa nem configura esse receptor. Os identificadores concretos dos escopos administrativos ainda estão pendentes e não são inferidos dos escopos da API Storefront. Nenhum dos endpoints M2M descritos neste documento foi identificado como implementado.

## 10. Operações do contrato

As operações de catálogo abaixo são independentes e não podem ser inferidas umas das outras. Todas as rotas são propostas e ainda inexistentes. As rotas de catálogo/ofertas são chamadas pelo administrativo; as rotas de reserva são chamadas pela Storefront.

Comandos de produto levam `product_sequence`, independente de `revision`, e usam sequência monotônica por produto. A revisão é gerada pelo Administrativo e incrementa somente quando o snapshot comercial do produto muda. Comandos de marca e categoria usam, respectivamente, `brand_sequence` e `category_sequence`, independentes de `product_sequence`, com início em `1` e cursor persistente por `(source_system, source_id)`. Sem operação pendente, a Storefront aceita o próximo número esperado no fluxo correspondente; com operação pendente, bloqueia comandos posteriores desse fluxo até conclusão ou reconciliação.

A Storefront mantém, para cada fluxo sequenciado, `last_received_sequence`, a sequência e operação pendentes (se houver) e `last_completed_sequence`. `last_received_sequence` avança uma única vez quando o comando é aceito; `last_completed_sequence` avança somente após resultado terminal confirmado. Antes de aceitar um comando, confere a identidade idempotente vinculada ao cliente M2M autenticado. Repetir a mesma chave e fingerprint retorna a operação existente ou o resultado original, sem reservar outra sequência nem avançar novamente o cursor. Reutilizar a chave com fingerprint diferente resulta em conflito. Usar uma sequência já reservada por outra identidade idempotente também resulta em conflito. Uma sequência antiga que não corresponda a uma repetição idempotente retorna `stale_sequence`; uma sequência futura fora de ordem retorna `sequence_gap`, com informação das sequências concluída, pendente e esperada, se houver.

Se o comando retornar `202`, a Storefront registra atomicamente sua aceitação e reserva sua posição como pendente. Não processa uma sequência posterior até concluir ou reconciliar essa operação. Repetir a operação pendente com a mesma identidade e sequência retorna o estado pendente; quando ela termina, a Storefront grava atomicamente o resultado terminal, atualiza a última sequência concluída e libera a posição seguinte. Resultados terminais de negócio, como `blocked` e `awaiting_compliance`, consomem a sequência: nova tentativa explícita é outra operação, com nova identidade e nova sequência. Erros de protocolo anteriores à aceitação, como payload inválido ou autenticação rejeitada, não reservam nem avançam a sequência.

Erros de protocolo anteriores à aceitação não avançam `last_received_sequence`; o mesmo próximo número pode ser reapresentado após correção, sem criar uma lacuna. Para operações síncronas, validação, aplicação e conclusão da sequência ocorrem atomicamente. Para operações assíncronas, a aceitação/pendência é persistida em transação curta; qualquer processamento externo ocorre sem transação aberta. A aplicação final, o resultado terminal e o avanço de `last_completed_sequence` são registrados atomicamente, sem expor estado parcial. Após falha do trabalhador, a operação pendente precisa ser consultada/reconciliada antes que sua posição seja liberada.

Essa proteção no receptor complementa o sequenciador administrativo: requisições atrasadas ou emitidas por um trabalhador antigo não podem sobrescrever uma operação mais recente, ainda que cheguem depois. O protocolo não inclui reservas, confirmações ou liberações de estoque, que seguem Storefront → administrativo e têm idempotência própria.

Toda operação mutável (`PUT`, `POST` ou `DELETE`), incluindo publicação, disponibilidade, reserva, confirmação e liberação, exige `Idempotency-Key` no cabeçalho e reutiliza o mesmo valor em todas as tentativas da mesma operação. A chave não deve ser duplicada no JSON, query string ou caminho. Consultas `GET` não exigem chave por não serem mutações; especificamente, a consulta por chave idempotente recebe `Idempotency-Key` no cabeçalho como critério de busca. `product_sequence` e `revision`/`expected_revision`, quando aplicáveis, permanecem metadados do comando. As rotas abaixo são propostas; não estão implementadas.

| Método e rota proposta | Escopo no receptor Storefront | Uso |
|---|---|---|
| `PUT /api/integrations/v1/brands/{source_brand_id}` | `catalog:sync` | Sincronizar explicitamente uma marca por ID externo persistente. Operação independente; não é efeito colateral do snapshot de produto. |
| `PUT /api/integrations/v1/categories/{source_category_id}` | `catalog:sync` | Sincronizar explicitamente uma categoria por ID externo persistente. Operação independente; não é efeito colateral do snapshot de produto. |
| `PUT /api/integrations/v1/products/{source_product_id}` | `catalog:sync` | Criar/substituir snapshot que referencia marcas e categorias já mapeadas. Não publica nem altera estado de publicação. |
| `PUT /api/integrations/v1/products/{source_product_id}/availability` | `availability:sync` | Atualizar projeção operacional de variantes/ofertas. Não modifica snapshot, `revision` ou `snapshot_sha256`. |
| `POST /api/integrations/v1/products/{source_product_id}/publication-requests` | `catalog:publish` | Solicitar avaliação/publicação do cadastro já sincronizado. Bloqueios de conformidade são resultado de negócio. |
| `POST /api/integrations/v1/products/{source_product_id}/unpublication-requests` | `catalog:publish` | Retirar publicação preservando dados e histórico. |
| `DELETE /api/integrations/v1/products/{source_product_id}/supplier-links/{source_supplier_link_id}` | `catalog:sync` | Retirar somente o vínculo fornecedor-produto indicado. |
| `DELETE /api/integrations/v1/products/{source_product_id}/supplier-offers/{source_offer_id}` | `catalog:sync` | Retirar somente a oferta de variante indicada. |
| `POST /api/integrations/v1/inventory/reservations` | Credencial/escopo do receptor Administrativo, ainda a definir | **Storefront → Administrativo:** solicitar reserva autoritativa de estoque próprio. |
| `POST /api/integrations/v1/inventory/reservations/{reservation_id}/confirm` | Credencial/escopo do receptor Administrativo, ainda a definir | **Storefront → Administrativo:** confirmar/consumir reserva segundo contrato futuro. |
| `DELETE /api/integrations/v1/inventory/reservations/{reservation_id}` | Credencial/escopo do receptor Administrativo, ainda a definir | **Storefront → Administrativo:** liberar reserva abandonada/rejeitada. |
| `GET /api/integrations/v1/products/{source_product_id}` | `catalog:sync` | Consultar cadastro aplicado, revisão, estado público e resultado de publicação. |
| `GET /api/integrations/v1/operations/by-idempotency-key` | `operations:read` | Consultar por `Idempotency-Key` no cabeçalho; exige Bearer M2M válido e só permite acesso ao cliente M2M proprietário da operação. Conhecer a chave não concede acesso. |
| `GET /api/integrations/v1/operations/{operation_id}` | `operations:read` | Consultar estado ou resultado; exige Bearer M2M válido e só permite acesso ao cliente M2M proprietário da operação. Conhecer o ID não concede acesso. |
| `GET /api/integrations/v1/inventory/reservations/by-idempotency-key` | Credencial/escopo do receptor Administrativo, ainda a definir | **Storefront → Administrativo:** reconciliar timeout usando o cabeçalho `Idempotency-Key`. |

Na implementação FastAPI da Storefront, registrar a rota estática `/operations/by-idempotency-key` antes da rota parametrizada `/operations/{operation_id}`. Essa ordem evita que o texto `by-idempotency-key` seja interpretado como `operation_id`.

Resposta da sincronização: `result="synced"`, revisão aplicada e estado de publicação preservado. Se nunca houve solicitação de publicação, o produto continua em `draft` e não público.

`availability_sync` recebe sua própria `product_sequence` e identidade idempotente. A Storefront atualiza a projeção operacional com o estado efetivo de `OWN_STOCK` e as confirmações de cada oferta `SUPPLIER_DIRECT`, recalcula a disponibilidade agregada e retorna o resultado sem alterar o snapshot, sua `revision` ou seu `snapshot_sha256`. A revisão enviada no comando é uma referência ao snapshot que contém as identidades estáveis usadas para validar variantes e ofertas.

Toda solicitação de publicação deve incluir `expected_revision`. Antes de encaminhá-la, o administrativo serializa as operações do produto e confirma que essa é a revisão administrativa mais recente. Se já houver edição posterior, não encaminha o pedido antigo: marca-o `stale_revision`, sincroniza a edição nova e exige uma nova solicitação explícita para a nova revisão. Não altera automaticamente o `expected_revision` do pedido anterior. A Storefront compara `expected_revision` atomicamente com a última revisão de origem que conhece. Se a revisão ainda não foi sincronizada, responde `sync_required`; se já foi ultrapassada, responde `stale_revision`. Em nenhum caso publica dados desatualizados.

Corpo proposto para solicitação: `{"expected_revision":8,"product_sequence":109}` e cabeçalho `Idempotency-Key: khoda-admin:product:123:publication:8`. A Storefront valida revisão e sequência antes de efetivar publicação; não escolhe automaticamente outra versão quando a revisão esperada não corresponde. Cada rota de comando recebe sua sequência no corpo ou envelope equivalente. Respostas de comandos Administrativo → Storefront incluem a sequência recebida e, quando concluída, a sequência concluída. Em `sequence_gap`, incluem a operação pendente que bloqueia o avanço e a próxima sequência esperada após sua conclusão.

Resposta à solicitação de publicação informa `published`, `awaiting_compliance` ou `blocked`, com código/motivo, `expected_revision` e `publication_request_id`. Resposta de retirada confirma `unpublished` ou informa operação pendente/erro. Quando uma operação assíncrona retorna `202`, a resposta identifica a sequência recebida e o estado `pending`; a posição permanece reservada e nenhuma sequência posterior pode ser processada até um resultado terminal. Repetir a mesma operação com o mesmo cabeçalho `Idempotency-Key` e sequência retorna `pending` ou o resultado original. `blocked` e `awaiting_compliance` são resultados terminais e consomem a sequência; uma nova tentativa explícita usa outra chave e sequência. Payload inválido ou autenticação rejeitada antes da aceitação não avança a sequência. O envelope de erro e os status HTTP estão definidos na seção 11.

Definições operacionais para o painel:

- **Produto sincronizado (`synced`)**: snapshot confirmado na Storefront. Não significa que haja solicitação de publicação nem visibilidade pública.
- **Aguardando conformidade (`awaiting_compliance`)**: solicitação de publicação registrada, mas fornecedor/origem ou sua revisão/evidência ainda não permite publicação. Produto não é público.
- **Publicado (`published`)**: Storefront confirmou estado publicado e o catálogo público pode exibi-lo, respeitadas as verificações de elegibilidade em tempo de leitura.
- **Bloqueado (`blocked`)**: solicitação não pode avançar por erro definitivo ou regra de negócio (por exemplo, preço ausente, fornecedor não aprovado, categoria inativa); resposta informa código, causa e se nova tentativa depende de alteração.

`PUT` deve permitir repetição segura do mesmo comando com o mesmo `Idempotency-Key` e sequência. Uma nova operação de sincronização do mesmo snapshot recebe nova chave e sequência; se a revisão e o hash já estiverem aplicados, é concluída sem duplicar ou alterar o conteúdo. Revisão menor que a atualmente aplicada retorna conflito de versão; revisão igual com conteúdo ou hash diferente é rejeitada. Atualização de cadastro não publica automaticamente. Para produto já publicado, mudança de dados pode manter a versão anterior visível enquanto o snapshot novo é validado e aplicado atomicamente; se a atualização invalidar preço, imagem, origem ou conformidade, a Storefront bloqueia publicação/retira visibilidade conforme regra de segurança, sem estado parcial.

Retirada completa torna o produto não comprável na Storefront, mas não apaga produto/variantes, auditoria, pedidos ou evidências. Retirar uma oferta ou vínculo fornecedor-produto afeta apenas essa origem. A Storefront reavalia a elegibilidade de atendimento das variantes afetadas e as origens restantes do produto. Sem outra oferta/origem válida para uma variante `SUPPLIER_DIRECT`, somente essa variante deixa de ser comprável. Outras variantes continuam disponíveis conforme suas próprias regras. O produto permanece publicado se ainda cumprir a elegibilidade geral; se nenhuma origem comercial do produto for elegível, a Storefront bloqueia/retira a publicação e informa o motivo. `archived` é estado da Storefront e não substitui exclusão administrativa. Reativar publicação exige novo pedido para revisão sincronizada e conformidade vigente.

## 11. Idempotência, sincronização, erros e retentativas

### Outbox e trabalhador administrativo futuros

A Outbox administrativa contém somente comandos cujo sentido é Administrativo → Storefront: sincronização explícita de marcas/categorias, sincronização de produto/disponibilidade, solicitação/retirada de publicação e alterações/retiradas de ofertas ou vínculos. O Administrativo grava alteração do snapshot comercial e evento Outbox na mesma transação quando ambos se aplicam. Cada comando inclui UUID de operação, entidade de destino, metadados de sequência, tipo da ação, hash do snapshot quando aplicável, timestamps e estado de entrega; produto e revisão do snapshot são incluídos quando aplicáveis. `brand_sequence` é usada por marca, `category_sequence` por categoria e `product_sequence` por produto. Cada contador é independente, contíguo, começa em `1` e possui escopo `(source_system, source_id)` para sua entidade. `revision` do produto aumenta somente quando seu snapshot comercial muda; um comando operacional pode referenciar a revisão atual sem incrementá-la. Cada novo comando de produto recebe sequência mesmo quando a revisão permanece igual. Reservas, confirmações e liberações de estoque não são eventos dessa Outbox nem chamadas enviadas pelo trabalhador à Storefront.

Toda edição administrativa que altera dados comerciais do snapshot de produto gera nova `source.revision`. Cada comando de produto enviado à Storefront recebe, além disso, nova `product_sequence`, independentemente de alterar conteúdo. Comandos de marca e categoria recebem, respectivamente, `brand_sequence` e `category_sequence`, sem compartilhar nem alterar `product_sequence`. Publicação, retirada, atualização de disponibilidade e alterações operacionais de ofertas/vínculos de produto não geram revisão por si só; só a geram se também modificarem dados do snapshot. `availability_sync` atualiza apenas a projeção operacional e não altera `revision` ou `snapshot_sha256`. A ordem lógica é registrar uma edição e revisão quando o snapshot comercial muda, enfileirar essa sincronização se necessária e processar cada comando na sequência aplicável, com publicação declarando `expected_revision`. Uma edição posterior não pode ser aplicada ou registrada fora de ordem enquanto um comando anterior está sendo encaminhado ou reconciliado.

Para cada marca, categoria e produto, recomenda-se uma linha persistente de sequenciamento por tipo de entidade e identidade de origem (`source_system`, `source_id`), com contador, operação corrente, lease com vencimento e token de fencing. Cada comando aloca transacionalmente a próxima sequência do fluxo correspondente (`brand_sequence`, `category_sequence` ou `product_sequence`), iniciando em `1`. O trabalhador mantém a exclusividade lógica até receber resultado terminal ou reconciliar resposta ambígua. Nenhuma transação de banco fica aberta durante uma chamada HTTP. Uma edição recebida enquanto operação de produto está sendo encaminhada pode aguardar ou ser registrada como comando posterior, mas não pode alterar dados nem confirmar revisão fora de ordem. O trabalhador reivindica a operação mais antiga e renova a lease durante o processamento. A reivindicação e atualização do sequenciador usam transações curtas; nenhuma transação fica aberta durante a chamada HTTP. Os endpoints de edição respeitam a lease e não confirmam revisões fora de ordem.

Antes de encaminhar uma publicação, o trabalhador confirma que `expected_revision` coincide com a revisão administrativa mais recente no ponto sequenciado. Mantém a exclusividade lógica até receber resposta terminal da Storefront ou reconciliar uma resposta ambígua. Se uma edição mais nova já preceder o pedido, mantém o pedido explícito no histórico e o conclui como `stale_revision`, sem envio ou alteração automática da revisão esperada. Sincroniza a edição nova; publicar essa versão exige outra solicitação explícita.

Nenhum comando já atribuído a uma posição sequenciada pode ser coalescido ou descartado. Comandos de produto preservam sua posição em `product_sequence`; comandos explícitos de marca e categoria preservam suas posições em `brand_sequence` e `category_sequence`, independentes de `product_sequence`. Cada comando com posição atribuída deve ser processado, repetido com a mesma `Idempotency-Key`/sequência ou concluído com resultado terminal. Uma retirada posterior a publicação pendente vem depois dela; uma retirada anterior vem antes. Nova publicação declara a revisão atual. Uma otimização futura só pode agrupar edições antes da atribuição de posições sequenciais.

Se o trabalhador falhar, a lease vence e outro trabalhador pode reivindicar a operação com novo token de fencing. Antes de liberar sua posição ou avançar para sequência posterior, consulta o estado remoto por `operation_id` ou por `Idempotency-Key`. `GET /api/integrations/v1/operations/{operation_id}` é usado quando o ID é conhecido; `GET /api/integrations/v1/operations/by-idempotency-key` recebe a chave no cabeçalho quando a resposta original se perdeu antes de revelar o ID. Ambas as consultas usam Bearer M2M e `operations:read`, independentemente do escopo de execução original, e verificam que a operação pertence ao cliente M2M autenticado. Conhecer `operation_id` ou `Idempotency-Key` não concede acesso. `200` informa o estado conhecido; `404` significa somente que nenhum registro foi encontrado naquele instante e não prova que o comando não foi aceito nem autoriza liberar a sequência. Nesse caso, o Administrativo reenvia o comando original com o mesmo método, rota, payload, `Idempotency-Key` e sequência aplicável. Se o resultado remoto continuar ambíguo, não encaminha operações posteriores. Uma resposta `202` libera apenas o processo de execução do trabalhador, não a posição persistente da operação no fluxo sequenciado. A operação permanece no estado local `reconciliation_required` enquanto não houver confirmação confiável; `failed` descreve falha técnica de tentativa, não conclusão. Outro trabalhador pode retomá-la após falha/expiração da lease e reconciliar seu resultado sem manter transação aberta.

A identidade idempotente deve ser vinculada ao cliente `IntegrationClient` autenticado, usando sua identidade lógica estável, como `code`, e não a credencial individual. A unicidade é por cliente M2M e chave durante o período de retenção acordado; rotação, substituição ou renovação de credenciais não cria nova identidade lógica nem permite duplicar operações. A duração da retenção e a canonicalização do fingerprint permanecem pendentes.

A Storefront deve implementar deduplicação concorrente como requisito futuro: persistir atomicamente identidade lógica do cliente, chave idempotente, fingerprint, operação e reserva da sequência. Mesma chave e fingerprint retornam a operação existente ou seu resultado original; mesma chave com fingerprint diferente retorna `409`. Sem registro prévio, o comando só pode ser aceito uma vez, respeitando a sequência; requisições concorrentes com a mesma identidade não podem executar o comando duas vezes. Retry idempotente não cria outra reserva nem avança novamente `last_received_sequence`. Na Storefront, esse cursor avança uma única vez na aceitação; `last_completed_sequence` avança somente após resultado terminal confirmado. Operação pendente mantém a sequência reservada e bloqueia comandos posteriores até conclusão/reconciliação. Essa garantia é requisito de implementação futura, não funcionalidade atualmente disponível.

Para Render, recomenda-se serviço de background/worker persistente ou job agendado adequado à implantação. Não depender de tarefa em memória do servidor web nem manter requisição HTTP aberta durante todo o processamento. Tipo de serviço, custo e limites do plano Render ainda precisam ser confirmados.

O painel consulta endpoint administrativo de status ou atualiza a tela por polling moderado. O POST do usuário responde rapidamente com `202` e identificador da operação; o cliente consulta o estado até terminal ou mostra “em processamento”. Não é necessário WebSocket para a primeira versão.

### Operações de estoque iniciadas pela Storefront

Reserva, confirmação/consumo e liberação são chamadas Storefront → administrativo, no mesmo prefixo `/api/integrations/v1/`. O Administrativo autentica uma credencial M2M Bearer própria da Storefront, valida os IDs externos e executa cada transição de estoque idempotentemente e em transação no próprio banco. Repetir o mesmo `Idempotency-Key` com o mesmo conteúdo retorna o resultado original; a mesma chave com conteúdo diferente retorna conflito. A confirmação só pode consumir uma reserva existente e válida; a liberação repetida não altera novamente o saldo.

O caminho preferencial é síncrono com timeout curto: o Administrativo retorna `reserved` ou `rejected` depois de efetivar a transação. Se a duração exigir execução assíncrona, o Administrativo persiste uma operação local e responde `202` com `operation_id`; a Storefront consulta endpoint de status do Administrativo ou repete a requisição com o mesmo `Idempotency-Key` até obter resultado terminal. O Administrativo não chama a Storefront para completar a reserva. Eventos de reserva não entram na Outbox administrativa de integração de catálogo. A reconciliação trata timeouts consultando com o mesmo cabeçalho e comparando reservas/pedidos; divergências permanecem visíveis para correção auditada.

O administrativo deve manter registro de sincronização com identidade de origem, ID Storefront, revisão/hash, tipo da operação, estado, contagem de tentativas, timestamps, status HTTP, request/operation IDs, código de erro e mensagem sanitizada. Essa estrutura ainda não existe.

Estados propostos para sincronização administrativa → Storefront: `not_requested`, `pending`, `syncing` e `synced`. `pending` significa operação aceita e ainda em processamento na Storefront. `failed` identifica falha de uma tentativa técnica e não conclusão da operação; se o resultado remoto for desconhecido, o estado local do Administrativo é `reconciliation_required`, a sequência permanece reservada e comandos posteriores ficam bloqueados. `blocked` e `awaiting_compliance` são resultados terminais de negócio informados pela Storefront e consomem a sequência. Publicação, retirada, atualizações de oferta/vínculo e disponibilidade mantêm operações/resultados próprios; não sobrecarregam o estado de sincronização do cadastro.

- Toda operação mutável, inclusive `PUT`, `POST` e `DELETE` de catálogo, publicação, disponibilidade, reserva, confirmação e liberação, exige `Idempotency-Key` no cabeçalho. Reutilizar a chave nas tentativas da mesma operação; não duplicá-la no JSON, query string ou caminho. Consultas `GET` não exigem chave por serem leituras, exceto a consulta `by-idempotency-key`, que recebe a chave no cabeçalho como critério.
- Cada receptor associa a chave ao cliente M2M lógico autenticado (`IntegrationClient`, por identidade estável como `code`), não à credencial em rotação. A unicidade é por cliente e chave durante a retenção acordada. Persistir fingerprint do conteúdo semântico do comando, revisão quando aplicável, sequência, estado e resultado. URLs assinadas, tokens e prazos de expiração de transferência são voláteis: não alteram a identidade semântica nem o fingerprint. Metadados estáveis do arquivo, como ID externo, SHA-256 e tamanho esperado, preservam sua identidade. Mesma chave e mesmo fingerprint reproduzem operação/resultado; mesma chave com fingerprint diferente conflita. Timeout seguido de retry não deve criar outro comando. Detalhes de retenção, canonicalização do fingerprint e canonicalização do snapshot permanecem pendentes. Renovar autorização temporária de imagem não altera a chave nem o `snapshot_sha256`.
- Falhas de rede e indisponibilidade da Storefront (DNS, conexão recusada, timeout, `408`, `429`, `5xx`) mantêm o evento pendente e são retentadas com backoff exponencial limitado, jitter, respeito a `Retry-After` e deadline máximo por tentativa.
- A repetição usa o mesmo cabeçalho `Idempotency-Key`, sequência e snapshot/hash da revisão. Resposta perdida após commit é resolvida consultando status ou repetindo de modo idempotente.
- Não retentar automaticamente erros de validação/autorização (`4xx`, exceto `408`/`429`); exibir campos e códigos de erro acionáveis no painel.
- Em timeout após envio, consultar operação/vínculo ou repetir com a mesma chave; nunca criar um novo ID externo para “resolver” a incerteza.
- Erros de conformidade devem resultar em resposta estruturada e status explícito. A correção da conformidade pode exigir fluxo na Storefront; retentativa de catálogo sem essa mudança não deve mascarar o bloqueio.
- Registrar payload/hash suficiente para auditoria sem armazenar segredos ou dados desnecessários. Definir retenção e acesso aos logs.
- Uma edição que altera o snapshot enquanto há operação pendente produz nova `source.revision` e comando sequenciado posterior. Nenhum comando já atribuído a uma posição sequenciada é coalescido ou descartado: o trabalhador processa, repete ou conclui cada um por resultado terminal. Comandos de produto preservam `product_sequence`; as posições de marca e categoria são preservadas por `brand_sequence` e `category_sequence`, respectivamente. Uma otimização futura só pode agrupar edições antes de atribuir posições. Publicação é encaminhada somente se `expected_revision` ainda corresponde à versão administrativa mais recente. A Storefront valida essa revisão atomicamente contra a última que conhece. Revisão antiga termina como `stale_revision` e nunca publica dados desatualizados.
- Em falha técnica de tentativa ou esgotamento de tentativas sem confirmação remota, marcar a tentativa como `failed` e a operação local como `reconciliation_required`; manter evento e diagnóstico para inspeção/reprocessamento autorizado e mostrar no painel última tentativa, causa e ação recomendada. Enquanto o resultado remoto for desconhecido, manter a operação em reconciliação, reservar a sequência e bloquear comandos posteriores. Não converter a falha técnica em resultado terminal, liberar sequência, descartar silenciosamente ou retentar em loop infinito. `blocked` e `awaiting_compliance` são resultados terminais de negócio informados pela Storefront e consomem sequência.
- Retentativa técnica de falha transitória ou resultado ambíguo reutiliza a mesma operação, chave e sequência. Após resultado terminal de negócio, como `blocked` ou `awaiting_compliance`, uma nova tentativa explícita cria nova operação e recebe nova sequência; se o conteúdo for corrigido, a revisão também muda somente quando o snapshot for alterado.
- O painel obtém resultado via consulta de status administrativo associada ao `operation_id`; estados pendentes não devem ser apresentados como sucesso. A rota de status administrativa também é futura.

Envelope de erro recomendado:

```json
{
  "error": {
    "code": "supplier_compliance_required",
    "message": "A publicação depende de origem comercial elegível.",
    "retryable": false,
    "details": [{"field": "supplier_origin", "reason": "missing"}]
  },
  "request_id": "uuid-de-rastreio"
}
```

O envelope é comum às respostas de erro M2M e mantém `error.code`, `error.message`, `error.retryable`, `error.details` e `request_id`. Os status HTTP propostos são:

| HTTP | Uso |
|---|---|
| `400` | JSON/cabeçalho malformado ou `Idempotency-Key` ausente/inválido. |
| `401` | Credencial Bearer ausente, inválida, expirada ou revogada. |
| `403` | Credencial válida sem o escopo exigido pela operação. |
| `404` | Recurso ou operação inexistente. Na consulta por `Idempotency-Key`, significa apenas que nenhum registro foi localizado naquele instante; não prova que o comando não foi aceito nem autoriza liberar a sequência. O Administrativo deve reenviar o comando original com o mesmo método, rota, payload semântico, `Idempotency-Key` e sequência, protegido pela deduplicação atômica exigida do receptor. |
| `409` | Conflito de idempotência, revisão, sequência, operação pendente ou estado concorrente. |
| `422` | Requisição bem formada, mas inválida para as regras de domínio; inclui snapshot/hash divergente ou referência externa não mapeada. |
| `503` | Indisponibilidade transitória do serviço receptor ou dependência necessária; indicar retentativa segura quando aplicável. |

Sucesso síncrono usa `200`/`201` conforme a operação; aceite assíncrono usa `202`. Erros de autenticação e autorização não reservam sequência. Erros `409` e `422` seguem a regra de sequência da operação: falhas anteriores à aceitação não avançam a sequência; resultados terminais aceitos consomem-na conforme descrito na seção 10.

## 12. Conformidade obrigatória de fornecedores na Storefront

As regras 1–11 abaixo descrevem a elegibilidade geral do produto exigida atualmente pelo serviço de publicação e pelo filtro público da Storefront. Essa elegibilidade permite que o produto permaneça publicado, mas não garante que cada variante seja comprável. As regras posteriores sobre variantes são propostas futuras e ainda não estão implementadas.

1. Deve existir ao menos um vínculo ativo `ProductSupplier` entre o produto Storefront e uma origem comercial que satisfaça todas as regras abaixo.
2. O fornecedor associado deve ter `status="approved"`; fornecedores pendentes, em análise, suspensos ou rejeitados não habilitam publicação.
3. Para a origem, deve haver avaliação (`ComplianceReview`) com status aprovado, revisor identificado e data de decisão registrada.
4. A avaliação não pode estar vencida (`valid_until` ausente ou não anterior ao instante atual).
5. A avaliação deve possuir ao menos uma evidência.
6. Todas as evidências dessa avaliação devem estar `verified`, com usuário verificador e timestamp presentes. Uma evidência pendente/rejeitada ou sem trilha de verificação impede elegibilidade.
7. A Storefront precisa associar cada vínculo de fornecedor externo ao fornecedor local. Usa o cliente M2M autenticado como origem e o ID externo persistente do fornecedor; essa associação não é definida por `source_system` ou UUID local enviados no corpo. A Storefront valida o mapeamento armazenado para o cliente e o vínculo indicado.
8. Se ainda não houver vínculo, a Storefront procura uma associação previamente aprovada/registrada entre origem externa e fornecedor local. Se não existir ou houver ambiguidade, responde `blocked` com `supplier_mapping_required`; não cria fornecedor aprovado automaticamente com base em nome, CNPJ ou payload. Um fluxo administrativo autorizado na Storefront deve resolver a correspondência e devolver/registrar o UUID local.
9. Depois de resolver o fornecedor, a Storefront cria/atualiza somente a relação comercial de produto com fornecedor (`ProductSupplier`) e referências/ofertas de variante, mediante autorização e validação do operador/contrato. A identidade do fornecedor e as ofertas não são evidência de conformidade.
10. A sincronização nunca cria nem altera `Supplier.status` para `approved`, nunca cria/decide `ComplianceReview` e nunca cria, aprova ou verifica `ComplianceEvidence`. Fornecedor aprovado, revisão válida e evidências auditadas devem existir por processo próprio da Storefront.
11. As condições são verificadas na solicitação de publicação e nos filtros do catálogo público. Uma sincronização de cadastro não executa esse processo nem altera os estados de conformidade.

### Elegibilidade de atendimento por variante — proposta

12. **Elegibilidade geral do produto:** continua exigindo pelo menos uma origem comercial elegível conforme as regras 1–11. A retirada de uma oferta ou vínculo leva a Storefront a reavaliar as origens restantes. O produto pode permanecer publicado se ainda tiver uma origem geral elegível; se não tiver, a Storefront bloqueia ou retira a publicação.
13. **Variante `SUPPLIER_DIRECT`:** só é comprável se possuir ao menos uma oferta ativa vinculada à própria variante e a uma origem comercial válida, além de disponibilidade confirmada e vigente segundo a seção 7. A retirada da última oferta/origem válida dessa variante torna somente essa variante não comprável. Outras variantes e o estado publicado do produto não são automaticamente afetados quando ainda forem elegíveis.
14. **Variante `OWN_STOCK`:** só pode concluir compra se estiver ativa e disponível e se a reserva de estoque próprio tiver sido confirmada pelo administrativo. A disponibilidade sincronizada não garante saldo e não substitui a reserva.
15. Uma oferta retirada não torna indisponíveis as demais ofertas/variantes. A Storefront recalcula elegibilidade de atendimento das variantes afetadas e do produto como um todo após cada retirada parcial. A implementação atual não mantém oferta por variante na Storefront nem essa avaliação diferenciada; será necessário desenvolvê-la.

Implicação: o sistema administrativo pode cadastrar e preparar um produto em rascunho, mas a operação de publicar deve informar claramente bloqueios de conformidade. Antes de construir integração, é necessário definir quem cria/gerencia a origem comercial e como se associa o produto administrativo ao fornecedor aprovado na Storefront. Documentos e evidências não devem ser enviados como prova “aprovada” pelo sistema administrativo; revisão/verificação precisa ocorrer no processo governado pela Storefront.

## 13. Estados: administração versus publicação

Manter três dimensões separadas:

| Dimensão | Valores propostos/atuais | Significado |
|---|---|---|
| Estado administrativo Khoda | Proposta: `draft`, `ready` ou `archived`; hoje o modelo possui apenas `is_active` | Controle de edição e intenção do administrador. `draft` não é enviado como produto público; `ready` indica pedido de publicação, não sucesso. Ainda precisa ser implementado e definido. |
| Estado de publicação Storefront | Estados de catálogo atuais: `draft`, `under_review`, `published`, `archived`; estados de resultado da integração propostos: `awaiting_compliance`, `blocked`, `published`, `unpublished` | Mantido pela Storefront. `awaiting_compliance` e `blocked` são resultados da solicitação de publicação/integração, não novos valores já implementados no campo `Product.status`. `published` exige publicação confirmada e elegibilidade pública; `unpublished` indica retirada confirmada. |
| Estado de sincronização | Proposta: `not_requested`, `pending`, `syncing`, `synced`; `failed` identifica falha de tentativa técnica | Resultado do transporte e aplicação do snapshot de cadastro. Uma falha técnica não encerra a operação; quando o resultado remoto é desconhecido, ela fica localmente em `reconciliation_required`. Não determina nem solicita publicação. Retirada possui status próprio de operação; não sobrecarregar sincronização do cadastro. |

`is_active` do administrativo hoje ativa/desativa o cadastro e suas variantes em algumas operações. Não o interpretar como `published`. A proposta recomendada é usar ação explícita “Solicitar publicação” e “Retirar da loja”, com confirmação do estado retornado pela Storefront. A semântica final de arquivamento administrativo e desativação de variantes permanece pendente.

## 14. Fluxo ponta a ponta proposto

1. Administrador cria ou edita produto no estado administrativo de rascunho; nada é enviado à Storefront até uma ação explícita.
2. O painel resolve marca/categoria por IDs persistentes, normaliza tamanhos, define todas as variantes com preço positivo explícito e associa fornecedor/ofertas e modo de atendimento.
3. Administrador envia fotografias; o backend valida e grava em object storage administrativo, preservando ordem, principal e texto alternativo.
4. A prévia administrativa renderiza os dados sem sincronizar nem publicar.
5. A ação **Sincronizar cadastro** grava o snapshot e gera nova revisão somente se o conteúdo canônico tiver mudado; a operação recebe sua própria `product_sequence` e evento Outbox. O trabalhador envia o snapshot canônico e um envelope separado com autorizações temporárias de transferência. A Storefront importa e valida as imagens, aplica o cadastro e associa as origens. Mesmo bem-sucedida, a sincronização nunca publica.
6. A Storefront resolve `source_supplier_id` com vínculo local aprovado/pré-configurado. Sem mapeamento único, o cadastro pode ficar sincronizado, mas publicação fica bloqueada aguardando associação local. Sincronização não concede aprovação nem cria revisão/evidência.
7. O painel mostra `synced` separadamente de qualquer estado público e consulta o resultado por ID de operação; falhas podem ser retentadas pelo trabalhador.
8. A ação **Solicitar publicação** cria operação independente e declara `expected_revision`. O administrativo serializa operações do produto e encaminha a solicitação somente se essa ainda for a revisão administrativa mais recente. A Storefront valida atomicamente a revisão contra a última que conhece.
9. Se faltar elegibilidade geral ou conformidade, a resposta é `awaiting_compliance` ou `blocked`, com motivo acionável, e o produto não fica público. Se elegível, a Storefront confirma `published`; só então o painel exibe publicação confirmada.
10. A disponibilidade é atualizada por `availability_sync`, separada do snapshot. O comando recebe nova `product_sequence`, atualiza a projeção operacional e não incrementa `revision` nem altera `snapshot_sha256`. Para `OWN_STOCK`, transmite somente o estado efetivo calculado, sem quantidades físicas; para `SUPPLIER_DIRECT`, transmite a confirmação individual por oferta e a Storefront agrega as ofertas elegíveis. `unknown` não é comprável; para concluir compra `OWN_STOCK`, continua necessária reserva confirmada pelo administrativo.
11. Edições de cadastro são sincronizações novas, sem publicação implícita. Se necessário, o administrador solicita novamente publicação como ação separada.
12. Antes de concluir compra com `OWN_STOCK`, a Storefront chama o administrativo para reservar idempotentemente todas as quantidades e aguarda confirmação. Disponibilidade sincronizada não garante saldo. Rejeição/timeout impede a conclusão e aciona liberação de reservas parciais quando necessário; chamadas permanecem no sentido Storefront → administrativo.
13. Uma oferta ou vínculo fornecedor-produto pode ser retirado em operação administrativo → Storefront. A Storefront reavalia as variantes afetadas e origens restantes; só a variante sem oferta válida fica não comprável. O produto só perde publicação se deixar de cumprir a elegibilidade geral. A ação **Retirar publicação** é comando separado que retira o produto inteiro.
14. O painel consulta status de operações administrativas → Storefront. O trabalhador processa-as em ordem por produto e não descarta comandos explícitos. Para reserva assíncrona, a Storefront consulta o estado no administrativo; falha definitiva ou esgotamento é exibido para correção/intervenção.

## 15. Decisões pendentes e recomendação

| Decisão pendente | Recomendação para implementação |
|---|---|
| API Storefront síncrona ou assíncrona | Resposta síncrona para validação/aceite simples; `202` com `operation_id` para ingestão de imagens ou trabalho prolongado. Sempre manter consulta de status. |
| Armazenamento de imagens compartilhado ou cópia | Bucket externo no administrativo, Storefront copia imagens para armazenamento sob sua governança; transferir por URL assinada temporária autenticada, renovar se expirar e conferir checksum. |
| Política de mapeamento de categoria inativa | A Storefront respeita `is_active` recebido e nunca reativa categorias automaticamente. Categorias inativas preservam identidade e histórico, mas não são elegíveis para publicação de produtos; a regra também considera ancestrais inativos. Reativação exige sincronização explícita com a próxima `category_sequence`. A publicação do produto continua dependendo de decisão própria da Storefront. |
| Correspondência de tamanhos | Normalizar tamanhos existentes para sistema/valor (`BR`, `US`, `EU`, `UK`); colocar valores ambíguos em revisão manual, sem conversão inferida. |
| Correspondência do fornecedor entre sistemas | Criar vínculo explícito entre origem derivada do cliente M2M + ID externo persistente do fornecedor e UUID de `Supplier` local na Storefront, resolvido por operador/processo autorizado. Rejeitar associação ausente/ambígua; não fazer match automático por nome/documento. |
| Origem comercial e conformidade | Manter aprovação e evidências dentro da Storefront. A sincronização pode transportar relação comercial/ofertas, mas jamais aprovar fornecedor, criar revisão ou evidência. |
| Produto com múltiplas origens e modos de atendimento | Permitir várias associações de origem; publicação exige ao menos uma origem elegível. O modelo administrativo atual tem modo na variante, não por oferta; manter um único modo por variante inicialmente e avaliar normalização por oferta se fornecedores distintos exigirem modos diferentes. |
| Disponibilidade de envio direto | Adotar inicialmente `unknown` até confirmação confiável do fornecedor; desconhecido não fica disponível para compra. Definir SLA/validade da confirmação antes de permitir `in_stock` ou `available_on_request`. |
| Visibilidade do produto sem variantes compráveis | Recomendação inicial: se a elegibilidade geral de publicação continuar atendida, manter o produto visível, marcá-lo claramente como indisponível e ocultar/desativar ações de compra. Validar essa experiência com a equipe de UX; publicação do produto e compra de variantes são estados separados. |
| Promoções agendadas | Primeira versão sincroniza somente preço efetivo atual e preço anterior; adicionar janela `starts_at`/`ends_at` nos dois lados antes de suportar calendário promocional. |
| Semântica de estado administrativo | Introduzir estado/ação explícita de rascunho, solicitação e retirada; preservar `is_active` com significado de atividade do cadastro até migração aprovada. |
| Variante removida/inativa | Snapshot completo marca `is_active=false` ou omite com semântica formal de remoção; recomenda-se tombstone explícito por ID para preservar vínculo e histórico. |
| Serviço de worker no Render | Confirmar plano e tipo de serviço Render; recomendação é worker/background service separado, com Outbox persistida e polling/consulta do painel. Não depender do ciclo de vida de requisição web. |
| Limites para fotografias | Aprovar formatos, bytes, dimensões, número de imagens, tempo de URL assinada e limites de download. Começar com allowlist de JPEG/PNG/WebP e quotas conservadoras configuráveis. |
| Frequência de sincronização de estoque | Enfileirar mudanças de disponibilidade e definir SLA de atualização; separar canal de disponibilidade caso volume/frequência exijam. |
| Escopos concretos no receptor Administrativo | Definir os identificadores de escopo da credencial Storefront que o Administrativo autentica para reserva, confirmação e liberação. São independentes de `catalog:sync`, `catalog:publish` e `availability:sync`, que são escopos aceitos pela Storefront. |
| Sequenciamento de marca/categoria | Usar `brand_sequence` e `category_sequence`, independentes de `product_sequence`, contíguas, com início em `1` e escopo por entidade de origem (`source_system`, `source_id`). A Outbox persiste a sequência atribuída; retentativas reutilizam a mesma chave e o mesmo número. |
| Exclusão de categoria sincronizada | Impedir exclusão física após persistência do primeiro comando na Outbox, retornando `409 Conflict`. Permitir desativação por `is_active=false`, com nova `category_sequence`, preservando identidade externa e histórico. |
| Versão e forma da canonicalização do snapshot | Definida como `khoda-product-snapshot-v1`, identificada por `snapshot_hash_version`. Regras normativas na seção 6. A representação decimal textual de cada campo ainda deve ser padronizada e validada pelos schemas. |
| Contrato de reserva e pedido | Definir TTL, limites, chave no cabeçalho `Idempotency-Key`, confirmação/consumo, liberação e reconciliação para `OWN_STOCK`. A Storefront chama o Administrativo, que mantém o saldo autoritativo e processa transacionalmente. Se houver `202`, consulta/reconciliação ocorre Storefront → Administrativo. |
| Retenção de imagens e logs | Definir prazos, política de exclusão e dados de auditoria antes de produção; manter trilha de publicação sem armazenar segredos. |

## 16. Critérios de aceite do contrato na futura implementação

- Repetir a mesma operação, identidade e sequência não cria duplicatas e retorna `pending` ou o resultado original. Um novo comando sobre a mesma revisão recebe nova sequência sem duplicar conteúdo.
- Revisões antigas não sobrescrevem dados mais novos.
- IDs externos associam produtos, variantes, marcas e categorias mesmo se nome, slug ou SKU mudarem.
- Fornecedor externo e vínculo produto-fornecedor/ofertas por variante são sincronizados com identidade de origem, finalidade explícita (`replenishment` para aquisição/reposição ou `direct_fulfillment` para atendimento direto) e mapeamento explícito para UUID local da Storefront. Ofertas de reposição não são tratadas como ofertas de atendimento ao consumidor.
- Associação ausente ou ambígua de fornecedor local bloqueia publicação; sincronização não cria fornecedor aprovado, aprovação, revisão de conformidade nem evidência.
- A elegibilidade geral do produto exige ao menos uma origem comercial elegível. A elegibilidade de compra é calculada separadamente para cada variante.
- Variante `SUPPLIER_DIRECT` só é comprável se ao menos uma oferta `direct_fulfillment` ativa vinculada à variante tiver origem comercial elegível e confirmação individual `status="available"` vigente, com `checked_at`, `valid_until` e `source_reference_id` quando fornecido pela origem. Oferta sem confirmação válida não contribui para `in_stock`. O estado agregado não substitui a referência à oferta e à confirmação escolhidas para atendimento, que devem ser preservadas no carrinho/pedido. A confirmação de disponibilidade não confirma o atendimento; sem integração confiável com fornecedores, a compra não pode ser concluída.
- Variante `OWN_STOCK` só conclui compra após reserva confirmada pelo administrativo; disponibilidade publicada/sincronizada não garante saldo.
- Retirar oferta/origem torna não comprável apenas a variante sem alternativa válida. O produto permanece publicado enquanto atender à elegibilidade geral; se não houver origem geral elegível, a Storefront bloqueia/retira o produto.
- As operações de sincronização de cadastro, solicitação de publicação e retirada são independentes; sincronizar cadastro nunca publica.
- O snapshot de produto não contém disponibilidade de variantes nem confirmações de ofertas. `availability_sync` atualiza somente a projeção operacional da Storefront, recebe `product_sequence` nova e não altera `revision` ou `snapshot_sha256`. Para `OWN_STOCK`, só transmite o estado efetivo; para `SUPPLIER_DIRECT`, inclui identidade da variante/oferta e confirmação individual. Alterações de identidade, vínculo, finalidade ou atributos estáveis de ofertas continuam no snapshot e geram revisão/hash novos.
- Comandos de produto Administrativo → Storefront usam `product_sequence` monotônica por produto, separada de `source.revision`. Comandos de marca e categoria usam `brand_sequence` e `category_sequence`, respectivamente, com cursores independentes por entidade de origem. A Storefront deverá persistir e validar atomicamente os três contadores: replay com a mesma identidade idempotente retorna o resultado original, sequência antiga inédita retorna `stale_sequence` e lacuna retorna `sequence_gap`. Reservas Storefront → Administrativo usam protocolo separado.
- `revision` só muda quando dados pertencentes ao snapshot são alterados. Cada comando de produto de publicação, retirada, disponibilidade ou alteração operacional de oferta/vínculo recebe nova `product_sequence`, mas só muda `revision` se também alterar o snapshot. Comandos de marca e categoria seguem `brand_sequence` e `category_sequence`, respectivamente.
- Para `202`, a sequência recebida fica reservada e registrada como pendente; comandos posteriores aguardam. Repetição com mesma identidade e sequência retorna estado pendente ou resultado original. Ao concluir, a Storefront registra o resultado e avança a última sequência concluída atomicamente. `blocked` e `awaiting_compliance` consomem a sequência; nova tentativa explícita usa nova operação e sequência. Rejeições anteriores à aceitação não avançam a sequência. Após falha do trabalhador, a operação pendente é reconciliada antes da liberação da posição, sem transação de banco aberta durante processamento externo.
- O painel diferencia sincronizado, aguardando conformidade, publicado e bloqueado e mostra código/motivo e identificador consultável da operação.
- Produto em rascunho nunca aparece na vitrine pública.
- Estado administrativo, estado Storefront e estado de sincronização são apresentados separadamente.
- Nenhum produto aparece como publicado antes de confirmação da Storefront e satisfação das condições de elegibilidade pública.
- Solicitação de publicação contém `expected_revision`; é rejeitada se essa revisão não estiver sincronizada ou tiver sido superada, sem publicar snapshot antigo.
- Produtos sem conformidade obrigatória retornam bloqueio claro e não recebem aprovação automática.
- Manifesto estável de imagens, incluindo ID externo, SHA-256 e `size_bytes`, compõe o snapshot/hash e preserva a identidade do arquivo. URLs assinadas, tokens e prazos de expiração ficam fora do snapshot, do hash e da identidade semântica/fingerprint do comando; podem ser renovados com a mesma `Idempotency-Key` e `product_sequence`, sem criar revisão ou conflito. `size_bytes` é comparado com os bytes efetivamente recebidos.
- Transferência de imagem usa URL temporária autenticada, renovável e limitada; valida bytes, tipo real, tamanho, dimensões e checksum, evita SSRF/URLs arbitrárias e é idempotente em retentativas. Falha parcial não deixa snapshot marcado como concluído.
- Imagens não são gravadas no GitHub nem embutidas no snapshot JSON; ordem e imagem principal são preservadas e a Storefront passa a usar armazenamento sob sua governança. Publicação exige ao menos uma imagem válida e uma principal válida; a recomendação é exatamente uma imagem principal.
- Toda variante publicada tem preço positivo explícito; ausência não recorre a `base_price`. Promoção representa apenas preço atual e original, sem agendamento.
- `in_stock`, `out_of_stock`, `available_on_request` e `unknown` têm semântica definida; desconhecido não autoriza compra, quantidade física não é exposta e seleção/carrinho/checkout revalidam disponibilidade no servidor.
- Para `OWN_STOCK`, conclusão de compra espera reserva confirmada pelo administrativo; saldo sincronizado não garante reserva. Reserva, confirmação, repetição, expiração e liberação são idempotentes e falhas impedem conclusão.
- Retirar oferta/vínculo fornecedor-produto não equivale à retirada total do produto; a Storefront reavalia origens remanescentes e mantém publicação apenas se ainda houver origem elegível.
- Preços inválidos, tamanho ambíguo, SKU conflitante e categoria/marca/fornecedor local não resolvido geram erro acionável, sem transformação silenciosa.
- Outbox e worker administrativos processam somente chamadas Administrativo → Storefront. Comandos de produto são serializados e ordenados por produto; comandos explícitos de marca e categoria utilizam `brand_sequence` e `category_sequence`, com cursores independentes por entidade de origem. O processamento não mantém requisição web aberta e não inclui reserva/confirmar/liberar estoque.
- Reserva, confirmação e liberação são chamadas Storefront → administrativo, idempotentes e transacionais no banco administrativo. Processamento assíncrono, se usado, é consultado/reconciliado pela Storefront no administrativo, sem chamada de retorno que inverta a direção.
- Edições que alteram o snapshot e comandos de produto usam o sequenciador persistente por produto compartilhado com o trabalhador; a revisão só muda para alterações de conteúdo, enquanto cada comando de produto recebe nova `product_sequence`. Comandos explícitos de marca e categoria usam `brand_sequence` e `category_sequence`, respectivamente, com cursores independentes por entidade de origem e início em `1`. A publicação declara a revisão atual; a Storefront compara atomicamente `expected_revision` com a última revisão sincronizada. Revisões ultrapassadas retornam `stale_revision` e nunca são publicadas. O sequenciamento de produto usa lease recuperável e não mantém transação aberta durante chamadas HTTP; após falha do trabalhador, o próximo reconcilia a operação pendente antes de avançar. Pedidos explícitos de publicação e retirada mantêm sua ordem e não são descartados.
- Nenhum comando com posição sequenciada atribuída é coalescido ou descartado. Comandos de produto mantêm seu `product_sequence`; comandos de marca e categoria mantêm suas posições em `brand_sequence` e `category_sequence`. Cada comando é processado, repetido com a mesma identidade/sequência ou concluído com resultado terminal. Agrupamento futuro de edições só ocorre antes da atribuição de sequências.
- Falhas transitórias, indisponibilidade da Storefront, repetição, atualizações concorrentes e esgotamento das tentativas têm estados e tratamento consultáveis pelo painel.
- Timeout, repetição, throttling e indisponibilidade Storefront são recuperáveis sem duplicar registros.
- Retirada da vitrine preserva dados e referências necessários para pedidos e auditoria.

## 17. Referências de implementação observadas

### Administrativo (`loja-inteligente`)

- `app/modules/products/models.py`, `schemas.py`, `routes.py`
- `app/modules/categories/`
- `app/modules/inventory/`
- `app/modules/suppliers/`
- `app/modules/authentication/`
- `docs/04-arquitetura.md`, `docs/05-modelagem-banco.md`

### Storefront (`khoda-storefront`)

- `app/modules/catalog/models.py`
- `app/modules/catalog/services.py`
- `app/modules/catalog/storefront.py`
- `app/modules/supplier_compliance/models.py`
- `app/main.py`
- `docs/05-modelagem-banco.md`

## 18. Controle do documento

- Documento: `07-arquitetura-integracao-storefront.md`
- Projeto: Khoda — sistema administrativo e Khoda Storefront.
- Versão: 1.0.
- Situação: proposta de contrato; pendente validação pelos dois projetos.
