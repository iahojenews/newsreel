"""Builds the project website's home pages (GitHub Pages, served from docs/ on main) in three languages.

    python scripts/build_site.py          # writes the pages under docs/ (home, about, legal, 404) and docs/sitemap.xml
    python scripts/build_site.py --check  # fails if the files on disk differ from what this script writes (CI / tests)

One template, one content table per language, so the three pages never drift apart. Each page carries its own
title, description, canonical URL, hreflang alternates, Open Graph locale and JSON-LD (SoftwareApplication,
Organization, WebSite, FAQPage), written for the searches people make in that language. It also writes the About
pages, the privacy policy, the terms and the data deletion page in the three languages (English at privacy.html,
terms.html and oauth/deauthorize.html, the addresses the platforms know; their text lives in scripts/site/), the
sign-in relay oauth/callback.html (its address is registered with Meta, Google and the broker) and the 404 page,
all in the same layout.

Brand: the "Estúdio" identity (the n drawn as a screen with its recording light; Klein blue, peach, cream).
Colours and fonts live in docs/assets/home.css; the mark is docs/assets/logo.svg, inlined in each page.
Support: SPONSORS turns the GitHub Sponsors button on once the organisation's Sponsors profile is live.
"""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / 'docs'
BASE = 'https://newsreel.iahoje.news/'  # custom domain (docs/CNAME); github.io/newsreel/ redirects here
REPO = 'https://github.com/iahojenews/newsreel'
RELEASES = REPO + '/releases/latest'
SPONSORS = None  # e.g. 'https://github.com/sponsors/iahojenews' once the Sponsors profile is approved
PIX_KEY = '954c5198-a5f7-41cf-a831-5b6c46c175e1'  # random Pix key, published at the maintainer's request

LANGS = {  # code: (path, hreflang, og locale, html lang)
    'en': ('', 'en', 'en_US', 'en'),
    'pt-br': ('pt-br/', 'pt-BR', 'pt_BR', 'pt-BR'),
    'pt-pt': ('pt-pt/', 'pt-PT', 'pt_PT', 'pt-PT'),
}
PLATFORMS = ['YouTube', 'YouTube Shorts', 'TikTok', 'Instagram Reels', 'Facebook', 'Threads', 'X', 'LinkedIn', 'Bluesky']

T = {}

T['en'] = dict(
    title='newsreel: free open-source AI video generator for YouTube, Shorts, TikTok and podcasts',
    description='Create videos with AI on your own computer, free. newsreel researches, writes the script, narrates in your '
                'cloned voice, animates, publishes YouTube videos, Shorts, TikToks and Reels and prepares podcasts. Open source, '
                'macOS and Windows, no subscription.',
    keywords='AI video generator, free AI video generator, open source AI video generator, faceless YouTube channel, '
             'YouTube automation, AI voice cloning, text to video, YouTube Shorts generator, TikTok automation, '
             'AI podcast generator, local AI, Ollama',
    og_title='newsreel: the free, open-source AI video generator that runs on your computer',
    lang_label='English', skip='Skip to content',
    nav=['Features', 'How it works', 'Download', 'Support', 'FAQ'],
    badge='Free · Open source · macOS and Windows',
    h1='The free AI video generator that runs <span class="grad">on your computer</span>',
    lead='Pick a topic, a language and how often to publish. newsreel researches with real sources, writes the script, '
         'narrates in your own cloned voice, animates every scene and publishes your YouTube videos, Shorts, TikToks '
         'and Reels, with a podcast from the same episode. No subscription, no editing, no showing your face.',
    cta='Download free', cta_os={'mac': 'Download for Mac', 'win': 'Download for Windows'}, cta2='Star on GitHub',
    trust=['No subscription', 'No account', 'Open source (MIT)', 'Your data stays on your PC'],
    platforms_title='Publishes through the official APIs of',
    platforms_note='Status today: YouTube uploads stay private until Google approves the app; Instagram, Facebook and Threads work for accounts added as testers until Meta\'s review; TikTok and LinkedIn need your own developer app, and TikTok posts stay private until its audit; X needs API credits on your own X developer account; Bluesky works now.',
    problem_kicker='Why newsreel',
    problem_title='A whole content channel, without a team',
    problem=[('⏱️', 'Hours become minutes', 'Research, script, voice-over, editing and posting usually take a day per video. newsreel does it while you do something else.'),
             ('💸', 'No monthly bill', 'Cloud AI video tools charge per minute of video. newsreel runs on your Mac or PC with open models, so making more costs nothing.'),
             ('🔒', 'Private by design', 'Your voice, your scripts and your account tokens stay on your computer. No newsreel server keeps your data.')],
    features_kicker='Features', features_title='Everything a video channel needs, in one free app',
    features=[('🔎', 'Research with real sources', 'Every fact needs a source and a date. Out-of-date or unsourced claims are blocked before they reach the script.'),
              ('✍️', 'AI script writer', 'Scripts tuned for retention, written by a local model (Ollama, LM Studio, llama.cpp) or by Claude, your choice.'),
              ('🎙️', 'AI voice cloning', 'Narration in your own voice from a short sample, checked word by word so nothing is mispronounced.'),
              ('🎬', 'Text to video, animated', 'Animated scenes, captions, brand colours and music. 16:9 episodes, long videos with chapters and vertical Shorts.'),
              ('📲', 'Auto-post to your networks', 'Schedule YouTube, Shorts, TikTok, Reels, Facebook, Threads, X, LinkedIn and Bluesky from one queue.'),
              ('🎧', 'AI podcast generator', 'Each episode also becomes a podcast: audio, covers, article and an RSS feed ready to submit to Spotify and Apple Podcasts.'),
              ('🌍', 'Six languages and dubbing', 'Channels in English, Portuguese, Spanish, French, German or Italian, with dubbing between them.'),
              ('📈', 'Learns what works', 'Reads your own metrics, A/B tests thumbnails and titles, and improves each new video.')],
    shots_title='A real desktop app, not a script', shots=[('app-home.png', 'Home screen of the newsreel app'), ('app-voice.png', 'Voice cloning screen'), ('app-model.png', 'Choosing a local AI model'), ('app-publishing.png', 'Publishing accounts and schedule')],
    how_kicker='How it works', how_title='From idea to published video in four steps',
    how=[('Install', 'Download the installer for Mac or Windows. No admin rights, no account. The app checks your computer and installs only what you pick.'),
         ('Describe your channel', 'Topic, language, voice, brand, the networks to post to and when. Templates for news, explainers, lists, reviews and podcasts.'),
         ('Produce', 'newsreel researches, writes, narrates, animates and renders. Every step is checked before the next one starts.'),
         ('Approve and publish', 'Review the video, then post it everywhere at once, or let the daily routine run on its own schedule.')],
    uses_kicker='Use cases', uses_title='What people make with newsreel',
    uses=[('Faceless YouTube channel', 'Grow a channel without showing your face or recording your voice every day.'),
          ('Daily news channel', 'A news episode and Shorts every day on your niche: AI, tech, finance, sports, games.'),
          ('YouTube Shorts, TikTok and Reels', 'Vertical clips cut from each episode, captioned and posted on their own schedule.'),
          ('Podcast with AI', 'An audio show with its own feed, made from the same research and script.'),
          ('Explainers and long videos', 'Chaptered videos that explain one topic in depth, with their own thumbnails.'),
          ('One channel, many languages', 'Dub the same content into other languages and reach new audiences.')],
    compare_title='newsreel vs. cloud AI video tools',
    compare_cols=['', 'newsreel', 'Typical cloud tool'],
    compare=[('Price', 'Free, forever', 'Monthly plan, per-minute limits'),
             ('Where it runs', 'Your Mac or PC', 'Their servers'),
             ('Your voice and data', 'Stay on your computer', 'Uploaded to the vendor'),
             ('Fact checking', 'Source and date for every fact', 'Rarely'),
             ('Publishing', '9 networks, scheduled', 'Export a file and post by hand'),
             ('Source code', 'Open (MIT)', 'Closed')],
    dl_kicker='Download', dl_title='Download newsreel for free',
    dl_sub='Latest version:', dl_mac='Open the .dmg and drag newsreel to Applications.', dl_win='Run the setup file. It installs in your user folder, no administrator needed.',
    dl_note='The installers are not signed yet. On macOS, allow the app in System Settings › Privacy & Security; on Windows, choose More info › Run anyway.',
    support_kicker='Support the project', support_title='Keep newsreel free and independent',
    support_sub='newsreel is built in the open by a small team. Sponsoring pays for test machines, model hosting for the demos and the time to ship new features.',
    sponsors_title='GitHub Sponsors', sponsors_text='Monthly or one-time support, with your name in the README.', sponsors_btn='Become a sponsor',
    pix_title='Pix (Brazil)', pix_text='Send any amount with the Pix key below.', pix_copy='Copy Pix key', pix_copied='Copied',
    star_title='Free ways to help', star_text='Star the repository, report bugs, translate, or send a pull request.', star_btn='Star on GitHub', contrib_btn='How to contribute',
    faq_kicker='FAQ', faq_title='Frequently asked questions',
    faq=[('Is newsreel really free?', 'Yes. The app and its code are free and open source under the MIT licence, and the AI models it installs are open. With a local model the whole pipeline costs nothing; Claude is optional.'),
         ('What is the best free AI video generator for YouTube?', 'For a channel that publishes often, newsreel is built for it: it researches, writes, narrates in your voice, animates and posts, all free and on your own computer, without per-minute limits.'),
         ('Can I make a faceless YouTube channel with newsreel?', 'Yes. Narration uses your cloned voice or a synthetic one, and scenes are animated, so you never need to appear on camera.'),
         ('Does it need a GPU or the cloud?', 'No. It runs on a regular Mac or Windows PC; a GPU only makes the voice faster. Nothing is uploaded except what you decide to publish.'),
         ('Which platforms can it post to?', 'YouTube, YouTube Shorts, TikTok, Instagram Reels, Facebook, Threads, X, LinkedIn and Bluesky, through their official APIs. Some still depend on each platform\'s app review (see the note under the list of networks). Nothing is posted without your approval.'),
         ('Is AI voice cloning allowed?', 'Only with consent: clone your own voice or that of someone who agreed in writing. newsreel labels the content as AI-generated on each platform.'),
         ('Which languages does it support?', 'The app is in English and Portuguese. Channels deliver in English, Portuguese, Spanish, French, German or Italian, with dubbing between them.'),
         ('Is my data safe?', 'No newsreel server keeps your data. A small sign-in service only trades the sign-in code for a token on platforms that require it, and stores nothing. Account tokens stay in your system keychain and every post goes straight from your computer to the platform. See the privacy policy.')],
    final_title='Your next video can be ready tonight', final_text='Download newsreel, describe your channel and let it make the first episode.',
    footer_tag='Free, open-source AI video generator. MIT licence.',
    footer=[('privacy.html', 'Privacy policy'), ('terms.html', 'Terms of use'), ('#deauth', 'Delete your data'), ('#cookies', 'Cookie settings'), (REPO + '/issues', 'Contact'), (REPO, 'GitHub')],
    alt_demo='A vertical Short made with newsreel',
)

