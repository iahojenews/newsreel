# newsreel

Um canal diário de notícias em vídeo, produzido na sua máquina por um agente de IA.

Todo dia o agente (Claude Code) apura as notícias de um tema, escreve o roteiro, gera a narração com a sua voz, monta um episódio 16:9 com cenas animadas e Shorts verticais, faz miniaturas para teste A/B e programa a publicação no YouTube, no TikTok e num podcast. O pacote `newsreel` faz a parte mecânica e **reprova** o que costuma dar errado: fato fora da data, fala que a voz sintética embaralhou, cena parada, texto fora do quadro, link sem fonte.

Tudo roda localmente, com ferramentas abertas e sem API paga:

| Parte | Ferramenta |
|---|---|
| Voz (clonada da sua referência) | [VoxCPM2](https://github.com/OpenBMB/VoxCPM) |
| Conferência da voz e legendas | [Whisper](https://github.com/openai/whisper) |
| Cenas e render | [HyperFrames](https://www.npmjs.com/package/hyperframes) + GSAP + Iconify |
| Áudio (master -14 LUFS) | FFmpeg |
| Publicação e métricas | Chrome com a extensão Claude in Chrome |
| Rotina diária | tarefa agendada do Claude Code |

## Começar

```powershell
git clone https://github.com/iahojenews/newsreel.git
cd newsreel
powershell -ExecutionPolicy Bypass -File install\install.ps1      # -Cuda se tiver GPU NVIDIA
```
macOS/Linux: `bash install/install.sh`.

Depois abra a pasta no Claude Code e peça: **"configure o meu canal"**, **"produza a edição de hoje"** ou **"agende a rotina diária"**. A skill em [`.claude/skills/newsreel/SKILL.md`](.claude/skills/newsreel/SKILL.md) conduz cada etapa:

1. [Instalação](.claude/skills/newsreel/references/01-instalacao.md) e teste com `examples/demo`
2. [Configuração](.claude/skills/newsreel/references/02-configuracao.md): nome, tema, voz, cores, fontes, plataformas, horários
3. [Rotina diária](.claude/skills/newsreel/references/03-rotina.md): métricas e comentários → apuração → embalagem → roteiro → voz → cenas → render → Shorts → publicação
4. [Agendamento](.claude/skills/newsreel/references/agendamento.md)

## Comandos

```
python -m newsreel doctor                 confere a instalação
python -m newsreel init                   cria a edição do dia
python -m newsreel produce <unidade>      checagens, voz, conferência, legendas, cenas e render
python -m newsreel thumbs <episódio>      miniaturas A/B/C
python -m newsreel validate <unidade> --release
```
Lista completa: `python -m newsreel -h`.

## Responsabilidade

- **Voz:** clone apenas a sua voz ou a de quem autorizou por escrito. Marque o conteúdo como gerado/alterado por IA nas plataformas.
- **Fatos:** o agente só publica fato com fonte e data verificadas, mas a responsabilidade editorial é de quem publica. Revise.
- **Plataformas:** a publicação usa o seu navegador logado; respeite os termos de cada plataforma. Senhas, CAPTCHA e verificação em duas etapas ficam com você.

## Licença

Código sob [MIT](LICENSE). Modelos e bibliotecas baixados pelo instalador têm licenças próprias (VoxCPM2 e HyperFrames: Apache-2.0; Whisper: MIT; fontes Sora e Manrope: OFL); confira-as antes de uso comercial.

---

**English summary.** newsreel turns a local machine into a daily AI news video channel: an agent (Claude Code) researches, scripts and publishes; the `newsreel` Python package handles local TTS (VoxCPM2), Whisper-based voice QA, HyperFrames scene rendering, -14 LUFS mastering, A/B thumbnails and release validation. Docs are in Portuguese (pt-BR); see `.claude/skills/newsreel/SKILL.md`.
