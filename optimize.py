"""
Multi-seller cart optimizer.

Finds the cheapest combination of 1-3 sellers that covers the full wishlist,
accounting for per-seller shipping costs.
"""
import json
from pathlib import Path
from collections import defaultdict
from itertools import combinations

CACHE_DIR = Path(__file__).parent / "cache"


def load_wishlist():
    with open(Path(__file__).parent / "wishlist.txt") as f:
        wishlist = {}
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                if "#" in line:
                    line = line.split("#")[0].strip()
                parts = line.split(",")
                wishlist[parts[0].strip()] = int(parts[1].strip())
    return wishlist


def load_all_listings(wishlist):
    """
    Build a matrix: seller -> card -> best listing (cheapest price for that seller).
    Returns (seller_listings, card_names)
    """
    seller_listings = defaultdict(dict)
    seller_meta = {}

    for card_id in wishlist:
        cache_path = CACHE_DIR / f"{card_id}.json"
        if not cache_path.exists():
            print(f"[WARN] No cache for card {card_id}")
            continue

        data = json.load(open(cache_path))
        for l in data["data"]["results"][0]["results"]:
            sid = l["sellerId"]
            qty_needed = wishlist[card_id]
            qty_available = int(l["quantity"])

            if qty_available < qty_needed:
                continue

            if card_id not in seller_listings[sid] or l["price"] < seller_listings[sid][card_id]["price"]:
                seller_listings[sid][card_id] = {
                    "price": l["price"],
                    "quantity": qty_needed,
                    "shipping": l["shippingPrice"],
                    "seller_shipping": l.get("sellerShippingPrice", l["shippingPrice"]),
                    "seller_name": l["sellerName"],
                    "seller_rating": l["sellerRating"],
                    "sku": l["productConditionId"],
                    "seller_key": l["sellerKey"],
                    "channel_id": l["channelId"],
                    "is_direct": l.get("directSeller", False),
                }

            if sid not in seller_meta:
                seller_meta[sid] = {
                    "name": l["sellerName"],
                    "rating": l["sellerRating"],
                }

    return seller_listings, seller_meta


def seller_cost(seller_listings, cards_to_buy):
    """Cost of buying specific cards from one seller, including shipping."""
    card_total = sum(seller_listings[c]["price"] * seller_listings[c]["quantity"] for c in cards_to_buy)
    ship = seller_listings[cards_to_buy[0]]["shipping"]
    if card_total >= 5.0:
        ship = seller_listings[cards_to_buy[0]]["seller_shipping"]
    return card_total, ship


def find_best_combos(seller_listings, seller_meta, wishlist, max_sellers=3):
    all_cards = set(wishlist.keys())

    # Pre-filter: only sellers with at least 1 card at sufficient quantity
    eligible = {}
    for sid, cards in seller_listings.items():
        covered = set(cards.keys()) & all_cards
        if covered:
            eligible[sid] = covered

    print(f"Eligible sellers: {len(eligible)}")
    print(f"Cards to cover: {len(all_cards)}")

    results = []

    # Try single sellers
    print("\nChecking single sellers...")
    for sid, covered in eligible.items():
        if covered >= all_cards:
            card_total, ship = seller_cost(seller_listings[sid], list(all_cards))
            results.append({
                "sellers": [sid],
                "total": card_total + ship,
                "card_total": card_total,
                "shipping_total": ship,
                "details": {sid: list(all_cards)},
            })

    print(f"  Found {len(results)} single-seller solutions")

    # Try pairs
    print("Checking seller pairs...")
    seller_ids = list(eligible.keys())
    pair_count = 0
    for i, s1 in enumerate(seller_ids):
        c1 = eligible[s1]
        if len(c1) < 2:
            continue
        for s2 in seller_ids[i + 1:]:
            c2 = eligible[s2]
            if c1 | c2 >= all_cards:
                # Assign each card to cheapest seller
                assignment = assign_cards_to_sellers(
                    [s1, s2], seller_listings, all_cards
                )
                cost = compute_assignment_cost(assignment, seller_listings)
                results.append({
                    "sellers": [s1, s2],
                    "total": cost["total"],
                    "card_total": cost["card_total"],
                    "shipping_total": cost["shipping_total"],
                    "details": cost["assignment"],
                })
                pair_count += 1

    print(f"  Found {pair_count} two-seller solutions")

    # Try triples (only if no good pairs)
    if max_sellers >= 3:
        print("Checking seller triples...")
        # Pre-filter to sellers with 3+ cards to keep combinatorics manageable
        big_sellers = [sid for sid, c in eligible.items() if len(c) >= 3]
        triple_count = 0
        best_so_far = min((r["total"] for r in results), default=float("inf"))

        for i, s1 in enumerate(big_sellers):
            c1 = eligible[s1]
            for j, s2 in enumerate(big_sellers[i + 1:], i + 1):
                c2 = eligible[s2]
                if len(c1 | c2) < len(all_cards) - 4:
                    continue
                for s3 in big_sellers[j + 1:]:
                    c3 = eligible[s3]
                    if c1 | c2 | c3 >= all_cards:
                        assignment = assign_cards_to_sellers(
                            [s1, s2, s3], seller_listings, all_cards
                        )
                        cost = compute_assignment_cost(assignment, seller_listings)
                        if cost["total"] < best_so_far:
                            results.append({
                                "sellers": [s1, s2, s3],
                                "total": cost["total"],
                                "card_total": cost["card_total"],
                                "shipping_total": cost["shipping_total"],
                                "details": cost["assignment"],
                            })
                            triple_count += 1

        print(f"  Found {triple_count} three-seller solutions (better than best pair)")

    results.sort(key=lambda x: x["total"])
    return results


