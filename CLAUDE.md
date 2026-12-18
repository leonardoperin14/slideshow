# Pipeline de slideshows para TikTok

Gera vários posts em carrossel a partir de um post de referência. O `README.md`
explica o produto; este arquivo é o que economiza tempo e token de quem opera.

**Regra de ouro do custo: nunca dê Read num slide em tamanho cheio.** Um slide
1080x1920 custa ~2.800 tokens de leitura. Passe antes pelo `src.thumbs`
(560px, ~450 tokens, texto continua legível). Ler 33 slides crus custa ~86k
tokens; pelas miniaturas, ~12k.

```
.venv/Scripts/python -m src.thumbs <pasta> --amostra   # capa, meio e último
.venv/Scripts/python -m src.thumbs <pasta>             # todos
```
As miniaturas vão para `<pasta>/_thumbs/` e nunca são postadas.

## Ordem das operações

```
/clonar-post <link> <n> <estilo>     ->  references/<slug>/ + config/ + content/ + output/para_revisar/
(revisar)                            ->  mover pastas boas p/ output/aprovado/
/postar [n] [--agendar "..."]        ->  TikTok Studio pelo navegador
```

Rodando na mão:
```
.venv/Scripts/python -m src.ingest "<link>"
.venv/Scripts/python -m src.generate --template config/template_<t>.yaml --content content/<t>.json --seed 42
.venv/Scripts/python -m src.fila --proximo
```

## Antes de destrinchar uma referência

Se existir `references/<slug>/formato.md`, **leia esse arquivo e pare por aí**.
Ele já traz nº de itens, tom, tamanho das frases e tipo de fecho. Só abra as
miniaturas se o arquivo não existir — e, quando terminar de decodificar uma
referência nova, grave o `formato.md` para a próxima vez sair de graça.

## Coisas que só se descobrem lendo o código

- **`generate.py` troca o CTA antigo.** Com a oferta ativa, qualquer CTA que
  não mencione o produto atual é substituído pelo de `config/oferta.yaml`.
- **O roteiro novo é fixo:** capa/hook, dois itens, `engagement_hook` no slide 4,
  restante dos itens na ordem da referência e CTA final.
- **A `engagement_cta` vai para a legenda**; o texto visível do slide 4 fica em
  `engagement_hook`, com `engagement_kind: share` ou `save`.
- **`share` é estrito:** usa somente `Confira as pessoas que bloquearam você:
  Compartilhar > Mais > Bloqueados`. `save` pode variar, mas precisa dizer
  para que usar o post depois.
- **CTA final é obrigatório em quatro partes:** dor real (ser enganado, traído
  ou manipulado), resolução, produto e link do perfil/bio. Só mencionar
  “reagir no impulso”, o produto ou a bio não valida o CTA.
- **`bonus`/`bonus_after` são legados.** Posts novos devem usar `engagement_hook`.
- **Total de slides = capa + itens + hook de engajamento + CTA** quando todos estão ativos.
- **Numeração é automática.** Não escreva "1." dentro dos `points`.
- **A fonte não renderiza emoji** nos slides (vira caractere vazio). Emoji só em
  `caption` e `cta_legenda`. Também evite aspas, travessão e reticências.
- **O número do título tem que bater** com a quantidade de `points`.
- **`estilo` aceita lista** para misturar pastas do banco de imagens.
- **Um template pode sobrescrever `image_fx`** repetindo o bloco no YAML dele.

## A fila ordena por nome da pasta

`src.fila` usa `sorted()` em `output/aprovado/`. Como o nome começa pelo slug do
template, aprovar cinco temas de uma vez agrupa cinco posts iguais em sequência.
Para controlar a ordem, renomeie a pasta com prefixo numérico (`01-`, `02-`...)
**e atualize `meta.json["post_id"]` para o novo nome** — `--marcar-postado`
procura a pasta pelo `post_id`, então os dois precisam bater.

Convenções já em uso no `meta.json`:
- `agendar_para` — data/hora planejada (escrita por quem organiza a fila)
- `agendado_para` — data/hora confirmada (escrita pelo `--marcar-postado --agendado`)
- `ordem_fila` — posição planejada

O plano da semana fica em `output/agenda.json`.

## Postar pela API (Zernio) — `src/zernio.py`

Alternativa ao navegador. A Zernio é intermediária com app auditado no TikTok,
então dá pra subir carrossel por HTTP. Chave e profile no `.env`
(`ZERNIO_API_KEY`, `ZERNIO_PROFILE_ID`). Conta conectada: a que o `--contas` listar.

```
.venv/Scripts/python -m src.zernio --contas                 # o que está conectado
.venv/Scripts/python -m src.zernio --proximo --dry-run      # payload, sem enviar
.venv/Scripts/python -m src.zernio --proximo --rascunho     # vai pra inbox do app
.venv/Scripts/python -m src.zernio --post <id> --agendar "2026-08-13 12:00"
```

- **A API não escolhe som.** Só existe `autoAddMusic` (TikTok decide) ou mudo.
  Busca de catálogo de áudio na Zernio é **só pro Instagram**. Se o som dos
  Favoritos importa, o modo direto não serve.
- **`--rascunho` é o único jeito de ter som E agendamento.** O carrossel chega
  montado, você abre, põe o som e marca Programar. Fluxo completo abaixo.
- **O limite de 10 MB do uploader do navegador não existe aqui.** O teto é 20 MB
  *por imagem*; os slides ficam em ~0,9 MB. `--leve` vira desnecessário.
