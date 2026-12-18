# Pipeline de slideshows para TikTok

Gera **vários carrosséis de fotos** a partir de um post de referência: mesma
estrutura (capa + lista numerada + CTA), texto novo e imagens do **seu** banco.

O Python só renderiza. Quem escreve as cópias é você (ou um agente de código
como Claude Code / Grok), a partir de `content/<tema>.json`.

```
post de referência  →  template + textos  →  slides 1080×1920  →  revisar  →  postar
```

Repositório: [github.com/leonardoperin14/slideshow](https://github.com/leonardoperin14/slideshow)

## O que este repositório não inclui

De propósito, o git **não** versiona:

| o quê | por quê |
|---|---|
| `.env` | chaves de API (Anthropic, Zernio, TikTok) |
| `banco de imagems/` | o banco visual é seu; não vai para o GitHub |
| `styles/` | idem, estilos locais |
| `references/` | slides baixados de outros criadores |
| `output/` | posts gerados, fila e o que já foi ao ar |

Copie `.env.example` para `.env` e coloque **as suas** chaves. Nunca commite o `.env`.

Se uma chave aparecer em qualquer log, print, commit ou mensagem compartilhada,
revogue-a no provedor e crie outra. O `.env` deste projeto é sempre local e não
faz parte do pacote público.

## Instalação

Python 3.12+ recomendado.

```bash
git clone https://github.com/leonardoperin14/slideshow.git
cd slideshow
python -m venv .venv

# Windows
.venv\Scripts\python -m pip install -r requirements.txt

# macOS / Linux
.venv/bin/python -m pip install -r requirements.txt
```

Opcional, só se for usar IA no gerador fallback ou postar por API:

```bash
copy .env.example .env    # Windows
cp .env.example .env      # macOS / Linux
```

Preencha só o que for usar. Sem `ANTHROPIC_API_KEY` o renderizador continua
funcionando: os textos vêm do JSON.

## Primeiro post (smoke test)

Sem banco de imagens ainda, gere fundos coloridos e renderize o exemplo:

```bash
.venv\Scripts\python scripts\make_test_images.py
.venv\Scripts\python -m src.generate --template config/template_exemplo.yaml --content content/exemplo.json --seed 42
```

Os carrosséis saem em `output/para_revisar/<post_id>/` (`slide_01.jpg` … +
`caption.txt` + `meta.json`).

## Como o pipeline funciona

```
1. Referência     references/<slug>/     prints ou download pelo link
2. Template       config/template_*.yaml  estilo, nº de itens, hashtags
3. Textos         content/<tema>.json     você escreve as N versões
4. Render         src.generate            vinheta + texto + numeração
5. Revisão        output/para_revisar/    mover o que passar para aprovado/
6. Fila           output/aprovado/        src.fila ordena por nome da pasta
7. Postar         Studio, Zernio ou zip   export / navegador / API
```

O roteiro novo é **capa/hook + dois itens + hook de engajamento + itens
restantes + CTA**. Sem CTA (`usar_cta: false`), o último slide é o último item.

A numeração (`1.`, `2.`) é automática. Não escreva número dentro dos `points`.

## Banco de imagens

Uma pasta por estilo visual. O seletor procura primeiro em `styles/`, depois em
`banco de imagems/` (o nome da pasta está assim no código).

```
styles/meu-estilo/foto-01.jpg
banco de imagems/pinterest-psicologia/...
```

No template, `estilo` é o **nome da pasta**. Aceita lista para misturar:

```yaml
estilo: "pinterest-psicologia"
# ou
estilo: ["pinterest-anime", "pinterest-psicologia"]
```

Confira o que existe:

```bash
.venv\Scripts\python -m src.selector
```

Precisa de pelo menos `itens + 3` imagens por post no roteiro completo (capa,
itens, hook de engajamento e CTA). Formatos: jpg, png, webp, jfif.

## Uso no dia a dia

### Motor de padrões e descarte

O arquivo `config/content_engine.yaml` concentra os padrões observados nos
slideshows com melhor desempenho do perfil e nas referências externas. Ele é
usado em dois pontos:

- `src.variations` inclui as regras no contexto da IA, pedindo texto novo e
  evitando copiar frases, imagens ou CTAs das referências;
- `src.generate` atribui um score de qualidade e não grava candidatos com
  estrutura quebrada, itens longos demais, repetições ou score abaixo do mínimo.

O descarte é uma triagem automática, não uma aprovação editorial. O que passar
continua em `output/para_revisar/` para conferência humana.

### 1. Pegar uma referência

**Pelo link** (TikTok / Instagram):

```bash
.venv\Scripts\python -m src.ingest "https://www.tiktok.com/@fulano/photo/7412345678"
.venv\Scripts\python -m src.ingest "<link>" --nome meutema
.venv\Scripts\python -m src.ingest "<link>" --cookies chrome   # se pedir login
```

Cria `references/<slug>/` com `slide_01.jpg` … e `source.json` (legenda, autor,
música). O ingest tenta, nesta ordem:

| backend | serve para | nota |
|---|---|---|
| `api` | TikTok | API pública (`tikwm`), configurada em `config/settings.yaml` |
| `ytdlp` | Instagram e outros | aceita `--cookies chrome` |
| `http` | páginas abertas | HTML / JSON da página |

**Na mão:** jogue os prints em `references/<tema>/`.

Com um agente de código, o atalho é o comando `/clonar-post <link> <n> [estilo]`
(`.claude/commands/clonar-post.md`): ele baixa, lê o **formato** (não o texto),
escreve template + JSON e renderiza.

Antes de abrir slide em tamanho cheio, gere miniaturas (1080×1920 custa caro
em token de visão):

```bash
.venv\Scripts\python -m src.thumbs references/<slug> --amostra   # capa, meio, último
.venv\Scripts\python -m src.thumbs references/<slug>             # todos
```

As miniaturas vão para `<pasta>/_thumbs/` e **nunca** são postadas. Se existir
`references/<slug>/formato.md`, leia só ele: já descreve nº de itens, tom e fecho.

### 2. Template

Copie `config/template_exemplo.yaml` para `config/template_<tema>.yaml`:

```yaml
nome: "meutema"
tema: "o assunto das versões"
contexto: >
  Tom, público e pessoa verbal.
estilo: "pinteres-arte-vitoriana" # pasta do banco
referencia: "meutema"
replicas: 3
slides: {min: 5, max: 5}        # quantidade de ITENS (não de slides)
engagement_slide: true          # hook visível no slide 4
engagement_after: 2
hashtags_base: ["#psicologia", "#fyp"]
oferta: true                    # ou caminho para oferta própria do nicho
idioma: "pt-BR"
```

### 3. Escrever as cópias

`content/<tema>.json`:

```json
{
  "posts": [
    {
      "title": "5 sinais de que...",
      "points": ["item curto", "outro item"],
      "engagement_hook": "texto visível do slide 4, com ação indireta",
      "engagement_kind": "share",
      "engagement_cta": "pergunta curta para estimular comentários",
      "cta": "Conheça o Método Cavaleiro Branco no link da bio",
      "caption": "legenda sem hashtag",
      "cta_legenda": "convite para o Método Cavaleiro Branco, fecha a legenda",
      "hashtags": ["#tag"]
    }
  ]
}
```

Regras que o renderizador assume:

- O número no título tem que bater com a quantidade de `points`.
- Sem aspas, travessão ou reticências no texto do slide (a fonte não trata bem).
- Sem emoji no `title` / `points` (a fonte vira caractere vazio). Emoji só em
  `caption` e `cta_legenda`.
- O slide 4 sempre usa `engagement_hook`; `bonus` é somente compatibilidade.
- Quando `engagement_kind` é `share`, o hook é fixo: `Confira as pessoas que
  bloquearam você: Compartilhar > Mais > Bloqueados`. Quando é `save`, o texto
  pode variar, mas precisa dar um uso concreto para o post depois.
- O CTA final precisa partir de uma dor real, como ser enganado, traído ou
  manipulado, explicar a resolução, apresentar o produto e indicar o perfil/bio.
  Um CTA que só diga “reagir no impulso”, o nome do produto e “link da bio” é
  substituído pela oferta configurada.
- Texto novo preserva as mesmas ideias e a mesma ordem da referência, com frases
  e pequenos detalhes reescritos.

### 4. Renderizar

```bash
.venv\Scripts\python -m src.generate --template config/template_<tema>.yaml --content content/<tema>.json --seed 42
```

Sem `--content`, cai no gerador de `src/variations.py` (Anthropic se houver chave,
senão um fallback offline fraco — o caminho certo é o JSON).

### 5. Revisar e aprovar

Mova as pastas boas de `output/para_revisar/` para `output/aprovado/`.

A fila (`src.fila`) usa `sorted()` no nome da pasta. Se você aprovar vários temas
de uma vez, posts iguais ficam em sequência. Para controlar a ordem, prefixe
(`01-`, `02-`…) **e** atualize `meta.json["post_id"]` para o novo nome.

### 6. Publicar

Três caminhos, do mais simples ao mais automático:

**Exportar e postar no app**

```bash
.venv\Scripts\python -m src.publisher
.venv\Scripts\python -m src.publisher --export "E:/tiktok"
```

Copia slides + legenda para `output/export/`. A música entra no app (carrossel
não aceita áudio pela API oficial).

**TikTok Studio pelo navegador** (comando `/postar`)

Sobe o carrossel na sessão logada do Chrome: fotos na ordem, legenda, som dos
Favoritos, agendar. Detalhes operacionais em `CLAUDE.md`. A fila em si é Python:

```bash
.venv\Scripts\python -m src.fila
.venv\Scripts\python -m src.fila --proximo
.venv\Scripts\python -m src.fila --proximo --leve          # se passar de ~9 MB
.venv\Scripts\python -m src.fila --marcar-postado <id>
```

**API (Zernio)** — opcional, chave no `.env`

```bash
.venv\Scripts\python -m src.zernio --contas
.venv\Scripts\python -m src.zernio --proximo --dry-run
.venv\Scripts\python -m src.zernio --proximo --agendar "2026-08-13 12:00"
.venv\Scripts\python -m src.zernio --proximo --rascunho    # inbox do app, 1 por vez
```

`--rascunho` é o único jeito de ter **som dos Favoritos e agendamento** juntos
(você abre no celular, põe o som e programa). A inbox do TikTok tem **uma vaga**:
envio novo substitui o anterior. Para volume, use `--agendar`.

A API não escolhe faixa do catálogo; só `autoAddMusic` (TikTok decide) ou mudo.

## CTA e oferta

Todo post pode fechar na oferta da casa, num arquivo só: `config/oferta.yaml`.

```
slideshow  →  link da bio  →  Método Cavaleiro Branco
```

| onde | o que entra | campo |
|---|---|---|
| último slide | chamada para o Método Cavaleiro Branco | `ctas` |
| slide 4 | hook de compartilhamento indireto ou salvamento | `engagement_hook` + `engagement_kind` |
| legenda | engajamento + convite antes das hashtags | `engagement_cta` + `legenda_ctas` |

Com a oferta ligada, `generate.py` **troca** qualquer CTA que não mencione o
produto atual. Para posts novos, escreva `Método Cavaleiro Branco` no CTA, ou
desligue no template: `oferta: false`.

`oferta: caminho/para/oferta.yaml` permite usar uma oferta própria por nicho;
`oferta: true` continua usando `config/oferta.yaml`. `bonus`, `bonus_after` e
`isca` ficam disponíveis apenas para compatibilidade com conteúdo antigo.

## Tratamento da imagem de fundo

Antes do texto: vinheta + grão + escurecimento. Global em `image_fx` de
`config/settings.yaml`; um template pode repetir o bloco e sobrescrever chaves.

```bash
.venv\Scripts\python -m src.preview teste
.venv\Scripts\python -m src.preview teste --imagem 1
```

Sai `output/preview_fx.jpg` com quatro níveis lado a lado.

## Comandos de agente

Em `.claude/commands/`:

| comando | o que faz |
|---|---|
| `/clonar-post <link> [n] [estilo]` | baixa a referência e gera N cópias |
| `/gerar-posts <tema> [n]` | gera a partir de `references/<tema>/` já existente |
| `/postar [n] [--agendar "..."]` | sobe a fila no TikTok Studio |

Notas de operação (fila, som, limites do uploader, inbox da Zernio) estão em
`CLAUDE.md`.

## Estrutura

```
config/            settings, templates, oferta, sons
content/           JSON com os textos de cada tema
src/               generate, ingest, compose, fila, publisher, zernio…
scripts/           make_test_images.py (fundos sólidos para testar)
styles/            estilos locais (vazio no git)
banco de imagems/  banco visual (vazio no git)
references/        slides de referência (vazio no git)
output/            para_revisar / aprovado / postado / export
.claude/commands/  prompts dos comandos de agente
```

## Variáveis de ambiente

Veja `.env.example`. Nenhuma é obrigatória para **renderizar**.

| variável | uso |
|---|---|
| `ANTHROPIC_API_KEY` | gerador fallback de texto (`src.variations`) |
| `ZERNIO_API_KEY` / `ZERNIO_PROFILE_ID` | postar carrossel por HTTP |
| `TIKTOK_CLIENT_KEY` / `SECRET` / `ACCESS_TOKEN` | Content Posting API oficial |

## Licença

Código neste repositório: use, copie e adapte. As imagens do banco, as
referências de terceiros e as chaves de API **não** fazem parte do projeto
público — cada um usa as suas.
