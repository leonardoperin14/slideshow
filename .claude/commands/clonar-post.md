---
description: Clona um post pelo LINK — baixa os slides de referência e gera cópias com as imagens do banco e texto novo
---

O usuário mandou o **link de um post** (TikTok/Instagram) e quer N cópias dele:
mesma **estrutura/formato**, mas com **as imagens do banco dele** e **texto novo escrito
por você**. Nada de copiar frase igual do original.

## Argumentos
`$ARGUMENTS` traz: `<link> [quantidade] [estilo]`. Ex.:
`https://www.tiktok.com/@fulano/photo/74123... 5 pinterest-psicologia`
- `quantidade` = quantas cópias gerar (padrão 3).
- `estilo` = pasta de imagens do banco. Se não vier, pergunte (passo 3).

Se não houver link em `$ARGUMENTS`, peça o link e pare.

## Passo a passo

### 1. Baixar o post de referência

Modo padrão, **sem navegador**:
```
.venv/Scripts/python -m src.ingest "<link>"
```
Cria `references/<slug>/` com `slide_01.jpg…` + `source.json` (legenda, autor, música do
original e qual backend funcionou). Anote o `<slug>` que o script imprimir e pule para o
passo 2.

Ele tenta três backends em ordem: `api` (API pública, é o que funciona pro TikTok),
`ytdlp` (Instagram e outros sites, aceita `--cookies chrome`) e `http` (HTML cru).
Se pedir login, tente `--cookies chrome`.

**Só se todos falharem** (API fora do ar ou limitando), caia pro navegador
(Claude in Chrome):

1. `tabs_create_mcp` + `navigate` para o link. Se cair em login/captcha, avise o usuário
   para resolver na aba e siga depois.
2. `javascript_tool` com este script (devolve as URLs na ordem dos slides):
   ```js
   (() => {
     const out = [];
     const walk = o => {
       if (!o || typeof o !== 'object') return;
       if (o.imagePost && Array.isArray(o.imagePost.images)) out.push({
         urls: o.imagePost.images.map(i => i?.imageURL?.urlList?.[0]).filter(Boolean),
         desc: o.desc || '', autor: o.author?.uniqueId || '',
         musica: [o.music?.title, o.music?.authorName].filter(Boolean).join(' - ')
       });
       Object.values(o).forEach(walk);
     };
     for (const s of document.querySelectorAll('script')) {
       const t = s.textContent || '';
       if (!t.includes('imagePost')) continue;
       const j = t.trim().startsWith('{') ? t : (t.match(/=\s*({[\s\S]+})\s*;?\s*$/) || [])[1];
       try { walk(JSON.parse(j)); } catch (e) {}
     }
     if (!out.length) out.push({
       urls: [...new Set([...document.querySelectorAll('img')]
         .map(i => i.currentSrc || i.src).filter(u => u && /tiktokcdn|cdninstagram/.test(u)))],
       desc: document.title, autor: '', musica: ''
     });
     return JSON.stringify(out[0]);
   })()
   ```
3. Escreva as `urls` (uma por linha) num `.txt` e rode:
   `.venv/Scripts/python -m src.ingest --nome <slug> --urls <arquivo.txt>`
   Depois complete o `references/<slug>/source.json` com o `desc`/`autor`/`musica` e a
   `url` original que o script devolveu.
4. Se nem assim vier (ou vierem só avatares/miniaturas), faça o fallback visual: role o
   carrossel e tire um screenshot de cada slide em `references/<slug>/`.

Sempre confira com Read as imagens baixadas: se caiu lixo (avatar, thumbnail, logo),
apague antes de seguir. Não insista mais que 2–3 tentativas — se não sair, avise o
usuário e peça os prints.

### 2. Ler e destrinchar a referência

**Antes de abrir imagem nenhuma**, veja se já existe `references/<slug>/formato.md`.
Se existir, leia esse arquivo, pule para o passo 3 e não abra os slides: a
referência já foi decodificada numa rodada anterior.

Se não existir, **nunca dê Read no slide cru sem necessidade** (~2.800 tokens
cada). Gere as miniaturas primeiro:
```
.venv/Scripts/python -m src.thumbs references/<slug> --amostra
```
`--amostra` serve para entender a composição rapidamente. Depois, gere e leia
**todas** as miniaturas para transcrever cada ideia e manter a ordem do conteúdo;
abra o slide original apenas quando a miniatura não permitir ler uma frase.
Dê Read nos arquivos de `references/<slug>/_thumbs/`.

Anote num resumo curto para o usuário:
- **formato**: capa com número na frase? lista numerada? quantos itens?
- **tom e pessoa**: acusatório, didático, provocativo? fala "você" ou "a pessoa"?
- **conteúdo na ordem**: resumo fiel de cada item numerado e do hook extra, sem
  trocar a sequência.
