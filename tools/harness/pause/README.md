# Pause do Demo Disc em Xenia

Os scripts trabalham com uma partida fria do **Demo Disc completo**. O jogo é o XEX `e63b390111bd44cbecf702938ffb3cedcfd9611fdb0fc5b824114d7695e302a4`. O ELF de referência é `cfc0445f8928a983654c2d76ea51314190e839c3d023d1fd362110970e3849e2`. O [histórico do ensaio anterior](../../../../docs/codex/platform-resume/x360-pause/recover-20261215/RESULTS.md) descreve o controle e as cinco leituras anteriores de 512 MiB pelo MCP. A imagem do jogo, os binários, os diários e as capturas permanecem privados. Os relatórios de diagnóstico e revisão sempre indicam `qualification=false`. Uma revisão de vídeo ou de memória isolada não aprova a prova.

## Como reproduzir

O [lançador](run.sh) depende da instalação privada Linux em `/home/helena/dev/helworks-emu`, do diretório recuperado em `/mnt/media_4tb_1/helworks-runs/x360-pause` e dos HDDs montados. Ele lê o pacote antigo validado por `files.sha256`. Crie um novo diretório persistente sob `/mnt/media_8tb_2/helworks-runs/x360-harness/tools-*` para cada revisão, com os nove arquivos abaixo. Confira os hashes de origem e destino. Preserve o manifesto junto com a identificação de cada execução.

```bash
chmod 700 ffmpeg
sha256sum run.sh admit.py ffmpeg build_observer.py draw.inc physical.inc phases.py continuous.py surface.py > manifest.sha256
bash run.sh admit
bash run.sh build
bash run.sh verify "$BUILD" "$RESULT_SHA256"
X360_RESERVE_CPU6=1 bash run.sh measure "$BUILD" "$RESULT_SHA256"
```

`BUILD` é o nome do diretório de saída da compilação e `RESULT_SHA256` é o hash externo de `jit-private/result.json`. A verificação usa a navegação determinística nos quadros 2, 60 e 600. No último, as 36 leituras de estado do controle precisam coincidir e a RAM inteira deve reproduzir `0b91d445624e3c9a9b1bc73eb9860cf3ab6d4e425875fe3adb84ff8465df6d29` duas vezes. A medição separada usa outra partida, com instantes livres de parada.

O contêiner não tem rede, áudio, entrada física ou ligação ao desktop. A tela Xvfb privada mede 1280×745, incluindo 25 linhas de menu do Xenia. O gravador inicia antes do lançamento, confere o proprietário do socket e vincula a janela ao PID verificado. O master usa libx264rgb sem perdas e conserva os tempos de captura. A gravação vai para memória no contêiner. Ao final o coletor transfere os arquivos ao HDD e confere o SHA-256. Cada execução tem diretório exclusivo. O limite é de 6 GiB e o Xenia roda com nice 19. O lançador usa os slots 1 e rec-1. Por padrão o gravador ocupa CPU 2 e o jogo CPU 3. A opção de CPU 6 exige o slot 3 adicional, mantém o jogo nas CPUs 2 e 3 e isola Xvfb e FFmpeg na CPU 6.

## Consultas ao agendador e FrameStep

A opção `X360_POLL_BUDGET=1` seleciona uma compilação privada do agendador. O JIT continua consultando o agendador a cada instrução PowerPC. O dono do turno pode descontar uma instrução por operação atômica enquanto houver saldo antes do próximo prazo ou fim do turno. Toda aquisição do mutex recolhe o saldo, soma ao relógio apenas as instruções executadas e atualiza o turno. Isso inclui as leituras de estado e o retorno das esperas. A seção crítica do host, as publicações de I/O e a troca de turno mantêm o caminho original. A alteração fica no diretório da compilação. O executável compartilhado e os fontes originais permanecem intactos.

A opção `X360_POLL_BUDGET=2` inclui o mesmo mecanismo e consulta o saldo no código x86-64 que o JIT gera para cada instrução. Uma função de inteiros com a convenção `preserve_all` do Clang recebe o agendador por argumento. A rotina gerada preserva flags, RAX, RDI e R11. Somente quando a consulta falha é preciso salvar também os vetores e chamar a rotina de escalonamento completa.

