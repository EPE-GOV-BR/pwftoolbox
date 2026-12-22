"""Leitura e escrita dos auxiliares BNT1/BNT2, DMAQ e BLT."""

import json
import math
from os import PathLike
from pathlib import Path
from typing import Literal, TypedDict, overload

import pandas as pd

from .parser_pwf import (
    _build_field_spec,
    _campo_espacos,
    _campo_larguras,
    _coerce_series_to_schema,
    _format_segment,
    _is_blank,
    _parse_field_value,
    _serialize_field_value,
)

DEFAULT_AUX_SPECS_FILENAME = 'aux_specs.json'
_LIMITS = {
    'minimum': ('>=', lambda value, limit: value >= limit),
    'maximum': ('<=', lambda value, limit: value <= limit),
}


class AuxBlock(TypedDict):
    cod_exec: str
    header_suffix: str
    dataframe: pd.DataFrame


def _load_aux_layout(tipo, json_path):
    if tipo not in ('BNT1', 'BNT2', 'DMAQ', 'BLT'):
        raise ValueError(
            f"Tipo auxiliar invalido: {tipo!r}; esperado BNT1, BNT2, DMAQ ou BLT."
        )
    path = Path(json_path) if json_path is not None else Path(__file__).with_name(
        DEFAULT_AUX_SPECS_FILENAME
    )
    with path.open(encoding='utf-8') as stream:
        payload = json.load(stream)
    layouts = payload.get('file_types') if isinstance(payload, dict) else None
    if not isinstance(layouts, dict) or not isinstance(layouts.get(tipo), dict):
        raise ValueError(f"Schema auxiliar {path}: file_types.{tipo} ausente/invalido.")
    return layouts[tipo]


def _build_aux_spec(tipo, fields):
    if not isinstance(fields, dict) or not fields:
        raise ValueError(f"Schema auxiliar: {tipo}.fields deve ser objeto nao vazio.")

    previous_end = 0
    for name, field in fields.items():
        if not isinstance(field, dict):
            raise ValueError(f"Schema auxiliar: campo {tipo}.{name} invalido.")
        columns = field.get('colspec')
        if not isinstance(columns, dict):
            raise ValueError(f"Schema auxiliar: colspec de {tipo}.{name} invalido.")
        start, end = columns.get('start'), columns.get('end')
        if (type(start) is not int or type(end) is not int
                or start < previous_end or end <= start):
            raise ValueError(f"Schema auxiliar: colunas invalidas/sobrepostas em {tipo}.{name}.")
        previous_end = end
        for key in _LIMITS:
            if key in field:
                limit = field[key]
                if (field.get('type') not in ('int', 'float')
                        or type(limit) not in (int, float) or not math.isfinite(limit)):
                    raise ValueError(f"Schema auxiliar: {tipo}.{name}.{key} invalido.")
        if 'enum' in field:
            choices = field['enum']
            logical_type = field.get('type', 'str')
            if logical_type not in ('str', 'int', 'float'):
                raise ValueError(f"Schema auxiliar: {tipo}.{name}.type invalido.")
            valid_types = {'str': (str,), 'int': (int,), 'float': (int, float)}.get(
                logical_type, ()
            )
            if (not isinstance(choices, list) or not choices
                    or any(
                        type(choice) not in valid_types
                        or (logical_type == 'float' and not math.isfinite(choice))
                        for choice in choices
                    )):
                raise ValueError(f"Schema auxiliar: {tipo}.{name}.enum invalido.")

    spec = _build_field_spec(tipo, fields)
    for name, field in fields.items():
        spec['field_meta'][name].update(
            {key: field[key] for key in (*_LIMITS, 'enum') if key in field}
        )
    return spec


