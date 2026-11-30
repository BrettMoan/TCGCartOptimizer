# TCGPlayer Cart Optimizer (Fork)

> **This is a fork of [ryannow/TCGCartOptimizer](https://github.com/ryannow/TCGCartOptimizer).** Thank you to Ryan for building the original tool — the API integration, caching layer, bookmarklet generation, and deal scoring are all his work. This fork adds an opinionated multi-seller optimizer on top of that foundation.

## Changes in this fork

- **Multi-seller cart optimizer** (`optimize.py`): Finds the cheapest combination of 1-3 sellers that covers the full wishlist, accounting for per-seller shipping costs (including free shipping thresholds). Generates an HTML report with per-seller bookmarklets.
- **Incremental cache growth**: Instead of clearing and refetching when page counts increase, the fetcher now appends only the missing pages to existing cached data. Early exit when a page returns empty results.
- **`analyze_sellers.py` tweaks**: Sort by total cost, filter to sellers with all (or nearly all) cards, exclude sellers with $5+ shipping.

---

A Python tool that helps you find the best deals when buying trading cards from TCGPlayer.com by analyzing seller combinations and automatically generating bookmarklets to add items to your cart.

## 🎯 What It Does

When you have a wishlist of 20-50 trading cards, buying from a single seller often means paying premium prices or not finding all your cards. This tool:

1. **Fetches live pricing data** from TCGPlayer's marketplace API
2. **Finds sellers** who have multiple cards from your wishlist
3. **Calculates deal scores** based on savings vs market price × cards fulfilled
4. **Generates an interactive HTML report** with one-click "Add to Cart" bookmarklets
5. **Respects rate limits** to avoid being blocked (0.5-0.8s delays between requests)

## ✨ Features

- **Decklist Import**: Convert standard Pokemon decklists to wishlist format automatically
- **Smart Pagination**: Fetches more listings for cheap cards (<$0.25) to find better consolidation opportunities
- **Bulk Market Price Fetching**: 60x faster than naive approach (1 API call vs 60 for 30 cards)
- **Deal Scoring Algorithm**: `(market_value - actual_cost) × cards_fulfilled` to balance savings and coverage
- **24-Hour Caching**: Avoid redundant API calls when re-running analysis
- **HTML Report**: Beautiful, interactive report with draggable bookmarklets
- **Product Names**: See "Mega Kangaskhan ex" instead of card ID 654443
- **Shipping Optimization**: Accounts for different shipping costs (<$5 vs ≥$5 orders)
- **Cheapest Equivalent Finder**: Find cheaper printings with identical card text

## 📸 Example Output

The tool generates an HTML report showing:
- Your wishlist with market values
- Top 20 seller deals ranked by deal score
- Drag-and-drop bookmarklets for instant cart additions
- Expandable card-by-card pricing breakdowns
- Color-coded savings/premiums vs market price

## 🚀 Getting Started

### Prerequisites

- Python 3.6+
- `requests` library

```bash
pip install requests
```

### Installation

1. Clone this repository:
```bash
git clone https://github.com/yourusername/TCGCartOptimizer.git
cd TCGCartOptimizer
```

2. Create a `wishlist.txt` file with your desired cards:
```
# Format: card_id,quantity
# If no quantity specified, defaults to 1
654443,2
654425,1
589983,4
```

**Finding Card IDs**:
- **Option 1**: Visit a card on TCGPlayer.com - the ID is in the URL:
  `https://www.tcgplayer.com/product/654443` → Card ID is `654443`
- **Option 2**: Use the decklist importer (see below)

### Usage

#### Option A: Import from Decklist (Recommended for Pokemon)

1. **Create a decklist file** in standard Pokemon format:
```
# pultnoir.txt
4 Dreepy TWM 128
4 Drakloak TWM 129
3 Dragapult ex TWM 130
4 Iono PAL 185
2 Nest Ball SVI 181
```

2. **Import to wishlist:**
```bash
python3 import_decklist.py pultnoir.txt
```

This outputs card IDs with human-readable comments:
```
550172,4  # Dreepy TWM 128
550173,4  # Drakloak TWM 129
550174,3  # Dragapult ex TWM 130
```

3. **Find cheapest equivalent cards** (optional):
```bash
python3 import_decklist.py pultnoir.txt --cheapest
```

This finds cheaper printings with identical card text (e.g., non-full-art versions).

4. **Append to wishlist:**
```bash
python3 import_decklist.py pultnoir.txt --append
```

#### Option B: Manual Wishlist Creation

Follow steps in "Getting Started" above to create `wishlist.txt` manually with card IDs.

### Analyzing and Purchasing

Once you have your wishlist (via import or manual creation):

1. **Fetch card listings:**
```bash
python3 fetch_cards.py
```
This fetches listings for all cards in your wishlist and caches them locally.

2. **Find the best deals:**
```bash
python3 analyze_sellers.py
```
This generates `cart_optimizer_results.html` and opens it in your browser.

3. **Add items to your cart:**
   - Drag the blue "🛒 Add to Cart" button from the HTML report to your bookmarks bar
   - Log into TCGPlayer.com and go to your cart page
   - Click the bookmark you just created
   - Items are added automatically!

## 🔧 How It Works

### API Integration

**Listings API** (`mp-search-api.tcgplayer.com`):
- Fetches up to 250 listings per card (depending on price)
- Sorts by `price+shipping` (ascending)
- Returns seller info, pricing, quantities, ratings

**Market Price API** (bulk search endpoint):
- Fetches market prices for all cards in ONE request
- Much faster than the old 2-step SKU-based approach
- Returns product names alongside prices

### Caching Strategy

- **Listings**: `cache/{card_id}.json` (24-hour expiration)
- **Market Prices**: `cache/market_prices.json` (24-hour expiration)

Subsequent runs within 24 hours use cached data (instant results).

### Deal Scoring

Primary optimization metric:
```python
deal_score = (market_value - actual_cost) × cards_fulfilled
```

- **Positive score**: Savings below market
- **Negative score**: Premium above market
- **Higher is better**: Balances both savings and coverage

### Bookmarklet Technology

The HTML report generates JavaScript bookmarklets that:
1. Extract cart ID from `StoreCart_PRODUCTION` cookie
2. Make POST requests to TCGPlayer's cart API
3. Add all items from a seller in parallel
4. Show success/failure count
5. Refresh page to show updated cart

## ⚠️ Disclaimer

This tool is for **educational and personal use only**. It:
- Uses publicly accessible TCGPlayer APIs (same as their website)
- Implements respectful rate limiting (0.5-0.8s delays)
- Is not affiliated with or endorsed by TCGPlayer

**Please**:
- Check TCGPlayer's Terms of Service before use
- Don't abuse the API with excessive requests
- Don't use for commercial purposes or resale
- Don't circumvent rate limits

If TCGPlayer asks you to stop, please respect their wishes. This tool could break if they change their APIs.

## 📊 Performance

**For a 30-card wishlist:**
- First run (no cache): ~2-3 minutes
- Subsequent runs: <1 second (uses cache)
- Market price fetch: 1 API call (vs 60 with old approach)

## 🛠️ Advanced Usage

### Smart Pagination

Cards are fetched with different page counts based on market price:
- <$0.25: 5 pages (250 listings)
- $0.25-$1: 3 pages (150 listings)
- >$1: 2 pages (100 listings)

This is configured in `fetch_cards.py:determine_pages_to_fetch()`

### Seller Filtering

By default, only sellers with 2+ different cards from your wishlist are shown. This is configurable in `analyze_sellers.py`:
```python
multi_card_sellers = {
    seller_id: seller_cards
    for seller_id, seller_cards in sellers.items()
    if len(seller_cards) >= 2  # Change this threshold
}
```

## 💡 Future Ideas

- [ ] Chrome extension for even better UX
- [ ] Multi-seller cart optimization (combine 2-3 sellers optimally)
- [ ] Price change notifications
- [ ] Support for other TCG marketplaces
- [ ] Condition filtering (Near Mint, Lightly Played, etc.)
- [ ] Set/expansion filtering

## 🤝 Contributing

Contributions are welcome! Please feel free to:
- Report bugs via GitHub Issues
- Suggest features or improvements
- Submit Pull Requests

## 📝 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- Built by analyzing TCGPlayer's public marketplace APIs
- Inspired by the need to optimize shipping costs when buying multiple cards
- Thanks to the TCG community for making this hobby awesome

---

**Note**: This is a portfolio project demonstrating API integration, data analysis, and full-stack development. Use responsibly!
