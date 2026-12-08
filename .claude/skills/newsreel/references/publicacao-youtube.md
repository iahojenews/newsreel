# Publicação no YouTube

Duas formas, escolhidas em `platforms.youtube.publish_via`:

| | `browser` (padrão) | `api` |
|---|---|---|
| Como | o agente usa o Chrome logado, pela extensão Claude in Chrome | `nr publish-youtube`, pela YouTube Data API v3 |
| Precisa | só o navegador logado | projeto no Google Cloud + cliente OAuth |
| Teste A/B, tela final, comentário fixado, Vídeo relacionado | sim | não (ficam em `distribution_pending` e são feitos pelo navegador) |
| Roda sem navegador aberto | não | sim |

Nas duas, só publique unidade aprovada em `nr validate --release` e com autorização (pedido do dono ou rotina autorizada).

## Pela API

### Configurar uma vez
1. No Google Cloud Console, crie um projeto e ative a **YouTube Data API v3**.
2. Configure a tela de consentimento OAuth (tipo Externo, com o seu e-mail como usuário de teste) e crie um **ID do cliente OAuth do tipo "App para computador"**. Baixe o JSON para `~/.newsreel/client_secret.json` (fora do repositório).
3. `.venv/Scripts/pip install -r install/requirements-api.txt` (no macOS/Linux, `.venv/bin/pip`).
4. Em `config/channel.json`: `"publish_via": "api"` e, se quiser, `api.privacy` (`schedule` agenda no horário de `schedule`; `private` deixa como rascunho privado para você publicar; `public` publica na hora).
5. Na primeira execução o navegador abre para você autorizar o canal; o token fica em `~/.newsreel/youtube-token.json`.

**Limites que você precisa conhecer (confira a documentação atual do YouTube):**
- Projeto de API **não verificado** (criado depois de 28/07/2020) envia vídeos que ficam **presos como privados** até o projeto passar pela auditoria do YouTube (formulário de auditoria e conformidade da API). Até lá, use `browser` ou `api.privacy: private` e publique pelo Studio.
- A API tem cota diária; um envio de vídeo consome uma parte grande dela. Episódio + 3 ou 4 Shorts por dia costuma caber, mas confira a cota do seu projeto.
- Trocar miniatura exige o canal verificado por telefone.

### Enviar
```
nr publish-youtube episodes/<data>/episode.json --dry-run      (mostra o pedido, sem enviar)
nr publish-youtube episodes/<data>/episode.json
nr publish-youtube episodes/<data>/shorts/noticia-1/short.json
```
O comando roda `validate --release`, recusa unidade já enviada, envia o vídeo (retomável), aplica título, descrição, tags, categoria, idioma, conteúdo sintético, "não é para crianças", agendamento e notificação (`notify_episode` / `notify_shorts`), miniatura (só episódio), legendas e playlists (`platforms.youtube.playlists` aceita o ID `PL...` ou o título exato). Grava `youtube.video_id`, `url`, `scheduled_for` e `published_via` no manifesto. O que a API não faz vai para `distribution_pending`: faça pelo navegador com as seções abaixo (Teste A/B, Tela final, Comentário fixado, Shorts ligados ao episódio).

## Pelo navegador

Sem API nem Google Cloud: o agente usa o **Chrome da pessoa**, logado no canal, pela extensão Claude in Chrome (ferramentas `mcp__claude-in-chrome__*`).

### Antes de começar

- Abra `platforms.youtube.studio_url` e confira que é o canal certo (nome e foto no canto). Vídeo de outro canal abre como "Ops! Algo deu errado".
- Extensão desconectada, navegador fechado ou pedido de senha: não envie; conclua o resto e diga o que falta.
- Nunca clique em botão que abre o seletor de arquivos do sistema: os arquivos entram pelo campo da página, como abaixo.
- Não use "Publicar mesmo assim": se a verificação de direitos ainda roda, espere.

### Enviar um arquivo grande

A extensão envia até ~10 MB por chamada, então o arquivo vai em partes e é remontado na página:

