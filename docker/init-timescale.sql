-- TimescaleDB Initialization for Freqtrade SOL Strategy
-- This script creates analytics and caching hypertables for time-series data
-- NOTE: Freqtrade's core tables (trades, orders, etc.) are managed by SQLAlchemy ORM
--       This avoids foreign key conflicts with composite primary keys required by TimescaleDB

-- Enable TimescaleDB extension
CREATE EXTENSION IF NOT EXISTS timescaledb;

-- ==================== OHLCV DATA TABLE ====================
-- Stores historical candlestick data
CREATE TABLE IF NOT EXISTS ohlcv_data (
    time TIMESTAMPTZ NOT NULL,
    pair VARCHAR(25) NOT NULL,
    timeframe VARCHAR(10) NOT NULL,
    open DECIMAL(20, 8),
    high DECIMAL(20, 8),
    low DECIMAL(20, 8),
    close DECIMAL(20, 8),
    volume DECIMAL(30, 8),
    PRIMARY KEY (time, pair, timeframe)
);

-- Create hypertable for OHLCV
SELECT create_hypertable('ohlcv_data', 'time',
    if_not_exists => TRUE,
    partitioning_column => 'pair',
    number_partitions => 4);

-- Create indexes
CREATE INDEX IF NOT EXISTS idx_ohlcv_pair_time ON ohlcv_data (pair, time DESC);
CREATE INDEX IF NOT EXISTS idx_ohlcv_timeframe ON ohlcv_data (timeframe, pair, time DESC);

-- Enable compression on ohlcv_data hypertable
ALTER TABLE ohlcv_data SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'pair,timeframe',
    timescaledb.compress_orderby = 'time DESC'
);

-- Add compression policy (compress data older than 7 days)
SELECT add_compression_policy('ohlcv_data', INTERVAL '7 days', if_not_exists => TRUE);

-- ==================== CACHE TABLE (REPLACES REDIS) ====================
-- Generic cache for API responses, fundamental data, etc.
CREATE TABLE IF NOT EXISTS cache (
    key VARCHAR(255) PRIMARY KEY,
    value JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL,
    category VARCHAR(50)  -- e.g., 'fundamental', 'api', 'indicator'
);

-- Create index for expiry cleanup
CREATE INDEX IF NOT EXISTS idx_cache_expiry ON cache (expires_at);
CREATE INDEX IF NOT EXISTS idx_cache_category ON cache (category);

-- Function to automatically delete expired cache entries
CREATE OR REPLACE FUNCTION cleanup_expired_cache()
RETURNS void AS $$
BEGIN
    DELETE FROM cache WHERE expires_at < NOW();
END;
$$ LANGUAGE plpgsql;

-- Schedule cleanup every hour (requires pg_cron extension, optional)
-- If pg_cron is available, uncomment:
-- SELECT cron.schedule('cleanup-cache', '0 * * * *', 'SELECT cleanup_expired_cache()');

-- ==================== VALUATION METRICS TABLE ====================
-- Stores fundamental analysis data from valuation API
CREATE TABLE IF NOT EXISTS valuation_metrics (
    time TIMESTAMPTZ NOT NULL,
    symbol VARCHAR(20) NOT NULL,
    market_cap DECIMAL(30, 8),
    nvt DECIMAL(10, 4),
    mvrv DECIMAL(10, 4),
    mc_tvl DECIMAL(10, 4),
    pf_ratio DECIMAL(10, 2),
    composite_score DECIMAL(5, 2),
    PRIMARY KEY (time, symbol)
);

-- Create hypertable for valuation metrics
SELECT create_hypertable('valuation_metrics', 'time',
    if_not_exists => TRUE);

-- Create index
CREATE INDEX IF NOT EXISTS idx_valuation_symbol_time ON valuation_metrics (symbol, time DESC);

-- Enable compression on valuation_metrics hypertable
ALTER TABLE valuation_metrics SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'symbol',
    timescaledb.compress_orderby = 'time DESC'
);

-- Add compression policy (compress data older than 7 days)
SELECT add_compression_policy('valuation_metrics', INTERVAL '7 days', if_not_exists => TRUE);

-- ==================== PAIRLOCKS TABLE ====================
-- Stores pair locks (prevents trading specific pairs)
CREATE TABLE IF NOT EXISTS pairlocks (
    id SERIAL PRIMARY KEY,
    pair VARCHAR(25) NOT NULL,
    reason VARCHAR(255),
    lock_time TIMESTAMPTZ NOT NULL,
    lock_end_time TIMESTAMPTZ NOT NULL,
    active BOOLEAN NOT NULL,
    side VARCHAR(25) NOT NULL
);

-- Create index
CREATE INDEX IF NOT EXISTS idx_pairlocks_pair ON pairlocks (pair, active);

-- ==================== HELPER FUNCTIONS ====================

-- Function to get cache with automatic expiry check
CREATE OR REPLACE FUNCTION get_cache(cache_key VARCHAR)
RETURNS JSONB AS $$
DECLARE
    result JSONB;
BEGIN
    SELECT value INTO result
    FROM cache
    WHERE key = cache_key
    AND expires_at > NOW();

    RETURN result;
END;
$$ LANGUAGE plpgsql;

-- Function to set cache with TTL
CREATE OR REPLACE FUNCTION set_cache(
    cache_key VARCHAR,
    cache_value JSONB,
    ttl_seconds INT DEFAULT 3600,
    cache_category VARCHAR DEFAULT 'general'
)
RETURNS void AS $$
BEGIN
    INSERT INTO cache (key, value, expires_at, category)
    VALUES (cache_key, cache_value, NOW() + (ttl_seconds || ' seconds')::INTERVAL, cache_category)
    ON CONFLICT (key)
    DO UPDATE SET
        value = EXCLUDED.value,
        expires_at = EXCLUDED.expires_at,
        created_at = NOW(),
        category = EXCLUDED.category;
END;
$$ LANGUAGE plpgsql;

-- ==================== GRANTS ====================
-- Grant permissions to freqtrade user
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO freqtrade;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO freqtrade;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO freqtrade;

-- ==================== COMPLETE ====================
COMMENT ON DATABASE freqtrade IS 'Freqtrade SOL Strategy with TimescaleDB for time-series optimization';

-- Print completion message
DO $$
BEGIN
    RAISE NOTICE 'TimescaleDB initialization complete!';
    RAISE NOTICE 'Created hypertables: ohlcv_data, valuation_metrics, pairlocks';
    RAISE NOTICE 'Created cache table for API responses';
    RAISE NOTICE 'Compression policies active for data older than 7 days';
    RAISE NOTICE 'Freqtrade core tables (trades, orders) will be managed by SQLAlchemy ORM';
END $$;
