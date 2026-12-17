# Xbox 360 · Temporização experimental de I/O no Xenia Canary

O [ensaio de Pause](pause/README.md) fica separado do modelo de mídia. O executável com os observadores PowerPC conserva os dispositivos originais do Xenia.

O [replay do controle](replay/README.md) permite repetir, bifurcar e buscar
pontos da cena Code. O [tracer de GPU](gpu/README.md) registra pacotes PM4 e
desenhos por quadro com uma compilação isolada do Xenia.

## Iteração C# do Harness

O [conversor incremental](iteration/gameplay.py) mantém o processo Roslyn aberto para as duas classes C# do Harness. Usa o trabalhador compartilhado de `helengine-ps1`, as referências gerenciadas e as fontes A/B comuns em `builds/helengine-xbox/xbox/harness`. Escolhe `--platform x360`, ordem big-endian e o perfil de C++ da [definição da plataforma](../../builder/Xbox360PlatformDefinitionFactory.cs), incluindo ponteiros de quatro bytes, `X360RuntimeProvider.hpp`, `X360Math.hpp` e exceções desativadas. A camada nativa do Xbox original não participa.

Com `HELWORKS_SWEET_TEMP`, `TEMP`, `TMP`, `TMPDIR` e `DOTNET_CLI_HOME` na mesma reserva privada válida, execute `py -3.11 -B tools/harness/iteration/gameplay.py` na raiz de `helengine-x360`. Dentro de `with session() as build`, cada chamada `build(diretorio)` recebe a pasta das duas classes e retorna o caminho da saída temporária e os milissegundos de conversão. As saídas deixam de existir após a sessão.