def _load_aux_spec(tipo, json_path):
    layout = _load_aux_layout(tipo, json_path)
    spec = _build_aux_spec(tipo, layout.get('fields'))
    required_names = (
        {'Nb', 'Gr', 'Mg'} if tipo == 'DMAQ' else
        {'Nb', 'Gr', 'Nome', 'Umn', 'Umx', 'Pmin', 'Pmax'} if tipo == 'BNT1' else
        {'Nb', 'Gr', 'Nome', 'MVA'}
    )
    if not required_names.issubset(spec['names']):
        raise ValueError(
            f"Schema auxiliar: campos ausentes em {tipo}: "
            f"{required_names - set(spec['names'])}."
        )
    if tipo == 'DMAQ':
        suffix = layout.get('header_suffix')
        if suffix not in ('', ' DGEI'):
            raise ValueError("Schema auxiliar: DMAQ.header_suffix deve ser '' ou ' DGEI'.")
        spec['header_suffix'] = suffix
    return spec


def _load_blt_specs(json_path):
    layout = _load_aux_layout('BLT', json_path)
    blocks = layout.get('cod_exec')
    if not isinstance(blocks, dict) or set(blocks) != {'DMDG', 'DCST'}:
        raise ValueError("Schema auxiliar: BLT.cod_exec deve conter DMDG e DCST.")
    dmdg, dcst = blocks['DMDG'], blocks['DCST']
    if not isinstance(dmdg, dict) or not isinstance(dcst, dict):
        raise ValueError("Schema auxiliar: blocos BLT invalidos.")
    variants = dmdg.get('variants')
    if not isinstance(variants, dict) or set(variants) != {'MD01', 'MD02', 'MD03'}:
        raise ValueError("Schema auxiliar: DMDG.variants deve conter MD01, MD02 e MD03.")
    specs = {}
    for code, variant, block in [
        *[('DMDG', variant, block) for variant, block in variants.items()],
        ('DCST', '', dcst),
    ]:
        name = f'{code} {variant}'.strip()
        if not isinstance(block, dict):
            raise ValueError(f"Schema auxiliar: bloco {name} invalido.")
        suffix = ' ' + variant if variant else ''
        if block.get('header_suffix') != suffix:
            raise ValueError(f"Schema auxiliar: {name}.header_suffix invalido.")
        first = _build_aux_spec(name, block.get('fields'))
        if ('No' not in first['names']
                or first['field_meta']['No']['logical_type'] != 'int'
                or first['field_meta']['No']['nullable']):
            raise ValueError(f"Schema auxiliar: {name}.No deve ser inteiro obrigatorio.")
        records = [first]
        names = list(first['names'])
        metadata = dict(first['field_meta'])
        if variant in ('MD02', 'MD03'):
            second = _build_aux_spec(name + ' complemento', block.get('continuation_fields'))
            if ('No' not in second['names']
                    or set(first['names']) & set(second['names']) != {'No'}
                    or any(first['field_meta']['No'][key] != second['field_meta']['No'][key]
                           for key in ('logical_type', 'nullable', 'implicit_scale'))):
                raise ValueError(f"Schema auxiliar: identificador/campos do complemento {name} invalidos.")
            records.append(second)
            names.extend(field for field in second['names'] if field != 'No')
            metadata.update({field: meta for field, meta in second['field_meta'].items()
                             if field != 'No'})
        elif 'continuation_fields' in block:
            raise ValueError(f"Schema auxiliar: {name} nao admite complemento.")
        specs[(code, suffix)] = {
            'records': records,
            'frame_spec': {'names': tuple(names), 'field_meta': metadata},
        }
    return specs


