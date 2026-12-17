# Xbox 360 · Replay e Timeline de desenvolvimento

O roteiro de controle digital reconstrói pontos de uma execução da cena **Code A** da DemoDisc. Cada reprodução inicia um Xenia novo em modo congelado, percorre o menu e reaplica as entradas pela interface MCP. O custo do seek inclui o boot e todo o percurso até o quadro escolhido. A parada gera evidências e encerra o processo. Um ramo pode continuar a partir do mesmo ponto em outro boot.

O ensaio usa um XEX específico e o observador PowerPC privado de Code. Ele não testa as cenas Replay e Timeline da DemoDisc, não salva RAM, GPU ou estado do kernel e não qualifica o emulador. O que fica salvo é o roteiro acompanhado das observações nos pontos de controle.

## Executar

No servidor de desenvolvimento use a pasta de evidências `/mnt/media_8tb_2/helworks-runs/x360-harness`. O script depende das versões privadas de Code, Pause, Xenia e da imagem Docker identificadas em [run.sh](run.sh). Instale os seis arquivos Python e shell em uma pasta nova `tools-replay-*` nesse diretório. A versão já instalada `tools-replay-20261216-c` tem manifesto SHA-256 `5c432c74a1315f4bb88893fd1107aee84fc3ed0ba710cd3ad88dbe6beedcf34a`.

```bash
cd /mnt/media_8tb_2/helworks-runs/x360-harness
t=tools-replay-20261216-c
# Para uma instalação nova, crie o manifesto apenas após conferir os seis arquivos.
# (cd "$t" && sha256sum run.py run.sh timeline.py test_timeline.py test_review.py review.py > manifest.sha256)
(cd "$t" && sha256sum -c manifest.sha256 && python3 -B -m unittest discover)
bash "$t/run.sh"
```

Cada chamada reserva os slots 1 e rec-1, usa as CPUs 2 e 3 e escreve em uma pasta nova `replay-UUID`. A saída mostra o caminho. O contêiner usa um display virtual privado, renderização por software e rede desabilitada. Não monte o desktop, dispositivos de áudio ou sessões externas. O código de saída 75 indica slot indisponível.

O arquivo `plan.json` traz a identidade do binário, a rota inicial, a lista `script` de pares `[duração em quadros, botões]`, as paradas adicionais `checks` e o quadro final `stop`. Após alcançar o quadro 360, o exemplo segura cima por oito quadros, solta por três, segura direita por três e solta por dois. O quadro 364 ainda tem cima pressionado. O ramo substitui apenas os quatro quadros restantes dessa primeira entrada. O arquivo original é preservado.

```bash
base=replay-35f581d8-3b18-42de-80d7-46c591675c14
bash "$t/run.sh" --source "$base/plan.json"
bash "$t/run.sh" --source "$base/plan.json" --fork 364 --buttons left
bash "$t/run.sh" --source "$base/plan.json" --seek 364
```

Escolha um ponto já amostrado na execução de referência para comparar o seek ou o ramo. Para comparar outro ponto interno, inclua esse quadro em `checks` da referência antes de gravá-la. Os controles são digitais na porta 0. Um roteiro personalizado deve permanecer na cena Code para conservar os mesmos observadores. Os testes locais usam apenas a biblioteca padrão e rodam com `py -3.11 -B -m unittest discover -s tools/harness/replay`.

## Conferência independente

O [verificador](review.py) reabre os PNGs e refaz a sequência de chamadas a partir do diário MCP. Confere o lançamento, a ordem e a duração das entradas, as máscaras aplicadas, o congelamento, os passos, o contador do convidado, o código PowerPC em memória e os registradores antes e depois de cada captura. Lê o texto nos pontos instrumentados de atribuição do HUD e confere o cálculo `3 × tick + 1`. A relação observada `tick = quadro − 229` vale para esta rota e este intervalo. A comparação exige igualdade de todo o banco exposto pelo MCP e dos PNGs no trecho comum e uma diferença visual após a bifurcação. As verificações cobrem apenas os pontos amostrados.

Para repetir a comparação das execuções de 16/12/2026 sem abrir o Xenia, use os diretórios abaixo na mesma ordem. Para execuções novas, substitua os nomes pelos caminhos impressos pelo lançador.

```bash
python3 -B "$t/review.py" \
    replay-35f581d8-3b18-42de-80d7-46c591675c14 \
    replay-2e0928b8-2fd4-49e9-996a-c5f5415566f5 \
    replay-2d1ddbed-c831-4edb-a1eb-35b64b5ace46 \
    replay-fb2c46c6-d246-4c7e-a0cd-ed3856073f3c
```

As capturas vieram da instalação `tools-replay-20261216-a`. A versão acima inclui o verificador e rejeita combinações inválidas de argumentos e bifurcações que só reordenam os botões. Os roteiros gerados foram comparados byte a byte com os utilizados nas capturas.

## Resultado de 16/12/2026

| Boot | Chamadas MCP | Tempo do primeiro pedido até o encerramento | Observação |
| --- | ---: | ---: | --- |
| Referência | 67 | 135,06 s | Seis amostras nos quadros 360, 364, 368, 371, 374 e 376 |
| Reprodução | 67 | 136,43 s | Todas as seis amostras coincidiram |
| Ramo | 69 | 132,23 s | Mesmas duas primeiras amostras, quatro PNGs posteriores diferentes |
| Seek | 29 | 127,96 s | Mesmas duas primeiras amostras, parada em 364 com cima pressionado |

Os quatro processos chegaram ao quadro 364 com tick 135, texto `RESULT 406` e o mesmo banco de registradores. Após o desvio para esquerda, no quadro 368 o HUD ainda indicava tick 139 e `RESULT 418`. O SHA-256 da imagem mudou de `2ee5786c…` para `fe8f4782…`. O recibo completo `replay-review-20261216-35f581d8.json` fica no diretório de evidências e tem SHA-256 `50f28110b28bbcf21333471bc8c81835c31476bd19d56cbb100d48811e7741ec`.
