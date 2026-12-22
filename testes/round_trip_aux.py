"""Verificacao autonoma de BNT1/BNT2, DMAQ e BLT."""

import json
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from pwftoolbox import carrega_aux, escreve_aux

ROOT = Path(__file__).resolve().parents[1]
ATOL = 1e-9
LAYOUTS = {
    'BNT1': [
        ('Nb', 0, 5), ('Gr', 6, 8), ('Co', 9, 11), ('Nome', 12, 20),
        ('Umn', 21, 24), ('Umx', 25, 28), ('Pbas', 29, 35), ('Qbas', 35, 41),
        ('Pmin', 41, 47), ('Pmax', 47, 53), ('Qmin', 53, 59), ('Qmax', 59, 65),
        ('Rtrf', 65, 71), ('Xtrf', 71, 77), ('%', 77, 80),
    ],
    'BNT2': [
        ('Nb', 0, 5), ('Gr', 6, 8), ('Nome', 9, 17), ('Uni', 18, 21),
        ('Ra', 22, 27), ("X'd", 28, 33), ('X"d', 34, 39), ('MVA', 40, 45),
    ],
    'DMAQ': [
        ('Nb', 0, 5), ('Gr', 8, 10), ('P', 11, 14), ('Q', 15, 18),
        ('Uni', 19, 22), ('Mg', 23, 29), ('Mt', 30, 36), ('uMt', 36, 37),
        ('Mv', 37, 43), ('uMv', 43, 44), ('Me', 44, 50), ('uMe', 50, 51),
        ('Xvd', 51, 56), ('Nbc', 56, 61),
    ],
    'MD01': [
        ('No', 0, 4), ("L'd", 7, 12), ('Ra', 12, 17), ('H', 17, 22),
        ('D', 22, 27), ('MVA', 27, 32), ('Fr', 32, 34), ('CorFreq', 35, 36),
    ],
    'MD02': [
        ('No', 0, 4), ('CS', 7, 11), ('Xd', 12, 17), ('Xq', 17, 22),
        ("X'd", 22, 27), ('X"d', 32, 37), ('Xl', 37, 42),
        ("T'do", 42, 47), ('T"do', 52, 57), ('T"qo', 57, 62),
    ],
    'MD03': [
        ('No', 0, 4), ('CS', 7, 11), ('Xd', 12, 17), ('Xq', 17, 22),
        ("X'd", 22, 27), ("X'q", 27, 32), ('X"d', 32, 37), ('Xl', 37, 42),
        ("T'do", 42, 47), ("T'qo", 47, 52), ('T"do', 52, 57), ('T"qo', 57, 62),
    ],
    'SECOND': [
        ('No', 0, 4), ('Ra', 7, 12), ('H', 12, 17), ('D', 17, 22),
        ('MVA', 22, 27), ('Fr', 27, 29), ('CorFreq', 30, 31),
    ],
    'DCST': [
        ('No', 0, 4), ('Tipo', 7, 8), ('P1', 9, 17), ('P2', 18, 26), ('P3', 27, 35),
    ],
}
VALUES = {
    'BNT1': {
        'Nb': 3581, 'Gr': 10, 'Co': 0, 'Nome': 'ANGRA-1-',
        'Umn': 1, 'Umx': 2, 'Pbas': 120.5, 'Qbas': 150.25, 'Pmin': 520.0,
        'Pmax': 657.0, 'Qmin': -211.0, 'Qmax': 414.0,
        'Rtrf': 0.175, 'Xtrf': 5.34, '%': 5,
    },
    'BNT2': {
        'Nb': 1, 'Gr': 10, 'Nome': 'PAFO-1G1', 'Uni': 1,
        'Ra': 2.056, "X'd": 20.4, 'X"d': 20.0, 'MVA': 61.2,
    },
}
DYNAMIC_VALUES = {
    'DMAQ': {
        'Nb': 13016, 'Gr': 10, 'P': 67, 'Q': 67, 'Uni': 3, 'Mg': 1315,
        'Mt': 1315, 'uMt': 'u', 'Mv': 1415, 'uMv': 'U', 'Me': 8375,
        'uMe': 'u', 'Xvd': -1.25, 'Nbc': 0,
    },
    'MD01': {
        'No': 97, "L'd": 20.5, 'Ra': 0.25, 'H': 3.125, 'D': 0.5,
        'MVA': 150.0, 'Fr': 50, 'CorFreq': 'S',
    },
    'MD02': {
        'No': 4005, 'CS': 4005, 'Xd': 104.0, 'Xq': 82.0, "X'd": 34.0,
        'X"d': 26.0, 'Xl': 14.0, "T'do": 4.96, 'T"do': 0.06, 'T"qo': 0.12,
        'Ra': 0.54, 'H': 2.44, 'D': 0.125, 'MVA': 66.67, 'Fr': 60, 'CorFreq': 'N',
    },
    'MD03': {
        'No': 4813, 'CS': 4813, 'Xd': 207.0, 'Xq': 204.2, "X'd": 42.12,
        "X'q": 58.74, 'X"d': 31.78, 'Xl': 26.23, "T'do": 7.137, "T'qo": 0.793,
        'T"do': 0.047, 'T"qo': 0.067,
        'Ra': 0.265, 'H': 3.46, 'D': 1.0, 'MVA': 435.0, 'Fr': 60, 'CorFreq': 'N',
    },
    'DCST': {'No': 4005, 'Tipo': 2, 'P1': 0.0431034, 'P2': 5.323554, 'P3': 0.8},
}


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def _record(tipo: str, values: dict) -> str:
    layout = LAYOUTS[tipo]
    chars = [' '] * layout[-1][2]
    for name, start, end in layout:
        value = values.get(name)
        token = '' if value is None else str(value)
        if isinstance(value, float) and len(token) > end - start and token.startswith('0.'):
            token = token[1:]
        _require(len(token) <= end - start, f'Fixture excede largura de {name}')
        chars[start:end] = token.rjust(end - start)
    return ''.join(chars)


