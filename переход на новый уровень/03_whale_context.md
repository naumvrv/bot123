---
## 📋 Статус реализации (2026-01-03) — ОБНОВЛЕНО

### ⚠️ BLOCKED (full version) — ожидает платные источники данных (exchange flows / stablecoin flows)

### 5 сигналов напряжения
- [ ] (blocked) Exchange Flows (inflow/outflow) — ❌ BLOCKED (требует платных API)
- [x] Funding Pressure — ✅ РЕАЛИЗОВАНО `src/data/collectors/*.py` (`fetch_funding_rate()`)
- [x] OI Divergence — ✅ РЕАЛИЗОВАНО `src/level_up/whale_context/lite_evaluator.py`
- [ ] (blocked) Liquidation Risk — ❌ BLOCKED (требует платных API)
- [ ] (blocked) Stablecoin Flows — ❌ BLOCKED (требует платных API)

### Контракты
- [x] WhaleContextSnapshot — ✅ РЕАЛИЗОВАНО `src/level_up/whale_context/contracts.py`
- [x] WhaleContextDecision (bias + risk) — ✅ РЕАЛИЗОВАНО `src/level_up/whale_context/contracts.py`

### Реализация
- [x] WhaleContextLite (публичные данные) — ✅ РЕАЛИЗОВАНО `src/level_up/whale_context/lite_evaluator.py`

### Ключевое правило
- [x] "risk=HIGH → сделки запрещены" — ✅ РЕАЛИЗОВАНО через `WhaleContextLiteEvaluator.evaluate()` и `DecisionFlowOrchestrator`

---

🐳 ЧАСТЬ II. WHALE CONTEXT
(повышен ли системный риск)

❗ Whale Context НИКОГДА не даёт вход
Он либо:

разрешает доверять рынку

либо повышает осторожность

либо запрещает сделки

🧱 Whale Context = 5 сигналов напряжения
WhaleContext =
  ExchangeFlows
+ FundingPressure
+ OI Divergence
+ LiquidationRisk
+ StablecoinFlows

1️⃣ Exchange Flows (ключевой)
Данные:

BTC / ETH inflow

outflow

net flow

Логика:
net_flow > threshold → RISK_UP


Интерпретация:

inflow ↑ → готовность к продаже

outflow ↑ → накопление

2️⃣ Funding Pressure (фьючерсы)
if funding > historical 80%:
  funding_risk = HIGH


❌ HIGH → лонги запрещены

3️⃣ Open Interest Divergence
OI ↑
Price ↔
→ leveraged buildup


❗ Очень опасно

4️⃣ Liquidation Risk

Используем:

cluster ликвидаций

distance до них

Если цена рядом → ❌

5️⃣ Stablecoin Flows
USDT / USDC inflow ↑
→ buying power ↑


⚠️ Это НЕ сигнал, а разрешение

📤 Итог Whale Context
WhaleContext:
  bias: BULLISH
  risk: MEDIUM


или

WhaleContext:
  bias: NEUTRAL
  risk: HIGH

📱 UX
🐳 Киты:
Контекст: Нейтральный
Риск: 🔴 Повышенный

Рекомендация:
Избегать активных сделок

🧠 КАК ЭТО РАБОТАЕТ ВМЕСТЕ
Условие допуска сделки:
MarketRegime.allowed == TRUE
AND WhaleContext.risk != HIGH
AND RiskEngine.allow == TRUE


❗ Три "ДА" одновременно
Если одно "НЕТ" → сделки нет

🐳 ЧАСТЬ II. WHALE CONTEXT
(повышен ли системный риск)

❗ Whale Context НИКОГДА не даёт вход
Он либо:

разрешает доверять рынку

либо повышает осторожность

либо запрещает сделки

🧱 Whale Context = 5 сигналов напряжения
WhaleContext =
  ExchangeFlows
+ FundingPressure
+ OI Divergence
+ LiquidationRisk
+ StablecoinFlows

1️⃣ Exchange Flows (ключевой)
Данные:

BTC / ETH inflow

outflow

net flow

Логика:
net_flow > threshold → RISK_UP


Интерпретация:

inflow ↑ → готовность к продаже

outflow ↑ → накопление

2️⃣ Funding Pressure (фьючерсы)
if funding > historical 80%:
  funding_risk = HIGH


❌ HIGH → лонги запрещены

3️⃣ Open Interest Divergence
OI ↑
Price ↔
→ leveraged buildup


❗ Очень опасно

4️⃣ Liquidation Risk

Используем:

cluster ликвидаций

distance до них

Если цена рядом → ❌

5️⃣ Stablecoin Flows
USDT / USDC inflow ↑
→ buying power ↑


⚠️ Это НЕ сигнал, а разрешение

📤 Итог Whale Context
WhaleContext:
  bias: BULLISH
  risk: MEDIUM


или

WhaleContext:
  bias: NEUTRAL
  risk: HIGH

📱 UX
🐳 Киты:
Контекст: Нейтральный
Риск: 🔴 Повышенный

Рекомендация:
Избегать активных сделок

🧠 КАК ЭТО РАБОТАЕТ ВМЕСТЕ
Условие допуска сделки:
MarketRegime.allowed == TRUE
AND WhaleContext.risk != HIGH
AND RiskEngine.allow == TRUE


❗ Три “ДА” одновременно
Если одно “НЕТ” → сделки нет

