"""Interface Streamlit da aplicação Excel AI Resumos."""

from __future__ import annotations

import json
import os
import warnings
from io import BytesIO
from pathlib import Path

import pandas as pd
import streamlit as st
from pydantic import ValidationError

from src.ai_planner import MissingAPIKeyError, PlannerError, generate_plan
from src.excel_loader import ExcelLoadError, list_sheets, load_sheet
from src.exporter import export_to_excel
from src.profiler import profile_dataframe, profile_to_display_dataframe
from src.schema import SummaryPlan
from src.transformer import PlanExecutionError, PlanExecutionWarning, execute_plan
from src.utils import dataframe_records, format_plan_json, normalise_text, read_template


ROOT = Path(__file__).parent
REFEREE_TEMPLATE_NAME = "Resumo de despesas por árbitro"
REFEREE_REQUIRED_COLUMNS = ("Árbitro", "Rubrica", "Valor")
REFEREE_RUBRICS = {
    "Kilómetros": "Desl, € desl e KMs",
    "Prémio de jogo": "nºpremios e € premios",
    "Refeições": "refeições",
}


def _load_book(uploaded_file, sheet_name: str) -> pd.DataFrame:
    return load_sheet(BytesIO(uploaded_file.getvalue()), sheet_name, uploaded_file.name)


def _set_plan_editor(value: str) -> None:
    st.session_state["plan_editor"] = value


def _setting(name: str) -> str | None:
    """Lê variáveis locais ou Secrets do Streamlit Cloud, sem as expor na página."""

    value = os.getenv(name)
    if value:
        return value
    try:
        secret = st.secrets.get(name)
    except Exception:
        return None
    return str(secret).strip() if secret else None


def _referee_plan(sheet_name: str) -> SummaryPlan:
    payload = json.loads(read_template(ROOT))
    payload["input_sheet"] = sheet_name
    return SummaryPlan.model_validate(payload)


def _missing_referee_columns(dataframe: pd.DataFrame) -> list[str]:
    return [column for column in REFEREE_REQUIRED_COLUMNS if column not in dataframe.columns]


def _referee_sheet_error(missing_columns: list[str]) -> str:
    missing = ", ".join(missing_columns)
    return (
        "Esta folha não parece conter pagamentos de árbitros. "
        f"Falta(m) a(s) coluna(s): {missing}. Escolha outra folha ou use o modo avançado."
    )


def _missing_referee_rubrics(dataframe: pd.DataFrame) -> list[str]:
    values = set(dataframe["Rubrica"].dropna().map(normalise_text))
    return [rubric for rubric in REFEREE_RUBRICS if normalise_text(rubric) not in values]


def _referee_rubric_messages(dataframe: pd.DataFrame) -> list[str]:
    messages = []
    for rubric in _missing_referee_rubrics(dataframe):
        messages.append(
            f"Não foram encontradas linhas com Rubrica = {rubric}. "
            f"As colunas {REFEREE_RUBRICS[rubric]} ficarão a zero."
        )
    return messages


def _is_referee_plan(plan: SummaryPlan) -> bool:
    rubric_conditions = {
        normalise_text(calculation.condition.equals)
        for calculation in plan.calculations
        if calculation.condition
        and calculation.condition.column == "Rubrica"
        and isinstance(calculation.condition.equals, str)
    }
    expected = {normalise_text(rubric) for rubric in REFEREE_RUBRICS}
    return "Árbitro" in plan.group_by and expected.issubset(rubric_conditions)


def _show_result(dataframe: pd.DataFrame, plan: SummaryPlan, is_referee_plan: bool) -> None:
    if is_referee_plan:
        missing_columns = _missing_referee_columns(dataframe)
        if missing_columns:
            st.error(_referee_sheet_error(missing_columns))
            return
        for message in _referee_rubric_messages(dataframe):
            st.warning(message)

    try:
        with warnings.catch_warnings(record=True) as caught_warnings:
            warnings.simplefilter("always", PlanExecutionWarning)
            result = execute_plan(dataframe, plan)
    except PlanExecutionError as exc:
        st.error("Não foi possível gerar o resumo. Confirme a folha e os dados escolhidos.")
        with st.expander("Ver detalhes para corrigir o plano"):
            st.code(str(exc))
        return

    if caught_warnings and not is_referee_plan:
        st.warning("Uma ou mais condições do plano não encontraram linhas. O resumo foi criado com os dados disponíveis.")

    st.success("Resumo criado com sucesso.")
    st.subheader("4. Resumo gerado")
    st.dataframe(result, use_container_width=True, hide_index=True)
    try:
        excel_bytes = export_to_excel(result, plan)
    except Exception:
        st.error("O resumo foi criado, mas não foi possível preparar o ficheiro Excel para descarregar.")
        return

    st.subheader("5. Descarregar Excel")
    st.download_button(
        "Descarregar Excel final",
        data=excel_bytes,
        file_name=f"{plan.output_sheet}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
        use_container_width=True,
    )


