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

Para reproduzir, inclua também `budget.py`, `budget.inc` e `test_scheduler.inc` na pasta privada. O comando `test` compara os estados e a ordem dos eventos entre as duas implementações, com prazos, contador de turno, outra thread e seção crítica. O plano identifica pelo SHA-256 as dependências do Ninja e as 42 unidades que incluem o cabeçalho. O lançador verifica o cabeçalho gerado e o caminho em cada arquivo de dependências antes de iniciar o jogo.

```bash
sha256sum run.sh admit.py ffmpeg build_observer.py draw.inc physical.inc phases.py continuous.py surface.py budget.py budget.inc test_scheduler.inc > manifest.sha256
bash run.sh test
X360_POLL_BUDGET=1 bash run.sh build
export X360_RESERVE_CPU6=1 X360_POLL_BUDGET=1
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