Para reproduzir, inclua também `budget.py`, `budget.inc`, `probe_budget.inc` e `test_scheduler.inc` na pasta privada. O comando `test` compara os estados e a ordem dos eventos entre as duas implementações, com prazos, contador de turno, outra thread e seção crítica. O plano identifica pelo SHA-256 as dependências do Ninja e as 42 unidades que incluem o cabeçalho. O lançador verifica o cabeçalho gerado e o caminho em cada arquivo de dependências antes de iniciar o jogo.

```bash
sha256sum run.sh admit.py ffmpeg build_observer.py draw.inc physical.inc phases.py continuous.py surface.py budget.py budget.inc test_scheduler.inc probe_budget.inc > manifest.sha256
export X360_POLL_BUDGET=2 X360_RESERVE_CPU6=1
bash run.sh test
bash run.sh build
bash run.sh frames "$BUILD" "$RESULT_SHA256"
bash run.sh measure "$BUILD" "$RESULT_SHA256"
```

O modo `frames` usa uma única partida fria. Em cada uma das três fases mede um passo de um quadro e outro de três. As nove paradas são F2, F3, F6, F56, F57, F60, F596, F597 e F600. Cada parada exige duas leituras completas de RAM e CPU separadas por pelo menos um segundo. Em F2, F60 e F600 os hashes de RAM e dos 56 campos de estado devem reproduzir a referência `verify-f466bbf3`. O revisor de vídeo verifica ao menos 60 capturas estáveis por parada, sem contar os 250 ms de cada borda. As quatro entradas do controle começam em F60. O caminho de Pause continua em outra partida, com instantes livres de parada.

## O que é observado

- [build_observer.py](build_observer.py) produz duas unidades novas de Xenia pelo plano legado. A versão privada acrescenta o par de instruções PowerPC de `hel_core_draw+8` e o resultado em r31 ao observador de `CubeTestSceneComponent::Update`. A testemunha é uma instrução observada entre dois pontos de execução. Ela não informa o PC instantâneo da parada.
- [physical.inc](physical.inc) usa a rotina de exportação de RAM do próprio adaptador em cada pedido explícito. O diagnóstico requer o número da amostra, o quadro, a quantidade de bytes e o digest do backend na resposta do mesmo `get_state`. Compara ainda três lotes pelo MCP, no começo, meio e fim, vinculados à mesma época. O arquivo completo permite recalcular os 8.192 hashes SHA-256 de 64 KiB e o hash agregado. Essa cobertura corresponde à janela física `main`. A leitura de VM cobre os 1.997.620 bytes de código, contador e identificadores do jogo usados na prova.
- [phases.py](phases.py) exige oito amostras por fase, no início do jogo após o primeiro swap, no menu e no Cube Test. São uma antes de retomar, cinco em pausa, mais uma após Pause redundante e outra depois de duas retomadas. Durante a execução, um Step deve ser recusado com `not_frozen`, deixando o jogo em movimento. O MCP original aceitou o comando no primeiro ensaio. A versão com a [correção independente](../../../../docs/codex/platform-resume/ps1-step-rejection/r3/VALIDATION.md) é selecionada apenas em `measure` e verificada pelo SHA-256 antes e depois de iniciar.
- [audit.py](audit.py) verifica os pacotes, pixels, contadores, horários, PID e o diário da captura. A regra B1 exige atraso estritamente inferior a 8.333 µs sobre o mínimo para a primeira captura e para todas as capturas após o vínculo ao PID. A janela visual exclui 250 ms de cada borda. O teste exige pelo menos 240 capturas e uma imagem única na pausa, 90 capturas e dez mudanças na retomada, sem repetição da imagem congelada. [clips.py](clips.py) extrai dois clipes de ensaio sem converter a taxa, conserva um quadro por pacote, confere o alinhamento por diferenças de luminância e recorta apenas a barra do Xenia.

```bash
python3 -B check_ram.py "$TRIAL" "$DIAGNOSTIC_SHA256"
python3 -B audit.py "$TRIAL" "$DIAGNOSTIC_SHA256" "$CAPTURE_SHA256"
python3 -B test_audit.py -v
```

Para revisão de vídeo use FFmpeg e ffprobe disponíveis no PATH da máquina de revisão. A pasta de trabalho do ensaio fica fora do PATH. O arquivo local `ffmpeg` é um lançador específico do contêiner.

