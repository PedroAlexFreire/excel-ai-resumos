"""Leitura de ficheiros Excel, incluindo livros .xls legados."""

from __future__ import annotations

from pathlib import Path
from typing import BinaryIO

import pandas as pd


class ExcelLoadError(ValueError):
    """Erro legível para apresentar na interface."""


ExcelSource = str | Path | BinaryIO


def _filename(source: ExcelSource, filename: str | None) -> str:
    if filename:
        return filename
    if isinstance(source, (str, Path)):
        return str(source)
    return getattr(source, "name", "")


def _engine_for(source: ExcelSource, filename: str | None = None) -> str:
    suffix = Path(_filename(source, filename)).suffix.lower()
    if suffix == ".xlsx":
        return "openpyxl"
    if suffix == ".xls":
        return "xlrd"
    raise ExcelLoadError("Formato não suportado. Carregue um ficheiro .xlsx ou .xls.")


def list_sheets(source: ExcelSource, filename: str | None = None) -> list[str]:
    """Devolve os nomes das folhas de um livro Excel."""

    try:
        with pd.ExcelFile(source, engine=_engine_for(source, filename)) as workbook:
            return workbook.sheet_names
    except ExcelLoadError:
        raise
    except Exception as exc:
        raise ExcelLoadError(f"Não foi possível abrir o ficheiro Excel: {exc}") from exc


def load_sheet(
    source: ExcelSource,
    sheet_name: str,
    filename: str | None = None,
) -> pd.DataFrame:
    """Carrega uma folha e remove linhas/colunas totalmente vazias."""

    try:
        dataframe = pd.read_excel(
            source,
            sheet_name=sheet_name,
            engine=_engine_for(source, filename),
        )
    except ExcelLoadError:
        raise
    except Exception as exc:
        raise ExcelLoadError(f"Não foi possível ler a folha '{sheet_name}': {exc}") from exc

    dataframe = dataframe.dropna(axis=0, how="all").dropna(axis=1, how="all")
    dataframe.columns = [str(column).strip() for column in dataframe.columns]
    return dataframe
