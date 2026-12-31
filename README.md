# ShortsEdit

<img src="shortsedit/assets/icon.png" width="96" alt="Icone do ShortsEdit">

Editor de videos para status (9:16, 1080x1920) em Python + FFmpeg.
Gera clipes com slow, split, filtros de cor por ambiente, texto animado, thumb, avatar
(inclusive emojis), transicoes de efeito, templates de audio por estilo, trechos em lote
(por letra, tempo ou deteccao de cena), downloads do YouTube/Instagram e um agente de IA
que sugere e monta roteiros executaveis ou roteiros textuais `.md` por funcao narrativa.

![Janela principal - Studio](screens/studio.png)

| Assistente IA | Roteiros |
|---|---|
| ![Assistente IA](screens/assistente_ia.png) | ![Roteiros](screens/roteiros.png) |

| Trechos em lote | Renderizacoes |
|---|---|
| ![Trechos em lote](screens/trechos.png) | ![Renderizacoes](screens/renderizacoes.png) |

| Contextos de rede social | Sobre |
|---|---|
| ![Contextos de rede social](screens/contextos.png) | ![Sobre](screens/sobre.png) |

## Requisitos

- Python 3.10+ (com Tkinter para a interface grafica - ja vem no instalador oficial)
- FFmpeg e FFprobe no PATH (testado com FFmpeg 8)
- Dependencias Python: `pillow` e `yt-dlp` (veja `requirements.txt`)

## Instalacao

```powershell
uv venv .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
```

Ou com pip normal (Linux/macOS/Windows):

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

## Uso

Interface grafica (Tkinter, multiplataforma, tema escuro "neon"):

```powershell
.venv\Scripts\python.exe -m shortsedit.gui     # ou run_gui.bat
```

Menu no terminal:

```powershell
.venv\Scripts\python.exe -m shortsedit.menu    # ou run.bat
```

Outros modulos uteis:

```powershell
.venv\Scripts\python.exe -m shortsedit.ai                   # chat com o agente de IA
.venv\Scripts\python.exe -m shortsedit.ytclip "URL"         # baixa trecho, "tudo" ou video inteiro
.venv\Scripts\python.exe -m shortsedit.ytmeta "URL"         # baixa metadados + thumb
.venv\Scripts\python.exe -m shortsedit.lyrics "Musica Artista"
.venv\Scripts\python.exe -m shortsedit.trechos              # cria trechos a partir do .lrc
.venv\Scripts\python.exe -m shortsedit.meta                 # metadados + thumbs dos videos locais
```

## Pasta de trabalho (entradas/saidas personalizadas)

Os dados ficam numa pasta de trabalho configuravel, com as pastas internas padrao:
`videos/`, `out/`, `trechos/`, `meta/`, `assets/` (e `ai_config.json`).

- Padrao/sugestao: `~/Documents/ShortsEdit` (criada automaticamente na primeira execucao)
- Trocar: no menu (`D)`), na GUI (`Mudar diretorio...` / `Padrao (Documentos)`) ou pela
  variavel de ambiente `SHORTSEDIT_WORKDIR` (tem prioridade)
- A escolha fica salva em `%APPDATA%\ShortsEdit\config.json` (Windows) ou
  `~/.config/ShortsEdit/config.json` (Linux/macOS)
- `Abrir pasta de arquivos` / `Abrir videos` e `Abrir diretorio` abrem a pasta no explorador
- O codigo pode ficar em qualquer lugar; os dados nao dependem dele (pronto para build)

## Estrutura

