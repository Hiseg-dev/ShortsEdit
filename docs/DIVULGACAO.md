# Divulgacao e prints do ShortsEdit

Esta pasta guarda os prints usados no README e em posts. Salve as imagens com os nomes
abaixo para manter os links e a divulgacao consistentes.

## Prints atuais (pasta `screens/`)

| Arquivo | Janela / cena | Legenda curta |
|---|---|---|
| `screens/studio.png` | Aba **Studio** com abas, tema e efeitos em duas colunas | "Editor de status 9:16 com abas e efeitos em duas colunas" |
| `screens/assistente_ia.png` | Aba **Assistente IA** | "IA monta roteiros executaveis a partir dos seus videos" |
| `screens/roteiros.png` | Aba **Roteiros** (JSON e `.md`) | "Historico de roteiros executaveis e roteiros .md por funcao narrativa" |
| `screens/renderizacoes.png` | Aba **Renderizacoes** | "Todos os videos renderizados em out/ para abrir na hora" |
| `screens/trechos.png` | Janela **ShortsEdit - trechos** | "Trechos em lote por tempo/cena, com filtro, tags e preview" |
| `screens/contextos.png` | Dialogo **Contextos de rede social** | "Contexto por rede: YouTube, Instagram, Kwai, TikTok, X, Facebook" |
| `screens/config_ia.png` | **Config. IA** | "Configure varios provedores de IA (local, OpenAI, DeepSeek, Gemini)" |
| `screens/sobre.png` | Aba **Sobre** | "Sobre, versao, recursos e links do projeto" |

## Prints antigos (legado em `docs/`)

- `docs/screen_main.png`
- `docs/screen_ai.png`
- `docs/screen_settings.png`

Dica: janela com tema escuro "neon" fica melhor em print sem o fundo da area de trabalho;
use o print da janela (Alt+PrtScr) ou recorte so a janela.

## Texto curto (post / status)

> **ShortsEdit** — editor de videos 9:16 em Python + FFmpeg.
> Corta trechos em lote (letra, tempo ou cena), aplica cor e avatar por ambiente, textos
> animados e monta mixes com roteiros de IA (executaveis ou `.md` por funcao narrativa).
> Tags de ambiente/regiao, contextos por rede social e downloads com cookies. Licenca MIT.

## Texto medio (README / apresentacao)

O ShortsEdit e um editor de videos verticais (1080x1920) para status e Shorts, feito em
Python + Tkinter + FFmpeg. Ele organiza seus videos e trechos em pastas de trabalho, gera
trechos por letra sincronizada, por tempo fixo ou por deteccao de cena (inclusive em lotes),
rotula cada trecho com tags de ambiente, regiao/cultura e funcao narrativa, e ainda conta com
um assistente de IA que monta roteiros executaveis ou roteiros textuais `.md` organizados por
funcao narrativa (abertura, comedia/memes, acao/climax, emocional/encerramento). O filtro de
cor e o avatar de emoji podem seguir o ambiente do roteiro automaticamente, e conflitos de
ambientacao sao avisados sem bloquear a geracao. Ha ainda contextos por rede social
(YouTube, Instagram, Kwai, TikTok, X, Facebook), downloads do YouTube/Instagram com
cookies e conferencia de titulo/letra.

## Checklist antes de publicar

- [ ] Rodar `.venv\Scripts\python.exe -m unittest discover -s tests`
- [ ] Atualizar `__version__` em `shortsedit/__init__.py` se for release
- [ ] Gerar os prints com dados de exemplo (sem caminhos pessoais sensiveis)
- [ ] Revisar `README.md` (prints e recursos novos)
- [ ] Conferir `.gitignore` (nao commitar `videos/`, `out/`, `meta/`, `.venv/`, `ai_config.json`)
- [ ] Nao commitar cookies nem chaves de API (`meta/www.youtube.com_cookies.txt` fica em `meta/`)