T['pt-br'] = dict(
    title='newsreel: gerador de vídeos com IA grátis e open source para YouTube, Shorts, TikTok e podcast',
    description='Crie vídeos com IA de graça no seu computador. O newsreel pesquisa, escreve o roteiro, narra com a sua '
                'voz clonada, anima, publica vídeos no YouTube, Shorts, TikTok e Reels e prepara podcasts. Código aberto, '
                'Mac e Windows, sem assinatura.',
    keywords='criar vídeos com IA, IA para criar vídeos, gerador de vídeo com IA grátis, canal dark, canal dark no YouTube, '
             'automatizar YouTube, clonar voz com IA, narração com IA, IA para YouTube Shorts, vídeos para TikTok com IA, '
             'podcast com IA, IA gratuita, inteligência artificial',
    og_title='newsreel: crie vídeos com IA de graça, no seu computador',
    lang_label='Português (Brasil)', skip='Pular para o conteúdo',
    nav=['Recursos', 'Como funciona', 'Baixar', 'Apoie', 'Perguntas'],
    badge='Grátis · Código aberto · Mac e Windows',
    h1='Crie vídeos com IA de graça, <span class="grad">no seu computador</span>',
    lead='Escolha o tema, o idioma e a frequência. O newsreel pesquisa em fontes reais, escreve o roteiro, narra com a sua '
         'voz clonada, anima cada cena e publica seus vídeos no YouTube, Shorts, TikTok e Reels, com um podcast do mesmo episódio. Sem assinatura, '
         'sem edição e sem precisar aparecer.',
    cta='Baixar grátis', cta_os={'mac': 'Baixar para Mac', 'win': 'Baixar para Windows'}, cta2='Estrela no GitHub',
    trust=['Sem assinatura', 'Sem cadastro', 'Código aberto (MIT)', 'Seus dados ficam no seu PC'],
    platforms_title='Publica pelas APIs oficiais de',
    platforms_note='Situação hoje: no YouTube os vídeos saem como privados até o Google aprovar o app; Instagram, Facebook e Threads funcionam para contas cadastradas como testadoras até a análise da Meta; TikTok e LinkedIn pedem o seu próprio app de desenvolvedor, e no TikTok os posts saem privados até a auditoria; o X exige créditos de API na sua própria conta de desenvolvedor; o Bluesky já funciona.',
    problem_kicker='Por que o newsreel',
    problem_title='Um canal inteiro, sem precisar de equipe',
    problem=[('⏱️', 'Horas viram minutos', 'Pesquisa, roteiro, locução, edição e postagem costumam levar um dia por vídeo. O newsreel faz tudo enquanto você cuida de outra coisa.'),
             ('💸', 'Sem mensalidade', 'Ferramentas de vídeo com IA na nuvem cobram por minuto. O newsreel roda no seu Mac ou PC com modelos abertos, então fazer mais vídeos não custa nada.'),
             ('🔒', 'Privacidade de verdade', 'Sua voz, seus roteiros e os acessos às suas contas ficam no seu computador. Nenhum servidor do newsreel guarda os seus dados.')],
    features_kicker='Recursos', features_title='Tudo o que um canal de vídeo precisa, num app gratuito',
    features=[('🔎', 'Pesquisa com fontes reais', 'Cada fato precisa de fonte e data. Informação velha ou sem fonte é barrada antes de entrar no roteiro.'),
              ('✍️', 'Roteiro com IA', 'Roteiros pensados para retenção, escritos por um modelo local (Ollama, LM Studio, llama.cpp) ou pelo Claude, como você preferir.'),
              ('🎙️', 'Clonar voz com IA', 'Narração com a sua própria voz a partir de uma amostra curta, conferida palavra por palavra para não errar a pronúncia.'),
              ('🎬', 'Texto em vídeo, animado', 'Cenas animadas, legendas, cores da sua marca e trilha. Episódio 16:9, vídeo longo com capítulos e Shorts verticais.'),
              ('📲', 'Posta nas suas redes', 'Agende YouTube, Shorts, TikTok, Reels, Facebook, Threads, X, LinkedIn e Bluesky numa fila só.'),
              ('🎧', 'Podcast com IA', 'Cada episódio também vira podcast: áudio, capas, artigo e feed RSS prontos para enviar ao Spotify e ao Apple Podcasts.'),
              ('🌍', 'Seis idiomas e dublagem', 'Canais em português, inglês, espanhol, francês, alemão ou italiano, com dublagem entre eles.'),
              ('📈', 'Aprende com os seus números', 'Lê as suas métricas, testa miniaturas e títulos (A/B) e melhora cada vídeo novo.')],
    shots_title='Um app de verdade, não um script', shots=[('app-pt-home.png', 'Início do app newsreel, com o próximo episódio'), ('app-pt-mychannel.png', 'Meu canal: os passos para montar o canal'), ('app-pt-voice.png', 'Voz do apresentador, clonada da sua gravação'), ('app-pt-model.png', 'Escolha do modelo de IA local'), ('app-pt-publishing.png', 'Redes sociais e contas conectadas')],
    how_kicker='Como funciona', how_title='Da ideia ao vídeo publicado em quatro passos',
    how=[('Instale', 'Baixe o instalador para Mac ou Windows. Sem senha de administrador e sem cadastro. O app confere o seu computador e instala só o que você escolher.'),
         ('Descreva o canal', 'Tema, idioma, voz, marca, as redes onde postar e os horários. Modelos prontos para notícias, explicações, listas, reviews e podcast.'),
         ('Produza', 'O newsreel pesquisa, escreve, narra, anima e renderiza. Cada etapa é conferida antes da próxima começar.'),
         ('Aprove e publique', 'Revise o vídeo e poste em todas as redes de uma vez, ou deixe a rotina diária rodar sozinha no horário marcado.')],
    uses_kicker='Para quem é', uses_title='O que dá para fazer com o newsreel',
    uses=[('Canal dark no YouTube', 'Cresça um canal sem mostrar o rosto e sem gravar a voz todo dia.'),
          ('Canal de notícias diário', 'Um episódio e Shorts por dia no seu nicho: IA, tecnologia, finanças, esportes, games.'),
          ('Shorts, TikTok e Reels', 'Cortes verticais de cada episódio, com legenda, postados no horário de cada rede.'),
          ('Podcast com IA', 'Um programa em áudio com feed próprio, feito a partir da mesma pesquisa e roteiro.'),
          ('Vídeos explicativos e longos', 'Vídeos com capítulos que explicam um tema a fundo, com miniaturas próprias.'),
          ('Um canal, vários idiomas', 'Duble o mesmo conteúdo para outros idiomas e alcance novos públicos.')],
    compare_title='newsreel x ferramentas de vídeo com IA na nuvem',
    compare_cols=['', 'newsreel', 'Ferramenta típica na nuvem'],
    compare=[('Preço', 'Grátis, para sempre', 'Plano mensal, limite de minutos'),
             ('Onde roda', 'No seu Mac ou PC', 'Nos servidores deles'),
             ('Sua voz e seus dados', 'Ficam no seu computador', 'Enviados para a empresa'),
             ('Checagem de fatos', 'Fonte e data em cada fato', 'Raramente'),
             ('Publicação', '9 redes, com agendamento', 'Exporta o arquivo e você posta'),
             ('Código', 'Aberto (MIT)', 'Fechado')],
    dl_kicker='Baixar', dl_title='Baixe o newsreel grátis',
    dl_sub='Versão mais recente:', dl_mac='Abra o .dmg e arraste o newsreel para Aplicativos.', dl_win='Rode o instalador. Ele instala na sua pasta de usuário, sem precisar de administrador.',
    dl_note='Os instaladores ainda não são assinados. No macOS, libere o app em Ajustes do Sistema › Privacidade e Segurança; no Windows, clique em Mais informações › Executar assim mesmo.',
    support_kicker='Apoie o projeto', support_title='Ajude o newsreel a continuar grátis e independente',
    support_sub='O newsreel é feito em código aberto por uma equipe pequena. O apoio paga máquinas de teste, a hospedagem das demonstrações e o tempo para lançar recursos novos.',
    sponsors_title='GitHub Sponsors', sponsors_text='Apoio mensal ou único, com o seu nome no README.', sponsors_btn='Patrocinar no GitHub',
    pix_title='Pix', pix_text='Mande qualquer valor com a chave Pix abaixo. Todo apoio ajuda.', pix_copy='Copiar chave Pix', pix_copied='Copiada',
    star_title='Ajude sem gastar nada', star_text='Dê uma estrela no repositório, relate bugs, traduza ou mande um pull request.', star_btn='Estrela no GitHub', contrib_btn='Como contribuir',
    faq_kicker='Perguntas', faq_title='Perguntas frequentes',
    faq=[('O newsreel é grátis mesmo?', 'Sim. O app e o código são gratuitos e de código aberto (licença MIT), e os modelos de IA que ele instala são abertos. Com um modelo local o processo inteiro não custa nada; o Claude é opcional.'),
         ('Qual a melhor IA grátis para criar vídeos para o YouTube?', 'Para um canal que publica com frequência, o newsreel foi feito para isso: pesquisa, escreve, narra com a sua voz, anima e posta, tudo grátis e no seu computador, sem limite de minutos.'),
         ('Dá para fazer um canal dark com o newsreel?', 'Sim. A narração usa a sua voz clonada ou uma voz sintética, e as cenas são animadas, então você não precisa aparecer em momento nenhum.'),
         ('Precisa de placa de vídeo ou de nuvem?', 'Não. Roda num Mac ou PC com Windows comum; uma placa de vídeo só deixa a narração mais rápida. Nada sai do computador além do que você decide publicar.'),
         ('Em quais redes ele posta?', 'YouTube, YouTube Shorts, TikTok, Instagram Reels, Facebook, Threads, X, LinkedIn e Bluesky, pelas APIs oficiais. Algumas ainda dependem da análise do app em cada plataforma (veja a nota abaixo da lista de redes). Nada é postado sem a sua aprovação.'),
         ('Clonar voz com IA é permitido?', 'Só com consentimento: clone a sua própria voz ou a de alguém que autorizou por escrito. O newsreel marca o conteúdo como gerado por IA em cada plataforma.'),
         ('Quais idiomas ele suporta?', 'O app está em português e inglês. Os canais saem em português, inglês, espanhol, francês, alemão ou italiano, com dublagem entre eles.'),
         ('Meus dados ficam seguros?', 'Nenhum servidor do newsreel guarda os seus dados. Um pequeno serviço de login só troca o código de login por um token nas plataformas que exigem isso, e não guarda nada. Os acessos às suas contas ficam no chaveiro do sistema e cada post vai direto do seu computador para a plataforma. Veja a política de privacidade.')],
    final_title='Seu próximo vídeo pode ficar pronto hoje', final_text='Baixe o newsreel, descreva o seu canal e deixe ele fazer o primeiro episódio.',
    footer_tag='Gerador de vídeos com IA, grátis e de código aberto. Licença MIT.',
    footer=[('privacy.html', 'Política de privacidade'), ('terms.html', 'Termos de uso'), ('#deauth', 'Excluir seus dados'), ('#cookies', 'Preferências de cookies'), (REPO + '/issues', 'Contato'), (REPO, 'GitHub')],
    alt_demo='Um Short vertical feito com o newsreel',
)