def _render_simple_mode(dataframe: pd.DataFrame, selected_sheet: str) -> None:
    st.subheader("3. Escolher tipo de resumo")
    st.markdown(f"**{REFEREE_TEMPLATE_NAME}**")
    st.write("Calcula Desl, € desl, KMs, nºpremios, € premios, refeições e o total €.")

    missing_columns = _missing_referee_columns(dataframe)
    if missing_columns:
        st.warning(_referee_sheet_error(missing_columns))
        return

    if st.button(f"Usar template “{REFEREE_TEMPLATE_NAME}”", use_container_width=True, key="use_referee_template"):
        st.session_state["simple_template_selected"] = True
        st.success("Template selecionado. Pode agora gerar o resumo.")

    if not st.session_state.get("simple_template_selected"):
        st.info("Selecione o template para avançar.")
        return

    st.subheader("4. Gerar resumo")
    if st.button("Gerar resumo de despesas por árbitro", type="primary", use_container_width=True):
        _show_result(dataframe, _referee_plan(selected_sheet), is_referee_plan=True)


def _render_advanced_mode(dataframe: pd.DataFrame, selected_sheet: str) -> None:
    st.subheader("Pré-visualização")
    st.dataframe(dataframe.head(100), use_container_width=True, hide_index=True)

    profile = profile_dataframe(dataframe)
    with st.expander("Perfil das colunas", expanded=False):
        st.caption(f"{profile['row_count']} linhas · {profile['column_count']} colunas")
        st.dataframe(profile_to_display_dataframe(profile), use_container_width=True, hide_index=True)

    st.subheader("Criar ou editar um resumo")
    if st.button(f"Usar template “{REFEREE_TEMPLATE_NAME}”", use_container_width=True, key="advanced_referee_template"):
        _set_plan_editor(format_plan_json(_referee_plan(selected_sheet)))
        st.success("Template carregado no editor.")

    request = st.text_area(
        "Descreva o resumo que pretende",
        placeholder="Ex.: Agrupa por Árbitro e soma Valor quando Rubrica é Prémio de jogo.",
        key="natural_language_request",
    )
    api_key = _setting("OPENAI_API_KEY")
    if not api_key:
        st.info("A geração por IA não está configurada. Pode usar o template ou editar o plano abaixo.")
    elif st.button("Gerar plano com IA", use_container_width=True):
        if not request.strip():
            st.warning("Escreva primeiro o pedido que pretende transformar num resumo.")
        else:
            try:
                plan = generate_plan(
                    request=request,
                    sheet_name=selected_sheet,
                    columns=list(map(str, dataframe.columns)),
                    profile=profile,
                    sample_rows=dataframe_records(dataframe),
                    api_key=api_key,
                    model=_setting("OPENAI_MODEL"),
                )
                _set_plan_editor(format_plan_json(plan))
                st.success("Plano criado. Reveja-o antes de executar.")
            except MissingAPIKeyError:
                st.info("A geração por IA não está configurada neste ambiente.")
            except PlannerError:
                st.error("Não foi possível gerar o plano com IA. Tente novamente ou use o template.")

    if "plan_editor" not in st.session_state:
        _set_plan_editor(format_plan_json(_referee_plan(selected_sheet)))

    with st.expander("Editor avançado do plano JSON", expanded=False):
        st.caption("Use este editor apenas se precisar de personalizar cálculos, filtros ou ordenação.")
        st.text_area("Plano", height=440, key="plan_editor", label_visibility="collapsed")

    st.subheader("Executar resumo")
    if st.button("Executar resumo", type="primary", use_container_width=True, key="execute_advanced"):
        try:
            plan = SummaryPlan.model_validate_json(st.session_state["plan_editor"])
        except (json.JSONDecodeError, ValidationError):
            st.error("O plano avançado tem uma configuração inválida. Reveja o JSON antes de executar.")
            return

        _show_result(dataframe, plan, is_referee_plan=_is_referee_plan(plan))


def main() -> None:
    st.set_page_config(page_title="Excel AI Resumos", page_icon="📊", layout="wide")
    st.title("Excel AI Resumos")
    st.write("Crie um resumo Excel em poucos passos, sem fórmulas nem programação.")
    st.info(
        "**Como funciona:** 1. Carregue o Excel · 2. Escolha a folha · "
        "3. Escolha o resumo · 4. Gere o resultado · 5. Descarregue o novo Excel"
    )

    mode = st.radio(
        "Modo de utilização",
        ["Simples", "Avançado"],
        horizontal=True,
        help="O modo simples é recomendado para criar o resumo de despesas por árbitro.",
    )
    if mode == "Simples":
        st.caption("Modo simples: basta escolher a folha, selecionar o template e gerar o resumo.")
    else:
        st.caption("Modo avançado: permite ver os dados, gerar um plano com IA e editar o JSON.")

    st.subheader("1. Carregar Excel")
    uploaded_file = st.file_uploader("Selecione um ficheiro Excel", type=["xlsx", "xls"])
    if uploaded_file is None:
        st.info("Carregue um ficheiro .xlsx ou .xls para começar.")
        return

    try:
        sheets = list_sheets(BytesIO(uploaded_file.getvalue()), uploaded_file.name)
    except ExcelLoadError:
        st.error("Não conseguimos abrir este ficheiro. Confirme que é um Excel .xlsx ou .xls válido.")
        return

    st.subheader("2. Escolher folha")
    selected_sheet = st.selectbox("Escolha a folha com os dados", sheets)
    try:
        dataframe = _load_book(uploaded_file, selected_sheet)
    except ExcelLoadError:
        st.error("Não conseguimos ler esta folha. Escolha outra folha ou confirme o ficheiro.")
        return

    if dataframe.empty:
        st.warning("A folha selecionada não tem dados utilizáveis. Escolha outra folha.")
        return

    if mode == "Simples":
        _render_simple_mode(dataframe, selected_sheet)
    else:
        _render_advanced_mode(dataframe, selected_sheet)


if __name__ == "__main__":
    main()