def _expect_error(operation, *tokens: str) -> ValueError:
    try:
        operation()
    except ValueError as exc:
        _require(all(token in str(exc) for token in tokens), f'Erro sem contexto: {exc}')
        return exc
    raise RuntimeError('Entrada invalida foi aceita: ' + ', '.join(tokens))


def _round_trip(frame: pd.DataFrame, tipo: str, output: Path) -> pd.DataFrame:
    snapshot = frame.copy(deep=True)
    escreve_aux(frame, tipo, output)
    pd.testing.assert_frame_equal(frame, snapshot)
    reread = carrega_aux(output, tipo)
    pd.testing.assert_frame_equal(frame, reread, check_exact=False, atol=ATOL, rtol=0)
    lines = output.read_text(encoding='latin-1').splitlines()
    _require(len(lines) == len(frame) + 1 and lines[-1] == '999999',
             'Quantidade de registros ou terminador incorreto')
    _require(lines.count('999999') == 1 and 'FIM' not in lines and tipo not in lines,
             'Saida contem cabecalho ou marcadores indevidos')
    return reread


def _check_synthetic(directory: Path) -> None:
    for tipo, values in VALUES.items():
        source = directory / f'{tipo}.dat'
        output = directory / f'{tipo}_out.dat'
        source.write_text(
            '( comentario\n\n' + _record(tipo, values)
            + '\n   999999  \nFIM\nconteudo ignorado\n',
            encoding='latin-1',
        )
        frame = carrega_aux(source, tipo)
        _require(list(frame.columns) == list(values) and len(frame) == 1,
                 f'{tipo}: shape inesperado')
        for name, value in values.items():
            dtype = 'Int64' if isinstance(value, int) else 'Float64' if isinstance(value, float) else 'string'
            _require(str(frame[name].dtype) == dtype, f'{tipo}.{name}: dtype incorreto')
            _require(frame.at[0, name] == value, f'{tipo}.{name}: valor incorreto')
        _round_trip(frame, tipo, output)
        line = output.read_text(encoding='latin-1').splitlines()[0]
        _require(len(line) == LAYOUTS[tipo][-1][2], 'Largura do registro incorreta')
        occupied = set()
        for name, start, end in LAYOUTS[tipo]:
            token = line[start:end].strip()
            expected = values[name]
            actual = token if isinstance(expected, str) else float(token)
            _require(actual == expected, f'{tipo}.{name}: valor escrito na coluna errada')
            occupied.update(range(start, end))
        _require(all(char == ' ' for pos, char in enumerate(line) if pos not in occupied),
                 'Gaps de colunas incorretos')

        source.write_text('( vazio\n\n999999\n', encoding='latin-1')
        empty = carrega_aux(source, tipo)
        _require(empty.empty and list(empty.columns) == list(values), 'Arquivo vazio sem schema')
        _require(empty.dtypes.to_dict() == frame.dtypes.to_dict(), 'Arquivo vazio sem tipos')
        _round_trip(empty, tipo, output)

    source.write_text(_record('BNT2', {**VALUES['BNT2'], 'Nome': 'NA', 'Uni': None})
                      + '\n999999\n', encoding='latin-1')
    frame = carrega_aux(source, 'BNT2')
    _require(frame.at[0, 'Nome'] == 'NA' and pd.isna(frame.at[0, 'Uni']),
             'Texto NA ou Uni vazio interpretado incorretamente')
    _round_trip(frame, 'BNT2', output)
    print('[OK] Layouts sinteticos completos, tipos, Pmin=520, gaps, NA textual e arquivos vazios.')


