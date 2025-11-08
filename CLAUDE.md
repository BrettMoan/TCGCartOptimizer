# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

TCGCartOptimizer is a Python project for querying and optimizing TCGPlayer card purchases. The system helps users find the best combination of sellers to minimize total cost while considering shipping and market prices.

## Core Scripts

### 1. `fetch_cards.py`
Fetches card listings from TCGPlayer with smart pagination and rate limiting.

**Key features:**
- **Smart pagination**: Fetches more listings for cheap cards (<$0.25: 250 listings, $0.25-$1: 150 listings, >$1: 100 listings)
- **Rate limiting**: 0.5-0.8s delay between requests to avoid being blocked
- **24-hour caching**: Listings cached in `cache/{card_id}.json`
- **Market price integration**: Displays market value alongside fetched listings
- **Retry logic**: Handles timeouts and rate limits with exponential backoff

**Usage:**
```bash
python3 fetch_cards.py
```

### 2. `fetch_market_prices_bulk.py`
Fetches TCGPlayer market prices using bulk search API (60x faster than old approach).

**Key features:**
- **Bulk fetching**: Gets all card prices in ONE API request using search endpoint
- **Consolidated cache**: All prices in single `cache/market_prices.json` file
- **24-hour cache expiration**: Same as listings
- **Includes product names**: Returns card names alongside prices

**Performance:**
- 3 cards: 1 API call (~1 second)
- 30 cards: 1 API call (~1 second)
- Old approach: 2 calls per card (60 calls for 30 cards)

**Can be used standalone for testing:**
```bash
python3 fetch_market_prices_bulk.py
```

**Note:** Old `fetch_market_prices.py` (2-step SKU API) still exists but is deprecated.

### 3. `analyze_sellers.py`
Analyzes sellers and recommends best deals using market-based scoring.

**Scoring algorithm:**
```python
deal_score = (market_value - actual_cost) × num_cards_fulfilled
```

**Output includes:**
- Deal score ranking (higher = better savings × more cards)
- Savings vs market price (% below/above market)
- Per-card price comparison
- Seller ratings and total cards fulfilled

**Output:**
- Console output with top 20 sellers and deal analysis
- **HTML report** (`cart_optimizer_results.html`) with interactive bookmarklets
- Automatically opens HTML in default browser

**Usage:**
```bash
python3 analyze_sellers.py
```

**HTML Report Features:**
- Draggable bookmarklet links for one-click cart additions
- Color-coded savings/premium indicators (green/red)
- Expandable card details with price comparisons
- Direct links to seller pages on TCGPlayer
- Responsive design with modern styling
- Wishlist summary showing all cards and total market value

**Bookmarklet Functionality:**
Generates JavaScript bookmarklets that:
1. Extract cart ID from `StoreCart_PRODUCTION` cookie (format: `CK=<uuid>&Ignore=false`)
2. Make POST requests to `mpgateway.tcgplayer.com/v1/cart/{cartId}/item/add`
3. Add all items from a seller in parallel using `Promise.all()`
4. Display success/failure count via alert
5. Refresh page to show updated cart

**Cart API Payload:**
```javascript
{
  sku: productConditionId,        // From listing data
  sellerKey: sellerKey,            // From listing data
  channelId: 0,                    // From listing data
  requestedQuantity: quantity,     // Min of available and needed
  price: listing.price,            // Current price
  isDirect: listing.directSeller   // Boolean flag
}
```

### 4. `wishlist.txt`
Input file for card wishlist. Format:
```
# Format: card_id,quantity
654443,2
654425,1
589983,4
```

## Architecture

### API Integration

**Listings API** (`mp-search-api.tcgplayer.com`):
- Endpoint: `/v1/product/{card_id}/listings`
- Method: POST with JSON payload
- Sorting: By `price+shipping` (ascending)
- Returns: Up to 50 listings per request
- Pagination: Use `from` parameter (e.g., 0, 50, 100)

**Market Price API** (using bulk search endpoint - RECOMMENDED):
- Endpoint: `mp-search-api.tcgplayer.com/v1/search/request?isList=true`
- Method: POST with `{"filters": {"term": {"productId": [ids...]}}}`
- Returns: Market price + product name for all cards in ONE request
- Much faster than old SKU-based approach (60x improvement)

**Alternative: SKU-based Market Price API** (`mpgateway.tcgplayer.com`) - DEPRECATED:
- Step 1: GET `/v1/pricepoints/buylist/marketprice/products/{card_id}` → SKU IDs
- Step 2: POST `/v1/pricepoints/marketprice/skus/search` with `{"skuIds": [...]}` → prices
- Returns: Market price, low/high, sample size per SKU
- Slower: requires 2 API calls per card

### Caching Strategy

**Listings cache** (`cache/{card_id}.json`):
```json
{
  "cached_at": "2025-11-05T16:30:00",
  "data": { /* API response */ }
}
```

**Market prices cache** (`cache/market_prices.json`):
```json
{
  "589897": {
    "market_price": 0.15,
    "lowest_price": 0.10,
    "highest_price": 0.25,
    "price_count": 25,
    "cached_at": "2025-11-05T16:30:00"
  }
}
```

### Rate Limiting

**Current implementation:**
- Base delay: 0.5s between requests
- Jitter: +0-0.3s random to look human
- HTTP 429 handling: Exponential backoff (2s, 4s, 6s)
- Timeout: 10s per request with 3 retries
- Progress indicators for long operations

**Estimated times for 30-card wishlist:**
- First run (no cache): 2-3 minutes
- Subsequent runs: <1 second (uses cache)

## Dependencies

- `requests`: HTTP library for API calls
- Standard library: `json`, `time`, `random`, `datetime`, `pathlib`, `collections`

## Development Workflow

1. Edit `wishlist.txt` with desired cards
2. Run `python3 fetch_cards.py` to fetch listings and market prices
3. Run `python3 analyze_sellers.py` to see recommendations
4. Cache expires after 24 hours; re-run to refresh

## Key Concepts

**Deal Score**: Primary optimization metric
- Formula: `(market_value - actual_cost) × cards_fulfilled`
- Positive = savings below market
- Negative = premium above market
- Weights both savings and coverage

**Smart Pagination**: Cards under $0.25 get 5 pages (250 listings) to find consolidation opportunities, while expensive cards only need 2 pages (100 listings) since best deals are usually on first page.

**Shipping Logic**:
- Orders <$5: Use `shippingPrice`
- Orders ≥$5: Use `sellerShippingPrice` (often $0 or reduced)
- Some sellers offer free shipping on all orders
