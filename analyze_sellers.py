import json
from pathlib import Path
from collections import defaultdict

# Import market price functions (using bulk fetcher for better performance)
from fetch_market_prices_bulk import get_market_prices_bulk as get_market_prices

CACHE_DIR = Path(__file__).parent / "cache"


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


def load_cached_listings(card_id):
    """Load cached listings for a card."""
    cache_path = CACHE_DIR / f"{card_id}.json"

    if not cache_path.exists():
        return None

    with open(cache_path, 'r') as f:
        cached_data = json.load(f)

    return cached_data['data']['results'][0]['results']


def analyze_sellers(wishlist):
    """
    Analyze which sellers can fulfill cards from the wishlist.

    Args:
        wishlist: List of (card_id, quantity_needed) tuples

    Returns:
        tuple: (sellers_dict, wishlist_dict)
            sellers_dict: seller_id -> dict of card_id -> (listing, available_quantity, needed_quantity)
            wishlist_dict: card_id -> quantity_needed
    """
    # Create a dict of card_id -> quantity needed
    wishlist_dict = {card_id: qty for card_id, qty in wishlist}

    # Map: seller_id -> dict of card_id -> (listing, available_qty, needed_qty)
    sellers = defaultdict(dict)

    for card_id, quantity_needed in wishlist:
        listings = load_cached_listings(card_id)

        if not listings:
            print(f"[WARNING] No cached data for card {card_id}")
            continue

        for listing in listings:
            seller_id = listing['sellerId']
            available_qty = int(listing['quantity'])

            # Add seller even if they only have partial quantity
            # If we haven't seen this seller for this card, add them
            if card_id not in sellers[seller_id]:
                sellers[seller_id][card_id] = (listing, available_qty, quantity_needed)

    return sellers, wishlist_dict


def calculate_order_cost(seller_cards, market_prices):
    """
    Calculate total cost for an order from a seller, including market value comparison.

    Args:
        seller_cards: Dict of card_id -> (listing, available_qty, needed_qty)
        market_prices: Dict of card_id -> market price data

    Returns:
        dict with order details including market value and savings
    """
    total_card_cost = 0
    total_market_value = 0
    total_cards_purchased = 0
    card_details = []

    for card_id, (listing, available_qty, needed_qty) in seller_cards.items():
        # Buy the minimum of what's available and what's needed
        quantity_to_buy = min(available_qty, needed_qty)
        cost = listing['price'] * quantity_to_buy

        # Calculate market value for comparison
        price_data = market_prices.get(card_id)
        market_price = price_data['market_price'] if price_data else listing['price']
        product_name = price_data.get('product_name', f'Card {card_id}') if price_data else f'Card {card_id}'
        market_value = market_price * quantity_to_buy

        total_card_cost += cost
        total_market_value += market_value
        total_cards_purchased += quantity_to_buy

        card_details.append({
            'card_id': card_id,
            'product_name': product_name,
            'quantity': quantity_to_buy,
            'needed': needed_qty,
            'available': available_qty,
            'price_each': listing['price'],
            'market_price': market_price,
            'subtotal': cost,
            'market_value': market_value
        })

    # Use the shipping price from the first listing
    # (assuming all listings from same seller have same shipping)
    first_listing = list(seller_cards.values())[0][0]

    # If total >= $5, use sellerShippingPrice, otherwise use shippingPrice
    if total_card_cost >= 5.0:
        shipping = first_listing.get('sellerShippingPrice', first_listing['shippingPrice'])
    else:
        shipping = first_listing['shippingPrice']

    total_cost = total_card_cost + shipping

    # Calculate savings
    savings = total_market_value - total_cost
    savings_pct = (savings / total_market_value * 100) if total_market_value > 0 else 0

    # Calculate deal score: savings × cards_fulfilled
    deal_score = savings * total_cards_purchased

    return {
        'card_cost': total_card_cost,
        'shipping': shipping,
        'total': total_cost,
        'market_value': total_market_value,
        'savings': savings,
        'savings_pct': savings_pct,
        'deal_score': deal_score,
        'num_cards': total_cards_purchased,
        'num_unique_cards': len(seller_cards),
        'seller_name': first_listing['sellerName'],
        'seller_id': first_listing['sellerId'],
        'seller_rating': first_listing['sellerRating'],
        'card_details': card_details
    }