def _check_errors(directory: Path) -> None:
    source = directory / 'erros.dat'
    output = directory / 'protegido.dat'
    sentinel = b'destino original\n'
    output.write_bytes(sentinel)
    cases = [
        ('BNT1', 'Nb', None), ('BNT1', 'Gr', 0), ('BNT1', 'Nome', ''),
        ('BNT1', 'Co', -1), ('BNT1', 'Umn', -1), ('BNT1', 'Umx', 0),
        ('BNT1', 'Umx', None), ('BNT1', 'Pbas', -1), ('BNT1', 'Qbas', -1),
        ('BNT1', 'Pmin', -1), ('BNT1', 'Pmax', 500), ('BNT1', 'Qmin', 1),
        ('BNT1', 'Qmax', -1), ('BNT1', 'Rtrf', -1), ('BNT1', 'Xtrf', -1),
        ('BNT1', '%', -1), ('BNT2', 'Uni', 0), ('BNT2', 'Ra', -1),
        ('BNT2', "X'd", -1), ('BNT2', 'X"d', -1), ('BNT2', 'MVA', -1),
        ('BNT2', 'MVA', None), ('BNT2', 'MVA', 'abc'), ('BNT2', 'MVA', 'inf'),
        ('BNT2', 'MVA', 'NaN'), ('BNT2', 'Nb', 1.5),
    ]
    for tipo, field, value in cases:
        values = {**VALUES[tipo], field: value}
        source.write_text('( comentario\n\n' + _record(tipo, values) + '\n999999\n',
                          encoding='latin-1')
        _expect_error(lambda: carrega_aux(source, tipo), str(source), tipo, 'linha 3', field)
        _expect_error(lambda: escreve_aux(pd.DataFrame([values]), tipo, output),
                      str(output), tipo, 'registro 1', field)
        _require(output.read_bytes() == sentinel, 'Erro de escrita sobrescreveu o destino')

    for text in ['', '( sem registros\n', _record('BNT2', VALUES['BNT2']) + '\n',
                 'FIM\n', '99999\n']:
        source.write_text(text, encoding='latin-1')
        _expect_error(lambda: carrega_aux(source, 'BNT2'), str(source), 'BNT2', '999999')
    _expect_error(lambda: carrega_aux(source, 'OUTRO'), 'Tipo auxiliar')
    _expect_error(lambda: escreve_aux(pd.DataFrame(), 'OUTRO', output), 'Tipo auxiliar')

    minimal = pd.DataFrame([{'Nb': 1, 'Gr': 10, 'Nome': 'MINIMO', 'MVA': 100.0}])
    snapshot = minimal.copy(deep=True)
    escreve_aux(minimal, 'BNT2', output)
    pd.testing.assert_frame_equal(minimal, snapshot)
    reread = carrega_aux(output, 'BNT2')
    _require(bool(reread[['Uni', 'Ra', "X'd", 'X"d']].isna().all().all()),
             'Colunas opcionais ausentes nao ficaram vazias')
    output.write_bytes(sentinel)
    _expect_error(lambda: escreve_aux(minimal.drop(columns='MVA'), 'BNT2', output),
                  'MVA', 'obrigatoria')
    for field, value in [('Nome', 'TEXTO LONGO'), ('Nb', 100000), ('Nome', 'a\nb'),
                         ('Nome', '\u20ac'), ('Ra', 1e-300)]:
        _expect_error(lambda: escreve_aux(pd.DataFrame([{**VALUES['BNT2'], field: value}]),
                                         'BNT2', output), 'BNT2', field, 'registro 1')
        _require(output.read_bytes() == sentinel, 'Erro de largura/codificacao alterou o destino')

    duplicate = pd.DataFrame([[1, 2]], columns=['Nb', 'Nb'])
    _expect_error(lambda: escreve_aux(duplicate, 'BNT2', output), 'duplicadas')
    source.write_text(' ( nao e comentario\n999999\n', encoding='latin-1')
    _expect_error(lambda: carrega_aux(source, 'BNT2'), 'linha 1', 'Nb')
    source.write_text('999999x\n', encoding='latin-1')
    _expect_error(lambda: carrega_aux(source, 'BNT2'), 'linha 1')
    print('[OK] Restricoes na leitura/escrita, terminadores, colunas ausentes e destino protegido.')