T['pt-pt'] = dict(
    title='newsreel: gerador de vídeos com IA gratuito e de código aberto para YouTube, Shorts, TikTok e podcasts',
    description='Crie vídeos com inteligência artificial gratuitamente no seu computador. O newsreel pesquisa, escreve o '
                'guião, narra com a sua voz clonada, anima, publica vídeos no YouTube, Shorts, TikTok e Reels e prepara podcasts. '
                'Código aberto, Mac e Windows, sem subscrição.',
    keywords='criar vídeos com IA, gerador de vídeos com IA gratuito, inteligência artificial para vídeos, '
             'canal de YouTube sem mostrar a cara, automatizar o YouTube, clonar voz com IA, narração por IA, '
             'vídeos para TikTok e Reels, podcast com IA, código aberto',
    og_title='newsreel: crie vídeos com IA gratuitamente, no seu computador',
    lang_label='Português (Portugal)', skip='Saltar para o conteúdo',
    nav=['Funcionalidades', 'Como funciona', 'Descarregar', 'Apoiar', 'Perguntas'],
    badge='Gratuito · Código aberto · Mac e Windows',
    h1='Crie vídeos com IA gratuitamente, <span class="grad">no seu computador</span>',
    lead='Escolha o tema, o idioma e a frequência. O newsreel pesquisa em fontes reais, escreve o guião, narra com a sua '
         'voz clonada, anima cada cena e publica os seus vídeos no YouTube, Shorts, TikTok e Reels, com um podcast do mesmo episódio. Sem '
         'subscrição, sem edição e sem ter de aparecer.',
    cta='Descarregar grátis', cta_os={'mac': 'Descarregar para Mac', 'win': 'Descarregar para Windows'}, cta2='Estrela no GitHub',
    trust=['Sem subscrição', 'Sem registo', 'Código aberto (MIT)', 'Os seus dados ficam no seu computador'],
    platforms_title='Publica através das APIs oficiais de',
    platforms_note='Situação atual: no YouTube os vídeos ficam privados até a Google aprovar a aplicação; Instagram, Facebook e Threads funcionam para contas registadas como testadoras até à análise da Meta; TikTok e LinkedIn exigem a sua própria aplicação de programador, e no TikTok as publicações ficam privadas até à auditoria; o X exige créditos de API na sua própria conta de programador; o Bluesky já funciona.',
    problem_kicker='Porquê o newsreel',
    problem_title='Um canal completo, sem precisar de equipa',
    problem=[('⏱️', 'Horas passam a minutos', 'Pesquisa, guião, locução, montagem e publicação costumam levar um dia por vídeo. O newsreel trata de tudo enquanto faz outra coisa.'),
             ('💸', 'Sem mensalidade', 'As ferramentas de vídeo com IA na nuvem cobram ao minuto. O newsreel corre no seu Mac ou PC com modelos abertos, por isso fazer mais vídeos não custa nada.'),
             ('🔒', 'Privacidade a sério', 'A sua voz, os seus guiões e os acessos às suas contas ficam no seu computador. Nenhum servidor do newsreel guarda os seus dados.')],
    features_kicker='Funcionalidades', features_title='Tudo o que um canal de vídeo precisa, numa aplicação gratuita',
    features=[('🔎', 'Pesquisa com fontes reais', 'Cada facto precisa de fonte e data. Informação desatualizada ou sem fonte é bloqueada antes de entrar no guião.'),
              ('✍️', 'Guiões com IA', 'Guiões pensados para reter a audiência, escritos por um modelo local (Ollama, LM Studio, llama.cpp) ou pelo Claude, à sua escolha.'),
              ('🎙️', 'Clonar voz com IA', 'Narração com a sua própria voz a partir de uma amostra curta, verificada palavra a palavra para não falhar a pronúncia.'),
              ('🎬', 'Texto em vídeo, animado', 'Cenas animadas, legendas, as cores da sua marca e música. Episódio 16:9, vídeo longo com capítulos e Shorts verticais.'),
              ('📲', 'Publica nas suas redes', 'Agende YouTube, Shorts, TikTok, Reels, Facebook, Threads, X, LinkedIn e Bluesky numa única fila.'),
              ('🎧', 'Podcast com IA', 'Cada episódio passa também a podcast: áudio, capas, artigo e feed RSS prontos a enviar para o Spotify e o Apple Podcasts.'),
              ('🌍', 'Seis idiomas e dobragem', 'Canais em português, inglês, espanhol, francês, alemão ou italiano, com dobragem entre eles.'),
              ('📈', 'Aprende com os seus números', 'Lê as suas métricas, testa miniaturas e títulos (A/B) e melhora cada novo vídeo.')],
    shots_title='Uma aplicação a sério, não um script', shots=[('app-pt-home.png', 'Início da aplicação newsreel, com o próximo episódio'), ('app-pt-mychannel.png', 'O meu canal: os passos para montar o canal'), ('app-pt-voice.png', 'Voz do apresentador, clonada a partir da sua gravação'), ('app-pt-model.png', 'Escolha do modelo de IA local'), ('app-pt-publishing.png', 'Redes sociais e contas ligadas')],
    how_kicker='Como funciona', how_title='Da ideia ao vídeo publicado em quatro passos',
    how=[('Instale', 'Descarregue o instalador para Mac ou Windows. Sem permissões de administrador e sem registo. A aplicação verifica o seu computador e instala só o que escolher.'),
         ('Descreva o canal', 'Tema, idioma, voz, marca, as redes onde publicar e os horários. Modelos prontos para notícias, explicações, listas, análises e podcasts.'),
         ('Produza', 'O newsreel pesquisa, escreve, narra, anima e exporta. Cada etapa é verificada antes de a seguinte começar.'),
         ('Aprove e publique', 'Reveja o vídeo e publique em todas as redes de uma vez, ou deixe a rotina diária correr sozinha à hora marcada.')],
    uses_kicker='Para quem é', uses_title='O que pode fazer com o newsreel',
    uses=[('Canal de YouTube sem mostrar a cara', 'Faça crescer um canal sem aparecer e sem gravar a voz todos os dias.'),
          ('Canal de notícias diário', 'Um episódio e Shorts por dia no seu nicho: IA, tecnologia, finanças, desporto, videojogos.'),
          ('Shorts, TikTok e Reels', 'Excertos verticais de cada episódio, com legendas, publicados à hora de cada rede.'),
          ('Podcast com IA', 'Um programa áudio com feed próprio, feito a partir da mesma pesquisa e guião.'),
          ('Vídeos explicativos e longos', 'Vídeos com capítulos que explicam um tema a fundo, com miniaturas próprias.'),
          ('Um canal, vários idiomas', 'Dobre o mesmo conteúdo para outros idiomas e chegue a novos públicos.')],
    compare_title='newsreel vs. ferramentas de vídeo com IA na nuvem',
    compare_cols=['', 'newsreel', 'Ferramenta típica na nuvem'],
    compare=[('Preço', 'Gratuito, para sempre', 'Plano mensal, limite de minutos'),
             ('Onde corre', 'No seu Mac ou PC', 'Nos servidores deles'),
             ('A sua voz e os seus dados', 'Ficam no seu computador', 'Enviados para a empresa'),
             ('Verificação de factos', 'Fonte e data em cada facto', 'Raramente'),
             ('Publicação', '9 redes, com agendamento', 'Exporta o ficheiro e publica à mão'),
             ('Código', 'Aberto (MIT)', 'Fechado')],
    dl_kicker='Descarregar', dl_title='Descarregue o newsreel gratuitamente',
    dl_sub='Versão mais recente:', dl_mac='Abra o .dmg e arraste o newsreel para Aplicações.', dl_win='Execute o instalador. Instala na sua pasta de utilizador, sem precisar de administrador.',
    dl_note='Os instaladores ainda não estão assinados. No macOS, autorize a aplicação em Definições do Sistema › Privacidade e Segurança; no Windows, clique em Mais informações › Executar mesmo assim.',
    support_kicker='Apoiar o projeto', support_title='Ajude o newsreel a continuar gratuito e independente',
    support_sub='O newsreel é desenvolvido em código aberto por uma equipa pequena. O apoio paga máquinas de teste, o alojamento das demonstrações e o tempo para lançar novas funcionalidades.',
    sponsors_title='GitHub Sponsors', sponsors_text='Apoio mensal ou pontual, com o seu nome no README.', sponsors_btn='Patrocinar no GitHub',
    pix_title='Pix (Brasil)', pix_text='Para quem está no Brasil: envie qualquer valor com a chave Pix abaixo.', pix_copy='Copiar chave Pix', pix_copied='Copiada',
    star_title='Ajude sem gastar nada', star_text='Dê uma estrela ao repositório, reporte erros, traduza ou envie um pull request.', star_btn='Estrela no GitHub', contrib_btn='Como contribuir',
    faq_kicker='Perguntas', faq_title='Perguntas frequentes',
    faq=[('O newsreel é mesmo gratuito?', 'Sim. A aplicação e o código são gratuitos e de código aberto (licença MIT), e os modelos de IA que instala são abertos. Com um modelo local o processo inteiro não custa nada; o Claude é opcional.'),
         ('Qual é o melhor gerador de vídeos com IA gratuito para o YouTube?', 'Para um canal que publica com frequência, o newsreel foi feito para isso: pesquisa, escreve, narra com a sua voz, anima e publica, tudo gratuitamente e no seu computador, sem limite de minutos.'),
         ('Posso ter um canal de YouTube sem mostrar a cara?', 'Sim. A narração usa a sua voz clonada ou uma voz sintética, e as cenas são animadas, por isso nunca precisa de aparecer.'),
         ('Precisa de placa gráfica ou da nuvem?', 'Não. Corre num Mac ou PC com Windows normal; uma placa gráfica só torna a narração mais rápida. Nada sai do computador além do que decidir publicar.'),
         ('Em que redes publica?', 'YouTube, YouTube Shorts, TikTok, Instagram Reels, Facebook, Threads, X, LinkedIn e Bluesky, através das APIs oficiais. Algumas ainda dependem da análise da aplicação em cada plataforma (veja a nota por baixo da lista de redes). Nada é publicado sem a sua aprovação.'),
         ('Clonar voz com IA é permitido?', 'Só com consentimento: clone a sua própria voz ou a de alguém que autorizou por escrito. O newsreel identifica o conteúdo como gerado por IA em cada plataforma.'),
         ('Que idiomas suporta?', 'A aplicação está em português e inglês. Os canais saem em português, inglês, espanhol, francês, alemão ou italiano, com dobragem entre eles.'),
         ('Os meus dados estão seguros?', 'Nenhum servidor do newsreel guarda os seus dados. Um pequeno serviço de início de sessão apenas troca o código por um token nas plataformas que o exigem, e não guarda nada. Os acessos às suas contas ficam no porta-chaves do sistema e cada publicação vai diretamente do seu computador para a plataforma. Consulte a política de privacidade.')],
    final_title='O seu próximo vídeo pode ficar pronto hoje', final_text='Descarregue o newsreel, descreva o seu canal e deixe-o fazer o primeiro episódio.',
    footer_tag='Gerador de vídeos com IA, gratuito e de código aberto. Licença MIT.',
    footer=[('privacy.html', 'Política de privacidade'), ('terms.html', 'Termos de utilização'), ('#deauth', 'Eliminar os seus dados'), ('#cookies', 'Preferências de cookies'), (REPO + '/issues', 'Contacto'), (REPO, 'GitHub')],
    alt_demo='Um Short vertical feito com o newsreel',
)

