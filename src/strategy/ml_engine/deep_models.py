"""
Deep Learning модели для классификации сигналов.

Включает:
- LSTMClassifier: Bidirectional LSTM с attention
- TransformerClassifier: Transformer encoder для sequence classification
"""
from __future__ import annotations

import numpy as np
from sklearn.base import BaseEstimator, ClassifierMixin

from src.config import get_logger

logger = get_logger(__name__)

# Опциональный PyTorch
try:
    import torch
    import torch.nn as nn
    from torch.utils.data import DataLoader, TensorDataset
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False
    logger.warning("PyTorch not installed. Deep learning models unavailable.")


class LSTMClassifier(BaseEstimator, ClassifierMixin):
    """
    LSTM классификатор для sequence features.
    
    Архитектура:
    - Bidirectional LSTM
    - Multi-head self-attention
    - Classification head
    
    Совместим со sklearn API (fit/predict/predict_proba).
    """

    def __init__(
        self,
        hidden_size: int = 128,
        num_layers: int = 2,
        dropout: float = 0.3,
        sequence_length: int = 50,
        batch_size: int = 64,
        epochs: int = 50,
        learning_rate: float = 0.001,
        patience: int = 10,
        num_classes: int = 3,
    ) -> None:
        self.hidden_size = hidden_size
        self.num_layers = num_layers
        self.dropout = dropout
        self.sequence_length = sequence_length
        self.batch_size = batch_size
        self.epochs = epochs
        self.learning_rate = learning_rate
        self.patience = patience
        self.num_classes = num_classes

        self._model = None
        self._device = None
        self._input_size = None
        self._classes = None

    def fit(self, X: np.ndarray, y: np.ndarray) -> LSTMClassifier:
        """
        Обучить модель.
        
        Args:
            X: фичи (N x features) или (N x seq_len x features)
            y: метки (N,)
        
        Returns:
            self
        """
        if not TORCH_AVAILABLE:
            raise RuntimeError("PyTorch is required for LSTM models")

        self._device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        self._classes = np.unique(y)

        # Преобразуем в sequences если нужно
        X_seq = self._to_sequences(X)
        self._input_size = X_seq.shape[2]

        # Строим модель
        self._build_model()

        # Данные
        X_tensor = torch.FloatTensor(X_seq).to(self._device)
        y_tensor = torch.LongTensor(y).to(self._device)

        dataset = TensorDataset(X_tensor, y_tensor)
        loader = DataLoader(dataset, batch_size=self.batch_size, shuffle=True)

        # Training
        criterion = nn.CrossEntropyLoss()
        optimizer = torch.optim.Adam(self._model.parameters(), lr=self.learning_rate)
        scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
            optimizer, mode='min', factor=0.5, patience=5
        )

        best_loss = float('inf')
        patience_counter = 0

        for epoch in range(self.epochs):
            self._model.train()
            epoch_loss = 0.0

            for batch_X, batch_y in loader:
                optimizer.zero_grad()
                outputs = self._model(batch_X)
                loss = criterion(outputs, batch_y)
                loss.backward()
                optimizer.step()
                epoch_loss += loss.item()

            avg_loss = epoch_loss / len(loader)
            scheduler.step(avg_loss)

            if avg_loss < best_loss:
                best_loss = avg_loss
                patience_counter = 0
            else:
                patience_counter += 1
                if patience_counter >= self.patience:
                    logger.info(f"Early stopping at epoch {epoch}")
                    break

        logger.info(f"LSTM training complete. Final loss: {best_loss:.4f}")
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        """Предсказать классы."""
        proba = self.predict_proba(X)
        return np.argmax(proba, axis=1)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """Предсказать вероятности."""
        if not TORCH_AVAILABLE or self._model is None:
            raise RuntimeError("Model not fitted or PyTorch unavailable")

        self._model.eval()
        X_seq = self._to_sequences(X)

        with torch.no_grad():
            X_tensor = torch.FloatTensor(X_seq).to(self._device)
            outputs = self._model(X_tensor)
            proba = torch.softmax(outputs, dim=1)
            return proba.cpu().numpy()

    def _to_sequences(self, X: np.ndarray) -> np.ndarray:
        """Преобразовать данные в sequences."""
        if X.ndim == 3:
            return X  # Уже sequences

        # Создаём synthetic sequences (replicate features)
        # В реальном использовании нужно передавать исторические данные

        # Простой подход: создаём sequence из одинаковых фичей
        # (в production нужно использовать реальную историю)
        X_seq = np.tile(X[:, np.newaxis, :], (1, self.sequence_length, 1))

        # Добавляем шум для разнообразия
        noise = np.random.randn(*X_seq.shape) * 0.01
        X_seq = X_seq + noise

        return X_seq.astype(np.float32)

    def _build_model(self) -> None:
        """Построить LSTM модель."""

        class LSTMNet(nn.Module):
            def __init__(
                self,
                input_size: int,
                hidden_size: int,
                num_layers: int,
                num_classes: int,
                dropout: float,
            ):
                super().__init__()

                self.lstm = nn.LSTM(
                    input_size=input_size,
                    hidden_size=hidden_size,
                    num_layers=num_layers,
                    dropout=dropout if num_layers > 1 else 0,
                    batch_first=True,
                    bidirectional=True,
                )

                # Self-attention
                self.attention = nn.MultiheadAttention(
                    embed_dim=hidden_size * 2,
                    num_heads=4,
                    dropout=dropout,
                    batch_first=True,
                )

                self.layer_norm = nn.LayerNorm(hidden_size * 2)

                self.fc = nn.Sequential(
                    nn.Linear(hidden_size * 2, hidden_size),
                    nn.ReLU(),
                    nn.Dropout(dropout),
                    nn.Linear(hidden_size, num_classes),
                )

            def forward(self, x):
                # LSTM
                lstm_out, _ = self.lstm(x)

                # Self-attention
                attn_out, _ = self.attention(lstm_out, lstm_out, lstm_out)
                attn_out = self.layer_norm(attn_out + lstm_out)  # Residual

                # Global average pooling
                pooled = attn_out.mean(dim=1)

                # Classification
                return self.fc(pooled)

        self._model = LSTMNet(
            input_size=self._input_size,
            hidden_size=self.hidden_size,
            num_layers=self.num_layers,
            num_classes=self.num_classes,
            dropout=self.dropout,
        ).to(self._device)


