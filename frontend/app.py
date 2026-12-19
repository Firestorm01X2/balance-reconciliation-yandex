
import streamlit as st
import requests
import pandas as pd
import os
import plotly.graph_objects as go

DATABASE_SERVICE_URL = os.environ.get('DATABASE_SERVICE_URL', 'http://database-service:8001')

st.set_page_config(layout="wide")
st.title("⚖️ Сведение материального баланса")


def reset_results():
    st.session_state.result = None
    st.session_state.errors = None


def show_detection(result):
    if result["status"] == "success" and result["has_errors"] is False:
        st.success(result["message"])
    else:
        st.warning(result["message"])


def calculate(operation, payload, source):
    is_balance = operation == "reconcile"
    target = "result" if is_balance else "errors"
    st.session_state[target] = None
    if not payload:
        st.warning("Сначала выберите пример или модель")
        return
    try:
        with st.spinner("Сведение баланса..." if is_balance else "Поиск грубых ошибок..."):
            response = requests.post(f"{DATABASE_SERVICE_URL}/api/{operation}", json=payload, timeout=35)
            result = response.json()
    except requests.RequestException:
        st.error("Не удалось получить ответ от сервиса данных. Повторите расчёт позже.")
        return

    if not response.ok:
        st.error(result.get("detail", "Расчёт прерван"))
        return
    st.session_state[target] = result
    st.session_state[target + "_source"] = source
    if is_balance:
        st.success("Баланс рассчитан. Откройте вкладку «Результаты» или «Графики».")
    else:
        show_detection(result)


if 'data' not in st.session_state:
    st.session_state.data = None
if 'result' not in st.session_state:
    reset_results()
if 'models' not in st.session_state:
    st.session_state.models = []
if 'periods' not in st.session_state:
    st.session_state.periods = []

# 6 вкладок
tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs(["Калькулятор", "Результаты", "Графики", "🏭 Модель завода", "💾 Данные", "🔍 Грубые ошибки"])