## Execuções de 16/12/2026

- `admit-6ba98ff6-9cf3-463a-86d3-3f2908da1355` chegou ao quadro 639 e passou no revisor legado. O master teve 18.749 pacotes e 560 imagens distintas. Quatro atrasos excederam o limite após a inicialização.
- `build-ceca3568-e29b-47e3-a73b-b53be0ec54bf` produziu o executável `51a482dbc841753012386c9bc769e5bd8659ce8e3e3255c7c902026fa9d7d6f5` com hash do resultado `89e0b016418776dddac5bf539a862dde85e8c671159c884e6a6cbda5af487f49`. A compilação não inclui o patch de mídia.
- `verify-f466bbf3-ea1d-4510-a815-5f515bc44e4f` passou nos quatro pontos, incluindo a repetição do controle F600. O revisor de RAM validou os 32.768 blocos.
- `measure-59c18ad4-37a9-41ff-a8d3-6c4233cbf5e6` falhou na primeira recusa esperada de Step. O MCP antigo avançou de 18 para 19 e congelou o jogo.
- `measure-3433cd26-faa0-4b5f-b0e6-8d5fcfeef481` completou 24 amostras e nove avanços autônomos. A revisão validou todos os 196.608 blocos e os 72 lotes MCP. Seis dos 27.856 tempos ultrapassaram B1. A imagem congelada apareceu também nas janelas de movimento da inicialização e do menu. Não houve aprovação ou publicação.
- `measure-74a80322-0045-4595-aa04-af438cc4d386` completou as 24 amostras com Xvfb e FFmpeg isolados na CPU 6. As fases foram F2 → 18 → 59, F60 → 87 → 125 e F665 → 682 → 718. Os 24.789 pacotes ocuparam os 24.789 intervalos previstos. O maior atraso nas 24.601 capturas avaliadas foi 4,953 ms. A primeira mudança de imagem depois de Resume na inicialização e no menu demorou mais de 250 ms. A execução permanece sem qualificação. O trecho de revisão em `builds/helengine-x360/x360/harness/measure-74a80322-0045-4595-aa04-af438cc4d386` contém 512 quadros, com as 26 mudanças alinhadas em HEVC hvc1 e H.264. O vídeo integral e os dados brutos permanecem no HDD Linux.

| Identificador da execução com gravador isolado | SHA-256 |
| --- | --- |
| Scripts verificados no servidor, `tools-20261216h/manifest.sha256` | `323a122df8f115c21ee511a1894c1a26b0f76e22a4afe1b9e279d9d31b838f11` |
| `diagnostic.json` | `1a1fcdf6751861452dbab2f0aeb2cceecc3039a49b5a43c0e91e75bbc5d1993c` |
| `capture.json` | `10d720758f90ca37652b1787551cbc57dbda0ac53d74420816251b28e33c6ede` |
| `master.mkv` | `50dcfe3cfc0388abbc490eb4fcf6d6c1955a9cdc6982530cb617d5a6f3e9f3e3` |
| `clip.mp4` | `168556fe772234e2104743fb50f664b96dc5324ec7be88783149134114731cbb` |
| `clip-h264.mp4` | `9b4d5b2be00a294f077f9895179bddf7ac8aa8cc3906cd7ee8b98a3206a1373f` |

## Revisão do agendador em 16/12/2026

Fixar `LP_NUM_THREADS=2` em `measure-10b57f61-78ff-4c01-9e82-483a8ccbcd74` manteve a primeira troca de imagem da inicialização e do menu acima de 250 ms. Houve um atraso de 8,747 ms em B1. Os testes seguintes mantiveram a configuração padrão do renderizador.

O teste `test-f11729f4-2a98-4be5-aa28-4539b42eee0c` reproduziu a mesma sequência de estados e eventos do agendador original. Na partida `frames-64902707-c159-4ad1-bb25-4e16b211e2f4`, as 912 chamadas passaram pelo revisor. As 18 amostras de 512 MiB cobriram 147.456 blocos e 54 leituras independentes do MCP. O jogo repetiu os três controles de RAM e CPU. Em 15.427 capturas houve 524 imagens distintas e atraso máximo de 5,155 ms entre as 15.237 avaliadas. Cada uma das nove paradas teve uma imagem única em janelas de 207 a 481 capturas. A revisão RGB usa SHA-256 de quadros completos com reaproveitamento apenas após comparar todos os bytes. Os 360 hashes de um trecho de controle coincidiram com os do FFmpeg.