def generate_debug_bookmarklet():
    """
    Generate a debug bookmarklet to help find where cart ID is stored.
    """
    js_code = """
(function() {
    let info = "Cart ID Detection Debug:\\n\\n";

    // Check URL
    info += "Current URL: " + window.location.href + "\\n\\n";
    info += "Pathname: " + window.location.pathname + "\\n\\n";

    // Check for cart ID in URL
    const urlMatch = window.location.pathname.match(/\\/cart\\/([^\\/]+)/);
    info += "URL regex match: " + (urlMatch ? urlMatch[1] : "null") + "\\n\\n";

    // Check localStorage
    info += "LocalStorage keys:\\n";
    for (let i = 0; i < localStorage.length; i++) {
        const key = localStorage.key(i);
        const value = localStorage.getItem(key);
        if (key.toLowerCase().includes('cart') || value.length === 32) {
            info += "  " + key + ": " + value.substring(0, 50) + "\\n";
        }
    }
    info += "\\n";

    // Check sessionStorage
    info += "SessionStorage keys:\\n";
    for (let i = 0; i < sessionStorage.length; i++) {
        const key = sessionStorage.key(i);
        const value = sessionStorage.getItem(key);
        if (key.toLowerCase().includes('cart') || value.length === 32) {
            info += "  " + key + ": " + value.substring(0, 50) + "\\n";
        }
    }
    info += "\\n";

    // Check cookies
    info += "Cookies with 'cart':\\n";
    const cookies = document.cookie.split(';');
    for (let cookie of cookies) {
        const [name, value] = cookie.trim().split('=');
        if (name.toLowerCase().includes('cart')) {
            info += "  " + name + ": " + value.substring(0, 50) + "\\n";
        }
    }

    alert(info);
})();
""".strip()

    import urllib.parse
    encoded_js = urllib.parse.quote(js_code)
    return f"javascript:{encoded_js}"


def generate_bookmarklet(seller_cards):
    """
    Generate a bookmarklet that adds seller's items to TCGPlayer cart.

    Args:
        seller_cards: Dict of card_id -> (listing, available_qty, needed_qty)

    Returns:
        str: JavaScript bookmarklet URL
    """
    import json

    # Extract cart item data from listings
    items = []
    for card_id, (listing, available_qty, needed_qty) in seller_cards.items():
        quantity_to_buy = min(available_qty, needed_qty)

        # Map to cart API fields
        item = {
            'sku': int(listing['productConditionId']),
            'sellerKey': listing['sellerKey'],
            'channelId': int(listing['channelId']),
            'requestedQuantity': quantity_to_buy,
            'price': listing['price'],
            'isDirect': listing.get('directSeller', False)
        }
        items.append(item)

    # Create JavaScript code
    items_json = json.dumps(items)

    js_code = f"""
(function(){{
    const items = {items_json};

    // Extract cart ID from StoreCart_PRODUCTION cookie
    let cartId = null;

    const cookies = document.cookie.split(';');
    for (let cookie of cookies) {{
        const trimmed = cookie.trim();
        if (trimmed.startsWith('StoreCart_PRODUCTION=')) {{
            // Cookie format: StoreCart_PRODUCTION=CK=fa4c22f09a774e168cb540dbef356285&Ignore=false
            const cookieValue = trimmed.substring('StoreCart_PRODUCTION='.length);
            const ckMatch = cookieValue.match(/CK=([^&]+)/);
            if (ckMatch) {{
                cartId = ckMatch[1];
                break;
            }}
        }}
    }}

    if (!cartId) {{
        alert('Could not find cart ID. Please make sure you are on TCGPlayer.com and logged in.');
        return;
    }}

    // Add items to cart
    let successCount = 0;
    let failCount = 0;
    const errors = [];

    async function addItem(item) {{
        try {{
            const response = await fetch(`https://mpgateway.tcgplayer.com/v1/cart/${{cartId}}/item/add?mpfev=4475`, {{
                method: 'POST',
                headers: {{
                    'Content-Type': 'application/json'
                }},
                body: JSON.stringify(item),
                credentials: 'include'
            }});

            if (response.ok) {{
                successCount++;
            }} else {{
                failCount++;
                errors.push(`SKU ${{item.sku}}: HTTP ${{response.status}}`);
            }}
        }} catch (error) {{
            failCount++;
            errors.push(`SKU ${{item.sku}}: ${{error.message}}`);
        }}
    }}

    // Add all items
    Promise.all(items.map(addItem)).then(() => {{
        let message = `Cart Update Complete!\\n\\nAdded: ${{successCount}} items\\nFailed: ${{failCount}} items`;
        if (errors.length > 0) {{
            message += '\\n\\nErrors:\\n' + errors.join('\\n');
        }}
        alert(message);

        // Refresh the page to show updated cart
        if (successCount > 0) {{
            window.location.reload();
        }}
    }});
}})();
""".strip()

    # URL-encode the JavaScript
    import urllib.parse
    encoded_js = urllib.parse.quote(js_code)

    return f"javascript:{encoded_js}"