def _check_custom_schema(directory: Path) -> None:
    payload = json.loads(files('pwftoolbox').joinpath('aux_specs.json').read_text(encoding='utf-8'))
    schema = directory / 'aux_custom.json'
    source = directory / 'custom.dat'
    output = directory / 'custom_out.dat'
    fields = payload['file_types']['BNT2']['fields']
    fields['MVA']['colspec'] = {'start': 42, 'end': 47}
    schema.write_text(json.dumps(payload), encoding='utf-8')
    record = _record('BNT2', VALUES['BNT2'])
    source.write_text(record[:40] + '  ' + record[40:] + '\n999999\n', encoding='latin-1')
    frame = carrega_aux(source, 'BNT2', schema)
    _require(frame.at[0, 'MVA'] == 61.2, 'json_path nao foi usado na leitura')
    escreve_aux(frame, 'BNT2', output, schema)
    line = output.read_text(encoding='latin-1').splitlines()[0]
    _require(line[40:42] == '  ' and float(line[42:47]) == 61.2,
             'json_path nao foi usado na escrita')

    fields['MVA']['colspec']['start'] = 38
    schema.write_text(json.dumps(payload), encoding='utf-8')
    _expect_error(lambda: carrega_aux(source, 'BNT2', schema), 'Schema', 'MVA')

    fields = payload['file_types']['BNT1']['fields']
    fields['Pmin']['colspec']['end'] = 44
    fields['Pmax']['colspec']['end'] = 51
    schema.write_text(json.dumps(payload), encoding='utf-8')
    output.write_bytes(b'original')
    frame = pd.DataFrame([{**VALUES['BNT1'], 'Pmin': 1.26, 'Pmax': 1.261}])
    _expect_error(lambda: escreve_aux(frame, 'BNT1', output, schema),
                  'apos serializacao', 'Pmax', 'Pmin')
    _require(output.read_bytes() == b'original', 'Restricao apos arredondamento truncou o destino')
    print('[OK] Schema customizado, rejeicao de sobreposicao e validacao apos arredondamento.')


def _check_examples(directory: Path) -> None:
    entrada = ROOT / 'testes' / 'entrada'
    frame = carrega_aux(entrada / 'BNT2-EPE.dat', 'BNT2')
    _require(len(frame) == 525, 'BNT2: quantidade de registros inesperada')
    _round_trip(frame, 'BNT2', directory / 'bnt2_real_out.dat')
    source = entrada / 'BNT1-EPE.dat'
    lines = source.read_text(encoding='latin-1').splitlines()
    frame = carrega_aux(source, 'BNT1')
    _require(len(frame) == 481, 'BNT1: quantidade de registros inesperada')
    _require(frame.loc[frame['Nome'] == 'ANGRA-1-', 'Pmin'].iloc[0] == 520.0,
             'BNT1: primeiro digito de Pmin perdido')
    _round_trip(frame, 'BNT1', directory / 'bnt1_real_out.dat')

    isolated = directory / 'bnt1_invalido.dat'
    bad_rtrf = lines[205][:65] + '0 .175' + lines[205][71:]
    isolated.write_text(bad_rtrf + '\n999999\n', encoding='latin-1')
    exc = _expect_error(lambda: carrega_aux(isolated, 'BNT1'), 'linha 1', 'Rtrf')
    _require(exc.__cause__ is not None, 'Causa original da conversao perdida')
    bad_qmax = lines[1065][:59] + '5 4.35' + lines[1065][65:]
    isolated.write_text(bad_qmax + '\n999999\n', encoding='latin-1')
    _expect_error(lambda: carrega_aux(isolated, 'BNT1'), 'linha 1', 'Qmax')
    print(f'[OK] BNT2: 525 registros; BNT1: 481 registros e erros sinteticos de alinhamento; atol={ATOL}.')


