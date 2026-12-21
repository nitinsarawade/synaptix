"""Deterministic Analytics Engine (OD-08): AnalyticsQuerySpec -> DuckDB -> Apache ECharts."""

from __future__ import annotations

import asyncio
import os
import re
import tempfile
import uuid
from pathlib import Path
from typing import Any, Literal

import duckdb
import polars as pl
from fastapi import HTTPException
from pydantic import BaseModel, Field

from app.core.config import Settings
from app.models.analytics import Dataset
from app.services.storage_service import StorageService

_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
NUMERIC_POLARS_PREFIXES = ("Int", "UInt", "Float", "Decimal")


class FilterSpec(BaseModel):
    column: str
    operator: Literal["eq", "neq", "gt", "gte", "lt", "lte", "in", "like"]
    value: Any


class MetricSpec(BaseModel):
    column: str
    agg: Literal["sum", "avg", "min", "max", "count"]
    alias: str | None = None


class AnalyticsQuerySpec(BaseModel):
    """Strict allowlisted structured analytics specification (zero raw LLM SQL/Python)."""

    dataset_id: uuid.UUID
    filters: list[FilterSpec] = Field(default_factory=list)
    group_by: list[str] = Field(default_factory=list)
    metrics: list[MetricSpec] = Field(default_factory=list)
    chart_type: Literal["bar", "grouped_bar", "line", "scatter", "pie", "table"] = "bar"
    date_column: str | None = None
    date_from: str | None = None
    date_to: str | None = None
    limit: int = Field(default=50, ge=1, le=500)


def _quote_ident(name: str, allowed_columns: set[str]) -> str:
    if name not in allowed_columns or not _IDENT_RE.match(name):
        raise HTTPException(
            status_code=400,
            detail=f"Column '{name}' is not in dataset schema allowlist.",
        )
    return f'"{name}"'


def build_default_spec_from_schema(
    dataset_id: uuid.UUID, schema: dict[str, str], question: str | None = None
) -> AnalyticsQuerySpec:
    """Safely compile a validated AnalyticsQuerySpec from dataset schema & optional NL hint."""
    cols = list(schema.keys())
    num_cols = [c for c, dt in schema.items() if dt.startswith(NUMERIC_POLARS_PREFIXES)]
    cat_cols = [c for c in cols if c not in num_cols]

    q_lower = (question or "").lower()
    chart_type: Literal["bar", "grouped_bar", "line", "scatter", "pie", "table"] = "bar"
    if "line" in q_lower or "trend" in q_lower or "over time" in q_lower:
        chart_type = "line"
    elif "pie" in q_lower or "share" in q_lower:
        chart_type = "pie"
    elif "table" in q_lower:
        chart_type = "table"

    agg: Literal["sum", "avg", "min", "max", "count"] = "sum"
    if "avg" in q_lower or "average" in q_lower or "mean" in q_lower:
        agg = "avg"
    elif "max" in q_lower or "highest" in q_lower:
        agg = "max"
    elif "min" in q_lower or "lowest" in q_lower:
        agg = "min"
    elif "count" in q_lower:
        agg = "count"

    group_by = [cat_cols[0]] if cat_cols else ([cols[0]] if cols else [])
    if num_cols:
        metrics = [MetricSpec(column=num_cols[0], agg=agg, alias=f"{agg}_{num_cols[0]}")]
    elif cols:
        metrics = [MetricSpec(column=cols[0], agg="count", alias="row_count")]
    else:
        metrics = []

    return AnalyticsQuerySpec(
        dataset_id=dataset_id,
        group_by=group_by,
        metrics=metrics,
        chart_type=chart_type,
        limit=50,
    )