def generate_html_report(seller_orders, wishlist, market_prices, total_market_value):
    """
    Generate an HTML report with draggable bookmarklet links.

    Args:
        seller_orders: List of seller order dicts
        wishlist: List of (card_id, quantity) tuples
        market_prices: Dict of card_id -> price data
        total_market_value: Total market value of wishlist

    Returns:
        str: HTML content
    """
    from datetime import datetime

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>TCGPlayer Cart Optimizer - Results</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}

        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, Cantarell, sans-serif;
            background: #f5f5f5;
            padding: 20px;
            line-height: 1.6;
        }}

        .container {{
            max-width: 1200px;
            margin: 0 auto;
            background: white;
            padding: 30px;
            border-radius: 8px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }}

        h1 {{
            color: #333;
            margin-bottom: 10px;
        }}

        .timestamp {{
            color: #666;
            font-size: 14px;
            margin-bottom: 20px;
        }}

        .instructions {{
            background: #fff3cd;
            border-left: 4px solid #ffc107;
            padding: 20px;
            margin: 20px 0;
            border-radius: 4px;
        }}

        .instructions h2 {{
            color: #856404;
            margin-bottom: 15px;
            font-size: 18px;
        }}

        .instructions ol {{
            margin-left: 20px;
            color: #856404;
        }}

        .instructions li {{
            margin: 8px 0;
        }}

        .wishlist-summary {{
            background: #e7f3ff;
            border-left: 4px solid #2196F3;
            padding: 15px;
            margin: 20px 0;
            border-radius: 4px;
        }}

        .wishlist-summary h3 {{
            color: #1976D2;
            margin-bottom: 10px;
        }}

        .wishlist-cards {{
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
            gap: 10px;
            font-size: 14px;
            color: #333;
        }}

        .seller-card {{
            background: white;
            border: 1px solid #ddd;
            border-radius: 8px;
            padding: 20px;
            margin: 20px 0;
            box-shadow: 0 1px 3px rgba(0,0,0,0.1);
        }}

        .seller-header {{
            display: flex;
            justify-content: space-between;
            align-items: start;
            margin-bottom: 15px;
            padding-bottom: 15px;
            border-bottom: 2px solid #eee;
        }}

        .seller-title {{
            flex: 1;
        }}

        .seller-title h2 {{
            color: #333;
            margin-bottom: 5px;
        }}

        .seller-rating {{
            color: #666;
            font-size: 14px;
        }}

        .deal-score {{
            text-align: right;
        }}

        .deal-score-value {{
            font-size: 24px;
            font-weight: bold;
        }}

        .deal-score-value.positive {{
            color: #4CAF50;
        }}

        .deal-score-value.negative {{
            color: #f44336;
        }}

        .deal-score-label {{
            font-size: 12px;
            color: #666;
        }}

        .seller-stats {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 15px;
            margin: 15px 0;
        }}

        .stat {{
            background: #f9f9f9;
            padding: 12px;
            border-radius: 4px;
        }}

        .stat-label {{
            font-size: 12px;
            color: #666;
            text-transform: uppercase;
        }}

        .stat-value {{
            font-size: 18px;
            font-weight: bold;
            color: #333;
            margin-top: 4px;
        }}

        .savings {{
            color: #4CAF50;
        }}

        .premium {{
            color: #f44336;
        }}

        .bookmarklet {{
            display: inline-block;
            background: #2196F3;
            color: white;
            padding: 12px 24px;
            text-decoration: none;
            border-radius: 4px;
            font-weight: bold;
            margin: 10px 10px 10px 0;
            cursor: move;
            transition: background 0.2s;
        }}

        .bookmarklet:hover {{
            background: #1976D2;
        }}

        .seller-page-link {{
            display: inline-block;
            background: #666;
            color: white;
            padding: 12px 24px;
            text-decoration: none;
            border-radius: 4px;
            margin: 10px 0;
            transition: background 0.2s;
        }}

        .seller-page-link:hover {{
            background: #444;
        }}

        .card-details {{
            margin-top: 15px;
        }}

        .card-details summary {{
            cursor: pointer;
            font-weight: bold;
            color: #2196F3;
            padding: 10px;
            background: #f5f5f5;
            border-radius: 4px;
        }}

        .card-details summary:hover {{
            background: #e0e0e0;
        }}

        .card-list {{
            margin-top: 10px;
            padding: 10px;
        }}

        .card-item {{
            padding: 8px;
            border-bottom: 1px solid #eee;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }}

        .card-item:last-child {{
            border-bottom: none;
        }}

        .card-name {{
            font-weight: 500;
            color: #333;
        }}

        .card-price {{
            color: #666;
            font-size: 14px;
        }}

        .price-diff {{
            font-size: 12px;
            margin-left: 8px;
        }}

        .price-diff.positive {{
            color: #4CAF50;
        }}

        .price-diff.negative {{
            color: #f44336;
        }}
    </style>
</head>
<body>
    <div class="container">
        <h1>TCGPlayer Cart Optimizer</h1>
        <div class="timestamp">Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</div>

        <div class="instructions">
            <h2>📖 How to Use</h2>
            <ol>
                <li><strong>Drag</strong> the blue "Add to Cart" button below to your browser's bookmarks bar</li>
                <li><strong>Navigate</strong> to <a href="https://www.tcgplayer.com/cart" target="_blank">TCGPlayer.com cart page</a> (must be logged in)</li>
                <li><strong>Click</strong> the bookmark you just created</li>
                <li>Items will be added automatically and the page will refresh!</li>
            </ol>
        </div>

        <div class="wishlist-summary">
            <h3>Your Wishlist ({len(wishlist)} items)</h3>
            <div class="wishlist-cards">
"""

    # Add wishlist items
    for card_id, qty in wishlist:
        price_data = market_prices.get(card_id)
        if price_data:
            product_name = price_data.get('product_name', f'Card {card_id}')
            market_price = price_data['market_price']
            card_value = market_price * qty
            html += f'                <div>{product_name}: {qty}x @ ${market_price:.2f} = ${card_value:.2f}</div>\n'

    html += f"""            </div>
            <div style="margin-top: 15px; font-size: 18px; font-weight: bold; color: #1976D2;">
                Total Market Value: ${total_market_value:.2f}
            </div>
        </div>

        <h2 style="margin: 30px 0 20px 0;">Best Deals ({len(seller_orders)} sellers found)</h2>
"""

    # Add seller cards
    for i, order in enumerate(seller_orders[:20], 1):  # Show top 20
        bookmarklet = generate_bookmarklet(order['seller_cards'])

        deal_score_class = 'positive' if order['deal_score'] >= 0 else 'negative'
        savings_class = 'savings' if order['savings'] > 0 else 'premium'
        savings_label = 'SAVINGS' if order['savings'] > 0 else 'PREMIUM'

        html += f"""
        <div class="seller-card">
            <div class="seller-header">
                <div class="seller-title">
                    <h2>{i}. {order['seller_name']}</h2>
                    <div class="seller-rating">⭐ {order['seller_rating']}% Rating</div>
                </div>
                <div class="deal-score">
                    <div class="deal-score-value {deal_score_class}">{order['deal_score']:.1f}</div>
                    <div class="deal-score-label">Deal Score</div>
                </div>
            </div>

            <div class="seller-stats">
                <div class="stat">
                    <div class="stat-label">Total Cards</div>
                    <div class="stat-value">{order['num_cards']} ({order['num_unique_cards']} unique)</div>
                </div>
                <div class="stat">
                    <div class="stat-label">Market Value</div>
                    <div class="stat-value">${order['market_value']:.2f}</div>
                </div>
                <div class="stat">
                    <div class="stat-label">Actual Cost</div>
                    <div class="stat-value">${order['total']:.2f}</div>
                </div>
                <div class="stat">
                    <div class="stat-label">{savings_label}</div>
                    <div class="stat-value {savings_class}">${abs(order['savings']):.2f} ({abs(order['savings_pct']):.1f}%)</div>
                </div>
            </div>

            <div style="margin: 15px 0;">
                <a href="{bookmarklet}" class="bookmarklet" title="Drag this to your bookmarks bar">
                    🛒 Add to Cart ({order['num_cards']} cards)
                </a>
                <a href="https://www.tcgplayer.com/search/all/product?seller={order['seller_id']}&view=grid" target="_blank" class="seller-page-link">
                    🔗 View Seller Page
                </a>
            </div>

            <details class="card-details">
                <summary>📋 Card Details (${order['card_cost']:.2f} + ${order['shipping']:.2f} shipping)</summary>
                <div class="card-list">
"""

        # Add card details
        for detail in order['card_details']:
            qty_str = f"{detail['quantity']}x"
            if detail['quantity'] < detail['needed']:
                qty_str += f" (need {detail['needed']}x)"

            price_vs_market = ""
            price_diff_class = ""
            if detail['price_each'] > detail['market_price']:
                diff = detail['price_each'] - detail['market_price']
                price_vs_market = f'<span class="price-diff negative">+${diff:.2f} vs market</span>'
            elif detail['price_each'] < detail['market_price']:
                diff = detail['market_price'] - detail['price_each']
                price_vs_market = f'<span class="price-diff positive">-${diff:.2f} vs market</span>'

            html += f"""
                    <div class="card-item">
                        <div>
                            <div class="card-name">{detail['product_name']}</div>
                            <div class="card-price">{qty_str} @ ${detail['price_each']:.2f}{price_vs_market}</div>
                        </div>
                        <div style="font-weight: bold;">${detail['subtotal']:.2f}</div>
                    </div>
"""

        html += """
                </div>
            </details>
        </div>
"""

    html += """
    </div>
</body>
</html>
"""

    return html


if __name__ == "__main__":
    wishlist = load_wishlist()

    if not wishlist:
        print("No cards in wishlist")
        exit(1)

    # Extract unique card IDs for market price lookup
    unique_card_ids = list(set(card_id for card_id, _ in wishlist))

    # Fetch market prices
    print("Fetching market prices...")
    market_prices = get_market_prices(unique_card_ids)

    print(f"\nAnalyzing sellers for wishlist:")
    total_market_value = 0.0
    for card_id, qty in wishlist:
        price_data = market_prices.get(card_id)
        if price_data:
            market_price = price_data['market_price']
            product_name = price_data.get('product_name', f'Card {card_id}')
            card_value = market_price * qty
            total_market_value += card_value
            print(f"  {product_name}: {qty}x @ ${market_price:.2f} market = ${card_value:.2f}")
        else:
            print(f"  Card {card_id}: {qty}x @ market price unavailable")

    print(f"\nTotal wishlist market value: ${total_market_value:.2f}")
    print("="*70)

    sellers, wishlist_dict = analyze_sellers(wishlist)

    # Filter to sellers with multiple unique cards
    total_unique_cards = len(wishlist_dict)
    min_cards = max(total_unique_cards - 1, 2)
    multi_card_sellers = {
        seller_id: seller_cards
        for seller_id, seller_cards in sellers.items()
        if len(seller_cards) >= min_cards
    }

    print(f"\nFound {len(multi_card_sellers)} sellers with {min_cards}+ of {total_unique_cards} cards from wishlist")
    print("="*70)

    # Print debug bookmarklet
    debug_bookmarklet = generate_debug_bookmarklet()
    print("\n" + "="*70)
    print("DEBUG: Use this bookmarklet to find cart ID location")
    print("="*70)
    print(debug_bookmarklet)
    print("^ Copy this, create a bookmark with it, then click it on TCGPlayer cart page")
    print("  It will show where the cart ID is stored.")
    print("="*70 + "\n")

    # Calculate costs with market value comparison
    seller_orders = []
    for seller_id, seller_cards in multi_card_sellers.items():
        order = calculate_order_cost(seller_cards, market_prices)
        order['seller_cards'] = seller_cards  # Keep reference for bookmarklet generation

        # Exclude sellers with $5+ shipping
        if order['shipping'] >= 5.0:
            continue

        # Exclude sellers where the premium over market exceeds shipping cost
        if order['savings'] < 0 and abs(order['savings']) > order['shipping']:
            continue

        seller_orders.append(order)

    seller_orders.sort(key=lambda x: x['total'])

    # Display results
    print("\nBest deals (sorted by deal score):\n")
    for i, order in enumerate(seller_orders[:20], 1):  # Show top 20
        print(f"{i}. {order['seller_name']} (Rating: {order['seller_rating']}%) - Deal Score: {order['deal_score']:.1f}")
        print(f"   Seller page: https://www.tcgplayer.com/search/all/product?seller={order['seller_id']}&view=grid")

        # Generate bookmarklet for adding items to cart
        bookmarklet = generate_bookmarklet(order['seller_cards'])
        print(f"   Add to Cart: {bookmarklet}")
        print(f"   ^ Copy this link, create a bookmark, paste as URL. Click bookmark on TCGPlayer cart page to add items.")

        print(f"   Total cards: {order['num_cards']} ({order['num_unique_cards']} unique)")
        print(f"   Market value: ${order['market_value']:.2f}")
        print(f"   Actual cost: ${order['total']:.2f} (${order['card_cost']:.2f} + ${order['shipping']:.2f} shipping)")

        # Show savings
        if order['savings'] > 0:
            print(f"   SAVINGS: ${order['savings']:.2f} ({order['savings_pct']:.1f}% below market)")
        else:
            print(f"   PREMIUM: ${-order['savings']:.2f} ({-order['savings_pct']:.1f}% above market)")

        print(f"\n   Card details:")
        for detail in order['card_details']:
            qty_str = f"{detail['quantity']}x"
            if detail['quantity'] < detail['needed']:
                qty_str += f" (need {detail['needed']}x)"

            price_vs_market = ""
            if detail['price_each'] > detail['market_price']:
                diff = detail['price_each'] - detail['market_price']
                price_vs_market = f" [+${diff:.2f} vs market]"
            elif detail['price_each'] < detail['market_price']:
                diff = detail['market_price'] - detail['price_each']
                price_vs_market = f" [-${diff:.2f} vs market]"

            print(f"      {detail['product_name']}: {qty_str} @ ${detail['price_each']:.2f}{price_vs_market}")

        print()

    # Generate HTML report
    print("\n" + "="*70)
    print("Generating HTML report...")
    print("="*70)

    html_content = generate_html_report(seller_orders, wishlist, market_prices, total_market_value)
    html_path = Path(__file__).parent / "cart_optimizer_results.html"

    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(html_content)

    print(f"\n✓ HTML report saved to: {html_path}")
    print(f"\nOpening in your default browser...")

    # Open HTML in default browser
    import webbrowser
    webbrowser.open(f"file://{html_path.absolute()}")

    print("\n" + "="*70)
    print("DONE! Check your browser for the interactive report.")
    print("Drag the blue 'Add to Cart' buttons to your bookmarks bar.")
    print("="*70)
