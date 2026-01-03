# Аудит текущего состояния проекта vs ТЗ

Дата аудита: 2026-01-03 (обновлено после внедрения плана next_steps)

## Матрица реализации

### Уровень 0 — Data Snapshot
| Пункт ТЗ | Статус | Файлы/Тесты |
|----------|--------|-------------|
| Единый объект "срез рынка" | ✅ РЕАЛИЗОВАНО | `src/level_up/data_snapshot/contracts.py` |
| MarketSnapshotBuilder | ✅ РЕАЛИЗОВАНО | `src/level_up/data_snapshot/builder.py` |
| Тесты | ✅ РЕАЛИЗОВАНО | `tests/test_data_snapshot.py` |

### Уровень 1 — Market Regime
| Пункт ТЗ | Статус | Файлы/Тесты |
|----------|--------|-------------|
| Trend Filter (EMA50/200 + ADX) | ✅ РЕАЛИЗОВАНО | `src/analysis/regime_detector/detector.py` |
| Volatility Filter (ATR percentile) | ✅ РЕАЛИЗОВАНО | `src/analysis/regime_detector/detector.py` |
| Structure Filter (HH/HL, range) | ✅ РЕАЛИЗОВАНО | `src/level_up/market_regime_gate/structure_filter.py` |
| Transition Filter (смена режима) | ✅ РЕАЛИЗОВАНО | `src/level_up/market_regime_gate/transition_filter.py` |
| RegimeSnapshot как FACTS-only контракт | ✅ РЕАЛИЗОВАНО | `src/analysis/contracts.py` |
| MarketRegimeGate (allowed=false → стоп) | ✅ РЕАЛИЗОВАНО | `src/level_up/market_regime_gate/gate.py` |
| Тесты MarketRegimeGate | ✅ РЕАЛИЗОВАНО | `tests/test_market_regime_gate.py` |

### Уровень 2 — Whale Context
| Пункт ТЗ | Статус | Файлы/Тесты |
|----------|--------|-------------|
| Exchange Flows (inflow/outflow) | ❌ BLOCKED | Требует платных API |
| Funding Pressure | ✅ РЕАЛИЗОВАНО | `src/data/collectors/binance.py`, `bybit.py`, `okx.py` |
| OI Divergence | ✅ РЕАЛИЗОВАНО | `src/level_up/whale_context/lite_evaluator.py` |
| Liquidation Risk | ❌ BLOCKED | Требует платных API |
| Stablecoin Flows | ❌ BLOCKED | Требует платных API |
| WhaleContext контракты | ✅ РЕАЛИЗОВАНО | `src/level_up/whale_context/contracts.py` |
| WhaleContextLite (публичные данные) | ✅ РЕАЛИЗОВАНО | `src/level_up/whale_context/lite_evaluator.py` |

### Уровень 3 — Signal Model
| Пункт ТЗ | Статус | Файлы/Тесты |
|----------|--------|-------------|
| ML как TrendContinuation | ✅ РЕАЛИЗОВАНО | `src/strategy/ml_engine/model.py` |
| HOLD = валидный результат | ✅ РЕАЛИЗОВАНО | `signal_generator.py` |
| SignalModel Protocol | ✅ РЕАЛИЗОВАНО | `src/level_up/signal_models/protocols.py` |
| TrendContinuationAdapter | ✅ РЕАЛИЗОВАНО | `src/level_up/signal_models/trend_continuation.py` |
| ML не знает про риск | ✅ РЕАЛИЗОВАНО | Проверка риска — отдельный уровень |
| Pullback модель | ❌ НЕ РЕАЛИЗОВАНО (optional) | - |
| Breakout модель (выключена) | ❌ НЕ РЕАЛИЗОВАНО (optional) | - |

### Уровень 4 — Risk Engine
| Пункт ТЗ | Статус | Файлы/Тесты |
|----------|--------|-------------|
| BLOCK / LIMIT / ALLOW статусы | ✅ РЕАЛИЗОВАНО | `src/level_up/risk_engine/contracts.py` |
| RiskEngine | ✅ РЕАЛИЗОВАНО | `src/level_up/risk_engine/engine.py` |
| Проверка confidence | ✅ РЕАЛИЗОВАНО | RiskEngine + SignalValidator |
| Проверка R:R | ✅ РЕАЛИЗОВАНО | RiskEngine + SignalValidator |
| Проверка режима (не RANGE) | ✅ РЕАЛИЗОВАНО | RiskEngine + SignalValidator |
| Проверка волатильности | ✅ РЕАЛИЗОВАНО | RiskEngine + SignalValidator |
| Проверка whale_risk | ⚠️ ЧАСТИЧНО | Код есть, ждёт данные WhaleContext |
| LIMIT режим (spot_only / reduced_size) | ✅ РЕАЛИЗОВАНО | `src/level_up/risk_engine/contracts.py` |

### Уровень 5 — Meta Control
| Пункт ТЗ | Статус | Файлы/Тесты |
|----------|--------|-------------|
| Мониторинг drawdown | ✅ РЕАЛИЗОВАНО | `src/level_up/meta_control/controller.py` |
| Мониторинг expectancy | ✅ РЕАЛИЗОВАНО | `src/level_up/meta_control/controller.py` |
| Мониторинг серии ошибок | ✅ РЕАЛИЗОВАНО | `src/level_up/meta_control/controller.py` |
| Временное отключение модели (cooldown) | ✅ РЕАЛИЗОВАНО | `src/level_up/meta_control/controller.py` |
| Kill-switch | ✅ РЕАЛИЗОВАНО | `src/level_up/meta_control/controller.py` |

