"""Shared pytest configuration and fixtures."""

import gc
import os

# Import pm4py before PySide6 on Windows to avoid cvxopt.base DLL init conflicts.
import pm4py  # noqa: F401
import pytest
from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import QApplication

from src.core.event_store import EventStore
from tests.fixtures import build_synthetic_store

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def synthetic_store() -> EventStore:
    return build_synthetic_store()

@pytest.fixture(autouse=True)
def _cleanup_qt_after_each_test():
    yield
    app = QApplication.instance()
    if app is not None:
        for widget in app.topLevelWidgets():
            widget.close()
            widget.deleteLater()

        QThreadPool.globalInstance().waitForDone(5000)

        app.processEvents()
        gc.collect()
        app.processEvents()