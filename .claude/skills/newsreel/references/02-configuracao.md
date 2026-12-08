# Configuração do canal

Tudo o que é do seu canal fica em `config/channel.json` (fora do Git). O que você não definir vem de `config/channel.example.json`. Ao mudar algo aqui, nada no código precisa mudar.

## Campos

| Bloco | Campo | Para que serve |
|---|---|---|
| `channel` | `name`, `handle` | nome do canal na tela, no fim dos Shorts e no histórico |
| | `promise` | a promessa do canal em uma frase; guia pauta, título e roteiro |
| | `language`, `timezone` | idioma da transcrição e fuso do dia de cobertura |
| | `audience` | para quem o roteiro fala |
| `host` | `name`, `role`, `tone` | o narrador. Ele narra e explica; não é especialista nem testa produtos |
| `voice` | `reference_wav`, `speed`, `cfg`, `steps`, `pause_ms` | voz (ver [voz.md](voz.md)) |
| | `pronunciations` | `{"grafia": "como falar"}`; troca só na entrada da síntese, a legenda fica com a grafia certa |
| `brand` | `logo` | SVG do logo (fundo transparente, cor clara). Vazio = nome do canal em texto |
| | `colors` | 9 cores: fundo, superfície, primária, acento, destaque, bom, ruim, texto, texto suave |
| | `fonts.display`, `fonts.body` | famílias com arquivo `.ttf` em `brand/fonts/` (o nome do arquivo começa com a família) |
| | `follow_line` | frase do fim dos Shorts ("Siga para ...") — sem citar uma plataforma, porque o Short vai para várias |
| | `music` | trilha opcional (arquivo com licença de uso); entra baixa e abaixa sozinha quando há fala |
| `editorial` | `max_duration_seconds` | teto do episódio |
| | `min_words` | piso de palavras por pauta (principal, outra notícia, repositório, especial) |
| | `title_chars`, `thumbnail_max_words` | limites de título e de texto na miniatura |
| | `forbidden_closings` | frases de despedida que o validador reprova |
| | `legal_notice` | aviso de uso de IA: a última fala do episódio e o fim da descrição |
| | `repo_segment` | liga o quadro diário de um repositório em alta |
| `shorts` | `min_seconds`, `max_seconds` | duração do Short (o TikTok só paga vídeo acima de 1 min) |
| `links` | `shortener`, `short_domain` | `none` ou o nome do encurtador que você usa no navegador, e o domínio dele |
| | `utm_source` | acrescentado a todo link que sai do canal |
| `schedule` | horários | produção (noite anterior), publicação do episódio e dos Shorts |
| `platforms` | `youtube`, `tiktok`, `substack` | liga cada plataforma, categoria, playlists e horários |
| `video` | `min_scene_types_*`, `burn_captions_episode` | variedade mínima de cenas; legenda queimada no episódio |

## Contas e logins

A publicação acontece no **Chrome da pessoa**, com a extensão Claude in Chrome, nas contas já logadas. O agente nunca digita senha nem resolve CAPTCHA.

1. Instale a extensão Claude in Chrome e conecte ao Claude Code.
2. Faça login no YouTube Studio (no canal certo), no TikTok Studio e na sua newsletter/podcast, se for usar.
3. Para os Shorts aparecerem ligados ao episódio, o canal precisa ter acesso a recursos intermediários do YouTube (verificação por telefone).
4. Crie as playlists no YouTube e ponha os nomes exatos em `platforms.youtube.playlists`.

## Identidade

- Paleta: escolha um fundo escuro e duas cores vivas (primária e acento) com bom contraste com o texto. O motor de cenas deriva os tons intermediários.
- Fontes: qualquer `.ttf` livre (Google Fonts, licença OFL). Uma para títulos (pesada, condensada ajuda) e uma para textos.
- Miniatura: sem logo; o canto inferior direito fica livre (o YouTube põe a duração ali).
