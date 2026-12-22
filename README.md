# pwftoolbox

Pacote Python para **leitura e escrita de arquivos `.PWF` do ANAREDE** e arquivos **BNT1, BNT2, DMAQ e `.BLT`** do ANAT0/ANATEM. Os layouts de largura fixa são definidos em schemas JSON.

## Instalação

- Python >= 3.10
- `pandas` e `numpy` (instalados automaticamente como dependências)

Com o repositório clonado, execute na sua raiz:

```bash
python -m pip install .
```

Para desenvolvimento, use a instalação editável:

```bash
python -m pip install -e .
```

Também é possível instalar diretamente do repositório GitHub:

```bash
python -m pip install git+https://github.com/EPE-GOV-BR/pwftoolbox.git
```

## Como usar

```python
from pwftoolbox import carrega_pwf, escreve_pwf

dados = carrega_pwf("caso.PWF")
dados["DBAR"]["Pl"] *= 1.1  # Aumenta a carga ativa em 10%.

# Regrava o deck inteiro ou apenas o bloco DBAR.
escreve_pwf(dados, pwf_path="caso_out.PWF")
escreve_pwf(dados["DBAR"], "DBAR", pwf_path="dbar.PWF")
```

Para demais arquivos, informe o `tipo` a `carrega_aux` e `escreve_aux`. No exemplo, um `.BLT` é lido como lista de blocos e apenas os modelos `DMDG MD03` são alterados:

```python
from pwftoolbox import carrega_aux, escreve_aux

blocos = carrega_aux("usinas.blt", "BLT")
for bloco in blocos:
    if bloco["cod_exec"] + bloco["header_suffix"] == "DMDG MD03":
        bloco["dataframe"]["H"] *= 1.01
escreve_aux(blocos, "BLT", aux_path="usinas_out.blt")
```

Pontos importantes:

- `carrega_pwf` devolve um dicionário com todos os códigos do schema: um `DataFrame` por código lido e `[]` para os demais. A escrita segue a ordem das chaves.
- `carrega_aux` devolve um único `DataFrame` para `"BNT1"`, `"BNT2"` e `"DMAQ"`. Para `"BLT"`, devolve uma lista de blocos com `cod_exec`, `header_suffix` e `dataframe`, preservando a ordem e as repetições.
- BNT1 e BNT2 não têm cabeçalho. BNT1, BNT2 e DMAQ terminam em `999999`; no BLT, cada bloco termina em `999999` e a escrita acrescenta `FIM`.
- Os arquivos usam `latin-1`, e os DataFrames têm tipos nuláveis (`Int64`, `Float64`, `string`). Na escrita, campos vazios saem em branco e textos longos demais geram erro.
- Use `json_path` na leitura e na escrita para selecionar o schema da versão do `.PWF` ou um layout auxiliar próprio. O padrão para auxiliares é [`aux_specs.json`](src/pwftoolbox/aux_specs.json).

## Códigos de execução suportados

Os códigos são do `.PWF`, salvo indicação na coluna Observações.

| Código | Conteúdo | Observações |
| ------ | -------- | ----------- |
| `DOPC` | Opções de controle de execução | |
| `DCTE` | Constantes do estudo | |
| `DAGR` | Agregadores e suas ocorrências | **Multiline**: linhas complementares separadas por `FAGR` |
| `DBAR` | Dados de barra | |
| `DGER` | Limites de geração por barra | |
| `DLIN` | Dados de circuito CA (linhas e transformadores) | |
| `DCSC` | Compensador série controlável | |
| `DBSH` | Bancos de capacitores/reatores manobráveis | **Multiline**: linhas complementares separadas por `FBAN` |
| `DSHL` | Shunt de circuito | |
| `DCER` | Compensador estático de reativo | |
| `DCTR` | Dados complementares de transformador | |
| `DGLT` | Grupos de limite de tensão | |
| `DARE` | Áreas | |
| `DTPF` | Fixação no controle de tensão por transformador | Cabeçalho escrito como `DTPF CIRC` (só a opção `CIRC` é suportada) |
| `DELO` | Elos CC | |
| `DCBA` | Barras CC | |
| `DCLI` | Linhas CC | |
| `DCNV` | Conversores CC | |
| `DCCV` | Controle de conversores CC | |
| `DVSC` | Conversores VSC | Modelo **simplificado** na v12 e **completo** na v13 (campos diferentes) |
| `DGBT` | Grupos de base de tensão | |
| `DCMT` | Comentários | |
| `DCAI` | Cargas individualizadas | |
| `DGEI` | Geradores individualizados | |
| `DMAQ` | Associação de modelos a máquinas | Auxiliar `DMAQ`: lê `DMAQ` ou `DMAQ DGEI`; escreve `DMAQ DGEI` por padrão |
| `DMDG` | Modelos de geradores síncronos | `.BLT`: `MD01`, `MD02` e `MD03`. Em `MD02` e `MD03`, duas linhas com o mesmo `No` formam uma linha no DataFrame |
| `DCST` | Curvas de saturação | `.BLT`: tipos 1 a 4 |

## Versões de `.PWF` suportadas

| Arquivo | Versão do ANAREDE |
| ------- | ----------------- |
| [`pwf_specs_v12.json`](src/pwftoolbox/pwf_specs_v12.json) | 12.3.4 (padrão) |
| [`pwf_specs_v13.json`](src/pwftoolbox/pwf_specs_v13.json) | 13.1.2 |

## Estrutura do repositório

- [`src/pwftoolbox/`](src/pwftoolbox/): API, parsers e schemas.
- [`testes/`](testes/): arquivos de exemplo e verificações de leitura e escrita de [PWF](testes/round_trip_automatizado.py) e [auxiliares](testes/round_trip_aux.py).

## Limitações conhecidas

- **PWF:** `TITU` não é lido nem reescrito. Quando um código se repete, apenas o último bloco fica no dicionário. Códigos e opções não suportados não têm interpretação garantida.
- **Auxiliares:** cabeçalhos e opções não suportados são rejeitados. A leitura e a escrita validam os campos, mas não preenchem valores padrão.
- **Leitura:** dados inválidos e terminadores obrigatórios ausentes (`99999` no PWF, `999999` nos auxiliares) geram erro com contexto.
- **Regravação:** comentários e formatação original não são preservados. Números podem ser arredondados sem aviso; valores sem representação válida no campo geram erro.
- **Escrita não atômica:** os auxiliares validam os dados antes de abrir o destino; o PWF pode sobrescrevê-lo antes de concluir a validação. Falhas durante a escrita podem deixar a saída parcial.

## Como contribuir

- **Novo código PWF:** acrescente os campos e as regras do bloco em `cod_exec` no schema JSON e inclua o código em `BLOCK_WRITE_ORDER` no [`parser_pwf.py`](src/pwftoolbox/parser_pwf.py).
- **Nova versão do ANAREDE:** copie o schema mais próximo, ajuste os blocos que mudaram e informe o novo caminho em `json_path`.

## Autores

- Samir Ferreira
- Lucas Simões
- Miguel Sampaio

## Licença

GPL-3.0 — veja [LICENSE](LICENSE)