```
shortsedit/
  editor.py      nucleo de renderizacao (filtros FFmpeg, overlay, audio, ciclo, render_plan)
  menu.py        menu interativo no terminal
  gui.py         interface grafica (Tkinter, tema neon, janelas IA/Config/diretorios/historico)
  paths.py       pasta de trabalho configuravel (Documentos/ShortsEdit por padrao)
  ai.py          agente de IA (varios provedores, roteiro JSON executavel)
  tags.py        etiquetas #hashtag: ambiente, regiao/cultura e funcao narrativa (meta/tags.json)
  contextos.py   contextos de rede social e ambientacoes preferidas (meta/contextos.json)
  roteiros.py    historico de roteiros JSON e textuais .md (meta/roteiros/)
  aleatorio.py   receitas aleatorias e ciclo de efeitos
  lyrics.py      busca letras sincronizadas (LRCLIB) e gera .srt
  trechos.py     trechos por letra (.lrc), tempo fixo, deteccao de cena ou manual
  ytmeta.py      metadados + thumbnail do YouTube
  ytclip.py      download de video/clipe do YouTube (compacta arquivos grandes)
  meta.py        metadados + thumbs dos videos locais
  controlado.py  exemplo de sequencia fixa de efeitos
docs/            prints da interface e do assistente
ai_config.example.json  modelo de configuracao da IA
run.bat / run_gui.bat   atalhos no Windows
```

## Fluxo na GUI

A janela principal tem abas: **Studio | Assistente IA | Roteiros | Renderizacoes | Sobre**,
com seletor de **Tema** no topo (`neon` roxo/rosa, `azul`, `verde` — salvo em `meta/ui.json`).
**Config. IA** e **Contextos** ficam no topo; **Renderizacoes** lista os mp4 de `out/`.

1. **Arquivos** (aba Studio): lista os videos de `videos/` e os trechos mp4 gerados (selecao
   multipla; `1+2` no menu para mixar). Botoes: `Baixar video clip do YouTube`, mudar/abrir pasta.
2. **Trecho**: Inicio/Fim/Fade, **Criar trecho (mp4 com letra)** e **Trechos (lote)...**
   (janela de trechos: gerar por tempo/cena, filtrar, rotular, renderizar em lote, unir).
3. **Efeitos**: Modo (controlado/aleatorio), Slow (`sem`/`no` = sem slow), Split, Filtro de cor
   (`auto` escolhe pelo ambiente), Zoom, Moldura, Estilo/animação de texto, Textura, Estilo de
   audio, Transicao de efeito (10/15/20s), Texto, Thumb, Avatar (arquivo ou emoji do ambiente).
4. **YouTube**: baixar letra + trechos, clipe (Inicio/Fim) ou video inteiro.
5. **Contextos**, **Sobre**, **Assistente IA**, **Roteiros IA** e **Config. IA** no topo.

No modo aleatorio sao geradas 2 versoes (`_v1`, `_v2`); a v2 ganha transicao automatica de
efeitos a cada 15s quando 2+ clipes somam mais de 30s.

## Etiquetas de ambientacao (#hashtags)

Cada musica/video pode receber hashtags de estilo em `meta/tags.json`
(`#sensual`, `#romantico`, `#festejo`, `#triste`, `#religioso`, `#infantil`, `#motivacional`).
Essas tags entram no contexto do assistente IA, que passa a evitar combinacoes
conflitantes (ex.: musica `#sensual` num roteiro `#romantico`) e o roteiro e
validado/reenviado ao modelo se misturar ambientes.

```powershell
.venv\Scripts\python.exe -m shortsedit.tags            # gera/atualiza automaticamente pelo titulo e letra
.venv\Scripts\python.exe -m shortsedit.tags --listar   # mostra as etiquetas atuais
.venv\Scripts\python.exe -m shortsedit.tags --forcar   # refaz tudo (descarta ajustes manuais)
```

Alem das etiquetas de ambiente, existem rotulos de **contexto regional/cultural**
(`#latino`, `#brasileiro`, `#europeu`, `#estadunidense`, `#asiatico`, `#africano`,
`#internacional`, `#misto`), de **cena de fundo** (`#fundo`, `#broll`, `#background`,
`#aesthetic`, `#vibe`) e de **funcao narrativa** para trechos
(`#abertura`, `#comedia`, `#transicao`, `#acao`, `#emocional`, `#encerramento`), todos com
varias variacoes reconhecidas. Na GUI, **Editar tags do selecionado** (janela principal) e
**Rotular selecionados** (janela Trechos) aplicam as etiquetas em lote.