def assign_cards_to_sellers(seller_ids, seller_listings, all_cards):
    """
    Given a set of sellers, assign each card to the cheapest seller that has it.
    Returns dict: seller_id -> [card_ids]
    """
    assignment = defaultdict(list)

    for card_id in all_cards:
        best_sid = None
        best_price = float("inf")
        for sid in seller_ids:
            if card_id in seller_listings[sid]:
                p = seller_listings[sid][card_id]["price"]
                if p < best_price:
                    best_price = p
                    best_sid = sid
        if best_sid:
            assignment[best_sid].append(card_id)

    return dict(assignment)


def compute_assignment_cost(assignment, seller_listings):
    """Compute total cost for a card-to-seller assignment."""
    card_total = 0
    shipping_total = 0

    for sid, cards in assignment.items():
        seller_card_cost = sum(
            seller_listings[sid][c]["price"] * seller_listings[sid][c]["quantity"]
            for c in cards
        )
        card_total += seller_card_cost

        ship = seller_listings[sid][cards[0]]["shipping"]
        if seller_card_cost >= 5.0:
            ship = seller_listings[sid][cards[0]]["seller_shipping"]
        shipping_total += ship

    return {
        "total": card_total + shipping_total,
        "card_total": card_total,
        "shipping_total": shipping_total,
        "assignment": assignment,
    }


def print_results(results, seller_listings, seller_meta, wishlist, market_prices, top_n=20):
    mp = {}
    for k, v in market_prices.items():
        mp[str(k)] = v

    total_market = sum(
        mp.get(cid, {}).get("market_price", 0) * qty
        for cid, qty in wishlist.items()
    )

    print(f"\n{'='*70}")
    print(f"TOP {min(top_n, len(results))} CHEAPEST COMBINATIONS (market value: ${total_market:.2f})")
    print(f"{'='*70}\n")

    for rank, r in enumerate(results[:top_n], 1):
        seller_names = [seller_meta[s]["name"] for s in r["sellers"]]
        n_sellers = len(r["sellers"])
        print(f"{rank}. {' + '.join(seller_names)}")
        print(f"   Cards: ${r['card_total']:.2f} | Shipping: ${r['shipping_total']:.2f} ({n_sellers} shipment{'s' if n_sellers > 1 else ''}) | TOTAL: ${r['total']:.2f}")
        premium = r["total"] - total_market
        print(f"   vs market: {'+' if premium >= 0 else ''}${premium:.2f}")

        for sid, cards in r["details"].items():
            name = seller_meta[sid]["name"]
            rating = seller_meta[sid]["rating"]
            print(f"\n   [{name}] ({rating}% rating)")
            seller_card_cost = 0
            for cid in sorted(cards):
                listing = seller_listings[sid][cid]
                pname = mp.get(cid, {}).get("product_name", cid)
                qty = listing["quantity"]
                price = listing["price"]
                mkt = mp.get(cid, {}).get("market_price", price)
                seller_card_cost += price * qty
                diff = price - mkt
                marker = f"[+${diff:.2f}]" if diff > 0.005 else f"[-${abs(diff):.2f}]" if diff < -0.005 else ""
                print(f"     {pname}: {qty}x @ ${price:.2f} {marker}")

            ship = seller_listings[sid][cards[0]]["shipping"]
            if seller_card_cost >= 5.0:
                ship = seller_listings[sid][cards[0]]["seller_shipping"]
            print(f"     Subtotal: ${seller_card_cost:.2f} + ${ship:.2f} ship")

        print()


