# Podcast e newsletter (Substack ou similar)

Opcional (`platforms.substack.enabled`). O episódio completo — nunca os Shorts — vira um post de podcast com **o mesmo MP4 do YouTube**, um artigo completo com as fontes e o **mesmo horário** do YouTube.

## Artigo

Escreva `script/article.json` (formato no topo de `newsreel/article.py`): `subtitle` (até 200 caracteres), `lead`, uma seção por pauta (`story_id`, `heading`, `paragraphs`, `takeaways`) e `closing`. Todos os campos de parágrafo são **listas de textos** (um texto solto sairia uma letra por linha).

- Mesmos fatos verificados; pode ter mais detalhe que a fala, nunca fato novo sem apuração.
- Cada seção segue a história da pauta; a análise aparece como "a nossa leitura".
- Links por extenso (com UTM, o script acrescenta), nunca encurtados.

```
nr cover episodes/<data>/episode.json --podcast     (capa quadrada 1500x1500, "T<ano> · EP <dia do ano>")
nr article episodes/<data>/episode.json             (deliverables/<stem>-article.html e -article.json)
```

Não há API pública do Substack para criar posts: a publicação é pelo navegador. Em plataformas de podcast com API ou feed RSS próprio, o `deliverables/<stem>-article.json` e o MP4 já trazem tudo de que um publicador precisa.

## Publicar (Substack, conferido; outras plataformas são parecidas)

1. Painel de podcast → **Novo episódio**. Envie o MP4 em partes pelo `input[type=file]` que aceita `video/*` (mesmo método do YouTube). Espere o processamento.
2. Título = título do YouTube, sem data; subtítulo = `subtitle`.
3. Corpo: envie o `.html` pelo campo temporário, leia com `File.text()` e cole no editor principal com `ClipboardEvent('paste')` (`text/html`). Existe um segundo editor (notas do RSS): não cole nele. Confira o número de `h2` (seções + "Todas as fontes") e de links.
4. **Metadados do episódio**: Temporada = `season` (o ano), Episódio = `episode` (dia do ano da publicação), Tipo = `episode_type` (Full; Bonus em especial), Arte = a capa quadrada.
5. Na tela de publicação: todos podem ver, áudio no feed RSS ligado, **desmarque "clipes para Shorts"**, e agende para `youtube.scheduled_for`. Leia data e hora antes de confirmar. Nunca "Enviar a todos agora" fora do horário.
6. Se aparecer integração automática com o YouTube ("Upload para o YouTube"), **não acione**: duplicaria o vídeo no canal.
7. Grave `substack` no manifesto (`post_id`, `edit_url`, `scheduled_for`, `season`, `episode`, `status`). Falha vai para `distribution_pending`.

Não mude configurações da publicação (preço, domínio, e-mail) nem apague posts.