O arquivo pode ser editado a mao (suas etiquetas sao preservadas nas proximas
execucoes):

```json
{
  "Nome da Musica.mp4": ["#romantico", "#praiano"],
  "Outra Musica.mp4": ["#sensual", "#festejo"]
}
```

## Workspace em RAM e backups

Durante a execucao o app mantem em memoria um espelho dos arquivos-texto da pasta de trabalho
(`.json`, `.txt`, `.md`, `.lrc`, `.srt`, etc., exceto segredos como `ai_config.json` e cookies)
com livro-caixa (`meta/workspace_journal.jsonl`) das mudancas. O disco continua sendo a fonte
da verdade (write-through); mudancas feitas por outros modulos sao detectadas por `mtime/hash`
e um backup zip e salvo em `meta/backups/workspace_<data>_<motivo>.zip` a cada ~60s se algo
mudou, ao fechar o app e manualmente:

```powershell
.venv\Scripts\python.exe -m shortsedit.workspace --backup
.venv\Scripts\python.exe -m shortsedit.workspace --listar
.venv\Scripts\python.exe -m shortsedit.workspace --restaurar <zip|ultimo>
```

Ficam os 10 backups mais recentes.

O Assistente IA (chat) pode chamar ferramentas (`shortsedit/tools.py`) respondendo com um bloco
JSON `{"ferramenta": "...", "args": {...}}`: `workspace_listar`, `workspace_ler`,
`workspace_buscar`, `workspace_validar` (json invalido, links/tags/trechos/roteiros),
`workspace_escrever` (faz backup antes), `listar_videos` e `gerar_trechos_lote`
(`tempo`, `cenas`, `capitulos`, `manual`). O resultado volta para o modelo e ele conclui a
resposta; a lista de arquivos do app atualiza depois. Para pedidos que viram plano JSON
executavel (`Pedir mix`) ou `.md`, o modelo ainda recebe as fontes direto no prompt.

## Nomeacao de arquivos

Videos baixados e renderizados seguem `[indice]_[nome_original]_[data].mp4`, onde:
- `indice` = 3 numeros + tipo (`ENT` download, `TRC` trecho renderizado, `OUT` render final),
  sequencial por tipo (ex.: `001ENT`, `002TRC`, `003OUT`);
- `nome_original` = titulo do video/roteiro/trecho (sanitizado);
- `data` = `YYYYMMDD`.

Os metadados em `meta/youtube/` (`.json` e `.jpg`) usam o mesmo nome-base do video
(`001ENT_Titulo_20261230.json/.jpg`); o `meta/links.json` guarda o mapa arquivo -> id. Nomes
antigos por id continuam funcionando. Trechos renderizados renomeiam o `.json` do trecho junto
com o `.mp4` (mantendo as tags).

Para migrar arquivos antigos nomeados por id:

```powershell
.venv\Scripts\python.exe -m shortsedit.migrar
```

A migracao renomeia videos, `.srt`, metadados/thumbs e atualiza `links.json`, `tags.json`,
`thumbs_map.json`, `trechos/*.json` e `meta/roteiros/*.json`; antes cria um backup em
`meta/backup_nomes_<data>.zip`.

## Cena de fundo (B-roll) pela IA

Nos roteiros, um clipe pode incluir `"fundo": "videos/broll.mp4"` (e opcional `"fundo_inicio"`):
o visual do B-roll (video/imagem, em loop se curto) roda por tras do AUDIO do clipe principal.
A IA recebe as tags `#fundo/#broll/#aesthetic/#vibe` dos videos e, quando o pedido citar cena de
fundo/B-roll (ou para cobrir um trecho musical), escolhe uma fonte local ou sugere baixar com
tempo de corte em `sugestoes_download`.