def _validate_record(values, tipo, spec, context, *, parse_tokens):
    parsed = {}
    for name in spec['names']:
        meta = spec['field_meta'][name]
        value = values.get(name)
        try:
            if _is_blank(value):
                if not meta['nullable']:
                    raise ValueError("campo obrigatorio vazio.")
                parsed[name] = pd.NA
                continue
            logical_type = meta['logical_type']
            if parse_tokens:
                value = _parse_field_value(value, meta)
            elif logical_type == 'int':
                integer = int(value)
                if not isinstance(value, str) and integer != value:
                    raise ValueError(f"valor fracionario {value!r} em campo inteiro.")
                value = integer
            elif logical_type == 'float':
                value = float(value)
            else:
                value = str(value).strip()

            if isinstance(value, str):
                if '\n' in value or '\r' in value:
                    raise ValueError("texto contem quebra de linha.")
            else:
                if not math.isfinite(value):
                    raise ValueError(f"numero nao finito: {value!r}.")
                for key, (operator, check) in _LIMITS.items():
                    if key in meta and not check(value, meta[key]):
                        raise ValueError(f"valor {value!r} deve ser {operator} {meta[key]}.")
            if 'enum' in meta and value not in meta['enum']:
                raise ValueError(f"valor {value!r} deve pertencer a {meta['enum']!r}.")
            parsed[name] = value
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValueError(f"{context}, campo {tipo}.{name}: {exc}") from exc

    if tipo == 'BNT1':
        # Os zeros sao usados apenas na comparacao, sem preencher o DataFrame.
        umn = 0 if _is_blank(parsed['Umn']) else parsed['Umn']
        umx = 0 if _is_blank(parsed['Umx']) else parsed['Umx']
        if umx < umn:
            raise ValueError(f"{context}, campo {tipo}.Umx: deve ser >= Umn ({umn}).")
        pmin, pmax = parsed['Pmin'], parsed['Pmax']
        if not _is_blank(pmin) and not _is_blank(pmax) and pmax < pmin:
            raise ValueError(f"{context}, campo {tipo}.Pmax: deve ser >= Pmin ({pmin}).")
    return parsed


def _typed_frame(records, spec):
    frame = pd.DataFrame(records, columns=spec['names'])
    for name in spec['names']:
        frame[name] = _coerce_series_to_schema(frame[name], spec['field_meta'][name])
    return frame


@overload
def carrega_aux(
    path: str | PathLike[str],
    tipo: Literal['BNT1', 'BNT2', 'DMAQ'],
    json_path: str | PathLike[str] | None = None,
) -> pd.DataFrame: ...


@overload
def carrega_aux(
    path: str | PathLike[str],
    tipo: Literal['BLT'],
    json_path: str | PathLike[str] | None = None,
) -> list[AuxBlock]: ...


@overload
def carrega_aux(
    path: str | PathLike[str],
    tipo: str,
    json_path: str | PathLike[str] | None = None,
) -> pd.DataFrame | list[AuxBlock]: ...


def carrega_aux(
    path: str | PathLike[str],
    tipo: str,
    json_path: str | PathLike[str] | None = None,
) -> pd.DataFrame | list[AuxBlock]:
    """Le BNT1/BNT2, DMAQ (DataFrame) ou BLT (lista ordenada de blocos).

    BLT suporta DMDG MD01/MD02/MD03 e DCST, com 999999 por bloco.
    MD02/MD03 unem dois registros fisicos por modelo, validando o No repetido.
    DMAQ exige abertura DMAQ, com DGEI opcional, e termina em 999999.
    BNT1/BNT2 nao possuem cabecalho e terminam em 999999.
    Retorna DataFrames com tipos nulaveis, inclusive sem registros.
    Usa aux_specs.json por padrao. Comentarios iniciados por '(' e linhas vazias
    sao ignorados. Defaults do ANAT0 nao substituem campos vazios.
    Dados invalidos e ausencia do terminador geram ValueError com contexto;
    erros de I/O e de schema se propagam.
    """
    if tipo == 'BLT':
        return _read_blt(path, _load_blt_specs(json_path))
    spec = _load_aux_spec(tipo, json_path)
    records = []
    number = 0
    opened = tipo != 'DMAQ'
    with open(path, encoding='latin-1') as stream:
        for number, line in enumerate(stream, start=1):
            line = line.rstrip('\r\n')
            marker = line.strip()
            if not marker or line.startswith('('):
                continue
            context = f"Arquivo {path}, tipo {tipo}, linha {number}"
            if not opened:
                if marker.split() not in (['DMAQ'], ['DMAQ', 'DGEI']):
                    raise ValueError(f"{context}: cabecalho DMAQ/DGEI ausente ou nao suportado.")
                opened = True
                continue
            if marker == '999999':
                return _typed_frame(records, spec)
            if marker in ('FIM', '99999'):
                raise ValueError(f"{context}: terminador 999999 ausente/invalido.")
            values = {
                name: line[start:end]
                for name, (start, end) in zip(spec['names'], spec['colspecs'])
            }
            records.append(_validate_record(values, tipo, spec, context, parse_tokens=True))
    raise ValueError(
        f"Arquivo {path}, tipo {tipo}, linha {number}: terminador 999999 ausente no fim do arquivo."
    )


