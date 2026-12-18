# Social Ops — Plano de Produto e Implementação

## 1. Objetivo

Transformar o pipeline atual em um software interno chamado **Social Ops**, capaz de:

- Gerenciar vários perfis editoriais e contas TikTok/Instagram.
- Receber links de posts como referência.
- Gerar automaticamente copy, legenda e carrosséis.
- Permitir revisão, edição e regeneração.
- Exigir aprovação antes de publicar.
- Enviar como rascunho, publicar imediatamente ou agendar pela Zernio.
- Acompanhar métricas e crescimento por perfil, conta e post.
- Exibir vendas gerais da Cakto.

O novo projeto será criado em:

`C:\Users\leomp\social-ops`

Os repositórios `pipeline slideshow` e `boilerplate`, incluindo alterações locais não commitadas, permanecerão intactos.

## 2. Arquitetura

### Aplicação web

- Copiar o boilerplate para o novo projeto.
- Manter Next.js 16, TypeScript, Supabase Auth/Postgres e os componentes de interface.
- Remover da navegação landing page, billing, chat genérico e cadastro público.
- Permitir acesso somente ao administrador configurado por variável de ambiente.
- Manter o projeto compatível com futura hospedagem na Cloudflare, sem tornar o deploy parte do MVP.

### Worker Python

- Colocar o pipeline em `worker/`, executado por Docker.
- Reaproveitar `ingest`, `variations`, `compose`, `selector`, templates e regras de oferta.
- Substituir pastas usadas como estados por registros no Supabase.
- Preservar a renderização atual com Pillow, fontes e efeitos visuais.
- Inicialmente, o worker poderá rodar no computador local.
- Preparar uma imagem Docker compatível com futura hospedagem em Cloudflare Containers ou outro provedor.

### Dados e arquivos

- Supabase Postgres: estado do produto, jobs, perfis, conteúdos, publicações, métricas e vendas.
- Cloudflare R2: referências, banco de imagens, slides, thumbnails e exports.
- Supabase será também a fila inicial de jobs, usando leasing transacional.
- Criar uma abstração `JobQueue` para permitir Cloudflare Queues futuramente, sem incluí-la no MVP.

## 3. Modelo de dados

### Perfis e contas

- `content_profiles`
  - Nome e slug.
  - Nicho, público e voz.
  - Idioma e fuso.
  - Oferta e CTAs.
  - Templates e estilos permitidos.
  - Frequência de publicação.
  - Quantidade padrão de variações.

- `social_accounts`
  - Perfil editorial relacionado.
  - Plataforma: TikTok ou Instagram.
  - IDs do perfil e da conta na Zernio.
  - Username e avatar.
  - Estado da conexão.
  - Último health check.

O nome `content_profiles` evita conflito com a tabela `profiles` usada pela autenticação do boilerplate.

### Conteúdo

- `sources`: link original, plataforma, autor, legenda e estado da ingestão.
- `assets`: objetos armazenados no R2 e seus metadados.
- `generation_jobs`: tarefa, progresso, tentativas, lease e erro.
- `content_items`: conteúdo lógico criado a partir da referência.
- `content_versions`: versões de copy, legenda, hashtags e slides.
- `approvals`: versão aprovada, usuário e data.
- `publication_targets`: conta, modo de publicação, horário e estado remoto.

### Métricas e vendas

- `account_metric_snapshots`: seguidores, crescimento, alcance, views e engajamento.
- `post_metric_snapshots`: views, curtidas, comentários, compartilhamentos e salvamentos.
- `cakto_products`: produtos sincronizados.
- `cakto_orders`: pedidos, valores, taxas, status, UTMs e `sck`.
- `cakto_events`: eventos brutos e chaves de idempotência.
- `integration_sync_runs`: histórico e cursores de sincronização.

Todas as tabelas operacionais terão `owner_id`, timestamps, índices e RLS.

## 4. Fluxo operacional

### Criação

1. Usuário escolhe um perfil editorial.
2. Cola um link público do TikTok ou Instagram.
3. O sistema cadastra a referência e cria um job.
4. O worker tenta baixar slides, legenda, autor e metadados.
5. A IA gera três variações por padrão, configurável entre uma e cinco.
6. O pipeline seleciona imagens e renderiza os carrosséis.
7. Slides e thumbnails são enviados para o R2.
8. O conteúdo entra em `aguardando_revisao`.

