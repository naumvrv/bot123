DECISION-FLOW NAUM
(Единый источник истины)

---
## 📋 Статус реализации (2026-01-03) — ОБНОВЛЕНО

### Уровни принятия решений
- [x] [0] Data Snapshot — ✅ РЕАЛИЗОВАНО `src/level_up/data_snapshot/contracts.py`, `builder.py`
- [x] [1] Market Regime — ✅ РЕАЛИЗОВАНО `src/analysis/regime_detector/detector.py`, `src/level_up/market_regime_gate/`
- [x] [2] Whale Context — ✅ РЕАЛИЗОВАНО (Lite) `src/level_up/whale_context/lite_evaluator.py`, контракты готовы
- [x] [3] Signal Model — ✅ РЕАЛИЗОВАНО `src/strategy/ml_engine/model.py`, `src/level_up/signal_models/`
- [x] [4] Risk Engine — ✅ РЕАЛИЗОВАНО `src/level_up/risk_engine/`, статусы ALLOW/BLOCK/LIMIT
- [x] [5] Meta Control — ✅ РЕАЛИЗОВАНО `src/level_up/meta_control/`

### Финальный результат
- [x] Статусы ALLOW / BLOCK / LIMIT / HOLD — ✅ РЕАЛИЗОВАНО `src/level_up/decision_flow/contracts.py`
- [x] HOLD как валидный результат — ✅ РЕАЛИЗОВАНО

### Иерархия решений
- [x] "allowed=false → ничего дальше" — ✅ РЕАЛИЗОВАНО через `MarketRegimeGate.evaluate_snapshot()`
- [x] DecisionFlowOrchestrator — ✅ РЕАЛИЗОВАНО `src/level_up/decision_flow/orchestrator.py`

---

Главный принцип

Ни один сигнал не существует сам по себе.
Сигнал — это запрос.
Решение — это результат фильтрации.

🧩 УРОВНИ ПРИНЯТИЯ РЕШЕНИЙ (ИЕРАРХИЯ)
[0] Data Snapshot
[1] Market Regime
[2] Whale Context
[3] Signal Model
[4] Risk Engine
[5] Meta Control
→ Result (ALLOW / BLOCK / LIMIT)


❗ Каждый следующий уровень может отменить предыдущий
❗ Ни один уровень не может “продавить” решение выше

🧱 УРОВЕНЬ 0 — DATA SNAPSHOT

(пользователь этого не видит напрямую)

Собирается в один момент времени:

Цена, объём

Волатильность

Funding, OI

On-chain агрегаты (киты)

Ликвидации

📌 Важно:
все решения принимаются только на этом снапшоте,
никаких “догоняющих” пересчётов.

🧱 УРОВЕНЬ 1 — MARKET REGIME

(самый жёсткий фильтр)

Вопрос:

ИМЕЕТ ЛИ СМЫСЛ ТОРГОВАТЬ СЕЙЧАС ВООБЩЕ?

Выход:
market_regime:
  trend: yes / no
  volatility: low / medium / high
  allowed: true / false

Примеры:

❌ Флэт + высокая волатильность → allowed = false

❌ Смена тренда → allowed = false

✅ Чистый тренд → allowed = true

В UX:
🔴 Торговля сейчас НЕ рекомендована
Причина: неблагоприятный режим рынка

🧱 УРОВЕНЬ 2 — WHALE CONTEXT

(контекст, а не сигнал)

Вопрос:

Повышен ли системный риск из-за действий крупных игроков?

Выход:
whale_context:
  bias: bullish / bearish / neutral
  risk: low / medium / high

Примеры:

Funding ↑ + inflow на биржи ↑ → risk = high

Stablecoin inflow + outflow BTC → bias = bullish

Важно:

risk = high НЕ даёт сигнал

но может запретить сделку

В UX:
🐳 Киты активны
Риск повышен

🧱 УРОВЕНЬ 3 — SIGNAL MODEL

(поиск возможности)

Вопрос:

ЕСТЬ ЛИ СЦЕНАРИЙ С EDGE В ЭТОМ РЕЖИМЕ?

Примеры моделей:

Trend continuation

Pullback

Volatility breakout

Выход:
signal_candidate:
  direction: long / short
  confidence: 0.00 – 1.00
  model_id


⚠️ Если нет сигнала — это нормально
⚠️ HOLD = валидный результат

В UX:
📈 Сценарий найден
Уверенность: 0.71

🧱 УРОВЕНЬ 4 — RISK ENGINE

(главный защитник капитала)

Вопрос:

МОЖЕМ ЛИ МЫ СЕБЕ ПОЗВОЛИТЬ ЭТУ СДЕЛКУ?

Проверяет:

тип рынка (спот / фьючи)

плечо

волатильность

корреляцию

лимиты

whale_risk

Выход:
risk_decision:
  status: allow / block / limit
  reason

Примеры:

❌ Хороший сигнал, но funding опасный → block

🟡 Разрешено, но только малым объёмом → limit

В UX:
❌ Сигнал отменён риск-менеджментом
Причина: повышенный системный риск

🧱 УРОВЕНЬ 5 — META CONTROL

(здоровье системы)

Вопрос:

МОЖНО ЛИ СЕЙЧАС ДОВЕРЯТЬ ЭТОЙ МОДЕЛИ?

Смотрит:

последние N сделок

expectancy

drawdown

серию ошибок

Выход:
meta_status:
  model_enabled: true / false
  cooldown: hours

Пример:

8 плохих сделок → модель заморожена на 48ч

В UX (PREMIUM / PRO):
⚠️ Модель временно отключена
Причина: ухудшение статистики

🟢 ФИНАЛЬНЫЙ РЕЗУЛЬТАТ
Возможные статусы:
✅ ALLOW
Сценарий разрешён
Риск в допустимых пределах

🟡 LIMIT
Разрешено с ограничениями
Только спот / малый объём

❌ BLOCK
Сценарий отменён
Причина: риск > допустимого

🧠 ПОЧЕМУ ЭТО СИЛЬНО (ВАЖНО ОСОЗНАТЬ)

Большинство ботов:

Сигнал → Сделка


NAUM:

Контекст → Разрешение → Сценарий → Риск → Решение


👉 Это архитектура фонда, а не телеграм-сигналки.

🧩 КАК ЭТО ВЫГЛЯДИТ ДЛЯ РАЗНЫХ УРОВНЕЙ
🟢 Новичок

видит: статус + объяснение

не видит внутренних цифр

🔵 Продвинутый

видит: confidence + причины

🔴 Профи

видит:
Regime | WhaleRisk | RiskEngine | Meta



