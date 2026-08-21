"""Rerun-safe Streamlit entry point and current-API compatibility boundary."""

from __future__ import annotations

import runpy
from collections.abc import Callable
from typing import Any

import pandas as pd
import streamlit as st
from streamlit.delta_generator import DeltaGenerator


def _install_streamlit_compatibility() -> None:
    """Normalize legacy width arguments and Arrow table values once per process."""
    if getattr(st, "_fx_recon_compatibility_installed", False):
        return

    original_bar_chart: Callable[..., Any] = st.bar_chart
    original_dataframe: Callable[..., Any] = st.dataframe
    original_button: Callable[..., Any] = st.button
    original_delta_button: Callable[..., Any] = DeltaGenerator.button

    def normalize_width(kwargs: dict[str, Any]) -> None:
        legacy = kwargs.pop("use_container_width", None)
        if legacy is not None and "width" not in kwargs:
            kwargs["width"] = "stretch" if legacy else "content"

    def compatible_bar_chart(data: Any = None, *args: Any, **kwargs: Any) -> Any:
        colors = kwargs.get("color")
        columns = getattr(data, "columns", None)
        if isinstance(colors, list) and columns is not None:
            kwargs["color"] = colors[: len(columns)]
        return original_bar_chart(data, *args, **kwargs)

    def compatible_dataframe(data: Any = None, *args: Any, **kwargs: Any) -> Any:
        normalize_width(kwargs)
        if isinstance(data, pd.DataFrame):
            data = data.copy()
            for column in data.select_dtypes(include=["object"]).columns:
                data[column] = data[column].map(lambda value: "—" if value is None else str(value))
        return original_dataframe(data, *args, **kwargs)

    def compatible_button(*args: Any, **kwargs: Any) -> Any:
        normalize_width(kwargs)
        return original_button(*args, **kwargs)

    def compatible_delta_button(self: DeltaGenerator, *args: Any, **kwargs: Any) -> Any:
        normalize_width(kwargs)
        return original_delta_button(self, *args, **kwargs)

    st.bar_chart = compatible_bar_chart
    st.dataframe = compatible_dataframe
    st.button = compatible_button
    DeltaGenerator.button = compatible_delta_button
    st._fx_recon_compatibility_installed = True


_install_streamlit_compatibility()

# Streamlit reruns the entry script after each interaction. run_module guarantees
# the UI module executes again instead of being skipped by Python's import cache.
runpy.run_module("src.ui_app", run_name="__main__")
