# 🦆 Comandos do Pato

**Jogo educativo 2D de lógica de programação desenvolvido em Python com Pygame Community Edition (`pygame-ce`).**

O **Comandos do Pato** exercita **sequenciamento lógico, decomposição de problemas, orientação espacial, repetição e depuração** por meio da própria jogabilidade: em vez de controlar o personagem em tempo real, o jogador monta uma fila de instruções e executa o algoritmo para levar o **pato** até a **capivara**.

---

## 🎯 Objetivos de aprendizagem

- **Sequenciamento:** compreender que a ordem das instruções altera o resultado final.
- **Decomposição:** quebrar um trajeto complexo em passos menores e verificáveis.
- **Orientação espacial:** planejar giros e deslocamentos a partir da direção atual do pato.
- **Repetição:** utilizar `REPETIR 2x` para reaproveitar a última ação executável.
- **Depuração:** identificar o comando responsável pela falha (destacado em vermelho com `[X]`), ajustar a fila e testar novamente.
- **Planejamento de estados:** antecipar alterações no cenário causadas por vitórias-régias, gelo, troncos móveis e coleta de capim.

---

## 🎮 Como jogar

1. Abra o **menu principal** e escolha um grupo de fases.
2. Selecione uma fase desbloqueada e analise o tabuleiro **6 × 6**.
3. Monte a sequência clicando nos botões de comando no painel lateral.
4. Clique em **EXECUTAR** para observar o pato seguir a fila passo a passo.
5. Chegue até a **capivara** cumprindo todos os requisitos da fase para vencer e liberar a próxima etapa.
6. Em caso de erro, a tela de **Game Over** explica o motivo e devolve o pato ao início **preservando a fila** para correção.

### Comandos disponíveis

| Comando | Símbolo | Ação |
|---|---|---|
| `ANDAR` | `^` | Avança uma casa na direção atual do pato. |
| `ESQUERDA` | `<` | Gira 90° para a esquerda, sem sair da casa. |
| `DIREITA` | `>` | Gira 90° para a direita, sem sair da casa. |
| `REPETIR 2x` | `2x` | Repete a última ação executável uma vez (totalizando duas execuções). Liberado a partir da **Fase 2** e exige ao menos um comando anterior na fila. |

- A fila aceita até **20 entradas** e expande as repetições no momento da execução.
- **Remover item:** clique diretamente sobre qualquer comando na fila.
- **VEL: 1x / 2x:** botão exibido ao lado de **PAINEL DE COMANDOS** que dobra a velocidade dos movimentos e animações do pato (pode ser alternado antes ou durante a execução). Só aparece após concluir **6 fases**.
- **LIMPAR:** remove apenas o último comando adicionado à fila.
- **REINICIAR:** limpa toda a fila e zera o cronômetro e o contador de tentativas da fase atual.
- **Exemplo (Fase 1):** `ANDAR → ANDAR → ANDAR`.

---

## 🗺️ Fases e progressão

O jogo conta com **30 fases** (24 principais + 6 secretas), distribuídas em **5 grupos** de 6 fases cada:

| Grupo | Fases | Mecânica principal |
|---|---|---|
| **Clássicas** | 1–6 | Caminho reto, curva em L, desvio de árvores, zigue-zague, labirinto e desafio final. |
| **Vitória-régia** | 7–12 | Folhas frágeis sobre a água e coleta obrigatória de capim (2 capins na Fase 12). |
| **Gelo** | 13–18 | Deslizamento contínuo usando árvores como pontos de parada. |
| **Tronco** | 19–24 | Empurrar troncos pelo caminho e jogá-los na água para formar pontes seguras (incluindo pontes duplas e em cadeia). |
| **Secretas** | 25–30 | Desafios híbridos combinando as três mecânicas especiais (Régia + Gelo, Gelo + Madeira, Madeira + Régia e Trio I/II/Mestre). |

