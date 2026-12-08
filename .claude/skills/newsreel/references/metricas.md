# Métricas e aprendizado diário

Cada edição começa olhando resultados e aplica **1 ou 2 mudanças**, nunca mais: com muitas mudanças ao mesmo tempo, não se sabe o que funcionou.

## O que coletar (Studio e TikTok Studio, pelo navegador)

- **Episódios das últimas edições:** impressões, CTR das impressões, visualizações, duração média, retenção (onde cai), origem do tráfego. Compare vídeos **na mesma idade** (ex.: 17 h após publicar).
- **Teste A/B:** quando terminar, o par vencedor e a parcela de tempo de exibição de cada um.
- **Shorts:** visualizações e % que continuou assistindo, por tema e por abertura.
- **TikTok:** visualizações, curtidas, seguidores ganhos, horário de cada post.
- **Canal:** inscritos e o progresso nos requisitos do programa de parceria (horas de exibição públicas, visualizações de Shorts, seguidores no TikTok).

## Onde registrar

- `data/metricas.jsonl`: uma linha por vídeo e coleta (`data`, `video`, `idade_h`, números). Resultado de A/B com `"tipo": "ab"` e a hipótese de cada par.
- `data/hipoteses.md`: hipótese, quando começou, amostras a favor e contra, status (aberta, confirmada, encerrada).
- `performance_changes` no manifesto: o que mudou nesta edição e por quê.

## Regras de leitura

- Abaixo de **1.000 impressões** um CTR não conclui nada.
- Uma hipótese precisa de **pelo menos 3 amostras** antes de virar regra; 3 amostras contra a encerram.
- Mude uma variável por vez (título, miniatura, abertura, horário, tema). Horário e tema se confundem: rode os horários entre temas.
- Sem dados suficientes, diga isso. Não invente tendência.
- O que virar regra vai para o guia ou para uma checagem do código, e uma linha datada em `data/aprendizados.md`.
