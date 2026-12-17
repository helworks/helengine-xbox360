# Xbox 360 · Iteração da cena Code

O piloto mede a alteração de `CodeGain` de 3 para 5 e de volta a 3. O processo Roslyn fica aberto enquanto o mesmo contêiner devkitPPC recompila o módulo C++, vincula cada ELF e gera a tabela de símbolos. No host, `xexpack` cria os três XEX2 sem compressão. O processo de teste não abre o Xenia.

Use uma reserva privada vigente de Sweet Storage. Antes dos comandos, atribua o caminho absoluto retornado por `storage.request_folder` a `$lease` e execute na raiz de `helengine-x360`.

```powershell
$env:HELWORKS_SWEET_TEMP = $env:TEMP = $env:TMP = $env:TMPDIR = $env:DOTNET_CLI_HOME = $lease
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:DOTNET_PROCESSOR_COUNT = '2'
$env:DOTNET_CLI_TELEMETRY_OPTOUT = '1'
py -3.11 -B tools/harness/iteration/test_xex.py
py -3.11 -B tools/harness/iteration/xex.py --link-probe
```

## Prova de vínculo

`--link-probe` usa o cache Release do Demo Disc em `builds/helengine-x360/cache/v2`, com hashes fixados do arquivo principal e do manifesto de objetos. Usa os dois arquivos C# e referências do ensaio `gameplay.py`, o perfil x360 e a imagem devkitPPC local com digest em `tools/config.local.json`. O contêiner usa até duas CPUs e não acessa a rede. O módulo entra no ELF e no XEX. O catálogo Release anterior à cena Code não registra o componente, portanto esta prova não mede a execução do jogo.

O primeiro caminho impresso aponta para o diretório privado da rodada. Ele contém `edit-0`, `edit-1`, `edit-2` e, quando todos os testes passam, `result.json`. Para repetir apenas a verificação, atribua aquele caminho a `$rodada` e execute o comando abaixo antes do descarte da reserva.

```powershell
py -3.11 -B tools/harness/iteration/xex.py --verify $rodada
```

A verificação lê ELF, símbolos e XEX de cada edição, sem consultar `result.json`. Confere as regras de `xexcheck`, compara a seção `.text` inteira com os bytes no XEX e localiza `HarnessSceneComponent::PresentCode` pela tabela de símbolos. Verifica o imediato de texto e o padrão PowerPC de deslocamento, soma e incremento usado para calcular `Tick * CodeGain + 1`. Exige duas instruções diferentes nessa função, todos os demais bytes idênticos no XEX e retorno exato aos hashes de A no ELF e no XEX. Mudanças de compilador ou de código podem exigir nova revisão desse padrão.

Medição local de 16/12/2026 com o catálogo Release, em milissegundos.

| Edição | Conversão | Compilação, vínculo e símbolos | XEX e checagem | Total por edição |
| --- | ---: | ---: | ---: | ---: |
| A | 5156 | 1886 | 163 | 7216 |
| B | 250 | 2733 | 172 | 3167 |
| A | 375 | 2471 | 128 | 2970 |

O total por edição inclui a cópia das entradas. A preparação nativa levou 2606 ms à parte. A compilação inicial do trabalhador .NET e a releitura independente do trio também ficam fora dos tempos por edição. Cada XEX mediu 36.311.040 bytes. Somente as instruções nos offsets 117020 e 117288 mudaram.

| Ganho | SHA-256 do XEX |
| --- | --- |
| 3 | `16e8ea8d55359d56cae662bea26ab5ad5063a13132cc4095d73b4dd1695f64fc` |
| 5 | `01845758d8f8d11f2583a95937b3156007bb9b2d1b10b76aa6f6a9da158626c4` |
