"""Conversão opcional de pedidos naturais em planos JSON validados."""

from __future__ import annotations

import json
import os
from typing import Any

from pydantic import ValidationError

from .schema import SummaryPlan


class PlannerError(RuntimeError):
    """Erro recuperável ao pedir um plano à API."""


class MissingAPIKeyError(PlannerError):
    """A app continua utilizável em modo manual sem a chave."""


PLANNER_INSTRUCTIONS = """
És um planeador de transformações de Excel. Converte o pedido do utilizador num
único objeto JSON válido para o schema indicado. Não calcules resultados, não
inventes colunas nem valores e não incluas explicações, markdown ou texto fora
do JSON. Usa apenas colunas fornecidas. As fórmulas derived só podem usar
output_column de cálculos anteriores e apenas +, -, * e /. Para nomes com
espaços, acentos ou símbolos, usa crases na fórmula.
""".strip()


def generate_plan(
    request: str,
    sheet_name: str,
    columns: list[str],
    profile: dict[str, Any],
    sample_rows: list[dict[str, Any]],
    model: str | None = None,
    api_key: str | None = None,
) -> SummaryPlan:
    """Pede à API só a interpretação; os cálculos ficam no transformer."""

    resolved_api_key = api_key or os.getenv("OPENAI_API_KEY")
    if not resolved_api_key:
        raise MissingAPIKeyError("OPENAI_API_KEY não está configurada. Use o modo manual.")

    try:
        from openai import OpenAI
    except ImportError as exc:
        raise PlannerError("A biblioteca openai não está instalada. Execute pip install -r requirements.txt.") from exc

    context = {
        "user_request": request,
        "selected_sheet": sheet_name,
        "columns": columns,
        "profile": profile,
        "sample_rows": sample_rows[:10],
        "required_plan_schema": SummaryPlan.model_json_schema(),
    }
    try:
        client = OpenAI(api_key=resolved_api_key)
        response = client.responses.create(
            model=model or os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
            instructions=PLANNER_INSTRUCTIONS,
            input=json.dumps(context, ensure_ascii=False, default=str),
            text={"format": {"type": "json_object"}},
        )
        payload = json.loads(response.output_text)
        return SummaryPlan.model_validate(payload)
    except (json.JSONDecodeError, ValidationError) as exc:
        raise PlannerError(f"A IA devolveu um plano inválido: {exc}") from exc
    except Exception as exc:
        raise PlannerError(f"Não foi possível gerar o plano com a API: {exc}") from exc
