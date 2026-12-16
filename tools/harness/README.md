# Xbox 360 · Temporização experimental de I/O no Xenia Canary

O [patch](xenia-io.patch) limita a velocidade de conclusão das chamadas de arquivo do código convidado. Serve para comparar cargas da harness com um perfil artificial conhecido. Não acelera o host, não altera os ticks do convidado e não representa uma medição do hardware físico.

## Aplicação em cópia privada

Use uma árvore Xenia Canary já preparada pelo adaptador Emucap. As referências vieram de `emucap/adapters/xenia/work/xenia-canary` em leitura. Antes de alterar a cópia, confira os dois hashes. Uma revisão divergente precisa de nova conferência dos pontos de integração.

| Entrada no Xenia | SHA-256 |
| --- | --- |
| `src/xenia/emulator.cc` | `7b980249a9c5aae10b07b066e144650ae8eb0b67a5c8a6c5cb2eb3d700bbc593` |
| `src/xenia/kernel/xfile.cc` | `4cc7e70fd5fedb4e3332e87943e5dfd036f86a16c8fd9bb821b02d59fdc3f39d` |

Na raiz da cópia privada, com `PATCH` apontando para o arquivo absoluto, use estes comandos.

```bash
sha256sum src/xenia/emulator.cc src/xenia/kernel/xfile.cc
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
| `HELWORKS_DVD_READ_BPS` | 12582912 | 65536 a 4000000000 bytes/s |
| `HELWORKS_DVD_SEEK_US` | 100000 | 0 a 1000000 µs |
| `HELWORKS_HDD_READ_BPS` | 41943040 | 65536 a 4000000000 bytes/s |
| `HELWORKS_HDD_WRITE_BPS` | 33554432 | 65536 a 4000000000 bytes/s |

A linha de stderr confirma a configuração carregada. Este exemplo usa multiplicadores 4, 2, 1 e 1.

```text
HELWORKS_IO {"platform":"x360","io":{"dvd_read":4,"dvd_seek":2,"hdd_read":1,"hdd_write":1},"mode":"paced","clock":"host_steady","baseline":{"dvd_read_bps":12582912,"dvd_seek_us":100000,"hdd_read_bps":41943040,"hdd_write_bps":33554432},"run_id":"0123456789abcdef0123456789abcdef"}
```

O modo `bypass` também informa os multiplicadores solicitados, mas não aplica espera. Para aferir a geração, exija o ID daquela execução e o modo correto. No encerramento regular do modo `paced`, uma linha `HELWORKS_IO_STATS` informa `dvd_bytes`, `dvd_seeks`, `hdd_read_bytes` e `hdd_write_bytes`. Um encerramento forçado pode impedir essa linha. A configuração inicial por si só não demonstra tráfego ou ganho.

## Cobertura e limites

Na revisão inspecionada, `DiscImageFile::ReadSync` copia bytes do mapeamento e `HostPathFile` chama o arquivo do host diretamente. Não há limitador de taxa nesse caminho. A classificação usa o dispositivo resolvido pelo Xenia, e não o nome de um link como `game:`.

* XISO e ZAR montados em `\Device\Cdrom0` usam o perfil DVD.
* XEX ou ELF solto usa `\Device\Harddisk0\Partition1`. Leituras e escritas de conteúdo montado em `\Device\Content\N\` também usam HDD. O perfil trata esse último caso como armazenamento lógico da harness.
* Outros dispositivos e escritas em DVD ficam de fora. Acesso direto do carregador, arquivos mapeados fora de XFile, metadados, comprimento de arquivo, cache do host e recursos já embutidos na RAM não recebem custo. O Demo Disc em XEX pode não produzir I/O mensurável. Testar DVD requer uma mídia efetivamente montada nessa unidade e leituras do convidado.
* Os ganchos ficam após `ReadSync` e `WriteSync`, antes das notificações de conclusão. A leitura scatter passa pelo mesmo `ReadInternal` por segmento. Apenas sucessos com transferência positiva entram na fila. O convidado pode observar dados no buffer antes do sinal de conclusão. Há espera na thread que executa a chamada em XFile, inclusive para uma solicitação que será marcada pendente.
* O serviço em µs é o teto de bytes efetivos × 1000000 dividido pela taxa efetiva. Uma busca soma o teto da duração base dividida pelo multiplicador. A primeira leitura no offset zero não cobra busca. Uma primeira leitura deslocada, mudança de arquivo ou descontinuidade do offset anterior cobra busca. É uma aproximação por caminho e byte, sem modelar posição física de setor.
* Há uma fila por meio, compartilhada entre handles e ordenada pela chegada após I/O. A fila HDD combina leitura e escrita. O prazo parte do maior valor entre o início da chamada e o fim reservado anteriormente. O tempo do host já consumido é descontado. Se o prazo passou, não há espera adicional. O sistema operacional pode acordar a thread mais tarde. As filas são locais ao processo e não fazem parte de save/restore ou de replay determinístico.

## Teste local

O [teste Python](test_io.py) exige uma pasta privada vigente do Sweet Storage. Atribua o mesmo caminho absoluto recebido a `TEMP`, `TMP` e `TMPDIR`, e forneça o vencimento ISO 8601 da concessão. Para `--snapshot`, copie os dois arquivos originais sob `snapshot/src/xenia` dentro da concessão, mantendo o subdiretório `kernel`. Sem essa opção, o teste extrai e compila apenas o cabeçalho.

```powershell
py -3.11 -B tools/harness/test_io.py --expires $expiresAt --snapshot
```

Em 15/12/2026 o teste aplicou o patch integral em cópias com os hashes acima. O g++ 16.1 compilou o [ensaio C++20](io_test.cc) com avisos como erros. Foram verificados a classificação dos dispositivos, as filas, a busca sequencial e não sequencial, a aritmética com o maior pedido de 32 bits, as quatro opções independentes, entradas inválidas, a leitura de volta e a ausência de contadores no bypass. Uma amostra sintética que exigia pelo menos 24375 µs levou 52517 µs neste host Windows. Esse valor inclui o escalonamento local. Não houve compilação integral do emulador nem medição de jogo real.