Se a referência não puder ser baixada, o job ficará como falha recuperável e oferecerá **Tentar novamente**. Upload manual e extensão de navegador ficam fora do MVP.

### Revisão

A tela de revisão permitirá:

- Navegar pelos slides.
- Comparar versões.
- Editar título, textos, legenda e hashtags.
- Reordenar ou remover slides.
- Regenerar somente a copy, os slides ou ambos.
- Reprovar uma versão.
- Aprovar explicitamente uma versão.

Toda edição cria uma nova versão. O histórico aprovado nunca será sobrescrito.

### Publicação

Depois da aprovação, o usuário seleciona uma ou mais contas e escolhe:

- Publicar agora.
- Agendar.
- Enviar como rascunho quando suportado.

Regras específicas:

- TikTok poderá enviar o conteúdo para edição no aplicativo.
- Apenas um rascunho TikTok pendente será permitido por conta.
- Instagram usará rascunho operacional no Social Ops/Zernio; a interface não o apresentará como rascunho nativo do aplicativo.
- Nenhuma publicação será criada a partir de conteúdo não aprovado.
- Publicações duplicadas serão evitadas por chave de idempotência.

Estado principal:

`recebido → ingerindo → gerando copy → renderizando → aguardando revisão → aprovado → agendado/publicando → publicado`

Estados alternativos:

`falhou`, `reprovado`, `rascunho enviado` e `cancelado`.

## 5. Integrações

### Zernio

Usar a Zernio como único provedor social do MVP para:

- Criar e listar perfis.
- Gerar URLs de conexão OAuth.
- Listar contas TikTok e Instagram.
- Verificar saúde das conexões.
- Publicar e agendar.
- Consultar status.
- Sincronizar posts externos.
- Obter analytics por conta e post.

Atualizações:

- Status de publicação: a cada cinco minutos até estado terminal, limitado a 24 horas.
- Saúde das contas: diariamente e sob demanda.
- Métricas: diariamente às 06:00 no fuso de São Paulo.
- Atualização manual: permitida com cooldown.

O add-on Analytics da Zernio será um requisito operacional.

### Cakto

A integração de vendas será independente do módulo de assinatura do boilerplate.

Implementar:

- Autenticação OAuth2 da Cakto.
- Webhook idempotente para compras, reembolsos, chargebacks e assinaturas.
- Reconciliação diária pela Orders API às 05:00.
- Armazenamento do evento bruto para auditoria.
- Preservação de UTMs e `sck`.

O MVP não atribuirá vendas a um perfil ou post.

### IA

- Usar Anthropic inicialmente, reaproveitando a configuração atual.
- Definir o modelo por variável de ambiente, sem fixá-lo na interface.
- Registrar modelo, versão do prompt e uso estimado em cada geração.
- Manter o gerador offline apenas como ferramenta de teste, não como fallback silencioso de produção.

## 6. Interface

A interface herdará o design operacional do boilerplate: fundo claro, superfícies planas, tipografia Inter, hierarquia forte e azul reservado para ações.

### Navegação

- **Visão geral**
  - Itens aguardando atenção.
  - Jobs em andamento.
  - Publicações recentes.
  - Saúde das contas.
  - Crescimento e vendas resumidas.

- **Perfis**
  - Identidade editorial.
  - Oferta, voz, estilo e frequência.
  - Contas TikTok/Instagram conectadas.

- **Criar**
  - Link da referência.
  - Perfil de destino.
  - Quantidade de variações.
  - Progresso em tempo real.

- **Conteúdos**
  - Lista ou kanban por estado.
  - Busca e filtros.
  - Ações de revisão e retry.

- **Revisão**
  - Preview do carrossel.
  - Editor de conteúdo.
  - Comparação de versões.
  - Aprovação.

- **Calendário**
  - Conteúdos aprovados, agendados, publicados e com falha.

- **Analytics**
  - Consolidado geral.
  - Comparação entre perfis.
  - Detalhe por conta e post.
  - Filtros por plataforma e período.

