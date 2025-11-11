# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Freqtrade is a free, open-source cryptocurrency trading bot written in Python 3.11+. It supports major exchanges (Binance, Kraken, OKX, Bybit, etc.) and provides backtesting, strategy optimization via machine learning, and live trading capabilities. The bot can be controlled via Telegram, REST API, or WebUI.

## Development Commands

### Setup & Installation

```bash
# Run automated setup script (handles Python detection and venv creation)
./setup.sh

# Manual installation with pip
pip install -e .

# Install with development dependencies
pip install -e .[dev]

# Install specific feature sets
pip install -e .[hyperopt]     # Hyperparameter optimization
pip install -e .[freqai]        # Machine learning features
pip install -e .[plot]          # Plotting capabilities
pip install -e .[all]           # All features
```

### Testing

```bash
# Run all tests
pytest

# Run tests for a specific file
pytest tests/test_<file_name>.py

# Run a specific test method
pytest tests/test_<file_name>.py::test_<method_name>

# Run tests with coverage
pytest --cov=freqtrade --cov-report=html

# Run tests in parallel (faster)
pytest -n auto
```

### Code Quality

```bash
# Run all pre-commit checks (recommended before committing)
pre-commit run -a

# Install pre-commit hooks to run automatically on git commit
pre-commit install

# Run ruff linter and formatter
ruff check .
ruff format .

# Run type checking with mypy
mypy freqtrade
```

### Running Freqtrade

```bash
# Create user directory structure
freqtrade create-userdir --userdir user_data

# Create a new config file (interactive)
freqtrade new-config

# Backtesting a strategy
freqtrade backtesting --strategy <StrategyName> --config config.json

# Live trading (dry-run mode)
freqtrade trade --config config.json --strategy <StrategyName>

# Download historical data
freqtrade download-data --exchange binance --pairs BTC/USDT ETH/USDT --timeframe 5m

# Hyperparameter optimization
freqtrade hyperopt --strategy <StrategyName> --hyperopt-loss SharpeHyperOptLoss --epochs 100

# List available strategies
freqtrade list-strategies --userdir user_data

# Start webserver for UI
freqtrade webserver --config config.json
```

## Code Architecture

### Core Entry Points & Execution Flow

**Entry Point**: `freqtrade/main.py` (2,591 lines) → routes to command handlers in `freqtrade/commands/`

**Main Trading Flow**:
```
Worker (worker.py) - State machine & throttling
  └─> FreqtradeBot (freqtradebot.py) - Core trading logic
      ├─> Exchange (exchange/exchange.py) - CCXT wrapper for exchange API
      ├─> IStrategy (strategy/interface.py) - User-defined trading strategy
      ├─> DataProvider (data/dataprovider.py) - Market data access
      ├─> PairListManager (plugins/pairlistmanager.py) - Dynamic pair filtering
      ├─> Wallets (wallets.py) - Account balance tracking
      └─> RPCManager (rpc/rpc_manager.py) - Notifications & control
```

### Key Directories

- **`freqtrade/`** - Main package
  - **`commands/`** - CLI command handlers (19 files) - routing for all freqtrade subcommands
  - **`exchange/`** - Exchange integration via CCXT (32 files) - `exchange.py` (3,965 lines) is the core
  - **`strategy/`** - Strategy definition & execution (11 files) - `interface.py` contains IStrategy base class
  - **`persistence/`** - SQLAlchemy ORM models (12 files) - `trade_model.py` defines Trade and Order models
  - **`optimize/`** - Backtesting & hyperopt (13 files) - `backtesting.py` (78,428 lines) is the backtesting engine
  - **`rpc/`** - Remote control (12 files) - Telegram (`telegram.py`), REST API, WebSockets
  - **`rpc/api_server/`** - FastAPI REST API & WebUI (20 files)
  - **`freqai/`** - Machine learning integration (12 subdirectories) - feature engineering, model training
  - **`plugins/`** - Extensible pairlist/protection system (7 files)
  - **`data/`** - Market data management (9 files)
  - **`configuration/`** - Config loading & validation (14 files)