def generate_bookmarklet(items_data):
    """Generate a bookmarklet that adds items to TCGPlayer cart."""
    import urllib.parse

    items_json = json.dumps(items_data)
    js_code = f"""(function(){{
    const items = {items_json};
    let cartId = null;
    const cookies = document.cookie.split(';');
    for (let cookie of cookies) {{
        const trimmed = cookie.trim();
        if (trimmed.startsWith('StoreCart_PRODUCTION=')) {{
            const cookieValue = trimmed.substring('StoreCart_PRODUCTION='.length);
            const ckMatch = cookieValue.match(/CK=([^&]+)/);
            if (ckMatch) {{ cartId = ckMatch[1]; break; }}
        }}
    }}
    if (!cartId) {{ alert('Could not find cart ID. Make sure you are on TCGPlayer.com and logged in.'); return; }}
    let ok = 0, fail = 0; const errors = [];
    async function add(item) {{
        try {{
            const r = await fetch(`https://mpgateway.tcgplayer.com/v1/cart/${{cartId}}/item/add?mpfev=4475`, {{
                method: 'POST', headers: {{'Content-Type': 'application/json'}},
                body: JSON.stringify(item), credentials: 'include'
            }});
            if (r.ok) ok++; else {{ fail++; errors.push(`SKU ${{item.sku}}: HTTP ${{r.status}}`); }}
        }} catch (e) {{ fail++; errors.push(`SKU ${{item.sku}}: ${{e.message}}`); }}
    }}
    Promise.all(items.map(add)).then(() => {{
        let msg = `Added: ${{ok}} items\\nFailed: ${{fail}} items`;
        if (errors.length > 0) msg += '\\n\\nErrors:\\n' + errors.join('\\n');
        alert(msg);
        if (ok > 0) window.location.reload();
    }});
}})();""".strip()

    return f"javascript:{urllib.parse.quote(js_code)}"


def generate_html_report(results, seller_listings, seller_meta, wishlist, market_prices, top_n=20):
    """Generate an HTML report with bookmarklets for the top combos."""
    from datetime import datetime

    mp = {str(k): v for k, v in market_prices.items()}
    total_market = sum(
        mp.get(cid, {}).get("market_price", 0) * qty
        for cid, qty in wishlist.items()
    )

    html = f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><title>Cart Optimizer Results</title>