- **Curva das fases clássicas:** a quantidade mínima de comandos (validada via busca em largura — BFS) é **3, 9, 11, 14, 18 e 20**, respectivamente.
- **Níveis nos grupos especiais e secreto:** cada grupo de 6 fases progride em `FÁCIL`, `MÉDIA`, `DIFÍCIL`, `AVANÇADA`, `DESAFIO` e `MESTRE`.
- **Desbloqueio:** a primeira fase de cada um dos quatro grupos principais (Fases 1, 7, 13 e 19) começa liberada; as seguintes desbloqueiam em sequência dentro do grupo. O grupo **Secreto (25–30)** só aparece no menu após concluir **todas as 24 fases principais**, com desbloqueio sequencial.
- **Tela de conclusão:** fica acessível após concluir todas as 6 fases clássicas, todas as 24 principais ou todas as 30 fases, apresentando o resumo dos melhores tempos e movimentos (além do progresso secreto, quando liberado).

---

## 🌊 Terrenos, obstáculos e regras

Cada fase é definida como uma matriz `6 × 6`, enquanto elementos dinâmicos (troncos e capins) são rastreados em tempo de execução:

| Código | Elemento | Regra |
|---|---|---|
| `0` | Água | Entrar provoca derrota com animação de respingo. |
| `1` | Caminho seguro / ilha firme | Permite andar e girar livremente. |
| `2` | Árvore | Obstáculo sólido; colidir andando provoca derrota. |
| `3` | Vitória-régia frágil | Permite apenas passar em linha reta; **girar em cima dela derruba o pato na água**. Afunda (`0`) assim que o pato sai da casa. |
| `4` | Gelo | Faz o pato deslizar automaticamente na direção atual até encontrar terreno firme/ponte, frear em uma árvore ou falhar. |
| `5` | Tronco | Objeto empurrável sobre terreno firme. |
| `6` | Ponte de tronco | Criada em tempo de execução quando um tronco é empurrado para a água (`0`); comporta-se como caminho seguro. |
| `7` | Capim | Item obrigatório sobre terreno firme que precisa ser coletado antes de alcançar a capivara. |

### Regras especiais

- **Freada no gelo:** ao deslizar sobre gelo e atingir uma árvore, o pato **para na casa de gelo anterior** (sem derrota) para poder girar e continuar.
- **Tronco no gelo:** colidir contra um tronco enquanto desliza no gelo provoca derrota.
- **Empurrão de troncos:** troncos não podem ser empurrados para fora do tabuleiro, contra árvores, contra outros troncos ou contra a capivara.

---

## 💀 Game Over e depuração

A tentativa termina em **Game Over** quando o pato:

- cai na água ou sai dos limites do tabuleiro;
- bate andando em uma árvore ou desliza contra um tronco;
- tenta empurrar um tronco para uma posição inválida;
- tenta girar sobre uma vitória-régia frágil;
- chega à capivara sem coletar todo o capim da fase;
- finaliza a fila de comandos antes de atingir o objetivo.

Ao falhar, o comando responsável permanece destacado em **vermelho (`[X]`)** mesmo após voltar à edição — e o destaque acompanha automaticamente sua posição na fila até que ele seja removido. Clique em **TENTAR NOVAMENTE** ou pressione `Enter` / `Espaço` para corrigir a sequência sem perdê-la.

---

## 🏆 Progresso, recordes e salvamento

O progresso é salvo automaticamente em **`progresso.json`** (formato versão 2), criado na pasta do projeto ou ao lado de `Comandos_do_Pato.exe` quando executado como binário compilado.

São armazenados localmente:

- conclusão e recordes de cada fase (**melhor tempo**, **menor número de comandos** e **menor número de tentativas**);
- preferências de **acessibilidade** (alto contraste, texto ampliado e leitura em voz alta);
- preferências de **áudio** (volume de músicas e volume de efeitos).

O carregador também suporta **migração automática de saves legados (v1 → v2)** e o menu oferece a opção **ZERAR PROGRESSO SALVO** com confirmação em dois cliques. O arquivo `progresso.json` está no `.gitignore` por conter dados locais de cada jogador.

---

## 🎨 Interface, animações e exibição

Toda a interface, os cenários e os personagens são desenhados com **arte vetorial em Pygame**, incluindo:

- interpolação suave de passos (com salto e leve inclinação), giros pelo menor arco, deslizamento no gelo com linhas de velocidade e empurrão animado de troncos;
- capivara que acompanha o pato com o olhar e comemora na vitória;
- efeitos visuais de respingo na água, quebra da vitória-régia, coleta de capim, freada na árvore e confetes de vitória;
- seta direcional, contorno azul de pré-visualização da próxima casa à frente e indicador textual de direção (`Norte`, `Leste`, `Sul`, `Oeste`).

