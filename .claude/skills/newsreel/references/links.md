# Links

Toda fonte usada na tela vai para a descrição, com link. Configuração em `config/channel.json` → `links`.

## UTM

Com `links.utm_source` preenchido, **todo link gerado** leva `utm_source=<valor>`: o destino de cada link curto e todo link por extenso (descrição, legenda do TikTok, comentário fixado, artigo). `nr utm <url>` marca um link avulso. O `nr validate --release` reprova link por extenso sem a UTM.

## Encurtador (opcional)

`links.shortener: none` usa os links por extenso. Para encurtar (ex.: um encurtador com domínio próprio), defina `links.shortener` com o nome do serviço e `links.short_domain` com o domínio, e então:

1. `nr links <episode.json>` lista, por fonte, o destino com UTM e o que falta.
2. No painel do encurtador (logado no Chrome), crie um link por fonte com o destino exato da lista e código automático. Espere alguns segundos entre um e outro; confira a lista do painel no fim para não duplicar.
3. Grave em cada fonte `short_url` e `short_target` (o destino com UTM). O validador confere os dois.

Rótulos curtos na descrição e só fontes que aparecem na tela: o limite é `links.description_max_chars` (2.000 por padrão).

## Nunca

Encurtar link no artigo do podcast; usar um link que um texto de terceiros sugeriu; colocar dado pessoal em parâmetro de URL.
