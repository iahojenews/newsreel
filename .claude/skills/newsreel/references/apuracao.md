# Apuração

## Janela

O dia de cobertura é civil no fuso do canal: das 00:00 inclusive às 00:00 do dia seguinte, exclusive. Não é "últimas 24 horas". Converta horários internacionais antes de decidir (10h30 de domingo em Seul é sábado à noite em São Paulo).

- **Publicação ontem não prova acontecimento ontem.** Uma matéria de hoje pode comprovar um fato de ontem; um anúncio oficial de ontem pode ser o próprio fato.
- Data sem hora: `event_date` + evidência; não invente horário. Fronteira de fuso ambígua: confirme ou exclua.
- Artigo atualizado ou republicado não torna o fato novo. Relatório "revelado hoje" pode ser antigo: sem a data de publicação do órgão, fica de fora.
- Agregadores e newsletters diárias resumem o dia anterior e erram datas: confira cada item no anúncio primário.
- Resumos de busca erram nos dois sentidos (afirmam e negam). Leia a página primária antes de incluir ou excluir.

## Onde procurar

Anúncios e blogs oficiais, documentação, notas de versão, repositórios (releases, tags, commits datados), papers (primeira versão x revisão), registros oficiais e cobertura independente. Em português e inglês. Não limite a seleção a uma lista fixa de empresas.

Fins de semana têm pouco anúncio: procure fatos com horário próprio (data de commit e de tag, ID de post — no X, `(id >> 22) + 1288834974657` dá o instante em ms —, e-mails de listas públicas, `pubDate` de RSS). Site com anti-robô fica de fora; não contorne.

**Repositório em alta:** capture `https://github.com/trending?since=daily` no começo do dia seguinte, escolha um projeto ligado ao tema do canal, confira licença, criação, último push e avisos do README pela API pública. Diga "em alta no GitHub Trending, N estrelas no dia"; só chame de lançamento com release datado.

**Boato** só entra pelos fatos datados em volta dele (quem publicou, quem respondeu, o que mudou). Diga "ninguém mostrou em público", nunca "não aconteceu", e não explique motivo que ninguém publicou.

## Registro

Cada fonte em `sources`: `id`, `title`, `publisher`, `url` canônica, `kind` (`primary`/`independent`/`context`), `published_at` (ou `null`), `accessed_at`, opcionalmente `screen_label` (crédito curto na tela) e `description_label` (rótulo curto na descrição).

Cada pauta em `stories`: `id`, `kind` (`news`, `repo`, `paper`, `tool`, `context`, `explainer`), `title`, `summary`, `selection_reason`, `included`, `important`, `source_ids`, `event_key` estável (ex.: `empresa:produto:lancamento`, `github:dono/nome:trending`), `event_date`, `date_status: verified`, `date_evidence {source_id, explanation}`. Contexto (`kind: context`) explica antecedentes e aponta `anchor_story_ids`; nunca é apresentado como novidade.

Registre exclusões úteis (`included: false` + motivo): duplicata, fora da janela, data incerta, pouca relevância. Isso evita refazer a pesquisa.

Afirmações comparativas, controversas ou extraordinárias pedem confirmação independente ou atribuição explícita ("segundo a empresa"). Benchmark do fornecedor não vira conclusão geral.

## Histórico

`nr history episodes/<data>/episode.json` compara `event_key` e URLs com todas as edições concluídas. Repetição só como continuidade: `follow_up` com `previous_story_refs`, `new_facts` (fato novo do dia de cobertura, com fonte) e `why_material`. Leia também os títulos do histórico (`data/editorial-history.json`): a mesma notícia com outra manchete não é pega pela chave.
