import requests
import json

# Test 1: Try isList=true with product IDs in the query
def test_list_query():
    """Test if we can query specific card IDs with isList=true"""

    card_ids = [654443, 654425, 589983]

    url = "https://mp-search-api.tcgplayer.com/v1/search/request"

    # Try different approaches
    tests = [
        # Test 1: Product IDs in query string
        {
            "name": "Product IDs in q parameter",
            "params": {"q": ",".join(map(str, card_ids)), "isList": "true", "mpfev": "4475"},
            "payload": {
                "algorithm": "sales_dismax",
                "from": 0,
                "size": 50,
                "filters": {"term": {"productLineName": ["pokemon"]}, "range": {}, "match": {}},
                "listingSearch": {
                    "context": {"cart": {}},
                    "filters": {
                        "term": {"sellerStatus": "Live", "channelId": 0},
                        "range": {"quantity": {"gte": 1}},
                        "exclude": {"channelExclusion": 0}
                    }
                },
                "context": {"cart": {}, "shippingCountry": "US"},
                "settings": {"useFuzzySearch": False},
                "sort": {}
            }
        },
        # Test 2: Product IDs in filters
        {
            "name": "Product IDs in filters",
            "params": {"isList": "true", "mpfev": "4475"},
            "payload": {
                "algorithm": "sales_dismax",
                "from": 0,
                "size": 50,
                "filters": {
                    "term": {"productId": card_ids, "productLineName": ["pokemon"]},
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
                "settings": {"useFuzzySearch": False},
                "sort": {}
            }
        },
        # Test 3: Just product IDs, no product line filter
        {
            "name": "Just product IDs",
            "params": {"isList": "true", "mpfev": "4475"},
            "payload": {
                "algorithm": "sales_dismax",
                "from": 0,
                "size": 50,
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
        }
    ]

    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Referer': 'https://www.tcgplayer.com/',
        'Content-Type': 'application/json'
    }

    for test in tests:
        print(f"\n{'='*70}")
        print(f"Testing: {test['name']}")
        print(f"{'='*70}")

        try:
            response = requests.post(
                url,
                params=test['params'],
                headers=headers,
                json=test['payload'],
                timeout=10
            )

            print(f"Status: {response.status_code}")

            if response.status_code == 200:
                data = response.json()

                # Check if we got results
                if 'results' in data and len(data['results']) > 0:
                    print(f"✓ Got {len(data['results'])} results!")

                    # Show first result structure
                    first = data['results'][0]
                    print(f"\nFirst result keys: {first.keys()}")

                    if 'productId' in first:
                        print(f"Product ID: {first['productId']}")
                    if 'productName' in first:
                        print(f"Product Name: {first['productName']}")
                    if 'marketPrice' in first:
                        print(f"Market Price: ${first['marketPrice']:.2f}")

                    # Show all product IDs found
                    product_ids = [r.get('productId') for r in data['results'] if 'productId' in r]
                    print(f"\nProduct IDs in response: {product_ids}")

                    # Save full response for inspection
                    with open('test_bulk_response.json', 'w') as f:
                        json.dump(data, f, indent=2)
                    print("\n✓ Full response saved to test_bulk_response.json")
                else:
                    print("✗ No results in response")
                    print(f"Response keys: {data.keys()}")
            else:
                print(f"✗ Failed: {response.text[:200]}")

        except Exception as e:
            print(f"✗ Error: {e}")


if __name__ == "__main__":
    test_list_query()
