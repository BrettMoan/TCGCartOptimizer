import requests
import json
import time
import random
from datetime import datetime, timedelta
from pathlib import Path

CACHE_FILE = Path(__file__).parent / "cache" / "market_prices.json"
CACHE_MAX_AGE_HOURS = 24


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


def fetch_market_prices_bulk(card_ids, max_retries=3):
    """
    Fetch market prices for multiple cards in ONE API request using search endpoint.

    Args:
        card_ids: List of product IDs
        max_retries: Number of retries for transient failures

    Returns:
        dict: card_id -> market price data
    """

    url = "https://mp-search-api.tcgplayer.com/v1/search/request"
    params = {"isList": "true", "mpfev": "4475"}
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Referer': 'https://www.tcgplayer.com/',
        'Content-Type': 'application/json'
    }

    payload = {
        "algorithm": "sales_dismax",
        "from": 0,
        "size": len(card_ids),  # Request all cards
        "filters": {
            "term": {"productId": card_ids},
            "range": {},
            "match": {}
        },
        "listingSearch": {
            "context": {"cart": {}},
            "filters": {
                "term": {"sellerStatus": "Live", "channelId": 0},
                "range": {"quantity": {"gte": 1}},
                "exclude": {"channelExclusion": 0}
            }
        },
        "context": {"cart": {}, "shippingCountry": "US"},
        "sort": {}
    }

    for attempt in range(max_retries):
        try:
            response = requests.post(url, params=params, headers=headers, json=payload, timeout=10)

            if response.status_code == 429:
                wait_time = (attempt + 1) * 2
                print(f"[RATE LIMIT] Waiting {wait_time}s before retry...")
                time.sleep(wait_time)
                continue

            if response.status_code != 200:
                raise Exception(f"Bulk search request failed with status code: {response.status_code}")

            data = response.json()

            # Parse response
            if not data.get('results') or len(data['results']) == 0:
                raise Exception("No results in bulk search response")

            products = data['results'][0].get('results', [])

            if not products:
                raise Exception("No products in bulk search results")

            # Build result dict
            results = {}
            for product in products:
                product_id = int(product.get('productId', 0))
                market_price = product.get('marketPrice')

                if product_id and market_price is not None:
                    results[product_id] = {
                        'market_price': market_price,
                        'product_name': product.get('productName'),
                        'lowest_price': None,  # Not provided by search API
                        'highest_price': None,  # Not provided by search API
                        'price_count': None,  # Not provided by search API
                        'cached_at': datetime.now().isoformat()
                    }

            return results

        except requests.exceptions.Timeout:
            if attempt < max_retries - 1:
                print(f"[TIMEOUT] Retrying bulk search (attempt {attempt + 2}/{max_retries})...")
                time.sleep(1)
                continue
            else:
                raise

        except Exception as e:
            if attempt < max_retries - 1:
                print(f"[ERROR] Retrying bulk search (attempt {attempt + 2}/{max_retries}): {e}")
                time.sleep(1)
                continue
            else:
                raise

    raise Exception(f"Failed to fetch bulk market prices after {max_retries} attempts")


def get_market_prices_bulk(card_ids, use_cache=True):
    """
    Get market prices for multiple cards efficiently.
    Uses bulk search API to fetch all prices in one request.

    Args:
        card_ids: List of card IDs
        use_cache: Whether to use cached data (default: True)

    Returns:
        dict mapping card_id -> price data
    """
    cache = load_price_cache()
    results = {}
    cards_to_fetch = []

    # Check which cards need fetching
    for card_id in card_ids:
        if use_cache and is_price_fresh(card_id, cache):
            results[card_id] = cache[str(card_id)]
        else:
            cards_to_fetch.append(card_id)

    # Fetch missing/stale cards in bulk
    if cards_to_fetch:
        print(f"[API] Fetching market prices for {len(cards_to_fetch)} cards in bulk...")

        try:
            bulk_results = fetch_market_prices_bulk(cards_to_fetch)

            # Update cache and results
            for card_id, price_data in bulk_results.items():
                cache[str(card_id)] = price_data
                results[card_id] = price_data

            # Save updated cache
            save_price_cache(cache)
            print(f"[CACHE] Saved {len(bulk_results)} market prices to cache")

        except Exception as e:
            print(f"[ERROR] Failed to fetch bulk market prices: {e}")
            # Return partial results from cache
            for card_id in cards_to_fetch:
                if card_id not in results:
                    results[card_id] = None

    else:
        print(f"[CACHE] All {len(card_ids)} market prices loaded from cache")

    return results


if __name__ == "__main__":
    # Test with a few cards
    test_card_ids = [654443, 654425, 589983]

    print("Testing bulk market price fetching...")
    prices = get_market_prices_bulk(test_card_ids, use_cache=False)

    print("\nMarket Prices:")
    print("="*50)
    for card_id, data in prices.items():
        if data:
            print(f"Card {card_id}: {data.get('product_name')}")
            print(f"  Market Price: ${data['market_price']:.2f}")
        else:
            print(f"Card {card_id}: Failed to fetch")
