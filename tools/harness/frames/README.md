# Avanço de quadros no Xbox 360

O ensaio usa o XEX completo do Demo Disc, a segunda variante do JIT e o servidor MCP de [Pause](../pause/README.md). A [política externa](policy-frames.json) fixa os 40 critérios de Frames do PS3 adaptados à navegação Xbox 360 e exige também a confirmação de cada pressão e soltura. O SHA-256 de aprovação prévia é `7e60356e86454e8d0a61cd6c5188868599f5af62ba5feb7be0f437c5c19ae916`. O contrato `execution.step` do Xenia admite a unidade `frames`. A exceção `xenia.execution.instruction-step-absent` limita o alcance do ensaio a quadros.

## Sequência

O [coletor](capture_frames.py) inicia quatro processos novos no mesmo vídeo contínuo, na ordem A1, B1, B2 e A2. Cada início usa a parada anterior à primeira instrução do jogo, confere o processo pelo executável em uso e vincula a janela do Xvfb ao PID. As medições começam em F1, já com o jogo em execução. Em A1 e A2, são dez pedidos de um quadro até F11. Em B1 e B2, um pedido de dez. A comparação exige os mesmos 56 campos de estado da CPU, o mesmo código, a mesma cena e os mesmos 512 MiB de RAM física em cada origem e destino.

A2 continua pelo início do jogo (F11), menu (F125) e Cube Test (F600). O [roteiro](frame_route.py) pede avanços de 1, 2, 10 e 60 quadros por fase. São três leituras completas no avanço de um quadro e duas em cada outro avanço, com pelo menos um segundo entre elas. Em cada fase há ainda uma retomada com progresso livre de ao menos 15 quadros, a recusa de um passo durante a execução e uma pausa confirmada com duas leituras.

Na navegação, o coletor confirma o estado do controle no MCP antes e depois de cada bloco com e sem botão pressionado. Usa Baixo, Cima e dois comandos de A. O percurso até a cena confirma o efeito no jogo. O ensaio não mede cada consulta elétrica ao controle.

Na cena, o roteiro inclui um pedido de 600 quadros, rejeições de 0, −1 e 1 bilhão e uma nova leitura completa após cada recusa. Por fim envia doze comandos de um quadro com intervalos de 550 ms e um comando de trinta. A duração da espera regula apenas o ritmo do trecho visível.

## Auditoria

O [revisor](frame_checks.py) aplica o mesmo roteiro aos registros MCP, confere a geração e o quadro de cada leitura e recompõe os 1.997.620 bytes de código e o contador `g_frames` diretamente das respostas do jogo. São 49 varreduras da RAM física em blocos de 64 KiB. Cada varredura tem três lotes independentes de controle. O PC PowerPC identificado pelo JIT corresponde à instrução executada antes da última troca de imagem, com a instrução seguinte e o efeito no registrador. A medição não identifica o PC instantâneo na pausa.

A [regra de captura](../../../../docs/codex/platform-resume/ps2-pause-20261214/producer/capture_rule.py) é a usada no PS3. Cada tolerância de lançamento termina no pedido de estado em F0. O avanço de 600 precisa mostrar ao menos 90 capturas e dez imagens distintas. Os 14 períodos de imagem estável do trecho final exigem no mínimo 16 capturas idênticas cada, após a margem de 200 ms. Cada passo unitário precisa causar exatamente uma mudança. O pedido final de trinta quadros também precisa mudar a imagem.

O [exportador](frame_proof.py) mantém os tempos de apresentação e confere o alinhamento das mudanças de imagem no trecho transcodificado. A segunda passagem repete o percurso offline, a revisão de RAM e pixels e a transcodificação dos dois vídeos. Os validadores da wiki conferem a política, o recibo integral, o master, o diário e a projeção para o trecho. Só os cinco arquivos em `player` são destinados à revisão de publicação.

## Reprodução no servidor privado

Use as pastas e dependências da variante 2 de Pause. Inclua no manifesto de coleta `capture_frames.py`, `frame_route.py`, `policy-frames.json`, `test_frame_route.py`, `test_flush.py` e a regra de captura referenciada acima. Para a revisão, reúna os arquivos Python desta pasta, a política, a regra e os módulos `continuous.py`, `surface.py`, `clips.py`, `qualify.py`, `check_ram.py`, `audit.py` e `project.mjs` de Pause. Confira também as cópias de `proof-run.mjs` e `make-proof-timelines.mjs` da wiki. Crie uma pasta nova para cada revisão de ferramentas e fixe os hashes antes do uso.

```bash
export X360_POLL_BUDGET=2 X360_RESERVE_CPU6=1 X360_FLUSH_RAM=1
export X360_POLICY_SHA256=7e60356e86454e8d0a61cd6c5188868599f5af62ba5feb7be0f437c5c19ae916
bash run.sh framesproof "$BUILD" "$RESULT_SHA256"
python3 -B "$REVIEW/frame_proof.py" "$TRIAL" "$OUT" "$X360_POLICY_SHA256" "$PROOF_SHA256" "$CAPTURE_SHA256"
python3 -B "$REVIEW/frame_proof.py" "$TRIAL" "$OUT" "$X360_POLICY_SHA256" "$PROOF_SHA256" "$CAPTURE_SHA256" --review
```

`TRIAL` e `OUT` são pastas irmãs em armazenamento persistente. A coleta imprime os hashes dos arquivos `proof.json` e `capture.json`. Os testes `test_frame_route.py` e `test_visual.py` usam dados sintéticos.

## Gravação de 17/12/2026

O diretório privado `framesproof-d678ece4-a204-4a75-89a7-73ee7b19c7c3` guarda o master e os quatro diários. Foram 133, 106, 106 e 2.369 chamadas. Os hashes a seguir coincidiram nas quatro partidas. Para os registros, o digest usa o JSON do banco de 56 campos serializado por `json.dumps` com `sort_keys=True`.

