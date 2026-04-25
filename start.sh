#!/bin/bash

# Jokebox Startup Script for Raspberry Pi
# This script starts the Jokebox server and optionally opens the browser in kiosk mode

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Configuration
PORT=${JOKEBOX_PORT:-8000}
HOST=${JOKEBOX_HOST:-0.0.0.0}
KIOSK_MODE=${JOKEBOX_KIOSK:-true}
BROWSER=${JOKEBOX_BROWSER:-chromium-browser}

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}🎵 Starting Jokebox...${NC}"

# Check if virtual environment exists
if [ -d ".venv" ]; then
    echo -e "${YELLOW}Activating virtual environment...${NC}"
    source .venv/bin/activate
elif [ -d "venv" ]; then
    echo -e "${YELLOW}Activating virtual environment...${NC}"
    source venv/bin/activate
fi

# Install dependencies if needed
if ! python -c "import fastapi" 2>/dev/null; then
    echo -e "${YELLOW}Installing dependencies...${NC}"
    uv sync
fi

# Create music directory if it doesn't exist
mkdir -p music
mkdir -p frontend/assets/covers

# Check for VLC
if ! command -v cvlc >/dev/null 2>&1; then
    echo -e "${YELLOW}⚠️  VLC not found. Installing...${NC}"
    sudo apt-get update
    sudo apt-get install -y vlc
fi

# Start the server
echo -e "${GREEN}🚀 Starting server on http://${HOST}:${PORT}${NC}"
python -m uvicorn backend.app.main:app --host "$HOST" --port "$PORT" --reload &
echo $! > .jokebox.pid

# Wait for server to start
sleep 3

# Start browser in kiosk mode if enabled
if [ "$KIOSK_MODE" = "true" ]; then
    echo -e "${GREEN}🖥️  Starting browser in kiosk mode...${NC}"

    # Kill any existing browser instances
    pkill -f "$BROWSER" || true

    # Start browser
    if [ "$BROWSER" = "chromium-browser" ] || [ "$BROWSER" = "chromium" ]; then
        $BROWSER \
            --kiosk \
            --app=http://localhost:$PORT \
            --no-first-run \
            --no-default-browser-check \
            --disable-infobars \
            --disable-session-crashed-bubble \
            --disable-features=TranslateUI \
            --disable-pinch \
            --overscroll-history-navigation=0 \
            --disable-gesture-typing \
            --enable-features=OverlayScrollbar \
            &
    elif [ "$BROWSER" = "firefox" ]; then
        $BROWSER \
            --kiosk \
            http://localhost:$PORT \
            &
    fi
fi

echo -e "${GREEN}✅ Jokebox is running!${NC}"
echo -e "${GREEN}   Web Interface: http://localhost:${PORT}${NC}"
echo -e "${GREEN}   Admin Panel:   http://localhost:${PORT}/admin${NC}"
echo ""
echo -e "${YELLOW}Press Ctrl+C to stop${NC}"

# Wait for interrupt
trap 'echo -e "\n${RED}🛑 Stopping Jokebox...${NC}"; kill $(cat .jokebox.pid) 2>/dev/null || true; rm -f .jokebox.pid; pkill -f "$BROWSER" || true; exit 0' INT

wait