### Resoluções

Presets disponíveis: **`1060×740`** (padrão inicial), **`1270×880`**, **`1400×960`** e **`Tela Cheia`** (alternável também com `F11`). A escala visual e as fontes se ajustam automaticamente ao tamanho escolhido, com suporte a DPI no Windows. A resolução não é salva entre sessões.

---

## 🔊 Música e efeitos sonoros

A pasta `sounds/` reúne **13 arquivos de áudio** (5 trilhas em loop e 8 efeitos sonoros):

| Contexto | Arquivo | Observação |
|---|---|---|
| Menu principal e tela de conclusão | `harp.mp3` | Música em loop |
| Fases Clássicas (1–6) e Secretas (25–30) | `old_city_theme.flac` | Música em loop |
| Fases de Vitória-régia (7–12) | `cleyton.mp3` | Música em loop |
| Fases de Gelo (13–18) | `snowfall.ogg` | Música em loop |
| Fases de Tronco (19–24) | `puzzle_1a.mp3` | Música em loop |
| Vitória na fase | `levelcomplete.mp3` | Volume-base 85% |
| Queda na água | `watersplash.flac` | Volume-base 95% |
| Afundamento da vitória-régia / tronco na água | `lilypad_sink.flac` | Volume-base 85% |
| Impacto em árvore (colisão ou freada no gelo) | `impact_4.ogg` | Volume-base 90% |
| Passo do pato | `duck_step.wav` | Original sintetizado (volume-base 22%) |
| Giro do pato | `duck_turn.wav` | Original sintetizado (volume-base 16%) |
| Deslizamento no gelo | `ice_slide.wav` | Original sintetizado (volume-base 23%) |
| Empurrão de tronco | `log_push.wav` | Original sintetizado (volume-base 31%, substitui o passo comum) |

- No menu principal há controles independentes de volume para **Música** (padrão 50%) e **Efeitos** (padrão 80%), com ajuste em passos de 10% e clique na barra para silenciar/restaurar.
- Os quatro efeitos `.wav` (`duck_step.wav`, `duck_turn.wav`, `ice_slide.wav` e `log_push.wav`) são originais e gerados de forma determinística (WAV mono, 22.050 Hz, PCM 16 bits) por [`scripts/generate_sfx.py`](scripts/generate_sfx.py), usando apenas a biblioteca padrão do Python. Os arquivos já vêm prontos em `sounds/`.
- **Licenciamento de áudio:** antes de redistribuir o projeto publicamente, confirme a origem e as licenças dos nove arquivos pré-existentes (`.mp3`, `.flac`, `.ogg`) em `sounds/`.

---

## ♿ Acessibilidade

- **Alto contraste (`C`):** paleta escura verificada em teste automatizado para razão **WCAG AAA (≥ 7:1)** em botões, textos e painéis, com bordas reforçadas e fontes em negrito.
- **Texto ampliado:** aumenta as fontes da interface em `1,14×`.
- **Leitura em voz alta (`R` / botão `LER (R)`):** síntese de voz assíncrona via **Windows SAPI** (`System.Speech` via PowerShell), sem bloquear a janela do jogo.
- **Feedback visual redundante:** símbolos nos comandos da fila (`^`, `<`, `>`, `2x`, `[>]`, `[X]`), destaque da próxima casa à frente e mensagens textuais descritivas.

---

## ⌨️ Atalhos de teclado

| Tecla | Ação |
|---|---|
| `F11` | Alterna entre tela cheia e a última resolução em janela. |
| `C` | Ativa ou desativa o modo de alto contraste. |
| `R` | Lê em voz alta o resumo da tela atual (Windows). |
| `Enter` ou `Espaço` | Fecha o Game Over e volta para editar a fila. |
| `Esc` | Retorna ao menu principal (ou encerra o jogo estando no menu). |

---

## 🧩 Estrutura do projeto

