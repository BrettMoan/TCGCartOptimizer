#!/usr/bin/env python3
"""
Import Pokemon decklists and convert to wishlist.txt format.

Supports standard decklist format: "1 Latias ex SSP 76"
- Quantity Card_Name Set_Code Collector_Number
- Outputs: product_id,quantity  # Card Name SET NUM
"""

import re
import json
import requests
import time
from pathlib import Path
from typing import Dict, List, Tuple, Optional

# Pokemon Set Code to TCGPlayer Set Name mapping
# Based on official abbreviations from Bulbapedia
# Note: TCGPlayer may use "SV08" or "SV8" format - we'll try both
POKEMON_SET_CODES = {
    # Scarlet & Violet Series (2023-2025)
    # Format: abbreviation -> TCGPlayer set name
    "SSP": "Surging Sparks",           # SV8
    "SCR": "Stellar Crown",            # SV7
    "SFA": "Shrouded Fable",           # SV6.5
    "TWM": "Twilight Masquerade",      # SV6
    "TEF": "Temporal Forces",          # SV5
    "PAR": "Paradox Rift",             # SV4
    "PAF": "Paldean Fates",            # SV4.5
    "OBF": "Obsidian Flames",          # SV3
    "MEW": "151",                      # SV3.5
    "PAL": "Paldea Evolved",           # SV2
    "SVI": "Scarlet & Violet",         # SV1
    "PRE": "Prismatic Evolutions",     # SV8.5
    "JTG": "Journey Together",         # SV9
    "DRI": "Destined Rivals",          # SV10
    "BLK": "Black Bolt",               # ZSV10.5
    "WHT": "White Flare",              # RSV10.5

    # Mega Evolution Series
    "MEG": "Mega Evolution",           # 1
    "PFL": "Phantasmal Flames",        # 2

    # Special Sets
    "PR-SV": "SV Black Star Promos",
    "SVE": "Scarlet & Violet Energies",
    "MEE": "Mega Evolution Energies",

    # Sword & Shield Series (2020-2023)
    "CRZ": "Crown Zenith",
    "SIT": "Silver Tempest",
    "LOR": "Lost Origin",
    "PGO": "Pokemon GO",
    "ASR": "Astral Radiance",
    "BRS": "Brilliant Stars",
    "FST": "Fusion Strike",
    "CEL": "Celebrations",
    "EVS": "Evolving Skies",
    "CRE": "Chilling Reign",
    "BST": "Battle Styles",
    "SHF": "Shining Fates",
    "VIV": "Vivid Voltage",
    "DAA": "Darkness Ablaze",
    "RCL": "Rebel Clash",
    "SSH": "Sword & Shield Base Set",

    # Add more as needed
}

CACHE_DIR = Path(__file__).parent / "cache"
REQUEST_DELAY = 0.5  # Seconds between API requests


def parse_decklist_line(line: str) -> Optional[Dict[str, any]]:
    """
    Parse a decklist line into components.

    Format: "1 Latias ex SSP 76"

    Returns:
        Dict with 'quantity', 'name', 'set_code', 'number' or None if invalid
    """
    line = line.strip()

    # Skip empty lines and comments
    if not line or line.startswith('#'):
        return None

    # Pattern: quantity card_name set_code number
    # Example: "1 Latias ex SSP 76"
    # Card names can have spaces, so we need to be smart

    # Split on whitespace
    parts = line.split()

    if len(parts) < 4:
        return None  # Not enough parts

    try:
        quantity = int(parts[0])
    except ValueError:
        return None  # First part must be quantity

    # Last part is collector number
    collector_number = parts[-1]

    # Second to last is set code (usually 2-4 uppercase letters)
    set_code = parts[-2].upper()

    # Everything between quantity and set code is the card name
    card_name = ' '.join(parts[1:-2])

    return {
        'quantity': quantity,
        'name': card_name,
        'set_code': set_code,
        'number': collector_number
    }


def normalize_collector_number(number_str: str) -> str:
    """
    Normalize collector number for comparison.

    '076/191' -> '76'
    '76' -> '76'
    None/empty -> ''
    """
    if not number_str:
        return ''

    # Extract number before slash and remove leading zeros
    num_part = number_str.split('/')[0]

    try:
        return str(int(num_part))
    except ValueError:
        return ''