def _blt_text(layout: str, values: dict) -> str:
    header = 'DMDG ' + layout if layout.startswith('MD') else layout
    lines = [header, '( dados', '', _record(layout, values)]
    if layout in ('MD02', 'MD03'):
        lines.extend(['( entre os registros', '', _record('SECOND', values)])
    return '\n'.join([*lines, '999999', ''])


def _assert_blocks(before: list, after: list) -> None:
    _require(len(before) == len(after), 'Quantidade de blocos BLT alterada')
    for original, reread in zip(before, after):
        _require((original['cod_exec'], original['header_suffix'])
                 == (reread['cod_exec'], reread['header_suffix']),
                 'Codigo, variante ou ordem de blocos alterados')
        pd.testing.assert_frame_equal(original['dataframe'], reread['dataframe'],
                                      check_exact=False, atol=ATOL, rtol=0)


def _round_trip_blt(blocks: list, output: Path) -> list:
    snapshot = [{**block, 'dataframe': block['dataframe'].copy(deep=True)} for block in blocks]
    escreve_aux(blocks, 'BLT', output)
    _assert_blocks(snapshot, blocks)
    reread = carrega_aux(output, 'BLT')
    _assert_blocks(blocks, reread)
    lines = output.read_text(encoding='latin-1').splitlines()
    _require(lines[-1] == 'FIM' and lines.count('999999') == len(blocks),
             'Terminadores BLT incorretos')
    expected = sum(2 + len(block['dataframe']) * (
        2 if block['header_suffix'] in (' MD02', ' MD03') else 1
    ) for block in blocks) + 1
    _require(len(lines) == expected, 'Quantidade de linhas fisicas BLT incorreta')
    return reread


def _check_written_fields(line: str, layout: str, values: dict) -> None:
    _require(len(line) == LAYOUTS[layout][-1][2], f'{layout}: largura incorreta')
    occupied = set()
    for name, start, end in LAYOUTS[layout]:
        token = line[start:end].strip()
        value = values.get(name)
        if value is None:
            _require(token == '', f'{layout}.{name}: vazio preenchido com default')
        elif isinstance(value, str):
            _require(token == value, f'{layout}.{name}: texto na coluna errada')
        else:
            _require(abs(float(token) - value) <= ATOL, f'{layout}.{name}: valor na coluna errada')
        occupied.update(range(start, end))
    _require(all(char == ' ' for pos, char in enumerate(line) if pos not in occupied),
             f'{layout}: gaps preenchidos')


