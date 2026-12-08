"""Conferências do roteiro antes da voz (português do Brasil).

1. Fala natural: o roteiro é ouvido, não lido. Aponta frase longa, conectivo de redação, voz passiva,
   cadeia de "de", número demais na mesma frase e sinal que a voz não fala.
2. Texto da voz: `voice_text` (como se fala) diz o mesmo que `text` (legenda), com `emotion` e
   `pause_after_ms` válidos.
3. Profundidade: cada pauta responde ao dossiê (`script/dossier.json`), tem palavras suficientes e não
   repete frases dos episódios anteriores; o repositório mostra o endereço na tela.

Os relatórios gravam o hash do texto: se o roteiro mudar depois, a validação manda conferir de novo.
Outros idiomas: as regras de 1 e 2 são do português; para outro idioma, ajuste WRITTEN, NUMW e FORMAS.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import re
from pathlib import Path

from .util import cfg, norm_words, read, write

# ---------------------------------------------------------------- 1. fala natural
LONG_HARD, LONG_SOFT, SOFT_SHARE, SOFT_MIN = 24, 18, .08, 3
WRITTEN = [r'entretanto', r'todavia', r'contudo', r'ademais', r'outrossim', r'mediante', r'visando', r'respectivamente',
           r'supracitad\w*', r'(?:o|a|os|as) qua(?:l|is)', r'cuj[oa]s?', r'haja vista', r'(?:vale|cabe|é importante) (?:ressaltar|destacar|salientar|mencionar)',
           r'nesse sentido', r'neste sentido', r'no que tange', r'no tocante', r'acerca d[eoa]s?', r'sendo que', r'tendo em vista', r'a nível de',
           r'enquanto que', r'trata-se', r'encontra-se', r'destaca-se', r'observa-se', r'verifica-se', r'nota-se', r'percebe-se',
           r'por conseguinte', r'em suma', r'em síntese', r'outrora', r'doravante', r'deveras', r'porquanto', r'conquanto']
OPENERS = ('segundo ', 'de acordo com', 'com base', 'pela ', 'pelo ', 'por meio', 'diante ', 'apesar ', 'após ', 'em meio', 'conforme ',
           'durante ', 'além d', 'no caso', 'em relação', 'com relação', 'quanto a', 'para além')
NUMW = set('dois duas três tres quatro cinco seis sete oito nove dez onze doze treze catorze quatorze quinze dezesseis dezessete dezoito dezenove vinte trinta '
           'quarenta cinquenta sessenta setenta oitenta noventa cem cento duzentos trezentos quatrocentos quinhentos seiscentos setecentos oitocentos '
           'novecentos mil milhão milhões milhao milhoes bilhão bilhões bilhao bilhoes trilhão trilhões'.split())


def sentences(text):
    return [s.strip() for s in re.split(r'(?<=[.!?…])\s+', text.strip()) if s.strip()]


def words(s):
    return re.findall(r"[\wÀ-ÿ%$]+(?:[-'][\wÀ-ÿ]+)*", s)


def count_numbers(s):
    toks = [w.lower() for w in words(s)]; n, inside = 0, False
    for w in toks:
        isnum = bool(re.fullmatch(r'\d[\d.,]*%?', w)) or w in NUMW or (w in ('e', 'por', 'cento') and inside)
        if isnum and not inside and w not in ('e', 'por', 'cento'): n += 1
        inside = isnum
    return n


def check_sentence(s):
    hard, soft = [], []; low = s.lower(); n = len(words(s))
    if n > LONG_HARD: hard.append(f'{n} palavras numa frase (máximo {LONG_HARD}); quebre em duas')
    elif n > LONG_SOFT: soft.append(f'{n} palavras; frases de até {LONG_SOFT} soam mais naturais')
    if re.search(r'[()\[\];]|\b\w+/\w+\b|\betc\b|\bvs\.?\b', low): hard.append('sinal que a voz não fala (parênteses, ponto e vírgula, barra, etc., vs.)')
    for pat in WRITTEN:
        m = re.search(r'(?<![\wÀ-ÿ])' + pat + r'(?![\wÀ-ÿ])', low)
        if m: hard.append(f'"{m.group(0)}" é de texto escrito; diga como numa conversa')
    first = low.split(',')[0]
    if ',' in low and len(words(first)) >= 6 and first.startswith(OPENERS): soft.append('complemento longo antes do assunto; diga primeiro quem fez o quê')
    if count_numbers(s) > 2: soft.append(f'{count_numbers(s)} números na mesma frase; deixe no máximo 2 e arredonde')
    if re.search(r'\b(foi|foram|é|são|será|serão|seria|seriam|sendo|ser)\s+[\wÀ-ÿ]+(ado|ada|ados|adas|ido|ida|idos|idas)\b[^.]*\bpor\b', low):
        soft.append('voz passiva com "por"; diga quem fez a ação primeiro')
    if len(re.findall(r'\b(de|da|do|das|dos)\b', low)) >= 4: soft.append('cadeia de "de/da/do"; quebre ou troque por um verbo')
    if len(re.findall(r'\w+mente\b', low)) >= 2: soft.append('dois advérbios em -mente; corte um')
    if re.search(r'\b\w+-(se|lo|la|los|las|lhe|lhes)\b', low): soft.append('pronome depois do verbo ("tornou-se"); na fala, "se tornou"')
    return hard, soft


def digest(turns):
    return hashlib.sha256('\n'.join(t['text'] for t in turns).encode('utf-8')).hexdigest()


def natural_speech(d):
    items, hard_n, soft_n, total, prev = [], 0, 0, 0, []
    legal = str(d.get('legal_notice', '')).strip()
    for t in d['script_turns']:
        if legal and t['text'].strip() == legal: continue
        for s in sentences(t['text']):
            total += 1; h, so = check_sentence(s)
            if h or so: items.append(dict(id=t['id'], frase=s, reprova=h, revisar=so))
            hard_n += len(h); soft_n += len(so)
        w0 = (words(t['text']) or [''])[0].lower(); prev = (prev + [w0])[-3:]
        if len(prev) == 3 and len(set(prev)) == 1:
            items.append(dict(id=t['id'], frase=t['text'][:80], reprova=[], revisar=[f'3 falas seguidas começam com "{w0}"'])); soft_n += 1
    limit = max(SOFT_MIN, round(SOFT_SHARE * total))
    return dict(kind='natural-speech', frases=total, reprova=hard_n, revisar=soft_n, limite_revisar=limit,
                ok=hard_n == 0 and soft_n <= limit, itens=items, hash=digest(d['script_turns']))


# ---------------------------------------------------------------- 2. texto da voz
EMOTIONS = {  # instrução de estilo do VoxCPM2 (entre parênteses, não é falada); em inglês, como o modelo foi treinado
    'neutra': '', 'curiosidade': 'curious, intriguing', 'confianca': 'confident, informative',
    'surpresa': 'surprised, emphasizing', 'suspense': 'suspenseful, slower, thoughtful and low',
    'calma': 'calm, explaining, conclusive', 'leveza': 'friendly, light, smiling, conversational'}
FILLERS = {'olha', 'ne', 'sabe', 'ta', 'tipo', 'bom', 'viu', 'mas', 'e', 'entao', 'agora', 'assim', 'esta'}
FORMAS = {'pra': 'para', 'pro': 'para o', 'pros': 'para os', 'pras': 'para as', 'ta': 'esta', 'tao': 'estao', 'tava': 'estava',
          'to': 'estou', 'ce': 'voce', 'num': 'em um', 'numa': 'em uma', 'dum': 'de um', 'duma': 'de uma', 'prum': 'para um', 'pruma': 'para uma'}
NUMW_A = {w for w in (norm_words(' '.join(NUMW)) + 'zero um uma tres por cento metade dobro primeiro primeira terceiro terceira'.split())}
PAUSE_MAX, FILLERS_PER_MIN, WPM = 700, 3, 150


def toks(s):
    out = []
    for w in norm_words(s):
        out += FORMAS.get(w, w).split()
    return out


def keys(text):
    ws = re.findall(r"[\wÀ-ÿ%$]+", text); out = set()
    for k, w in enumerate(ws):
        t = toks(w)
        if t and (any(c.isdigit() for c in w) or (k and w[:1].isupper())): out.add(t[0])
        out |= {x for x in t if x in NUMW_A and x not in ('um', 'uma', 'segundo', 'segunda')}
    return out


def style_prefix(turn):
    desc = EMOTIONS.get(turn.get('emotion') or 'neutra', '')
    return f'({desc})' if desc else ''


def check_voice_turn(t, legal=''):
    errs = []; cap = t.get('text', ''); voice = t.get('voice_text')
    if legal and cap.strip() == legal.strip():
        if voice and toks(voice) != toks(cap): errs.append('aviso legal: o texto da voz tem de ser igual ao roteiro')
        return errs, 0
    if not voice: return ['falta voice_text'], 0
    if t.get('emotion') not in EMOTIONS: errs.append(f'emotion "{t.get("emotion")}" fora da lista: {", ".join(EMOTIONS)}')
    p = t.get('pause_after_ms')
    if not isinstance(p, int) or not 0 <= p <= PAUSE_MAX: errs.append(f'pause_after_ms inteiro de 0 a {PAUSE_MAX}')
    if '(' in voice or ')' in voice: errs.append('sem parênteses no texto da voz (a emoção vai em "emotion")')
    exp, got = toks(cap), toks(voice)
    m = difflib.SequenceMatcher(None, exp, got, autojunk=False)
    cov = sum(b.size for b in m.get_matching_blocks()) / max(1, len(exp)); fill = 0
    for op, i, j, a, b in m.get_opcodes():
        if op == 'insert':
            extra = got[a:b]
            if len(extra) > 2: errs.append(f'mais de 2 palavras extras seguidas: "{" ".join(extra)}"')
            bad = [w for w in extra if w not in FILLERS]
            if bad: errs.append(f'palavra fora da legenda: "{" ".join(bad)}"')
            fill += len(extra)
        elif op == 'replace' and ({w for w in exp[i:j] + got[a:b] if w in NUMW_A} or j - i > 2 or b - a > 2):
            errs.append(f'trecho reescrito: "{" ".join(exp[i:j])}" -> "{" ".join(got[a:b])}"')
    if cov < .9: errs.append(f'o texto da voz cobre só {cov:.0%} da legenda (mínimo 90%)')
    miss = keys(cap) - set(got)
    if miss: errs.append(f'número ou nome da legenda ausente na voz: {", ".join(sorted(miss))}')
    return errs, fill


def voice_text(d):
    legal = str(d.get('legal_notice', '')); rows, fill, total = [], 0, 0
    for t in d['script_turns']:
        e, f = check_voice_turn(t, legal); fill += f; total += len(toks(t.get('text', '')))
        if e: rows.append(dict(id=t['id'], erros=e))
    limit = max(2, round(total / WPM * FILLERS_PER_MIN))
    geral = [] if fill <= limit else [f'{fill} vícios de fala; máximo {limit}']
    return dict(kind='voice-text', ok=not rows and not geral, falas=rows, vicios=fill, vicios_max=limit, geral=geral)


# ---------------------------------------------------------------- 3. profundidade
NEWS_DIMS = {
    'o_que_e': 'o que é, em uma frase, com uma categoria que a pessoa já conhece',
    'contexto': 'quem está por trás e o histórico que pesa (promessas anteriores, polêmicas, casos parecidos)',
    'como_funciona': 'um caso concreto narrado do começo ao fim, não uma lista de recursos',
    'diferencial': 'o que tem de diferente frente a uma alternativa com nome',
    'custo': 'quanto custa, o que é grátis e onde começa o pago',
    'disponibilidade': 'onde está disponível, em que idioma, em que aparelho, para quem',
    'riscos': 'privacidade, segurança, dinheiro ou precisão, com caso real quando existir',
    'em_aberto': 'o que ainda não se sabe e quando deve se saber',
    'o_que_fazer': 'o que a pessoa faz hoje, passo a passo'}
NEWS_REQUIRED, NEWS_MAX_MISSING = {'o_que_e', 'como_funciona', 'riscos', 'o_que_fazer'}, 2
REPO_DIMS = {
    'problema': 'o problema do dia a dia que ele resolve',
    'o_que_e': 'o que é, comparado a algo conhecido',
    'exemplo_uso': 'uma tarefa real feita com ele, do pedido ao resultado',
    'para_quem': 'para quem serve e para quem não serve',
    'como_comecar': 'como começar, em até 3 passos',
    'requisitos_custo': 'o que precisa ter (máquina, conta, chave) e quanto custa',
    'ressalvas': 'as ressalvas que mudam a decisão',
    'endereco': 'o endereço na tela e a fala dizendo que o link está na descrição'}
REPO_REQUIRED, REPO_MAX_MISSING = {'problema', 'o_que_e', 'exemplo_uso', 'como_comecar', 'endereco'}, 1
REPEAT_N, REPEAT_MAX, HISTORY = 6, 3, 7
NO_SOURCE_DIMS = ('o_que_fazer', 'como_comecar', 'endereco', 'em_aberto')


def boiler():
    parts = [re.escape(x.lower()) for x in (cfg('channel.name'), cfg('host.name')) if x]
    return re.compile('|'.join(parts + [r'se inscrev', r'sininho', r'nos coment', r'na descri[çc][ãa]o']), re.I)


def grams(text, n=REPEAT_N):
    w = [x.lower() for x in words(text)]
    return {tuple(w[k:k + n]) for k in range(len(w) - n + 1)}


def history_grams(ep_dir: Path, legal):
    seen = {}; B = boiler()
    days = sorted(p for p in ep_dir.parent.iterdir() if p.is_dir() and re.fullmatch(r'\d{4}-\d{2}-\d{2}', p.name) and p.name < ep_dir.name)
    for p in days[-HISTORY:]:
        f = p / 'episode.json'
        if not f.exists(): continue
        for t in read(f).get('script_turns', []):
            if t['text'].strip() == legal.strip() or B.search(t['text']): continue
            for g in grams(t['text']): seen.setdefault(g, p.name)
    return seen


def repo_slug(story):
    m = re.match(r'github:([^:/\s]+/[^:/\s]+)', story.get('event_key', ''))
    return (story.get('repo') or (m.group(1) if m else '')).strip()


def depth(ep_dir: Path, d):
    hard, info = [], {}; mins = cfg('editorial.min_words')
    turns = {t['id']: t for t in d['script_turns']}; order = list(turns)
    sources = {s['id'] for s in d.get('sources', [])}
    stories = {s['id']: s for s in d.get('stories', []) if s.get('included')}
    especial = d.get('edition_kind') == 'especial'
    core = {k: s for k, s in stories.items() if s.get('kind') in ('news', 'repo') or (especial and s.get('kind') == 'explainer')}
    anchored = {k: {k} | {c for c, s in stories.items() if s.get('kind') == 'context' and k in s.get('anchor_story_ids', [])} for k in core}
    owner = {k: {t for t, x in turns.items() if set(x.get('story_ids', [])) & anchored[k]} for k in core}
    count = {k: sum(len(words(turns[t]['text'])) for t in owner[k]) for k in core}
    news = sorted((k for k, s in core.items() if s['kind'] == 'news'), key=lambda k: -count[k])
    for k, s in core.items():
        role = 'repo' if s['kind'] == 'repo' else 'especial' if s['kind'] == 'explainer' else ('principal' if news and k == news[0] else 'news')
        info[k] = dict(tipo=role, palavras=count[k], minimo=mins[role])
        if count[k] < mins[role]: hard.append(f'{k}: {count[k]} palavras ({role}); mínimo {mins[role]}. Responda mais perguntas do dossiê, sem encher')
        if s['kind'] == 'repo':
            slug = repo_slug(s); url = f'github.com/{slug}'.lower()
            shown = [t for t in owner[k] if slug and url in json.dumps(turns[t].get('scenes', []), ensure_ascii=False).lower()]
            said = [t for t in owner[k] if re.search(r'descri[çc][ãa]o', turns[t]['text'], re.I)]
            if not slug: hard.append(f'{k}: sem dono/nome do repositório (event_key github:<dono>/<nome>:... ou campo repo)')
            elif not shown: hard.append(f'{k}: o endereço {url} não aparece em nenhuma cena (use uma cena terminal)')
            if not said: hard.append(f'{k}: nenhuma fala diz que o link está na descrição')
            elif shown and not any(abs(order.index(a) - order.index(b)) <= 1 for a in shown for b in said):
                hard.append(f'{k}: endereço na tela e "link na descrição" precisam estar na mesma fala ou em vizinhas')
    f = ep_dir / 'script' / 'dossier.json'
    dos = read(f).get('stories', {}) if f.exists() else {}
    if not f.exists(): hard.append('sem script/dossier.json')
    for k, s in core.items():
        dims, req, cap = (REPO_DIMS, REPO_REQUIRED, REPO_MAX_MISSING) if s['kind'] == 'repo' else (NEWS_DIMS, NEWS_REQUIRED, NEWS_MAX_MISSING)
        entry = dos.get(k)
        if entry is None:
            f.exists() and hard.append(f'{k}: pauta sem dossiê'); continue
        missing = []
        for dim, why in dims.items():
            v = entry.get(dim)
            if not v: hard.append(f'{k}.{dim}: faltando ({why})'); continue
            if v.get('nao_apurado'):
                missing.append(dim)
                if dim in req: hard.append(f'{k}.{dim}: não aceita "não apurado" ({why})')
                elif len(v['nao_apurado'].split()) < 8: hard.append(f'{k}.{dim}: diga o que foi procurado e onde')
                continue
            for t in v.get('turns') or [None]:
                if t is None: hard.append(f'{k}.{dim}: sem falas')
                elif t not in turns: hard.append(f'{k}.{dim}: fala {t} não existe')
                elif t not in owner[k]: hard.append(f'{k}.{dim}: fala {t} é de outra pauta')
            if dim not in NO_SOURCE_DIMS and not v.get('source_ids'): hard.append(f'{k}.{dim}: sem source_ids')
            for x in v.get('source_ids', []):
                if x not in sources: hard.append(f'{k}.{dim}: fonte {x} não existe')
        if len(missing) > cap: hard.append(f'{k}: {len(missing)} dimensões não apuradas ({", ".join(missing)}); máximo {cap}')
        info[k]['nao_apurado'] = missing
    legal = str(d.get('legal_notice', '')); seen = history_grams(ep_dir, legal); reps = []; B = boiler()
    for t in d['script_turns']:
        if t['text'].strip() == legal.strip() or B.search(t['text']): continue
        for s in sentences(t['text']):
            hit = [g for g in grams(s) if g in seen]
            if hit: reps.append(dict(id=t['id'], frase=s, igual_a=seen[hit[0]]))
    info['_repeticoes'] = reps
    if len(reps) > REPEAT_MAX: hard.append(f'{len(reps)} frases repetem episódios anteriores (máximo {REPEAT_MAX}); a análise tem de ser nova')
    return dict(kind='depth', ok=not hard, reprova=hard, medidas=info, hash=digest(d['script_turns']))


def run(kind, path: Path):
    d = read(path); folder = path.parent
    rep = {'speech': natural_speech, 'voice-text': voice_text}.get(kind)
    rep = rep(d) if rep else depth(folder, d)
    name = {'speech': 'natural-speech.json', 'voice-text': 'voice-text.json', 'depth': 'depth.json'}[kind]
    write(folder / 'script' / name, rep)
    return rep
