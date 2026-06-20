"""Execução determinística e segura de planos com pandas."""

from __future__ import annotations

import ast
import re
import warnings
from typing import Any

import pandas as pd

from .schema import Calculation, Condition, SummaryPlan
from .utils import normalise_text


class PlanExecutionError(ValueError):
    """Indica um plano válido em JSON, mas impossível de executar nos dados."""


class PlanExecutionWarning(UserWarning):
    """Indica uma condição válida que não encontrou linhas."""


def _require_column(df: pd.DataFrame, column: str, context: str) -> None:
    if column not in df.columns:
        available = ", ".join(map(str, df.columns[:20]))
        raise PlanExecutionError(
            f"A coluna '{column}' usada em {context} não existe. "
            f"Colunas disponíveis: {available}."
        )


def _condition_mask(df: pd.DataFrame, condition: Condition, context: str) -> pd.Series:
    _require_column(df, condition.column, context)
    series = df[condition.column]
    operator, value = condition.operator, condition.value

    normalised_series = series.astype("string").str.replace(r"\s+", " ", regex=True).str.strip().str.casefold()
    if operator == "equals" and isinstance(value, str):
        return normalised_series.eq(normalise_text(value)).fillna(False)
    if operator == "equals":
        return series.eq(value).fillna(False)
    if operator == "not_equals" and isinstance(value, str):
        return normalised_series.ne(normalise_text(value)).fillna(False)
    if operator == "not_equals":
        return series.ne(value).fillna(False)
    if operator == "contains":
        return normalised_series.str.contains(normalise_text(value), regex=False, na=False)
    if operator == "in_list" and all(isinstance(item, str) for item in value):
        return normalised_series.isin([normalise_text(item) for item in value]).fillna(False)
    if operator == "in_list":
        return series.isin(value).fillna(False)

    try:
        if operator == "greater_than":
            return series.gt(value).fillna(False)
        if operator == "less_than":
            return series.lt(value).fillna(False)
    except TypeError:
        numeric_series = pd.to_numeric(series, errors="coerce")
        numeric_value = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
        if pd.isna(numeric_value):
            raise PlanExecutionError(
                f"O valor '{value}' não pode ser comparado com a coluna '{condition.column}'."
            )
        if operator == "greater_than":
            return numeric_series.gt(numeric_value).fillna(False)
        return numeric_series.lt(numeric_value).fillna(False)

    raise PlanExecutionError(f"Operador de condição não suportado: {operator}.")


def _warn_if_empty(filtered: pd.DataFrame, context: str) -> None:
    if filtered.empty:
        warnings.warn(
            f"A condição em {context} não encontrou nenhuma linha.",
            PlanExecutionWarning,
            stacklevel=3,
        )


def _filtered_for_calculation(df: pd.DataFrame, calculation: Calculation) -> pd.DataFrame:
    if calculation.condition is None:
        return df
    result = df.loc[_condition_mask(df, calculation.condition, f"calculation '{calculation.output_column}'")]
    _warn_if_empty(result, f"calculation '{calculation.output_column}'")
    return result


def _numeric_source(df: pd.DataFrame, source_column: str, calculation: Calculation) -> pd.Series:
    _require_column(df, source_column, f"calculation '{calculation.output_column}'")
    return pd.to_numeric(df[source_column], errors="coerce")


def _aggregate_scalar(filtered: pd.DataFrame, calculation: Calculation) -> Any:
    operation = calculation.operation
    if operation == "count_rows":
        return int(len(filtered))

    assert calculation.source_column is not None
    if operation == "count_unique":
        _require_column(filtered, calculation.source_column, f"calculation '{calculation.output_column}'")
        return int(filtered[calculation.source_column].nunique(dropna=True))

    values = _numeric_source(filtered, calculation.source_column, calculation)
    if operation == "sum":
        return values.sum()
    if operation == "average":
        return values.mean()
    if operation == "min":
        return values.min()
    if operation == "max":
        return values.max()
    raise PlanExecutionError(f"Operação não suportada: {operation}.")


def _aggregate_grouped(
    filtered: pd.DataFrame,
    group_by: list[str],
    calculation: Calculation,
) -> pd.DataFrame:
    operation = calculation.operation
    if operation == "count_rows":
        series = filtered.groupby(group_by, dropna=False).size()
    elif operation == "count_unique":
        assert calculation.source_column is not None
        _require_column(filtered, calculation.source_column, f"calculation '{calculation.output_column}'")
        series = filtered.groupby(group_by, dropna=False)[calculation.source_column].nunique(dropna=True)
    else:
        assert calculation.source_column is not None
        values = _numeric_source(filtered, calculation.source_column, calculation)
        grouped_values = filtered.loc[:, group_by].copy()
        grouped_values["__value__"] = values
        grouped = grouped_values.groupby(group_by, dropna=False)["__value__"]
        aggregations = {
            "sum": grouped.sum,
            "average": grouped.mean,
            "min": grouped.min,
            "max": grouped.max,
        }
        if operation not in aggregations:
            raise PlanExecutionError(f"Operação não suportada: {operation}.")
        series = aggregations[operation]()

    return series.rename(calculation.output_column).reset_index()