async def execute_analytics_query(
    dataset: Dataset,
    spec: AnalyticsQuerySpec,
    settings: Settings,
) -> dict[str, Any]:
    """Execute parameterized read-only DuckDB SQL over Parquet & emit ECharts config."""
    allowed_columns = set(dataset.schema_json.keys())
    storage = StorageService(settings)
    pq_bytes = await storage.get_bytes(dataset.parquet_storage_key)

    select_parts: list[str] = []
    group_parts: list[str] = []
    for g in spec.group_by:
        qg = _quote_ident(g, allowed_columns)
        select_parts.append(qg)
        group_parts.append(qg)

    for m in spec.metrics:
        qm = _quote_ident(m.column, allowed_columns)
        alias_raw = m.alias or f"{m.agg}_{m.column}"
        alias = re.sub(r"[^A-Za-z0-9_]", "_", alias_raw)
        if m.agg == "count":
            select_parts.append(f'COUNT({qm}) AS "{alias}"')
        else:
            select_parts.append(f'{m.agg.upper()}({qm}) AS "{alias}"')

    if not select_parts:
        select_parts = ["*"]

    where_clauses: list[str] = []
    params: list[Any] = []
    op_map = {
        "eq": "=",
        "neq": "<>",
        "gt": ">",
        "gte": ">=",
        "lt": "<",
        "lte": "<=",
        "like": "ILIKE",
    }
    for f in spec.filters:
        qf = _quote_ident(f.column, allowed_columns)
        if f.operator == "in" and isinstance(f.value, list) and f.value:
            placeholders = ", ".join("?" for _ in f.value)
            where_clauses.append(f"{qf} IN ({placeholders})")
            params.extend(f.value)
        elif f.operator in op_map:
            where_clauses.append(f"{qf} {op_map[f.operator]} ?")
            params.append(f.value)

    if spec.date_column:
        qd = _quote_ident(spec.date_column, allowed_columns)
        if spec.date_from:
            where_clauses.append(f"CAST({qd} AS VARCHAR) >= ?")
            params.append(spec.date_from)
        if spec.date_to:
            where_clauses.append(f"CAST({qd} AS VARCHAR) <= ?")
            params.append(spec.date_to)

    where_sql = f" WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
    group_sql = f" GROUP BY {', '.join(group_parts)}" if group_parts and spec.metrics else ""
    order_sql = f" ORDER BY {group_parts[0]}" if group_parts else ""
    sql = (
        f"SELECT {', '.join(select_parts)} FROM parquet_scan(?)"
        f"{where_sql}{group_sql}{order_sql} LIMIT {int(spec.limit)}"
    )

    col_names, raw_rows = await asyncio.to_thread(_query_parquet_sync, pq_bytes, sql, params)

    rows = [dict(zip(col_names, r, strict=False)) for r in raw_rows]
    if spec.chart_type == "pie" and len(col_names) >= 2:
        val_col = col_names[1]
        if any(isinstance(r.get(val_col), (int, float)) and float(r[val_col]) < 0 for r in rows):
            raise HTTPException(
                status_code=400,
                detail="Pie charts require non-negative values. Choose Bar or Line chart instead.",
            )
    echarts_config = _build_echarts_option(dataset.name, spec, col_names, rows)

    return {
        "dataset_id": str(dataset.id),
        "dataset_name": dataset.name,
        "query_spec": spec.model_dump(mode="json"),
        "sql_lineage": sql.replace(
            "parquet_scan(?)", f"parquet_scan('{dataset.parquet_storage_key}')"
        ),
        "columns": col_names,
        "rows": rows,
        "echarts_config": echarts_config,
    }


def _build_echarts_option(
    title: str,
    spec: AnalyticsQuerySpec,
    columns: list[str],
    rows: list[dict[str, Any]],
) -> dict[str, Any]:
    if not columns or not rows or spec.chart_type == "table":
        return {"title": {"text": title}, "type": "table"}

    x_col = spec.group_by[0] if spec.group_by and spec.group_by[0] in columns else columns[0]
    y_cols = [c for c in columns if c != x_col] or [x_col]
    x_data = [str(r.get(x_col, "")) for r in rows]

    palette = ["#17233D", "#34528A", "#5B82C4", "#747D8B", "#252C38"]
    if spec.chart_type == "pie":
        y_col = y_cols[0]
        return {
            "backgroundColor": "transparent",
            "color": palette,
            "title": {
                "text": title,
                "left": "center",
                "top": 4,
                "textStyle": {"color": "#17233D", "fontSize": 14, "fontWeight": 600},
            },
            "tooltip": {"trigger": "item"},
            "legend": {"bottom": 0, "textStyle": {"color": "#252C38"}},
            "series": [
                {
                    "name": y_col,
                    "type": "pie",
                    "radius": ["40%", "70%"],
                    "data": [
                        {"name": str(r.get(x_col, "")), "value": float(r.get(y_col) or 0)}
                        for r in rows
                    ],
                }
            ],
        }

    series_type = (
        "line"
        if spec.chart_type == "line"
        else "scatter"
        if spec.chart_type == "scatter"
        else "bar"
    )
    return {
        "backgroundColor": "transparent",
        "color": palette,
        "title": {
            "text": title,
            "left": "center",
            "top": 4,
            "textStyle": {"color": "#17233D", "fontSize": 14, "fontWeight": 600},
        },
        "tooltip": {"trigger": "axis"},
        "legend": {"top": 34, "left": "center", "textStyle": {"color": "#252C38"}},
        "grid": {"left": "6%", "right": "4%", "bottom": "16%", "top": 76, "containLabel": True},
        "xAxis": {
            "type": "category",
            "name": x_col,
            "nameLocation": "middle",
            "nameGap": 28,
            "data": x_data,
            "axisLabel": {"color": "#252C38"},
            "axisLine": {"lineStyle": {"color": "#D9DDE4"}},
        },
        "yAxis": {
            "type": "value",
            "name": y_cols[0] if len(y_cols) == 1 else "",
            "axisLabel": {"color": "#252C38"},
            "splitLine": {"lineStyle": {"color": "#E8EBF0"}},
        },
        "series": [
            {
                "name": yc,
                "type": series_type,
                "smooth": series_type == "line",
                "itemStyle": {"color": palette[i % len(palette)]},
                "data": [float(r[yc]) if isinstance(r.get(yc), (int, float)) else 0 for r in rows],
            }
            for i, yc in enumerate(y_cols)
        ],
    }


