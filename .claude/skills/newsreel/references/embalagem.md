# Embalagem: título, miniatura e teste A/B

Defina antes do roteiro: o roteiro existe para pagar a promessa.

## Título (`youtube.title` e `youtube.title_variants`)

- Entre `editorial.title_chars` (30–50 caracteres por padrão), sem sufixo com o nome do canal.
- Termo buscado ou nome reconhecível no começo. Uma promessa, verdadeira, que o vídeo cumpre nos primeiros segundos.
- 3 variantes com ângulos diferentes (ex.: ação no presente, número de resultado, consequência para quem assiste), todas verdadeiras.

## Miniatura (`thumbnail` e `thumbnail_variants`)

- Até `editorial.thumbnail_max_words` palavras que **completam** o título (não repetem), um objeto grande (ícone), sem logo, canto inferior direito livre.
- `thumbnail`: `lines` (1–3 linhas; a última fica na cor de destaque), `support` (linha pequena opcional), `icon`.
- `thumbnail_variants`: 3 itens (`id` A, B, C). A é o controle (herda `thumbnail`); B e C sobrescrevem `lines`, `icon`, `support` ou `accent`. Cada uma tem `hypothesis` própria, e o par *i* (título *i* + miniatura *i*) conta a mesma promessa.
- `nr thumbs <episode.json>` gera `deliverables/<stem>-thumb-A/B/C.png` (1920x1080), as prévias `-celular.png` (168x94) e o registro `video/thumbnail-variants.json`. Olhe as prévias: tem de dar para ler no celular.

## Teste A/B no YouTube

Um teste por episódio, modo **Título e miniatura**, 3 opções pareadas (passo a passo em [publicacao-youtube.md](publicacao-youtube.md)). O YouTube escolhe pela parcela de tempo de exibição. **Trocar título ou miniatura durante o teste o encerra.** Se o modo combinado não aparecer, use "Somente miniatura" e registre. Registre o resultado por par em [metricas.md](metricas.md) quando o teste terminar.

## Comentário fixado

`youtube.pinned_comment`: a mesma pergunta que o roteiro faz no fim, aberta e fácil de responder.