# ================================================================
# ВКЛАДКА 1: КАЛЬКУЛЯТОР
# ================================================================
with tab1:
    st.header("Готовые примеры")
    
    col1, col2, col3 = st.columns(3)
    
    with col1:
        if st.button("📊 Пример 1", use_container_width=True, on_click=reset_results):
            try:
                response = requests.get(
                    f"{DATABASE_SERVICE_URL}/api/plant-models",
                    params={"name": "[demo] Excel · Пример 1"}, timeout=10,
                )
                response.raise_for_status()
                model = next(m for m in response.json() if m["version"] == 1)
                st.session_state.data = {key: model[key] for key in ("flows", "nodes", "constraints")}
                st.session_state.example = model["name"]
                st.success("Пример 1 загружен из БД по данным Excel.")
            except (requests.RequestException, StopIteration) as exc:
                st.session_state.data = None
                st.error(f"Пример 1 недоступен. Проверьте Database Service и загрузку seed. {exc}")
    
    with col2:
        if st.button("📊 Пример 2", use_container_width=True, on_click=reset_results):
            st.session_state.example = "Пример 2"
            st.session_state.data = {
                "flows": [
                    {"id": "X1", "name": "Входной поток", "measured_value": 10.005, "tolerance": 0.200},
                    {"id": "X2", "name": "Поток 2", "measured_value": 3.033, "tolerance": 0.121},
                    {"id": "X3", "name": "Поток 3", "measured_value": 6.831, "tolerance": 0.683},
                    {"id": "X4", "name": "Поток 4", "measured_value": 1.985, "tolerance": 0.040},
                    {"id": "X5", "name": "Поток 5", "measured_value": 5.093, "tolerance": 0.102},
                    {"id": "X6", "name": "Поток 6", "measured_value": 4.057, "tolerance": 0.081},
                    {"id": "X7", "name": "Поток 7", "measured_value": 0.991, "tolerance": 0.020},
                    {"id": "X8", "name": "Поток 8", "measured_value": 66.666, "tolerance": 0.667}
                ],
                "nodes": [
                    {"id": "N1", "name": "Узел 1", "equations": [
                        {"flow_id": "X1", "sign": 1}, {"flow_id": "X2", "sign": -1}, {"flow_id": "X3", "sign": -1}
                    ]},
                    {"id": "N2", "name": "Узел 2", "equations": [
                        {"flow_id": "X3", "sign": 1}, {"flow_id": "X4", "sign": -1}, {"flow_id": "X5", "sign": -1}
                    ]},
                    {"id": "N3", "name": "Узел 3", "equations": [
                        {"flow_id": "X5", "sign": 1}, {"flow_id": "X6", "sign": -1}, {"flow_id": "X7", "sign": -1}, {"flow_id": "X8", "sign": -1}
                    ]}
                ],
                "constraints": []
            }
            st.success("✅ Пример 2 загружен")
    
    with col3:
        if st.button("📊 Пример 3", use_container_width=True, on_click=reset_results):
            st.session_state.example = "Пример 3"
            st.session_state.data = {
                "flows": [
                    {"id": "X1", "name": "Входной поток", "measured_value": 10.005, "tolerance": 0.200},
                    {"id": "X2", "name": "Поток 2", "measured_value": 3.033, "tolerance": 0.121},
                    {"id": "X3", "name": "Поток 3", "measured_value": 6.831, "tolerance": 0.683},
                    {"id": "X4", "name": "Поток 4", "measured_value": 1.985, "tolerance": 0.040},
                    {"id": "X5", "name": "Поток 5", "measured_value": 5.093, "tolerance": 0.102},
                    {"id": "X6", "name": "Поток 6", "measured_value": 4.057, "tolerance": 0.081},
                    {"id": "X7", "name": "Поток 7", "measured_value": 0.991, "tolerance": 0.020},
                    {"id": "X8", "name": "Поток 8", "measured_value": 6.666, "tolerance": 0.667}
                ],
                "nodes": [
                    {"id": "N1", "name": "Узел 1", "equations": [
                        {"flow_id": "X1", "sign": 1}, {"flow_id": "X2", "sign": -1}, {"flow_id": "X3", "sign": -1}
                    ]},
                    {"id": "N2", "name": "Узел 2", "equations": [
                        {"flow_id": "X3", "sign": 1}, {"flow_id": "X4", "sign": -1}, {"flow_id": "X5", "sign": -1}
                    ]},
                    {"id": "N3", "name": "Узел 3", "equations": [
                        {"flow_id": "X5", "sign": 1}, {"flow_id": "X6", "sign": -1}, {"flow_id": "X7", "sign": -1}, {"flow_id": "X8", "sign": -1}
                    ]}
                ],
                "constraints": [
                    {"terms": [{"flow_id": "X1", "coefficient": 1}, {"flow_id": "X2", "coefficient": -10}], "rhs": 0}
                ]
            }
            st.success("✅ Пример 3 загружен")
    
    st.markdown("---")
    
    col_btn1, col_btn2 = st.columns(2)
    
    if st.session_state.data:
        st.caption(st.session_state.example)
    with col_btn1:
        if st.button("🧮 Рассчитать баланс", type="primary", use_container_width=True):
            calculate("reconcile", st.session_state.data, st.session_state.get("example"))

    with col_btn2:
        if st.button("🔍 Найти грубые ошибки", use_container_width=True):
            calculate("detect-errors", st.session_state.data, st.session_state.get("example"))

# ================================================================
# ВКЛАДКА 4: МОДЕЛЬ ЗАВОДА
# ================================================================
with tab4:
    st.header("🏭 Модель завода")
    
    if st.button("📥 Загрузить модели из базы данных"):
        try:
            r = requests.get(f"{DATABASE_SERVICE_URL}/api/plant-models", timeout=10)
            r.raise_for_status()
            st.session_state.models = r.json()
            st.success(f"Загружено {len(st.session_state.models)} моделей")
        except requests.RequestException:
            st.error("Не удалось загрузить модели из базы данных.")
    
    if st.session_state.models:
        selected_model = st.selectbox(
            "Выберите модель завода",
            options=st.session_state.models,
            format_func=lambda x: f"{x['name']} (v{x['version']})"
        )
        
        if selected_model:
            st.subheader(f"📄 {selected_model['name']}")
            st.write(f"**Описание:** {selected_model.get('description', 'Нет описания')}")
            
            with st.expander("📊 Потоки"):
                st.json(selected_model['flows'])
            with st.expander("🔗 Узлы"):
                st.json(selected_model['nodes'])
            
            if st.button("📋 Использовать эту модель", on_click=reset_results):
                st.session_state.example = selected_model["name"]
                st.session_state.data = {
                    "flows": selected_model['flows'],
                    "nodes": selected_model['nodes'],
                    "constraints": selected_model.get('constraints', [])
                }
                st.success("Модель загружена в калькулятор!")
    else:
        st.info("Нажмите 'Загрузить модели'")