## Videobook (mbook) para Kwai (~5 min)

Modulo `shortsedit/mbook.py`: cria `mbook/<projeto>/` com `roteiro.json`, `roteiro.md`,
`audio/` (narracao TTS via System.Speech), `cortes/` (um mp4 por cena) e `final/` (mp4
concatenado). Cada cena tem texto narrado, fundo (video/imagem em loop), `fundo_inicio` e
`volume_fundo` em % (o audio do fundo entra mixado em XX% com a narracao em 100%).

```powershell
.venv\Scripts\python.exe -m shortsedit.mbook novo --titulo "Minha Historia" --texto roteiro.txt `
  --fundo videos/broll.mp4 --volume 20 --alvo 300 --cortes --final
```

O texto e dividido automaticamente em cenas (~22s por cena; ~4000-4500 chars para ~5 min) e
cada narracao e gerada por TTS (`voz` opcional). Pelo Assistente IA, a ferramenta `mbook_criar`
faz o mesmo (com `"renderizar": true` gera cortes+final). Aviso se a duracao total ficar
>15% fora do alvo.

**TTS**: usa `edge-tts` (vozes neurais pt-BR, ex.: `pt-BR-FranciscaNeural`, `pt-BR-AntonioNeural`,
mp3) quando instalado; se falhar/offline cai para `System.Speech` do Windows (wav). Dependencia
em `requirements.txt` (`edge-tts`).

**Marca de informacao**: cada cena recebe por padrao uma marca d'agua discreta no canto inferior
direito com o titulo do livro, a voz TTS e o video de fundo (`marca_info: true`); pode ser
desligada com `false` ou customizada com um texto no `roteiro.json`/`mbook_criar`.

**Legendas e fundo curto**: por padrao cada cena grava legenda sincronizada do texto falado
(`legendas: true`; estilo caixa/segoe/branco). Se o video/imagem de fundo for mais curto que a
cena, o app aplica **slow** (`setpts`) para preencher a duracao em vez de repetir o trecho
inicial; o audio do fundo tambem e desacelerado (`atempo`) e fica em `volume_fundo%`. Se um
**Fundo 2 (alternativo)** (`fundo2`) for informado, a cena curta mistura os dois B-rolls
(metade/metade com crossfade).

**Outro final (5–15s, padrao 8s)**: sempre que ha `outro` no roteiro, o final inclui um encerramento
com video/imagem de fundo escuro (ou gradiente escuro automatico) e creditos que descem,
param centralizados e somem suavemente (fade):
apresentacao do livro, o que foi lido, o que falta ler, convite para continuar no proximo video
e "Feito com ShortsEdit — editor de videos para status 9:16". Editavel em `roteiro.json` (`outro`:
`duracao_s`, `fundo_escuro`, `linhas`) ou via `mbook_criar` (`outro_s`, `fundo_escuro`, `lido`,
`falta_ler`, `continuar`; `outro_s=0` desliga). O mp4 fica em `mbook/<projeto>/outro/` e entra no
final.

**Renderizar o final depois**: cada projeto recebe um template editavel `render_final.py`
(flags `RENDER_CORTES`, `RENDER_OUTRO`, `RENDER_FINAL`). Tambem da para rodar:

```powershell
.venv\Scripts\python.exe -m shortsedit.mbook render mbook/<projeto>
.venv\Scripts\python.exe -m shortsedit.mbook render mbook/<projeto> --sem-cortes --sem-outro
```

Pelo chat/IA use a ferramenta `mbook_render` (projeto ou livro; `cortes`/`outro`/`final`) para
renderizar sem refazer o roteiro/TTS.

**Na GUI**: botao **Videobook...** na secao 2 (Studio) abre o dialogo: titulo, fundo (B-roll),
volume do fundo %, duracao alvo, voz TTS, **Outro (s)**/fundo escuro, roteiro falado e opcao
"gerar tambem cortes mp4 + final". Tudo fica em `mbook/<projeto>/` (`roteiro.json/.md`, `audio/`,
`cortes/`, `outro/`, `final/`).

**Encerramento / serie**: o seletor **Encerramento** (`Fechamento` / `Continua`) + **Serie: Parte X de Y**
preenche o outro: ex.: Parte 1 de 5 -> `Parte 1/5` e `Continua na Parte 2!`; na ultima parte fecha
com `Fim`; `Fechamento` gera encerramento final. Tambem via `mbook_criar`
(`tipo_encerramento`, `parte`, `total_partes`, `proxima_parte`) ou `outro` no `roteiro.json`.

**PDFs (`mbook/pdf/`)**: PDFs ficam em `mbook/pdf/` e sao catalogados em
`mbook/pdf/catalogo.json` com `titulo`, `tags` (#hashtags) e `rotulos` (categorias livres):

```powershell
.venv\Scripts\python.exe -m shortsedit.mbook pdf add livro.pdf --tags "#historia #acao" --rotulos "fonte,capitulo"
.venv\Scripts\python.exe -m shortsedit.mbook pdf listar --tag "#historia"
.venv\Scripts\python.exe -m shortsedit.mbook pdf rotular livro.pdf --tags "#romantico" --rotulos "roteiro"
```

Pelo chat/IA: ferramenta `mbook_pdf` (`listar`/`adicionar`/`rotular`). O catalogo entra no
contexto (`## PDFs (mbook/pdf)`) e no workspace.