<style>
body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: #f5f5f5; padding: 20px; }}
.container {{ max-width: 1200px; margin: 0 auto; background: white; padding: 30px; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }}
h1 {{ color: #333; }}
.timestamp {{ color: #666; font-size: 14px; margin-bottom: 20px; }}
.combo {{ background: white; border: 1px solid #ddd; border-radius: 8px; padding: 20px; margin: 20px 0; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }}
.combo-header {{ display: flex; justify-content: space-between; align-items: start; margin-bottom: 15px; padding-bottom: 15px; border-bottom: 2px solid #eee; }}
.combo-title h2 {{ color: #333; margin: 0 0 5px 0; }}
.combo-total {{ text-align: right; font-size: 24px; font-weight: bold; color: #1976D2; }}
.seller-block {{ background: #f9f9f9; padding: 15px; border-radius: 4px; margin: 10px 0; }}
.seller-block h3 {{ margin: 0 0 10px 0; color: #333; }}
.card-row {{ display: flex; justify-content: space-between; padding: 4px 0; border-bottom: 1px solid #eee; font-size: 14px; }}
.card-row:last-child {{ border-bottom: none; }}
.positive {{ color: #4CAF50; }}
.negative {{ color: #f44336; }}
.bookmarklet {{ display: inline-block; background: #2196F3; color: white; padding: 10px 20px; text-decoration: none; border-radius: 4px; font-weight: bold; cursor: move; margin: 5px 5px 5px 0; }}
.bookmarklet:hover {{ background: #1976D2; }}
.seller-link {{ display: inline-block; background: #666; color: white; padding: 10px 20px; text-decoration: none; border-radius: 4px; margin: 5px 0; }}
.seller-link:hover {{ background: #444; }}
.instructions {{ background: #fff3cd; border-left: 4px solid #ffc107; padding: 20px; margin: 20px 0; border-radius: 4px; }}
.subtotal {{ font-weight: bold; margin-top: 8px; padding-top: 8px; border-top: 2px solid #ddd; }}
</style></head><body><div class="container">
<h1>Multi-Seller Cart Optimizer</h1>
<div class="timestamp">Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | Market value: ${total_market:.2f}</div>
<div class="instructions">
<h3>How to use</h3>
<ol>
<li>Go to <a href="https://www.tcgplayer.com/cart" target="_blank">tcgplayer.com/cart</a> (must be logged in)</li>
<li>Drag a blue "Add to Cart" button to your bookmarks bar</li>
<li>Click the bookmark on the TCGPlayer cart page to add items</li>
<li>Repeat for each seller in the combo</li>
</ol>
</div>
"""

    for rank, r in enumerate(results[:top_n], 1):
        seller_names = [seller_meta[s]["name"] for s in r["sellers"]]
        n_sellers = len(r["sellers"])
        premium = r["total"] - total_market
        prem_class = "negative" if premium > 0 else "positive"

        html += f"""<div class="combo">
<div class="combo-header">
<div class="combo-title">
<h2>#{rank}. {' + '.join(seller_names)}</h2>
<span>{n_sellers} seller{'s' if n_sellers > 1 else ''} | <span class="{prem_class}">{'+' if premium >= 0 else ''}${premium:.2f} vs market</span></span>
</div>
<div class="combo-total">${r['total']:.2f}</div>
</div>
"""
        for sid, cards in r["details"].items():
            name = seller_meta[sid]["name"]
            rating = seller_meta[sid]["rating"]

            # Build bookmarklet items for this seller
            bm_items = []
            seller_card_cost = 0
            card_rows = ""

            for cid in sorted(cards):
                listing = seller_listings[sid][cid]
                pname = mp.get(cid, {}).get("product_name", cid)
                qty = listing["quantity"]
                price = listing["price"]
                mkt = mp.get(cid, {}).get("market_price", price)
                seller_card_cost += price * qty
                diff = price - mkt

                if diff > 0.005:
                    marker = f'<span class="negative">+${diff:.2f}</span>'
                elif diff < -0.005:
                    marker = f'<span class="positive">-${abs(diff):.2f}</span>'
                else:
                    marker = ""

                card_rows += f'<div class="card-row"><span>{pname} &times;{qty}</span><span>${price:.2f} {marker}</span></div>\n'

                bm_items.append({
                    "sku": int(listing["sku"]),
                    "sellerKey": listing["seller_key"],
                    "channelId": int(listing["channel_id"]),
                    "requestedQuantity": qty,
                    "price": price,
                    "isDirect": listing["is_direct"],
                })

            ship = listing["shipping"]
            if seller_card_cost >= 5.0:
                ship = listing["seller_shipping"]

            bookmarklet = generate_bookmarklet(bm_items)

            html += f"""<div class="seller-block">
<h3>{name} ({rating}% rating)</h3>
{card_rows}
<div class="subtotal">Subtotal: ${seller_card_cost:.2f} + ${ship:.2f} shipping</div>
<div style="margin-top: 10px;">
<a href='{bookmarklet}' class="bookmarklet">Add {name} to Cart</a>
<a href="https://www.tcgplayer.com/search/all/product?seller={sid}&view=grid" target="_blank" class="seller-link">View Store</a>
</div>
</div>
"""
        html += "</div>\n"

    html += "</div></body></html>"
    return html


if __name__ == "__main__":
    import webbrowser

    wishlist = load_wishlist()
    print(f"Wishlist: {len(wishlist)} unique cards")

    seller_listings, seller_meta = load_all_listings(wishlist)
    print(f"Loaded {len(seller_listings)} sellers from cache")

    market_prices = json.load(open(CACHE_DIR / "market_prices.json"))

    results = find_best_combos(seller_listings, seller_meta, wishlist, max_sellers=3)

    if results:
        print_results(results, seller_listings, seller_meta, wishlist, market_prices)

        html = generate_html_report(results, seller_listings, seller_meta, wishlist, market_prices)
        html_path = Path(__file__).parent / "optimizer_results.html"
        with open(html_path, "w", encoding="utf-8") as f:
            f.write(html)
        print(f"\nHTML report saved to: {html_path}")
        webbrowser.open(f"file://{html_path.absolute()}")
    else:
        print("\nNo combination of 1-3 sellers covers the full wishlist.")
