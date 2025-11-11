# Docker Setup for SOL Trading Strategy with TimescaleDB

Complete Docker-based deployment for Freqtrade SOL Conservative 15m strategy using TimescaleDB for persistence and caching.

## 📋 Table of Contents

- [Architecture](#architecture)
- [Quick Start](#quick-start)
- [Detailed Setup](#detailed-setup)
- [Usage](#usage)
- [Monitoring](#monitoring)
- [Troubleshooting](#troubleshooting)
- [Backup & Restore](#backup--restore)

## 🏗️ Architecture

```
┌─────────────────────────────────────────┐
│  Freqtrade Bot Container                │
│  - SOL Conservative 15m Strategy        │
│  - Python 3.13 + TA-Lib                 │
│  - API Server (port 8080)               │
└─────────────┬───────────────────────────┘
              │
              ▼
┌─────────────────────────────────────────┐
│  TimescaleDB Container                  │
│  - PostgreSQL 16 + TimescaleDB          │
│  - Trade history (hypertables)          │
│  - OHLCV data (compressed)              │
│  - Cache layer (replaces Redis)         │
│  - Valuation metrics                    │
└─────────────────────────────────────────┘
```

**Benefits:**
- ✅ Single database (no Redis needed)
- ✅ Time-series optimized (fast queries)
- ✅ Automatic compression (90%+ space savings)
- ✅ ACID compliance (reliable trades)
- ✅ Reproducible across environments
- ✅ Easy backup/restore
- ✅ Scalable to millions of candles

## 🚀 Quick Start

### Prerequisites

- Docker 20.10+ ([Install](https://docs.docker.com/get-docker/))
- Docker Compose 2.0+ ([Install](https://docs.docker.com/compose/install/))
- Binance API keys ([Create](https://www.binance.com/en/my/settings/api-management))
- 2GB RAM minimum, 4GB recommended
- 10GB disk space

### 1. Create Environment File

```bash
# Copy template
cp .env.example .env

# Edit with your credentials
nano .env  # or use your preferred editor
```

Required variables in `.env`:
```bash
# Binance API (REQUIRED)
BINANCE_API_KEY=your_actual_api_key
BINANCE_SECRET=your_actual_secret

# Database password (change from default!)
POSTGRES_PASSWORD=your_secure_password

# Telegram (optional)
TELEGRAM_TOKEN=your_bot_token
TELEGRAM_CHAT_ID=your_chat_id
```

### 2. Build and Start

```bash
# Build the Docker image
docker-compose -f docker-compose.timescale.yml build

# Start all services
docker-compose -f docker-compose.timescale.yml up -d

# Check logs
docker-compose -f docker-compose.timescale.yml logs -f
```

### 3. Verify Setup

```bash
# Check services are running
docker-compose -f docker-compose.timescale.yml ps

# Should show:
# freqtrade-timescaledb   running   (healthy)
# freqtrade-sol-bot       running
```

### 4. Download Historical Data (First Time)

```bash
# Enter the Freqtrade container
docker-compose -f docker-compose.timescale.yml exec freqtrade bash

# Download 1 year of data
freqtrade download-data \
    --exchange binance \
    --pairs SOL/USDT \
    --timeframe 15m \
    --days 365 \
    --config user_data/config_sol_timescale.json

# Exit container
exit
```

### 5. Run Backtest (Optional but Recommended)

```bash
docker-compose -f docker-compose.timescale.yml exec freqtrade \
    freqtrade backtesting \
    --strategy SOLConservative15m \
    --config user_data/config_sol_timescale.json \
    --timeframe 15m
```

That's it! Your bot is now trading (or in dry-run mode by default).

## 📖 Detailed Setup

### File Structure

```
freqtrade/
├── docker-compose.timescale.yml    # Main docker-compose file
├── Dockerfile.timescale            # Custom Dockerfile with TimescaleDB support
├── docker-entrypoint.sh            # Startup script
├── requirements-docker.txt         # Python dependencies
├── .env.example                    # Environment template
├── .env                           # Your secrets (git-ignored)
├── docker/
│   └── init-timescale.sql         # Database schema
└── user_data/
    ├── config_sol_timescale.json  # Bot configuration
    ├── strategies/
    │   └── SOLConservative15m.py  # Trading strategy
    └── data/                      # Historical data (auto-created)
```

### Environment Variables

Complete list of supported environment variables:

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `BINANCE_API_KEY` | Yes | - | Binance API key |
| `BINANCE_SECRET` | Yes | - | Binance API secret |
| `POSTGRES_PASSWORD` | Yes | - | Database password |
| `POSTGRES_USER` | No | freqtrade | Database user |
| `POSTGRES_DB` | No | freqtrade | Database name |
| `POSTGRES_PORT` | No | 5432 | Database port |
| `TELEGRAM_TOKEN` | No | - | Telegram bot token |
| `TELEGRAM_CHAT_ID` | No | - | Telegram chat ID |
| `FUNDAMENTAL_API_URL` | No | http://localhost:8000 | Valuation API URL |
| `FREQTRADE_API_PORT` | No | 8080 | Bot API port |

### Configuration Options

Edit `user_data/config_sol_timescale.json` to customize:

**Trading Parameters:**
```json
{
  "max_open_trades": 3,
  "stake_amount": 50,
  "dry_run": false  // Set to true for simulation
}
```

**Database Connection:**
```json
{
  "db_url": "postgresql://user:pass@timescaledb:5432/freqtrade"
}
```

**API Server:**
```json
{
  "api_server": {
    "enabled": true,
    "listen_ip_address": "0.0.0.0",
    "listen_port": 8080
  }
}
```

## 🎮 Usage

### Starting the Bot

```bash
# Start all services
docker-compose -f docker-compose.timescale.yml up -d

# Start with logs
docker-compose -f docker-compose.timescale.yml up

# Start only specific services
docker-compose -f docker-compose.timescale.yml up -d timescaledb
```

### Stopping the Bot

```bash
# Stop services (preserves data)
docker-compose -f docker-compose.timescale.yml stop

# Stop and remove containers (keeps volumes)
docker-compose -f docker-compose.timescale.yml down

# Stop and remove everything (⚠️ DELETES DATA)
docker-compose -f docker-compose.timescale.yml down -v
```

### Viewing Logs

```bash
# Follow all logs
docker-compose -f docker-compose.timescale.yml logs -f

# Follow specific service
docker-compose -f docker-compose.timescale.yml logs -f freqtrade

# Last 100 lines
docker-compose -f docker-compose.timescale.yml logs --tail=100

# Logs since 1 hour ago
docker-compose -f docker-compose.timescale.yml logs --since=1h
```

### Accessing the Container

```bash
# Interactive shell in Freqtrade container
docker-compose -f docker-compose.timescale.yml exec freqtrade bash

# Run commands directly
docker-compose -f docker-compose.timescale.yml exec freqtrade \
    freqtrade show_config

# Access database
docker-compose -f docker-compose.timescale.yml exec timescaledb \
    psql -U freqtrade -d freqtrade
```

### Common Commands

```bash
# Show current trades
docker-compose -f docker-compose.timescale.yml exec freqtrade \
    freqtrade show_trades --config user_data/config_sol_timescale.json

# Show profit
docker-compose -f docker-compose.timescale.yml exec freqtrade \
    freqtrade profit --config user_data/config_sol_timescale.json

# Force exit a trade
docker-compose -f docker-compose.timescale.yml exec freqtrade \
    freqtrade forceexit <trade_id> --config user_data/config_sol_timescale.json

# Download more data
docker-compose -f docker-compose.timescale.yml exec freqtrade \
    freqtrade download-data \
    --exchange binance \
    --pairs SOL/USDT \
    --timeframe 15m \
    --days 30

# Run hyperopt
docker-compose -f docker-compose.timescale.yml exec freqtrade \
    freqtrade hyperopt \
    --strategy SOLConservative15m \
    --hyperopt-loss SharpeHyperOptLoss \
    --epochs 100 \
    --config user_data/config_sol_timescale.json
```

## 📊 Monitoring

### FreqUI (Web Interface)

Access the web UI at: http://localhost:8080

Default credentials (change in config!):
- Username: `freqtrade`
- Password: `changeme`

Features:
- View open trades
- Monitor performance
- Manage bot (start/stop)
- Force buy/sell
- View charts

### PGAdmin (Database Management)

Start PGAdmin (optional):
```bash
docker-compose -f docker-compose.timescale.yml --profile tools up -d pgadmin
```

Access at: http://localhost:5050

Default credentials:
- Email: `admin@freqtrade.local`
- Password: `admin`

Add server connection:
- Host: `timescaledb`
- Port: `5432`
- Database: `freqtrade`
- Username: `freqtrade`
- Password: (from your .env)

### Database Queries

```sql
-- Recent trades
SELECT * FROM trades ORDER BY open_date DESC LIMIT 10;

-- Performance by pair
SELECT pair, COUNT(*), AVG(close_profit), SUM(close_profit_abs)
FROM trades WHERE is_open = false GROUP BY pair;

-- Cache statistics
SELECT category, COUNT(*), MAX(expires_at)
FROM cache GROUP BY category;

-- Daily stats (continuous aggregate)
SELECT * FROM daily_trade_stats ORDER BY day DESC LIMIT 30;
```

### Health Checks

```bash
# Check container health
docker-compose -f docker-compose.timescale.yml ps

# Check database health
docker-compose -f docker-compose.timescale.yml exec timescaledb \
    pg_isready -U freqtrade

# Check bot API
curl http://localhost:8080/api/v1/health
```

## 🔧 Troubleshooting

### Bot Won't Start

**Check logs:**
```bash
docker-compose -f docker-compose.timescale.yml logs freqtrade
```

**Common issues:**

1. **Database not ready**
   ```
   Error: could not connect to server
   ```
   Solution: Wait 30 seconds for TimescaleDB to initialize

2. **Missing API keys**
   ```
   Error: exchange.key is empty
   ```
   Solution: Check `.env` file has `BINANCE_API_KEY` and `BINANCE_SECRET`

3. **Port already in use**
   ```
   Error: port 8080 already allocated
   ```
   Solution: Change `FREQTRADE_API_PORT` in `.env` or stop conflicting service

### No Trades Happening

1. **Check strategy is loaded:**
   ```bash
   docker-compose -f docker-compose.timescale.yml exec freqtrade \
       freqtrade list-strategies
   ```

2. **Check market conditions:**
   - SOL might not meet entry criteria
   - Volume too low
   - Fundamental filters blocking (if enabled)

3. **Check balance:**
   ```bash
   docker-compose -f docker-compose.timescale.yml exec freqtrade \
       freqtrade show-config | grep stake_amount
   ```

### Database Issues

**Reset database (⚠️ DELETES ALL DATA):**
```bash
docker-compose -f docker-compose.timescale.yml down -v
docker-compose -f docker-compose.timescale.yml up -d
```

**Manually reinitialize:**
```bash
docker-compose -f docker-compose.timescale.yml exec timescaledb \
    psql -U freqtrade -d freqtrade -f /docker-entrypoint-initdb.d/init.sql
```

### Performance Issues

**Increase database resources:**

Edit `docker-compose.timescale.yml`:
```yaml
timescaledb:
  command: >
    postgres
    -c shared_buffers=512MB  # Increase from 256MB
    -c effective_cache_size=2GB  # Increase from 1GB
```

**Clean old data:**
```sql
-- Delete trades older than 90 days
DELETE FROM trades WHERE open_date < NOW() - INTERVAL '90 days';

-- Clean expired cache
SELECT cleanup_expired_cache();
```

## 💾 Backup & Restore

### Full Backup

```bash
# Backup database
docker exec freqtrade-timescaledb pg_dump -U freqtrade freqtrade > backup_$(date +%Y%m%d).sql

# Backup config and data
tar -czf freqtrade_backup_$(date +%Y%m%d).tar.gz \
    user_data/config_sol_timescale.json \
    user_data/strategies/ \
    user_data/data/ \
    .env
```

### Restore

```bash
# Restore database
cat backup_20250110.sql | docker exec -i freqtrade-timescaledb \
    psql -U freqtrade -d freqtrade

# Restore files
tar -xzf freqtrade_backup_20250110.tar.gz
```

### Automated Backups

Add to crontab:
```bash
# Daily backup at 2 AM
0 2 * * * /path/to/freqtrade/backup.sh
```

Create `backup.sh`:
```bash
#!/bin/bash
BACKUP_DIR=/backups
DATE=$(date +%Y%m%d)

docker exec freqtrade-timescaledb pg_dump -U freqtrade freqtrade \
    > $BACKUP_DIR/db_$DATE.sql

# Keep only last 7 days
find $BACKUP_DIR -name "db_*.sql" -mtime +7 -delete
```

## 🔐 Security Best Practices

1. **Never commit `.env`** - It contains secrets!
   ```bash
   echo ".env" >> .gitignore
   ```

2. **Change default passwords:**
   - Database: `POSTGRES_PASSWORD`
   - API: Edit config `jwt_secret_key`, `ws_token`
   - PGAdmin: `PGADMIN_PASSWORD`

3. **Restrict Binance API:**
   - Enable only "Spot Trading"
   - Restrict by IP address
   - Never enable withdrawals

4. **Use firewall:**
   ```bash
   # Only allow localhost to access ports
   sudo ufw allow from 127.0.0.1 to any port 8080
   sudo ufw allow from 127.0.0.1 to any port 5432
   ```

5. **Regular updates:**
   ```bash
   docker-compose -f docker-compose.timescale.yml pull
   docker-compose -f docker-compose.timescale.yml up -d
   ```

## 📚 Additional Resources

- [Freqtrade Documentation](https://www.freqtrade.io/)
- [TimescaleDB Documentation](https://docs.timescale.com/)
- [Docker Documentation](https://docs.docker.com/)
- [SOL Strategy README](user_data/README_SOL_STRATEGY.md)
- [sol_strategy.prompt.md](sol_strategy.prompt.md) - Fundamental valuation system

## 🆘 Getting Help

- **Freqtrade Discord**: https://discord.gg/p7nuUNVfP7
- **GitHub Issues**: https://github.com/freqtrade/freqtrade/issues
- **Documentation**: https://www.freqtrade.io/

---

**Happy Trading! 🚀 Remember to start with dry-run mode and test thoroughly before going live.**