ICON = (DOCS / 'assets' / 'logo.svg').read_text(encoding='utf-8').strip() if (DOCS / 'assets' / 'logo.svg').is_file() else ''
NAV_IDS = ['features', 'how', 'download', 'support', 'faq']


E = html.escape


def url(code):
    return BASE + LANGS[code][0]



X = {  # labels for the pages other than the home page, and the home page's newer parts
    'en': dict(
        about_nav='About', privacy_nav='Privacy', terms_nav='Terms',
        faq_more='Found a bug or have an idea?', faq_more_link='Open an issue on GitHub',
        gallery=dict(close='Close', prev='Previous', next='Next', open='Open larger'),
        about_title='About newsreel: who makes it', about_desc='newsreel is free, open-source software created by Felipe Venturini, with the help and support of Sioux.',
        about_h1='About newsreel',
        about_lead='newsreel is free, open-source software (MIT licence) for making and publishing videos with AI on your own computer. '
                   'It was created by Felipe Venturini, with the help and support of Sioux, and it is built in the open on GitHub.',
        about_people=[('Felipe Venturini', 'Creator and maintainer of newsreel.', 'https://felipe.venturini.me', 'felipe.venturini.me'),
                      ('Sioux', 'Helps and supports the development of newsreel.', 'https://sioux.ag', 'sioux.ag')],
        about_open_title='Built in the open',
        about_open='Anyone can read the code, report a bug, suggest an improvement or send a pull request. Questions and ideas go to the issues on GitHub.',
        about_open_btn='See the code on GitHub', about_issue_btn='Open an issue',
        privacy_title='newsreel: privacy policy', privacy_desc='Privacy policy of newsreel and of this website: what the app keeps on your computer, the sign-in broker and Google Analytics with consent.',
        terms_title='newsreel: terms of use', terms_desc='Terms of use of newsreel, open-source software that runs on your own computer and publishes to your own accounts.',
        deauth_title='newsreel: delete your data and remove access',
        deauth_desc="How to remove newsreel's access to your accounts and delete everything it stored. The project keeps no data about you.",
        notfound_title='newsreel: page not found', menu='Menu',
    ),
    'pt-br': dict(
        about_nav='Sobre', privacy_nav='Privacidade', terms_nav='Termos',
        faq_more='Encontrou um erro ou tem uma ideia?', faq_more_link='Abra uma issue no GitHub',
        gallery=dict(close='Fechar', prev='Anterior', next='Próxima', open='Abrir maior'),
        about_title='Sobre o newsreel: quem faz', about_desc='O newsreel é um software gratuito e de código aberto criado por Felipe Venturini, com a ajuda e o apoio da Sioux.',
        about_h1='Sobre o newsreel',
        about_lead='O newsreel é um software gratuito e de código aberto (licença MIT) para criar e publicar vídeos com IA no seu próprio computador. '
                   'Foi criado por Felipe Venturini, com a ajuda e o apoio da Sioux, e é desenvolvido de forma aberta no GitHub.',
        about_people=[('Felipe Venturini', 'Criador e mantenedor do newsreel.', 'https://felipe.venturini.me', 'felipe.venturini.me'),
                      ('Sioux', 'Ajuda e apoia o desenvolvimento do newsreel.', 'https://sioux.ag', 'sioux.ag')],
        about_open_title='Feito de forma aberta',
        about_open='Qualquer pessoa pode ler o código, relatar um erro, sugerir uma melhoria ou enviar um pull request. Dúvidas e ideias vão para as issues no GitHub.',
        about_open_btn='Ver o código no GitHub', about_issue_btn='Abrir uma issue',
        privacy_title='newsreel: política de privacidade', privacy_desc='Política de privacidade do newsreel e deste site: o que o app guarda no seu computador, o intermediário de login e o Google Analytics com consentimento.',
        terms_title='newsreel: termos de uso', terms_desc='Termos de uso do newsreel, software de código aberto que roda no seu computador e publica nas suas próprias contas.',
        deauth_title='newsreel: excluir seus dados e remover o acesso',
        deauth_desc='Como remover o acesso do newsreel às suas contas e apagar tudo o que ele guardou. O projeto não guarda dados seus.',
        notfound_title='newsreel: página não encontrada', menu='Menu',
    ),
    'pt-pt': dict(
        about_nav='Sobre', privacy_nav='Privacidade', terms_nav='Termos',
        faq_more='Encontrou um erro ou tem uma ideia?', faq_more_link='Abra uma issue no GitHub',
        gallery=dict(close='Fechar', prev='Anterior', next='Seguinte', open='Abrir em grande'),
        about_title='Sobre o newsreel: quem o faz', about_desc='O newsreel é um software gratuito e de código aberto criado por Felipe Venturini, com a ajuda e o apoio da Sioux.',
        about_h1='Sobre o newsreel',
        about_lead='O newsreel é um software gratuito e de código aberto (licença MIT) para criar e publicar vídeos com IA no seu próprio computador. '
                   'Foi criado por Felipe Venturini, com a ajuda e o apoio da Sioux, e é desenvolvido de forma aberta no GitHub.',
        about_people=[('Felipe Venturini', 'Criador e responsável pela manutenção do newsreel.', 'https://felipe.venturini.me', 'felipe.venturini.me'),
                      ('Sioux', 'Ajuda e apoia o desenvolvimento do newsreel.', 'https://sioux.ag', 'sioux.ag')],
        about_open_title='Feito de forma aberta',
        about_open='Qualquer pessoa pode ler o código, comunicar um erro, sugerir uma melhoria ou enviar um pull request. Dúvidas e ideias vão para as issues no GitHub.',
        about_open_btn='Ver o código no GitHub', about_issue_btn='Abrir uma issue',
        privacy_title='newsreel: política de privacidade', privacy_desc='Política de privacidade do newsreel e deste site: o que a aplicação guarda no seu computador, o intermediário de início de sessão e o Google Analytics com consentimento.',
        terms_title='newsreel: termos de utilização', terms_desc='Termos de utilização do newsreel, software de código aberto que corre no seu computador e publica nas suas próprias contas.',
        deauth_title='newsreel: eliminar os seus dados e remover o acesso',
        deauth_desc='Como remover o acesso do newsreel às suas contas e apagar tudo o que ele guardou. O projeto não guarda dados seus.',
        notfound_title='newsreel: página não encontrada', menu='Menu',
    ),
}
SRC = {'en': 'en', 'pt-br': 'pt', 'pt-pt': 'pt-pt'}  # suffix of each language's texts in scripts/site/
# Every page exists in the three languages. English keeps the addresses the platforms know (privacy.html, terms.html and
# oauth/deauthorize.html, the data deletion URL registered with Meta); the Portuguese pages sit under pt-br/ and pt-pt/.
PAGES = {
    'about': {c: LANGS[c][0] + 'about.html' for c in LANGS},
    'privacy': {c: LANGS[c][0] + 'privacy.html' for c in LANGS},
    'terms': {c: LANGS[c][0] + 'terms.html' for c in LANGS},
    'deauth': {'en': 'oauth/deauthorize.html', 'pt-br': 'pt-br/deauthorize.html', 'pt-pt': 'pt-pt/deauthorize.html'},
}
PERSON = {'@type': 'Person', '@id': BASE + '#felipe', 'name': 'Felipe Venturini', 'url': 'https://felipe.venturini.me',
          'sameAs': ['https://felipe.venturini.me', 'https://github.com/felipe-venturini']}
