# SoundPop

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/Freitus420/soundpop)](https://github.com/Freitus420/soundpop/releases)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11-0078D6.svg)](#requisitos-executar-pelo-código)

**Projeto open source (MIT)** — mixer de volume por aplicativo para Windows com
visual dinâmico, temas, layouts, efeito de onda de áudio em tempo real,
controle da saída de áudio e volume principal do sistema.

![SoundPop](docs/screenshots/soundpop.png)

## Download

Baixe a versão mais recente na página de **Releases** do repositório:

- **Instalador:** `SoundPop-Setup-1.2.0.exe`
- **Portátil:** `SoundPop.exe`

O instalador permite criar atalho na área de trabalho e iniciar com o Windows
(minimizado na bandeja). O executável portátil não precisa de Python instalado.

## Recursos

- **7 temas**: Wii, Minimalista, Noite, Neon, Clássico, Sakura e Matrix (chuva
  de código animada).
- **3 layouts**: Roda, Grade e Lista.
- **3 tamanhos**: Pequeno, Médio e Grande.
- **Posição**: centro, 4 cantos ou arrastando livremente a janela.
- **Onda de áudio**: apps que estão tocando som ganham anéis, equalizador
  circular e brilho sincronizados com o pico real do áudio.
- **Volume principal no centro da roda**: o centro do layout Roda é um dial de
  volume geral da saída padrão do Windows, com anel de progresso, brilho,
  ícone de alto-falante, percentual e estado "Mudo". Role o mouse para ajustar
  em passos de 5%, arraste para cima/baixo para ajuste contínuo, clique para
  mutar/desmutar (clique direito também alterna). Passar o mouse em um app
  continua mostrando as informações dele no centro. Nos layouts Grade e Lista,
  ou se preferir, use o cartão **Volume principal** na aba Áudio das
  configurações.
- **Animação de bolha ao abrir**: os cartões surgem em sequência com um efeito
  de bolha estourando e o centro aparece em seguida; os controles entram por
  último. Pode ser desligada em "Reduzir animações".
- **Saída de áudio do Windows**: veja a saída atual no botão do canto superior
  esquerdo e troque entre os dispositivos ativos (console, multimídia e
  comunicação) pelo app, pela bandeja ou pelo atalho global `Ctrl+Alt+O`.
- **Atalhos globais configuráveis**: combinação para abrir/fechar o SoundPop
  (`Ctrl+Alt+M` por padrão) e combinação para alternar a saída de áudio
  (`Ctrl+Alt+O` por padrão).
- **Escolha dos apps**: na aba Apps, marque os apps que aparecem no mixer,
  oculte os que não usa, fixe favoritos no topo com a estrela e coloque um app
  em 100% com um clique.
- **Ações rápidas**: clique direito em um app ativa o **modo solo** (deixa só
  ele audível; clique direito de novo ou "Sair do solo" restaura); botões para
  mutar/desmutar todos os apps e restaurar todos os volumes em 100%.
- **Perfis**: 4 espaços para salvar e reaplicar volumes, mutes e a saída de
  áudio.
- **Aparência**: transparência da janela (55% a 100%), "Sempre no topo",
  "Reduzir animações", iniciar com o Windows e iniciar minimizado.
- **Atualização automática sem confirmação**: verifica novas versões ao
  iniciar e, quando o SoundPop está rodando pelo executável instalado/portátil,
  baixa o instalador sozinho, instala em silêncio e reabre o app no mesmo modo
  (janela visível ou bandeja). Vem ligada por padrão e pode ser desligada em
  Configurações → Sistema → "Atualizar automaticamente"; desligada, o app
  apenas avisa na bandeja e permite baixar pelo botão em Configurações →
  Sistema. Ao rodar pelo código-fonte, só verifica e avisa.
- **Idiomas**: português (Brasil) e inglês, com detecção automática.
- **Minimizar para a bandeja**: botão de minimizar no canto superior direito
  (o ícone da bandeja abre/fecha o app).
- **Configurações** dentro do próprio app, organizadas em abas (Visual, Áudio,
  Sistema, Perfis e Apps) e salvas em `%APPDATA%\SoundPop\config.json`.

## Screenshots

| SoundPop (Wii) | Minimalista |
|----------------|-------------|
| ![SoundPop](docs/screenshots/soundpop.png) | ![Minimalista](docs/screenshots/minimal.png) |

| Noite (grade) | Neon |
|---------------|------|
| ![Noite](docs/screenshots/dark-grid.png) | ![Neon](docs/screenshots/neon.png) |

| Sakura (lista) | Matrix |
|----------------|--------|
| ![Sakura](docs/screenshots/sakura-list.png) | ![Matrix](docs/screenshots/matrix.png) |

| Configurações (Visual) | Configurações (Áudio) |
|------------------------|-----------------------|
| ![Configurações](docs/screenshots/settings.png) | ![Áudio](docs/screenshots/settings-audio.png) |

| Configurações (Sistema) | Minimalista (configurações) |
|-------------------------|-----------------------------|
| ![Sistema](docs/screenshots/settings-system.png) | ![Minimalista](docs/screenshots/minimal-settings.png) |

## Controles

| Ação | Resultado |
|------|-----------|
| `Ctrl+Alt+M` | abre/fecha o SoundPop (configurável) |
| `Ctrl+Alt+O` | alterna a saída de áudio (configurável) |
| Botão com o nome da saída (canto superior esquerdo) | abre a aba Áudio das configurações |
| Botão de sliders | abre/fecha as configurações |
| Botão `—` | minimiza para a bandeja |
| Botão `✕` | fecha a janela (o app continua na bandeja) |
| Rolar o mouse sobre um app | ajusta o volume do app em passos de 5% |
| Arrastar para cima/baixo sobre um app | ajusta o volume do app |
| Arrastar a barra na lista | define o volume pela posição |
| Clique sem arrastar em um app | muta/desmuta o app |
| Clique direito em um app | entra/sai do modo solo |
| Rolar o mouse no centro da roda | ajusta o volume principal em passos de 5% |
| Arrastar para cima/baixo no centro da roda | ajusta o volume principal continuamente |
| Clique no centro da roda | muta/desmuta o volume principal |
| Clique direito no centro da roda | muta/desmuta o volume principal |
| Slider / botão na aba Áudio das configurações | ajusta, silencia ou ativa o volume principal (também nos layouts Grade e Lista) |
| Arrastar o fundo (fora das configurações) | move a janela (salva posição livre) |
| Clique no fundo / botão direito no fundo / `Esc` | fecha a janela |

## Linha de comando

```powershell
python soundpop.py               # inicia mostrando a janela
python soundpop.py --minimized   # inicia apenas na bandeja
python soundpop.py --settings    # abre direto nas configurações
python soundpop.py --toggle      # abre/fecha o SoundPop
python soundpop.py --show        # garante a janela aberta
```

O SoundPop permite apenas uma instância por usuário: ao executar novamente, a
janela existente é trazida para frente (ou ignorada, no caso de
`--minimized`).

## Requisitos (executar pelo código)

- Windows 10 ou 11
- Python 3.10+

## Rodar pelo código

```powershell
cd soundpop
python -m pip install -r requirements.txt
python soundpop.py
```

## Gerar a build

```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

Saídas:

- `dist\SoundPop.exe` — executável portátil
- `dist\installer\SoundPop-Setup-1.2.0.exe` — instalador Inno Setup

O script usa PyInstaller e Inno Setup 6. Também existe o workflow
`.github/workflows/build.yml`, que gera os artefatos no GitHub Actions e
publica uma release ao enviar uma tag `v*`:

```powershell
git tag v1.2.0
git push origin v1.2.0
```

## Preview sem abrir janela

```powershell
python preview.py
```

Gera imagens dos temas, layouts, ondas de áudio e abas das configurações.

## Estrutura do projeto

```text
soundpop/
  soundpop.py              interface, efeitos, layouts, animações e controller
  settings_panel.py        painel de configurações em abas
  themes.py                definição dos 7 temas
  mixer_config.py          persistência e sanitização do config.json
  mixer_audio.py           sessões de áudio, pico, saída e volume principal
  i18n.py                  traduções em português e inglês
  updater.py               verificação de releases e download do instalador
  startup.py               inicialização automática com o Windows
  preview.py               geração de previews
  build.ps1                build do executável e instalador
  installer/SoundPop.iss   script do Inno Setup
  assets/                  ícone do app
  docs/screenshots/        imagens para o README
  tools/make_icon.py       geração do ícone
  .github/workflows/       build automática e release
```

## Observações

- Apps da Microsoft Store (UWP) podem não expor sessão de áudio controlável.
- Se o atalho não funcionar com algum app em foco, execute como administrador.
- A troca de saída usa a API do Windows e altera a saída padrão para console,
  multimídia e comunicação; alguns drivers podem levar alguns segundos para
  aplicar a mudança. O volume principal do centro da roda e da aba Áudio segue
  sempre a saída padrão atual.
- A atualização automática sem confirmação só baixa e executa o instalador
  quando o SoundPop está rodando pelo `.exe` empacotado; executando pelo código
  (`python soundpop.py`), ele apenas verifica e avisa. O instalador é executado
  com `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART` e reabre o SoundPop com
  `/AUTOUPDATE=show` (janela visível) ou `/AUTOUPDATE=tray` (minimizado na
  bandeja).

## Licença

[MIT](LICENSE)
