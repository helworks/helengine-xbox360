# Code no Xbox 360

Em 16/12/2026 o teste abriu três sessões frias do Xenia pelo MCP privado. Partiu do menu do Demo Disc em cada sessão, avançou até F60 e pressionou A duas vezes. Cada pressão durou 12 quadros. Os intervalos seguintes duraram 120 e 18 quadros, respectivamente. A navegação chegou à cena `harness-code`. Em F360 e F361 o teste conferiu a função `HarnessSceneComponent::PresentCode` inteira na memória virtual, o contador `g_frames`, os registradores e o PNG interno do último swap.

| Edição | Ganho | F360, Tick 131 | F361, Tick 132 |
| --- | ---: | ---: | ---: |
| A | 3 | 394 | 397 |
| B | 5 | 656 | 661 |
| Retorno a A | 3 | 394 | 397 |

O [observador privado](code.inc) identifica sete instruções pelo endereço no JIT. A leitura ocorre antes da instrução identificada. O observador exige a mesma thread, o mesmo contexto e o mesmo quadro durante toda a sequência. O contador de hits chegou a 132 e 133. O campo `cpu.code.frame` marca o quadro anterior ao swap. A testemunha não indica o PC exato da pausa.

| PC PowerPC | Observação |
| --- | --- |
| `8201e758` | Instrução `li r4,3` ou `li r4,5` |
| `8201e78c` | Ganho em r4 entregue ao conversor de texto |
| `8201e950` | Texto de revisão e ganho passado ao HUD |
| `8201e9d4` | Instrução `slwi` e valor de Tick em r21 |
| `8201e9e8` | Produto em r28 antes de somar a revisão 1 |
| `8201ea38` | Resultado em r4 entregue ao conversor de texto |
| `8201ea58` | Texto de resultado passado ao HUD |

Os PNGs das duas edições A foram idênticos nos dois quadros. B mudou as instruções de ganho, o resultado e as imagens. Na revisão visual, os campos GAIN e RESULT ficaram legíveis. O marcador azul da própria cena cobre parte da indicação REV. O observador confere os dois textos integrais antes da renderização. O [revisor](code_checks.py) verifica os hashes dos PNGs, os registros da VM, as respostas do MCP e os textos, sem atribuir uma aprovação pública ao adaptador.

## Reprodução no servidor

Use uma nova pasta privada `tools-*` sob a raiz indicada no [README](README.md). Copie os arquivos do modo de compilação 2, mais `code_build.py`, `code.inc`, `code_run.py`, `code_checks.py` e `test_code.py`. Inclua todos no manifesto. A pasta privada `code-input-20261216-db67` contém as edições A e B validadas pelo manifesto `SHA256SUMS` com SHA-256 `a27f60730af7b2ea1f2a1fb47184a2d77c6670848e45fa2db5d893f2eca58dd5`.

```bash
export X360_POLL_BUDGET=2
python3 -B test_code.py -v
bash run.sh codebuild build-4d29fb2c-ab8e-4646-a131-e9092f9b36f4 0c090723c78274b87c4d8ca5f307b9cc8a0baa6640adfd08e3f5fed097fc34d0
for variant in A B A; do
    bash run.sh code "$CODEBUILD" "$CODE_RESULT_SHA256" "$variant" || exit 1
done
python3 -B code_checks.py "$FIRST" "$SECOND" "$REPLAY"
```

O primeiro comando de compilação reaproveita as dependências da segunda variante já selada e produz um novo diretório `codebuild-*`. Use o nome impresso em `CODEBUILD` e o hash de `jit-private/result.json` em `CODE_RESULT_SHA256`. Os três caminhos finais são os diretórios de partida, na ordem de execução. Os artefatos brutos ficam no servidor.

| Arquivo | SHA-256 |
| --- | --- |
| `codebuild-e55ec6a0-35dd-4ae6-9d6e-9b7dc36c151b/jit-private/result.json` | `3eae7ea9c8e66f07d76395d2b272ec79e820f61190e07b896eb0256a552e39c0` |
| Xenia com observador Code | `381576945217442d87bd39d972baca729ac2f8acb29229aed3119a55b29b7a62` |
| `tools-20261216-code-4/manifest.sha256` | `bd3e27d68a957283e258cced59f6649ec03cfb30d39fdf49959f5aea530cbd16` |
| `code-2a94603b-12e5-4ce1-a878-3da6713ddc46/diagnostic.json` | `e3ccfa85a541c979816e09d9e720954f956d226e64e3e5838b08ce11aa6d03a4` |
| `code-0bea87c4-b053-4319-85dd-42495858a836/diagnostic.json` | `7eca7da5170cf812ed869cb454850eca95fa23fec139983b962c38f2e9519333` |
| `code-1e304f77-f884-4d44-8030-6e6b4fb1be97/diagnostic.json` | `b0590c34a5e89a7ab21d176a9818608f9c9a20bf46cdfd87a91a026ac10a9c78` |
| `code-review-20261216-aba.json` | `b1225d39cf463248277dba3a18fc0c08103b9a985b5a311ab8ae784f986164ba` |