# ================================================================
# ВКЛАДКА 5: ДАННЫЕ ИЗМЕРЕНИЙ
# ================================================================
with tab5:
    st.header("💾 Данные измерений")

    if st.session_state.models:
        selected_model = st.selectbox(
            "Выберите модель",
            options=st.session_state.models,
            format_func=lambda x: x['name'],
            key="model_for_data"
        )
        
        if selected_model:
            if st.button("📊 Загрузить периоды"):
                st.session_state.periods = []
                try:
                    r = requests.get(f"{DATABASE_SERVICE_URL}/api/measurements/{selected_model['id']}", timeout=10)
                    r.raise_for_status()
                    st.session_state.periods = r.json()
                    st.success(f"Загружено {len(st.session_state.periods)} периодов")
                except requests.RequestException:
                    st.error("Не удалось загрузить периоды для выбранной модели.")
            
            if st.session_state.periods and st.session_state.periods[0]["plant_model_id"] == selected_model["id"]:
                selected_period = st.selectbox(
                    "Выберите период",
                    options=st.session_state.periods,
                    format_func=lambda x: f"{x['period_name']} ({x['timestamp'][:10]})"
                )
                
                payload = {
                    "plant_model_id": selected_model["id"],
                    "period_name": selected_period["period_name"],
                }
                source = f"{selected_model['name']} — {selected_period['period_name']}"
                if st.button("🧮 Рассчитать по данным из БД"):
                    calculate("reconcile", payload, source)
                if st.button("🔍 Найти грубые ошибки за период"):
                    calculate("detect-errors", payload, source)
    else:
        st.info("Сначала загрузите модели на вкладке 'Модель завода'")

# Оба способа расчёта обновляют состояние до отрисовки результатов.
with tab2:
    if st.session_state.result:
        if st.session_state.get("result_source"):
            st.caption(st.session_state.result_source)
        df = pd.DataFrame(st.session_state.result['balanced_flows'])
        st.dataframe(df, use_container_width=True)
        st.metric("Максимальная невязка после сведения", f"{st.session_state.result['max_disbalance']:.3g}")
        if st.session_state.result.get("weighted_sum_squares") is not None:
            st.metric("Сумма квадратов поправок в долях допуска",
                      f"{st.session_state.result['weighted_sum_squares']:.8f}")

        if st.session_state.result.get('global_test') is not None:
            st.metric("Глобальный тест (GTst)", f"{st.session_state.result['global_test']:.4f}")
            st.caption("GTst ≤ 1 — данные согласованы. GTst > 1 — проверьте измерения.")
    else:
        st.info("Нет результатов. Нажмите 'Рассчитать баланс'")

with tab3:
    if st.session_state.result:
        df = pd.DataFrame(st.session_state.result['balanced_flows'])
        fig = go.Figure()
        fig.add_trace(go.Bar(name="📊 Измерено", x=df['name'], y=df['original_value'], marker_color='lightblue'))
        fig.add_trace(go.Bar(name="✅ Сбалансировано", x=df['name'], y=df['balanced_value'], marker_color='lightgreen'))
        fig.update_layout(barmode='group', height=500)
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Нет данных для отображения")

with tab6:
    st.header("🔍 Грубые ошибки в измерениях")
    if st.session_state.errors:
        err = st.session_state.errors
        st.caption(st.session_state.errors_source)
        show_detection(err)
        if err["suspicious_flows"]:
            st.caption(
                "Оценки взяты из последнего расчёта. При нескольких сбоях метод может указать "
                "на исправный датчик. Проверьте показания по независимым данным."
            )
        for flow in err["suspicious_flows"]:
            st.subheader(f"Поток {flow['id']}: {flow['name']}")
            measured = flow["measured_value"]
            estimate = flow["balanced_value"]
            col1, col2 = st.columns(2)
            with col1:
                st.metric("Показание датчика", f"{measured:.3f}")
                st.metric("Допустимая погрешность", f"±{flow['tolerance']:.3f}")
            with col2:
                st.metric("Оценка после сведения", f"{estimate:.3f}")
                st.metric("Поправка к показанию", f"{estimate - measured:+.3f}")
    else:
        st.info("Запустите поиск в калькуляторе или выберите период на вкладке «Данные».")