## Trechos em lote

A janela **Trechos (lote)...** (secao 2) usa os videos selecionados na janela principal:

- **tempo**: cortes fixos por `Duracao`, `Passo` e `Inicio` (segundos);
- **cenas**: cortes por mudanca de cena detectada pelo FFmpeg (`showinfo`), respeitando duracao;
- **capitulos**: le os timestamps da descricao do YouTube (`0:00 - Artista - Musica`) ou os
  `chapters` salvos em `meta/youtube/<id>.json` e cria um trecho por capitulo, ja com o titulo da
  faixa como texto (origem `capitulo`); o campo **Duracao (s)** limita o tamanho de cada trecho
  (0 = capitulo inteiro). No fallback automatico (sem letra) o limite e o campo **Fim** da
  secao 2 (padrao 10s; use `0` para o capitulo inteiro);
- gera `.json` em `trechos/<titulo-do-video>/` com `origem` (`letra`/`tempo`/`cena`/`manual`)
  e texto opcional;
- lista com filtro por video/texto/tag, preview, **Selecionar video todo**, **Rotular
  selecionados**, **Renderizar selecionados**, **Unir selecionados** (mesmo video), **Excluir**;
- trechos antigos de letra nao sao apagados ao gerar tempo/cena; a pasta usa o titulo do video
  (mesma convencao dos trechos com letra).

## Roteiro textual (.md) por funcao narrativa

No **Assistente IA**, o botao **Roteiro .md** (ou pedir citando `.md`/`markdown`/`textual`/`por
funcao`) gera um roteiro em Markdown organizado em secoes (abertura/nostalgia, comedia/memes,
acao/climax, emocional/encerramento), usando as fontes locais com arquivo + inicio-fim sugeridos,
tags/descricoes e sugestoes de busca quando faltar fonte. Fica em `meta/roteiros/*.md` e aparece
em **Roteiros salvos** (preview, editar, excluir).

## Contextos de rede social

O botao **Contextos** (janela principal e Assistente IA) edita as ambientacoes preferidas por
rede: YouTube, Instagram, Kwai, TikTok, X e Facebook (uma ou mais por rede), salvas em
`meta/contextos.json`. No Assistente IA, o seletor **Rede** define o contexto ativo. O contexto e
**nao bloqueante**: orienta a IA e o pedido do usuario sempre prevalece.

## Cores, avatares e conflitos

