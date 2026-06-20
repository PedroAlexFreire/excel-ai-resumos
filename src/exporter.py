"""Exportação de resultados para um novo ficheiro Excel formatado."""

from __future__ import annotations

from io import BytesIO

import pandas as pd
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from .schema import SummaryPlan


def export_to_excel(dataframe: pd.DataFrame, plan: SummaryPlan) -> bytes:
    """Devolve um .xlsx em memória, pronto para Streamlit descarregar."""

    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        dataframe.to_excel(writer, index=False, sheet_name=plan.output_sheet)
        worksheet = writer.book[plan.output_sheet]

        if plan.formatting.bold_header:
            for cell in worksheet[1]:
                cell.font = Font(bold=True)
        if plan.formatting.freeze_header:
            worksheet.freeze_panes = "A2"
        worksheet.auto_filter.ref = worksheet.dimensions

        headers = {cell.value: cell.column for cell in worksheet[1]}
        for name in plan.formatting.currency_columns:
            if name in headers:
                for row in range(2, worksheet.max_row + 1):
                    worksheet.cell(row=row, column=headers[name]).number_format = '€ #,##0.00'
        for name in plan.formatting.integer_columns:
            if name in headers:
                for row in range(2, worksheet.max_row + 1):
                    worksheet.cell(row=row, column=headers[name]).number_format = "0"

        if plan.formatting.autofit_columns:
            for column_index in range(1, worksheet.max_column + 1):
                letter = get_column_letter(column_index)
                values = (worksheet.cell(row=row, column=column_index).value for row in range(1, worksheet.max_row + 1))
                longest = max((len(str(value)) if value is not None else 0 for value in values), default=0)
                worksheet.column_dimensions[letter].width = min(max(longest + 2, 10), 45)

    return output.getvalue()
