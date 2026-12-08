# Rotina diária: da coleta à publicação

A rotina roda na noite anterior (`schedule.produce_at`) e deixa a edição programada para a manhã seguinte (`schedule.publish_episode_at`). Siga as etapas em ordem. Se uma etapa externa falhar (navegador fechado, login expirado), conclua o resto, registre em `distribution_pending` no manifesto e diga exatamente o que faltou.

## Datas

- Execução entre 12h e 23h59 do dia D: cobertura = D, edição e publicação = D+1. Entre 0h e 11h59: cobertura = ontem, edição = hoje. `nr init` sem `--today` aplica essa regra no fuso do canal.
- Se a edição existe e está `complete` com os vídeos publicados, pare e informe. Se existe incompleta, retome sem sobrescrever nem duplicar envio.
- Pastas com sufixo (`AAAA-MM-DD-especial-tema`) são especiais; não são retomadas pela rotina diária.
- **Edição semanal** (`schedule.weekly_edition_day`): `nr init --kind semana`. É um estudo, não um compilado: 4 a 6 histórias da semana, um fio que as liga, roteiro e cenas novos (nada reaproveitado dos episódios da semana), pelo menos metade de análise. Pauta principal `kind: explainer` com `event_key: semana:<AAAA-Snn>`; cada fato da semana entra como `kind: context` ancorado nela, com as fontes da edição de origem.

## Etapa 0 — Resultados e comentários (antes de tudo)

1. `nr related`: para cada Short publicado sem "Vídeo relacionado", ligue-o ao episódio no Studio ([publicacao-youtube.md](publicacao-youtube.md)) e grave `shorts[].related_video`.
2. Colete as métricas das últimas edições (YouTube e TikTok) e o progresso de monetização, conforme [metricas.md](metricas.md). Escolha **1 ou 2 mudanças** para esta edição a partir das hipóteses abertas e registre em `performance_changes`. Sem dados suficientes, diga isso e não tire conclusão.
3. Leia, registre e trate os comentários novos ([comentarios.md](comentarios.md)). Erro apontado tem prioridade máxima.

## Etapa 1 — Apuração

`nr doctor`, `nr init`, depois apure conforme [apuracao.md](apuracao.md): varredura ampla, fontes primárias, data de cada fato verificada, exclusões registradas, evidências em `research/`. Rode `nr history <episode.json>` para não repetir pauta de edições anteriores. Escolha **1 ou 2 notícias para aprofundar** + (se `repo_segment`) **um repositório em alta**, conforme [roteiro.md](roteiro.md) §Profundidade. A **história principal** é a que rende a promessa mais forte e verdadeira: ela abre o episódio e dá o título.

## Etapa 2 — Embalagem antes do roteiro

Defina título, 3 variantes de título + miniatura e a pergunta do comentário fixado conforme [embalagem.md](embalagem.md). O roteiro é escrito para pagar a promessa do título.

## Etapa 3 — Roteiro do episódio

Escreva `script_turns` e `script/dossier.json` conforme [roteiro.md](roteiro.md). Cada fala já sai com `voice_text`, `emotion`, `pause_after_ms`, `story_ids`, `source_ids` e `scenes` ([cenas.md](cenas.md)). Antes de gastar a síntese:

```
nr check-speech episodes/<data>/episode.json
nr check-voice-text episodes/<data>/episode.json
nr check-depth episodes/<data>/episode.json
```
Reescreva até os três aprovarem. Leia o roteiro em voz alta uma vez.

## Etapa 4 — Produção do episódio

```
nr produce episodes/<data>/episode.json
```
Faz voz, conferência da voz (regrava com outra semente o que não bater), legendas alinhadas, cenas e render com master a -14 LUFS. Ele para na primeira falha e diz o que corrigir. Depois:

1. **Leia o `heard` de todas as falas** em `audio/voice-check.json`. A nota passa falas que trocaram o sentido ("um agente" ouvido como "a gente", "de IA" como "de A"). Reescreva a fala (outra palavra no começo, sigla por extenso) e rode `nr produce` de novo: só as falas mudadas são sintetizadas.
2. Inspecione quadros: `nr snapshot <unidade> --at <s>` no meio de cada cena dos 2 primeiros minutos e em cada troca de pauta; depois, quadros do MP4 final. Texto cortado, número intermediário errado num contador, fonte que não aparece: corrija e renderize de novo.
3. `nr thumbs` (miniaturas A/B/C e prévias de celular). Olhe as prévias 168x94: o texto tem de ser lido.
4. Capítulos com os tempos reais (`chapters`), links ([links.md](links.md)), `nr description`.
5. QA real em `qa.*` (o que foi conferido e como), `deliverables/QA.md`, `nr validate episodes/<data>/episode.json --release`. Só então `status: complete`.

## Etapa 5 — Shorts

Um Short exclusivo por notícia e um pelo repositório, conforme [shorts.md](shorts.md): `nr short-init`, roteiro próprio (não é recorte), `nr produce`, `nr cover`, `nr description`, `nr validate --release`.

## Etapa 6 — Publicação

Só com tudo aprovado e com a autorização de publicar (pedido do dono ou rotina autorizada):
1. Episódio no YouTube, programado, com notificação; teste A/B; tela final; legendas ([publicacao-youtube.md](publicacao-youtube.md)). Com `platforms.youtube.publish_via: api`, envie com `nr publish-youtube` e faça pelo navegador só o que ficou em `distribution_pending`.
2. Shorts no YouTube (pelo navegador ou `nr publish-youtube`), sem notificação, em horários espaçados; depois no TikTok em horários próprios ([publicacao-tiktok.md](publicacao-tiktok.md)).
3. Podcast/newsletter, se ligado: `nr cover --podcast`, `nr article`, mesmo MP4 e mesmo horário do YouTube ([publicacao-podcast.md](publicacao-podcast.md)).
4. Grave IDs, URLs e horários no manifesto; apague as partes temporárias (`nr split-upload --name <x> --clean`).

## Relatório final

Informe: data coberta, pautas e história principal, duração, títulos e miniaturas testados, resultado de cada conferência (fala natural, profundidade, voz), links e horários de cada vídeo, o que mudou por causa de métricas e comentários, respostas publicadas e sugeridas, o que ficou em `distribution_pending` e o caminho dos arquivos. Acrescente o que aprendeu em `data/aprendizados.md` (uma linha por aprendizado, com data).
