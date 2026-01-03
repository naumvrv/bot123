# SHADOW Rollout: Спецификация и критерии

> Документ описывает стандарт логирования и критерии перехода от SHADOW к ENABLED для decision-flow.

---

## 1. Режимы работы

| Переменная | Значение | Поведение |
|------------|----------|-----------|
| `LEVEL_UP_DECISION_FLOW_SHADOW=false` | По умолчанию | Decision-flow не запускается |
| `LEVEL_UP_DECISION_FLOW_SHADOW=true` | SHADOW | Decision-flow запускается параллельно, логируем сравнение, пользователю показываем legacy |
| `LEVEL_UP_DECISION_FLOW_ENABLED=true` | ENABLED | Decision-flow используется для вывода пользователю, legacy только для логов |

---

## 2. Structured-лог: формат

При каждом прогоне в режиме SHADOW/ENABLED логируется JSON-структура:

```json
{
  "event": "level_up_shadow_comparison",
  "timestamp": "2026-01-03T12:00:00Z",
  "symbol": "BTC/USDT",
  "timeframe": "1h",
  "exchange": "binance",
  "market_type": "usdt_m",
  
  "legacy": {
    "has_signal": true,
    "direction": "BUY",
    "confidence": 0.72,
    "reason": "success"
  },
  
  "level_up": {
    "status": "ALLOW",
    "level_blocked": null,
    "has_signal": true,
    "direction": "BUY",
    "confidence": 0.72,
    "reasons": []
  },
  
  "mismatch": {
    "detected": false,
    "type": null,
    "description": null
  },
  
  "timing": {
    "legacy_ms": 150,
    "level_up_ms": 85,
    "total_ms": 235
  }
}
```

---

## 3. Поля логов

### `legacy`

| Поле | Тип | Описание |
|------|-----|----------|
| `has_signal` | bool | Был ли сигнал от legacy pipeline |
| `direction` | str | BUY/SELL/null |
| `confidence` | float | Confidence сигнала |
| `reason` | str | Причина результата (success/no_candidate/validation_failed/error) |

### `level_up`

| Поле | Тип | Описание |
|------|-----|----------|
| `status` | str | ALLOW/LIMIT/BLOCK/HOLD |
| `level_blocked` | str/null | На каком уровне заблокировано (market_regime/whale_context/meta/risk) |
| `has_signal` | bool | Есть ли сигнал |
| `direction` | str | BUY/SELL/null |
| `confidence` | float | Confidence |
| `reasons` | list[str] | Причины решения |

### `mismatch`

| Поле | Тип | Описание |
|------|-----|----------|
| `detected` | bool | Есть ли расхождение |
| `type` | str/null | Тип расхождения (см. ниже) |
| `description` | str/null | Текстовое описание |

---

## 4. Типы расхождений (mismatch_type)

| Тип | Описание | Ожидаемое поведение |
|-----|----------|---------------------|
| `legacy_signal_level_up_block` | Legacy дал сигнал, level_up заблокировал | Правильно — level_up более консервативен |
| `legacy_signal_level_up_hold` | Legacy дал сигнал, level_up HOLD | Возможно правильно — нужен анализ |
| `legacy_none_level_up_allow` | Legacy нет сигнала, level_up ALLOW | Странно — нужен анализ |
| `direction_mismatch` | Разное направление сигнала | Ошибка — нужен анализ |
| `confidence_drift` | Confidence отличается > 0.1 | Информационно |

---

## 5. Критерии перехода SHADOW → ENABLED

### Минимальные требования

- [ ] Наблюдение в режиме SHADOW: **минимум 7 дней**
- [ ] Количество прогонов: **минимум 1000**
- [ ] Ошибок decision-flow: **< 0.1%**

### Качество решений

- [ ] `legacy_signal_level_up_block` — это **правильное** поведение (level_up консервативнее)
- [ ] `legacy_none_level_up_allow` — не более **1%** от общего числа (или объяснено)
- [ ] `direction_mismatch` — **0%** (или объяснено и задокументировано)

### Производительность

- [ ] `level_up_ms` в среднем **≤ legacy_ms * 1.5**
- [ ] Не должно быть timeout'ов decision-flow

### Документирование

- [ ] Все типичные mismatch'и задокументированы
- [ ] Для каждого типа mismatch — решение (правильно/баг/доработка)

---

## 6. Где логируется

Логи пишутся через стандартный логгер проекта с уровнем `INFO`:

```python
logger.info(
    "Level Up [shadow] comparison",
    extra={
        "event": "level_up_shadow_comparison",
        "symbol": symbol,
        "timeframe": timeframe,
        # ... остальные поля
    }
)
```

Файлы логов:
- `logs/app.log` — основной лог
- Или stdout в prod-окружении

---

## 7. Мониторинг (опционально)

Если настроен Prometheus:

```python
level_up_shadow_mismatch_total = Counter(
    "level_up_shadow_mismatch_total",
    "Number of mismatches between legacy and level_up",
    ["mismatch_type", "symbol", "timeframe"],
)

level_up_blocked_total = Counter(
    "level_up_blocked_total",
    "Number of blocks by level_up",
    ["level", "symbol", "timeframe"],
)

level_up_duration_seconds = Histogram(
    "level_up_duration_seconds",
    "Duration of level_up decision flow",
    ["symbol", "timeframe"],
)
```

---

## 8. Rollout-план

1. **День 1-3**: SHADOW включён, собираем логи, анализируем первые mismatch'и
2. **День 4-7**: Исправляем найденные баги, продолжаем наблюдение
3. **День 8**: Ревью статистики, принятие решения о ENABLED
4. **День 9+**: ENABLED для подмножества пользователей (A/B тест)
5. **День 14+**: ENABLED для всех, legacy убирается в deprecation

---

*Последнее обновление: 2026-01-03*

