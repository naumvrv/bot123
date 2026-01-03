# Автоматическая калибровка порогов

## Как это работает

Система автоматически подстраивает пороги confidence на основе реальных результатов сигналов.

### Компоненты

1. **OutcomeTracker** (`src/signals/outcome_tracker.py`)
   - Проверяет сигналы спустя horizon времени
   - Определяет исход: `tp` (take profit), `sl` (stop loss), `expired` (ничего не сработало)
   - Сохраняет результат в БД (поля: `outcome`, `actual_pnl_pct`, `exit_price`, `exit_time`)
   - Запускается каждые **15 минут**

2. **CalibrationService** (`src/signals/calibration_service.py`)
   - Собирает статистику по контекстам из БД
   - Вычисляет win rate для каждого контекста (symbol_group, regime, timeframe)
   - Обновляет пороги в AdaptiveThreshold
   - Запускается каждые **2 часа**

3. **AdaptiveThreshold** (`src/strategy/ml_engine/threshold_manager.py`)
   - Хранит базовые пороги по группам символов
   - Применяет корректировки по режиму (trend/volatility)
   - Имеет метод `update_from_performance()` для адаптации

### Логика адаптации

#### Win rate → threshold adjustment

```python
target_wr = 0.55  # Целевой win rate

if win_rate > target_wr:
    # Модель работает хорошо → снижаем порог → больше сигналов
    adjustment = -(win_rate - target_wr) * 0.1
    
elif win_rate < target_wr:
    # Модель работает плохо → повышаем порог → строже фильтр
    adjustment = (target_wr - win_rate) * 0.1
```

Примеры:
- Win rate = 65% → adjustment = -0.01 → порог снижается на 0.01
- Win rate = 45% → adjustment = +0.01 → порог повышается на 0.01

#### Контексты

Каждый контекст калибруется независимо:

```
context_key = "{symbol_group}_{regime_trend}_{regime_volatility}_{timeframe}"

Примеры:
- "0_1_0_1h"  = BTC, UP trend, NORMAL vol, 1h
- "2_-1_1_4h" = MAJOR_ALT, DOWN trend, HIGH vol, 4h
- "3_0_-1_1h" = ALT, RANGE, LOW vol, 1h
```

Это позволяет адаптироваться к разным условиям:
- В тренде модель может быть смелее (ниже порог)
- В боковике нужна осторожность (выше порог)
- Для ALT требуется больше уверенности чем для BTC

### Минимальные требования

Для обновления порога в контексте нужно:
- Минимум **10 сэмплов** (сигналов с outcomes)
- Lookback период: **7 дней**

Если данных недостаточно — порог не меняется.

### Как проверить что работает

1. **Логи**
   ```
   Outcome tracking: checked=3, tp=2, sl=1, expired=0
   Threshold calibration: updated=2, insufficient_data=5, contexts=7
   Calibrated 0_1_0_1h: threshold 0.500 → 0.485 (WR=62.5%, n=16)
   ```

2. **Telegram команды**
   ```
   /calibration       - показать отчёт по всем контекстам
   /calibrate_now     - запустить калибровку вручную (для тестирования)
   ```

3. **БД**
   ```sql
   -- Сигналы с outcomes
   SELECT symbol, outcome, actual_pnl_pct, confidence
   FROM signals
   WHERE outcome IS NOT NULL
   ORDER BY created_at DESC
   LIMIT 20;
   
   -- Статистика по контекстам
   SELECT 
       regime_trend, regime_volatility, timeframe,
       COUNT(*) as total,
       SUM(CASE WHEN outcome='tp' THEN 1 ELSE 0 END) as tp_count,
       SUM(CASE WHEN outcome='sl' THEN 1 ELSE 0 END) as sl_count,
       AVG(actual_pnl_pct) as avg_pnl
   FROM signals
   WHERE outcome IS NOT NULL
   GROUP BY regime_trend, regime_volatility, timeframe;
   ```

## Настройка

### Изменить частоту калибровки

В `src/app/main.py`:

```python
# Быстрая калибровка (для тестирования)
interval_seconds=30 * 60,  # каждые 30 минут

# Медленная калибровка (для стабильности)
interval_seconds=6 * 60 * 60,  # каждые 6 часов
```

### Изменить логику адаптации

В `src/strategy/ml_engine/threshold_manager.py`, метод `update_from_performance()`:

```python
# Агрессивная адаптация
adjustment = -wr_diff * 0.2  # был 0.1

# Консервативная адаптация
adjustment = -wr_diff * 0.05  # был 0.1

# Изменить целевой win rate
target_wr = 0.60  # было 0.55 (выше = строже)
```

### Изменить минимальное количество сэмплов

В `src/app/scheduler.py`, `calibrate_thresholds_task()`:

```python
min_samples=20,  # было 10 (больше = стабильнее, но медленнее)
```

## Troubleshooting

### Пороги не меняются

Проверьте:
1. Есть ли сигналы с outcomes в БД?
   ```sql
   SELECT COUNT(*) FROM signals WHERE outcome IS NOT NULL;
   ```

2. Достаточно ли сэмплов по контекстам?
   ```python
   # В логах должно быть:
   "Threshold calibration: updated=N"
   # Если N=0 и "insufficient_data" высокое — мало данных
   ```

3. Запущен ли outcome tracker?
   ```python
   # В логах каждые 15 минут должно быть:
   "Outcome tracking: checked=N"
   ```

### Win rate низкий везде

Если после нескольких дней win rate <50% в большинстве контекстов:
1. Проверьте параметры лейблинга (`k_tp`, `k_sl`)
2. Проверьте что модель обучена на актуальных данных
3. Возможно нужно переобучение с другими параметрами

### Пороги слишком сильно колеблются

Уменьшите агрессивность адаптации:
```python
# В threshold_manager.py
adjustment = -wr_diff * 0.05  # было 0.1
```

Или увеличьте минимальное количество сэмплов:
```python
min_samples=30  # было 10
```

## Метрики успеха

Хорошая калибровка:
- Win rate стабильно 55-65% в разных контекстах
- Количество сигналов 20-50 в день (зависит от настроек)
- Пороги адаптируются, но не скачут (изменения <0.05 за раз)
- Avg P&L положительный или около нуля

Плохая калибровка:
- Win rate <45% или >80% (слишком агрессивно или консервативно)
- Пороги скачут сильно (>0.1 за одну калибровку)
- Много сигналов но P&L отрицательный







