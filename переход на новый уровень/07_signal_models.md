🧠 ЧАСТЬ I. SIGNAL MODELS (АЛЬФА-БЛОК)

---
## 📋 Статус реализации (2026-01-03) — ОБНОВЛЕНО

### Signal Models
- [x] TrendContinuation (основная) — ✅ РЕАЛИЗОВАНО `src/strategy/ml_engine/model.py`
- [ ] Pullback (опционально) — ❌ НЕ РЕАЛИЗОВАНО (optional)
- [ ] Breakout (выключен) — ❌ НЕ РЕАЛИЗОВАНО (optional)

### Интерфейс
- [x] SignalModel Protocol — ✅ РЕАЛИЗОВАНО `src/level_up/signal_models/protocols.py`
- [x] TrendContinuationAdapter — ✅ РЕАЛИЗОВАНО `src/level_up/signal_models/trend_continuation.py`
- [x] SignalCandidate контракт — ✅ РЕАЛИЗОВАНО `src/signals/generator/signal_generator.py`

### Правила
- [x] HOLD = валидный результат — ✅ РЕАЛИЗОВАНО
- [x] ML не знает про риск — ✅ РЕАЛИЗОВАНО (проверка риска — отдельный уровень)

---

Главный принцип (зафиксировать)

Сигнал — это не приказ.
Сигнал — это гипотеза,
допущенная ТОЛЬКО в правильном контексте.

Поэтому:

❌ много моделей — плохо

❌ универсальная модель — ошибка

✅ 2–3 специализированных модели — оптимум

🧩 Общая архитектура сигналов
SignalModel:
  input: MarketRegime + WhaleContext + MarketData
  output: SignalCandidate | None


❗ SignalModel НИКОГДА не проверяет риск
❗ Она только говорит: “в этом режиме ИНОГДА это работало”

🔹 SIGNAL MODEL №1 — TREND CONTINUATION

(основная, самая безопасная)

🎯 Назначение

Работать только в устойчивом тренде,
брать среднюю часть движения,
избегать экстремумов.

✅ Условия активации
MarketRegime:
  trend == UP or DOWN
  volatility == LOW or MED
  transition == NO

WhaleContext:
  risk != HIGH


Если хоть одно ❌ → модель молчит.

📥 Входные данные

EMA slope (50 / 200)

Pullback depth

Volume confirmation

ATR normalized

📤 Выход
SignalCandidate:
  direction: LONG / SHORT
  confidence: 0.55 – 0.75
  model: TREND_CONT


❗ confidence > 0.8 запрещён
(слишком самоуверенно = опасно)

📱 UX (пример)
BTCUSDT
Тип: Продолжение тренда
Направление: 📈
Уверенность: 0.69

Контекст:
— Устойчивый тренд
— Риск в норме

🔹 SIGNAL MODEL №2 — PULLBACK / RETRACEMENT

(умный вход, но опаснее)

🎯 Назначение

Искать откаты в тренде,
не ловить дно,
не торговать во флэте.

✅ Условия активации
MarketRegime:
  trend == YES
  volatility == LOW or MED

WhaleContext:
  bias != против направления
  risk != HIGH

📥 Входные данные

RSI pullback

Distance to EMA

Volume contraction

Candle structure

📤 Выход
SignalCandidate:
  direction: trend_direction
  confidence: 0.50 – 0.70
  model: PULLBACK

⚠️ Ограничения

❌ фьючерсы с высоким плечом

❌ высокая волатильность

❌ переходные рынки

📱 UX
ETHUSDT
Тип: Откат в тренде
Направление: 📈
Уверенность: 0.63

Примечание:
Повышенный риск. Не входить без стопа.

🔹 SIGNAL MODEL №3 — BREAKOUT (OPTIONAL, PRO)
🎯 Назначение

Работать редко,
только при подтверждённом накоплении.

✅ Условия активации
MarketRegime:
  structure == RANGE
  volatility == LOW

WhaleContext:
  stablecoin inflow ↑
  OI stable

📤 Выход
SignalCandidate:
  direction: LONG / SHORT
  confidence: 0.55 – 0.65
  model: BREAKOUT


❗ По умолчанию выключена
❗ Только для PRO

🧠 ВАЖНОЕ ПРАВИЛО (КРИТИЧНО)

HOLD / NO SIGNAL — это корректный результат.

Если:

MarketRegime запрещает

WhaleContext опасен

Риск высокий

👉 система должна молчать

