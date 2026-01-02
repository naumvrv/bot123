#!/bin/bash
# Подробный мониторинг процесса обучения модели

LOG_FILE="/home/vlad/Рабочий стол/telegrammbot/logs/bot_$(date +%Y-%m-%d).log"
TRAIN_PID=$(pgrep -f "python.*train" | head -1)

if [ -z "$TRAIN_PID" ]; then
    echo "❌ Процесс обучения не найден!"
    exit 1
fi

echo "═══════════════════════════════════════════════════════════"
echo "📊 ПОДРОБНЫЙ МОНИТОРИНГ ОБУЧЕНИЯ МОДЕЛИ"
echo "═══════════════════════════════════════════════════════════"
echo ""

while true; do
    clear
    echo "═══════════════════════════════════════════════════════════"
    echo "📊 ПОДРОБНЫЙ МОНИТОРИНГ - $(date +%H:%M:%S)"
    echo "═══════════════════════════════════════════════════════════"
    echo ""
    
    # Статус процесса
    echo "🔄 СТАТУС ПРОЦЕССА (PID: $TRAIN_PID):"
    if ps -p $TRAIN_PID > /dev/null 2>&1; then
        ps -p $TRAIN_PID -o etime,pcpu,pmem,cmd 2>/dev/null | tail -1
        echo "   ✓ Процесс активен"
    else
        echo "   ✗ Процесс завершен или не найден"
    fi
    echo ""
    
    # Текущий символ (ищем последний "Fetching" или "Starting fetch")
    echo "📋 ТЕКУЩИЙ СИМВОЛ:"
    CURRENT_SYMBOL=$(grep -E "(Starting fetch|Fetching)" "$LOG_FILE" | grep "$(date +%Y-%m-%d)" | tail -1 | grep -oE "\[[0-9]+/[0-9]+\].*" | head -1)
    if [ -n "$CURRENT_SYMBOL" ]; then
        echo "   $CURRENT_SYMBOL"
    else
        echo "   (не определен)"
    fi
    echo ""
    
    # Прогресс загрузки (730 дней = 17532 свечи)
    LOADED_730=$(grep "Fetched.*17532" "$LOG_FILE" | grep "$(date +%Y-%m-%d)" | wc -l)
    LOADED_365=$(grep "Fetched.*732" "$LOG_FILE" | grep "$(date +%Y-%m-%d)" | wc -l)
    TOTAL_LOADED=$((LOADED_730 + LOADED_365))
    
    echo "📈 ПРОГРЕСС ЗАГРУЗКИ:"
    echo "   Загружено символов: $TOTAL_LOADED"
    echo "   (730 дней: $LOADED_730, 365 дней: $LOADED_365)"
    echo ""
    
    # Последние 5 загруженных символов
    echo "📋 ПОСЛЕДНИЕ ЗАГРУЖЕННЫЕ СИМВОЛЫ:"
    grep -E "✓ Successfully fetched|Fetched.*candles" "$LOG_FILE" | grep "$(date +%Y-%m-%d)" | tail -5 | sed 's/.*INFO.*|/   /' | sed 's/\[.*\] //'
    echo ""
    
    # Текущее действие (последние 3 строки лога)
    echo "⚡ ТЕКУЩЕЕ ДЕЙСТВИЕ (последние 3 строки):"
    tail -3 "$LOG_FILE" | sed 's/.*INFO.*|/   [INFO] /' | sed 's/.*ERROR.*|/   [ERROR] /' | sed 's/.*WARNING.*|/   [WARN] /' | sed 's/.*DEBUG.*|/   [DEBUG] /'
    echo ""
    
    # Ошибки и таймауты
    ERRORS_TODAY=$(grep "ERROR" "$LOG_FILE" | grep "$(date +%Y-%m-%d)" | wc -l)
    TIMEOUTS_TODAY=$(grep -i "timeout\|TIMEOUT" "$LOG_FILE" | grep "$(date +%Y-%m-%d)" | wc -l)
    
    echo "⚠️  ОШИБКИ И ПРОБЛЕМЫ:"
    echo "   Всего ошибок сегодня: $ERRORS_TODAY"
    echo "   Таймаутов сегодня: $TIMEOUTS_TODAY"
    
    if [ "$TIMEOUTS_TODAY" -gt 0 ]; then
        echo ""
        echo "   Последние таймауты:"
        grep -i "timeout\|TIMEOUT" "$LOG_FILE" | grep "$(date +%Y-%m-%d)" | tail -3 | sed 's/.*ERROR.*|/     /'
    fi
    
    if [ "$ERRORS_TODAY" -gt 0 ] && [ "$ERRORS_TODAY" -le 10 ]; then
        echo ""
        echo "   Последние ошибки:"
        grep "ERROR" "$LOG_FILE" | grep "$(date +%Y-%m-%d)" | tail -3 | sed 's/.*ERROR.*|/     /'
    fi
    echo ""
    
    # Статистика по MATIC (если есть)
    MATIC_LOGS=$(grep -i "MATIC" "$LOG_FILE" | grep "$(date +%Y-%m-%d)" | wc -l)
    if [ "$MATIC_LOGS" -gt 0 ]; then
        echo "🔍 СТАТИСТИКА ПО MATIC:"
        echo "   Записей в логах: $MATIC_LOGS"
        MATIC_SUCCESS=$(grep -i "MATIC.*✓\|MATIC.*Successfully" "$LOG_FILE" | grep "$(date +%Y-%m-%d)" | wc -l)
        MATIC_ERROR=$(grep -i "MATIC.*✗\|MATIC.*ERROR\|MATIC.*TIMEOUT" "$LOG_FILE" | grep "$(date +%Y-%m-%d)" | wc -l)
        echo "   Успешных: $MATIC_SUCCESS"
        echo "   Ошибок/таймаутов: $MATIC_ERROR"
        
        if [ "$MATIC_ERROR" -gt 0 ]; then
            echo ""
            echo "   Последние проблемы с MATIC:"
            grep -i "MATIC.*✗\|MATIC.*ERROR\|MATIC.*TIMEOUT" "$LOG_FILE" | grep "$(date +%Y-%m-%d)" | tail -2 | sed 's/.*ERROR.*|/     /' | sed 's/.*INFO.*|/     /'
        fi
        echo ""
    fi
    
    # Оценка времени
    if [ "$TOTAL_LOADED" -gt 0 ] && [ "$TOTAL_LOADED" -lt 20 ]; then
        REMAINING=$((20 - $TOTAL_LOADED))
        # Примерная оценка: 2 минуты на символ для 730 дней
        ESTIMATED=$((REMAINING * 2))
        echo "⏱️  ОЦЕНКА:"
        echo "   Осталось символов: $REMAINING"
        echo "   Примерное время: ~$ESTIMATED минут"
        echo ""
    fi
    
    # Фазы обучения
    echo "📊 ФАЗЫ ОБУЧЕНИЯ:"
    if grep -q "PHASE 1" "$LOG_FILE" | grep "$(date +%Y-%m-%d)"; then
        echo "   ✓ PHASE 1: Сбор данных"
    fi
    if grep -q "PHASE 2" "$LOG_FILE" | grep "$(date +%Y-%m-%d)"; then
        echo "   ✓ PHASE 2: Feature engineering"
    fi
    if grep -q "PHASE 3" "$LOG_FILE" | grep "$(date +%Y-%m-%d)"; then
        echo "   ✓ PHASE 3: Балансировка"
    fi
    if grep -q "PHASE 4" "$LOG_FILE" | grep "$(date +%Y-%m-%d)"; then
        echo "   ✓ PHASE 4: Обучение модели"
    fi
    if grep -q "TRAINING COMPLETE" "$LOG_FILE" | grep "$(date +%Y-%m-%d)"; then
        echo ""
        echo "   ✅ ОБУЧЕНИЕ ЗАВЕРШЕНО!"
    fi
    echo ""
    
    echo "═══════════════════════════════════════════════════════════"
    echo "Обновление каждые 3 секунды... (Ctrl+C для выхода)"
    
    sleep 3
done