### Database Models

Primary models in `persistence/trade_model.py`:
- **Trade** - Represents open/closed trades with entry/exit prices, profit, and relationships to orders
- **Order** - Individual buy/sell/stoploss orders linked to trades
- **PairLock** - Prevents trading specific pairs (manual locks or protection triggers)

Database: SQLite by default (`tradesv3.sqlite` or `tradesv3.dryrun.sqlite`), but PostgreSQL/MySQL supported.

### Strategy Development

User strategies inherit from `IStrategy` (in `strategy/interface.py`) and must implement:
```python
def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
    """Add technical indicators to the dataframe"""

def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
    """Define entry (buy) signals"""

def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
    """Define exit (sell) signals"""
```

Strategies are placed in `user_data/strategies/` and loaded dynamically by the resolver system.

### RPC & Control Interfaces

- **Telegram** (`rpc/telegram.py`) - Bot commands like `/start`, `/stop`, `/status`, `/forceexit`
- **REST API** (`rpc/api_server/`) - FastAPI-based JSON endpoints for external integration
- **WebSocket** - Real-time trade updates to WebUI
- **Webhook** - Receive external trading signals via HTTP POST

### Plugin System

Freqtrade is highly extensible:
- **Custom Pairlists** - `user_data/pairlists/` or `freqtrade/plugins/pairlist/`
- **Custom Protections** - `user_data/protections/` or `freqtrade/plugins/protections/`
- **Hyperopt Loss Functions** - `user_data/hyperopts/` for custom optimization objectives
- **FreqAI Models** - `freqtrade/freqai/` for ML-based signal generation

## Technology Stack

- **Python 3.11+** required
- **CCXT 4.5.4+** - Exchange API abstraction
- **SQLAlchemy 2.0.6+** - ORM for persistence
- **pandas 2.2.0+**, **numpy >2.0,<3.0** - Data manipulation
- **TA-Lib** - Technical analysis indicators
- **FastAPI**, **Pydantic 2.2+**, **Uvicorn** - REST API & validation
- **python-telegram-bot 20.1+** - Telegram integration
- **Optuna >4.0.0** - Hyperparameter optimization
- **scikit-learn**, **CatBoost**, **LightGBM**, **XGBoost** - ML models (optional)
- **pytest**, **pytest-asyncio**, **pytest-mock** - Testing framework

## Development Guidelines

### Contributing

- Always create PRs against the `develop` branch, never `stable`
- New features must include unit tests and pass CI checks
- Run `pre-commit run -a` before committing to ensure code style compliance
- Use English in commit messages, PR descriptions, code comments, and variable names
- Document new features in the PR description

### Code Style

- Line length: 100 characters
- Use ruff for linting/formatting: `ruff check .` and `ruff format .`
- Type hints required - check with `mypy freqtrade`
- Docstrings on all public methods using reST format (`:param:`, `:return:`, `:raises:`)
- Double quotes for docstrings

### Testing Requirements

All new features require unit tests. Tests are in `tests/` mirroring the `freqtrade/` structure.
- Use `conftest.py` for shared fixtures
- Mock exchange responses to avoid live API calls
- Use `time-machine` for time-dependent tests

### Async Architecture

The codebase uses asyncio extensively for concurrent operations:
- Exchange API calls are async via `aiohttp` and `httpx`
- Data fetching happens concurrently for multiple pairs
- WebSocket connections use async patterns

## Important File Locations

### Core Bot Logic
- `freqtrade/freqtradebot.py` (2,616 lines) - Main trading logic
- `freqtrade/worker.py` - State machine and throttling loop
- `freqtrade/wallets.py` - Account balance management

### Exchange Integration
- `freqtrade/exchange/exchange.py` (3,965 lines) - Core exchange wrapper
- `freqtrade/exchange/binance.py`, `kraken.py`, etc. - Exchange-specific implementations

