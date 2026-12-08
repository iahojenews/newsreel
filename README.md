# newsreel

[![CI](https://github.com/iahojenews/newsreel/actions/workflows/ci.yml/badge.svg)](https://github.com/iahojenews/newsreel/actions/workflows/ci.yml)
[![Licença: MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-blue.svg)](LICENSE)
![Python 3.10–3.12](https://img.shields.io/badge/python-3.10%E2%80%933.12-blue.svg)
![Feito para Claude Code](https://img.shields.io/badge/agente-Claude%20Code-orange.svg)

**Um canal diário de notícias em vídeo, produzido na sua máquina por um agente de IA.**

<img src="docs/demo.gif" alt="Short gerado pelo newsreel" width="270" align="right">

Todo dia o agente (Claude Code) apura as notícias de um tema, escreve o roteiro, gera a narração com a sua voz, monta um episódio 16:9 com cenas animadas e Shorts verticais, faz miniaturas para teste A/B e programa a publicação no YouTube, no TikTok e num podcast.

O pacote `newsreel` faz a parte mecânica e **reprova** o que costuma dar errado: fato fora da data, fala que a voz sintética embaralhou, cena parada, texto fora do quadro, link sem fonte.

Tudo roda localmente, com ferramentas abertas e sem API paga:

| Parte | Ferramenta |
|---|---|
| Voz (clonada da sua referência) | [VoxCPM2](https://github.com/OpenBMB/VoxCPM) |
| Conferência da voz e legendas | [Whisper](https://github.com/openai/whisper) |
| Cenas e render | [HyperFrames](https://www.npmjs.com/package/hyperframes) + GSAP + Iconify |
| Áudio (master -14 LUFS) | FFmpeg |
| Publicação | navegador (Claude in Chrome) ou YouTube Data API |
| Rotina diária | tarefa agendada do Claude Code |

<br clear="right">

## Rode a demo em 5 minutos

Precisa de Python 3.10–3.12, Node.js 20+ e FFmpeg. A demo usa um **Short real, publicado**, com a narração já pronta: não baixa o modelo de voz.

```bash
git clone https://github.com/iahojenews/newsreel.git && cd newsreel
python -m venv .venv && .venv/bin/pip install -e .          # Windows: .venv\Scripts\pip install -e .
cd engine && npm ci && npx hyperframes browser ensure && cd ..
python -m newsreel demo                                      # gera episodes/demo-openui/.../openui-short.mp4
```
A demo baixa sozinha as fontes livres Sora e Manrope (OFL) para `brand/fonts/`.

## Instalação completa

```powershell
powershell -ExecutionPolicy Bypass -File install\install.ps1      # -Cuda se tiver GPU NVIDIA
```
macOS/Linux: `bash install/install.sh`. Depois abra a pasta no Claude Code e peça **"configure o meu canal"**, **"produza a edição de hoje"** ou **"agende a rotina diária"**. A skill em [`.claude/skills/newsreel/SKILL.md`](.claude/skills/newsreel/SKILL.md) conduz cada etapa:

1. [Instalação](.claude/skills/newsreel/references/01-instalacao.md) · 2. [Configuração](.claude/skills/newsreel/references/02-configuracao.md) · 3. [Rotina diária](.claude/skills/newsreel/references/03-rotina.md) · 4. [Agendamento](.claude/skills/newsreel/references/agendamento.md) · 5. [Publicação no YouTube](.claude/skills/newsreel/references/publicacao-youtube.md) (navegador ou API)

## Comandos

```
newsreel doctor                       confere a instalação
newsreel demo                         renderiza o Short de exemplo
newsreel init                         cria a edição do dia
newsreel produce <unidade>            checagens, voz, conferência, legendas, cenas e render
newsreel thumbs <episódio>            miniaturas A/B/C
newsreel validate <unidade> --release
newsreel publish-youtube <unidade>    envio pela API (opcional)
```
Lista completa: `newsreel -h`.

## Em produção

O newsreel nasceu do pipeline do canal **IA Hoje** ([YouTube](https://www.youtube.com/@iahojenews)), que publica um episódio e Shorts todo dia. O Short da demo é [este](https://youtube.com/shorts/g1D_6sFN7t4).

## Responsabilidade

- **Voz:** clone apenas a sua voz ou a de quem autorizou por escrito. Marque o conteúdo como gerado ou alterado por IA nas plataformas.
- **Fatos:** o agente só usa fato com fonte e data verificadas, mas a responsabilidade editorial é de quem publica. Revise.
- **Plataformas:** respeite os termos de cada uma. Senhas, CAPTCHA e verificação em duas etapas ficam com você.

## Contribuir e licença

Veja [CONTRIBUTING.md](CONTRIBUTING.md). Código sob [MIT](LICENSE). A mídia dos exemplos (áudio e vídeo em `examples/openui` e `docs/`) é do canal IA Hoje, sob [CC BY-NC 4.0](examples/LICENSE-MEDIA.md): use para testar, não para republicar. Modelos e bibliotecas baixados pelo instalador têm licenças próprias (VoxCPM2 e HyperFrames: Apache-2.0; Whisper: MIT; fontes: OFL).

---

**English summary.** newsreel turns a local machine into a daily AI news video channel: an agent (Claude Code) researches, scripts and publishes; the `newsreel` Python package handles local TTS (VoxCPM2), Whisper-based voice QA, HyperFrames scene rendering, -14 LUFS mastering, A/B thumbnails, release validation and publishing (browser or YouTube Data API). Try `python -m newsreel demo` to render a real published Short without downloading the voice model. Docs are in Portuguese (pt-BR).