SIOUX = {'@type': 'Organization', '@id': BASE + '#sioux', 'name': 'Sioux', 'url': 'https://sioux.ag', 'sameAs': ['https://sioux.ag']}


def up_for(path):
    """'../' for each folder in a page's path from the site root."""
    return '../' * path.count('/')


def home_href(code, up):
    return up + LANGS[code][0] if (up or LANGS[code][0]) else './'


def langs_html(links, current, up):
    """links: {code: path from the site root}."""
    return ''.join(f'<a href="{up}{links[c] or "./"}" hreflang="{LANGS[c][1]}" lang="{LANGS[c][3]}" aria-label="{E(T[c]["lang_label"])}"'
                   + (' aria-current="true"' if c == current else '')
                   + f'><span class="long">{E(T[c]["lang_label"])}</span><span class="short">{LANGS[c][3].upper()}</span></a>'
                   for c in links)


def head(code, up, title, desc, canonical, alternates, *, analytics=True, extra='', robots='index, follow, max-image-preview:large', og_type='website'):
    t = T[code]
    alts = ''.join(f'<link rel="alternate" hreflang="{LANGS[c][1]}" href="{BASE}{p}">\n' for c, p in alternates.items())
    if 'en' in alternates and len(alternates) > 1:
        alts += f'<link rel="alternate" hreflang="x-default" href="{BASE}{alternates["en"]}">\n'
    og_alt = ''.join(f'<meta property="og:locale:alternate" content="{LANGS[c][2]}">\n' for c in alternates if c != code)
    return f'''<!doctype html>
<html lang="{LANGS[code][3]}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(title)}</title>
<meta name="description" content="{E(desc)}">
<meta name="robots" content="{robots}">
<meta name="theme-color" content="#2B3BFF">
<link rel="canonical" href="{canonical}">
{alts}<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="newsreel">
<meta property="og:title" content="{E(title)}">
<meta property="og:description" content="{E(desc)}">
<meta property="og:url" content="{canonical}">
<meta property="og:image" content="{BASE}img/og-{code}.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{E(t["og_title"])}">
<meta property="og:locale" content="{LANGS[code][2]}">
{og_alt}<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{E(title)}">
<meta name="twitter:description" content="{E(desc)}">
<meta name="twitter:image" content="{BASE}img/og-{code}.png">
''' + (f'<script src="{up}assets/analytics.js"></script>\n' if analytics else '') + f'''<link rel="icon" href="{up}assets/logo.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="{up}assets/logo-512.png">
<link rel="preload" href="{up}assets/fonts/bricolage.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{up}assets/home.css">
<script src="{up}assets/home.js" defer></script>
{extra}</head>
<body>
<a class="skip" href="#main">{E(t["skip"])}</a>
'''


