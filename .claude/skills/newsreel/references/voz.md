# Voz

Motor: **VoxCPM2** (openbmb, aberto), no ambiente `.venv-tts`. Cada fala é sintetizada separadamente, com cache: mudar uma fala ressintetiza só ela.

## Como a síntese usa o roteiro

- Texto: `voice_text` (se houver) com as trocas de `voice.pronunciations`; a emoção vira uma instrução de estilo entre parênteses no começo (o modelo não a fala).
- Semente: `seed` da fala ou 1000 + posição; `audio/seed-overrides.json` troca a semente de uma fala.
- Depois de cada fala: corte de silêncio, filtro de graves, velocidade (`voice.speed`) e loudness por fala. Entre falas, `pause_after_ms` (ou `voice.pause_ms`).
- Saída: `audio/final.wav`, `audio/report.json` e os tempos `start`/`duration` gravados em cada fala do manifesto. Não edite o manifesto enquanto a síntese roda.

## Conferência obrigatória (`nr voice-check --fix`)

A síntese às vezes embaralha uma palavra, quase sempre a primeira da fala, e o erro já está no áudio bruto. O comando transcreve cada fala isolada com o Whisper `small`, compara início (3 primeiras palavras) e fala inteira com o roteiro (mínimo 0,80 nas duas) e, com `--fix`, regrava as reprovadas com outra semente, por até 4 rodadas. O relatório guarda o hash de `final.wav`; o `validate --release` reprova sem ele ou com outro áudio.

Passar na nota não basta. **Leia o campo `heard` de todas as falas**: troca de sentido com as mesmas letras passa ("deixaram um agente comprar" → "deixaram a gente comprar", "no treino ficam" → "no trem não ficam"). Corrija reescrevendo a fala ([roteiro.md](roteiro.md) §Armadilhas), nunca baixando o limite.

Se uma fala reprova nas 4 rodadas: troque a primeira palavra, encurte a frase ou escreva o número por extenso, e rode de novo.

## Desempenho e memória

- Não rode a síntese ao mesmo tempo que um render ou com o navegador cheio de abas: o modelo pode cair ao carregar.
- Na CPU, conte ~2 falas por minuto; com GPU, bem mais. Um episódio de 10 min tem ~80 falas.
- O primeiro uso baixa o modelo se `models/voxcpm` não existir.

## Outra voz ou outro motor

Para trocar o motor, substitua `newsreel/tts.py` por um módulo com a mesma saída (`audio/final.wav`, `audio/report.json` com `turns[].mix` e os tempos `start`/`duration` gravados nas falas). O restante do pipeline não muda.
