# Agendamento da rotina

A rotina diária roda sozinha como **tarefa agendada do Claude Code** (app desktop: Agendadas → Nova tarefa; ou `/schedule`). Alternativa: Agendador de Tarefas do Windows / cron chamando `claude -p "<prompt>"` na raiz do repositório.

## Horários (de `config/channel.json` → `schedule`)

- `produce_at`: a rotina começa (ex.: 23:00, cobrindo o dia que termina).
- `publish_episode_at`: o episódio é **programado** para esse horário na plataforma.
- `publish_shorts_at`: horários espaçados dos Shorts, sem notificação.
- `weekly_edition_day`: nesse dia a edição é o estudo da semana (`kind semana`).

## Prompt da tarefa

Use [templates/scheduled-task.md](../templates/scheduled-task.md): ele manda ler `SKILL.md`, seguir [03-rotina.md](03-rotina.md) da etapa 0 à publicação e registrar o que ficou pendente.

## Autorização

Publicar, programar e responder comentários são ações externas. A tarefa só as faz se o dono escreveu a autorização no próprio prompt da tarefa (o modelo traz a frase). Sem ela, a rotina para em `validate --release` e deixa tudo pronto para publicar.

Permissões: a tarefa roda sem ninguém para aprovar comandos. Libere só o necessário em `.claude/settings.local.json` (Python do `.venv`, `node`, `ffmpeg`, ferramentas do Chrome); não desligue as conferências do pacote. Senha, CAPTCHA e verificação em duas etapas param a rotina: ela registra a pendência e segue.

## Conferir

Depois da primeira execução, leia o relatório da tarefa, `episodes/<data>/episode.json` (`distribution_pending`) e o Studio.