### UX и уровни аккаунта
| Пункт ТЗ | Статус | Файлы/Тесты |
|----------|--------|-------------|
| Beginner/Advanced/Pro режимы рендера | ✅ РЕАЛИЗОВАНО | `src/delivery/telegram/renderer.py` |
| DecisionFlowRenderer | ✅ РЕАЛИЗОВАНО | `src/level_up/ux/decision_flow_renderer.py` |
| Тесты режимов | ✅ РЕАЛИЗОВАНО | `tests/test_user_interface_modes.py` |
| Onboarding (обучение) | ✅ РЕАЛИЗОВАНО | `src/delivery/telegram/handlers.py`, `src/level_up/legal/acceptance.py`, `src/storage/models.py` |
| Dashboard (состояние рынка/киты/риск) | ✅ РЕАЛИЗОВАНО | `src/level_up/dashboard/`, `tests/test_dashboard.py` |
| Подписки FREE/PREMIUM/PRO | ✅ РЕАЛИЗОВАНО | `src/app/services/subscription/level_service.py`, `src/storage/models.py`, handlers |

### Decision Flow (новое)
| Пункт ТЗ | Статус | Файлы/Тесты |
|----------|--------|-------------|
| DecisionFlowOrchestrator | ✅ РЕАЛИЗОВАНО | `src/level_up/decision_flow/orchestrator.py` |
| Контракты ALLOW/BLOCK/LIMIT/HOLD | ✅ РЕАЛИЗОВАНО | `src/level_up/decision_flow/contracts.py` |
| Иерархия уровней | ✅ РЕАЛИЗОВАНО | Orchestrator соблюдает порядок |

### Юридика и платежи
| Пункт ТЗ | Статус | Файлы/Тесты |
|----------|--------|-------------|
| Acceptance-flow при первом запуске | ✅ РЕАЛИЗОВАНО | `src/level_up/legal/acceptance.py` |
| Дисклеймеры | ✅ РЕАЛИЗОВАНО | `src/level_up/legal/disclaimers.py` |
| Платежи (ЮMoney/СБП/Crypto) | 📋 ПЛАН | `docs/payments_ru_plan.md` |

## Сводка (после внедрения next_steps)

| Уровень | Реализовано | Частично | Не реализовано |
|---------|-------------|----------|----------------|
| Data Snapshot | 3 | 0 | 0 |
| Market Regime | 6 | 1 | 0 |
| Whale Context | 4 | 0 | 3 (BLOCKED) |
| Signal Model | 5 | 0 | 2 (optional) |
| Risk Engine | 7 | 1 | 0 |
| Meta Control | 5 | 0 | 0 |
| Decision Flow | 3 | 0 | 0 |
| UX | 7 | 0 | 0 |
| Юридика | 3 (вкл. план) | 0 | 0 |
| **ИТОГО** | **41** | **4** | **5** |

## Ключевые блокеры (оставшиеся)

1. **WhaleContext full**: нет источников exchange flows / stablecoin flows (требует платных API).
   - **WhaleContextLite**: ✅ реализован на публичных данных (funding/OI).
2. **Dashboard**: ✅ РЕАЛИЗОВАНО (`src/level_up/dashboard/`)
3. **Платежи**: план готов, интеграция ожидает ИП/ООО.
4. **SHADOW rollout**: спецификация готова (`docs/shadow_rollout_spec.md`), ожидает включения.

## Структура level_up модуля

```
src/level_up/
├── __init__.py              # Экспорт всех модулей
├── data_snapshot/           # Уровень 0
│   ├── contracts.py         # MarketSnapshot
│   └── builder.py           # MarketSnapshotBuilder
├── market_regime_gate/      # Уровень 1
│   ├── contracts.py         # MarketRegimeDecision
│   ├── gate.py              # MarketRegimeGate
│   └── transition_filter.py # TransitionFilter
├── whale_context/           # Уровень 2
│   ├── contracts.py         # WhaleContextSnapshot, WhaleContextDecision
│   └── lite_evaluator.py    # WhaleContextLite (публичные данные)
├── signal_models/           # Уровень 3
│   ├── protocols.py         # SignalModelProtocol
│   └── trend_continuation.py # TrendContinuationAdapter
├── risk_engine/             # Уровень 4
│   ├── contracts.py         # RiskDecision
│   └── engine.py            # RiskEngine
├── meta_control/            # Уровень 5
│   ├── contracts.py         # MetaStatus
│   └── controller.py        # MetaController
├── decision_flow/           # Оркестрация
│   ├── contracts.py         # DecisionFlowResult
│   └── orchestrator.py      # DecisionFlowOrchestrator
├── ux/                      # UX
│   └── decision_flow_renderer.py
├── dashboard/               # Dashboard (экран состояния рынка)
│   ├── contracts.py         # DashboardSnapshot
│   ├── builder.py           # DashboardBuilder
│   └── renderer.py          # DashboardRenderer
├── legal/                   # Юридика
│   ├── disclaimers.py
│   └── acceptance.py
└── integration/             # Интеграция с существующим кодом
    └── scan_adapter.py      # ScanPipelineAdapter
```

## Тесты

| Модуль | Файл | Тестов |
|--------|------|--------|
| Data Snapshot | `tests/test_data_snapshot.py` | 8 |
| Market Regime Gate | `tests/test_market_regime_gate.py` | 11 |
| Risk Engine | `tests/test_risk_engine.py` | 10 |
| Meta Control | `tests/test_meta_control.py` | 11 |
| Decision Flow | `tests/test_decision_flow.py` | 9 |
| Dashboard | `tests/test_dashboard.py` | 19 |
| **ИТОГО** | | **68 тестов ✅** |
