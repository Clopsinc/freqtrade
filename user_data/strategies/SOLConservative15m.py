"""
SOL Volatility Trading Strategy - Long/Short (15m Futures, No Leverage)

Strategy designed for Solana (SOL/USDT) futures trading on Binance to capitalize on volatility.

Key Features:
- 15m timeframe optimized for SOL's volatility
- Both LONG and SHORT positions to profit in both directions
- Multi-condition entry with RSI, EMA, Volume, and optional fundamental filters
- NO LEVERAGE (1:1) for maximum safety
- Conservative position sizing with 5% stop loss
- 20% trailing stop protection
- Position adjustment: Up to 2 DCA entries for LONG positions only
- Optional NVT/MVRV fundamental filters

Position Adjustment Strategy:
- 1st adjustment: Add 40% at -2% to -3% loss
- 2nd adjustment: Add 30% at -4% to -5% loss
- Total max investment per trade: 170% of original stake ($85 if $50 original)

Trading Mode: Futures (no leverage)
Risk Management: Conservative DCA with strict stop loss

Author: Generated for SOL volatility trading
License: MIT
"""

import logging
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Optional

import requests
import talib.abstract as ta
from pandas import DataFrame
from technical import qtpylib

from freqtrade.strategy import IStrategy, stoploss_from_open

logger = logging.getLogger(__name__)


