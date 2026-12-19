# Delivery languages

The repository is in English. The **delivery language** is what the audience sees and hears: set it in `channel.language` (`config/channel.json`) or per edition in the manifest's `language`. `nr locales` lists what is available; `nr doctor` checks the configured one.

## What the locale file controls (`newsreel/locales/<code>.json`)

| Key | Used by |
|---|---|
| `whisper` | transcription language for the voice check and captions |
| `decimal`, `thousands`, `percent_words` | how numbers are read in scenes and compared in the voice check |
| `speech.*` | `nr check-speech`: written-style markers, long lead-ins, number words, passive voice, preposition chains, adverbs, clitics |
| `voice.*` | `nr check-voice-text`: allowed fillers, contractions (spoken vs written form), number words |
| `boilerplate`, `link_in_description` | `nr check-depth`: what is not counted as a repeat, and how "link in the description" is said |
| `type.negations`, `type.units` | captions ([shorts.md](shorts.md) §Captions): negations take the accent colour; a unit stays in the caption group of its number |
| `labels` | on-screen "Source:", description headings, article headings, podcast cover tag, Shorts' closing line |
| `defaults` | `forbidden_closings`, `legal_notice` and `follow_line` when the config leaves them empty |

A code with a region (`en-GB`, `pt-PT`) falls back to the base file (`en`, `pt`) when there is no exact file. Shipped: `en`, `pt-BR`, `es`.

## Adding a language

1. Copy `newsreel/locales/en.json` to `<code>.json` (e.g. `es.json`).
2. Translate the word lists with a native speaker's judgment: written-style markers are the connectives that sound like an essay when spoken; fillers are the light ones a host would say; contractions map spoken forms to written ones.
3. Translate `labels` and `defaults` (the legal notice must say the video uses AI voice and visuals).
4. Add tests in `tests/test_checks.py` (one sentence that passes, one written-style connective that fails, one voice text with a contraction that passes) and run the whole suite.
5. Check that the brand fonts cover the language's characters.

## Pitfalls of the synthetic voice, by language

Collected from real episodes. Read the `heard` field of every turn; these are the usual meaning changes.

**Portuguese (pt-BR)**
- "agente" after an article or verb can become "a gente": prefer "um agente de inteligência artificial", "ter um agente".
- "de IA", "a IA" after a preposition can become "de A": write "inteligência artificial" in full there.
- "apagar" can become "a pagar"; two numbers in a row blend ("vinte e cem dólares" became "duzentos"): separate them ("vinte dólares por mês, e o plano maior, cem").
- "O ... é" at the start can become "era": start with the subject's name or another word.

**English**
- Homophones swap silently ("their/there", "two/too", "right/write"); the score passes them, the `heard` field shows them.
- Numbers next to each other blend ("twenty to thirty" can come out as "twenty-two thirty"): use "between twenty and thirty".
- Acronyms said as words or letters vary between seeds: set the pronunciation in `voice.pronunciations` ("SQL": "sequel" or "S Q L").
