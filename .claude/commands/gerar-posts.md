---
description: Gera posts de slideshow para TikTok a partir de slides de referência (sem API key)
---

Você é o motor de conteúdo deste pipeline de slideshows para TikTok. O usuário quer
gerar posts em carrossel (lista numerada) sem usar API — VOCÊ escreve os textos e o
Python renderiza.

## Argumentos
`$ARGUMENTS` traz: `<tema> [quantidade]`. Ex.: `manipulacao 5`.
- `<tema>` = nome da pasta em `references/<tema>/` e o prefixo dos arquivos de config/content.
- `quantidade` = quantas versões gerar (padrão 3, se não vier).

Se `$ARGUMENTS` estiver vazio, pergunte qual tema usar e liste as pastas em `references/`.

## Passo a passo

1. **Ler as referências**: use a ferramenta Read em cada imagem de `references/<tema>/`
   (slides de exemplo). Extraia mentalmente o título (capa) e a lista de itens de cada uma.
   Se a pasta não existir ou estiver vazia, avise o usuário e pare.

2. **Conferir o template**: leia `config/template_<tema>.yaml` (estilo, ctas, hashtags_base,
   musica, slides.min/max). Se não existir, crie um a partir de `config/template_exemplo.yaml`
   ajustando `estilo`, `tema` e `referencia`. O `estilo` é o nome de uma pasta de imagens —
   rode `.venv/Scripts/python -m src.selector` para ver as disponíveis (em `styles/` e no
   `banco de imagems/`). Pode ser uma lista: `estilo: ["pinterest-anime", "pinterest-psicologia"]`.
   Se o estilo não existir ou tiver poucas imagens (precisa de `itens + 3` por post no roteiro completo), avise.

   Se o usuário mandar um **link** de post em vez de prints, use `/clonar-post <link>`.

3. **Escrever as variações**: gere N versões DIFERENTES sobre o MESMO tema das referências,
   reescritas com ângulos/exemplos próprios (nada de copiar frase igual, nada de repetir
   entre versões). Cada versão respeita `slides.min`–`slides.max` itens. Escreva em
   `content/<tema>.json` neste formato:
   ```json
   {
     "posts": [
       {
         "title": "frase de capa que anuncia a lista (curta e chamativa)",
         "points": ["item 1 (curto, ~3 linhas)", "item 2", "..."],
         "engagement_hook": "texto visível do slide 4, com compartilhamento indireto ou salvamento com motivo",
         "engagement_kind": "share ou save",
         "engagement_cta": "pergunta curta para a legenda",
         "cta": "chamada final para o Método Cavaleiro Branco (ver config/oferta.yaml)",
         "caption": "legenda do post, 1-2 frases, sem hashtags",
         "cta_legenda": "convite para o Método Cavaleiro Branco, fecha a legenda",
         "hashtags": ["#tag1", "#tag2"]
       }
     ]
   }
   ```
   Regras de escrita (IMPORTANTE):
   - **O post existe para gerar interesse e clique no link da bio** para o Método
     Cavaleiro Branco. Leia `config/oferta.yaml`: o `cta` deve mencionar o nome
     do produto e deixar claro onde a pessoa encontra a oferta.
   - O roteiro obrigatório é capa/hook, dois pontos, `engagement_hook` no slide 4,
     restante dos pontos na mesma ordem da referência e CTA final.
   - Use `engagement_kind: share` nas versões ímpares e `save` nas pares. O hook
     de share deve dar um motivo para conferir com alguém, sem escrever "clique
     para compartilhar". O hook de save deve explicar para que consultar depois.
   - `bonus` é somente legado. `engagement_cta` fica na legenda e não substitui
     o texto visível do slide 4.
   - Português do Brasil, frases curtas, diretas e específicas.
   - TEXTO LIMPO: evite aspas (`" "`), travessões (`—`, `-`) e reticências. Prefira frases
     corridas com vírgula. Ex.: em vez de `"Você exagera" — pra te invalidar`, escreva
     `Dizem que você exagera pra te invalidar`.
   - Sem numeração dentro do texto (o sistema adiciona "1.", "2." sozinho).
   - Sem emojis no `title` e nos `points` (podem ir no `cta`/`caption`).
   - O número no `title` (ex.: "6 sinais") DEVE bater com a quantidade de `points`.
   - Antes de escrever, consulte `config/content_engine.yaml`: ele é a fonte das regras
     de padrão e descarte. Priorize promessa específica, comportamento observável e
     itens de 8–12 palavras; descarte capa genérica, texto longo, certeza clínica e CTA precoce.
   - Preserve as mesmas ideias e a mesma ordem da referência. Varie a redação,
     exemplos e pequenos detalhes entre versões, sem trocar o conteúdo central.

4. **Renderizar**: rode
   `.venv/Scripts/python -m src.generate --template config/template_<tema>.yaml --content content/<tema>.json`

5. **Mostrar para aprovação**: liste os posts gerados em `output/para_revisar/` e, se útil,
   use Read em 1–2 slides para o usuário conferir o visual. Ele aprova movendo as pastas
   boas para `output/aprovado/`; depois é só rodar `/postar` (sobe no TikTok Studio pelo
   navegador) ou `python -m src.publisher --export` pra postar na mão.

Não invente conteúdo fora do tema das referências. Se algo estiver ambíguo (tema, estilo,
quantidade), pergunte antes de gerar.
