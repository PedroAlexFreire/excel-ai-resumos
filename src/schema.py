"""Modelos Pydantic do plano de transformação."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


Operation = Literal[
    "sum",
    "count_rows",
    "count_unique",
    "average",
    "min",
    "max",
    "derived",
]
Direction = Literal["asc", "desc"]


class Condition(BaseModel):
    """Uma condição simples aplicada a uma coluna."""

    model_config = ConfigDict(extra="forbid")

    column: str = Field(min_length=1)
    equals: Any | None = None
    contains: str | None = None
    not_equals: Any | None = None
    greater_than: Any | None = None
    less_than: Any | None = None
    in_list: list[Any] | None = None

    @model_validator(mode="after")
    def exactly_one_operator(self) -> "Condition":
        operators = (
            "equals",
            "contains",
            "not_equals",
            "greater_than",
            "less_than",
            "in_list",
        )
        chosen = [name for name in operators if getattr(self, name) is not None]
        if len(chosen) != 1:
            raise ValueError("Cada condição deve ter exatamente um operador suportado.")
        return self

    @property
    def operator(self) -> str:
        for name in (
            "equals",
            "contains",
            "not_equals",
            "greater_than",
            "less_than",
            "in_list",
        ):
            if getattr(self, name) is not None:
                return name
        raise ValueError("Condição sem operador.")

    @property
    def value(self) -> Any:
        return getattr(self, self.operator)


class Calculation(BaseModel):
    """Uma coluna a calcular no resultado final."""

    model_config = ConfigDict(extra="forbid")

    output_column: str = Field(min_length=1)
    operation: Operation
    source_column: str | None = None
    condition: Condition | None = None
    formula: str | None = None

    @model_validator(mode="after")
    def validate_operation_fields(self) -> "Calculation":
        operations_with_source = {"sum", "count_unique", "average", "min", "max"}

        if self.operation in operations_with_source and not self.source_column:
            raise ValueError(f"A operação '{self.operation}' exige source_column.")
        if self.operation == "count_rows" and self.source_column:
            raise ValueError("A operação 'count_rows' não aceita source_column.")
        if self.operation == "derived":
            if not self.formula or not self.formula.strip():
                raise ValueError("A operação 'derived' exige formula.")
            if self.source_column:
                raise ValueError("A operação 'derived' não aceita source_column.")
        elif self.formula:
            raise ValueError("formula só é permitida na operação 'derived'.")
        return self


class SortRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    column: str = Field(min_length=1)
    direction: Direction = "asc"


class Formatting(BaseModel):
    model_config = ConfigDict(extra="forbid")

    currency_columns: list[str] = Field(default_factory=list)
    integer_columns: list[str] = Field(default_factory=list)
    autofit_columns: bool = True
    freeze_header: bool = True
    bold_header: bool = True


class SummaryPlan(BaseModel):
    """Plano completo, gerado pela IA ou editado manualmente."""

    model_config = ConfigDict(extra="forbid")

    input_sheet: str = Field(min_length=1)
    output_sheet: str = Field(min_length=1)
    group_by: list[str] = Field(default_factory=list)
    filters: list[Condition] = Field(default_factory=list)
    calculations: list[Calculation] = Field(min_length=1)
    sort_by: list[SortRule] = Field(default_factory=list)
    formatting: Formatting = Field(default_factory=Formatting)

    @model_validator(mode="after")
    def validate_unique_names(self) -> "SummaryPlan":
        if len(self.group_by) != len(set(self.group_by)):
            raise ValueError("group_by não pode repetir colunas.")

        outputs = [calculation.output_column for calculation in self.calculations]
        if len(outputs) != len(set(outputs)):
            raise ValueError("Cada calculation deve ter um output_column único.")
        return self
