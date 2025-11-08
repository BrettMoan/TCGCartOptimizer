import requests
import json
import time
import random
from datetime import datetime, timedelta
from pathlib import Path

CACHE_FILE = Path(__file__).parent / "cache" / "market_prices.json"
CACHE_MAX_AGE_HOURS = 24
REQUEST_DELAY = 0.5  # 500ms base delay between requests


def load_price_cache():
    """Load the market price cache from disk."""
    if not CACHE_FILE.exists():
        return {}

    with open(CACHE_FILE, 'r') as f:
        return json.load(f)


def save_price_cache(cache):
    """Save the market price cache to disk."""
    CACHE_FILE.parent.mkdir(exist_ok=True)
    with open(CACHE_FILE, 'w') as f:
        json.dump(cache, f, indent=2)


def is_price_fresh(card_id, cache, max_age_hours=CACHE_MAX_AGE_HOURS):
    """Check if cached price exists and is fresh."""
    if str(card_id) not in cache:
        return False

    cached_at_str = cache[str(card_id)].get('cached_at')
    if not cached_at_str:
        return False

    cached_at = datetime.fromisoformat(cached_at_str)
    age = datetime.now() - cached_at

    return age < timedelta(hours=max_age_hours)


def rate_limited_delay():
    """Add a delay between API requests with jitter to look more human."""
    time.sleep(REQUEST_DELAY + random.uniform(0, 0.3))


def fetch_market_price_from_api(card_id, max_retries=3):
    """
    Fetch market price for a card from TCGPlayer API (two-step process).

    Step 1: Get SKU IDs for the product
    Step 2: Get market prices for those SKUs
    Returns: Market price of first SKU (typically Near Mint, normal variant)

    Args:
        card_id: The product ID
        max_retries: Number of retries for transient failures
    """

    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Referer': 'https://www.tcgplayer.com/'
    }
    params = {'mpfev': '4475'}

    for attempt in range(max_retries):
        try:
            # Step 1: Get SKU IDs
            sku_url = f"https://mpgateway.tcgplayer.com/v1/pricepoints/buylist/marketprice/products/{card_id}"

            sku_response = requests.get(sku_url, params=params, headers=headers, timeout=10)

            if sku_response.status_code == 429:
                # Rate limited - wait longer and retry
                wait_time = (attempt + 1) * 2
                print(f"[RATE LIMIT] Waiting {wait_time}s before retry...")
                time.sleep(wait_time)
                continue

            if sku_response.status_code != 200:
                raise Exception(f"SKU request failed with status code: {sku_response.status_code}")

            sku_data = sku_response.json()

            if not sku_data:
                raise Exception(f"No SKUs found for card {card_id}")

            # Extract SKU IDs
            sku_ids = [item['skuId'] for item in sku_data]

            # Add delay between requests
            rate_limited_delay()

            # Step 2: Get market prices for SKUs
            price_url = "https://mpgateway.tcgplayer.com/v1/pricepoints/marketprice/skus/search"
            price_payload = {"skuIds": sku_ids}

            price_response = requests.post(price_url, params=params, headers=headers, json=price_payload, timeout=10)

            if price_response.status_code == 429:
                # Rate limited - wait longer and retry
                wait_time = (attempt + 1) * 2
                print(f"[RATE LIMIT] Waiting {wait_time}s before retry...")
                time.sleep(wait_time)
                continue

            if price_response.status_code != 200:
                raise Exception(f"Price request failed with status code: {price_response.status_code}")

            price_data = price_response.json()

            if not price_data:
                raise Exception(f"No price data returned for card {card_id}")

            # Return first SKU's market price (Near Mint, normal variant)
            first_sku = price_data[0]
            market_price = first_sku.get('marketPrice')

            if market_price is None:
                # If no market price, try to use lowest price as fallback
                market_price = first_sku.get('lowestPrice', 0.0)

            return {
                'market_price': market_price,
                'lowest_price': first_sku.get('lowestPrice'),
                'highest_price': first_sku.get('highestPrice'),
                'price_count': first_sku.get('priceCount'),
                'sku_id': first_sku.get('skuId')
            }

        except requests.exceptions.Timeout:
            if attempt < max_retries - 1:
                print(f"[TIMEOUT] Retrying card {card_id} (attempt {attempt + 2}/{max_retries})...")
                time.sleep(1)
                continue
            else:
                raise

        except Exception as e:
            if attempt < max_retries - 1:
                print(f"[ERROR] Retrying card {card_id} (attempt {attempt + 2}/{max_retries}): {e}")
                time.sleep(1)
                continue
            else:
                raise

    raise Exception(f"Failed to fetch market price after {max_retries} attempts")


def get_market_price(card_id, use_cache=True):
    """
    Get market price for a card, fetching from API if not cached or stale.

    Args:
        card_id: The TCGPlayer product ID
        use_cache: Whether to use cached data (default: True)

    Returns:
        dict with market_price and metadata, or None if fetch fails
    """
    cache = load_price_cache()

    # Check cache first
    if use_cache and is_price_fresh(card_id, cache):
        print(f"[CACHE] Loading market price for card {card_id} from cache")
        return cache[str(card_id)]

    # Fetch from API
    print(f"[API] Fetching market price for card {card_id}")

    try:
        price_data = fetch_market_price_from_api(card_id)

        # Add timestamp and save to cache
        price_data['cached_at'] = datetime.now().isoformat()
        cache[str(card_id)] = price_data
        save_price_cache(cache)

        return price_data

    except Exception as e:
        print(f"[ERROR] Failed to fetch market price for card {card_id}: {e}")
        return None


def get_market_prices(card_ids, use_cache=True):
    """
    Get market prices for multiple cards with progress indication.

    Args:
        card_ids: List of card IDs
        use_cache: Whether to use cached data (default: True)

    Returns:
        dict mapping card_id -> price data
    """
    results = {}
    total = len(card_ids)

    for i, card_id in enumerate(card_ids, 1):
        price_data = get_market_price(card_id, use_cache=use_cache)
        if price_data:
            results[card_id] = price_data
        else:
            results[card_id] = None

        # Show progress for API fetches
        if not use_cache or not is_price_fresh(card_id, load_price_cache()):
            if i < total:
                print(f"[PROGRESS] Fetched {i}/{total} market prices...")

    return results


if __name__ == "__main__":
    # Test with a few cards
    test_card_ids = [654443, 654425, 589983]

    print("Fetching market prices...")
    prices = get_market_prices(test_card_ids)

    print("\nMarket Prices:")
    print("="*50)
    for card_id, data in prices.items():
        if data:
            print(f"Card {card_id}:")
            print(f"  Market Price: ${data['market_price']:.2f}")
            print(f"  Range: ${data['lowest_price']:.2f} - ${data['highest_price']:.2f}")
            print(f"  Sample size: {data['price_count']} listings")
        else:
            print(f"Card {card_id}: Failed to fetch")