def _query_parquet_sync(
    pq_bytes: bytes, sql: str, params: list[Any]
) -> tuple[list[str], list[tuple[Any, ...]]]:
    fd, tmp_pq = tempfile.mkstemp(suffix=".parquet")
    os.close(fd)
    Path(tmp_pq).write_bytes(pq_bytes)
    try:
        conn = duckdb.connect(database=":memory:")
        conn.execute("SET memory_limit='1GB'")
        cur = conn.execute(sql, [tmp_pq, *params])
        col_names = [d[0] for d in (cur.description or [])]
        raw_rows = cur.fetchall()
        conn.close()
        return col_names, raw_rows
    finally:
        if os.path.exists(tmp_pq):
            os.remove(tmp_pq)


def _read_parquet_preview_sync(pq_bytes: bytes) -> tuple[list[str], list[dict[str, Any]]]:
    fd, tmp_pq = tempfile.mkstemp(suffix=".parquet")
    os.close(fd)
    Path(tmp_pq).write_bytes(pq_bytes)
    try:
        df = pl.read_parquet(tmp_pq).head(100)
        return df.columns, df.to_dicts()
    finally:
        if os.path.exists(tmp_pq):
            os.remove(tmp_pq)


async def load_dataset_profile(dataset: Dataset, settings: Settings) -> dict[str, Any]:
    """Read schema + top 100 preview rows cleanly using Polars."""
    storage = StorageService(settings)
    pq_bytes = await storage.get_bytes(dataset.parquet_storage_key)
    columns, preview_rows = await asyncio.to_thread(_read_parquet_preview_sync, pq_bytes)

    date_tokens = ("date", "month", "year", "period", "created_at", "timestamp")
    date_columns: list[str] = []
    for col, dtype in (dataset.schema_json or {}).items():
        dt_lower = str(dtype).lower()
        col_lower = col.lower()
        if "date" in dt_lower or "time" in dt_lower or any(t in col_lower for t in date_tokens):
            date_columns.append(col)

    return {
        "id": str(dataset.id),
        "name": dataset.name,
        "row_count": dataset.row_count,
        "schema": dataset.schema_json,
        "cleaning_audit": dataset.cleaning_audit_json,
        "columns": columns,
        "date_columns": date_columns,
        "preview_rows": preview_rows,
    }


async def drilldown_dataset_rows(
    dataset: Dataset,
    filter_column: str | None,
    filter_value: str | None,
    limit: int,
    settings: Settings,
) -> dict[str, Any]:
    """Execute read-only parameterized drill-down query over dataset Parquet rows."""
    allowed_columns = set((dataset.schema_json or {}).keys())
    storage = StorageService(settings)
    pq_bytes = await storage.get_bytes(dataset.parquet_storage_key)

    where_sql = ""
    params: list[Any] = []
    if filter_column is not None and filter_value is not None:
        qcol = _quote_ident(filter_column, allowed_columns)
        where_sql = f" WHERE CAST({qcol} AS VARCHAR) = ?"
        params.append(filter_value)

    safe_limit = max(1, min(int(limit), 500))
    sql = f"SELECT * FROM parquet_scan(?){where_sql} LIMIT {safe_limit}"
    col_names, raw_rows = await asyncio.to_thread(_query_parquet_sync, pq_bytes, sql, params)
    rows = [dict(zip(col_names, r, strict=False)) for r in raw_rows]
    return {
        "dataset_id": str(dataset.id),
        "filter_column": filter_column,
        "filter_value": filter_value,
        "columns": col_names,
        "rows": rows,
        "total_returned": len(rows),
    }
