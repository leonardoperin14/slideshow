---
description: Sobe os posts aprovados no TikTok Studio pelo navegador (upload, legenda e agendamento) e arquiva a pasta
---

Você vai postar (ou agendar) os slideshows já aprovados usando a sessão logada do
usuário no Chrome, em https://www.tiktok.com/tiktokstudio/upload. O objetivo é o
usuário não precisar mais baixar foto no celular nem montar o post na mão.

## Argumentos
`$ARGUMENTS` pode trazer: `[quantidade] [--agendar "AAAA-MM-DD HH:MM"] [--intervalo <horas>]`
- `quantidade` = quantos posts subir nesta rodada (padrão: 1).
- `--agendar` = agenda em vez de publicar na hora. Com `--intervalo` (padrão 24h),
  cada post seguinte é agendado nessa distância do anterior.
- Sem `--agendar`, o post é publicado imediatamente **após confirmação do usuário**.

## Antes de tudo

1. Rode `.venv/Scripts/python -m src.fila` para ver a fila. Se estiver vazia, avise
   que é preciso mover pastas de `output/para_revisar/` para `output/aprovado/` e pare.
2. Para cada post da rodada, pegue os dados prontos:
   ```
   .venv/Scripts/python -m src.fila --proximo
   ```
   Devolve JSON com `post_id`, `slides` (caminhos absolutos, na ordem),
   `caption`, `musica` e `cabe_no_upload`. Se `cabe_no_upload` for `false`, rode de
   novo com `--leve` (comprime os slides em `<pasta>/upload/`).

## Subir o post

3. `tabs_context_mcp` e depois `navigate` para `https://www.tiktok.com/tiktokstudio/upload`.
   Tire um screenshot. Se cair em tela de login/captcha, **pare e peça** para o usuário
   logar na aba; não tente resolver captcha.
4. **Clique na aba "Fotos" antes de qualquer coisa.** O Studio abre em "Vídeos" e o
   input de foto só passa a existir depois de trocar de aba (a URL vira
   `...upload?tab=photo`). Sem isso o post não entra em modo carrossel.
   Depois ache o input com `find` ("file input for selecting photos") e use
   **`file_upload`** com a lista `slides` do JSON, na ordem — nunca clique no botão de
   upload (abre um diálogo nativo que trava a sessão).
   - Se o `file_upload` recusar os caminhos, peça ao usuário para conectar a pasta
     `output/` à sessão do Chrome (ou copie os slides pra pasta de uploads da sessão).
   - Confira pelo screenshot que o TikTok entrou no modo **foto/carrossel** e que a
     ordem dos slides bateu com `slide_01…slide_NN`. Se embaralhou, reordene arrastando
     antes de seguir.
5. Legenda: o campo "Descrição" é **contenteditable, não textarea** — `form_input`
   não funciona nele. Clique no campo e use `computer type` com o `caption` do JSON.
   As hashtags podem ir na mesma digitação, separadas por espaço; `key Escape` no
   fim fecha o menu de sugestão. Confira por screenshot que entraram como hashtag.
   (O campo "Adicione um título chamativo", de 90 caracteres, é opcional: deixe vazio.)
6. **Som (obrigatório, e antes de agendar).** Depois de agendado o áudio não é
   mais editável, então isso não pode ficar para depois.
   O `meta.json` do post já traz o campo `som`, vindo da rotação em
   `config/sons.yaml` — não escolha faixa por conta própria.
   Clique em "Adicionar som", vá na aba **Favoritos** e ache a faixa do campo
   `som` (a busca do painel ajuda). Clique no botão **Use** da linha; clicar na
   linha em si só toca a prévia.
   Confirme por screenshot que o bloco "Som" passou a mostrar a faixa e que a
   prévia à direita cita o nome dela.
   Se a faixa não estiver em Favoritos, **pare e pergunte** — a regra da casa é
   usar só som favoritado.
7. Configurações do post: não mexa em nada além do necessário. Não aceite termos,
   não troque configuração de conta e não ative nada novo sem perguntar.

## Publicar ou agendar

8. Com `--agendar`: em "Configurações > Quando publicar", marque **Programar**.
   Aparecem dois campos, hora e data.
   **O seletor de hora quase não responde a scroll** (10 ticks de roda = 1 hora).
   Clique direto no número mais distante que estiver visível na coluna: a lista
   recentraliza nele e revela os próximos, então em 2 ou 3 cliques você chega em
   qualquer hora. Depois clique no minuto e clique fora para fechar o seletor.
   Se a fila foi organizada com `agendar_para` no `meta.json`, use essa data/hora;
   senão, o primeiro na data passada e os seguintes somando `--intervalo`.
9. **Antes de clicar em Publicar/Agendar, pare e mostre ao usuário**: screenshot da
   tela, `post_id`, legenda final e data/hora. Só clique depois de um "pode postar"
   explícito. Publicar é irreversível — nunca clique por conta própria.
10. Depois que a tela confirmar o envio, registre:
    ```
    .venv/Scripts/python -m src.fila --marcar-postado <post_id> [--agendado "AAAA-MM-DD HH:MM"]
    ```
    Isso move a pasta para `output/postado/` e evita repostar o mesmo material.

11. Repita para os próximos posts da rodada (`--proximo` sempre devolve o primeiro
    da fila, e o passo 10 é o que faz a fila andar). Ao final, feche as abas que você
    criou e relate: o que subiu, o que ficou agendado pra quando, e o que faltou
    (música, por exemplo).

## Limites
- Não mais que 2–3 tentativas por obstáculo: se o TikTok Studio mudar de layout,
  travar ou pedir verificação, pare, explique o que viu e devolve pro usuário.
- Nunca poste conteúdo que não veio de `output/aprovado/`.
- Nunca digite senha, e-mail ou código de verificação: peça pro usuário fazer isso.