def is_world_championship_deck(card: Dict) -> bool:
    """
    Check if a card is from World Championship Decks or Jumbo Cards (not tournament legal).

    Returns:
        True if card is not playable, False otherwise
    """
    set_name = card.get('setName', '').lower()
    product_name = card.get('productName', '').lower()

    # Filter out World Championship cards
    if 'world championship' in set_name:
        return True
    if 'wcs' in set_name:
        return True

    # Filter out Jumbo cards (oversized promotional cards)
    if 'jumbo' in set_name or 'jumbo' in product_name:
        return True

    return False


def search_card_bulk_api(card_name: str, set_name: str = None) -> List[Dict]:
    """
    Search for cards using TCGPlayer's bulk search API.

    Args:
        card_name: Card name to search
        set_name: Optional TCGPlayer set name to filter by

    Returns:
        List of matching card results (excluding World Championship Decks)
    """
    url = "https://mp-search-api.tcgplayer.com/v1/search/request"
    params = {
        "q": card_name,
        "isList": "false",
        "mpfev": "4475"
    }

    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Referer': 'https://www.tcgplayer.com/',
        'Content-Type': 'application/json'
    }

    payload = {
        "algorithm": "sales_dismax",
        "from": 0,
        "size": 50,  # Get enough results to find matches
        "filters": {
            "term": {
                "productLineName": ["pokemon"]
            },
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
        "settings": {"useFuzzySearch": True},
        "sort": {}
    }

    # Add set filter if provided
    if set_name:
        payload["filters"]["term"]["setName"] = [set_name]

    try:
        response = requests.post(url, params=params, headers=headers, json=payload, timeout=10)

        if response.status_code != 200:
            print(f"[ERROR] Search API returned {response.status_code}")
            return []

        data = response.json()

        if not data.get('results') or len(data['results']) == 0:
            return []

        all_results = data['results'][0].get('results', [])

        # Filter out World Championship Decks
        filtered_results = [card for card in all_results if not is_world_championship_deck(card)]

        return filtered_results

    except Exception as e:
        print(f"[ERROR] Search failed: {e}")
        return []


def extract_card_text(card: Dict) -> str:
    """
    Extract card text (abilities + attacks) for comparison.

    Returns normalized string of card functionality.
    """
    attrs = card.get('customAttributes', {})

    text_parts = []

    # Add description (abilities, poke-powers)
    if 'description' in attrs and attrs['description']:
        text_parts.append(attrs['description'])

    # Add attacks
    for i in range(1, 5):
        attack_key = f'attack{i}'
        if attack_key in attrs and attrs[attack_key]:
            text_parts.append(attrs[attack_key])

    # Filter out None values and normalize: lowercase, remove extra whitespace
    text_parts = [str(part) for part in text_parts if part is not None]
    text = ' '.join(text_parts).lower()
    text = re.sub(r'\s+', ' ', text).strip()

    return text


def find_cheapest_equivalent(target_card: Dict, all_results: List[Dict]) -> Optional[Dict]:
    """
    Find the cheapest card with identical text/functionality.

    Args:
        target_card: The card from the decklist
        all_results: All cards with the same name

    Returns:
        Cheapest equivalent card or None
    """
    target_text = extract_card_text(target_card)

    equivalents = []
    for card in all_results:
        if extract_card_text(card) == target_text:
            equivalents.append(card)

    if not equivalents:
        return None

    # Sort by market price (ascending)
    equivalents.sort(key=lambda c: c.get('marketPrice', float('inf')))

    return equivalents[0]


def resolve_card(card_entry: Dict, find_cheapest: bool = False) -> Optional[Dict]:
    """
    Resolve a decklist entry to a TCGPlayer product ID.

    Args:
        card_entry: Dict with 'name', 'set_code', 'number', 'quantity'
        find_cheapest: If True, find cheapest equivalent card

    Returns:
        Dict with 'product_id', 'quantity', 'card_name', 'set_code', 'number', 'price'
        or None if not found
    """
    # Map set code to TCGPlayer set name
    tcg_set_name = POKEMON_SET_CODES.get(card_entry['set_code'])

    if not tcg_set_name:
        print(f"[WARNING] Unknown set code: {card_entry['set_code']}")
        print(f"         Add to POKEMON_SET_CODES in import_decklist.py")
        print(f"         Card: {card_entry['name']} {card_entry['set_code']} {card_entry['number']}")
        return None

    # Search for the card
    print(f"Searching: {card_entry['name']} {card_entry['set_code']} {card_entry['number']}")

    # Search WITHOUT set filter to get all versions
    # This is more reliable as TCGPlayer's set names can vary
    results = search_card_bulk_api(card_entry['name'])

    if not results:
        print(f"[ERROR] No results found for: {card_entry['name']}")
        return None

    # Filter by collector number AND set name (using partial matching)
    target_number = normalize_collector_number(card_entry['number'])

    matches = []
    for card in results:
        # Try customAttributes.number first
        card_number = card.get('customAttributes', {}).get('number', '')

        # If not in customAttributes, try extracting from productName
        if not card_number:
            # productName format: "Card Name - 038/064"
            product_name = card.get('productName', '')
            if ' - ' in product_name:
                number_part = product_name.split(' - ')[-1]
                if '/' in number_part:
                    card_number = number_part

        normalized_card_number = normalize_collector_number(card_number)

        # Check if collector number matches
        if normalized_card_number == target_number:
            card_set_name = card.get('setName', '').lower()

            # Partial match on set name (e.g., "Paldean Fates" in "SV04.5: Paldean Fates")
            if tcg_set_name.lower() in card_set_name or card_set_name in tcg_set_name.lower():
                matches.append(card)

    if not matches:
        # Fallback: Try finding any card with matching number (ignore set)
        # Then use card text comparison to verify it's the same card
        print(f"  No exact match found, trying fallback with just collector number...")

        number_matches = []
        for card in results:
            card_number = card.get('customAttributes', {}).get('number', '')
            if not card_number:
                product_name = card.get('productName', '')
                if ' - ' in product_name:
                    number_part = product_name.split(' - ')[-1]
                    if '/' in number_part:
                        card_number = number_part

            if normalize_collector_number(card_number) == target_number:
                number_matches.append(card)

        if number_matches:
            # If we found cards with matching number, pick the first one
            # and use it as reference for card text
            print(f"  Found {len(number_matches)} cards with matching number from different sets")
            reference_card = number_matches[0]
            reference_text = extract_card_text(reference_card)

            # Find the cheapest card with matching text
            text_matches = []
            for card in number_matches:
                if extract_card_text(card) == reference_text:
                    text_matches.append(card)

            if text_matches:
                # Sort by price and pick cheapest
                text_matches.sort(key=lambda c: c.get('marketPrice', float('inf')))
                matches = [text_matches[0]]
                print(f"  Using equivalent card: {matches[0].get('productName')} from {matches[0].get('setName')}")

        if not matches:
            print(f"[ERROR] No match for collector number {card_entry['number']}")
            print(f"        Found {len(results)} cards named '{card_entry['name']}' but wrong numbers")
            # Debug: show what numbers and sets were found
            sample_info = []
            for card in results[:5]:
                card_num = card.get('customAttributes', {}).get('number', '')
                if not card_num:
                    product_name = card.get('productName', '')
                    if ' - ' in product_name:
                        card_num = product_name.split(' - ')[-1]
                if card_num:
                    set_name = card.get('setName', 'Unknown')
                    normalized_num = normalize_collector_number(card_num)
                    match_status = "✓" if normalized_num == target_number else "✗"
                    sample_info.append(f"{match_status} {card_num} (set: '{set_name}')")
            if sample_info:
                print(f"        Sample results:")
                for info in sample_info[:5]:
                    print(f"          {info}")
            return None

    # If find_cheapest mode, search for equivalent cards
    if find_cheapest and len(matches) == 1:
        target_card = matches[0]

        # Search all versions of this card
        all_versions = search_card_bulk_api(card_entry['name'])

        cheapest = find_cheapest_equivalent(target_card, all_versions)

        if cheapest and cheapest.get('productId') != target_card.get('productId'):
            original_price = target_card.get('marketPrice', 0)
            cheaper_price = cheapest.get('marketPrice', 0)
            savings = original_price - cheaper_price

            print(f"  → Found cheaper equivalent: {cheapest.get('productName')}")
            print(f"     Original: ${original_price:.2f} → Cheaper: ${cheaper_price:.2f} (save ${savings:.2f})")
            matches = [cheapest]

    if len(matches) > 1:
        print(f"[WARNING] Multiple matches found:")
        for m in matches:
            print(f"  - {m.get('productName')} (Set: {m.get('setName')})")
        print(f"Using first match: {matches[0].get('productName')}")

    card = matches[0]

    return {
        'product_id': card.get('productId'),
        'quantity': card_entry['quantity'],
        'card_name': card_entry['name'],
        'set_code': card_entry['set_code'],
        'number': card_entry['number'],
        'price': card.get('marketPrice', 0),
        'full_name': card.get('productName')
    }


def import_decklist(decklist_text: str, find_cheapest: bool = False) -> List[Dict]:
    """
    Import a full decklist and resolve all cards.

    Args:
        decklist_text: Full decklist text (multiple lines)
        find_cheapest: If True, find cheapest equivalent cards

    Returns:
        List of resolved cards
    """
    lines = decklist_text.strip().split('\n')

    resolved = []

    for line in lines:
        entry = parse_decklist_line(line)

        if not entry:
            continue  # Skip invalid lines

        card = resolve_card(entry, find_cheapest=find_cheapest)

        if card:
            resolved.append(card)
            time.sleep(REQUEST_DELAY)  # Rate limiting

    return resolved


def format_wishlist_output(cards: List[Dict]) -> str:
    """
    Format resolved cards as wishlist.txt entries.

    Returns:
        Formatted string ready to append to wishlist.txt
    """
    lines = []

    for card in cards:
        # Format: product_id,quantity  # Card Name SET NUM
        comment = f"# {card['card_name']} {card['set_code']} {card['number']}"
        line = f"{int(card['product_id'])},{card['quantity']}  {comment}"
        lines.append(line)

    return '\n'.join(lines)


if __name__ == "__main__":
    import sys
    import argparse

    parser = argparse.ArgumentParser(description="Import Pokemon decklists to wishlist.txt format")
    parser.add_argument('input_file', nargs='?', help='Decklist file to import (or use stdin)')
    parser.add_argument('--cheapest', '-c', action='store_true',
                        help='Find cheapest equivalent cards with same attacks/abilities')
    parser.add_argument('--output', '-o', help='Output file (default: print to stdout)')
    parser.add_argument('--append', '-a', action='store_true',
                        help='Append to wishlist.txt automatically')

    args = parser.parse_args()

    print("="*70)
    print("Pokemon Decklist Importer")
    print("="*70)
    print()

    # Check for input file
    if args.input_file:
        input_file = Path(args.input_file)

        if not input_file.exists():
            print(f"Error: File not found: {input_file}")
            sys.exit(1)

        with open(input_file, 'r') as f:
            decklist_text = f.read()

        print(f"Importing from: {input_file}")
    else:
        print("Paste your decklist below (Ctrl+D or Ctrl+Z when done):")
        print("Format: quantity card_name SET# number")
        print("Example: 1 Latias ex SSP 76")
        print()

        lines = []
        try:
            while True:
                line = input()
                lines.append(line)
        except EOFError:
            pass

        decklist_text = '\n'.join(lines)

    if not decklist_text.strip():
        print("No decklist provided")
        sys.exit(1)

    find_cheapest = args.cheapest
    if find_cheapest:
        print("\n[Mode: Finding cheapest equivalent cards]")

    print()
    print("="*70)
    print("Resolving cards...")
    print("="*70)
    print()

    # Import the decklist
    cards = import_decklist(decklist_text, find_cheapest=find_cheapest)

    if not cards:
        print("\nNo cards resolved successfully")
        sys.exit(1)

    # Generate wishlist output
    output = format_wishlist_output(cards)

    print()
    print("="*70)
    print("RESULTS")
    print("="*70)
    print()
    print(output)
    print()

    # Handle output/append
    wishlist_path = Path(__file__).parent / "wishlist.txt"

    if args.output:
        # Write to specified output file
        with open(args.output, 'w') as f:
            f.write(output + '\n')
        print(f"\n✓ Saved to {args.output}")

    elif args.append:
        # Append to wishlist.txt
        with open(wishlist_path, 'a') as f:
            f.write('\n' + output + '\n')
        print(f"\n✓ Appended to {wishlist_path}")

    elif wishlist_path.exists():
        # Interactive prompt
        try:
            print(f"\nAppend to {wishlist_path}? [y/N]: ", end='', flush=True)
            response = input().strip().lower()

            if response in ['y', 'yes']:
                with open(wishlist_path, 'a') as f:
                    f.write('\n' + output + '\n')
                print(f"✓ Appended to {wishlist_path}")
            else:
                print("\nNot appended. Copy the output above manually if desired.")
        except EOFError:
            print("\nNot appended (non-interactive mode). Copy the output above manually if desired.")
    else:
        print(f"\n{wishlist_path} not found. Copy the output above to create it.")

    # Summary
    print()
    print("="*70)
    print(f"Successfully resolved {len(cards)} cards")
    total_value = sum(c['price'] for c in cards)
    print(f"Total market value: ${total_value:.2f}")
    print("="*70)
