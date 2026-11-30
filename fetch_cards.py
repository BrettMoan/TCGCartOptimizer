import requests
import json
import os
import time
import random
from datetime import datetime, timedelta
from pathlib import Path

# Import market price functions (using bulk fetcher for better performance)
from fetch_market_prices_bulk import get_market_prices_bulk as get_market_prices

CACHE_DIR = Path(__file__).parent / "cache"
CACHE_MAX_AGE_HOURS = 24
REQUEST_DELAY = 0.5  # 500ms base delay between requests


def get_cache_path(card_id):
    """Get the file path for a cached card."""
    return CACHE_DIR / f"{card_id}.json"


def is_cache_fresh(cache_path, max_age_hours=CACHE_MAX_AGE_HOURS):
    """Check if cached data exists and is fresh."""
    if not cache_path.exists():
        return False

    with open(cache_path, 'r') as f:
        cached_data = json.load(f)

    cached_time = datetime.fromisoformat(cached_data['cached_at'])
    age = datetime.now() - cached_time

    return age < timedelta(hours=max_age_hours)


def load_from_cache(cache_path):
    """Load card data from cache."""
    with open(cache_path, 'r') as f:
        cached_data = json.load(f)
    return cached_data['data']


def save_to_cache(cache_path, data):
    """Save card data to cache with timestamp."""
    cache_entry = {
        'cached_at': datetime.now().isoformat(),
        'data': data
    }
    with open(cache_path, 'w') as f:
        json.dump(cache_entry, f, indent=2)


def rate_limited_delay():
    """Add a delay between API requests with jitter to look more human."""
    time.sleep(REQUEST_DELAY + random.uniform(0, 0.3))


def determine_pages_to_fetch(market_price):
    """
    Determine how many pages of listings to fetch based on market price.

    Args:
        market_price: Market price of the card

    Returns:
        int: Number of pages to fetch (each page = 50 listings)
    """
    if market_price is None:
        return 2  # Default to 2 pages if price unknown

    if market_price < 0.25:
        return 20  # 1000 listings for cheap cards
    elif market_price < 1.00:
        return 15  # 750 listings for mid-price cards
    else:
        return 2  # 100 listings for expensive cards


def fetch_card_listings_page(card_id, from_index=0, size=50, max_retries=3):
    """
    Fetch a single page of listings from TCGPlayer API with retry logic.

    Args:
        card_id: The TCGPlayer card ID
        from_index: Starting index for pagination
        size: Number of results to fetch
        max_retries: Number of retries for transient failures

    Returns:
        dict: The API response data
    """
    url = f"https://mp-search-api.tcgplayer.com/v1/product/{card_id}/listings"
    params = {'mpfev': '4404'}
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Referer': 'https://www.tcgplayer.com/'
    }
    payload = {
        "filters": {
            "term": {
                "sellerStatus": "Live",
                "channelId": 0,
                "language": ["English"]
            },
            "range": {
                "quantity": {"gte": 1}
            },
            "exclude": {
                "channelExclusion": 0
            }
        },
        "from": from_index,
        "size": size,
        "sort": {
            "field": "price+shipping",
            "order": "asc"
        },
        "context": {
            "shippingCountry": "US",
            "cart": {}
        },
        "aggregations": ["listingType"]
    }

    for attempt in range(max_retries):
        try:
            response = requests.post(url, params=params, headers=headers, json=payload, timeout=10)

            if response.status_code == 429:
                # Rate limited - wait longer and retry
                wait_time = (attempt + 1) * 2
                print(f"[RATE LIMIT] Waiting {wait_time}s before retry...")
                time.sleep(wait_time)
                continue

            if response.status_code == 200:
                return response.json()
            else:
                raise Exception(f"API request failed with status code: {response.status_code}")

        except requests.exceptions.Timeout:
            if attempt < max_retries - 1:
                print(f"[TIMEOUT] Retrying card {card_id} page {from_index//size + 1} (attempt {attempt + 2}/{max_retries})...")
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

    raise Exception(f"Failed to fetch listings after {max_retries} attempts")