| Arquivo ou resultado | SHA-256 |
| --- | --- |
| Manifesto da compilação em `tools-20261216-scheduler-1` | `dc94155045e978ac3012b1010285eeca24231cc5b20d25d69d3f4491e32df375` |
| `build-ad4062a2-ff21-4550-bd75-31339968f2ef/jit-private/result.json` | `bb8b3cc7151ace0882e83a27573eb2ab46c486bc282ea071dd45bea70eebac36` |
| Executável privado | `14f4f424ace3304c046bb2b1bcea1f0a2cf6d2f0cd5458ac4c3240ea078c9a1a` |
| Manifesto de execução em `tools-20261216-scheduler-2` | `83d680f216748d65284f755d745f6a7375734175bb1d8352712e4e7723523a25` |
| Manifesto da revisão em `audit-20261216-scheduler-1` | `c6aafbe81cb8e0504f0fa4604f03fa5944622f89eb5ba9e9d0a4e1f97b36ed21` |
| FrameStep `diagnostic.json` | `f562a656825bb372b67c9f83cdc2bff969341a38e3204309a6eaea9ca36941ed` |
| FrameStep `capture.json` | `7743fc3f47edb0d2bdc333ab3e9e907fd32851b9c18bcae932a3ced572444549` |
| FrameStep `master.mkv` | `522dd405795d2b7caa9a4a95af8b3c575f4af0075797b974d3e4fc1fb7ae9433` |
| FrameStep `memory-review.json` | `af5e33b001865c7697d8e18f0d7f61e961b68d2fd18b37ed8a4377868d11a0f0` |
| FrameStep `video-review.json` | `f15f2fae9c620d4dbc6f661e64b5ee58a1b55f119bf8d4e85d92f2b1005c7f54` |

Com a primeira variante, `measure-0eff3102-8c6f-41ba-87f9-47f3163da33f` passou na revisão das 24 amostras de RAM, 196.608 blocos e 72 leituras independentes. B1 registrou 18.937 pacotes com atraso máximo de 4,676 ms. As primeiras mudanças visuais após a retomada vieram em 286,835 ms, 255,413 ms e 133,915 ms. A janela da inicialização falhou por duas capturas idênticas à imagem congelada. No menu, a primeira captura após o corte de 250 ms já era diferente. O Cube Test também passou. Os arquivos `diagnostic.json` e `capture.json` têm SHA-256 `883018479d691a6e461d2ddddae591b2c6059ecf0872082f311e30e51cb9d3e2` e `18730db6d71e02a5209cdfc06c979f6da63a3a35fbf00b203986c0f31d3406c8`.

## Segunda variante do JIT

Em `frames-47b5bb66-a6a0-48fe-957c-baed7c03d604` o trecho F6 a F56 levou 7,589 s, ante 12,312 s na primeira variante. A partida voltou a repetir os controles. A revisão de RAM conferiu 147.456 blocos e 54 lotes. A de vídeo conferiu 11.464 intervalos com 524 imagens distintas, 11.277 capturas avaliadas e atraso máximo de 5,970 ms. As nove paradas tiveram uma única imagem em 204 a 786 capturas cada.

| Arquivo ou resultado | SHA-256 |
| --- | --- |
| Manifesto de compilação e FrameStep em `tools-20261216-thunk-1` | `1ee421cb98be3f720e97999b49fc0daeb5b0fc410b0cc7963cc5d52001a85b5f` |
| `build-4d29fb2c-ab8e-4646-a131-e9092f9b36f4/jit-private/result.json` | `0c090723c78274b87c4d8ca5f307b9cc8a0baa6640adfd08e3f5fed097fc34d0` |
| Executável privado | `45cd5a9515924c7481ccb2fdd4cda754fffbcd689804abca165af77931d428b5` |
| Manifesto da revisão em `audit-20261216-thunk-1` | `df3363ca80fec5617591cb9d797825ba08d92c1a7735a1f3022a016e5191e369` |
| FrameStep `diagnostic.json` | `d9ace23c7d9d4cc6f1e47f55ce810166385b508017c19d6ef55e0eed8664f0f2` |
| FrameStep `capture.json` | `6094c36e9585fbb3fb0f064e71eaebee04239fc3657a14d6566dc17c355d01b7` |
| FrameStep `master.mkv` | `ab2848b40e32b5804eedc7c7371e1dc254270c69d1e16f288c30a647498dd4eb` |
| FrameStep `memory-review.json` | `cc204d75d9bbf646e1835919ea4ea6bc149845a2615739af1f2c31e01b5c0c97` |
| FrameStep `video-review.json` | `41f6a12f304429b56af0736fec183cbd190d71629baa8b5b9521614a707cda22` |

