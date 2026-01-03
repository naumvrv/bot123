---
## 📋 Статус реализации (2026-01-03) — ОБНОВЛЕНО

### 4 независимых фильтра
- [x] Trend Filter (EMA50/200 + ADX) — ✅ РЕАЛИЗОВАНО `src/analysis/regime_detector/detector.py`
- [x] Volatility Filter (ATR percentile) — ✅ РЕАЛИЗОВАНО `src/analysis/regime_detector/detector.py`
- [x] Structure Filter (Range width, HH/HL) — ✅ РЕАЛИЗОВАНО `src/level_up/market_regime_gate/structure_filter.py`
- [x] Transition Filter (смена режима) — ✅ РЕАЛИЗОВАНО `src/level_up/market_regime_gate/transition_filter.py`

### Контракты
- [x] RegimeSnapshot (FACTS-only) — ✅ РЕАЛИЗОВАНО `src/analysis/contracts.py`
- [x] MarketRegimeDecision (allowed + reasons) — ✅ РЕАЛИЗОВАНО `src/level_up/market_regime_gate/contracts.py`

### Ключевое правило
- [x] "allowed=false → ничего дальше не вызывается" — ✅ РЕАЛИЗОВАНО через `MarketRegimeGate.evaluate_snapshot()`

### UX отображение
- [x] Режим рынка в dashboard — ✅ РЕАЛИЗОВАНО `src/level_up/dashboard/`

---

MARKET REGIME
(можно ли вообще торговать)
🎯 Цель Market Regime

Ответить на один вопрос:

Есть ли у рынка СТРУКТУРА,
в которой имеет смысл рисковать капиталом?

Если нет структуры → ВСЁ ОТКЛЮЧАЕТСЯ
Никакие сигналы, никакие киты, никакие модели.

🧱 Market Regime = 4 независимых фильтра
MarketRegime = 
  TrendFilter
+ VolatilityFilter
+ StructureFilter
+ TransitionFilter


Каждый фильтр:

простой

объяснимый

дешёвый по вычислениям

не ML

1️⃣ Trend Filter (есть ли направленность)
Используем:

EMA(50)

EMA(200)

ADX(14)

Логика:
trend_up = EMA50 > EMA200
trend_strength = ADX > 20

Выход:

TREND_UP

TREND_DOWN

NO_TREND

❌ Если NO_TREND → фьючерсы запрещены
🟡 Спот — только осторожно

2️⃣ Volatility Filter (опасно ли сейчас)
Используем:

ATR(14)

ATR percentile (относительно 6–12 месяцев)

Логика:
vol = ATR_percentile

if vol > 80% → HIGH
if 40–80% → MED
if <40% → LOW

Интерпретация:

HIGH → ❌ входы запрещены

MED → 🟡 ограничения

LOW → 🟢 нормально

3️⃣ Structure Filter (есть ли рынок, а не шум)
Используем:

Range width

HH / HL структура

Volume consistency

Простая логика:

если цена в узком диапазоне
и объём падает → RANGE


❌ RANGE + HIGH VOL → абсолютный запрет

4️⃣ Transition Filter (самый важный)

👉 Убивает больше депозитов, чем всё остальное

Цель:

определить момент смены режима

Признаки:

резкий рост ATR

слом EMA

spike объёма

Логика:
если смена тренда < N свечей назад
→ TRANSITION


❌ TRANSITION → ЗАПРЕТ ТОРГОВЛИ

📤 Итог Market Regime (пример)
MarketRegime:
  trend: UP
  volatility: MED
  structure: TREND
  transition: NO
  allowed: YES

📱 UX ОТОБРАЖЕНИЕ
📊 Режим рынка:
Тренд: 🟢 Восходящий
Волатильность: 🟡 Средняя
Структура: 🟢 Устойчивая

🟢 Торговля разрешена


или

🔴 Торговля запрещена
Причина: смена режима рынка

ЧАСТЬ I. MARKET REGIME
(можно ли вообще торговать)
🎯 Цель Market Regime

Ответить на один вопрос:

Есть ли у рынка СТРУКТУРА,
в которой имеет смысл рисковать капиталом?

Если нет структуры → ВСЁ ОТКЛЮЧАЕТСЯ
Никакие сигналы, никакие киты, никакие модели.

🧱 Market Regime = 4 независимых фильтра
MarketRegime = 
  TrendFilter
+ VolatilityFilter
+ StructureFilter
+ TransitionFilter


Каждый фильтр:

простой

объяснимый

дешёвый по вычислениям

не ML

1️⃣ Trend Filter (есть ли направленность)
Используем:

EMA(50)

EMA(200)

ADX(14)

Логика:
trend_up = EMA50 > EMA200
trend_strength = ADX > 20

Выход:

TREND_UP

TREND_DOWN

NO_TREND

❌ Если NO_TREND → фьючерсы запрещены
🟡 Спот — только осторожно

2️⃣ Volatility Filter (опасно ли сейчас)
Используем:

ATR(14)

ATR percentile (относительно 6–12 месяцев)

Логика:
vol = ATR_percentile

if vol > 80% → HIGH
if 40–80% → MED
if <40% → LOW

Интерпретация:

HIGH → ❌ входы запрещены

MED → 🟡 ограничения

LOW → 🟢 нормально

3️⃣ Structure Filter (есть ли рынок, а не шум)
Используем:

Range width

HH / HL структура

Volume consistency

Простая логика:

если цена в узком диапазоне
и объём падает → RANGE


❌ RANGE + HIGH VOL → абсолютный запрет

4️⃣ Transition Filter (самый важный)

👉 Убивает больше депозитов, чем всё остальное

Цель:

определить момент смены режима

Признаки:

резкий рост ATR

слом EMA

spike объёма

Логика:
если смена тренда < N свечей назад
→ TRANSITION


❌ TRANSITION → ЗАПРЕТ ТОРГОВЛИ

📤 Итог Market Regime (пример)
MarketRegime:
  trend: UP
  volatility: MED
  structure: TREND
  transition: NO
  allowed: YES

📱 UX ОТОБРАЖЕНИЕ
📊 Режим рынка:
Тренд: 🟢 Восходящий
Волатильность: 🟡 Средняя
Структура: 🟢 Устойчивая

🟢 Торговля разрешена


или

🔴 Торговля запрещена
Причина: смена режима рынка