def _check_dynamic_synthetic(directory: Path) -> None:
    source = directory / 'dynamic.dat'
    output = directory / 'dynamic_out.dat'
    values = DYNAMIC_VALUES['DMAQ']
    source.write_text('( comentario\n\nDMAQ DGEI\n' + _record('DMAQ', values)
                      + '\n 999999 \nFIM\n', encoding='latin-1')
    frame = carrega_aux(source, 'DMAQ')
    _require(list(frame.columns) == list(values) and len(frame) == 1, 'DMAQ: shape incorreto')
    snapshot = frame.copy(deep=True)
    escreve_aux(frame, 'DMAQ', output)
    pd.testing.assert_frame_equal(frame, snapshot)
    pd.testing.assert_frame_equal(frame, carrega_aux(output, 'DMAQ'))
    lines = output.read_text(encoding='latin-1').splitlines()
    _require(lines[0] == 'DMAQ DGEI' and lines[-1] == '999999' and len(lines) == 3,
             'DMAQ: abertura/terminador incorretos')
    _check_written_fields(lines[1], 'DMAQ', values)
    source.write_text('DMAQ\n999999\n', encoding='latin-1')
    empty = carrega_aux(source, 'DMAQ')
    _require(empty.empty and empty.dtypes.to_dict() == frame.dtypes.to_dict(),
             'DMAQ vazio sem tipos')
    escreve_aux(empty, 'DMAQ', output)
    _require(carrega_aux(output, 'DMAQ').empty, 'DMAQ vazio nao preservado')
    minimal = pd.DataFrame([{'Nb': 1, 'Gr': 10, 'Mg': 97}])
    escreve_aux(minimal, 'DMAQ', output)
    _require(bool(carrega_aux(output, 'DMAQ').drop(columns=['Nb', 'Gr', 'Mg']).isna().all().all()),
             'Defaults DMAQ aplicados na escrita')

    text = ''.join(_blt_text(layout, DYNAMIC_VALUES[layout])
                   for layout in ('MD01', 'MD02', 'MD03', 'DCST'))
    text += _blt_text('MD01', {'No': 98, 'Fr': 60})
    text += ''.join(_blt_text('DCST', {'No': kind, 'Tipo': kind, 'P1': -0.25,
                                     'P2': 2.5, 'P3': -0.8}) for kind in (1, 3, 4))
    text += 'DMDG MD02\n999999\nDCST\n999999\nFIM\n'
    source.write_text(text, encoding='latin-1')
    blocks = carrega_aux(source, 'BLT')
    _require(len(blocks) == 10, 'BLT: blocos repetidos/vazios perdidos')
    for block, layout in zip(blocks[:4], ('MD01', 'MD02', 'MD03', 'DCST')):
        expected = DYNAMIC_VALUES[layout]
        frame = block['dataframe']
        _require(list(frame.columns) == list(expected) and len(frame) == 1,
                 f'{layout}: shape/ordem das colunas incorreto')
        for name, value in expected.items():
            dtype = 'string' if isinstance(value, str) else 'Int64' if isinstance(value, int) else 'Float64'
            _require(str(frame[name].dtype) == dtype and frame.at[0, name] == value,
                     f'{layout}.{name}: valor/tipo incorreto')
    infinite = blocks[4]['dataframe']
    _require(bool(infinite.drop(columns=['No', 'Fr']).isna().all().all()),
             'Defaults MD01 aplicados ou barra infinita rejeitada')
    _require(blocks[8]['dataframe'].dtypes.to_dict() == blocks[1]['dataframe'].dtypes.to_dict(),
             'MD02 vazio sem tipos')
    _require(blocks[9]['dataframe'].dtypes.to_dict() == blocks[3]['dataframe'].dtypes.to_dict(),
             'DCST vazio sem tipos')
    _round_trip_blt(blocks, output)
    lines = output.read_text(encoding='latin-1').splitlines()
    for position, layout in ((1, 'MD01'), (4, 'MD02'), (8, 'MD03'), (12, 'DCST')):
        _check_written_fields(lines[position], layout, DYNAMIC_VALUES[layout])
        if layout in ('MD02', 'MD03'):
            _check_written_fields(lines[position + 1], 'SECOND', DYNAMIC_VALUES[layout])
    _round_trip_blt(list(reversed(blocks)), output)
    escreve_aux([{'cod_exec': 'DMDG', 'header_suffix': ' MD01',
                  'dataframe': pd.DataFrame([{'No': 99}])}], 'BLT', output)
    created = carrega_aux(output, 'BLT')
    _require(created[0]['dataframe'].at[0, 'No'] == 99
             and bool(created[0]['dataframe'].drop(columns='No').isna().all().all()),
             'Novo BLT minimo nao preservou identificador/vazios')
    _round_trip_blt(created, output)
    source.write_text('', encoding='latin-1')
    _require(carrega_aux(source, 'BLT') == [], 'BLT sem blocos incorreto')
    _round_trip_blt([], output)
    source.write_text(text.removesuffix('FIM\n'), encoding='latin-1')
    _assert_blocks(blocks, carrega_aux(source, 'BLT'))
    print('[OK] DMAQ completo/minimo/vazio, variantes DMDG, DCST 1-4, gaps e blocos repetidos/vazios.')


