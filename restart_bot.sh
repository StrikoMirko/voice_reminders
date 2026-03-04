#!/bin/bash
cd "$(dirname "$0")"

PID_FILE=".bot.pid"

if [ -f "$PID_FILE" ]; then
    PID=$(cat "$PID_FILE")
    if kill -0 "$PID" 2>/dev/null; then
        echo "Stopping bot (PID: $PID)..."
        kill "$PID"
        sleep 2
    fi
    rm -f "$PID_FILE"
fi

mkdir -p logs audio_cache data

echo "Starting Brain Dump Bot..."
nohup python3 main.py >> logs/bot_output.log 2>&1 &
echo $! > "$PID_FILE"
echo "Bot started (PID: $!)"
echo "Logs: tail -f logs/bot_output.log"
