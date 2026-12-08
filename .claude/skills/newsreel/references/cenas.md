# Cenas

Nada de cartela de texto: cada fala mostra um objeto que faz o que a frase diz, e cada ação entra na palavra falada. O motor (`newsreel/scenes.py`) monta o episódio 16:9 (objeto à direita, título à esquerda) e o Short 9:16 (objeto no centro, legenda grande embaixo) com o mesmo formato de roteiro.

## Formato

```json
{"id": "t07", "text": "O plano grátis caiu de cem para vinte mensagens.", "story_ids": ["s-noticia"], "source_ids": ["s1"],
 "scenes": [{"type": "strike", "title": "Grátis ficou *menor*", "at": "plano", "on": ["cem", "vinte"],
             "before": {"value": "100", "label": "mensagens antes"}, "after": {"value": "20", "label": "mensagens agora"}}]}
```
- `at`: palavra em que a cena entra (padrão: início da fala). `on`: palavras, em ordem, que disparam cada ação. `beats`: até 2 palavras com ênfase de câmera.
- Palavra que não é falada (conforme a transcrição) reprova o build. Use palavras que a transcrição escreve igual ao roteiro.
- Uma fala sem `scenes` continua a cena anterior. A primeira fala precisa de cena.
- `*trecho*` no título ganha o destaque em degradê. Título curto (cabe em 2 linhas no Short, 3 no episódio).
- `source_ids` da fala viram o crédito "Fonte: ..." na tela, até mudar a fonte. Toda fala de notícia importante tem fonte.

## Tipos

Lista completa, com os campos, no topo de `newsreel/scenes.py`. Escolha pelo sentido da frase:

| Frase fala de... | Tipo |
|---|---|
| um número que é resultado | `counter` (`reveal: true` mostra o número só quando é dito) |
| várias coisas virando uma | `merge` |
| algo substituindo outros | `replace` |
| coisas entrando num computador | `device` |
| desligar, bloquear, permissões | `switches` |
| preços, planos, valores | `price` |
| alcance em pessoas ou aparelhos, porcentagem | `phones` |
| dois lados, antes e depois lado a lado | `split` |
| comandos, endereços, datas, versões | `terminal` |
| comparação de grandezas | `towers` |
| um que coordena muitos | `network` |
| passo a passo, processo | `flow` |
| valor que mudou | `strike` |
| prós e contras, peso de cada lado | `weigh` |
| abertura, CTA, aviso legal | `brand` |

## Regras que o build confere

- No máximo 3,6 s sem nenhuma ação (fora de cenas `brand`): acrescente uma cena ou palavras em `on`.
- Variedade mínima de tipos (`video.min_scene_types_episode`, `..._short`); no episódio, dois tipos iguais seguidos reprovam.
- Texto que não cabe reprova: encurte (valores de até ~12 letras em `price` e `counter`).
- Data, versão e faixa ("60 a 90 dias") vão em `terminal`: `counter` e `price` animam números e mostrariam valores intermediários.

## Inspeção

O manifesto não prova os pixels. Antes do render, `nr snapshot <unidade> --at <s>` no meio de cada cena dos primeiros 2 minutos e em cada troca de pauta; depois do render, extraia quadros do MP4 (`ffmpeg -ss <s> -i video.mp4 -frames:v 1 quadro.png`). Procure texto cortado, crédito de fonte ausente, número errado durante a animação, objeto que contradiz a frase.

## Criar um tipo novo

Quando a pauta pede um objeto que nenhum tipo mostra: escreva uma função `def nome(p, s, t, e, js)` em `scenes.py` seguindo as existentes (HTML do objeto + animação GSAP presa a `s['marks']`), registre em `SCENES` e em `SOUND`, e teste com `nr build` + `nr snapshot`. Use só as cores da paleta (as de referência no código são trocadas pelas do canal). Nada de `Math.random`, `Date.now` ou timers: tudo é função do tempo da timeline.
