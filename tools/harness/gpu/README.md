# Tracer de desenhos do Xbox 360

No Xenia da prova, a opção de compilação `XENIA_ENABLE_GPU_TRACE` está desligada.
A cópia de desenvolvimento registra cada chamada a `IssueDraw` e os pacotes
PM4 tipo 3 que passam pelo predicado e chegam ao fim do processamento.
Os dados mostram tipo de primitiva, quantidade solicitada de índices,
uso de buffer de índices, aceitação pelo backend e ordem dos desenhos.
A soma de palavras inclui os cabeçalhos desses pacotes.
Não mede ciclos, trabalho físico da GPU, renderização final ou tráfego do disco.
Um draw aceito pode incluir cópia ou resolução interna do backend.

A instrumentação usa o processador de comandos síncrono da configuração
determinística. Cada lançamento começa com um arquivo exclusivo em
`/trial/pm4.tsv`, limitado às primeiras 361 trocas. As linhas D representam
desenhos e as linhas S fecham o grupo com contadores e histograma de opcodes.
Nada de endereços, conteúdo de buffers, RAM ou imagens nesse arquivo.
O diário do MCP e os PNGs continuam restritos ao servidor.

## Repetir o teste em ambiente privado

Na máquina de testes, use um diretório novo, modo 0700, chamado
`tools-xenos-<identificador>` dentro de `/mnt/media_8tb_2/helworks-runs/x360-harness`.
Instale ali os cinco arquivos do manifesto abaixo em LF. O servidor precisa
dos diretórios validados do experimento Code, incluindo o launcher
`tools-20261216-code-4`, os dois diretórios de compilação fixados em
`run.py` e o par A/B. Execute nesse diretório com o slot 0 livre.

```sh
sha256sum run.py build.py pm4.inc observe.py review.py > manifest.sha256
python3 -B run.py build
# Use a pasta codebuild-... e o hash de result.json impressos pelo build.
python3 -B run.py "$build" "$sha_result" A
python3 -B review.py "$trial"
```

`trial` é a pasta code-... impressa na execução. A variante B exige o XEX
correspondente e compara as imagens com outras referências.
O launcher confere a receita de Code antes de adaptar os caminhos no processo.
O Docker usa os insumos montados para leitura, rede desativada, Xvfb interno,
som mudo e dois CPUs. A compilação recompõe dois objetos do processador de
comandos, duas bibliotecas e o executável. O launcher de referência fica intacto.

## Conferência do Demo Disc

O primeiro ensaio terminou no quadro 361 com 360 grupos completos. Em
`ExecutePacketType3_XE_SWAP`, o Xenia chama o gancho do MCP depois de
`IssueSwap` e antes de retornar ao despachante que fecha o grupo S.
A versão final contou 59, 359 e 360 grupos completos ao ler os quadros
60, 360 e 361. Um último passo até o 362 liberou o grupo 361.
O auditor recusa contagens diferentes, registros truncados, desenhos
rejeitados, lacunas, opcodes inconsistentes e imagens fora da referência.

O [recibo de A](code-a.json) registrou 27.123 pacotes tipo 3, 480.956 palavras
e 10.196 desenhos. No menu foram 29 desenhos no quadro 60. Em Code foram
10 em cada um dos quadros 360 e 361. O hash da sequência dos desenhos se
repetiu nesses dois quadros e os PNGs mudaram. As três imagens foram
idênticas às capturadas nos mesmos quadros sem o tracer.
O teste instrumentado cobriu A. A execução A/B/A original está em
[Pause e Code](../pause/README.md).

O manifesto dos cinco scripts usados foi
`043ea7ce5468629dbc9b8880a38c75621d11338488adcbd889d13f0cae7bfdb8`.
A receita de compilação gerou `result.json` com SHA-256
`a3b7144e6b6c83b07815ee0ffafca1553dbe66890d979f90a39df8d70988af9b`.
Para validar o leitor sem emulador, rode
`python -B -m unittest discover -s tools/harness/gpu` na raiz do repositório.
