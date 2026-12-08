# Roteiro

O roteiro é ouvido, não lido. Cada pauta é uma história e cada fala soa como conversa. O episódio agrega valor próprio: explicar, comparar e dizer o que fazer — nunca só ler notícias (as plataformas não monetizam conteúdo "reutilizado" ou "inautêntico").

## Estrutura do episódio

| Trecho | O que entrega |
|---|---|
| 0–5 s | prova a promessa do título com as mesmas palavras-chave (o fato mais forte, com número se houver) |
| 5–15 s | o que está em jogo para quem assiste |
| 15–30 s | o laço: o que o episódio vai responder |
| 45–90 s | identificação em uma frase: canal, narrador e o dia coberto (dia da semana e data, sem fuso) — só depois da primeira entrega |
| corpo | 1 ou 2 notícias aprofundadas + o repositório; re-gancho a cada 60–90 s; o melhor momento perto de 2/3 |
| meio | um pedido curto de inscrição logo depois da primeira grande entrega |
| fim | feche a ideia em 1–2 frases, faça a pergunta para os comentários (a mesma de `youtube.pinned_comment`) e aponte **um** vídeo relacionado do canal (`youtube.end_screen.video_id`); a última fala é o `legal_notice` |

Sem despedida ("recapitulando", "para resumir", "por último", "então é isso": o validador reprova). Sem enchimento: o tamanho vem das perguntas respondidas, até `editorial.max_duration_seconds`.

## Cada pauta é uma história

Fato surpreendente (com o número de resultado) → prova → antes e depois → como funciona, com um caso narrado do começo ao fim → as 2 ressalvas que mudam a decisão → o que fazer hoje. Pelo menos 40% de análise própria: o que muda, para quem, risco ou custo, recomendação concreta. Para ferramenta, diga sempre se é grátis, se funciona no celular e se está disponível no país do público. Abra pela dor do dia a dia e use uma metáfora antes da sigla.

Teste final: quem ouviu consegue explicar a notícia a outra pessoa, dizer se vale usar e qual é o primeiro passo?

## Profundidade (`script/dossier.json`, conferido por `nr check-depth`)

Cada notícia incluída responde a 9 perguntas; o repositório, a 8. Para cada uma, as falas que respondem e as fontes:

```json
{"stories": {
  "s-noticia": {
    "o_que_e": {"turns": ["t04"], "source_ids": ["s1"]},
    "contexto": {"turns": ["t06", "t07"], "source_ids": ["s2"]},
    "custo": {"nao_apurado": "procurei na página de preços e no anúncio; a empresa não divulgou valores"},
    "...": {}
  }}}
```
Notícia: `o_que_e`, `contexto` (histórico de quem está por trás), `como_funciona` (caso narrado), `diferencial`, `custo`, `disponibilidade`, `riscos` (com caso real), `em_aberto`, `o_que_fazer`. Repositório: `problema`, `o_que_e` (comparado a algo conhecido), `exemplo_uso`, `para_quem`, `como_comecar`, `requisitos_custo`, `ressalvas`, `endereco`. Algumas não aceitam "não apurado" (o comando diz quais).

Pisos de palavras por pauta em `editorial.min_words` (contam as falas da pauta e dos contextos ancorados nela). O repositório mostra `github.com/<dono>/<nome>` numa cena `terminal` e uma fala vizinha diz que o link está na descrição. Frases repetidas dos 7 episódios anteriores reprovam: a análise tem de ser nova.

## Fala natural (`nr check-speech`)

- Uma ideia por frase, até ~18 palavras (24 reprova). Quem fez o quê primeiro; voz ativa.
- No máximo 2 números por frase; arredonde.
- Nada de conectivo de redação ("entretanto", "vale ressaltar", "nesse sentido", "trata-se"), parênteses, ponto e vírgula, barra, "etc.".
- Não comece 3 falas seguidas com a mesma palavra.

## Texto da voz (`nr check-voice-text`)

Cada fala tem dois textos: `text` (legenda e tela, grafia correta) e `voice_text` (o que vai para a síntese, escrito como se fala: "pra", "tá", vírgula para respirar, até ~3 vícios leves por minuto como "olha", "né"). O texto da voz diz o mesmo que a legenda, com todos os números e nomes. Mais:
- `emotion`: `neutra`, `curiosidade`, `confianca`, `surpresa`, `suspense`, `calma` ou `leveza` (vira uma instrução de estilo para a voz).
- `pause_after_ms`: 0 a 700, conforme a intenção (pergunta e virada pedem pausa maior).

## Armadilhas da voz sintética (português)

A síntese erra mais na primeira palavra da fala e em palavras que soam como outras. Escreva para evitar:
- "agente" depois de artigo ou verbo pode virar "a gente": prefira "um agente de inteligência artificial", "ter um agente".
- "de IA", "a IA" depois de preposição pode virar "de A": escreva "inteligência artificial" por extenso nesses casos.
- "apagar" pode virar "a pagar"; dois números seguidos se misturam ("vinte e cem dólares" vira "duzentos"): separe ("vinte dólares por mês, e o plano maior, cem").
- Se o número da primeira palavra some, comece com uma palavra curta antes dele ("Só trinta e seis por cento...").
- Siglas e nomes estrangeiros: ponha a pronúncia em `voice.pronunciations`.