def fetch_card_listings(card_id, use_cache=True, num_pages=None, market_price=None):
    """
    Fetch listings for a card from TCGPlayer API.
    Uses cache if available and fresh. If cached data exists but has fewer
    listings than the current target, fetches only the additional pages
    and appends them to the cache.

    Args:
        card_id: The TCGPlayer card ID
        use_cache: Whether to use cached data (default: True)
        num_pages: Number of pages to fetch (if None, determined by market_price)
        market_price: Market price of card (used to determine pages if num_pages is None)

    Returns:
        dict: The API response data with combined listings from all pages
    """
    cache_path = get_cache_path(card_id)

    if num_pages is None:
        num_pages = determine_pages_to_fetch(market_price)

    target_listings = num_pages * 50

    if use_cache and is_cache_fresh(cache_path):
        cached_data = load_from_cache(cache_path)
        cached_listings = cached_data['results'][0]['results']
        cached_count = len(cached_listings)

        if cached_count >= target_listings:
            print(f"[CACHE] Loading card {card_id} from cache ({cached_count} listings, target {target_listings})")
            return cached_data

        # Cache exists but has fewer listings than we now want — fetch the gap
        start_page = cached_count // 50
        print(f"[CACHE+API] Card {card_id}: have {cached_count}, want {target_listings}. Fetching pages {start_page + 1}-{num_pages}...")

        all_listings = list(cached_listings)
        combined_data = cached_data

        for page in range(start_page, num_pages):
            from_index = page * 50
            data = fetch_card_listings_page(card_id, from_index=from_index, size=50)

            new_listings = data['results'][0]['results']
            if not new_listings:
                print(f"[API] No more listings for card {card_id} at page {page + 1}, stopping")
                break
            all_listings.extend(new_listings)

            if page < num_pages - 1:
                rate_limited_delay()

        combined_data['results'][0]['results'] = all_listings
        combined_data['results'][0]['listings_fetched'] = len(all_listings)

        save_to_cache(cache_path, combined_data)
        print(f"[CACHE] Updated card {card_id} cache ({cached_count} -> {len(all_listings)} listings)")

        return combined_data

    # No usable cache — full fetch
    print(f"[API] Fetching card {card_id} from TCGPlayer API ({num_pages} pages = {target_listings} listings)")

    all_listings = []
    combined_data = None

    for page in range(num_pages):
        from_index = page * 50
        data = fetch_card_listings_page(card_id, from_index=from_index, size=50)

        if page == 0:
            combined_data = data
            all_listings = data['results'][0]['results']
        else:
            new_listings = data['results'][0]['results']
            if not new_listings:
                print(f"[API] No more listings for card {card_id} at page {page + 1}, stopping")
                break
            all_listings.extend(new_listings)

        if page < num_pages - 1:
            rate_limited_delay()

    if combined_data:
        combined_data['results'][0]['results'] = all_listings
        combined_data['results'][0]['listings_fetched'] = len(all_listings)

        if use_cache:
            save_to_cache(cache_path, combined_data)
            print(f"[CACHE] Saved card {card_id} to cache ({len(all_listings)} listings)")

        return combined_data
    else:
        raise Exception(f"Failed to fetch any data for card {card_id}")


def fetch_multiple_cards(card_ids, use_cache=True, market_prices=None):
    """
    Fetch listings for multiple cards with smart pagination based on market price.

    Args:
        card_ids: List of card IDs to fetch
        use_cache: Whether to use cached data (default: True)
        market_prices: Dict of card_id -> price data (for smart pagination)

    Returns:
        dict: Dictionary mapping card_id -> API response data
    """
    results = {}
    total = len(card_ids)

    for i, card_id in enumerate(card_ids, 1):
        try:
            # Get market price for smart pagination
            market_price = None
            if market_prices and card_id in market_prices:
                price_data = market_prices[card_id]
                if price_data:
                    market_price = price_data.get('market_price')

            results[card_id] = fetch_card_listings(card_id, use_cache=use_cache, market_price=market_price)

            # Show progress
            if i < total:
                print(f"[PROGRESS] Fetched {i}/{total} cards...")

            # Add delay between cards (except after last card)
            if i < total:
                rate_limited_delay()

        except Exception as e:
            print(f"[ERROR] Failed to fetch card {card_id}: {e}")
            results[card_id] = None

    return results


def load_wishlist(filepath="wishlist.txt"):
    """
    Load card IDs and quantities from wishlist file.

    Format: card_id,quantity (quantity defaults to 1 if not specified)

    Returns:
        List of (card_id, quantity) tuples
    """
    wishlist_path = Path(__file__).parent / filepath

    if not wishlist_path.exists():
        print(f"[ERROR] Wishlist file not found: {filepath}")
        return []

    with open(wishlist_path, 'r') as f:
        wishlist = []
        for line in f:
            line = line.strip()
            if line and not line.startswith('#'):
                try:
                    # Remove inline comments (anything after #)
                    if '#' in line:
                        line = line.split('#')[0].strip()

                    # Check if line has comma-separated quantity
                    if ',' in line:
                        parts = line.split(',')
                        card_id = int(parts[0].strip())
                        quantity = int(parts[1].strip())
                    else:
                        card_id = int(line)
                        quantity = 1

                    wishlist.append((card_id, quantity))
                except (ValueError, IndexError) as e:
                    print(f"[WARNING] Ignoring invalid line: {line}")

    return wishlist


if __name__ == "__main__":
    # Load card IDs and quantities from wishlist
    wishlist = load_wishlist()

    if not wishlist:
        print("No cards to fetch. Add card IDs to wishlist.txt")
        exit(1)

    # Extract unique card IDs for fetching
    unique_card_ids = list(set(card_id for card_id, _ in wishlist))

    print(f"Loaded {len(wishlist)} entries from wishlist ({len(unique_card_ids)} unique cards)")

    # Fetch market prices first
    print("\nFetching market prices...")
    market_prices = get_market_prices(unique_card_ids)

    # Display wishlist with market values
    print("\nWishlist with market values:")
    total_market_value = 0.0
    for card_id, quantity in wishlist:
        price_data = market_prices.get(card_id)
        if price_data and price_data.get('market_price'):
            market_price = price_data['market_price']
            card_value = market_price * quantity
            total_market_value += card_value
            print(f"  Card {card_id}: {quantity}x @ ${market_price:.2f} market = ${card_value:.2f}")
        else:
            print(f"  Card {card_id}: {quantity}x @ market price unavailable")

    print(f"\nTotal wishlist market value: ${total_market_value:.2f}")

    print("\nFetching card listings (using smart pagination based on market price)...")
    results = fetch_multiple_cards(unique_card_ids, market_prices=market_prices)

    print("\n" + "="*50)
    print("SUMMARY")
    print("="*50)
    for card_id, data in results.items():
        if data:
            total_results = data['results'][0]['totalResults']
            listings_returned = len(data['results'][0]['results'])
            print(f"Card {card_id}: {total_results} total listings, returned {listings_returned}")
        else:
            print(f"Card {card_id}: Failed to fetch")