```text
Comandos_do_Pato/
├── main.py                  # Ponto de entrada, loop principal e eventos Pygame
├── config.py                # Constantes, direções, paletas (padrão e WCAG AAA) e resoluções
├── levels.py                # Definição e validação das 30 fases e 5 grupos
├── engine.py                # Motor lógico puro (sem dependência de Pygame), regras e animações
├── renderer.py              # Renderização vetorial, telas, escala nativa e HUD
├── storage.py               # Persistência em progresso.json, recordes e migração v1 -> v2
├── audio.py                 # Gerenciador de músicas em loop, efeitos sonoros e volumes
├── accessibility.py         # Alto contraste, texto ampliado e leitura em voz alta (Windows SAPI)
├── requirements.txt         # Dependência do projeto (pygame-ce>=2.5.6,<3)
├── .gitignore               # Ignora .venv/, build/, dist/, *.exe, *.spec e progresso.json
├── sounds/                  # 13 arquivos de áudio (5 músicas + 8 efeitos sonoros)
├── scripts/
│   ├── build_windows.ps1    # Script de empacotamento Windows com PyInstaller
│   └── generate_sfx.py      # Gerador reproduzível dos 4 efeitos WAV originais
├── tests/
│   └── test_game.py         # Suíte unittest com 36 testes automatizados
└── README.md
```

---

## ⚙️ Instalação e execução (Windows)

### Requisitos

- **Python 3.10+** (compatível com `pygame-ce>=2.5.6,<3`)
- **Windows** (recomendado para o recurso de leitura em voz alta via SAPI)

### Passo a passo

Na pasta `Comandos_do_Pato`:

```powershell
# 1. Criar e ativar o ambiente virtual
py -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Instalar dependências
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

# 3. Executar o jogo
python main.py
```

> Caso o PowerShell bloqueie a execução de scripts, utilize `.\.venv\Scripts\python.exe` diretamente para rodar os comandos acima.

---

## 🧪 Testes automatizados

A suíte [`tests/test_game.py`](tests/test_game.py) utiliza `unittest` e contém **36 testes**, cobrindo:

- estrutura dos 5 grupos e das 30 fases, solucionabilidade via **BFS** e simulação real no motor (`GameEngine`);
- tamanhos ótimos das 6 fases clássicas (`3, 9, 11, 14, 18, 20`);
- fila de comandos, `REPETIR 2x`, validação contra comandos inválidos, remoção individual/último item, destaque vermelho persistente e animações;
- todas as mecânicas especiais (vitória-régia, 1 ou 2 capins, gelo com árvores-batente, troncos, pontes duplas e em cadeia);
- persistência, desbloqueio secreto após as 24 fases principais e migração `v1 → v2`;
- contraste WCAG AAA, leitura de tela, transições de música, gatilhos dos 8 efeitos sonoros e integridade dos 4 WAV sintetizados;
- carregamento real do `pygame.mixer` e renderização headless de todas as telas nos temas padrão e acessível *(2 testes que exigem `pygame-ce` instalado; os outros 34 executam sem Pygame)*.

Para rodar todos os testes na raiz do projeto (`Comandos_do_Pato`):

```powershell
python -m unittest discover -s tests -v
```

---

## 📦 Gerar executável Windows (opcional)

É possível gerar um executável único com **PyInstaller** contendo todas as músicas e efeitos da pasta `sounds/`:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build_windows.ps1
```

Ou manualmente, com o ambiente virtual ativo:

```powershell
python -m pip install pyinstaller
python -m PyInstaller --noconfirm --clean --onefile --windowed --name Comandos_do_Pato --add-data "sounds;sounds" main.py
```

O executável é gerado em `dist/Comandos_do_Pato.exe`. Ao executá-lo, o jogo carrega os áudios empacotados e grava o `progresso.json` na mesma pasta do `.exe`.

---

## 📋 Próximos passos planejados

- [ ] Avaliar substituição ou complementação da arte vetorial por sprites externos próprios (PNG/spritesheet).
- [ ] Documentar formalmente a autoria e a licença dos nove arquivos de áudio pré-existentes antes de publicação pública.
- [ ] Ampliar a navegação integral por teclado na montagem da fila de comandos.
- [ ] Avaliar persistência da resolução selecionada e testar monitores menores / diferentes escalas de DPI.
- [ ] Adicionar opção de exportar/importar progresso e explorar um editor de fases.

---

**Comandos do Pato — Desenvolvido em Python + Pygame Community Edition.**
