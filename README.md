# ShortsEdit

Editor de videos para status (9:16, 1080x1920) em Python + FFmpeg.
Gera clipes com slow, split, filtros de cor, texto animado, thumb, avatar,
transicoes de efeito, templates de audio por estilo, trechos com letra
sincronizada, downloads do YouTube e um agente de IA que sugere e monta roteiros.

![Janela principal](docs/screen_main.png)

| Assistente IA | Configuracoes da IA |
|---|---|
| ![Assistente IA](docs/screen_ai.png) | ![Configuracoes da IA](docs/screen_settings.png) |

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
  gui.py         interface grafica (Tkinter, tema neon, janelas IA/Config/diretorios)
  paths.py       pasta de trabalho configuravel (Documentos/ShortsEdit por padrao)
  ai.py          agente de IA (varios provedores, roteiro JSON executavel)
  aleatorio.py   receitas aleatorias e ciclo de efeitos
  lyrics.py      busca letras sincronizadas (LRCLIB) e gera .srt
  trechos.py     cria trechos (json) a partir do .lrc
  ytmeta.py      metadados + thumbnail do YouTube
  ytclip.py      download de video/clipe do YouTube (compacta arquivos grandes)
  meta.py        metadados + thumbs dos videos locais
  controlado.py  exemplo de sequencia fixa de efeitos
docs/            prints da interface e do assistente
ai_config.example.json  modelo de configuracao da IA
run.bat / run_gui.bat   atalhos no Windows
```

## Fluxo na GUI

1. **Arquivos**: lista os videos de `videos/` e os trechos mp4 gerados (selecao multipla;
   `1+2` no menu para mixar). Botoes: `Baixar video clip do YouTube`, mudar/abrir pasta.
2. **Trecho**: Inicio/Fim/Fade e **Criar trecho (mp4 com letra)** (unir selecionados em um mp4
   com frases sincronizadas ou gerar separados).
3. **Efeitos**: Modo (controlado/aleatorio), Slow (`sem`/`no` = sem slow), Split, Filtro de cor,
   Zoom, Moldura, Estilo/animação de texto, Textura, Estilo de audio, Transicao de efeito
   (10/15/20s), Texto, Thumb, Avatar.
4. **YouTube**: baixar letra + trechos, clipe (Inicio/Fim) ou video inteiro.
5. **Assistente IA** e **Config. IA** no topo.

No modo aleatorio sao geradas 2 versoes (`_v1`, `_v2`); a v2 ganha transicao automatica de
efeitos a cada 15s quando 2+ clipes somam mais de 30s.

## Efeitos

- `speed`: slow (0.5 a 2.0) ou sem slow (audio com `atempo`, mantem o tom)
- `split`: video duplicado em cima/baixo (desativado automaticamente em trecho mp4 com letra)
- `color`: vivido, filme, mono, quente, frio
- `zoom`: `in` (fixo 1.15x) ou `pan`
- `frame`: `borda` (moldura branca)
- `texture`: `grao` (ruido temporal) ou `luz` (light leak)
- `text_style`: padrao, sombra, neon, caixa; `text_anim`: fade, slide
- `thumb`: card 16:9 com slide-in (vinculada ao video pelo `meta/thumbs_map.json`)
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
    "gemini":   {"base_url": "https://generativelanguage.googleapis.com/v1beta/openai", "model": "gemini-2.0-flash", "api_key": ""}
  }
}
```

- `mode` e o provedor ativo; pela janela **Config. IA** da para adicionar outros compativeis
  com OpenAI (groq, openrouter, mistral...), testar o servidor e detectar o modelo local
- Qualquer servidor compativel com OpenAI funciona: llama.cpp `llama-server`, Ollama,
  OpenAI, DeepSeek, Gemini (endpoint de compatibilidade)
- Variaveis: `SHORTSEDIT_AI_PROVIDER`, `SHORTSEDIT_AI_MODE`, `SHORTSEDIT_AI_BASE`,
  `SHORTSEDIT_AI_MODEL`, `SHORTSEDIT_API_KEY`
- **Pedir mix**: o agente devolve um roteiro JSON (`clipes` com fonte/inicio/fim/texto/efeitos,
  `base`, `fade`), que o editor renderiza clipe a clipe e mixa com crossfade
  (`editor.render_plan`); no CLI use `/mix <pedido>`

## Build

O codigo nao depende da pasta de dados, entao empacotar com PyInstaller (ex.:
`pyinstaller --windows --name ShortsEdit --collect-all yt_dlp` apontando para um entrypoint que
chame `shortsedit.gui.main`) funciona mantendo FFmpeg como dependencia externa no PATH.

## Repositorio

https://github.com/Hiseg-dev/ShortsEdit

```bash
git add .
git commit -m "ShortsEdit: editor de videos para status"
git push -u origin main
```

`.gitignore` exclui `.venv/`, `ai_config.json` (token), `videos/`, `out/`, `trechos/`, `meta/` e `assets/`.
