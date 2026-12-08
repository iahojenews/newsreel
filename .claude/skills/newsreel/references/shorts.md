# Shorts

Um Short **exclusivo** para cada notícia do episódio e um para o repositório. Não é recorte do episódio: roteiro próprio, que entrega a notícia inteira sozinho, em `shorts.min_seconds`–`shorts.max_seconds` (61–90 s por padrão; o TikTok só paga vídeo com mais de 1 minuto).

## Criar e produzir

```
nr short-init --episode episodes/<data>/episode.json --slug noticia-1 --stories s-noticia
(escreva title, caption, source_ids, cover e script_turns em shorts/noticia-1/short.json)
nr produce episodes/<data>/shorts/noticia-1/short.json
nr cover episodes/<data>/shorts/noticia-1/short.json
nr description episodes/<data>/shorts/noticia-1/short.json
nr validate episodes/<data>/shorts/noticia-1/short.json --release
```
Slugs: `noticia-1`, `noticia-2`, ..., `github`. Não sintetize Shorts enquanto o episódio renderiza.

## Roteiro

1. **Primeira palavra:** um número que é *resultado* do que aconteceu ("Trinta e cinco de trezentos e vinte e dois...") ou um contraste. Número que só enumera categorias ("3 níveis") não segura.
2. O que aconteceu: quem, o quê, quando, o dado principal.
3. Prova, antes e depois, como funciona.
4. As 2 ressalvas que mudam a decisão.
5. Uma ação concreta e, se for verdade, um motivo para salvar.
6. Final que conversa com a abertura (o vídeo recomeça bem em loop).

Mesmos fatos verificados do episódio. Mesmas conferências de fala natural e de voz. Sem citar uma plataforma específica (o mesmo Short vai para YouTube, TikTok e Reels); o fim mostra o logo e `brand.follow_line`.

No Short do repositório, mostre `github.com/<dono>/<nome>` numa cena `terminal` por pelo menos 3 s e diga que o link está na descrição.

## Variedade

Formato, primeira cena e sequência de tipos mudam entre os Shorts do dia e em relação ao dia anterior (produção em série parece conteúdo repetitivo para as plataformas). Pelo menos `video.min_scene_types_short` tipos por Short.

## Capa

`cover` no `short.json`: `lines` (até 3 palavras grandes) e `icon`. `nr cover` gera a capa 1080x1920 usada no TikTok e como miniatura no YouTube.

## Teste

Quem só viu o Short consegue contar a notícia a outra pessoa?