1. `nr split-upload --file <mp4> --name <data>-episodio` → guarde `sha256` e a lista `parts`.
2. Na página do Studio, crie um campo temporário (`javascript_tool`):
   ```js
   window.__parts=[];const i=document.createElement('input');i.type='file';i.id='nr-part';i.setAttribute('aria-label','newsreel parte');i.style.cssText='position:fixed;left:0;top:0;width:20px;height:20px;opacity:.01;z-index:99999';i.addEventListener('change',()=>window.__parts.push(...i.files));document.body.appendChild(i);
   ```
3. Ache o campo (`find` "newsreel parte") e envie **uma parte por chamada, em ordem**, com `file_upload` (fora de `browser_batch`). Não recarregue a aba: isso apaga as partes.
4. Remonte e confira: `window.__f=new File(window.__parts,'<nome>.mp4',{type:'video/mp4'})`, calcule o SHA-256 com `crypto.subtle.digest` e compare com o do passo 1. Diferente: pare.
5. **Criar → Enviar vídeos**, e entregue o arquivo ao campo do diálogo:
   ```js
   const inp=document.querySelector('input[name=Filedata]');const dt=new DataTransfer();dt.items.add(window.__f);inp.files=dt.files;inp.dispatchEvent(new Event('change',{bubbles:true}));
   ```
6. No fim, `nr split-upload --name <mesmo nome> --clean`.

### Preencher

- Título e descrição (`deliverables/...-descricao.txt`) nos campos `#textbox`: selecione o conteúdo por `Range` e digite; não use Ctrl+A em campo vazio (pode digitar "a"). Leia o campo de volta.
- Miniatura: a variante A (`outputs.thumbnail`), pelo campo de arquivo da miniatura.
- Playlists de `platforms.youtube.playlists`. Em "Mostrar mais": conteúdo alterado/sintético = **sim**, idioma, categoria (`platforms.youtube.category`), tags, "não é para crianças".
- **Visibilidade:** programe para `schedule.publish_episode_at` do dia da edição (foque o campo de hora por script, `focus()` + `select()`, e digite). Se o horário já passou, Público na hora. Antes de confirmar, leia data e hora na tela.
- **Notificações:** o YouTube envia no máximo 3 notificações por canal a cada 24 h e pode suspendê-las se o canal publicar vários vídeos de uma vez. Só o episódio notifica. Em cada Short, desmarque "Publicar no feed de inscrições e notificar inscritos" e programe nos horários de `schedule.publish_shorts_at`.
- Grave `youtube.video_id`, `youtube.url`, `youtube.scheduled_for` (ou `shorts[]` com `slug`, `video_id`, `url`).

## Depois do envio do episódio

1. **Legendas:** Detalhes → Legendas → Enviar arquivo → Com marcação de tempo → o `.srt` de `outputs.captions`. Antes, neutralize o seletor nativo: `HTMLInputElement.prototype.click` que não abre para `type=file`, e use `file_upload` no campo. Não use "Editar legendas" (abre a transcrição automática).
2. **Teste A/B:** Detalhes → Teste A/B → **Título e miniatura** → para A, B, C, cole o título e envie a miniatura correspondente. Confira que os pares não trocaram. Registre `youtube.ab_test` (`mode`, `pairs`). Sem o modo combinado: "Somente miniatura" + registro em `distribution_pending`.
3. **Tela final:** elemento Vídeo com **um vídeo escolhido** (`youtube.end_screen.video_id`, o mesmo que a última fala cita) + Inscrever-se, nos últimos 15–20 s.
4. **Comentário fixado:** quando o vídeo estiver público, publique `youtube.pinned_comment` pelo canal e fixe. Programado: registre como pendente.

## Shorts ligados ao episódio

Todo Short leva o episódio do dia em **Vídeo relacionado**. O episódio programado não aparece no seletor até ficar público, então isso se faz na manhã seguinte ou na etapa 0 da próxima rotina (`nr related` lista os pendentes):
1. Abra o Short no Studio → Vídeo relacionado → escolha o episódio **por script dentro do diálogo de seleção** (clique por coordenada já pegou o vídeo errado) → Salvar.
2. Recarregue e confira o título exibido; só então grave `shorts[i].related_video` com o ID do episódio.

## Conferência final

Recarregue a página de edição e confira título, descrição, playlists, miniatura, legenda e visibilidade. Só então informe o link.