Em 16/12/2026 o [piloto com a cena Code](iteration/README.md#projeto-completo) converteu o C#, compilou o módulo PowerPC, vinculou o ELF e empacotou o XEX. Com o motor preparado, as duas edições após o aquecimento levaram 1.788 e 1.674 ms. A verificação independente conferiu a rota e as seis referências da cena, encontrou apenas duas instruções diferentes em `PresentCode` e confirmou o retorno aos bytes de A. Esses tempos não incluem execução no Xenia.

O [patch](xenia-io.patch) limita a velocidade de conclusão das chamadas de arquivo do código convidado. Serve para comparar cargas da harness com um perfil artificial conhecido. Não acelera o host, não altera os ticks do convidado e não representa uma medição do hardware físico.

## Aplicação em cópia privada

Use uma árvore Xenia Canary já preparada pelo adaptador Emucap. As referências vieram de `emucap/adapters/xenia/work/xenia-canary` em leitura. Antes de alterar a cópia, confira os três hashes. Uma revisão divergente precisa de nova conferência dos pontos de integração.

| Entrada no Xenia | SHA-256 |
| --- | --- |
| `src/xenia/emulator.cc` | `7b980249a9c5aae10b07b066e144650ae8eb0b67a5c8a6c5cb2eb3d700bbc593` |
| `src/xenia/kernel/xfile.cc` | `4cc7e70fd5fedb4e3332e87943e5dfd036f86a16c8fd9bb821b02d59fdc3f39d` |
| `src/xenia/kernel/xboxkrnl/xboxkrnl_io_info.cc` | `8844eff40c5ce1242a974ada9c0b2f1ca5ebd9c7091416c1d6bab6ea43072a1a` |

Na raiz da cópia privada, com `PATCH` apontando para o arquivo absoluto, use estes comandos.

```bash
sha256sum src/xenia/emulator.cc src/xenia/kernel/{xfile.cc,xboxkrnl/xboxkrnl_io_info.cc}
git apply --check --whitespace=error "$PATCH"
git apply --whitespace=error "$PATCH"
```

A aplicação cria também `src/xenia/kernel/helworks_io.h`. Recompile o Xenia dessa cópia usando o SDK e a configuração originais. O adaptador Linux existente `emucap-xenia-host` usa `exec` e respeita `EMUCAP_XENIA_EXE`. Aponte essa variável para o novo executável e forneça as variáveis abaixo no ambiente de criação do processo. Não troque o binário compartilhado nem desative a validação de identidade do lançador. Registre o novo hash separadamente. O novo executável não tem o hash do Xenia original usado nas provas de Pause.

## Contrato

A configuração é lida uma vez durante `Emulator::Setup`. Reinicie o processo para cada medição. Valores numéricos usam decimal sem sinal, espaços nem zeros à esquerda. Se algum parâmetro for inválido, a inicialização falha com `HELWORKS_IO_ERROR`.

| Variável | Padrão | Valores |
| --- | --- | --- |
| `HELWORKS_IO_MODE` | `bypass` | `model` impõe esperas e informa `paced`. `bypass` preserva a execução sem limite artificial. |
| `HELWORKS_IO_RUN_ID` | ausente | 32 dígitos hexadecimais, repetidos em `run_id` quando definido |
| `HELWORKS_DVD_READ` | 1 | 1 a 16, multiplica bytes/s de leitura DVD |
| `HELWORKS_DVD_SEEK` | 1 | 1 a 16, divide o tempo de busca DVD |
| `HELWORKS_HDD_READ` | 1 | 1 a 16, multiplica bytes/s de leitura HDD |
| `HELWORKS_HDD_WRITE` | 1 | 1 a 16, multiplica bytes/s de escrita HDD |
| `HELWORKS_HDD_SEEK` | 1 | 1 a 16, divide o tempo de busca HDD |
| `HELWORKS_HDD_SEEK_US` | 0 | 0 a 1000000 µs. Escolha uma duração positiva para ativar a espera de busca do HDD. |
| `HELWORKS_DVD_CAPACITY_MIB` | 0 | 0 mantém a capacidade original. De 1 a 65536 informa o tamanho do DVD em MiB. |
| `HELWORKS_HDD_CAPACITY_MIB` | 0 | 0 mantém a capacidade original. De 1 a 4194304 informa o tamanho do HDD em MiB. |
| `HELWORKS_DVD_READ_BPS` | 12582912 | 65536 a 4000000000 bytes/s |
| `HELWORKS_DVD_SEEK_US` | 100000 | 0 a 1000000 µs |
| `HELWORKS_HDD_READ_BPS` | 41943040 | 65536 a 4000000000 bytes/s |
| `HELWORKS_HDD_WRITE_BPS` | 33554432 | 65536 a 4000000000 bytes/s |

A linha de stderr confirma a configuração carregada. Este exemplo usa multiplicadores 4, 2, 1 e 1.

```text
HELWORKS_IO {"platform":"x360","io":{"dvd_read":4,"dvd_seek":2,"hdd_read":1,"hdd_write":1,"hdd_seek":1},"mode":"paced","capacity_mib":{"dvd":0,"hdd":0},"clock":"host_steady","baseline":{"dvd_read_bps":12582912,"dvd_seek_us":100000,"hdd_read_bps":41943040,"hdd_write_bps":33554432,"hdd_seek_us":0},"run_id":"0123456789abcdef0123456789abcdef"}
```

O modo `bypass` também informa os multiplicadores solicitados, mas não aplica espera. Para aferir a geração, exija o ID daquela execução e o modo correto. No encerramento regular do modo `paced`, uma linha `HELWORKS_IO_STATS` informa `dvd_bytes`, `dvd_seeks`, `hdd_read_bytes` e `hdd_write_bytes`. Um encerramento forçado pode impedir essa linha. A configuração inicial por si só não demonstra tráfego ou ganho.

## Cobertura e limites

Em `model`, o gancho em `NtQueryVolumeInformationFile` calcula o tamanho informado em unidades de alocação inteiras para `XFileFsSizeInformation`. O DVD é somente leitura e informa zero unidades livres. O HDD informa o menor valor entre unidades disponíveis no dispositivo e o total virtual. O limite é informativo. O patch não impõe cota de escrita, altera a imagem ou reserva espaço no host. Em `bypass` as duas capacidades originais são preservadas. O contador adicional `hdd_seeks` inclui descontinuidades de posição ou mudança de arquivo entre leituras e escritas, mesmo com o custo de busca zerado.

Na revisão inspecionada, `DiscImageFile::ReadSync` copia bytes do mapeamento e `HostPathFile` chama o arquivo do host diretamente. Não há limitador de taxa nesse caminho. A classificação usa o dispositivo resolvido pelo Xenia, e não o nome de um link como `game:`.

* XISO e ZAR montados em `\Device\Cdrom0` usam o perfil DVD.
* XEX ou ELF solto usa `\Device\Harddisk0\Partition1`. Leituras e escritas de conteúdo montado em `\Device\Content\N\` também usam HDD. O perfil trata esse último caso como armazenamento lógico da harness.
* Outros dispositivos e escritas em DVD ficam de fora. Acesso direto do carregador, arquivos mapeados fora de XFile, metadados, comprimento de arquivo, cache do host e recursos já embutidos na RAM não recebem custo. O Demo Disc em XEX pode não produzir I/O mensurável. Testar DVD requer uma mídia efetivamente montada nessa unidade e leituras do convidado.
* Os ganchos ficam após `ReadSync` e `WriteSync`, antes das notificações de conclusão. A leitura scatter passa pelo mesmo `ReadInternal` por segmento. Apenas sucessos com transferência positiva entram na fila. O convidado pode observar dados no buffer antes do sinal de conclusão. Há espera na thread que executa a chamada em XFile, inclusive para uma solicitação que será marcada pendente.
* O serviço em µs é o teto de bytes efetivos × 1000000 dividido pela taxa efetiva. Uma busca soma o teto da duração base dividida pelo multiplicador. A primeira leitura no offset zero não cobra busca. Uma primeira leitura deslocada, mudança de arquivo ou descontinuidade do offset anterior cobra busca. É uma aproximação por caminho e byte, sem modelar posição física de setor.
* Há uma fila por meio, compartilhada entre handles e ordenada pela chegada após I/O. A fila HDD combina leitura e escrita. O prazo parte do maior valor entre o início da chamada e o fim reservado anteriormente. O tempo do host já consumido é descontado. Se o prazo passou, não há espera adicional. O sistema operacional pode acordar a thread mais tarde. As filas são locais ao processo e não fazem parte de save/restore ou de replay determinístico.

## Teste local

O [teste Python](test_io.py) exige uma pasta privada vigente do Sweet Storage. Atribua o mesmo caminho absoluto recebido a `TEMP`, `TMP` e `TMPDIR`, e forneça o vencimento ISO 8601 da concessão. Para `--snapshot`, copie os três arquivos originais sob `snapshot/src/xenia` dentro da concessão, mantendo a hierarquia de subdiretórios. Sem essa opção, o teste extrai e compila apenas o cabeçalho.

```powershell
py -3.11 -B tools/harness/test_io.py --expires $expiresAt --snapshot
```

Em 16/12/2026 o teste aplicou o patch integral em cópias com os três hashes acima. O g++ compilou o [ensaio C++20](io_test.cc) com avisos como erros. O teste verificou a classificação dos dispositivos, as filas, as buscas sequenciais e não sequenciais, a aritmética com o maior pedido de 32 bits, os cinco multiplicadores, os dois tamanhos de volume, as entradas inválidas e o bypass. A amostra com duas leituras e uma escrita de 10.000 bytes em arquivos privados do host, com conferência dos bytes, exigia pelo menos 30.375 µs e levou 59.210 µs. Esse valor inclui o escalonamento local. A aplicação do patch nas fontes e a compilação do modelo não medem o uso dos controles de mídia pelo jogo emulado.
