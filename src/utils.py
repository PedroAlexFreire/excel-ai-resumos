"""Pequenas utilidades partilhadas pela interface."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd


def normalise_text(value: Any) -> str:
    """Uniformiza espaços e maiúsculas para comparar categorias de Excel."""

    if value is None:
        return ""
    return " ".join(str(value).split()).casefold()


def dataframe_records(dataframe: pd.DataFrame, limit: int = 10) -> list[dict[str, Any]]:
    """Converte um pequeno exemplo de linhas em estruturas JSON seguras."""

    records = dataframe.head(limit).copy()
    records = records.where(pd.notna(records), None)
    return json.loads(records.to_json(orient="records", date_format="iso"))


def format_plan_json(plan: Any) -> str:
    """Apresenta um dict ou modelo Pydantic no editor de JSON."""

    if hasattr(plan, "model_dump"):
        plan = plan.model_dump(mode="json")
    return json.dumps(plan, ensure_ascii=False, indent=2)


def read_template(project_root: Path, template_name: str = "resumo_arbitros.json") -> str:
    return (project_root / "templates" / template_name).read_text(encoding="utf-8")