def _check_dynamic_errors(directory: Path) -> None:
    source = directory / 'dynamic_errors.dat'
    output = directory / 'dynamic_protected.dat'
    sentinel = b'original\n'
    output.write_bytes(sentinel)
    for field, value in [('Nb', None), ('Gr', 0), ('Mg', None), ('P', 1.5),
                         ('Q', 'abc'), ('Uni', 0), ('uMt', 'X'), ('uMv', 'x'),
                         ('uMe', 'S'), ('Mt', 0), ('Nbc', -1), ('Xvd', 'inf')]:
        values = {**DYNAMIC_VALUES['DMAQ'], field: value}
        source.write_text('DMAQ DGEI\n' + _record('DMAQ', values) + '\n999999\n',
                          encoding='latin-1')
        _expect_error(lambda: carrega_aux(source, 'DMAQ'), str(source), 'DMAQ', 'linha 2', field)
        _expect_error(lambda: escreve_aux(pd.DataFrame([values]), 'DMAQ', output), field)
        _require(output.read_bytes() == sentinel, 'Erro DMAQ alterou destino')
    for text in ('', '999999\n', 'DMAQ FILE\n', 'DMAQ 80CO\n', 'DMAQ DGEI\n',
                 'DMAQ\n99999\n', 'DMAQ\nFIM\n'):
        source.write_text(text, encoding='latin-1')
        _expect_error(lambda: carrega_aux(source, 'DMAQ'), str(source), 'DMAQ')

    first = _record('MD02', DYNAMIC_VALUES['MD02'])
    second = _record('SECOND', DYNAMIC_VALUES['MD02'])
    malformed = [
        ('DMDG MD04\n', 'nao suportado'), ('DMDG\n', 'nao suportado'),
        ('DMDG MD01 FILE\n', 'nao suportado'), ('DCST 80CO\n', 'nao suportado'),
        ('DRGV MD01\n', 'nao suportado'), ('999999\n', 'sem bloco'),
        ('DMDG MD02\n' + first + '\n999999\n', 'segundo registro'),
        ('DMDG MD02\n' + first + '\n', 'segundo registro'),
        ('DMDG MD02\n' + first + '\nFIM\n', '999999'),
        ('DMDG MD02\n' + first + '\nDCST\n', '999999'),
        ('DMDG MD02\n' + first + '\n' + second + '\n', '999999'),
        ('DCST\n99999\n', '999999'),
        ('DMDG MD02\n' + first + '\n' + '4006' + second[4:] + '\n999999\n', 'No'),
        (_blt_text('MD01', {**DYNAMIC_VALUES['MD01'], 'CorFreq': 'X'}), 'CorFreq'),
        (_blt_text('MD03', {**DYNAMIC_VALUES['MD03'], 'Ra': 'NaN'}), 'Ra'),
        (_blt_text('DCST', {**DYNAMIC_VALUES['DCST'], 'Tipo': 5}), 'Tipo'),
        (_blt_text('DCST', {**DYNAMIC_VALUES['DCST'], 'No': None}), 'No'),
    ]
    for text, token in malformed:
        source.write_text(text, encoding='latin-1')
        _expect_error(lambda: carrega_aux(source, 'BLT'), str(source), 'linha', token)
    source.write_text('DMDG MD02\n' + first + '\n( comentario\n\n'
                      + '4006' + second[4:] + '\n999999\n', encoding='latin-1')
    _expect_error(lambda: carrega_aux(source, 'BLT'), 'linha 5', 'linha 2', 'No')
    for layout, field, value in [('MD01', 'No', 10000), ('MD01', 'CorFreq', 'X'),
                                 ('MD02', 'MVA', 'inf'), ('MD03', "X'q", 1e-300),
                                 ('DCST', 'Tipo', 5)]:
        block = {'cod_exec': 'DCST' if layout == 'DCST' else 'DMDG',
                 'header_suffix': '' if layout == 'DCST' else ' ' + layout,
                 'dataframe': pd.DataFrame([{**DYNAMIC_VALUES[layout], field: value}])}
        valid = {'cod_exec': 'DCST', 'header_suffix': '',
                 'dataframe': pd.DataFrame([DYNAMIC_VALUES['DCST']])}
        _expect_error(lambda: escreve_aux([valid, block], 'BLT', output),
                      str(output), 'bloco BLT 2', field, 'registro 1')
        _require(output.read_bytes() == sentinel, 'Erro em bloco posterior alterou destino BLT')
    for blocks in ([{}], [{'cod_exec': 'DMDG', 'header_suffix': ' MD04',
                           'dataframe': pd.DataFrame()}]):
        _expect_error(lambda: escreve_aux(blocks, 'BLT', output), 'BLT', 'bloco')
        _require(output.read_bytes() == sentinel, 'Estrutura BLT invalida alterou destino')
    print('[OK] Erros DMAQ/BLT com contexto, pares invalidos, variantes/opcoes e destino protegido.')