class SOLConservative15m(IStrategy):
    """
    Conservative SOL/USDT trading strategy for 15m timeframe
    """

    # Strategy interface version
    INTERFACE_VERSION = 3

    # ==================== STRATEGY PARAMETERS ====================

    # Minimal ROI designed for the strategy - Conservative targets
    minimal_roi = {
        "0": 0.10,      # 10% profit target initially
        "450": 0.05,    # After 7.5 hours (450 minutes), lower to 5%
        "900": 0.03,    # After 15 hours, lower to 3%
        "1800": 0.01    # After 30 hours, exit at 1% profit
    }

    # Optimal stoploss designed for SOL's volatility
    stoploss = -0.05  # 5% initial stoploss

    # Trailing stoploss - protects 20% of peak profit
    trailing_stop = True
    trailing_stop_positive = 0.01  # Start trailing at 1% profit
    trailing_stop_positive_offset = 0.02  # Trigger trailing when 2% profit reached
    trailing_only_offset_is_reached = True  # Only start trailing after offset

    # Use custom stoploss for more sophisticated trailing
    use_custom_stoploss = True

    # Optimal timeframe for the strategy
    timeframe = '15m'

    # Enable both long and short positions for volatility trading
    can_short = True

    # Run "populate_indicators()" only for new candle
    process_only_new_candles = True

    # Number of candles the strategy requires before producing valid signals
    startup_candle_count: int = 200

    # Order types
    order_types = {
        'entry': 'limit',
        'exit': 'limit',
        'stoploss': 'market',
        'stoploss_on_exchange': True,  # Binance supports this
        'stoploss_on_exchange_interval': 60
    }

    # Order time in force
    order_time_in_force = {
        'entry': 'GTC',  # Good Till Cancelled
        'exit': 'GTC'
    }

    # ==================== INDICATOR PARAMETERS ====================

    # RSI
    rsi_period = 14
    rsi_entry_min = 30
    rsi_entry_max = 50
    rsi_exit = 70

    # RSI for short positions
    rsi_short_entry_min = 50
    rsi_short_entry_max = 70
    rsi_short_exit = 30

    # EMA
    ema_short = 9
    ema_long = 21
    ema_trend = 50

    # Bollinger Bands
    bb_period = 20
    bb_std = 2

    # Volume
    volume_ma_period = 20
    volume_multiplier = 1.5  # Entry requires 1.5x average volume

    # Money Flow Index
    mfi_period = 14
    mfi_max_entry = 50

    # Fundamental filters (optional)
    use_fundamentals = True
    fundamental_cache_minutes = 60
    nvt_max = 60
    composite_score_min = 50

    # Cache for fundamental data
    _fundamental_cache = {}
    _cache_expiry = None

    # ==================== CUSTOM STOPLOSS ====================

    def custom_stoploss(self, pair: str, trade: 'Trade', current_time: datetime,
                       current_rate: float, current_profit: float, after_fill: bool,
                       **kwargs) -> float:
        """
        Custom stoploss logic that protects 20% of peak profit (80% protection)

        Stages:
        - Below 2% profit: Fixed 5% stoploss
        - 2-5% profit: Lock in 1% profit, allow 3% drawdown from peak
        - 5-10% profit: Lock in 3% profit, allow 4% drawdown from peak
        - Above 10% profit: Lock in 80% of profit (protects 20% drawdown from peak)
        """

        if current_profit < 0.02:
            # Below 2% profit - use initial stoploss
            return -0.05

        elif current_profit < 0.05:
            # Between 2-5% profit - lock in 1% profit
            return stoploss_from_open(0.01, current_profit, is_short=False)

        elif current_profit < 0.10:
            # Between 5-10% profit - lock in 3% profit
            return stoploss_from_open(0.03, current_profit, is_short=False)

        else:
            # Above 10% profit - protect 80% of gains (20% trailing)
            return stoploss_from_open(current_profit * 0.8, current_profit, is_short=False)

    # ==================== POSITION ADJUSTMENT ====================

    def adjust_trade_position(self, trade, current_time, current_rate,
                            current_profit, min_stake, max_stake,
                            current_entry_rate, current_exit_rate,
                            current_entry_profit, current_exit_profit,
                            **kwargs) -> Optional[float]:
        """
        Conservative position adjustment for LONG positions only (NO LEVERAGE)

        SAFETY RULES:
        1. NEVER adjust SHORT positions (too risky with unlimited loss potential)
        2. Maximum 2 adjustments per trade:
           - 1st adjustment: -2% to -3% loss, add 40% of original stake
           - 2nd adjustment: -4% to -5% loss, add 30% of original stake
        3. Requires strong volume confirmation for each adjustment
        4. Ensures bullish structure is still intact

        Returns:
        - None: No adjustment needed
        - Positive float: Stake amount to add to position

        Example Scenario:
        - Original entry: $50 @ $200
        - Price drops to $194 (-3%): Add $20 (1st adjustment)
        - New average: $197.14
        - Price drops to $189 (-4%): Add $15 (2nd adjustment)
        - Final average: $192.94
        - Total invested: $85 ($50 + $20 + $15)
        """

        # SAFETY CHECK 1: NEVER adjust shorts (too risky)
        if trade.is_short:
            logger.info(f"Position adjustment skipped: SHORT position (pair: {trade.pair})")
            return None

        # SAFETY CHECK 2: Maximum 2 adjustments per trade
        if trade.nr_of_successful_entries > 2:
            # Already adjusted twice
            return None

        # Determine which adjustment this would be
        adjustment_number = trade.nr_of_successful_entries

        # SAFETY CHECK 3: Different thresholds for 1st and 2nd adjustment
        if adjustment_number == 1:
            # First adjustment: -2% to -3%
            if current_profit >= -0.02:
                # Not enough drawdown yet
                return None
            if current_profit < -0.03:
                # Too deep for first adjustment - wait for second
                return None
            adjustment_stake = max_stake * 0.4  # 40% of original

        elif adjustment_number == 2:
            # Second adjustment: -4% to -5%
            if current_profit >= -0.04:
                # Not deep enough for second adjustment yet
                return None
            if current_profit < -0.05:
                # Too deep - approaching stop loss, don't add more
                logger.warning(f"Position adjustment skipped: Loss approaching stop at {current_profit:.2%} (pair: {trade.pair})")
                return None
            adjustment_stake = max_stake * 0.3  # 30% of original

        else:
            # Should never reach here, but safety check
            return None

        # Get current dataframe for additional checks
        dataframe, _ = self.dp.get_analyzed_dataframe(trade.pair, self.timeframe)
        if dataframe.empty:
            return None

        last_candle = dataframe.iloc[-1].squeeze()

        # SAFETY CHECK 4: Require strong volume confirmation
        # Only add to position if current volume is strong (not a dead cat bounce)
        if last_candle['volume'] < last_candle['volume_ma'] * 1.2:
            logger.info(f"Position adjustment skipped: Insufficient volume (pair: {trade.pair})")
            return None

        # SAFETY CHECK 5: Ensure uptrend structure is still intact
        # EMA short should still be above EMA long (bullish structure)
        if last_candle['ema_short'] < last_candle['ema_long']:
            logger.warning(f"Position adjustment skipped: Lost bullish EMA alignment (pair: {trade.pair})")
            return None

        # SAFETY CHECK 6: RSI should not be extremely oversold
        # If RSI < 25, might be a capitulation/dump - avoid
        if last_candle['rsi'] < 25:
            logger.warning(f"Position adjustment skipped: RSI too low at {last_candle['rsi']:.1f} (pair: {trade.pair})")
            return None

        # All checks passed - adjustment_stake already set above based on adjustment number
        logger.info(
            f"POSITION ADJUSTMENT #{adjustment_number} TRIGGERED:\n"
            f"  Pair: {trade.pair}\n"
            f"  Current Loss: {current_profit:.2%}\n"
            f"  Original Stake: ${max_stake:.2f}\n"
            f"  Additional Stake: ${adjustment_stake:.2f}\n"
            f"  Total Entries: {trade.nr_of_successful_entries + 1}\n"
            f"  New Average Entry: Will be calculated after fill\n"
            f"  RSI: {last_candle['rsi']:.1f}\n"
            f"  Volume: {last_candle['volume'] / last_candle['volume_ma']:.2f}x average"
        )

        return adjustment_stake

    # ==================== FUNDAMENTAL DATA ====================

    def get_sol_fundamentals(self) -> dict:
        """
        Fetch SOL fundamental metrics with caching

        Returns dict with:
        - nvt: NVT ratio
        - composite_score: Overall valuation score (0-100)
        - available: Whether data was successfully fetched
        """
        # Check cache
        now = datetime.now()
        if (self._cache_expiry and
            now < self._cache_expiry and
            self._fundamental_cache):
            return self._fundamental_cache

        # Neutral defaults if API unavailable
        default_data = {
            'nvt': 50,
            'composite_score': 50,
            'available': False
        }

        if not self.use_fundamentals:
            return default_data

        try:
            # Fetch from valuation API (from sol_strategy.prompt.md)
            # Replace with your actual API endpoint
            response = requests.get(
                'http://localhost:8000/api/v1/valuation/solana',
                timeout=5
            )

            if response.status_code == 200:
                data = response.json()
                result = {
                    'nvt': data.get('nvt', 50),
                    'composite_score': data.get('composite_score', 50),
                    'available': True
                }

                # Update cache
                self._fundamental_cache = result
                self._cache_expiry = now + timedelta(minutes=self.fundamental_cache_minutes)

                logger.info(f"Fundamental data updated: NVT={result['nvt']:.2f}, "
                           f"Score={result['composite_score']:.2f}")

                return result
            else:
                logger.warning(f"Fundamental API returned status {response.status_code}")
                return default_data

        except requests.exceptions.Timeout:
            logger.warning("Fundamental API timeout - using defaults")
            return default_data
        except Exception as e:
            logger.warning(f"Failed to fetch fundamentals: {e}")
            return default_data

    # ==================== INDICATOR POPULATION ====================

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        """
        Adds technical indicators and fundamental data to the dataframe

        Indicators:
        - RSI (14): Momentum indicator
        - EMA (9, 21, 50): Trend indicators
        - Bollinger Bands (20, 2): Volatility and mean reversion
        - Volume MA (20): Volume confirmation
        - MFI (14): Money flow indicator
        - Fundamental filters: NVT ratio, composite score
        """

        # RSI
        dataframe['rsi'] = ta.RSI(dataframe, timeperiod=self.rsi_period)

        # EMAs for trend
        dataframe['ema_short'] = ta.EMA(dataframe, timeperiod=self.ema_short)
        dataframe['ema_long'] = ta.EMA(dataframe, timeperiod=self.ema_long)
        dataframe['ema_trend'] = ta.EMA(dataframe, timeperiod=self.ema_trend)

        # Bollinger Bands
        bollinger = qtpylib.bollinger_bands(
            qtpylib.typical_price(dataframe),
            window=self.bb_period,
            stds=self.bb_std
        )
        dataframe['bb_lowerband'] = bollinger['lower']
        dataframe['bb_middleband'] = bollinger['mid']
        dataframe['bb_upperband'] = bollinger['upper']

        # Volume moving average
        dataframe['volume_ma'] = dataframe['volume'].rolling(window=self.volume_ma_period).mean()

        # Money Flow Index
        dataframe['mfi'] = ta.MFI(dataframe, timeperiod=self.mfi_period)

        # Fundamental data (cached)
        if self.use_fundamentals:
            fundamentals = self.get_sol_fundamentals()
            dataframe['nvt_ratio'] = fundamentals.get('nvt', 50)
            dataframe['composite_score'] = fundamentals.get('composite_score', 50)
            dataframe['fund_available'] = fundamentals.get('available', False)
        else:
            # Neutral values if fundamentals disabled
            dataframe['nvt_ratio'] = 50
            dataframe['composite_score'] = 50
            dataframe['fund_available'] = False

        return dataframe

    # ==================== ENTRY SIGNAL ====================

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        """
        Generate entry signals based on multi-condition conservative approach

        LONG Entry Conditions (ALL must be true):
        1. RSI in recovery phase (30-50) - not deeply oversold
        2. Bullish EMA alignment (short > long)
        3. Price above EMA trend (50) for uptrend confirmation
        4. Volume surge (>1.5x average) - critical for SOL
        5. Not at Bollinger Band extreme
        6. Money flow not overbought (<50)
        7. [Optional] Fundamental filters: good composite score and reasonable NVT

        SHORT Entry Conditions (ALL must be true):
        1. RSI in distribution phase (50-70) - not deeply overbought
        2. Bearish EMA alignment (short < long)
        3. Price below EMA trend (50) for downtrend confirmation
        4. Volume surge (>1.5x average)
        5. Not at Bollinger Band extreme
        6. Money flow not oversold (>50)
        """

        # ==================== LONG ENTRY CONDITIONS ====================
        long_conditions = []

        # Condition 1: RSI in recovery phase
        long_conditions.append(
            (dataframe['rsi'] > self.rsi_entry_min) &
            (dataframe['rsi'] < self.rsi_entry_max)
        )

        # Condition 2: Bullish EMA alignment
        long_conditions.append(dataframe['ema_short'] > dataframe['ema_long'])

        # Condition 3: Price above trend EMA (uptrend)
        long_conditions.append(dataframe['close'] > dataframe['ema_trend'])

        # Condition 4: Volume confirmation (critical for SOL)
        long_conditions.append(
            dataframe['volume'] > (dataframe['volume_ma'] * self.volume_multiplier)
        )

        # Condition 5: Not at Bollinger Band extremes
        long_conditions.append(
            (dataframe['close'] > dataframe['bb_lowerband']) &
            (dataframe['close'] < dataframe['bb_middleband'])
        )

        # Condition 6: Money flow not overbought
        long_conditions.append(dataframe['mfi'] < self.mfi_max_entry)

        # Condition 7: Fundamental filters (if enabled)
        if self.use_fundamentals:
            fundamental_ok = (
                (dataframe['fund_available'] == False) |  # Allow if API down
                (
                    (dataframe['composite_score'] > self.composite_score_min) &
                    (dataframe['nvt_ratio'] < self.nvt_max)
                )
            )
            long_conditions.append(fundamental_ok)

        # Combine all long conditions
        if long_conditions:
            dataframe.loc[
                reduce(lambda x, y: x & y, long_conditions),
                'enter_long'
            ] = 1

        # ==================== SHORT ENTRY CONDITIONS ====================
        short_conditions = []

        # Condition 1: RSI in distribution phase (overbought but not extreme)
        short_conditions.append(
            (dataframe['rsi'] > self.rsi_short_entry_min) &
            (dataframe['rsi'] < self.rsi_short_entry_max)
        )

        # Condition 2: Bearish EMA alignment
        short_conditions.append(dataframe['ema_short'] < dataframe['ema_long'])

        # Condition 3: Price below trend EMA (downtrend)
        short_conditions.append(dataframe['close'] < dataframe['ema_trend'])

        # Condition 4: Volume confirmation (critical for SOL)
        short_conditions.append(
            dataframe['volume'] > (dataframe['volume_ma'] * self.volume_multiplier)
        )

        # Condition 5: Not at Bollinger Band extremes
        short_conditions.append(
            (dataframe['close'] < dataframe['bb_upperband']) &
            (dataframe['close'] > dataframe['bb_middleband'])
        )

        # Condition 6: Money flow not oversold
        short_conditions.append(dataframe['mfi'] > (100 - self.mfi_max_entry))

        # Condition 7: Fundamental filters (if enabled)
        if self.use_fundamentals:
            # Same fundamental requirements for shorts
            fundamental_ok = (
                (dataframe['fund_available'] == False) |  # Allow if API down
                (
                    (dataframe['composite_score'] > self.composite_score_min) &
                    (dataframe['nvt_ratio'] < self.nvt_max)
                )
            )
            short_conditions.append(fundamental_ok)

        # Combine all short conditions
        if short_conditions:
            dataframe.loc[
                reduce(lambda x, y: x & y, short_conditions),
                'enter_short'
            ] = 1

        return dataframe

    # ==================== EXIT SIGNAL ====================

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        """
        Generate exit signals based on momentum reversal or extreme conditions

        LONG Exit Conditions (ANY can trigger):
        1. RSI overbought (>70) and rolling over
        2. Bearish EMA crossover (short crosses below long)
        3. Volume exhaustion with price decline
        4. Price above upper Bollinger Band (extreme)

        SHORT Exit Conditions (ANY can trigger):
        1. RSI oversold (<30) and rising
        2. Bullish EMA crossover (short crosses above long)
        3. Volume exhaustion with price increase
        4. Price below lower Bollinger Band (extreme)
        """

        # ==================== LONG EXIT CONDITIONS ====================
        long_exit_conditions = []

        # Condition 1: RSI overbought and declining
        long_exit_conditions.append(
            (dataframe['rsi'] > self.rsi_exit) &
            (dataframe['rsi'] < dataframe['rsi'].shift(1))
        )

        # Condition 2: Bearish EMA crossover
        long_exit_conditions.append(
            qtpylib.crossed_below(dataframe['ema_short'], dataframe['ema_long'])
        )

        # Condition 3: Volume exhaustion with price decline
        long_exit_conditions.append(
            (dataframe['volume'] < (dataframe['volume_ma'] * 0.5)) &
            (dataframe['close'] < dataframe['close'].shift(1))
        )

        # Condition 4: Price at upper Bollinger Band extreme
        long_exit_conditions.append(dataframe['close'] > dataframe['bb_upperband'])

        # Combine long exit conditions with OR logic
        if long_exit_conditions:
            dataframe.loc[
                reduce(lambda x, y: x | y, long_exit_conditions),
                'exit_long'
            ] = 1

        # ==================== SHORT EXIT CONDITIONS ====================
        short_exit_conditions = []

        # Condition 1: RSI oversold and rising
        short_exit_conditions.append(
            (dataframe['rsi'] < self.rsi_short_exit) &
            (dataframe['rsi'] > dataframe['rsi'].shift(1))
        )

        # Condition 2: Bullish EMA crossover
        short_exit_conditions.append(
            qtpylib.crossed_above(dataframe['ema_short'], dataframe['ema_long'])
        )

        # Condition 3: Volume exhaustion with price increase
        short_exit_conditions.append(
            (dataframe['volume'] < (dataframe['volume_ma'] * 0.5)) &
            (dataframe['close'] > dataframe['close'].shift(1))
        )

        # Condition 4: Price at lower Bollinger Band extreme
        short_exit_conditions.append(dataframe['close'] < dataframe['bb_lowerband'])

        # Combine short exit conditions with OR logic
        if short_exit_conditions:
            dataframe.loc[
                reduce(lambda x, y: x | y, short_exit_conditions),
                'exit_short'
            ] = 1

        return dataframe


# Helper function for combining conditions
def reduce(function, sequence):
    """Helper function to combine pandas conditions"""
    from functools import reduce as _reduce
    return _reduce(function, sequence)
