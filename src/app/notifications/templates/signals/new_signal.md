{{ direction_emoji }} *{{ symbol }}* | {{ timeframe }} | *{{ direction }}*

━━━━━━━━━━━━━━━━━━━━━

📊 *Confidence:* `{{ confidence }}`
⚖️ *R:R:* `1:{{ risk_reward }}`

*Entry Zone:*
• Цена: `{{ entry_price }}`
• Зона: `{{ entry_zone_low }}` — `{{ entry_zone_high }}`

🛑 *Stop Loss:* `{{ stop_loss }}`

🎯 *Take Profits:*
• TP1: `{{ tp1 }}`
• TP2: `{{ tp2 }}`
• TP3: `{{ tp3 }}`

*Reason:*
{% for reason in reasons %}
• {{ reason }}
{% endfor %}

🤖 Model: `{{ model_version }}`


