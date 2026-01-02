"""
ML Engine модуль.

Компоненты:
- MLModel: основная ML модель с адаптивным confidence
- AdaptiveThresholdManager: адаптивные пороги per symbol/regime/timeframe
- ConfidenceAdjuster: корректировка confidence на основе истории
- DecisionLogger: логирование решений для анализа ошибок
"""
from src.strategy.ml_engine.automl import (
    AutoMLArchitectureSearch,
    AutoMLResult,
    EnsembleConfig,
    run_automl,
)
from src.strategy.ml_engine.automl import (
    ModelConfig as AutoMLModelConfig,
)
from src.strategy.ml_engine.balancing import (
    DataBalancer,
    balance_dataset,
    get_class_weights,
)
from src.strategy.ml_engine.confidence_adjuster import (
    ConfidenceAdjuster,
    ConfidenceAdjustmentFactors,
    get_confidence_adjuster,
)
from src.strategy.ml_engine.decision_logger import (
    AsyncDecisionLogger,
    DecisionLogEntry,
    DecisionLogger,
    DecisionRecord,
    ErrorAnalysis,
    create_decision_log_entry,
    get_decision_logger,
)
from src.strategy.ml_engine.deep_models import (
    LSTMClassifier,
    TransformerClassifier,
    create_lstm_model,
    create_transformer_model,
)
from src.strategy.ml_engine.ensemble import (
    AdaptiveEnsemble,
    EnsembleDecision,
    create_ensemble_from_automl,
)
from src.strategy.ml_engine.features import FeatureBuilder, FeaturesSnapshot
from src.strategy.ml_engine.hybrid_model import (
    HybridDecision,
    HybridMLModel,
    HybridModelConfig,
    HybridTrainResult,
    train_hybrid_model,
)
from src.strategy.ml_engine.model import (
    MLDecision,
    MLModel,
    ModelConfig,
    TrainResult,
    load_model,
    train_model,
)
from src.strategy.ml_engine.threshold_manager import (
    AdaptiveThresholdManager,
    ThresholdConfig,
    get_threshold_manager,
)

__all__ = [
    # Features
    "FeatureBuilder",
    "FeaturesSnapshot",
    # Model
    "MLModel",
    "MLDecision",
    "ModelConfig",
    "TrainResult",
    "load_model",
    "train_model",
    # Balancing
    "DataBalancer",
    "balance_dataset",
    "get_class_weights",
    # AutoML
    "AutoMLArchitectureSearch",
    "AutoMLResult",
    "EnsembleConfig",
    "AutoMLModelConfig",
    "run_automl",
    # Ensemble
    "AdaptiveEnsemble",
    "EnsembleDecision",
    "create_ensemble_from_automl",
    # Deep models
    "LSTMClassifier",
    "TransformerClassifier",
    "create_lstm_model",
    "create_transformer_model",
    # Adaptive threshold
    "AdaptiveThresholdManager",
    "ThresholdConfig",
    "get_threshold_manager",
    # Confidence adjuster
    "ConfidenceAdjuster",
    "ConfidenceAdjustmentFactors",
    "get_confidence_adjuster",
    # Decision logger
    "DecisionLogger",
    "DecisionLogEntry",
    "DecisionRecord",
    "ErrorAnalysis",
    "AsyncDecisionLogger",
    "create_decision_log_entry",
    "get_decision_logger",
    # Hybrid model
    "HybridMLModel",
    "HybridDecision",
    "HybridModelConfig",
    "HybridTrainResult",
    "train_hybrid_model",
]