A primeira partida de Pause, `measure-128491ae-1a67-46bd-9264-67a244952937`, excedeu os 10 s de admissão do PID. Na segunda, `measure-f1e06131-cbfe-4fa2-a31d-10a4cf2610c3`, as primeiras mudanças ocorreram em 170,062 ms, 168,542 ms e 82,231 ms. Houve seis atrasos B1. A janela do Cube Test teve apenas 84 capturas, pois o jogo atingiu os 15 quadros de progresso em menos de dois segundos de movimento. A partir desse ensaio o roteiro mantém a execução por no mínimo 2,5 s antes da segunda retomada, além de exigir os 15 quadros. A auditoria mantém os cortes de 250 ms, o mínimo de 90 capturas e os limites de B1.

Em `measure-8fb32990-40c5-43b0-a05b-23016c1a014f`, as três janelas visuais passaram com 185, 178 e 126 capturas em movimento e latências de 213,186 ms, 191,505 ms e 101,271 ms. As 24 amostras passaram na revisão de RAM. A partida falhou em B1. Os 30 atrasos ocorreram durante a exportação de RAM da oitava amostra e o maior foi de 208,326 ms.

Para testar a persistência no volume da partida, inclua `test_flush.py` no manifesto e use `X360_FLUSH_RAM=1` tanto no comando `test` quanto no `measure`. Depois de ler e validar cada arquivo de RAM, o processo chama `fdatasync` e solicita ao Linux a liberação de suas páginas de cache com `POSIX_FADV_DONTNEED`. A auditoria independente continua relendo os 512 MiB de cada amostra no HDD.

## Pause com persistência de RAM

O ensaio `test-e075c1c0-fc38-4c76-bbb8-b0c93cb03ff6` reproduziu a sequência de eventos do agendador e o hash de 1 MiB após a sincronização e releitura do arquivo no volume da partida. Em seguida, `measure-328fe4ee-8f59-420f-bf34-1b75c2398fd8` usou a segunda variante do JIT, gravador na CPU 6 e `X360_FLUSH_RAM=1`. O diagnóstico registrou a política `fdatasync+POSIX_FADV_DONTNEED`.

A revisão conferiu 1.325 chamadas e 17.617 pacotes em 17.617 intervalos, com 659 imagens distintas. As 17.432 capturas avaliadas passaram em B1 com atraso máximo de 5,174 ms. Cada pausa manteve uma única imagem. Nenhuma das três janelas de movimento repetiu a imagem da pausa. A primeira mudança é medida a partir da conclusão de Resume, antes de aplicar os cortes de borda.

| Fase | Quadros antes, durante e depois da pausa | Capturas em pausa | Capturas em movimento | Mudanças em movimento | Primeira mudança |
| --- | --- | ---: | ---: | ---: | ---: |
| Inicialização | 2 → 19 → 63 | 2.126 | 162 | 17 | 157,624 ms |
| Menu | 63 → 81 → 129 | 2.099 | 141 | 16 | 151,084 ms |
| Cube Test | 669 → 689 → 753 | 2.082 | 125 | 25 | 90,706 ms |

A releitura das 24 amostras de RAM conferiu 12 GiB, 196.608 blocos e 72 lotes independentes do MCP. Esta partida passou nas revisões de RAM, cadência e janelas visuais. Os resultados permanecem privados com `qualification=false`.