def _read_blt(path, specs) -> list[AuxBlock]:
    blocks: list[AuxBlock] = []
    active = None
    records = []
    pending = None
    pending_line = 0
    number = 0
    with open(path, encoding='latin-1') as stream:
        for number, line in enumerate(stream, start=1):
            line = line.rstrip('\r\n')
            marker = line.strip()
            if not marker or line.startswith('('):
                continue
            name = ''.join(active) if active is not None else 'BLT'
            context = f"Arquivo {path}, bloco {name}, linha {number}"
            if marker == '999999':
                if active is None:
                    raise ValueError(f"{context}: terminador 999999 sem bloco aberto.")
                if pending is not None:
                    raise ValueError(
                        f"{context}: segundo registro ausente para No {pending['No']} "
                        f"(primeiro na linha {pending_line})."
                    )
                blocks.append({
                    'cod_exec': active[0],
                    'header_suffix': active[1],
                    'dataframe': _typed_frame(records, specs[active]['frame_spec']),
                })
                active = None
                records = []
                continue
            tokens = marker.split()
            if tokens[0] in ('DMDG', 'DCST', 'FIM'):
                if active is not None:
                    raise ValueError(f"{context}: terminador 999999 ausente.")
                if marker == 'FIM':
                    return blocks
                key = (tokens[0], ' ' + ' '.join(tokens[1:]) if len(tokens) > 1 else '')
                if key not in specs:
                    raise ValueError(f"{context}: cabecalho/opcao nao suportado: {marker!r}.")
                active = key
                continue
            if active is None:
                raise ValueError(f"{context}: cabecalho/codigo nao suportado: {marker!r}.")
            if marker == '99999':
                raise ValueError(f"{context}: terminador 999999 ausente/invalido.")
            physical_specs = specs[active]['records']
            spec = physical_specs[1] if pending is not None else physical_specs[0]
            values = {
                field: line[start:end]
                for field, (start, end) in zip(spec['names'], spec['colspecs'])
            }
            parsed = _validate_record(values, name, spec, context, parse_tokens=True)
            if pending is not None:
                if parsed['No'] != pending['No']:
                    raise ValueError(
                        f"{context}, campo {name}.No: {parsed['No']} difere do primeiro "
                        f"registro {pending['No']} na linha {pending_line}."
                    )
                records.append({**pending, **parsed})
                pending = None
            elif len(physical_specs) == 2:
                pending = parsed
                pending_line = number
            else:
                records.append(parsed)
    if active is not None:
        detail = f" segundo registro ausente para No {pending['No']}." if pending is not None else ''
        raise ValueError(
            f"Arquivo {path}, bloco {''.join(active)}, linha {number}: "
            f"terminador 999999 ausente no fim do arquivo.{detail}"
        )
    return blocks


