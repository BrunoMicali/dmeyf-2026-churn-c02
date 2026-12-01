"""Pipeline modular de churn bancario. Importar los módulos registra los pasos."""
from . import quality, features, train  # noqa: F401
from .core import load_config, run  # noqa: F401