### Strategy System
- `freqtrade/strategy/interface.py` - IStrategy base class
- `freqtrade/strategy/strategy_wrapper.py` - Strategy execution wrapper
- `freqtrade/resolvers/strategy_resolver.py` - Dynamic strategy loading

### Backtesting & Optimization
- `freqtrade/optimize/backtesting.py` (78,428 lines) - Backtesting engine
- `freqtrade/optimize/hyperopt.py` - Hyperparameter optimization
- `freqtrade/optimize/optimize_reports.py` - Results reporting

### Configuration
- `freqtrade/configuration/configuration.py` - Config loading (CLI → files → env vars → defaults)
- `freqtrade/configuration/config_validation.py` - Validation logic
- `freqtrade/constants.py` - Default values and constants

## Key Concepts

### State Management

The Worker maintains bot state: `STOPPED → RUNNING → PAUSED → STOPPED`
- Hot config reload supported via `RELOAD_CONFIG` state

### Trade Lifecycle

1. `FreqtradeBot.process()` - Main loop called every ~5 seconds
2. Check entry conditions via strategy's `populate_entry_trend()`
3. Place orders via `Exchange` (CCXT)
4. Monitor open trades for exit conditions via `populate_exit_trend()`
5. Persist trades to database via SQLAlchemy models
6. Notify via RPC (Telegram, REST API, WebSocket)

### Data Flow

- Historical data stored in `user_data/data/<exchange>/`
- Strategies receive OHLCV dataframes with calculated indicators
- DataProvider offers additional data (order books, trades, other pairs)

### Integrating External Data Sources

Strategies can access external APIs and data sources to enhance decision-making:

**Via populate_indicators():**
```python
def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
    # Fetch external data (e.g., on-chain metrics, sentiment, fundamentals)
    symbol = metadata['pair'].split('/')[0]
    external_data = self.fetch_external_metrics(symbol)

    # Add as columns to dataframe
    dataframe['external_metric'] = external_data.get('value', 0)

    return dataframe
```

**Via DataProvider:**
```python
# Access DataProvider in your strategy
pair = metadata['pair']
orderbook = self.dp.orderbook(pair, 10)  # Top 10 levels
ticker = self.dp.ticker(pair)
other_pair_data = self.dp.get_pair_dataframe('BTC/USDT', '1h')
```

**Best Practices:**
- Cache external API calls to avoid rate limits
- Handle API failures gracefully with fallback values
- Use async requests where possible (though Freqtrade strategies are primarily synchronous)
- Consider building a separate microservice for expensive data operations (see sol_strategy.prompt.md for an example architecture)

## Related Documentation

### Freqtrade Official Documentation

Full documentation at https://www.freqtrade.io/

Key docs:
- Strategy development: https://www.freqtrade.io/en/stable/strategy-101/
- Backtesting: https://www.freqtrade.io/en/stable/backtesting/
- Hyperopt: https://www.freqtrade.io/en/stable/hyperopt/
- FreqAI (ML): https://www.freqtrade.io/en/stable/freqai/
- Developer docs: https://www.freqtrade.io/en/stable/developer/

### Repository-Specific Documentation

- **sol_strategy.prompt.md** - Comprehensive technical specification for building a cryptocurrency valuation and analysis system for Layer 1 blockchains (Solana, Ethereum, Avalanche, etc.). This document provides:
  - Valuation formulas and methodologies (NVT, MVRV, Stock-to-Flow, Fee Revenue Models, TVL ratios, Metcalfe's Law)
  - Data sources and API integrations (CoinGecko, DeFiLlama, Glassnode, Messari, Dune Analytics)
  - Python implementation patterns for valuation calculators
  - Production deployment architecture with TimescaleDB and Redis
  - Comparative analysis framework for cross-chain valuation

  This specification can be used to build complementary tools for fundamental analysis of crypto assets that could inform trading strategies in Freqtrade.

## Support

- Discord: https://discord.gg/p7nuUNVfP7
- GitHub Issues: https://github.com/freqtrade/freqtrade/issues
- Documentation: https://www.freqtrade.io/