| Arquivo ou resultado | SHA-256 |
| --- | --- |
| `tools-20261216-flush-1/manifest.sha256` | `bec7f0b892e1adbf64c234e7d18fb5d70843b7df63b2b7eb72d3b8717bcd1b82` |
| Eventos do teste do agendador | `e060e062bdabc9fe63bda1c36135f48aeff8337bb7b780e01182257c89f9e50f` |
| Releitura de 1 MiB | `fbbab289f7f94b25736c58be46a994c441fd02552cc6022352e3d86d2fab7c83` |
| `diagnostic.json` | `a7ec76ab1cc638a4502358b429250e5be5f0f8096655b4728d40d541111c188b` |
| `capture.json` | `71263ad09e1b26d3e9085d06248e809c7a6977fdda265206c7784177a16a49e5` |
| `master.mkv` | `6f898bf80e9e1806cc4fd746611eff3a6b8ee5f23df0a015a105304ce127670c` |
| `memory-review.json` | `30dfd7e0ae18dd3b1b5cc753b38b8f40e598feb28dcb53b46ded187bdc0d3fa3` |
| `video-review.json` | `898cfd8f7613a26f13f1e4eac823a705d3eab747b1225fee8a76a3e794087ba0` |

## Qualificação de Pause

O [contrato de execução única](../../../../docs/cpu-tracing-frames-20261207/SPRINT.md) exige a linha do tempo de toda a partida. Os quatro `tap` do diagnóstico anterior informam as durações em quadros, sem o instante exato de cada soltura. A qualificação usa uma partida nova. O Xenia anuncia `set_input` na porta zero. Uma lista vazia solta o botão. O roteiro registra as oito transições e confere o estado do controle antes e depois de cada avanço.

A [política](policy-v1.json) fixa 52 verificações. São as 48 verificações de Pause usadas no PS3, mais a recusa de Step em execução em cada fase e os comandos de navegação explícitos. Valem os limites originais de vídeo do Xbox 360, com corte de 250 ms em cada borda. As fases são início do jogo após o primeiro swap, menu e Cube Test. A observação de PC cobre uma instrução PowerPC executada pela thread principal antes da última troca de imagem. São conferidos o opcode, a instrução seguinte, o efeito no registrador e a progressão das passagens. A prova não determina o PC exato no instante de pausa.

Antes de gravar, acrescente `policy-v1.json`, `test_flush.py` e `clips.py` ao manifesto da segunda variante. O hash da política deve ser o previamente revisado. O lançamento aborta se houver divergência. No servidor privado, use uma pasta de revisão separada com os scripts de Pause, a política e as cópias conferidas de `proof-run.mjs` e `make-proof-timelines.mjs` da wiki. A saída é uma pasta nova ao lado da pasta da partida. As duas passagens conferem as amostras físicas, o vídeo, os comandos e a identidade do jogo diretamente no diário de execução.

```bash
export X360_POLL_BUDGET=2 X360_RESERVE_CPU6=1 X360_FLUSH_RAM=1
export X360_POLICY_SHA256=b586650e3e0e92f323e13dc096d9d63b005e00b334c36e54d906cf8a60590cc7
bash run.sh measure "$BUILD" "$RESULT_SHA256"
python3 -B "$REVIEW/qualify.py" "$TRIAL" "$OUT" "$X360_POLICY_SHA256" "$DIAGNOSTIC_SHA256" "$CAPTURE_SHA256"
python3 -B "$REVIEW/qualify.py" "$TRIAL" "$OUT" "$X360_POLICY_SHA256" "$DIAGNOSTIC_SHA256" "$CAPTURE_SHA256" --review
```

O [revisor](qualify.py) usa os carimbos monotônicos de cada pedido e resposta. As notas de `g_frames` marcam as leituras dos quatro bytes do jogo. O evento de cada critério identifica a chamada que fornece a evidência. A revisão de pixels e a conferência de memória ocorrem depois da gravação. As respostas completas, os blocos de RAM, o master e os documentos de `bundle` permanecem privados. Apenas os cinco arquivos em `player` seguem para revisão de publicação.

### Resultado de 17/12/2026 UTC

A partida `measure-7c290336-b90f-4bb6-954c-81358862cd7a` começou em 16/12 às 23h56 em Brasília. A política foi conferida antes da abertura às 02h55 UTC. Os validadores da wiki retornaram `singleRun=true`, `policyValidated=true`, `fullApproval=true` e nenhum erro nas duas passagens. A segunda reproduziu integralmente a saída da primeira. As 52 verificações passaram na mesma geração `launch-01ma0ywkh536pnx4jsdaqh9qxz`. O diagnóstico de coleta permanece com `qualification=false`. A aprovação é emitida pelo verificador externo sobre o conjunto completo.

