import pandas as pd

from src.profiler import profile_dataframe, profile_to_display_dataframe


def test_profile_includes_types_examples_nulls_and_categorical_values():
    dataframe = pd.DataFrame(
        {
            "Nome": ["Ana", "Bruno", None],
            "Valor": [10.5, 20.0, 30.0],
            "Data": pd.to_datetime(["2025-01-01", "2025-01-02", "2025-01-03"]),
        }
    )

    profile = profile_dataframe(dataframe)
    by_name = {column["name"]: column for column in profile["columns"]}

    assert profile["row_count"] == 3
    assert by_name["Nome"]["inferred_type"] == "text"
    assert by_name["Nome"]["null_count"] == 1
    assert by_name["Nome"]["top_values"]
    assert by_name["Valor"]["inferred_type"] == "numeric"
    assert by_name["Data"]["inferred_type"] == "datetime"


def test_profile_serialises_mixed_values_for_streamlit_display():
    dataframe = pd.DataFrame(
        {
            "Misto": ["Ana", 25, pd.Timestamp("2025-01-01"), None],
            "Categoria": ["A", "A", "B", None],
        }
    )

    profile = profile_dataframe(dataframe)
    mixed_column = next(column for column in profile["columns"] if column["name"] == "Misto")
    display = profile_to_display_dataframe(profile)

    assert isinstance(mixed_column["examples"], str)
    assert isinstance(mixed_column["top_values"], str)
    assert "Ana" in mixed_column["examples"]
    assert "2025-01-01" in mixed_column["examples"]
    assert display["Exemplos"].map(type).eq(str).all()
    assert display["Principais valores"].map(type).eq(str).all()
