#!/bin/bash
# Скрипт для мониторинга процесса обучения модели

LOG_FILE="/home/vlad/Рабочий стол/telegrammbot/logs/bot_$(date +%Y-%m-%d).log"
TRAIN_PID=$(pgrep -f "python.*train" | head -1)

if [ -z "$TRAIN_PID" ]; then
    echo "❌ Процесс обучения не найден!"
    exit 1
fi

echo "═══════════════════════════════════════════════════════════"
echo "📊 МОНИТОРИНГ ОБУЧЕНИЯ МОДЕЛИ"
echo "═══════════════════════════════════════════════════════════"
echo ""

while true; do
    clear
    echo "═══════════════════════════════════════════════════════════"
    echo "📊 МОНИТОРИНГ ОБУЧЕНИЯ МОДЕЛИ - $(date +%H:%M:%S)"
    echo "═══════════════════════════════════════════════════════════"
    echo ""
    
    # Статус процесса
    echo "🔄 СТАТУС ПРОЦЕССА (PID: $TRAIN_PID):"
    ps -p $TRAIN_PID -o etime,pcpu,pmem,cmd 2>/dev/null | tail -1
    echo ""
    
    # Прогресс загрузки (730 дней)
    LOADED_730=$(grep "Fetched.*17532" "$LOG_FILE" | grep "$(date +%Y-%m-%d)" | wc -l)
    echo "📈 ПРОГРЕСС ЗАГРУЗКИ (730 дней):"
    echo "   Загружено символов: $LOADED_730 / 20"
    echo ""
    
    # Последние загруженные символы
    echo "📋 ПОСЛЕДНИЕ ЗАГРУЖЕННЫЕ СИМВОЛЫ:"
    grep "Fetched.*17532" "$LOG_FILE" | grep "$(date +%Y-%m-%d)" | tail -3 | sed 's/.*Fetched/Fetched/' | sed 's/for/→/'
    echo ""
    
    # Текущее действие
    echo "⚡ ТЕКУЩЕЕ ДЕЙСТВИЕ:"
    tail -5 "$LOG_FILE" | grep -E "(Fetching|Fetched|ERROR|Model trained|Training)" | tail -1 | sed 's/.*INFO.*|/  /' | sed 's/.*ERROR.*|/  ❌ /' | sed 's/.*WARNING.*|/  ⚠️  /'
    echo ""
    
    # Ошибки
    ERRORS_TODAY=$(grep "ERROR.*dapi" "$LOG_FILE" | grep "$(date +%Y-%m-%d)" | wc -l)
    if [ "$ERRORS_TODAY" -gt 0 ]; then
        echo "⚠️  ОШИБКИ dapi сегодня: $ERRORS_TODAY"
        echo "   Последняя ошибка:"
        grep "ERROR.*dapi" "$LOG_FILE" | grep "$(date +%Y-%m-%d)" | tail -1 | sed 's/.*ERROR.*|/   /'
    else
        echo "✅ Ошибок dapi нет"
    fi
    echo ""
    
    # Оценка времени
    if [ "$LOADED_730" -gt 0 ] && [ "$LOADED_730" -lt 20 ]; then
        REMAINING=$((20 - $LOADED_730))
        ESTIMATED=$((REMAINING * 2))
        echo "⏱️  ОЦЕНКА:"
        echo "   Осталось символов: $REMAINING"
        echo "   Примерное время: ~$ESTIMATED минут"
    fi
    
    echo ""
    echo "═══════════════════════════════════════════════════════════"
    echo "Обновление каждые 5 секунд... (Ctrl+C для выхода)"
    
    sleep 5
done