Foram 1.352 chamadas e 144 eventos. Em cada uma das 24 amostras o auditor recompôs os 1.997.620 bytes de código a partir da VM e conferiu os quatro bytes de `g_frames`. Releu também 196.608 blocos de RAM física e os 72 lotes de controle. A gravação teve 17.376 pacotes nos 17.376 intervalos previstos, 661 imagens distintas e atraso máximo de 4,005 ms nas 17.201 capturas avaliadas. Cada pausa manteve uma imagem única. Nenhuma delas se repetiu na janela seguinte de movimento.

| Fase | Quadros antes, durante e depois da pausa | Capturas em pausa | Capturas em movimento | Mudanças em movimento | Primeira mudança |
| --- | --- | ---: | ---: | ---: | ---: |
| Início do jogo | 2 → 20 → 62 | 2.122 | 141 | 15 | 200,271 ms |
| Menu | 62 → 78 → 132 | 2.014 | 140 | 16 | 145,958 ms |
| Cube Test | 672 → 693 → 752 | 2.041 | 127 | 25 | 92,170 ms |

O recorte do intervalo de 273,570 a 283,737 s tem 610 quadros e 59 mudanças alinhadas nos dois codecs. Os tempos de apresentação vêm do master, com média de 59,998 capturas por segundo. O jogo emulado roda abaixo da velocidade do console. Os indicadores de FPS no canto são do próprio jogo. A gravação mostra o Cube Test pausado, a retomada, o segundo comando de retomada em movimento e a pausa final. Os cinco arquivos sanitizados estão em `builds/helengine-x360/x360/harness/proof-7c290336-b90f-4bb6-954c-81358862cd7a/player`. A pasta privada `proof-7c290336-b90f-4bb6-954c-81358862cd7a/bundle` e os registros das duas passagens em `review-policy-1` ficam no servidor.

| Arquivo | SHA-256 |
| --- | --- |
| `tools-20261216-policy-1/preflight.sha256` | `c7c61767fbd99a913f77bf631677cd539a4ce3aac960cd1f3edad37e9dcc5703` |
| `tools-20261216-policy-1/manifest.sha256` | `db83830f71c0186f1e5555816796ae7302af5824b1febacf9c3790bfa722647a` |
| `review-policy-1/manifest.sha256` | `4d3e93c0dbc6bbb58ee221c7ea2877a16cbc7021c07d57f7fc10b627239b4990` |
| `diagnostic.json` | `8d2cf86585f479c18fa4d05c4e9bbb01d7804e3fbd76ad25252de29e5572287e` |
| `capture.json` | `b817cd483115fa44b84a173f00ee6c829102bc78bbe96371558f74e4d8812ec1` |
| `master.mkv` | `fa831ec92576b4b2985c113fe83288d3a35a58e88454043a677f1d37607a6083` |
| `bundle/run-timeline.json` | `d369bc8242b4ca55f45b000b9176cb84f94e9a3ee4be9177c6d15f0016390e4d` |
| `bundle/receipt-full.json` | `54aedd0c1bb03e40577f9ef1e93f39837b7a1148775dbe4f963364208e4cc2c5` |
| `player/receipt.json` | `c78d3a99781dd52fefb4cc0d44898610c1487c0f659555215bd2f6737c711f1c` |
| `player/manifest.json` | `6f6ef37c01178b12921da6675e08079c57993cc906024424f256700d6fc06bec` |
| `player/timeline.json` | `31cb5eeb102752859b2bcc29335b0edc7a1aa86a197605f48463fd111fa52822` |
| `player/clip.mp4` | `0e15bbc157f8ba80d9c0f088088474d62a581e2546296156c4108ab304afcabb` |
| `player/clip-h264.mp4` | `f5d3d5a19ba8959b5599372f6fbbefd7238f71e6e97195bf449e2e147b4c295c` |

## Execução privada da cena Code

O [ensaio Code](CODE.md) usa o mesmo agendador com pontos de observação próprios. Os XEX com rota pelo menu são os da [iteração C#](../iteration/README.md). A execução não altera o Demo Disc de referência nem qualifica a prova de Pause.
