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
| Produto ID | `products.id` inteiro | `products.id` UUID | `source.system="khoda-admin"` e `source.product_id` string; Storefront mantém seu UUID próprio e vínculo único com o ID externo. |
| Nome | `Product.name` | `Product.name` | `product.name`; obrigatório e aparado. |
| Slug | Não há campo no modelo administrativo | `Product.slug` único | A Storefront gera slug localmente, salvo decisão futura de sincronização. Slug não é chave de identidade. |
| Descrição curta | Não há campo separado | `short_description` até 280 caracteres | Opcional no contrato; pode ser derivada manualmente da descrição apenas se o administrador fornecer/confirmar, sem truncamento silencioso. |
| Descrição | `Product.description` | `Product.description` | `product.description`; texto validado conforme limites acordados. |
| Marca | `Brand` com ID inteiro persistente, `name`, `slug`, `is_active`; `Product.brand_id` opcional. O campo textual legado `Product.brand` é preservado e não é associado automaticamente. | `Brand` com UUID, `name`, `slug`, `is_active` | Enviar o ID administrativo como identidade externa e manter o UUID local da Storefront separado. A associação do texto legado ao novo `brand_id` exige validação administrativa; não inferir vínculo por nome durante a sincronização. |
| Categoria | `Product.category_id` para categoria hierárquica numérica | `Category` com UUID, `parent_id`, `name`, `slug`, `description`, `is_active` | Enviar ID externo estável e nome/caminho. Não usar nome ou slug como identidade. Resolver/criar categorias na Storefront conforme política acordada. |
| Variante ID | `ProductVariant.id` inteiro | `ProductVariant.id` UUID | Identidade composta por sistema de origem e ID externo da variante; SKU é atributo comercial, não chave de sincronização. |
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
{"system": "khoda-admin", "id": "product:123"}
```

Regras:

1. O par `(source_system, source_id)` deve ser único na Storefront para produtos, marcas, categorias e variantes.
2. A Storefront gera e mantém seus próprios UUIDs; o ID administrativo não deve ocupar a chave primária local.
3. O administrativo registra o UUID/ID de destino devolvido pela Storefront, quando houver, para consulta e reconciliação. O vínculo externo na Storefront continua sendo a referência canônica da idempotência.
4. SKU, nome, slug, caminho de imagem e posição na galeria são atributos mutáveis e não servem como chaves de identidade.
5. Se o administrativo não tem ID estável de marca, esse ponto deve ser resolvido antes da sincronização de marcas. Criar um identificador local permanente para cada marca é a recomendação, em vez de recalcular identidade por nome.
6. Exclusões não devem apagar os vínculos nem reciclar IDs; usar retirada de publicação/tombstone com histórico.

## 6. Payload JSON proposto

Versão inicial sugerida: `schema_version: "1.0"`. Valores monetários trafegam como strings decimais para evitar arredondamento binário. Datas usam RFC 3339 em UTC. O payload de produto é um snapshot completo (substituição do estado sincronizado), para que remoção de uma variante/imagem também seja explícita. Disponibilidade e confirmações de oferta são dados operacionais separados e não fazem parte desse snapshot.

```json
{
  "schema_version": "1.0",
  "operation": "catalog_sync",
  "idempotency_key": "khoda-admin:product:123:revision:8",
  "product_sequence": 108,
  "snapshot_sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "source": {
    "system": "khoda-admin",
    "product_id": "123",
    "revision": 8,
    "updated_at": "2026-11-11T15:30:00Z"
  },
  "product": {
    "name": "Tênis Exemplo",
    "short_description": "Descrição curta revisada",
    "description": "Descrição completa do produto.",
    "brand": {"source_id": "brand:khoda-01", "name": "Marca Exemplo"},
    "category": {
      "source_id": "category:42",
      "name": "Tênis",
      "parent_source_id": "category:4"
    },
    "supplier_relationships": [
      {
        "source_id": "product-supplier:123:77",
        "supplier": {
          "source_system": "khoda-admin",
          "source_id": "supplier:77",
          "storefront_supplier_id": "uuid-do-fornecedor-local"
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
  "idempotency_key": "khoda-admin:product:123:availability:109",
  "product_sequence": 109,
  "source": {
    "system": "khoda-admin",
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

Para `OWN_STOCK`, `availability` contém somente o estado efetivo calculado pelo administrativo; não transmite quantidades físicas. Para `SUPPLIER_DIRECT`, o comando envia as confirmações individuais das ofertas, e a Storefront calcula a disponibilidade agregada a partir das ofertas elegíveis. `source.revision` identifica a versão do snapshot que contém as identidades estáveis de produto, variante e oferta; não indica que a disponibilidade alterou essa revisão. O comando não leva `snapshot_sha256` e não altera o hash do snapshot.

Autorização de transferência é enviada em envelope separado da representação canônica:

```json
{
  "operation_id": "uuid-da-operacao",
  "image_transfers": [
    {
      "image_source_id": "image:9001",
      "read_url": "https://storage.example.com/signed-temporary-object-url",
      "expires_at": "2026-11-11T15:35:00Z"
    }
  ]
}
```

Este JSON é ilustrativo e não deve ser tratado como payload já aceito pela Storefront. Os identificadores `brand:...`, `category:...`, `supplier:...`, ofertas e imagens dependem de identidades persistentes a serem implementadas/definidas no administrativo. A relação de origem, `offer_type` e as ofertas são extensões propostas, não campos atuais do catálogo Storefront. `storefront_supplier_id` é referência local previamente resolvida, não algo que o sistema administrativo possa inventar. Neste exemplo, a relação e a oferta do fornecedor são destinadas ao atendimento direto ao cliente; uma oferta de aquisição/reposição de estoque próprio usaria `offer_type: "replenishment"` e não seria uma origem de atendimento ao consumidor. O snapshot canônico inclui manifesto de imagens estável, nunca `read_url`, `expires_at`, disponibilidade ou outra informação operacional temporária. `size_bytes` declara o tamanho esperado; a Storefront deve compará-lo com a quantidade de bytes efetivamente recebida antes de aceitar a imagem. `snapshot_sha256` é calculado somente a partir de dados canônicos. A `idempotency_key` identifica um comando específico associado à revisão; repetir esse comando mantém a mesma chave e sequência, enquanto uma nova sincronização da mesma revisão usa nova identidade, chave e sequência. Renovar uma URL de transferência não altera o hash nem a chave.

`product_sequence` é metadado de ordenação do comando, não parte do snapshot canônico nem do cálculo de `snapshot_sha256`. É um contador monotônico por produto, distinto de `source.revision`: a revisão só aumenta quando dados do snapshot são alterados; a sequência aumenta para cada comando administrativo → Storefront, mesmo quando ele não muda o conteúdo. Publicação, retirada, atualização de disponibilidade e alterações operacionais de ofertas/vínculos sempre recebem nova sequência, mas só geram nova revisão se alterarem dados que fazem parte do snapshot. O valor ilustrativo `108` não implica uma sequência inicial definida para produção.

As identidades de fornecedor, vínculo e oferta, a finalidade `offer_type` e os atributos estáveis da oferta pertencem ao snapshot. Mudanças estruturais nesses dados alteram o conteúdo, exigem nova `revision` e novo `snapshot_sha256`. Estados de disponibilidade e confirmações individuais pertencem ao comando operacional separado.

O comando `availability_sync` leva a confirmação individual de cada oferta `SUPPLIER_DIRECT`: `status` aceita `available` ou `unavailable`; `checked_at` e `valid_until` são instantes RFC 3339 em UTC e `source_reference_id` é opcional quando a origem não fornecer referência. A disponibilidade agregada da variante é derivada das ofertas elegíveis na projeção operacional. Oferta sem confirmação válida e vigente não contribui para `in_stock`. A Storefront deve preservar no carrinho e pedido a oferta escolhida para atendimento e a referência da confirmação. Essa confirmação não substitui a confirmação efetiva do atendimento. Como ainda não existe integração confiável com fornecedores, `SUPPLIER_DIRECT` não permite concluir a compra, mesmo com uma confirmação válida recebida.

Resposta de sucesso sugerida:

```json
{
  "source": {"system": "khoda-admin", "product_id": "123", "revision": 8},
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
- A disponibilidade efetiva por variante terá estes estados: `in_stock`, `out_of_stock`, `available_on_request` e `unknown`. `unknown` nunca equivale a disponível. `available_on_request` só poderá ser usado se a Storefront implementar e aprovar um fluxo explícito de confirmação; até lá, não autoriza compra.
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

Exemplo de requisição futura: `{"idempotency_key":"storefront:checkout:abc:variant:456", "source_product_id":"123", "source_variant_id":"456", "quantity":1, "expires_at":"2026-11-11T16:00:00Z"}`. A resposta positiva inclui `status="reserved"`, ID da reserva administrativa e validade; saldo insuficiente retorna `status="rejected"`. O contrato final também deve definir confirmação de pedido, cancelamento, expiração e reconciliação de respostas perdidas.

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

Proposta inicial: OAuth 2.0 Client Credentials ou credencial de serviço rotacionável com HMAC sobre corpo e timestamp. Preferência por OAuth Client Credentials se a infraestrutura suportar emissão/rotação de tokens; TLS mútuo pode ser adicionado em ambiente de maior exigência. Não reutilizar cookies de administrador nem tokens CSRF como credencial M2M.

Requisitos mínimos:

- credenciais em secret manager/variáveis seguras de runtime, nunca no código ou Git;
- HTTPS obrigatório, validação de certificado e rotação documentada;
- escopo restrito a sincronizar cadastro e disponibilidade, consultar resultado, publicar/retirar publicação, gerir ofertas e vínculos e operar reservas de estoque;
- limitação de requisições e tamanho de payload, proteção contra replay (timestamp/nonce se HMAC), auditoria de chamadas e mascaramento de segredos;
- separação de credenciais por ambiente;
- endpoint privado/restrito por rede quando viável.

Os mecanismos acima são propostas; não há autenticação máquina a máquina configurada ou endpoint de sincronização identificado nos repositórios.

## 10. Operações do contrato

As operações de catálogo abaixo são independentes e não podem ser inferidas umas das outras. Todas as rotas são propostas e ainda inexistentes. As rotas de catálogo/ofertas são chamadas pelo administrativo; as rotas de reserva são chamadas pela Storefront.

Todo comando administrativo → Storefront, inclusive sincronização, atualização de disponibilidade, publicação, retirada e alteração/retirada de ofertas ou vínculos, carrega `product_sequence` monotônico por produto. Inclui `revision` ou `expected_revision` quando precisa identificar conteúdo. `revision` identifica a versão do snapshot e só aumenta quando esse conteúdo muda; `product_sequence` ordena todos os comandos, inclusive vários comandos sobre a mesma revisão e comandos que não alteram o snapshot. A primeira sequência é inicializada de forma acordada (recomendação: `1`). Sem operação pendente, a Storefront aceita a sequência seguinte à última concluída; com operação pendente, não aceita nem processa comandos posteriores até concluí-la ou reconciliá-la.

A Storefront mantém, por produto, `last_received_sequence`, a sequência e a operação pendentes (se houver) e `last_completed_sequence`. `last_received_sequence` avança somente quando um comando válido é aceito; `last_completed_sequence` avança quando a operação alcança um resultado terminal. Antes de aceitar um comando, verifica se `operation_id`/`idempotency_key` já foi processado. A repetição da mesma operação com a mesma sequência retorna `pending` enquanto ela estiver em andamento ou o resultado original após a conclusão, mesmo que a sequência já seja anterior à atual. Reutilizar a mesma identidade de operação com conteúdo ou sequência diferente resulta em conflito. Usar uma sequência já reservada para uma operação diferente também resulta em conflito. Uma sequência antiga que não corresponda a uma repetição idempotente retorna `stale_sequence`. Uma sequência futura recebida fora de ordem retorna `sequence_gap`, com informação das sequências concluída, pendente e esperada, se houver.

Se o comando retornar `202`, a Storefront registra atomicamente sua aceitação e reserva sua posição como pendente. Não processa uma sequência posterior até concluir ou reconciliar essa operação. Repetir a operação pendente com a mesma identidade e sequência retorna o estado pendente; quando ela termina, a Storefront grava atomicamente o resultado terminal, atualiza a última sequência concluída e libera a posição seguinte. Resultados terminais de negócio, como `blocked` e `awaiting_compliance`, consomem a sequência: nova tentativa explícita é outra operação, com nova identidade e nova sequência. Erros de protocolo anteriores à aceitação, como payload inválido ou autenticação rejeitada, não reservam nem avançam a sequência.

Erros de protocolo anteriores à aceitação não avançam `last_received_sequence`; o mesmo próximo número pode ser reapresentado após correção, sem criar uma lacuna. Para operações síncronas, validação, aplicação e conclusão da sequência ocorrem atomicamente. Para operações assíncronas, a aceitação/pendência é persistida em transação curta; qualquer processamento externo ocorre sem transação aberta. A aplicação final, o resultado terminal e o avanço de `last_completed_sequence` são registrados atomicamente, sem expor estado parcial. Após falha do trabalhador, a operação pendente precisa ser consultada/reconciliada antes que sua posição seja liberada.

Essa proteção no receptor complementa o sequenciador administrativo: requisições atrasadas ou emitidas por um trabalhador antigo não podem sobrescrever uma operação mais recente, ainda que cheguem depois. O protocolo não inclui reservas, confirmações ou liberações de estoque, que seguem Storefront → administrativo e têm idempotência própria.

| Método e rota proposta | Uso |
|---|---|
| `PUT /api/integrations/v1/products/{source_system}/{source_product_id}` | **Sincronização de cadastro:** criar/substituir snapshot. Não publica, não solicita publicação e não altera estado de publicação. |
| `PUT /api/integrations/v1/products/{source_system}/{source_product_id}/availability` | **Sincronização de disponibilidade:** atualizar a projeção operacional de variantes/ofertas. Não modifica snapshot, `revision` ou `snapshot_sha256`. |
| `POST /api/integrations/v1/products/{source_system}/{source_product_id}/publication-requests` | **Solicitação de publicação:** pede à Storefront que avalie e publique o cadastro já sincronizado. Bloqueios de conformidade/validação são resultados de negócio, não falha de sincronização. |
| `POST /api/integrations/v1/products/{source_system}/{source_product_id}/unpublication-requests` | **Retirada da publicação:** torna o item não público/não comprável e preserva dados e histórico. |
| `DELETE /api/integrations/v1/products/{source_system}/{source_product_id}/supplier-links/{source_supplier_link_id}` | **Retirada de um vínculo fornecedor-produto:** remove/desativa somente essa origem comercial; não retira por si só todo o produto. |
| `DELETE /api/integrations/v1/products/{source_system}/{source_product_id}/supplier-offers/{source_offer_id}` | **Retirada de uma oferta de variante:** remove/desativa somente a oferta indicada; não afeta outras ofertas nem retira por si só todo o produto. |
| `POST /api/integrations/v1/inventory/reservations` | **Reserva futura de estoque próprio:** solicitar reserva autoritativa antes de concluir compra; idempotente por chave de checkout/pedido e variante. |
| `POST /api/integrations/v1/inventory/reservations/{reservation_id}/confirm` | **Confirmação futura de compra:** converter reserva em baixa/compromisso de pedido, conforme contrato transacional a definir. |
| `DELETE /api/integrations/v1/inventory/reservations/{reservation_id}` | **Liberação futura:** cancelar reserva abandonada/rejeitada de forma idempotente. |
| `GET /api/integrations/v1/products/{source_system}/{source_product_id}` | Consultar cadastro aplicado, revisão, estado público, vínculo de fornecedor e resultado da publicação. |
| `GET /api/integrations/v1/operations/{operation_id}` | Consultar operações assíncronas iniciadas com `202` no sistema responsável pelo processamento. |
| `GET /api/integrations/v1/inventory/reservations/by-key/{idempotency_key}` | Consulta futura chamada pela Storefront ao administrativo para reconciliar timeout de reserva. |

Resposta da sincronização: `result="synced"`, revisão aplicada e estado de publicação preservado. Se nunca houve solicitação de publicação, o produto continua em `draft` e não público.

`availability_sync` recebe sua própria `product_sequence` e identidade idempotente. A Storefront atualiza a projeção operacional com o estado efetivo de `OWN_STOCK` e as confirmações de cada oferta `SUPPLIER_DIRECT`, recalcula a disponibilidade agregada e retorna o resultado sem alterar o snapshot, sua `revision` ou seu `snapshot_sha256`. A revisão enviada no comando é uma referência ao snapshot que contém as identidades estáveis usadas para validar variantes e ofertas.

Toda solicitação de publicação deve incluir `expected_revision`. Antes de encaminhá-la, o administrativo serializa as operações do produto e confirma que essa é a revisão administrativa mais recente. Se já houver edição posterior, não encaminha o pedido antigo: marca-o `stale_revision`, sincroniza a edição nova e exige uma nova solicitação explícita para a nova revisão. Não altera automaticamente o `expected_revision` do pedido anterior. A Storefront compara `expected_revision` atomicamente com a última revisão de origem que conhece. Se a revisão ainda não foi sincronizada, responde `sync_required`; se já foi ultrapassada, responde `stale_revision`. Em nenhum caso publica dados desatualizados.

Corpo proposto para solicitação: `{"expected_revision":8,"product_sequence":109,"idempotency_key":"khoda-admin:product:123:publication:8"}`. A Storefront valida revisão e sequência antes de efetivar publicação; não escolhe automaticamente outra versão quando a revisão esperada não corresponde. Cada rota de comando da tabela recebe sua sequência no corpo ou envelope equivalente. Respostas de comandos administrativo → Storefront incluem a sequência recebida e, quando concluída, a sequência concluída. Em `sequence_gap`, incluem a operação pendente que bloqueia o avanço e a próxima sequência esperada após sua conclusão.

Resposta à solicitação de publicação informa `published`, `awaiting_compliance` ou `blocked`, com código/motivo, `expected_revision` e `publication_request_id`. Resposta de retirada confirma `unpublished` ou informa operação pendente/erro. Quando uma operação assíncrona retorna `202`, a resposta identifica a sequência recebida e o estado `pending`; a posição permanece reservada e nenhuma sequência posterior pode ser processada até um resultado terminal. Repetir a mesma operação com a mesma identidade e sequência retorna `pending` ou o resultado original. `blocked` e `awaiting_compliance` são resultados terminais e consomem a sequência; uma nova tentativa explícita usa outra operação e sequência. Payload inválido ou autenticação rejeitada antes da aceitação não avança a sequência. Códigos HTTP distinguem requisição inválida, não autorizada, conflito de revisão, processamento assíncrono (`202`) e sucesso; o corpo sempre distingue operação, sincronização e publicação.

Definições operacionais para o painel:

- **Produto sincronizado (`synced`)**: snapshot confirmado na Storefront. Não significa que haja solicitação de publicação nem visibilidade pública.
- **Aguardando conformidade (`awaiting_compliance`)**: solicitação de publicação registrada, mas fornecedor/origem ou sua revisão/evidência ainda não permite publicação. Produto não é público.
- **Publicado (`published`)**: Storefront confirmou estado publicado e o catálogo público pode exibi-lo, respeitadas as verificações de elegibilidade em tempo de leitura.
- **Bloqueado (`blocked`)**: solicitação não pode avançar por erro definitivo ou regra de negócio (por exemplo, preço ausente, fornecedor não aprovado, categoria inativa); resposta informa código, causa e se nova tentativa depende de alteração.

`PUT` deve permitir repetição segura do mesmo comando, com a mesma identidade e sequência. Uma nova operação de sincronização do mesmo snapshot recebe nova sequência; se a revisão e o hash já estiverem aplicados, é concluída sem duplicar ou alterar o conteúdo. Revisão menor que a atualmente aplicada retorna conflito de versão; revisão igual com conteúdo diferente é rejeitada. Atualização de cadastro não publica automaticamente. Para produto já publicado, mudança de dados pode manter a versão anterior visível enquanto o snapshot novo é validado e aplicado atomicamente; se a atualização invalidar preço, imagem, origem ou conformidade, a Storefront bloqueia publicação/retira visibilidade conforme regra de segurança, sem estado parcial.

Retirada completa torna o produto não comprável na Storefront, mas não apaga produto/variantes, auditoria, pedidos ou evidências. Retirar uma oferta ou vínculo fornecedor-produto afeta apenas essa origem. A Storefront reavalia a elegibilidade de atendimento das variantes afetadas e as origens restantes do produto. Sem outra oferta/origem válida para uma variante `SUPPLIER_DIRECT`, somente essa variante deixa de ser comprável. Outras variantes continuam disponíveis conforme suas próprias regras. O produto permanece publicado se ainda cumprir a elegibilidade geral; se nenhuma origem comercial do produto for elegível, a Storefront bloqueia/retira a publicação e informa o motivo. `archived` é estado da Storefront e não substitui exclusão administrativa. Reativar publicação exige novo pedido para revisão sincronizada e conformidade vigente.

## 11. Idempotência, sincronização, erros e retentativas

### Outbox e trabalhador administrativo futuros

A Outbox administrativa contém somente comandos cujo sentido é administrativo → Storefront: sincronização de catálogo e disponibilidade, solicitação/retirada de publicação e alterações/retiradas de ofertas ou vínculos. O administrativo grava alteração de conteúdo e evento Outbox na mesma transação quando ambos se aplicam. Cada comando inclui UUID de operação, produto, a revisão do snapshot a que se refere, `product_sequence` monotônico por produto, tipo da ação, hash do snapshot quando aplicável, timestamps e estado de entrega. `revision` aumenta somente quando dados do snapshot mudam; um comando operacional pode referenciar a revisão atual sem incrementá-la. `product_sequence` é sempre novo para cada comando, mesmo quando a revisão permanece igual. Reservas, confirmações e liberações de estoque não são eventos dessa Outbox e não são chamadas enviadas pelo trabalhador à Storefront.

Toda edição administrativa que altera dados pertencentes ao snapshot gera uma nova `revision`. Toda operação que será enviada à Storefront recebe, além disso, a próxima `product_sequence`, independentemente de alterar conteúdo. Publicação, retirada, atualização de disponibilidade e alterações operacionais de ofertas/vínculos não geram revisão por si só; só a geram se também modificarem dados que fazem parte do snapshot. Em particular, `availability_sync` atualiza apenas a projeção operacional e não altera `revision` ou `snapshot_sha256`. A ordem lógica é: registrar uma edição de conteúdo e sua revisão quando houver mudança do snapshot; enfileirar a sincronização dessa revisão, se necessária; processar cada comando explícito na sequência atribuída, com a publicação declarando `expected_revision`; depois processar os comandos posteriores. Uma edição posterior não pode ser aplicada ou registrada fora da ordem enquanto um comando anterior está sendo encaminhado ou reconciliado.

Recomenda-se uma linha persistente de sequenciamento por produto, com contador de sequência, operação corrente, lease com vencimento e token de fencing. Cada comando administrativo → Storefront aloca a próxima sequência por esse mecanismo. Uma edição recebida enquanto uma operação está sendo encaminhada pode aguardar ou ser registrada como comando posterior, mas não pode alterar os dados nem confirmar uma nova revisão fora de ordem. O trabalhador reivindica a operação mais antiga e renova a lease durante o processamento. A reivindicação e a atualização do sequenciador usam transações curtas; nenhuma transação de banco fica aberta durante a chamada HTTP. Os endpoints de edição respeitam a lease e não confirmam revisões fora de ordem.

Antes de encaminhar uma publicação, o trabalhador confirma que `expected_revision` coincide com a revisão administrativa mais recente no ponto sequenciado. Mantém a exclusividade lógica até receber resposta terminal da Storefront ou reconciliar uma resposta ambígua. Se uma edição mais nova já preceder o pedido, mantém o pedido explícito no histórico e o conclui como `stale_revision`, sem envio ou alteração automática da revisão esperada. Sincroniza a edição nova; publicar essa versão exige outra solicitação explícita.

Nenhum comando que já recebeu `product_sequence` pode ser coalescido ou descartado. Cada um deve ser processado, repetido com a mesma identidade/sequência ou concluído com resultado terminal, preservando sua posição. Isso vale para sincronização de cadastro e disponibilidade, publicação, retirada e alterações de ofertas/vínculos. Uma retirada posterior a uma publicação pendente vem depois dela; uma retirada anterior vem antes. Uma nova publicação declara a revisão atual. Uma otimização futura pode agrupar edições somente antes da atribuição de sequências; só então atribui sequências contíguas aos comandos que serão enviados, sem deixar números reservados sem processamento.

Se o trabalhador falhar, a lease vence e outro trabalhador pode reivindicar a operação com novo token de fencing. Antes de liberar sua posição ou avançar para sequência posterior, consulta o estado remoto pelo `operation_id`/chave idempotente. Se a Storefront ainda indicar `pending` ou o resultado continuar ambíguo, repete a mesma operação com identidade e sequência originais, ou continua a consulta; não encaminha operações posteriores até reconciliar o resultado terminal. Uma resposta `202` libera apenas o processo de execução do trabalhador, não a posição persistente da operação na sequência do produto. A operação permanece registrada como pendente e bloqueia comandos posteriores; outro trabalhador pode retomá-la após falha/expiração da lease e reconciliar seu resultado sem manter transação aberta.

Para Render, recomenda-se serviço de background/worker persistente ou job agendado adequado à implantação. Não depender de tarefa em memória do servidor web nem manter requisição HTTP aberta durante todo o processamento. Tipo de serviço, custo e limites do plano Render ainda precisam ser confirmados.

O painel consulta endpoint administrativo de status ou atualiza a tela por polling moderado. O POST do usuário responde rapidamente com `202` e identificador da operação; o cliente consulta o estado até terminal ou mostra “em processamento”. Não é necessário WebSocket para a primeira versão.

### Operações de estoque iniciadas pela Storefront

Reserva, confirmação/consumo e liberação são chamadas Storefront → administrativo. O administrativo autentica a Storefront como cliente M2M, valida os IDs externos e executa cada transição de estoque idempotentemente e em transação no próprio banco. Repetir a mesma chave com o mesmo conteúdo retorna o resultado original; mesma chave com conteúdo diferente retorna conflito. A confirmação só pode consumir uma reserva existente e válida; a liberação repetida não altera novamente o saldo.

O caminho preferencial é síncrono com timeout curto: o administrativo retorna `reserved` ou `rejected` depois de efetivar a transação. Se a duração exigir execução assíncrona, o administrativo persiste uma operação local e responde `202` com `operation_id`; a Storefront consulta endpoint de status do administrativo ou repete a requisição com a mesma chave até obter resultado terminal. O administrativo não chama a Storefront para completar a reserva. Eventos de reserva não entram na Outbox administrativa de integração de catálogo. A reconciliação trata timeouts consultando por chave/idempotency key e comparando reservas/pedidos; divergências permanecem visíveis para correção auditada.

O administrativo deve manter registro de sincronização com identidade de origem, ID Storefront, revisão/hash, tipo da operação, estado, contagem de tentativas, timestamps, status HTTP, request/operation IDs, código de erro e mensagem sanitizada. Essa estrutura ainda não existe.

Estados propostos para sincronização administrativa → Storefront: `not_requested`, `pending`, `syncing`, `synced`, `failed`. Publicação, retirada, atualizações de oferta/vínculo e disponibilidade mantêm operações/resultados próprios; não sobrecarregam o estado de sincronização do cadastro.

- Gerar uma chave de idempotência estável para cada comando e reutilizá-la em todas as tentativas daquela operação. Para sincronizações, incluir produto e revisão, além de distinguir o comando quando houver mais de uma sincronização da mesma revisão; para publicação, retirada, disponibilidade, oferta/vínculo e reserva, incluir o identificador do comando/entidade correspondente.
- Cada sistema persiste as chaves das operações que recebe, junto com origem, revisão quando aplicável, sequência, estado pendente e resultado. Assim, timeout seguido de repetição retorna `pending` ou o resultado original, sem criar outro comando. No receptor Storefront, a idempotência é conferida antes da sequência: repetição da mesma operação/mesma sequência retorna seu estado; sequência antiga inédita retorna `stale_sequence` e sequência futura com lacuna retorna `sequence_gap`. A chave é separada por tipo de operação; renovar autorização temporária de imagem não altera chave nem hash canônico.
- Falhas de rede e indisponibilidade da Storefront (DNS, conexão recusada, timeout, `408`, `429`, `5xx`) mantêm o evento pendente e são retentadas com backoff exponencial limitado, jitter, respeito a `Retry-After` e deadline máximo por tentativa.
- A repetição usa o mesmo operation ID/idempotency key e mesmo snapshot/hash da revisão. Resposta perdida após commit é resolvida consultando status ou repetindo de modo idempotente.
- Não retentar automaticamente erros de validação/autorização (`4xx`, exceto `408`/`429`); exibir campos e códigos de erro acionáveis no painel.
- Em timeout após envio, consultar operação/vínculo ou repetir com a mesma chave; nunca criar um novo ID externo para “resolver” a incerteza.
- Erros de conformidade devem resultar em resposta estruturada e status explícito. A correção da conformidade pode exigir fluxo na Storefront; retentativa de catálogo sem essa mudança não deve mascarar o bloqueio.
- Registrar payload/hash suficiente para auditoria sem armazenar segredos ou dados desnecessários. Definir retenção e acesso aos logs.
- Uma edição que altera o snapshot enquanto há operação pendente produz nova revisão e comando sequenciado posterior. Nenhum comando com `product_sequence` atribuída é coalescido ou descartado: o trabalhador processa, repete ou conclui cada um por resultado terminal, sem lacunas. Uma otimização futura só pode agrupar edições antes de atribuir sequências. Publicação é encaminhada somente se `expected_revision` ainda corresponde à versão administrativa mais recente. A Storefront valida essa revisão atomicamente contra a última que conhece. Revisão antiga termina como `stale_revision` e nunca publica dados desatualizados.
- Em falha definitiva ou esgotamento de tentativas, marcar operação `failed`/`blocked`, manter evento e diagnóstico para inspeção/reprocessamento autorizado e mostrar no painel última tentativa, causa e ação recomendada. Não descartar silenciosamente nem retentar em loop infinito.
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

## 12. Conformidade obrigatória de fornecedores na Storefront

As regras 1–11 abaixo descrevem a elegibilidade geral do produto exigida atualmente pelo serviço de publicação e pelo filtro público da Storefront. Essa elegibilidade permite que o produto permaneça publicado, mas não garante que cada variante seja comprável. As regras posteriores sobre variantes são propostas futuras e ainda não estão implementadas.

1. Deve existir ao menos um vínculo ativo `ProductSupplier` entre o produto Storefront e uma origem comercial que satisfaça todas as regras abaixo.
2. O fornecedor associado deve ter `status="approved"`; fornecedores pendentes, em análise, suspensos ou rejeitados não habilitam publicação.
3. Para a origem, deve haver avaliação (`ComplianceReview`) com status aprovado, revisor identificado e data de decisão registrada.
4. A avaliação não pode estar vencida (`valid_until` ausente ou não anterior ao instante atual).
5. A avaliação deve possuir ao menos uma evidência.
6. Todas as evidências dessa avaliação devem estar `verified`, com usuário verificador e timestamp presentes. Uma evidência pendente/rejeitada ou sem trilha de verificação impede elegibilidade.
7. A Storefront precisa associar cada vínculo de fornecedor de origem ao fornecedor local. A requisição deve conter `(source_system, source_supplier_id)` e, se previamente resolvido, o UUID local `storefront_supplier_id`. A Storefront valida que o UUID existe e que o vínculo de origem corresponde ao fornecedor indicado; não confiar cegamente no ID enviado.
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
| Estado de sincronização | Proposta: `not_requested`, `pending`, `syncing`, `synced`, `failed` | Resultado do transporte e aplicação do snapshot de cadastro. Não determina nem solicita publicação. Retirada possui status próprio de operação; não sobrecarregar sincronização do cadastro. |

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
| Forma de autenticação M2M | OAuth 2.0 Client Credentials com escopos restritos e rotação; aceitar HMAC assinado se a infraestrutura não oferecer emissor OAuth. |
| API Storefront síncrona ou assíncrona | Resposta síncrona para validação/aceite simples; `202` com `operation_id` para ingestão de imagens ou trabalho prolongado. Sempre manter consulta de status. |
| Armazenamento de imagens compartilhado ou cópia | Bucket externo no administrativo, Storefront copia imagens para armazenamento sob sua governança; transferir por URL assinada temporária autenticada, renovar se expirar e conferir checksum. |
| Cadastro de marcas no administrativo | Criar catálogo administrativo de marcas com ID persistente e sincronizá-lo por upsert; não derivar ID do texto atual. |
| Identidade e sincronização de categorias | Atribuir ID de origem durável; definir se categorias são pré-cadastradas na Storefront ou criadas por integração. Recomenda-se pré-cadastro/upsert controlado e bloqueio se categoria destino estiver inativa. |
| Correspondência de tamanhos | Normalizar tamanhos existentes para sistema/valor (`BR`, `US`, `EU`, `UK`); colocar valores ambíguos em revisão manual, sem conversão inferida. |
| Correspondência do fornecedor entre sistemas | Criar vínculo explícito `source_system/source_supplier_id` ↔ UUID de `Supplier` local na Storefront, resolvido por operador/processo autorizado. Rejeitar associação ausente/ambígua; não fazer match automático por nome/documento. |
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
| Contrato de reserva e pedido | Definir TTL, limites, chave idempotente, confirmação/consumo, liberação e reconciliação para OWN_STOCK. A Storefront chama o administrativo, que mantém o saldo autoritativo e processa transacionalmente. Se houver `202`, consulta/reconciliação ocorre Storefront → administrativo. |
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
- Cada comando administrativo → Storefront carrega `product_sequence` monotônico por produto, separado de `revision`. A Storefront persiste e valida a sequência atomicamente: repetição idempotente retorna o resultado original, sequência antiga retorna `stale_sequence` e lacuna futura retorna `sequence_gap`. A validação cobre sincronização, disponibilidade, publicação, retirada e alterações de ofertas/vínculos; reservas Storefront → administrativo usam protocolo separado.
- `revision` só muda quando dados pertencentes ao snapshot são alterados. Publicação, retirada, disponibilidade e alterações operacionais de ofertas/vínculos sempre recebem `product_sequence` nova, mas só mudam `revision` se também alterarem o snapshot.
- Para `202`, a sequência recebida fica reservada e registrada como pendente; comandos posteriores aguardam. Repetição com mesma identidade e sequência retorna estado pendente ou resultado original. Ao concluir, a Storefront registra o resultado e avança a última sequência concluída atomicamente. `blocked` e `awaiting_compliance` consomem a sequência; nova tentativa explícita usa nova operação e sequência. Rejeições anteriores à aceitação não avançam a sequência. Após falha do trabalhador, a operação pendente é reconciliada antes da liberação da posição, sem transação de banco aberta durante processamento externo.
- O painel diferencia sincronizado, aguardando conformidade, publicado e bloqueado e mostra código/motivo e identificador consultável da operação.
- Produto em rascunho nunca aparece na vitrine pública.
- Estado administrativo, estado Storefront e estado de sincronização são apresentados separadamente.
- Nenhum produto aparece como publicado antes de confirmação da Storefront e satisfação das condições de elegibilidade pública.
- Solicitação de publicação contém `expected_revision`; é rejeitada se essa revisão não estiver sincronizada ou tiver sido superada, sem publicar snapshot antigo.
- Produtos sem conformidade obrigatória retornam bloqueio claro e não recebem aprovação automática.
- Manifesto estável de imagens, incluindo `size_bytes`, compõe o snapshot/hash; URLs temporárias ficam fora do hash e da chave de idempotência, podendo ser renovadas sem criar nova revisão. `size_bytes` é comparado com os bytes efetivamente recebidos.
- Transferência de imagem usa URL temporária autenticada, renovável e limitada; valida bytes, tipo real, tamanho, dimensões e checksum, evita SSRF/URLs arbitrárias e é idempotente em retentativas. Falha parcial não deixa snapshot marcado como concluído.
- Imagens não são gravadas no GitHub nem embutidas no snapshot JSON; ordem e imagem principal são preservadas e a Storefront passa a usar armazenamento sob sua governança. Publicação exige ao menos uma imagem válida e uma principal válida; a recomendação é exatamente uma imagem principal.
- Toda variante publicada tem preço positivo explícito; ausência não recorre a `base_price`. Promoção representa apenas preço atual e original, sem agendamento.
- `in_stock`, `out_of_stock`, `available_on_request` e `unknown` têm semântica definida; desconhecido não autoriza compra, quantidade física não é exposta e seleção/carrinho/checkout revalidam disponibilidade no servidor.
- Para `OWN_STOCK`, conclusão de compra espera reserva confirmada pelo administrativo; saldo sincronizado não garante reserva. Reserva, confirmação, repetição, expiração e liberação são idempotentes e falhas impedem conclusão.
- Retirar oferta/vínculo fornecedor-produto não equivale à retirada total do produto; a Storefront reavalia origens remanescentes e mantém publicação apenas se ainda houver origem elegível.
- Preços inválidos, tamanho ambíguo, SKU conflitante e categoria/marca/fornecedor local não resolvido geram erro acionável, sem transformação silenciosa.
- Outbox e worker administrativos processam somente chamadas administrativo → Storefront, serializadas e ordenadas por produto, sem manter requisição web aberta. Não incluem reserva/confirmar/liberar estoque.
- Reserva, confirmação e liberação são chamadas Storefront → administrativo, idempotentes e transacionais no banco administrativo. Processamento assíncrono, se usado, é consultado/reconciliado pela Storefront no administrativo, sem chamada de retorno que inverta a direção.
- Edições que alteram o snapshot e todos os comandos enviados usam o sequenciador persistente por produto compartilhado com o trabalhador; a revisão só muda para alterações de conteúdo, enquanto cada comando recebe nova sequência. A publicação declara a revisão atual; a Storefront compara atomicamente `expected_revision` com a última revisão sincronizada. Revisões ultrapassadas retornam `stale_revision` e nunca são publicadas. O sequenciamento usa lease recuperável e não mantém transação aberta durante chamadas HTTP; após falha do trabalhador, o próximo reconcilia a operação pendente antes de avançar. Pedidos explícitos de publicação e retirada mantêm sua ordem e não são descartados.
- Nenhum comando com `product_sequence` atribuída é coalescido ou descartado. Cada comando é processado, repetido com a mesma identidade/sequência ou concluído com resultado terminal; não há lacunas. Agrupamento futuro de edições só ocorre antes da atribuição de sequências.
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