- **tamanho das frases**: quantas palavras por slide, em média.
- **CTA final**: o que pede (seguir/salvar/comentar)?
- **tema exato** e a **legenda/hashtags** (estão no `source.json`).

Essa estrutura e a ordem das ideias são o molde das cópias. Reescreva as frases,
mas não troque o conteúdo central.

Terminou de decodificar? Grave o resumo em `references/<slug>/formato.md` (nº de
itens, tom, tamanho das frases, tipo de fecho, total de slides). Da próxima vez
que essa referência for usada, isso poupa a leitura das imagens inteira.

### 3. Escolher o estilo de imagens
Liste o que existe:
```
.venv/Scripts/python -m src.selector
```
Se o usuário não passou o estilo, mostre a lista e pergunte qual usar (pode ser mais de
um; nesse caso o `estilo` vira uma lista no YAML). Confirme que o estilo tem imagens
suficientes: são `itens + 3` slides por post no roteiro completo (capa, hook e CTA).

### 4. Criar o template
Escreva `config/template_<slug>.yaml` (baseie-se em `config/template_exemplo.yaml`):
```yaml
nome: "<slug>"
tema: "<tema exato que você identificou nos slides>"
contexto: >
  <tom, público e pessoa verbal que você observou na referência>
estilo: "<estilo escolhido>"        # ou ["estilo_a", "estilo_b"]
referencia: "<slug>"
origem:
  url: "<link original>"
  autor: "<autor do source.json>"
replicas: <quantidade>
slides: {min: <n_itens>, max: <n_itens>}   # mesma contagem da referência
engagement_slide: true                     # hook visível no slide 4
engagement_after: 2
hashtags_base: [...]                        # adapte as do original ao tema
oferta: true                                # ou caminho para oferta própria do nicho
ctas: []                                    # ignorado com a oferta ativa
musica: "<musica_original do source.json, se houver>"
idioma: "pt-BR"
```

### 5. Escrever as cópias
Antes de escrever, consulte `config/content_engine.yaml`. Ele contém as regras
observadas de gancho, tamanho, comportamento observável, CTA e descarte. Use-o
para decidir o que replicar e o que rejeitar. Preserve as ideias e a ordem do
conteúdo, mas reescreva as frases e o CTA e use arte própria.

Gere N versões DIFERENTES em `content/<slug>.json`:
```json
{"posts": [{"title": "...", "points": ["..."],
            "engagement_hook": "...", "engagement_kind": "share ou save",
            "engagement_cta": "...", "cta": "...", "caption": "...",
            "cta_legenda": "...", "hashtags": ["#tag"]}]}
```
Regras (IMPORTANTES):
- **O CTA nunca se clona do original.** O último slide sempre fecha na oferta da
  casa: o Método Cavaleiro Branco do link da bio (`config/oferta.yaml`). Mesmo que
  a referência termine sem CTA ou peça "me segue", aqui o post termina no produto.
  O `generate.py` troca automaticamente qualquer CTA que não mencione o produto.
- O roteiro é capa/hook, dois itens, `engagement_hook` no slide 4, restante dos
  itens na mesma ordem da referência e CTA final.
- Use `engagement_kind: share` nas versões ímpares e `save` nas pares. Share deve
  induzir uma conferência com alguém sem escrever "clique para compartilhar";
  save deve explicar o motivo para consultar o post depois.
- `bonus` e `bonus_after` são campos legados. `engagement_cta` fica na legenda.
- Preserve as mesmas ideias e a mesma ordem da referência. Varie redação,
  exemplos e pequenos detalhes, sem trocar o conteúdo central.
- Cada versão pode variar a redação e os exemplos, mas não pode trocar a ideia
  nem a posição de um item da referência.
- Português do Brasil, frases curtas, diretas e específicas.
- TEXTO LIMPO: sem aspas, travessões ou reticências. Use vírgula.
- Sem numeração dentro dos `points` (o sistema põe "1.", "2." sozinho).
- Sem emojis no `title` e nos `points` (podem ir no `cta`/`caption`).
- O número no `title` (ex.: "6 sinais") tem que bater com a quantidade de `points`.

### 6. Renderizar e mostrar
```
.venv/Scripts/python -m src.generate --template config/template_<slug>.yaml --content content/<slug>.json
```
Liste os posts criados em `output/para_revisar/`. Para conferir o visual, gere as
miniaturas do post e leia **de 2 a 3**, não mais:
```
.venv/Scripts/python -m src.thumbs output/para_revisar/<post_id> --amostra
```
Priorize o formato mais arriscado (texto longo, ou o penúltimo slide, que é onde
a isca entra e a fonte pode encolher). Ele aprova movendo as pastas boas para `output/aprovado/`; depois é
`/postar` (sobe sozinho no TikTok Studio) ou `.venv\Scripts\python -m src.publisher --export`.

Se algo estiver ambíguo (estilo, quantidade, tema), pergunte antes de gerar.
