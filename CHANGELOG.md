# Changelog

## 1.1.0 - 2026-12-16

Segunda versao publica do SoundPop: controle da saida de audio do Windows,
personalizacao, perfis e atualizacao automatica.

### Novidades

- **Saida de audio do Windows**: lista de dispositivos ativos, troca da saida
  padrao (console, multimidia e comunicacao), botao de saida no canto superior
  esquerdo da janela, menu na bandeja e atalho global dedicado (`Ctrl+Alt+O`).
- **Atalhos globais configuraveis**: atalho para abrir/fechar o SoundPop e
  atalho para alternar a saida de audio, editaveis nas configuracoes.
- **Tema Minimalista**: tema claro monocromatico, totalizando 7 temas.
- **Transparencia da janela**: opacidade ajustavel de 55% a 100%.
- **Animacao de abertura**: os cartoes surgem em sequencia com zoom suave ao
  abrir a janela pelo atalho; pode ser desativada com "Reduzir animacoes".
- **Novas acoes na janela e na lista de apps**: solo por app com clique
  direito, mutar/desmutar tudo, restaurar tudo em 100%, sair do solo e botao
  "100%" por aplicativo.
- **Escolha dos apps na roda**: marque/desmarque apps na aba Apps, fixe
  favoritos no topo (estrela) e oculte os que nao usa.
- **Perfis**: 4 espacos para salvar e aplicar volumes, mutes e saida de audio.
- **Atualizacao integrada**: verificacao automatica ao iniciar, aviso na
  bandeja e download do instalador direto para a pasta Downloads.
- **Idiomas**: portugues (Brasil) e ingles, com deteccao automatica.
- **Bandeja e instancia unica**: o app inicia minimizado na bandeja
  (`--minimized`), evita instancias duplicadas e aceita `--show`, `--settings`
  e `--toggle`.
- **Sempre no topo**, **iniciar com o Windows** e **iniciar minimizado**
  configuraveis.
- **Janela**: botoes de minimizar para a bandeja, configuracoes e fechar.

### Correcoes e melhorias

- Instancia unica: abrir o app novamente apenas traz a janela existente.
- Configuracoes reorganizadas em abas (Visual, Audio, Sistema, Perfis e Apps).
- Atualizacao automatica via GitHub Actions com `SoundPop.exe` portatil e
  instalador Inno Setup.

## 1.0.0 - 2026-12-16

Primeira versao publica do SoundPop.

### Recursos

- Mixer de volume por aplicativo para Windows 10/11 com atalho global `Ctrl+Alt+M`.
- 6 temas: Wii, Noite, Neon, Clássico, Sakura e Matrix.
- 3 layouts: Roda, Grade e Lista.
- 3 tamanhos e posicionamento por centro, cantos ou arrastando a janela.
- Efeito de onda de áudio em tempo real nos aplicativos que estão tocando som.
- Animações de hover, brilho, vidro, fundo animado e chuva de código no tema Matrix.
- Ajuste de volume por scroll, arrasto vertical e barra na lista; mute por clique.
- Configurações integradas com persistência em `%APPDATA%\SoundPop\config.json`.
- Executável portátil e instalador Windows com opção de iniciar com o Windows.
