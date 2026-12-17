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


## Projeto completo

Em uma reserva nova, configure o ambiente acima. O preparador comum do PS1 verifica os hashes do menu e cria a dupla privada do Demo Disc. A cópia A encaminha o primeiro item de Rendering a `harness-code`. O preparador do Xbox 360 configura o CLI para gerar o catálogo com `DemoDiscMainMenu;harness-code` e compilar no perfil Debug. Os comandos usam os pacotes NuGet locais, o CLI de `builds/helengine-ps1/ps1/cd/managed` e o conversor de `builds/helengine-ps1/code-loop/managed`.

```powershell
dotnet build builder/helengine.x360.builder.csproj --artifacts-path "$lease/m" -m:2 -p:UseSharedCompilation=false -p:NuGetAudit=false --source "$HOME/.nuget/packages"
$dupla = py -3.11 -B ../helengine-ps1/tools/harness/ps1-code/menu-route/prepare.py
py -3.11 -B tools/harness/iteration/prepare_xex.py $dupla
if ($LASTEXITCODE) { throw 'Falha no CLI Xbox 360' }
py -3.11 -B tools/harness/iteration/xex.py
```

Veja `$lease/build.log` para a última etapa do CLI. O perfil deste ensaio mantém os símbolos padrão do x360, inclusive `HELENGINE_CODEGEN_FATAL_ONLY`. O projeto de diagnóstico não usa pintura. A opção `HelEngineOmitPainting=true` e o símbolo `HELENGINE_RUNTIME_NO_PAINTING` removem essa dependência na geração do motor. Isso evita o trecho de recuperação de exceções em `PaintCheckpointOperation`. Substituir os símbolos da plataforma por apenas essa opção causou outro CPP1001 em `Batch2DWriter.ConfigureCamera`. O preparador também restaura no diretório privado de artefatos os projetos de shader e entrada com suas dependências transitivas.


O [perfil MSBuild privado](Xbox360Harness.targets) exclui do projeto nativo `helengine.shader` apenas `ShaderRuntimeMaterialLoader.cs`. Seu método `BuildMaterialFromRawAsset` requer recuperação de exceções. O adaptador x360 carrega materiais preparados por meio de `X360RenderManager3D::BuildMaterialFromCooked`. A comparação de itens do MSBuild encontrou 53 entradas no projeto gerenciado e 52 na geração nativa. A ABI de `ShaderMaterialIdentity.Next` requer `__atomic_compare_exchange_8`, fornecido por `atomic64.c` com o mesmo bloqueio de `__atomic_fetch_add_8`.

O código finalizado pelo CLI contém 663 arquivos C++. A leitura do manifesto de inclusão separa o desserializador e as duas classes do Harness dos outros 660 arquivos. O compilador registra as dependências do motor e a sessão recusa um objeto fixo que dependa dos cabeçalhos editáveis. A cada edição, o teste compara os quatro arquivos C++ do conversor residente com os da geração completa A. A única diferença permitida é o valor de `CodeGain`. Os arquivos gerados permanecem intactos.

No XEX da cena Code, o teste procura o desserializador nativo, o catálogo de inicialização e as entradas de menu e cena no arquivo HELC. Confere a navegação `main-scenes` → `scene-select` → `scene-code-iteration` → `harness-code`, o cenário 6 e a identidade das seis entidades associadas ao script. A verificação é estática. O teste de execução e leitura do HUD no Xenia é separado.

Medição local de 16/12/2026 com catálogo Debug e 14 arquivos de conteúdo. A preparação nativa de 54.567 ms foi feita uma vez depois da compilação do projeto completo. Os intervalos por edição seguem os mesmos critérios da prova de vínculo.

| Edição | Conversão | Compilação, vínculo e símbolos | XEX e checagem | Total por edição |
| --- | ---: | ---: | ---: | ---: |
| A | 3735 | 1410 | 122 | 5282 |
| B | 218 | 1470 | 91 | 1788 |
| A | 219 | 1344 | 103 | 1674 |

Cada XEX tem 30.019.584 bytes. `PresentCode` começa em `0x8201E694`. A instrução em `0x8201E758` carrega o ganho em r4. A instrução em `0x8201E9D4` desloca o contador em r21 por um ou dois bits antes de somá-lo ao valor deslocado e acrescentar 1.

| Ganho | SHA-256 do XEX |
| --- | --- |
| 3 | `db67bd1d8ce54c6235f7d36bdc994af8c995c7615b720eae345d064b57841c20` |
| 5 | `5d63f1acc841884191cbcb07c549853cdfbd934cc67639220aca3e4e5c77de73` |

O par local preservado inclui `A` e `B`, cada qual com `game.xex`, `game.elf`, `game.nm` e `present.txt`. `SHA256SUMS` cobre esses arquivos e `result.json` registra as três edições. Para verificar de novo apenas o par, use o comando abaixo. O retorno a A exige os três diretórios originais da rodada e pode ser verificado com `--verify` antes do descarte da reserva.

```powershell
py -3.11 -B tools/harness/iteration/xex.py --verify-pair ../builds/helengine-x360/x360/harness/iteration
```
