"""Perfil compacto de DataFrames para orientar a criação de planos."""

from __future__ import annotations

from typing import Any

import pandas as pd
from pandas.api import types as pdt


def _stringify_value(value: Any) -> str:
    """Converte valores de Excel em texto seguro para JSON e PyArrow."""

    if value is None:
        return ""
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if pdt.is_scalar(value) and pd.isna(value):
        return ""
    if hasattr(value, "item"):
        value = value.item()
    return str(value)


def _examples_as_text(values: list[Any]) -> str:
    return " | ".join(_stringify_value(value) for value in values)


def _top_values_as_text(counts: pd.Series) -> str:
    return " | ".join(
        f"{_stringify_value(value)} ({int(count)})" for value, count in counts.items()
    )


def _infer_type(series: pd.Series) -> str:
    non_null = series.dropna()
    if pdt.is_bool_dtype(series):
        return "boolean"
    if pdt.is_datetime64_any_dtype(series):
        return "datetime"
    if pdt.is_numeric_dtype(series):
        return "numeric"
    if not non_null.empty:
        parsed_dates = pd.to_datetime(non_null, errors="coerce")
        if parsed_dates.notna().mean() >= 0.9:
            return "datetime"
        parsed_numbers = pd.to_numeric(non_null, errors="coerce")
        if parsed_numbers.notna().mean() >= 0.9:
            return "numeric"
    return "text"


def profile_dataframe(df: pd.DataFrame) -> dict[str, Any]:
    """Devolve metadados serializáveis e pequenos o suficiente para a IA."""

    columns: list[dict[str, Any]] = []
    for column in df.columns:
        series = df[column]
        non_null = series.dropna()
        inferred_type = _infer_type(series)
        distinct = int(non_null.nunique())
        is_categorical = inferred_type in {"text", "boolean"} and distinct <= max(30, len(df) // 2)

        top_values = ""
        if is_categorical:
            counts = non_null.value_counts(dropna=True).head(10)
            top_values = _top_values_as_text(counts)

        columns.append(
            {
                "name": str(column),
                "inferred_type": inferred_type,
                "examples": _examples_as_text(non_null.head(5).tolist()),
                "null_count": int(series.isna().sum()),
                "unique_count": distinct,
                "top_values": top_values,
            }
        )

    return {"row_count": int(len(df)), "column_count": int(len(df.columns)), "columns": columns}


def profile_to_display_dataframe(profile: dict[str, Any]) -> pd.DataFrame:
    """Cria uma tabela plana e segura para ``st.dataframe``.

    Mesmo que um perfil venha de uma versão anterior com listas ou dicionários,
    as colunas de objeto são convertidas em texto antes de chegarem ao PyArrow.
    """

    display_columns = [
        "name",
        "inferred_type",
        "null_count",
        "unique_count",
        "examples",
        "top_values",
    ]
    table = pd.DataFrame(profile.get("columns", []), columns=display_columns)
    for column in table.select_dtypes(include=["object"]).columns:
        table[column] = table[column].map(lambda value: "" if value is None else str(value))

    return table.rename(
        columns={
            "name": "Nome",
            "inferred_type": "Tipo inferido",
            "null_count": "Nulos",
            "unique_count": "Valores únicos",
            "examples": "Exemplos",
            "top_values": "Principais valores",
        }
    )
