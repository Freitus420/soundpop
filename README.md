# SoundPop

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/Freitus420/soundpop)](https://github.com/Freitus420/soundpop/releases)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11-0078D6.svg)](#requisitos-executar-pelo-código)

**Projeto open source (MIT)** — mixer de volume por aplicativo para Windows com
visual dinâmico, temas, layouts e efeito de onda de áudio em tempo real.

![SoundPop](docs/screenshots/soundpop.png)

## Download

Baixe a versão mais recente na página de **Releases** do repositório:

- **Instalador:** `SoundPop-Setup-1.0.0.exe`
- **Portátil:** `SoundPop.exe`

O instalador permite criar atalho na área de trabalho e iniciar com o Windows.
O executável portátil não precisa de Python instalado.

## Recursos

- **6 temas**: Wii, Noite, Neon, Clássico, Sakura e Matrix (chuva de código animada).
- **3 layouts**: Roda, Grade e Lista.
- **3 tamanhos**: Pequeno, Médio e Grande.
- **Posição**: centro, 4 cantos ou arrastando livremente a janela.
- **Onda de áudio**: apps que estão tocando som ganham anéis, equalizador
  circular e brilho sincronizados com o pico real do áudio.
- **Efeitos**: hover com crescimento suave, brilho, vidro, fundo animado e
  ondas que se movem.
- **Configurações** dentro do próprio app (botão de sliders no canto superior
  direito), salvas automaticamente em `%APPDATA%\SoundPop\config.json`.

## Screenshots

| SoundPop (Wii) | Noite (grade) |
|----------------|---------------|
| ![SoundPop](docs/screenshots/soundpop.png) | ![Noite](docs/screenshots/dark-grid.png) |

| Neon | Sakura (lista) |
|------|----------------|
| ![Neon](docs/screenshots/neon.png) | ![Sakura](docs/screenshots/sakura-list.png) |

| Matrix | Configurações |
|--------|---------------|
| ![Matrix](docs/screenshots/matrix-list.png) | ![Configurações](docs/screenshots/settings.png) |

## Controles

| Ação | Resultado |
|------|-----------|
| `Ctrl+Alt+M` | abre/fecha o SoundPop |
| Botão de sliders | abre/fecha as configurações |
| Rolar o mouse sobre um app | ajusta o volume em passos de 5% |
| Arrastar para cima/baixo sobre um app | ajusta o volume |
| Arrastar a barra na lista | define o volume pela posição |
| Clique sem arrastar | muta/desmuta o app |
| Arrastar o fundo | move a janela (salva posição livre) |
| Clique no fundo / botão direito / `Esc` | fecha |

## Requisitos (executar pelo código)

- Windows 10 ou 11
- Python 3.10+

## Rodar pelo código

```powershell
cd soundpop
python -m pip install -r requirements.txt
python soundpop.py
```

Abrir direto:

```powershell
python soundpop.py --show
python soundpop.py --settings
```

## Gerar a build

```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

Saídas:

- `dist\SoundPop.exe` — executável portátil
- `dist\installer\SoundPop-Setup-1.0.0.exe` — instalador Inno Setup

O script usa PyInstaller e Inno Setup 6. Também existe o workflow
`.github/workflows/build.yml`, que gera os artefatos no GitHub Actions e
publica uma release ao enviar uma tag `v*`:

```powershell
git tag v1.0.0
git push origin v1.0.0
```

## Preview sem abrir janela

```powershell
python preview.py
```

Gera imagens dos temas, layouts, ondas de áudio e configurações.

## Estrutura do projeto

```text
soundpop/
  soundpop.py              interface, efeitos, layouts e configurações
  themes.py                definição dos 6 temas
  mixer_config.py          persistência em JSON
  mixer_audio.py           sessões de áudio e medição de pico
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

## Licença

[MIT](LICENSE)
