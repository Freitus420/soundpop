# Changelog

## 1.2.0 - 2026-12-17

Volume principal no centro da roda e atualização automática sem confirmação.

### Novidades

- **Volume principal na roda do meio**: o centro do layout Roda virou um dial
  caprichado para o volume geral da saída padrão do Windows, com anel de
  progresso, brilho ao passar o mouse, ícone de alto-falante com ondas, sombra,
  percentual e estado "Mudo". Rolar o mouse ajusta em passos de 5%, arrastar
  para cima/baixo ajusta continuamente, clique sem arrastar muta/desmuta e
  clique direito também alterna o mudo. Passar o mouse em um app continua
  mostrando as informações dele no centro.
- **Volume principal nas configurações**: a aba Áudio ganhou o cartão "Volume
  principal" com percentual, botão "Silenciar som"/"Ativar som" e slider de
  0 a 100%, disponível em todos os layouts (útil principalmente em Grade e
  Lista).
- **Atualização automática sem confirmação**: ao detectar uma release mais nova,
  o SoundPop baixa o instalador, executa a instalação silenciosa e reabre
  sozinho no mesmo modo em que estava (janela visível ou minimizado na
  bandeja). Vem ligada por padrão e pode ser desligada em Configurações →
  Sistema → "Atualizar automaticamente"; desligada, volta a apenas avisar na
  bandeja e baixar pelo botão.
- **Instalador com reabertura automática**: o Inno Setup aceita
  `/AUTOUPDATE=show|tray` e reabre o SoundPop em seguida à atualização
  silenciosa (`/VERYSILENT /SUPPRESSMSGBOXES /NORESTART`).
- **Traduções PT/EN** para os novos textos de volume principal e atualização
  automática.

### Correções e melhorias

- A atualização automática só baixa e executa o instalador quando o SoundPop
  roda pelo executável empacotado; pelo código-fonte, apenas verifica e avisa.
- Falhas no download ou ao iniciar o instalador são avisadas na bandeja e
  liberam uma nova tentativa.
- O volume principal é re-sincronizado ao abrir o app, ao trocar a saída de
  áudio e durante a atualização em tempo real.
- Ajustes no centro da roda para o dial não sobrepor os cartões em nenhum
  tamanho, tema ou quantidade de apps.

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
- **Animacao de abertura tipo bolha**: os cartoes surgem em sequencia com um
  efeito de bolha estourando ao abrir a janela pelo atalho; pode ser desativada
  com "Reduzir animacoes".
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
- Publicacao automatica via GitHub Actions com `SoundPop.exe` portatil e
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