- Filtros de cor por ambiente: `alegre_sol/alegre_festa`, `triste_frio/triste_melancolico`,
  `romantico_rosa/romantico_sonho`, `agitado_neon/agitado_pista`; o filtro `auto` escolhe pelo
  ambiente e alterna as variacoes por clipe nos roteiros.
- Avatares de emoji por ambiente em `assets/avatares/` (alegre, triste, romantico, agitado,
  festejo, sensual, motivacional, infantil), selecionaveis ao lado do campo Avatar.
- Conflitos de ambientacao nunca abortam: o roteiro e salvo com o aviso **CONFLITO GRAVE** e o
  usuario decide gerar mesmo assim, editar (JSON) ou excluir.

## Divulgacao e prints

Os prints atuais ficam em `screens/` (Studio, Assistente IA, Roteiros, Renderizacoes, Trechos,
Contextos, Config. IA e Sobre). Veja `docs/DIVULGACAO.md` para legendas, textos prontos para post
e checklist de publicacao.

Screens antigos (legado): `docs/screen_main.png`, `docs/screen_ai.png` e
`docs/screen_settings.png`.

## Historico de roteiros

Todo roteiro JSON gerado pelo assistente e salvo em `meta/roteiros/` com data,
titulo, pedido e as hashtags de ambientacao — mesmo que voce nao gere o mix na hora.

- **GUI**: botao `Roteiros IA` (janela principal) ou `Roteiros salvos` (Assistente IA)
  mostra o historico, a descricao do roteiro e permite `Gerar mix selecionado` ou excluir.
- **Terminal**: `/roteiros` lista e `/gerar <n>` gera um roteiro no chat da IA, ou:

```powershell
.venv\Scripts\python.exe -m shortsedit.roteiros            # lista o historico
.venv\Scripts\python.exe -m shortsedit.roteiros gerar 1    # gera o roteiro numero 1
```

## Conferencia de titulo (letra x video)

Antes de aplicar letra/trechos, o app compara o titulo do link do YouTube com o
titulo do video selecionado (metadados em `meta/youtube/` ou nome do arquivo; se
o arquivo tem o id do YouTube, aceita quando o id confere). Se nao bater, aborta
com o motivo em vez de gravar a letra no video errado. A letra encontrada no
LRCLIB tambem e conferida contra o titulo do link.

Para conferir .srt ja existentes e corrigir os errados (rebaixa a letra usando
o link salvo em `meta/links.json`):

```powershell
.venv\Scripts\python.exe -m shortsedit.lyrics --conferir
.venv\Scripts\python.exe -m shortsedit.lyrics --corrigir
```

## Links salvos (meta/links.json)

Todo download (metadados, clipe inteiro/cortado ou letra) registra a URL do YouTube
em `meta/links.json`, por id e por nome de arquivo. Assim da para rebaixar letra ou
corrigir depois sem procurar o link: na GUI, com o campo de link vazio ele usa o
link salvo do video selecionado; no menu, o link salvo aparece como padrao.

```powershell
.venv\Scripts\python.exe -m shortsedit.links   # importa metadados antigos e lista os links
```

## Efeitos

- `speed`: slow (0.5 a 2.0) ou sem slow (audio com `atempo`, mantem o tom)
- `split`: video duplicado em cima/baixo (desativado automaticamente em trecho mp4 com letra)
- `cards` (Cartas): abertura que fatia o quadro wide (16:9) em 3 tiras verticais, entra com elas
  da esquerda para a direita como cartas de baralho e faz flip horizontal em sequencia antes de
  voltar ao clipe normal (ignorado quando o ciclo de efeitos esta ativo)