class TransformerClassifier(BaseEstimator, ClassifierMixin):
    """
    Transformer classifier для sequence classification.
    
    Архитектура:
    - Positional encoding
    - Transformer encoder layers
    - Classification head
    """

    def __init__(
        self,
        d_model: int = 128,
        nhead: int = 8,
        num_layers: int = 4,
        dim_feedforward: int = 512,
        dropout: float = 0.1,
        max_seq_length: int = 100,
        batch_size: int = 64,
        epochs: int = 50,
        learning_rate: float = 0.0001,
        patience: int = 10,
        num_classes: int = 3,
    ) -> None:
        self.d_model = d_model
        self.nhead = nhead
        self.num_layers = num_layers
        self.dim_feedforward = dim_feedforward
        self.dropout = dropout
        self.max_seq_length = max_seq_length
        self.batch_size = batch_size
        self.epochs = epochs
        self.learning_rate = learning_rate
        self.patience = patience
        self.num_classes = num_classes

        self._model = None
        self._device = None
        self._input_size = None
        self._classes = None

    def fit(self, X: np.ndarray, y: np.ndarray) -> TransformerClassifier:
        """Обучить модель."""
        if not TORCH_AVAILABLE:
            raise RuntimeError("PyTorch is required for Transformer models")

        self._device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        self._classes = np.unique(y)

        # Преобразуем в sequences
        X_seq = self._to_sequences(X)
        self._input_size = X_seq.shape[2]

        # Строим модель
        self._build_model()

        # Данные
        X_tensor = torch.FloatTensor(X_seq).to(self._device)
        y_tensor = torch.LongTensor(y).to(self._device)

        dataset = TensorDataset(X_tensor, y_tensor)
        loader = DataLoader(dataset, batch_size=self.batch_size, shuffle=True)

        # Training
        criterion = nn.CrossEntropyLoss()
        optimizer = torch.optim.AdamW(
            self._model.parameters(),
            lr=self.learning_rate,
            weight_decay=0.01,
        )
        scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
            optimizer, T_max=self.epochs
        )

        best_loss = float('inf')
        patience_counter = 0

        for epoch in range(self.epochs):
            self._model.train()
            epoch_loss = 0.0

            for batch_X, batch_y in loader:
                optimizer.zero_grad()
                outputs = self._model(batch_X)
                loss = criterion(outputs, batch_y)
                loss.backward()

                # Gradient clipping
                torch.nn.utils.clip_grad_norm_(self._model.parameters(), max_norm=1.0)

                optimizer.step()
                epoch_loss += loss.item()

            scheduler.step()
            avg_loss = epoch_loss / len(loader)

            if avg_loss < best_loss:
                best_loss = avg_loss
                patience_counter = 0
            else:
                patience_counter += 1
                if patience_counter >= self.patience:
                    logger.info(f"Early stopping at epoch {epoch}")
                    break

        logger.info(f"Transformer training complete. Final loss: {best_loss:.4f}")
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        """Предсказать классы."""
        proba = self.predict_proba(X)
        return np.argmax(proba, axis=1)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """Предсказать вероятности."""
        if not TORCH_AVAILABLE or self._model is None:
            raise RuntimeError("Model not fitted or PyTorch unavailable")

        self._model.eval()
        X_seq = self._to_sequences(X)

        with torch.no_grad():
            X_tensor = torch.FloatTensor(X_seq).to(self._device)
            outputs = self._model(X_tensor)
            proba = torch.softmax(outputs, dim=1)
            return proba.cpu().numpy()

    def _to_sequences(self, X: np.ndarray) -> np.ndarray:
        """Преобразовать в sequences."""
        if X.ndim == 3:
            return X

        seq_len = min(self.max_seq_length, 50)

        X_seq = np.tile(X[:, np.newaxis, :], (1, seq_len, 1))
        noise = np.random.randn(*X_seq.shape) * 0.01
        X_seq = X_seq + noise

        return X_seq.astype(np.float32)

    def _build_model(self) -> None:
        """Построить Transformer модель."""

        class PositionalEncoding(nn.Module):
            def __init__(self, d_model: int, max_len: int = 5000, dropout: float = 0.1):
                super().__init__()
                self.dropout = nn.Dropout(p=dropout)

                position = torch.arange(max_len).unsqueeze(1)
                div_term = torch.exp(
                    torch.arange(0, d_model, 2) * (-np.log(10000.0) / d_model)
                )
                pe = torch.zeros(1, max_len, d_model)
                pe[0, :, 0::2] = torch.sin(position * div_term)
                pe[0, :, 1::2] = torch.cos(position * div_term)
                self.register_buffer('pe', pe)

            def forward(self, x):
                x = x + self.pe[:, :x.size(1)]
                return self.dropout(x)

        class TransformerNet(nn.Module):
            def __init__(
                self,
                input_size: int,
                d_model: int,
                nhead: int,
                num_layers: int,
                dim_feedforward: int,
                num_classes: int,
                dropout: float,
                max_seq_length: int,
            ):
                super().__init__()

                self.input_proj = nn.Linear(input_size, d_model)
                self.pos_encoder = PositionalEncoding(d_model, max_seq_length, dropout)

                encoder_layer = nn.TransformerEncoderLayer(
                    d_model=d_model,
                    nhead=nhead,
                    dim_feedforward=dim_feedforward,
                    dropout=dropout,
                    batch_first=True,
                    activation='gelu',
                )
                self.transformer = nn.TransformerEncoder(encoder_layer, num_layers)

                self.classifier = nn.Sequential(
                    nn.Linear(d_model, d_model // 2),
                    nn.GELU(),
                    nn.Dropout(dropout),
                    nn.Linear(d_model // 2, num_classes),
                )

            def forward(self, x):
                x = self.input_proj(x)
                x = self.pos_encoder(x)
                encoded = self.transformer(x)

                # CLS token style (first position) or mean pooling
                pooled = encoded.mean(dim=1)

                return self.classifier(pooled)

        self._model = TransformerNet(
            input_size=self._input_size,
            d_model=self.d_model,
            nhead=self.nhead,
            num_layers=self.num_layers,
            dim_feedforward=self.dim_feedforward,
            num_classes=self.num_classes,
            dropout=self.dropout,
            max_seq_length=self.max_seq_length,
        ).to(self._device)


def create_lstm_model(**kwargs) -> LSTMClassifier | None:
    """Создать LSTM модель если PyTorch доступен."""
    if not TORCH_AVAILABLE:
        logger.warning("PyTorch not available, cannot create LSTM model")
        return None
    return LSTMClassifier(**kwargs)


def create_transformer_model(**kwargs) -> TransformerClassifier | None:
    """Создать Transformer модель если PyTorch доступен."""
    if not TORCH_AVAILABLE:
        logger.warning("PyTorch not available, cannot create Transformer model")
        return None
    return TransformerClassifier(**kwargs)


