# Publicação no TikTok (pelo navegador)

Os mesmos Shorts, no TikTok Studio (`platforms.tiktok.upload_url`), na conta logada no Chrome. Liga com `platforms.tiktok.enabled`.

## Navegador ou API

O newsreel publica no TikTok pelo navegador. Existe a Content Posting API oficial, mas ela exige um app registrado no portal de desenvolvedores do TikTok, e até o app passar pela auditoria os posts saem só como privados. Se você tiver um app auditado, contribua com um publicador no mesmo molde de `newsreel/youtube_api.py`.

## Monetização (confira no app; as regras mudam)

O programa de recompensas do TikTok paga só vídeo com **mais de 1 minuto**, original, numa conta pessoal elegível, com mínimos de seguidores e de visualizações nos últimos 30 dias. Por isso os Shorts têm 61–90 s desde o primeiro dia: o acervo já vale quando a conta entrar.

## Enviar

1. Partes de 9 MB remontadas na página, como no YouTube ([publicacao-youtube.md](publicacao-youtube.md) §Enviar), entregues ao `input[accept="video/*"]` da página de envio. Nunca abra o seletor nativo.
2. Legenda no campo `[contenteditable=true]`: 2–4 frases da notícia, a fonte (link com UTM ou curto, [links.md](links.md)) e 3–5 hashtags (`platforms.tiktok.hashtags` + tema), digitando cada hashtag e apertando Esc para fechar a sugestão. Sem citar outra plataforma.
3. "Editar capa" → "Carregar capa" com a capa do Short (neutralize o seletor nativo antes, como nas legendas do YouTube).
4. "Exibir mais" → ligar **Conteúdo gerado por IA**.
5. **Programar** num horário próprio (abaixo). O seletor de hora: role o item até a vista e clique no número. Antes de agendar, leia data e hora na tela. Botão final: **Agendar**.
6. A lista de Publicações pode levar ~30 s para mostrar o post: recarregue antes de concluir que falhou. Registre em `shorts[].tiktok` (`scheduled_for`, `url`, `caption`).

## Horários: hipótese primeiro, dado depois

Comece com `platforms.tiktok.slots_weekday` / `slots_weekend`. Confira os agendamentos já existentes antes de escolher. Rode o horário entre temas (o mesmo tema não fica sempre no mesmo horário), senão horário e assunto se confundem. Registre cada post em `data/tiktok-posts.jsonl` e decida só depois de pelo menos 3 posts por horário ([metricas.md](metricas.md)).

Conta nova tem um teto de distribuição inicial, qualquer que seja o horário: não conclua nada das primeiras semanas.