- `color`: vivido, filme, mono, quente, frio
- `zoom`: `in` (fixo 1.15x) ou `pan`
- `frame`: `borda` (moldura branca)
- `texture`: `grao` (ruido temporal) ou `luz` (light leak)
- `text_style`: padrao, sombra, neon, caixa, contorno, brilho (ou `auto`)
- `text_font`: arial, impact, georgia, trebuchet, segoe, segoe_script, comic, consolas (ou `auto`)
- `text_color`: branco, rosa, dourado, azul, vermelho, roxo, verde, ciano, amarelo, laranja (ou `auto`)
- `text_pos`: base, topo, centro, topo_esq, topo_dir, base_esq, base_dir, esq, dir (ou `auto`)
- `text_orient`: horizontal, vertical, diagonal (ou `auto`)
- `text_anim`: surgir (aparece suave), rolar (entra pela lateral), descer, subir, fade, slide (ou `auto`)
  - `auto` escolhe fonte, cor, estilo, posicao e animacao pelo contexto/tags do video:
    romantico -> segoe_script + rosa + brilho + horizontal/surgir; triste -> georgia + azul +
    sombra + descer; festejo -> impact + amarelo + contorno + diagonal/rolar; sensual ->
    impact + vermelho + neon + diagonal/rolar; motivacional -> impact + verde + contorno +
    vertical/subir; trecho com letra -> topo (para nao sobrepor a letra gravada)
- `thumb`: card 16:9 com slide-in (vinculada ao video pelo `meta/thumbs_map.json`)
- `watermark`: marca d'agua de texto translucida no canto inferior direito (checkbox
  **Marca d'agua** + campo **Divulgacao (marca)** na GUI; tambem aceita `"watermark"` nos roteiros)
- `avatar`: foto circular com anel branco
- `audio_style`: reggaeton, reggae, pop, dance, disco, mpb
- `cycle`: troca automatica de efeitos a cada 10/15/20s com xfade
- mix de 2+ clipes com crossfade (xfade + acrossfade)
- saida 1080x1920 H.264/AAC com teto de 6 Mbps

## Letras, trechos e player

- `lyrics` busca letra sincronizada no LRCLIB escolhendo a versao de duracao mais proxima do
  video; gera `.lrc`, `.json`, `.txt` e um `.srt` ao lado do video (o PotPlayer carrega sozinho)
- Trechos: cada linha vira `trechos/<musica>/NN_mmss.json`; da para gerar mp4 com a letra
  gravada, incluindo frases em sequencia (intervalo `13-18` no menu / "Unir selecionados" na GUI)
- Ajuste de sincronia (offset em segundos) no download da letra

## Downloads do YouTube (cookies e solver JS)

O yt-dlp atual usa `yt-dlp-ejs` + um runtime JavaScript para resolver os desafios (n/signature) do
YouTube; sem isso o video aparece so com storyboards ou "nenhum formato baixavel". O app habilita
automaticamente Node.js, Deno, Bun ou QuickJS que estiver no PATH — instale o Node.js (recomendado)
ou o Deno.

## Downloads do YouTube (cookies)

Se o yt-dlp falhar com `Sign in to confirm you're not a bot`, o ShortsEdit tenta
automaticamente cookies de arquivo/navegador, nesta ordem:

1. `yt_config.json` na pasta de trabalho: `{"cookies_file": "caminho/cookies.txt"}` ou
   `{"cookies_browser": "firefox"}` (tambem editavel pela GUI: campo **Cookies .txt** na
   secao YouTube)
2. Variaveis `SHORTSEDIT_COOKIES_FILE` / `SHORTSEDIT_COOKIES_BROWSER`
3. Navegadores instalados (edge, chrome, firefox, brave, chromium, opera)

O jeito mais confiavel em Windows e exportar as cookies com a extensao
"Get cookies.txt LOCALLY" (navegador logado no YouTube) e apontar o `.txt` no campo
**Cookies .txt** da GUI (ou `cookies_file`). Chrome/Edge novos podem bloquear a leitura
automatica (banco de cookies travado / criptografia nova).

## Agente de IA

Chat criativo que le videos locais, metadados do YouTube, trechos e letras para sugerir
dublagem/roteiro, trechos de rimas e refrao, musicas tematicas e mixagens.

Configuracao: copie `ai_config.example.json` para `ai_config.json` na pasta de trabalho
(ou use **Config. IA** na GUI). O arquivo guarda varios provedores conectados ao mesmo tempo
e qual esta ativo:

