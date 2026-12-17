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
