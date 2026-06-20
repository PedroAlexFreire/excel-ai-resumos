import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from src.schema import SummaryPlan


TEMPLATE = Path(__file__).parents[1] / "templates" / "resumo_arbitros.json"


def test_referee_template_is_a_valid_plan():
    plan = SummaryPlan.model_validate(json.loads(TEMPLATE.read_text(encoding="utf-8")))
    assert plan.group_by == ["Árbitro"]
    assert plan.calculations[-1].operation == "derived"


def test_derived_calculation_requires_formula():
    invalid_plan = {
        "input_sheet": "Dados",
        "output_sheet": "Resumo",
        "calculations": [{"output_column": "Total", "operation": "derived"}],
    }
    with pytest.raises(ValidationError, match="exige formula"):
        SummaryPlan.model_validate(invalid_plan)


def test_condition_rejects_two_operators():
    invalid_plan = {
        "input_sheet": "Dados",
        "output_sheet": "Resumo",
        "calculations": [
            {
                "output_column": "Total",
                "operation": "count_rows",
                "condition": {"column": "Estado", "equals": "Pago", "contains": "Pag"},
            }
        ],
    }
    with pytest.raises(ValidationError, match="exatamente um operador"):
        SummaryPlan.model_validate(invalid_plan)
