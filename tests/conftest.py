import os
import tempfile
from pathlib import Path

import pytest

# Banco novo e isolado antes de qualquer import do app (que conecta ao importar).
os.environ["ECO_DB"] = str(Path(tempfile.mkdtemp()) / "teste.db")
os.environ.pop("ECO_LLM_MODEL", None)

from eco.dados import conectar  # noqa: E402


@pytest.fixture
def conn(tmp_path):
    return conectar(tmp_path / "eco.db")