- **Vendas**
  - Faturamento bruto.
  - Pedidos pagos.
  - Ticket médio.
  - Reembolsos e chargebacks.
  - Resultado por produto e período.

- **Integrações**
  - Zernio.
  - Cakto.
  - Cloudflare R2.
  - Anthropic.
  - Estado do worker.

Desktop será a experiência principal. Consulta, revisão e aprovação também funcionarão em celular.

## 7. Interfaces internas

- `POST /api/sources`
- `POST /api/jobs/:id/retry`
- `PATCH /api/content/:id`
- `POST /api/content/:id/regenerate`
- `POST /api/content/:id/approve`
- `POST /api/publications`
- `POST /api/integrations/zernio/connect`
- `POST /api/integrations/zernio/sync`
- `POST /api/integrations/cakto/webhook`
- `POST /api/integrations/cakto/reconcile`

Jobs retornam:

```ts
interface JobStatus {
  id: string;
  status:
    | "queued"
    | "leased"
    | "processing"
    | "completed"
    | "failed"
    | "canceled";
  stage: string;
  progress: number;
  retryable: boolean;
  errorCode: string | null;
  errorMessage: string | null;
}
```

Publicações usam:

```ts
type PublicationMode = "draft" | "publish_now" | "schedule";
type Platform = "tiktok" | "instagram";
```

## 8. Migração do pipeline

Criar importador idempotente para:

- Templates YAML.
- Configurações e oferta.
- Conteúdos JSON.
- Banco de imagens separado por estilo.
- Referências existentes.
- Outputs em revisão, aprovados, publicados ou arquivados.
- Legendas e `meta.json`.

Mapeamento inicial:

- `para_revisar` → `awaiting_review`
- `aprovado` → `approved`
- `agendado` → `scheduled`
- `rascunho_enviado` → `draft_sent`
- `postado` → `published`
- `arquivado-sem-engajamento` → `archived`

O importador será somente leitura em relação ao repositório original.

## 9. Testes e aceite

### Testes

- Unitários para ingestão, normalização de copy, estados e payloads.
- Golden tests para comparar slides novos com a renderização atual.
- Integração com Supabase e R2.
- Contratos simulados de Zernio, Anthropic e Cakto.
- Concorrência e recuperação de leases.
- Webhooks duplicados e fora de ordem.
- Prevenção de publicação duplicada.
- E2E do fluxo completo.
- Responsividade, teclado, foco e contraste WCAG AA.

### Critérios de aceite

- Criar múltiplos perfis editoriais independentes.
- Conectar contas TikTok e Instagram.
- Processar um link e gerar três versões.
- Editar e aprovar uma versão.
- Impedir publicação sem aprovação.
- Publicar, agendar ou enviar para rascunho conforme a plataforma.
- Recuperar falhas sem duplicar conteúdo.
- Exibir métricas por perfil, conta e post.
- Exibir vendas reconciliadas da Cakto.
- Manter os dois projetos originais intactos.

## 10. Ordem de implementação

1. Criar o novo repositório a partir do boilerplate.
2. Registrar `PRODUCT.md`, arquitetura e variáveis de ambiente.
3. Enxugar autenticação, navegação e módulos genéricos.
4. Criar migrations, RLS e tipos.
5. Configurar R2 e armazenamento de assets.
6. Containerizar e adaptar o pipeline Python.
7. Implementar fila e acompanhamento de jobs.
8. Construir perfis, criação e revisão.
9. Integrar publicação pela Zernio.
10. Adicionar analytics e health checks.
11. Integrar Cakto.
12. Importar dados existentes.
13. Executar testes, auditoria visual e validação final.

## 11. Premissas

- Ferramenta interna para um único operador.
- Interface em pt-BR.
- Fuso padrão `America/Sao_Paulo`.
- Aprovação obrigatória.
- Perfis com identidades próprias, sem campanhas cruzadas no MVP.
- Zernio será o único provedor social.
- Analytics da Zernio estará contratado.
- Cakto será apenas visão financeira geral.
- Worker rodará localmente na primeira entrega.
- Hospedagem definitiva será decidida posteriormente.
- Cloudflare R2 será usado desde o início; Containers e Queues ficam preparados, mas não implementados no MVP.
