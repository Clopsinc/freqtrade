#!/bin/bash
# Freqtrade Docker Entrypoint Script
# Handles initialization, database checks, and bot startup

set -e

echo "==================================================="
echo "Freqtrade SOL Strategy - Docker Container Starting"
echo "==================================================="

# Colors for output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Function to print colored messages
print_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# ==================== DATABASE CHECK ====================
if [ -n "$DATABASE_URL" ]; then
    print_info "Checking TimescaleDB connection..."

    # Extract database host from URL (format: postgresql://user:pass@host:port/db)
    DB_HOST=$(echo $DATABASE_URL | sed -n 's/.*@\([^:]*\):.*/\1/p')

    # Wait for database to be ready (max 60 seconds)
    MAX_TRIES=60
    COUNTER=0

    until psql "$DATABASE_URL" -c '\q' 2>/dev/null || [ $COUNTER -eq $MAX_TRIES ]; do
        COUNTER=$((COUNTER+1))
        print_warn "Waiting for TimescaleDB at $DB_HOST... ($COUNTER/$MAX_TRIES)"
        sleep 1
    done

    if [ $COUNTER -eq $MAX_TRIES ]; then
        print_error "Could not connect to TimescaleDB after $MAX_TRIES seconds"
        print_error "Please check your database configuration and ensure TimescaleDB is running"
        exit 1
    fi

    print_info "✓ TimescaleDB connection successful!"

    # Check if TimescaleDB extension is enabled
    if psql "$DATABASE_URL" -tAc "SELECT 1 FROM pg_extension WHERE extname='timescaledb';" | grep -q 1; then
        print_info "✓ TimescaleDB extension is enabled"
    else
        print_warn "TimescaleDB extension not found - running as regular PostgreSQL"
    fi
else
    print_info "No DATABASE_URL set - using SQLite"
fi

# ==================== API KEYS CHECK ====================
if [ -n "$BINANCE_API_KEY" ] && [ -n "$BINANCE_SECRET" ]; then
    print_info "✓ Binance API credentials found"

    # Update config file with API keys if they're empty
    CONFIG_FILE="${1#*=}"
    if [ -f "$CONFIG_FILE" ]; then
        # Use Python to safely update JSON (avoiding jq dependency)
        python3 -c "
import json
import sys
import os

config_file = '$CONFIG_FILE'
try:
    with open(config_file, 'r') as f:
        config = json.load(f)

    # Update API keys if they're empty
    if config.get('exchange', {}).get('key', '') == '':
        config['exchange']['key'] = os.environ.get('BINANCE_API_KEY', '')
    if config.get('exchange', {}).get('secret', '') == '':
        config['exchange']['secret'] = os.environ.get('BINANCE_SECRET', '')

    # Update Telegram if provided
    if os.environ.get('TELEGRAM_TOKEN'):
        config.setdefault('telegram', {})
        config['telegram']['token'] = os.environ['TELEGRAM_TOKEN']
        config['telegram']['chat_id'] = os.environ.get('TELEGRAM_CHAT_ID', '')
        config['telegram']['enabled'] = True

    with open(config_file, 'w') as f:
        json.dump(config, f, indent=2)

    print('✓ Config file updated with environment variables')
except Exception as e:
    print(f'Warning: Could not update config file: {e}', file=sys.stderr)
"
    fi
else
    print_warn "No Binance API credentials found in environment"
    print_warn "Make sure to set them in your config file or .env"
fi

# ==================== TELEGRAM CHECK ====================
if [ -n "$TELEGRAM_TOKEN" ]; then
    print_info "✓ Telegram bot token found"
else
    print_info "No Telegram token - notifications disabled"
fi

# ==================== DATA DIRECTORY CHECK ====================
DATA_DIR="/freqtrade/user_data/data"
if [ ! -d "$DATA_DIR/binance" ]; then
    print_info "No historical data found - will download on first run"
    print_info "You can manually download data with:"
    print_info "  freqtrade download-data --exchange binance --pairs SOL/USDT --timeframe 15m --days 365"
fi

# ==================== STRATEGY CHECK ====================
STRATEGY_FILE="/freqtrade/user_data/strategies/SOLConservative15m.py"
if [ -f "$STRATEGY_FILE" ]; then
    print_info "✓ SOL Conservative 15m strategy found"
else
    print_warn "Strategy file not found at $STRATEGY_FILE"
fi

# ==================== PERMISSIONS CHECK ====================
# Ensure user owns the data directories
if [ "$(whoami)" = "root" ]; then
    print_warn "Running as root - fixing permissions..."
    chown -R ftuser:ftuser /freqtrade/user_data 2>/dev/null || true
fi

# ==================== STARTUP ====================
print_info "Starting Freqtrade with command: freqtrade $@"
echo "==================================================="

# Execute the main command
exec freqtrade "$@"