- **`--privacidade SELF_ONLY`** publica de verdade mas só você vê — use pra
  testar o que o `--auto-musica` escolhe sem queimar post no feed.
- **Quem segura o agendamento é a Zernio, não o TikTok.** A resposta vem com
  `status: "scheduled"` e a plataforma em `pending`; a chamada pro TikTok só
  acontece na hora marcada. Ou seja: **o post NÃO aparece no TikTok Studio até
  disparar.** Não procure lá antes da hora achando que falhou. Diferente de
  agendar pelo Studio, onde o post fica visível como agendado desde já.
  Consequência prática: se a Zernio estiver fora do ar na hora, o post não sai.
- Depois de agendar, tire o post da fila com
  `src.fila --marcar-postado <id> --agendado "<data hora>"`, senão o `--proximo`
  manda o mesmo post de novo.
- A conta aceita `PUBLIC_TO_EVERYONE`, `MUTUAL_FOLLOW_FRIENDS` e `SELF_ONLY`
  (confirmado no creator-info), então o modo direto publica mesmo.

### Onde o rascunho da API se esconde

Isto custou uma sessão inteira pra descobrir. O rascunho **não aparece no perfil
nem na aba Rascunhos** do Studio. Ele chega como notificação em:

**Atividade → Notificações do sistema → Plataforma do TikTok**
> "Seu conteúdo do Zernio está pronto — Edite seu vídeo antes de compartilhar"

- **Na web essa notificação é inerte** — texto sem link nem botão, clicar não faz
  nada. Só o **app do celular** abre.
- Depois de aberta no app, o rascunho aparece no Studio web em **Rascunhos**, com
  descrição preenchida, fotos na ordem e capa marcada. Aí o editor oferece **Som**
  (aceita os Favoritos) e **Quando publicar → Agora / Programar**, com data e hora
  em dropdown.
- A notificação some depois de consumida, e o `status: "published"` que a Zernio
  devolve significa só "entregue na inbox" — não que foi ao ar.
- Rascunhos expiram em 60 dias, limite de 30.
- **A inbox tem UMA VAGA SÓ, e o envio novo substitui o anterior.** Confirmado
  em 12/08/2026 com três envios seguidos (02:33, 02:34, 02:34): a Zernio aceitou
  os três e devolveu publishId próprio pra cada um, mas o TikTok mostrou **uma
  única notificação**, e a notificação anterior (de 2h antes) foi apagada.
  Não é fila, é slot — os descartados somem sem erro nenhum, dos dois lados.
  **Consequência: `--rascunho` não serve pra lote.** Um por vez, consumindo no
  celular antes de mandar o próximo. Pra volume, use `--agendar`.

## TikTok Studio pelo navegador

- **O upload abre na aba Vídeos.** Clique em **Fotos** antes, senão não entra em
  modo carrossel. O input de foto só existe depois de trocar de aba.
- **Nunca clique no botão de upload** — abre diálogo nativo e trava a sessão.
  Use `find` para pegar o ref do input e `file_upload` com a lista de slides.
- **A descrição é contenteditable**, não textarea: clique nela e use `type`.
  `form_input` não serve. Hashtags entram digitadas normalmente, com espaço
  entre elas; `Escape` no fim fecha o menu de sugestão.
- **O seletor de hora quase não responde a scroll** (10 ticks de roda = 1 hora).
  Clique direto nos números: a lista recentraliza no item clicado e revela os
  próximos. Clicar no item MAIS BAIXO visível avança 3 horas, então de 00 até 12
  são 4 cliques. **Tire screenshot entre os cliques**: a altura da viewport muda
  e as coordenadas saem do lugar se você encadear às cegas.
  Os minutos funcionam igual, para cima: clicar no item mais alto recua 3 passos
  de 5 minutos (45 -> 30 -> 15 -> 00).
- **Limite do uploader: 10 MB por chamada.** `src.fila --proximo` já avisa em
  `cabe_no_upload`; se for `false`, rode com `--leve`.
- **Som FUNCIONA pelo navegador, inclusive áudio original de outro criador.**
  O botão "Adicionar som" abre um painel com abas *Para você*, **Favoritos** e
  *Recente*, mais busca. Use sempre a aba **Favoritos** — o Leonardo mantém ali
  as faixas aprovadas, e a regra é usar só elas.
  Duas pegadinhas: clicar na LINHA do som só toca a prévia; quem aplica é o botão
  **Use** à direita. E o som tem que entrar **antes de agendar** — depois de
  agendado ou publicado o áudio não é mais editável, só a legenda.
  Escolha do som por post: ver `config/sons.yaml`.
- **Abra direto em `tiktok.com/tiktokstudio/upload?tab=photo`** — já cai na aba
  Fotos e economiza um clique.
- **Publicar/agendar é irreversível.** Sempre mostre a tela pronta e espere um
  "pode postar" explícito antes de clicar.

## Divisão de trabalho por custo

O caro é decidir; o barato é executar. Se for rodar com modelo mais leve,
mantenha estas duas fases separadas:

1. **Decodificar referência e escrever as cópias** (`formato.md`, `content/*.json`)
   — precisa de julgamento: recortes que não se repetem entre versões, texto que
   não parafraseia o original, número do título batendo com os itens.
2. **Renderizar, organizar a fila e subir** — mecânico, roda bem em modelo leve
   desde que este arquivo esteja carregado.

Os arquivos em `content/` são o ponto de entrega entre as duas fases.