```json
{
  "mode": "local",
  "providers": {
    "local":    {"base_url": "http://127.0.0.1:8080/v1", "model": "local-model", "api_key": "no-key"},
    "openai":   {"base_url": "https://api.openai.com/v1", "model": "gpt-4o-mini", "api_key": ""},
    "deepseek": {"base_url": "https://api.deepseek.com/v1", "model": "deepseek-chat", "api_key": ""},
    "gemini":   {"base_url": "https://generativelanguage.googleapis.com/v1beta/openai", "model": "gemini-2.0-flash", "api_key": ""},
    "openrouter": {"base_url": "https://openrouter.ai/api/v1", "model": "auto", "api_key": ""}
  }
}
```

- `mode` e o provedor ativo; pela janela **Config. IA** da para adicionar outros compativeis
  com OpenAI (groq, openrouter, mistral...), testar o servidor e detectar o modelo local
- **Modelo automatico**: deixe o campo Modelo vazio ou `auto` que o app lista `/models` do
  provedor (com o API key) e escolhe um modelo de chat disponivel; a janela Config. IA tambem
  tem links para obter chave/console de cada provedor
- `model = "auto"` e resolvido na primeira chamada e fica em cache no processo
- `max_tokens` padrao 4096 (ajustavel por `SHORTSEDIT_AI_MAX_TOKENS` ou `"max_tokens"` no
  `ai_config.json`); se o provedor responder 402 dizendo quantos tokens da para pagar, o app
  reenvia automaticamente com esse limite
- Qualquer servidor compativel com OpenAI funciona: llama.cpp `llama-server`, Ollama,
  OpenAI, DeepSeek, Gemini (endpoint de compatibilidade)
- Variaveis: `SHORTSEDIT_AI_PROVIDER`, `SHORTSEDIT_AI_MODE`, `SHORTSEDIT_AI_BASE`,
  `SHORTSEDIT_AI_MODEL`, `SHORTSEDIT_API_KEY`
- **Pedir mix**: o agente devolve um roteiro JSON (`clipes` com fonte/inicio/fim/texto/efeitos,
  `base`, `fade`), que o editor renderiza clipe a clipe e mixa com crossfade
  (`editor.render_plan`); no CLI use `/mix <pedido>`

## Build (executavel Windows)

```powershell
.\build.bat
```

O script garante o `.venv`, instala o PyInstaller se faltar e usa `ShortsEdit.spec` para gerar
`dist\ShortsEdit.exe` (onefile, com icone `shortsedit/assets/icon.ico`, `yt_dlp` e `shortsedit/assets`
embutidos). O entrypoint e `shortsedit_gui.py`. Tambem da para rodar direto:

```powershell
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean ShortsEdit.spec
```

FFmpeg/FFprobe continuam como dependencia externa no PATH. Os dados ficam em
`Documents\ShortsEdit` (ou `SHORTSEDIT_WORKDIR`), fora do executavel. `build/` e `dist/` ficam no
`.gitignore`.

### Instalador Windows (Inno Setup)

Com `dist\ShortsEdit.exe` gerado:

```powershell
.\installer.bat
```

Gera `dist\ShortsEdit_Setup_v0.4.0.exe` (instala por usuario em `Programs\ShortsEdit`, atalho no
menu Iniciar/opcional na Area de Trabalho, desinstalador e aviso se FFmpeg/FFprobe nao estiverem
no PATH). O `installer.bat` instala o Inno Setup via `winget` se o `iscc` nao existir; o script do
instalador e `installer.iss`.

## Repositorio

https://github.com/Hiseg-dev/ShortsEdit

```bash
git add .
git commit -m "ShortsEdit: editor de videos para status"
git push -u origin main
```

`.gitignore` exclui `.venv/`, `ai_config.json` (token), `videos/`, `out/`, `trechos/`, `meta/` e `assets/`.