| Quadro | RAM física, SHA-256 | Estado de CPU, SHA-256 |
| --- | --- | --- |
| F1 | `48ce064e8e729aafa26a7216e367f6dcd28535a0fa0d955f25412c04b5d07ff4` | `5f07bba6f98b763c2a5b447626cf0e4999d726f84f7c1e77d2c1dd549f7fc8f0` |
| F11 | `4b3325887066115acfd2d7267d7259ecb9a1fcbdfd747f0b7cbde5648dc93847` | `1c0d3ce67074b3df6951d16a2def0bb5f7ba8a0183ba8df42b26d1972d975c17` |

| Fase | Entrada | +1 | +2 | +10 | +60 | +600 | Após execução livre |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Início do jogo | 11 | 12 | 14 | 24 | 84 | — | 100 |
| Menu | 125 | 126 | 128 | 138 | 198 | — | 215 |
| Cube Test | 600 | 601 | 603 | 613 | 673 | 1.273 | 1.293 |

O avanço longo levou o contador da função de atualização do Cube Test de 213 a 813. O vídeo registrou 2.862 capturas e 527 imagens distintas nesse intervalo. Depois das três contagens inválidas o jogo permaneceu em F1273. Os doze passos unitários finais produziram uma alteração de imagem cada. O último avanço produziu trinta e terminou em F1335. Os 14 períodos estáveis tiveram de 27 a 54 capturas avaliadas.

A primeira leitura de pixels produziu avisos de DTS na saída auxiliar de vídeo bruto do FFmpeg. O master continha 36.611 horários distintos em ordem, DTS igual a PTS, com intervalos de 12 a 21 ms. A regra B1 avaliou 35.937 capturas e mediu atraso máximo de 4,409 ms. Para evitar o arredondamento no fluxo de inspeção, a segunda leitura usa explicitamente a base de tempo do master de 1 ms.

O revisor rejeitou oito alterações experimentais em cópias em memória do diário de A2. Os controles adulteraram a contagem de 600, a soltura de botão, o erro do valor negativo, o código, o contador do jogo, um registrador, o início da amostra e o PID. O diário íntegro voltou a passar com 43 amostras em A2.

As duas leituras integrais conferiram 24,5 GiB em 401.408 blocos, com 147 lotes independentes de controle. Na primeira passagem, depois da revisão de pixels e RAM e da geração dos clipes e da linha do tempo, o recibo falhou na serialização. A regra compartilhada usa infinito negativo para o limite aberto antes do primeiro instante do vídeo. O revisor agora representa esse valor no JSON pela string `"-Infinity"` depois de validar todos os termos. A regra de captura permaneceu intacta.

A segunda passagem reproduziu os dois clipes, os eventos e a linha do tempo completa byte a byte. Os validadores da wiki aprovaram 41/41 critérios em uma gravação única e retornaram `singleRun=true`, `policyValidated=true`, `fullApproval=true` e nenhum erro. Os arquivos integrais permanecem no servidor em `proof-frames-d678ece4-a204-4a75-89a7-73ee7b19c7c3-verified/bundle`. A pasta `builds/helengine-x360/x360/harness/proof-frames-d678ece4-a204-4a75-89a7-73ee7b19c7c3-verified/player` contém os cinco arquivos sanitizados, com hashes verificados no destino. O trecho contínuo de 589,326 a 602,743 s preservou 805 quadros e 42 mudanças alinhadas em ambos os codecs, com duração codificada de 13,418 s.

| Arquivo | SHA-256 |
| --- | --- |
| `tools-20261217-frames-1/preflight.sha256` | `55a65c053558023224513db9e26d21eae8e405831f8bad173d87ad225afd9333` |
| `tools-20261217-frames-1/manifest.sha256` | `73d2bc90961d1fed27d461d7b055f87769499ca27b27ad91671a6fd368d48ed9` |
| `review-20261217-frames-2/manifest.sha256` | `8b6d27173dd5c50c43d65899450b7639b7eb3d9a5f5b07a79da3539dce02c82b` |
| `review-20261217-frames-4/manifest.sha256` | `a3895d2443d1ce633eba98b7ca347bc3c7d33c880df16b9a38fa5cc535ea0f3b` |
| `proof.json` | `c92206caa43cec21f78dd8ed92481d226741b407dd85ea87f16bf80ec51e3090` |
| `capture.json` | `4a317b077885f6b9c20eef46d8e78ef6a763fb5da380047ef944986584ec6375` |
| `master.mkv` | `d718073055724031231ad62daa53e27c3b1815cd40f88692139a173f0cca40c5` |
| `bundle/run-timeline.json` | `6e807ceed3a094f44f9a4a9570684b0a07c60268adf4da9e8214cdc8f2ec2ea2` |
| `bundle/receipt-full.json` | `f49e91e24a3989dd0f9a94bfbfdace45fe2d3028a9c576ca1b8502878c380041` |
| `player/receipt.json` | `23ec1851e7b9db4744ef93fab14f88305da35b1b3696ee294fd4d1fb4d153af1` |
| `player/manifest.json` | `3c97b36716c60461c33ef6608df046880c621739f4fe04d0ed6287eec8b81e17` |
| `player/timeline.json` | `1e331a0eb41a5381bc352581db4bb60fd07abf21dc4f6f4081852c0628910ef0` |
| `player/clip.mp4` | `b22c5cd869db39e34d3f6f69eededaee279891bf16d82cd6dfee417928653468` |
| `player/clip-h264.mp4` | `887e1e6b5f96416aae903cd9181dcd4448393dac387245b5fdd0f5a22c32b66f` |