def _check_dynamic_schema(directory: Path) -> None:
    payload = json.loads(files('pwftoolbox').joinpath('aux_specs.json').read_text(encoding='utf-8'))
    schema = directory / 'dynamic_custom.json'
    source = directory / 'dynamic_custom.blt'
    output = directory / 'dynamic_custom_out.blt'
    fields = payload['file_types']['BLT']['cod_exec']['DCST']['fields']
    fields['P3']['colspec'] = {'start': 29, 'end': 37}
    schema.write_text(json.dumps(payload), encoding='utf-8')
    record = _record('DCST', DYNAMIC_VALUES['DCST'])
    source.write_text('DCST\n' + record[:27] + '  ' + record[27:] + '\n999999\n',
                      encoding='latin-1')
    blocks = carrega_aux(source, 'BLT', schema)
    _require(blocks[0]['dataframe'].at[0, 'P3'] == 0.8, 'BLT json_path ignorado na leitura')
    escreve_aux(blocks, 'BLT', output, schema)
    line = output.read_text(encoding='latin-1').splitlines()[1]
    _require(line[27:29] == '  ' and float(line[29:37]) == 0.8,
             'BLT json_path ignorado na escrita')
    fields['P3']['colspec']['start'] = 25
    schema.write_text(json.dumps(payload), encoding='utf-8')
    _expect_error(lambda: carrega_aux(source, 'BLT', schema), 'Schema', 'P3')
    fields['P3']['colspec']['start'] = 29
    fields['Tipo']['enum'] = ['2']
    schema.write_text(json.dumps(payload), encoding='utf-8')
    _expect_error(lambda: carrega_aux(source, 'BLT', schema), 'Schema', 'Tipo', 'enum')
    print('[OK] Schema BLT customizado, limites por registro e enumeracoes tipadas.')


def _check_dynamic_examples(directory: Path) -> None:
    entrada = ROOT / 'testes' / 'entrada'
    frame = carrega_aux(entrada / 'DMAQ-EPE.STB', 'DMAQ')
    _require(len(frame) == 481, 'DMAQ: quantidade de registros inesperada')
    group = frame.loc[(frame['Nb'] == 13016) & (frame['Gr'] == 10)].iloc[0]
    _require(group['P'] == 67 and group['Q'] == 67 and group['Mg'] == 1315,
             'DMAQ: fatores/modelo do exemplo nao preservados')
    output = directory / 'dmaq_real_out.stb'
    escreve_aux(frame, 'DMAQ', output)
    pd.testing.assert_frame_equal(frame, carrega_aux(output, 'DMAQ'),
                                  check_exact=False, atol=ATOL, rtol=0)
    examples = {
        'USINAS-FUTURAS-EPE.BLT': [('DMDG', ' MD02', 28), ('DMDG', ' MD03', 11), ('DCST', '', 40)],
        'USINAS-EXISTENTES-EPE.blt': [
            ('DMDG', ' MD01', 2), ('DMDG', ' MD03', 105), ('DMDG', ' MD02', 270),
            ('DCST', '', 352), ('DMDG', ' MD02', 13), ('DMDG', ' MD03', 5), ('DCST', '', 18),
        ],
    }
    for filename, expected in examples.items():
        blocks = carrega_aux(entrada / filename, 'BLT')
        actual = [(block['cod_exec'], block['header_suffix'], len(block['dataframe']))
                  for block in blocks]
        _require(actual == expected, f'{filename}: ordem/variantes/quantidades inesperadas')
        _round_trip_blt(blocks, directory / filename)
    print(f'[OK] Round-trip integral: DMAQ=481; BLT futuras=79, existentes=765; atol={ATOL}.')


def main() -> int:
    with TemporaryDirectory(prefix='pwftoolbox_aux_') as temporary:
        directory = Path(temporary)
        _check_synthetic(directory)
        _check_errors(directory)
        _check_custom_schema(directory)
        _check_examples(directory)
        _check_dynamic_synthetic(directory)
        _check_dynamic_errors(directory)
        _check_dynamic_schema(directory)
        _check_dynamic_examples(directory)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
