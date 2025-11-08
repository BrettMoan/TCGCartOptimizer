import requests
import json

# The card ID you found
card_id = 589897

# Make the request
url = f"https://mp-search-api.tcgplayer.com/v1/product/{card_id}/listings"
params = {
    'mpfev': '4404'
}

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
    "from": 0,
    "size": 50,  # You can increase this to get more results per request!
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

response = requests.post(url, params=params, headers=headers, json=payload)

# Check if it worked
if response.status_code == 200:
    data = response.json()
    print(json.dumps(data, indent=2))  # Pretty print the JSON
else:
    print(f"Request failed with status code: {response.status_code}")
