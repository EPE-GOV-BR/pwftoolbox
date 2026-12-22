# -*- coding: utf-8 -*-
"""
Le os arquivos auxiliares BNT1/BNT2 de exemplo e os reescreve sem alterar os dados.

Exemplo mais simples de uso do parser auxiliar: carrega_aux devolve um
DataFrame por arquivo e escreve_aux grava o mesmo conteudo de volta, terminado
por 999999. O BNT1-EPE.dat de exemplo possui linhas desalinhadas (206 e 1066)
e por isso a leitura dele falha com uma mensagem explicativa.

Uso:
    python testes/ler_escreve_aux.py
"""

from __future__ import annotations

from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
JSON_SPECS = ROOT_DIR / "src" / "pwftoolbox" / "aux_specs.json"
ARQUIVOS = {
    "BNT1": ROOT_DIR / "testes" / "entrada" / "BNT1-EPE.dat",
    "BNT2": ROOT_DIR / "testes" / "entrada" / "BNT2-EPE.dat",
    "DMAQ": ROOT_DIR / "testes" / "entrada" / "DMAQ-EPE.STB",
    "BLT": ROOT_DIR / "testes" / "entrada" / "USINAS-EXISTENTES-EPE.blt",
}
SAIDA_DIR = ROOT_DIR / "testes" / "saida"

from pwftoolbox import carrega_aux, escreve_aux


def main():
    SAIDA_DIR.mkdir(parents=True, exist_ok=True)
    for tipo, entrada in ARQUIVOS.items():
        try:
            df = carrega_aux(entrada, tipo, json_path=JSON_SPECS)
        except ValueError as exc:
            print(f"[ERRO] {tipo}: {exc}")
            continue
        print(f"Arquivo {entrada} carregado com sucesso: {len(df)} registros.")

        saida = SAIDA_DIR / f"{entrada.stem}_OUT.dat"
        escreve_aux(df, tipo, aux_path=saida, json_path=JSON_SPECS)
        print(f"Arquivo gerado em {saida}")


if __name__ == "__main__":
    main()