def top(code, up, langs, *, home=False, current=''):
    """Header: brand, the section links (a menu button on narrow screens) and the language switcher."""
    t, x = T[code], X[code]
    h = '' if home else home_href(code, up)
    items = [(f'{h}#{i}', n, '') for i, n in zip(NAV_IDS, t['nav'])]
    items.append((up + PAGES['about'][code], x['about_nav'], 'about'))
    nav = ''.join(f'<a href="{href}"' + (' aria-current="page"' if key and key == current else '') + f'>{E(n)}</a>' for href, n, key in items)
    return f'''<header class="top"><div class="wrap">
  <a class="brand" href="{home_href(code, up)}" aria-label="newsreel">{ICON}<span>newsreel</span></a>
  <nav class="nav" aria-label="Site">{nav}</nav>
  <div class="langs" aria-label="Language">{langs}</div>
  <details class="menu"><summary aria-label="{E(x["menu"])}"><span></span></summary><nav aria-label="Site">{nav}</nav></details>
</div></header>
'''


def bottom(code, up, langs, *, analytics=True):
    t = T[code]
    links = []
    for h, x in t['footer']:
        if h == '#cookies':
            if analytics:
                links.append(f'<li><a href="#cookies" data-consent-open>{E(x)}</a></li>')
        elif h.startswith('http'):
            links.append(f'<li><a href="{h}">{E(x)}</a></li>')
        elif h in ('privacy.html', 'terms.html'):
            links.append(f'<li><a href="{up}{PAGES[h[:-5]][code]}">{E(x)}</a></li>')
        elif h == '#deauth':
            links.append(f'<li><a href="{up}{PAGES["deauth"][code]}">{E(x)}</a></li>')
        else:
            links.append(f'<li><a href="{up}{h}">{E(x)}</a></li>')
    links.insert(0, f'<li><a href="{up}{PAGES["about"][code]}">{E(X[code]["about_nav"])}</a></li>')
    return f'''<footer class="foot"><div class="wrap">
  <div><a class="brand" href="{home_href(code, up)}">{ICON}<span>newsreel</span></a><p>{E(t["footer_tag"])}</p></div>
  <ul>{''.join(links)}</ul>
  <div class="langs">{langs}</div>
</div></footer>
</body>
</html>
'''



