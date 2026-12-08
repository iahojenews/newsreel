# Como contribuir

Obrigado pelo interesse. O newsreel é um pipeline de vídeo local conduzido por um agente; contribuições boas costumam ser uma checagem nova que evita um erro real, um tipo de cena, um publicador ou suporte a outro idioma.

## Ambiente
```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
cd engine && npm ci && cd ..
python -m unittest discover -s tests -t .
ruff check newsreel tests
python -m newsreel demo        # confere cenas e render de ponta a ponta
```

## Regras
- Uma regra editorial nova muda **três lugares no mesmo PR**: o código que a confere, o guia em `.claude/skills/newsreel/references/` que a explica e um teste.
- Não afrouxe um limite (voz, cena parada, título, link) para um caso passar; corrija a causa.
- Nada de dado de canal real em exemplos além do que já está em `examples/openui` (ver `examples/LICENSE-MEDIA.md`).
- Python 3.10–3.12; sem dependência paga por padrão. Integração com serviço externo entra como opcional (`[project.optional-dependencies]`).
- Textos de documentação em português do Brasil; mensagens de commit podem ser em português ou inglês.

## Relatar problemas
Abra uma issue com o comando, a saída de `newsreel doctor` e o erro. Não cole tokens, `client_secret.json` nem `config/channel.json` com dados pessoais.