def escreve_aux(
    dataframe: pd.DataFrame | list[AuxBlock],
    tipo: str,
    aux_path: str | PathLike[str] = 'output.dat',
    json_path: str | PathLike[str] | None = None,
) -> None:
    """Escreve BNT1/BNT2 ou DMAQ (DataFrame), ou BLT (lista de blocos).

    BLT preserva a ordem/repeticoes dos blocos e termina com FIM.
    DMAQ usa o cabecalho canonico definido no schema. Cada bloco termina
    com 999999. Comentarios e texto fora dos campos nao sao reproduzidos.
    Valida tipos e restricoes antes de abrir o destino, sem modificar o argumento.
    Colunas opcionais ausentes sao escritas em branco; obrigatorias geram erro.
    Floats usam a formatacao de largura fixa do PWF e podem ser arredondados.
    Os tokens serializados tambem sao validados contra as restricoes do tipo.
    """
    if tipo == 'BLT':
        specs = _load_blt_specs(json_path)
        if not isinstance(dataframe, list):
            raise TypeError("escreve_aux BLT requer uma lista de blocos.")
        lines = []
        for position, block in enumerate(dataframe, start=1):
            context = f"Arquivo {aux_path}, bloco BLT {position}"
            if (not isinstance(block, dict)
                    or not isinstance(block.get('cod_exec'), str)
                    or not isinstance(block.get('header_suffix'), str)
                    or not isinstance(block.get('dataframe'), pd.DataFrame)):
                raise ValueError(f"{context}: requer cod_exec, header_suffix e dataframe validos.")
            key = (block['cod_exec'], block['header_suffix'])
            if key not in specs:
                raise ValueError(f"{context}: cabecalho/opcao nao suportado: {key!r}.")
            name = ''.join(key)
            lines.append(name)
            physical_lines = [
                _serialize_frame(
                    block['dataframe'], name, spec, aux_path,
                    context_prefix=f"{context} ({name})",
                )
                for spec in specs[key]['records']
            ]
            for record_lines in zip(*physical_lines):
                lines.extend(record_lines)
            lines.append('999999')
        lines.append('FIM')
    else:
        spec = _load_aux_spec(tipo, json_path)
        lines = _serialize_frame(dataframe, tipo, spec, aux_path)
        if tipo == 'DMAQ':
            lines.insert(0, 'DMAQ' + spec['header_suffix'])
        lines.append('999999')
    with open(aux_path, 'w', encoding='latin-1') as stream:
        stream.write('\n'.join(lines) + '\n')


def _serialize_frame(dataframe, tipo, spec, aux_path, *, context_prefix=None):
    prefix = context_prefix or f"Arquivo {aux_path}, tipo {tipo}"
    if not isinstance(dataframe, pd.DataFrame):
        raise TypeError("escreve_aux requer um pandas DataFrame.")
    if not dataframe.columns.is_unique:
        raise ValueError(f"{prefix}: DataFrame contem colunas duplicadas.")
    for name in spec['names']:
        if not spec['field_meta'][name]['nullable'] and name not in dataframe.columns:
            raise ValueError(f"{prefix}, campo {name}: coluna obrigatoria ausente.")
    frame = dataframe.reindex(columns=spec['names'])
    lengths = {tipo: _campo_larguras(spec['colspecs'])}
    gaps = {tipo: _campo_espacos(spec['colspecs'])}
    lines = []
    for position, (index, row) in enumerate(frame.iterrows(), start=1):
        context = f"{prefix}, registro {position} (indice {index!r})"
        values = _validate_record(row.to_dict(), tipo, spec, context, parse_tokens=False)
        tokens = {}
        for name, width in zip(spec['names'], lengths[tipo]):
            try:
                token = _serialize_field_value(
                    values[name], spec['field_meta'][name], width,
                    cod_exec=tipo, field_name=name, row_index=index,
                )
                if len(token) > width:
                    raise ValueError(f"valor {token!r} nao cabe na largura {width}.")
                token.encode('latin-1')
                tokens[name] = token
            except (ValueError, TypeError, OverflowError) as exc:
                raise ValueError(f"{context}, campo {tipo}.{name}: {exc}") from exc
        _validate_record(tokens, tipo, spec, context + ', apos serializacao', parse_tokens=True)
        lines.append(' ' * spec['colspecs'][0][0] + _format_segment(
            list(tokens.values()), tipo, 0, len(tokens), lengths, gaps,
            field_names=spec['names'], row_index=index,
        ))

    return lines