def _add_aggregate(
    result: pd.DataFrame,
    data: pd.DataFrame,
    group_by: list[str],
    calculation: Calculation,
) -> pd.DataFrame:
    filtered = _filtered_for_calculation(data, calculation)
    if not group_by:
        result[calculation.output_column] = _aggregate_scalar(filtered, calculation)
        return result

    values = _aggregate_grouped(filtered, group_by, calculation)
    result = result.merge(values, on=group_by, how="left", sort=False)
    if calculation.operation in {"count_rows", "count_unique", "sum"}:
        result[calculation.output_column] = result[calculation.output_column].fillna(0)
    return result


def _evaluate_formula(
    dataframe: pd.DataFrame,
    formula: str,
    available_calculations: set[str],
) -> pd.Series | float | int:
    """Avalia apenas uma árvore aritmética pequena, sem usar eval."""

    if formula.count("`") % 2:
        raise PlanExecutionError("Fórmula derived tem crases não fechadas.")

    mapping: dict[str, pd.Series] = {}

    def replace_backtick(match: re.Match[str]) -> str:
        column = match.group(1)
        if column not in available_calculations:
            raise PlanExecutionError(
                f"A fórmula referencia '{column}', mas só pode usar colunas já calculadas."
            )
        placeholder = f"__calculation_{len(mapping)}"
        mapping[placeholder] = dataframe[column]
        return placeholder

    expression = re.sub(r"`([^`]+)`", replace_backtick, formula)
    try:
        parsed = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise PlanExecutionError(f"Fórmula derived inválida: {exc.msg}.") from exc

    def visit(node: ast.AST) -> pd.Series | float | int:
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
                raise PlanExecutionError("As fórmulas só permitem números e operadores matemáticos.")
            return node.value
        if isinstance(node, ast.Name):
            if node.id in mapping:
                return mapping[node.id]
            if node.id in available_calculations:
                return dataframe[node.id]
            raise PlanExecutionError(
                f"A fórmula referencia '{node.id}', mas só pode usar colunas já calculadas."
            )
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = visit(node.operand)
            return value if isinstance(node.op, ast.UAdd) else -value
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            try:
                return left / right
            except ZeroDivisionError as exc:
                raise PlanExecutionError("Não é possível dividir por zero numa fórmula derived.") from exc
        raise PlanExecutionError("As fórmulas só permitem +, -, * e /, com parênteses simples.")

    return visit(parsed.body)


def execute_plan(df: pd.DataFrame, plan: SummaryPlan | dict[str, Any]) -> pd.DataFrame:
    """Executa um plano validado exclusivamente com pandas."""

    validated_plan = plan if isinstance(plan, SummaryPlan) else SummaryPlan.model_validate(plan)
    data = df.copy()

    for column in validated_plan.group_by:
        _require_column(data, column, "group_by")

    for index, condition in enumerate(validated_plan.filters, start=1):
        data = data.loc[_condition_mask(data, condition, f"filter {index}")].copy()
        _warn_if_empty(data, f"filter {index}")

    if validated_plan.group_by:
        result = data.loc[:, validated_plan.group_by].drop_duplicates().reset_index(drop=True)
    else:
        result = pd.DataFrame(index=[0])

    calculated: set[str] = set()
    for calculation in validated_plan.calculations:
        if calculation.operation == "derived":
            assert calculation.formula is not None
            result[calculation.output_column] = _evaluate_formula(result, calculation.formula, calculated)
        else:
            result = _add_aggregate(result, data, validated_plan.group_by, calculation)
        calculated.add(calculation.output_column)

    if validated_plan.sort_by:
        columns = [rule.column for rule in validated_plan.sort_by]
        for column in columns:
            if column not in result.columns:
                raise PlanExecutionError(f"Não é possível ordenar por '{column}': a coluna não existe no resultado.")
        result = result.sort_values(
            by=columns,
            ascending=[rule.direction == "asc" for rule in validated_plan.sort_by],
            kind="stable",
            na_position="last",
        ).reset_index(drop=True)

    return result
