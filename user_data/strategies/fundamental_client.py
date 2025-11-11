"""
Fundamental Data Client for SOL Strategy

This module provides a simple client to fetch fundamental valuation metrics
for cryptocurrencies from the valuation API (as described in sol_strategy.prompt.md).

Usage:
    client = FundamentalClient(base_url='http://localhost:8000/api/v1')
    data = client.get_valuation('solana')
    print(f"NVT: {data['nvt']}, Score: {data['composite_score']}")
"""

import logging
from datetime import datetime, timedelta
from typing import Dict, Optional

import requests

logger = logging.getLogger(__name__)


class FundamentalClient:
    """
    Client for fetching cryptocurrency fundamental metrics

    Implements caching and error handling for robust integration with trading strategies.
    """

    def __init__(
        self,
        base_url: str = 'http://localhost:8000/api/v1',
        timeout: int = 5,
        cache_minutes: int = 60
    ):
        """
        Initialize the fundamental data client

        Args:
            base_url: Base URL of the valuation API
            timeout: Request timeout in seconds
            cache_minutes: How long to cache responses
        """
        self.base_url = base_url.rstrip('/')
        self.timeout = timeout
        self.cache_minutes = cache_minutes

        # Cache storage
        self._cache: Dict[str, dict] = {}
        self._cache_expiry: Dict[str, datetime] = {}

    def get_valuation(self, asset: str) -> Dict:
        """
        Get valuation metrics for an asset

        Args:
            asset: Asset symbol (e.g., 'solana', 'ethereum', 'bitcoin')

        Returns:
            Dictionary with valuation metrics:
            {
                'nvt': float,              # NVT ratio
                'mvrv': float,             # MVRV ratio (if available)
                'composite_score': float,  # Overall score (0-100)
                'mc_tvl': float,           # Market Cap to TVL ratio
                'pf_ratio': float,         # Price to Fees ratio
                'available': bool          # Whether data was successfully fetched
            }
        """
        # Default values if API unavailable
        default_data = {
            'nvt': 50.0,
            'mvrv': 1.5,
            'composite_score': 50.0,
            'mc_tvl': 5.0,
            'pf_ratio': 100.0,
            'available': False,
            'timestamp': datetime.now().isoformat()
        }

        # Check cache
        if asset in self._cache:
            expiry = self._cache_expiry.get(asset)
            if expiry and datetime.now() < expiry:
                logger.debug(f"Returning cached data for {asset}")
                return self._cache[asset]

        # Fetch from API
        try:
            url = f"{self.base_url}/valuation/{asset}"
            logger.debug(f"Fetching valuation from {url}")

            response = requests.get(url, timeout=self.timeout)

            if response.status_code == 200:
                data = response.json()

                # Validate response
                result = {
                    'nvt': float(data.get('nvt', 50)),
                    'mvrv': float(data.get('mvrv', 1.5)),
                    'composite_score': float(data.get('composite_score', 50)),
                    'mc_tvl': float(data.get('mc_tvl', 5.0)),
                    'pf_ratio': float(data.get('pf_ratio', 100)),
                    'available': True,
                    'timestamp': data.get('timestamp', datetime.now().isoformat())
                }

                # Update cache
                self._cache[asset] = result
                self._cache_expiry[asset] = datetime.now() + timedelta(
                    minutes=self.cache_minutes
                )

                logger.info(
                    f"Fundamental data for {asset}: "
                    f"NVT={result['nvt']:.2f}, Score={result['composite_score']:.2f}"
                )

                return result

            elif response.status_code == 404:
                logger.warning(f"Asset {asset} not found in valuation API")
                return default_data

            else:
                logger.warning(
                    f"Valuation API returned status {response.status_code}"
                )
                return default_data

        except requests.exceptions.Timeout:
            logger.warning(f"Timeout fetching fundamentals for {asset}")
            return default_data

        except requests.exceptions.ConnectionError:
            logger.warning(
                f"Connection error to valuation API - is it running at {self.base_url}?"
            )
            return default_data

        except Exception as e:
            logger.error(f"Error fetching fundamentals for {asset}: {e}")
            return default_data

    def get_comparison(self, assets: Optional[list] = None) -> Dict:
        """
        Get comparative analysis across multiple assets

        Args:
            assets: List of asset symbols to compare (optional)

        Returns:
            Dictionary with comparative metrics for all assets
        """
        try:
            url = f"{self.base_url}/compare"
            params = {}
            if assets:
                params['assets'] = ','.join(assets)

            response = requests.get(url, params=params, timeout=self.timeout)

            if response.status_code == 200:
                data = response.json()
                logger.info(f"Fetched comparison data for {len(data.get('chains', []))} chains")
                return data
            else:
                logger.warning(f"Comparison API returned status {response.status_code}")
                return {'chains': [], 'available': False}

        except Exception as e:
            logger.error(f"Error fetching comparison data: {e}")
            return {'chains': [], 'available': False}

    def clear_cache(self, asset: Optional[str] = None):
        """
        Clear cached data

        Args:
            asset: Specific asset to clear (None = clear all)
        """
        if asset:
            self._cache.pop(asset, None)
            self._cache_expiry.pop(asset, None)
            logger.info(f"Cleared cache for {asset}")
        else:
            self._cache.clear()
            self._cache_expiry.clear()
            logger.info("Cleared all cached fundamental data")

    def is_cache_valid(self, asset: str) -> bool:
        """Check if cache is valid for an asset"""
        if asset not in self._cache:
            return False
        expiry = self._cache_expiry.get(asset)
        return expiry and datetime.now() < expiry


# Example usage and testing
if __name__ == '__main__':
    # Configure logging for testing
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    # Test the client
    print("Testing FundamentalClient...")
    print("-" * 60)

    # Create client
    client = FundamentalClient()

    # Test SOL valuation
    print("\n1. Testing SOL valuation fetch:")
    sol_data = client.get_valuation('solana')
    print(f"   NVT Ratio: {sol_data['nvt']:.2f}")
    print(f"   Composite Score: {sol_data['composite_score']:.2f}")
    print(f"   Data Available: {sol_data['available']}")

    # Test cache
    print("\n2. Testing cache (should be instant):")
    import time
    start = time.time()
    sol_data_cached = client.get_valuation('solana')
    elapsed = time.time() - start
    print(f"   Cache hit in {elapsed*1000:.2f}ms")
    print(f"   Cache valid: {client.is_cache_valid('solana')}")

    # Test comparison
    print("\n3. Testing comparison endpoint:")
    comparison = client.get_comparison(['solana', 'ethereum', 'avalanche'])
    if comparison.get('chains'):
        print(f"   Fetched data for {len(comparison['chains'])} chains")
    else:
        print("   Comparison API not available")

    # Test error handling
    print("\n4. Testing error handling:")
    invalid_data = client.get_valuation('invalid_asset')
    print(f"   Returns defaults: {not invalid_data['available']}")
    print(f"   Default NVT: {invalid_data['nvt']}")

    print("\n" + "-" * 60)
    print("Testing complete!")
    print("\nNote: If API is not running, all requests will return default values.")
    print("See sol_strategy.prompt.md for API deployment instructions.")