def jsonld(code, t):
    graph = [
        {'@type': 'SoftwareApplication', '@id': BASE + '#app', 'name': 'newsreel',
         'description': t['description'], 'applicationCategory': 'MultimediaApplication',
         'applicationSubCategory': 'AI video generator', 'operatingSystem': 'macOS 12+, Windows 10+',
         'url': url(code), 'downloadUrl': RELEASES, 'installUrl': RELEASES, 'softwareHelp': REPO + '/blob/main/docs/desktop-app.md',
         'license': 'https://opensource.org/licenses/MIT', 'isAccessibleForFree': True,
         'inLanguage': ['en', 'pt-BR', 'pt-PT'], 'image': BASE + 'img/og-' + code + '.png',
         'screenshot': [BASE + 'img/' + s for s, _ in t['shots']],
         'offers': {'@type': 'Offer', 'price': '0', 'priceCurrency': 'USD'},
         'featureList': [f[1] for f in t['features']], 'keywords': t['keywords'],
         'author': {'@id': BASE + '#felipe'}, 'publisher': {'@id': BASE + '#org'}},
        {'@type': 'Organization', '@id': BASE + '#org', 'name': 'newsreel', 'url': BASE, 'logo': BASE + 'assets/logo-512.png',
         'sameAs': [REPO], 'founder': {'@id': BASE + '#felipe'}, 'sponsor': {'@id': BASE + '#sioux'}},
        PERSON, SIOUX,
        {'@type': 'WebSite', '@id': url(code) + '#site', 'url': url(code), 'name': 'newsreel', 'inLanguage': LANGS[code][1],
         'publisher': {'@id': BASE + '#org'}},
        {'@type': 'FAQPage', 'inLanguage': LANGS[code][1], 'mainEntity': [
            {'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in t['faq']]},
    ]
    return json.dumps({'@context': 'https://schema.org', '@graph': graph}, ensure_ascii=False, indent=1)


def home_links():
    return {c: LANGS[c][0] for c in LANGS}


def page(code):
    t, x = T[code], X[code]
    up = '../' if LANGS[code][0] else ''
    e = E
    alternates = home_links()
    langs = langs_html(alternates, code, up)
    trust = ''.join(f'<li>{e(v)}</li>' for v in t['trust'])
    plats = ''.join(f'<li>{e(p)}</li>' for p in PLATFORMS)
    problem = ''.join(f'<div class="card"><div class="ic" aria-hidden="true">{i}</div><h3>{e(h)}</h3><p>{e(p)}</p></div>' for i, h, p in t['problem'])
    feats = ''.join(f'<div class="feat"><div class="ic" aria-hidden="true">{i}</div><h3>{e(h)}</h3><p>{e(p)}</p></div>' for i, h, p in t['features'])
    g = x['gallery']
    shots = ''.join(f'<figure><a class="shot" href="{up}img/{s}" aria-label="{e(g["open"])}: {e(a)}"><img src="{up}img/{s}" alt="{e(a)}" loading="lazy" width="1920" height="1200"></a><figcaption>{e(a)}</figcaption></figure>' for s, a in t['shots'])
    how = ''.join(f'<li><b>{e(h)}</b><span>{e(p)}</span></li>' for h, p in t['how'])
    uses = ''.join(f'<div class="use"><h3>{e(h)}</h3><p>{e(p)}</p></div>' for h, p in t['uses'])
    cols = t['compare_cols']
    comp = ''.join(f'<tr><th scope="row">{e(a)}</th><td class="us">{e(b)}</td><td>{e(c)}</td></tr>' for a, b, c in t['compare'])
    faq = ''.join(f'<details><summary><h3>{e(q)}</h3></summary><p>{e(a)}</p></details>' for q, a in t['faq'])
    sponsors = (f'<div class="card support-card"><h3>{e(t["sponsors_title"])}</h3><p>{e(t["sponsors_text"])}</p>'
                f'<a class="btn primary" href="{SPONSORS}">♥ {e(t["sponsors_btn"])}</a></div>') if SPONSORS else ''
    extra = (f'<meta name="keywords" content="{e(t["keywords"])}">\n'
             f'<link rel="alternate" type="text/plain" href="{up}llms.txt" title="llms.txt">\n'
             f'<link rel="sitemap" type="application/xml" href="{up}sitemap.xml">\n'
             f'<script type="application/ld+json">\n{jsonld(code, t)}\n</script>\n')
    header = top(code, up, langs, home=True)
    return head(code, up, t['title'], t['description'], url(code), alternates, extra=extra) + header + f'''
<main id="main">
<section class="hero"><div class="wrap">
  <div class="hero-text">
    <span class="badge">{e(t["badge"])}</span>
    <h1>{t["h1"]}</h1>
    <p class="lead">{e(t["lead"])}</p>
    <div class="cta">
      <a class="btn primary big" href="{RELEASES}" data-dl data-mac="{e(t["cta_os"]["mac"])}" data-win="{e(t["cta_os"]["win"])}">⬇ <span>{e(t["cta"])}</span></a>
      <a class="btn ghost big" href="{REPO}">★ {e(t["cta2"])}</a>
    </div>
    <ul class="trust">{trust}</ul>
  </div>
  <div class="phone"><img src="{up}demo.gif" alt="{e(t["alt_demo"])}" width="300" height="533"></div>
</div></section>

<section class="platforms"><div class="wrap">
  <p>{e(t["platforms_title"])}</p>
  <ul>{plats}</ul>
  <p class="pnote">{e(t["platforms_note"])}</p>
</div></section>

<section class="block"><div class="wrap">
  <p class="kicker">{e(t["problem_kicker"])}</p>
  <h2>{e(t["problem_title"])}</h2>
  <div class="grid3">{problem}</div>
</div></section>

<section class="block alt" id="features"><div class="wrap">
  <p class="kicker">{e(t["features_kicker"])}</p>
  <h2>{e(t["features_title"])}</h2>
  <div class="grid4">{feats}</div>
  <h2 class="mt">{e(t["shots_title"])}</h2>
  <div class="shots" data-close="{e(g["close"])}" data-prev="{e(g["prev"])}" data-next="{e(g["next"])}">{shots}</div>
</div></section>

<section class="block" id="how"><div class="wrap">
  <p class="kicker">{e(t["how_kicker"])}</p>
  <h2>{e(t["how_title"])}</h2>
  <ol class="steps">{how}</ol>
</div></section>

<section class="block alt"><div class="wrap">
  <p class="kicker">{e(t["uses_kicker"])}</p>
  <h2>{e(t["uses_title"])}</h2>
  <div class="grid3">{uses}</div>
  <h2 class="mt">{e(t["compare_title"])}</h2>
  <div class="table"><table><thead><tr><th scope="col">{e(cols[0])}</th><th scope="col" class="us">{e(cols[1])}</th><th scope="col">{e(cols[2])}</th></tr></thead><tbody>{comp}</tbody></table></div>
</div></section>

<section class="block" id="download"><div class="wrap">
  <p class="kicker">{e(t["dl_kicker"])}</p>
  <h2>{e(t["dl_title"])}</h2>
  <p class="sub">{e(t["dl_sub"])} <a data-release href="{RELEASES}">{RELEASES.replace("https://", "")}</a></p>
  <div class="grid2">
    <div class="card dl" id="card-mac"><h3>macOS</h3><p>{e(t["dl_mac"])}</p><a class="btn primary" id="dl-mac" href="{RELEASES}">{e(t["cta_os"]["mac"])}</a></div>
    <div class="card dl" id="card-win"><h3>Windows</h3><p>{e(t["dl_win"])}</p><a class="btn primary" id="dl-win" href="{RELEASES}">{e(t["cta_os"]["win"])}</a></div>
  </div>
  <p class="note">{e(t["dl_note"])}</p>
</div></section>

<section class="block support" id="support"><div class="wrap">
  <p class="kicker">{e(t["support_kicker"])}</p>
  <h2>{e(t["support_title"])}</h2>
  <p class="sub">{e(t["support_sub"])}</p>
  <div class="grid3">
    {sponsors}<div class="card support-card"><h3>{e(t["pix_title"])}</h3><p>{e(t["pix_text"])}</p>
      <code class="pix" id="pix">{PIX_KEY}</code>
      <button class="btn primary" type="button" data-copy="{PIX_KEY}" data-done="{e(t["pix_copied"])}">{e(t["pix_copy"])}</button></div>
    <div class="card support-card"><h3>{e(t["star_title"])}</h3><p>{e(t["star_text"])}</p>
      <div class="row"><a class="btn line" href="{REPO}">★ {e(t["star_btn"])}</a> <a class="btn line" href="{REPO}/blob/main/CONTRIBUTING.md">{e(t["contrib_btn"])}</a></div></div>
  </div>
</div></section>

<section class="block alt" id="faq"><div class="wrap narrow">
  <p class="kicker">{e(t["faq_kicker"])}</p>
  <h2>{e(t["faq_title"])}</h2>
  <div class="faq">{faq}</div>
  <p class="faq-more">{e(x["faq_more"])} <a class="btn line" href="{REPO}/issues/new/choose">{e(x["faq_more_link"])}</a></p>
</div></section>

<section class="final"><div class="wrap">
  <h2>{e(t["final_title"])}</h2>
  <p>{e(t["final_text"])}</p>
  <a class="btn primary big" href="{RELEASES}" data-dl data-mac="{e(t["cta_os"]["mac"])}" data-win="{e(t["cta_os"]["win"])}">⬇ <span>{e(t["cta"])}</span></a>
</div></section>
</main>

''' + bottom(code, up, langs)


def about(code):
    x = X[code]
    up = '../' if LANGS[code][0] else ''
    alternates = PAGES['about']
    langs = langs_html(alternates, code, up)
    people = ''.join(f'<div class="card person"><h3>{E(n)}</h3><p>{E(d)}</p><a class="btn line" href="{h}">{E(label)} ↗</a></div>'
                     for n, d, h, label in x['about_people'])
    ld = json.dumps({'@context': 'https://schema.org', '@graph': [
        {'@type': 'AboutPage', '@id': BASE + alternates[code], 'url': BASE + alternates[code], 'name': x['about_title'],
         'inLanguage': LANGS[code][1], 'about': {'@id': BASE + '#app'}, 'isPartOf': {'@id': url(code) + '#site'}},
        {'@type': 'SoftwareApplication', '@id': BASE + '#app', 'name': 'newsreel', 'url': BASE,
         'author': {'@id': BASE + '#felipe'}, 'sponsor': {'@id': BASE + '#sioux'}},
        PERSON, SIOUX]}, ensure_ascii=False, indent=1)
    header = top(code, up, langs, current='about')
    return head(code, up, x['about_title'], x['about_desc'], BASE + alternates[code], alternates,
                extra=f'<script type="application/ld+json">\n{ld}\n</script>\n') + header + f'''
<main id="main">
<section class="block"><div class="wrap narrow">
  <h1 class="page-title">{E(x["about_h1"])}</h1>
  <p class="lead">{E(x["about_lead"])}</p>
  <div class="grid2 people">{people}</div>
  <h2 class="mt">{E(x["about_open_title"])}</h2>
  <p>{E(x["about_open"])}</p>
  <div class="row"><a class="btn primary" href="{REPO}">★ {E(x["about_open_btn"])}</a> <a class="btn line" href="{REPO}/issues/new/choose">{E(x["about_issue_btn"])}</a></div>
</div></section>
</main>

''' + bottom(code, up, langs)


SITE_SRC = Path(__file__).resolve().parent / 'site'


def rel(frm, to):
    """Link from the page at path `frm` to the page at path `to` (both from the site root)."""
    return up_for(frm) + to


def text_page(name, code, *, og_type='article'):
    """Privacy, terms and data deletion: the text from scripts/site/{name}.{lang}.html in the site layout.
    {R} in the text is the way up to the site root, {P} the privacy policy and {D} the data deletion page in the same language."""
    x = X[code]
    links = PAGES[name]
    here = links[code]
    up = up_for(here)
    langs = langs_html(links, code, up)
    src = 'deauthorize' if name == 'deauth' else name
    body = ((SITE_SRC / f'{src}.{SRC[code]}.html').read_text(encoding='utf-8')
            .replace('{R}', up).replace('{P}', rel(here, PAGES['privacy'][code])).replace('{D}', rel(here, PAGES['deauth'][code])))
    header = top(code, up, langs, current=name)
    ld = json.dumps({'@context': 'https://schema.org', '@type': 'WebPage', '@id': BASE + here, 'url': BASE + here,
                     'name': x[name + '_title'], 'description': x[name + '_desc'], 'inLanguage': LANGS[code][1],
                     'isPartOf': {'@id': url(code) + '#site'}, 'about': {'@id': BASE + '#app'}, 'dateModified': '2026-12-18'},
                    ensure_ascii=False, indent=1)
    return head(code, up, x[name + '_title'], x[name + '_desc'], BASE + here, links, og_type=og_type,
                extra=f'<script type="application/ld+json">\n{ld}\n</script>\n') + header + f'''
<main id="main" class="doc">
{body}
</main>

''' + bottom(code, up, langs)


def stacked(title, desc, body_en, body_pt, up, *, canonical, robots='index, follow'):
    """A page reached at one fixed address (the 404 page): English and Portuguese on the same page."""
    langs = ''
    header = top('en', up, langs)
    return head('en', up, title, desc, canonical, {}, analytics=False, robots=robots) + header + f'''
<main id="main" class="doc">
<div lang="en">
{body_en}
</div>
<hr>
<div lang="pt">
{body_pt}
</div>
</main>

''' + bottom('en', up, langs, analytics=False)


def notfound():
    up = '/'  # served for any missing path, at any depth
    en = '<h1>Page not found</h1>\n<p><a class="btn primary" href="/">Go to the newsreel home page</a></p>'
    pt = ('<h1>Página não encontrada</h1>\n<p class="row"><a class="btn primary" href="/pt-br/">Ir para o início (Brasil)</a> '
          '<a class="btn line" href="/pt-pt/">Ir para o início (Portugal)</a></p>')
    return stacked(X['en']['notfound_title'], 'Page not found.', en, pt, up, canonical=BASE, robots='noindex')


CALLBACK_JS = """// Meta (Facebook, Instagram, Threads) only answers to https addresses. This page does nothing with the answer:
// it hands it, as it came, to the newsreel app listening on this same computer (127.0.0.1), which checks the
// "state" it sent and trades the code for the token. Nothing is stored or sent anywhere else.
(function () {
  var l = (navigator.language || 'en').toLowerCase();
  var M = l === 'pt-pt' || l.indexOf('pt-pt') === 0 ? 1 : l.indexOf('pt') === 0 ? 2 : 0;
  var T = [
    ['Handing the sign-in back to the newsreel app on this computer...',
     'This page only finishes a sign-in started in the newsreel app.',
     'If nothing happened, go back to the newsreel app and press <b>Connect</b> again: the app must be open while you sign in.'],
    ['A devolver o início de sessão à aplicação newsreel neste computador...',
     'Esta página só conclui um início de sessão começado na aplicação newsreel.',
     'Se nada aconteceu, volte à aplicação newsreel e clique de novo em <b>Conectar</b>: a aplicação tem de estar aberta durante o início de sessão.'],
    ['Devolvendo o login para o app newsreel neste computador...',
     'Esta página só conclui um login iniciado no app newsreel.',
     'Se nada aconteceu, volte ao app newsreel e clique em <b>Conectar</b> de novo: o app precisa estar aberto durante o login.']][M];
  var msg = document.getElementById('msg');
  msg.textContent = T[0];
  var q = window.location.search || '';
  if (!q && window.location.hash) q = '?' + window.location.hash.slice(1);
  if (!/[?&](code|error)=/.test(q)) {
    msg.textContent = T[1];
    return;
  }
  window.location.replace('http://127.0.0.1:8765/callback' + q);
  setTimeout(function () {
    msg.innerHTML = T[2];
  }, 4000);
})();"""


def callback():
    """oauth/callback.html, the sign-in relay registered with Meta, Google and the broker. It keeps its address and
    its one job (hand the answer to the app on 127.0.0.1); no analytics, no referrer, not indexed."""
    up = '../'
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta name="robots" content="noindex, nofollow">
<meta name="theme-color" content="#2B3BFF">
<title>newsreel: back to the app</title>
<link rel="icon" href="{up}assets/logo.svg" type="image/svg+xml">
<link rel="stylesheet" href="{up}assets/home.css">
</head>
<body>
<header class="top"><div class="wrap">
  <a class="brand" href="{up}" aria-label="newsreel">{ICON}<span>newsreel</span></a>
</div></header>
<main id="main" class="doc relay">
<div class="summary"><p id="msg">Handing the sign-in back to the newsreel app on this computer...</p></div>
</main>
<script>
{CALLBACK_JS}
</script>
</body>
</html>
'''


def sitemap():
    rows = []
    for c in LANGS:
        alts = ''.join(f'<xhtml:link rel="alternate" hreflang="{LANGS[a][1]}" href="{url(a)}"/>' for a in LANGS)
        alts += f'<xhtml:link rel="alternate" hreflang="x-default" href="{url("en")}"/>'
        rows.append(f'  <url><loc>{url(c)}</loc>{alts}<changefreq>weekly</changefreq><priority>1.0</priority></url>')
    for name, pr in (('about', '0.6'), ('privacy', '0.3'), ('terms', '0.3'), ('deauth', '0.2')):
        links = PAGES[name]
        alts = ''.join(f'<xhtml:link rel="alternate" hreflang="{LANGS[a][1]}" href="{BASE}{p}"/>' for a, p in links.items())
        alts += f'<xhtml:link rel="alternate" hreflang="x-default" href="{BASE}{links["en"]}"/>'
        for p in links.values():
            rows.append(f'  <url><loc>{BASE}{p}</loc>{alts}<changefreq>monthly</changefreq><priority>{pr}</priority></url>')
    rows.append(f'  <url><loc>{BASE}llms.txt</loc><changefreq>monthly</changefreq><priority>0.5</priority></url>')
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
            + '\n'.join(rows) + '\n</urlset>\n')


def outputs():
    out = {DOCS / LANGS[c][0] / 'index.html': page(c) for c in LANGS}
    out.update({DOCS / PAGES['about'][c]: about(c) for c in LANGS})
    for name in ('privacy', 'terms', 'deauth'):
        out.update({DOCS / PAGES[name][c]: text_page(name, c) for c in LANGS})
    out[DOCS / 'oauth' / 'callback.html'] = callback()
    out[DOCS / '404.html'] = notfound()
    out[DOCS / 'sitemap.xml'] = sitemap()
    return out


def main(argv):
    stale = []
    for path, text in outputs().items():
        if '--check' in argv:
            if not path.is_file() or path.read_text(encoding='utf-8') != text:
                stale.append(str(path.relative_to(DOCS.parent)))
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding='utf-8')
    if stale:
        print('out of date, run python scripts/build_site.py:', ', '.join(stale))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
