import json
from pathlib import Path

import pandas as pd
import pytest

from src.schema import SummaryPlan
from src.transformer import execute_plan


TEMPLATE = Path(__file__).parents[1] / "templates" / "resumo_arbitros.json"


def test_referee_template_calculates_summary_and_sorts_total():
    dataframe = pd.DataFrame(
        {
            "Árbitro": ["Ana", "Ana", "Ana", "Ana", "Bruno", "Bruno"],
            "Rubrica": [
                "Kilómetros",
                "Kilómetros",
                "Prémio de jogo",
                "Refeições",
                "Kilómetros",
                "Prémio de jogo",
            ],
            "Valor": [0.70, 0.35, 50.0, 10.0, 1.05, 20.0],
        }
    )
    plan = SummaryPlan.model_validate(json.loads(TEMPLATE.read_text(encoding="utf-8")))

    result = execute_plan(dataframe, plan)

    assert result["Árbitro"].tolist() == ["Ana", "Bruno"]
    ana = result.iloc[0]
    assert ana["Desl"] == 2
    assert ana["€ desl"] == pytest.approx(1.05)
    assert ana["KMs"] == pytest.approx(3)
    assert ana["nºpremios"] == 1
    assert ana["€ premios"] == pytest.approx(50)
    assert ana["refeições"] == pytest.approx(10)
    assert ana["€"] == pytest.approx(61.05)


def test_referee_template_ignores_rubric_spaces_and_column_order():
    dataframe = pd.DataFrame(
        {
            "Valor": [0.70, 50.0, 10.0],
            "Rubrica": ["  Kilómetros  ", "Prémio   de jogo", " Refeições "],
            "Árbitro": ["Ana", "Ana", "Ana"],
        }
    )
    plan = SummaryPlan.model_validate(json.loads(TEMPLATE.read_text(encoding="utf-8")))

    result = execute_plan(dataframe, plan)

    assert result["Desl"].iloc[0] == 1
    assert result["€ desl"].iloc[0] == pytest.approx(0.70)
    assert result["KMs"].iloc[0] == pytest.approx(2)
    assert result["€ premios"].iloc[0] == pytest.approx(50)
    assert result["refeições"].iloc[0] == pytest.approx(10)
    assert result["€"].iloc[0] == pytest.approx(60.70)
