#!/usr/bin/env python3
"""
Cloudflare Analytics Script
Fetches data transfer and request counts for all zones in a Cloudflare account.
"""

import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from calendar import monthrange
import requests

# Config file path (same directory as script)
CONFIG_FILE = Path(__file__).parent / ".cloudflare_config.json"

# Cloudflare API endpoints
CF_API_BASE = "https://api.cloudflare.com/client/v4"
CF_GRAPHQL_ENDPOINT = "https://api.cloudflare.com/client/v4/graphql"


def get_local_timezone():
    """Detect and return local timezone offset."""
    try:
        import time
        offset_seconds = -time.timezone if time.daylight == 0 else -time.altzone
        offset_hours = offset_seconds // 3600
        offset_minutes = abs(offset_seconds % 3600) // 60
        sign = "+" if offset_hours >= 0 else "-"
        tz_string = f"UTC{sign}{abs(offset_hours):02d}:{offset_minutes:02d}"
        return tz_string, offset_seconds
    except Exception:
        return "UTC+00:00", 0


def load_config():
    """Load configuration from file."""
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, "r") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            return {}
    return {}


def save_config(config):
    """Save configuration to file."""
    with open(CONFIG_FILE, "w") as f:
        json.dump(config, f, indent=2)
    print(f"✓ Configuration saved to {CONFIG_FILE}")


def get_api_token(config):
    """Get API token from config or prompt user."""
    if config.get("api_token"):
        print(f"✓ Using stored API token (ending in ...{config['api_token'][-4:]})")
        return config["api_token"]
    
    print("\n" + "=" * 60)
    print("API Token Setup")
    print("=" * 60)
    print("You need a Cloudflare API token with the following permissions:")
    print("  - Account Settings: Read")
    print("  - Account Analytics: Read")
    print("  - Zone: Read (for all zones)")
    print("\nCreate one at: https://dash.cloudflare.com/profile/api-tokens")
    
    token = input("\nEnter your Cloudflare API token: ").strip()
    if not token:
        print("Error: API token is required.")
        sys.exit(1)
    
    config["api_token"] = token
    return token


def get_account_tag(config):
    """Get account tag from config or prompt user."""
    if config.get("account_tag"):
        account_name = config.get("account_name", "Unknown")
        print(f"✓ Using stored account: {account_name} ({config['account_tag'][:8]}...)")
        return config["account_tag"]
    
    print("\n" + "=" * 60)
    print("Account Setup")
    print("=" * 60)
    print("Find your Account ID in the Cloudflare dashboard:")
    print("  Dashboard > Any zone > Overview > Right sidebar > Account ID")
    
    tag = input("\nEnter your Cloudflare Account ID (tag): ").strip()
    if not tag:
        print("Error: Account tag is required.")
        sys.exit(1)
    
    config["account_tag"] = tag
    return tag


def fetch_account_name(api_token, account_tag):
    """Fetch account name from Cloudflare API."""
    headers = {
        "Authorization": f"Bearer {api_token}",
        "Content-Type": "application/json"
    }
    
    url = f"{CF_API_BASE}/accounts/{account_tag}"
    response = requests.get(url, headers=headers)
    
    if response.status_code == 200:
        data = response.json()
        if data.get("success") and data.get("result"):
            return data["result"].get("name", "Unknown Account")
    
    return None


def fetch_all_zones(api_token, account_tag):
    """Fetch all zones for the account."""
    headers = {
        "Authorization": f"Bearer {api_token}",
        "Content-Type": "application/json"
    }
    
    zones = []
    page = 1
    per_page = 50
    
    while True:
        url = f"{CF_API_BASE}/zones?account.id={account_tag}&page={page}&per_page={per_page}"
        response = requests.get(url, headers=headers)
        
        if response.status_code != 200:
            print(f"Error fetching zones: {response.status_code}")
            print(response.text)
            sys.exit(1)
        
        data = response.json()
        if not data.get("success"):
            print(f"API Error: {data.get('errors', 'Unknown error')}")
            sys.exit(1)
        
        zones.extend(data.get("result", []))
        
        result_info = data.get("result_info", {})
        total_pages = result_info.get("total_pages", 1)
        
        if page >= total_pages:
            break
        page += 1
    
    return zones


def get_month_range(year, month, tz_offset_seconds=0):
    """Get start and end datetime for a given month."""
    # First day of the month at 00:00:00
    start_date = datetime(year, month, 1, 0, 0, 0)
    
    # Last day of the month at 23:59:59
    _, last_day = monthrange(year, month)
    end_date = datetime(year, month, last_day, 23, 59, 59)
    
    return start_date, end_date


def fetch_zone_analytics(api_token, zone_id, zone_name, start_date, end_date):
    """Fetch analytics for a single zone using GraphQL API."""
    headers = {
        "Authorization": f"Bearer {api_token}",
        "Content-Type": "application/json"
    }
    
    # GraphQL query for zone analytics
    query = """
    query ZoneAnalytics($zoneTag: String!, $since: Time!, $until: Time!) {
        viewer {
            zones(filter: {zoneTag: $zoneTag}) {
                httpRequests1dGroups(
                    limit: 1000
                    filter: {date_geq: $since, date_leq: $until}
                ) {
                    sum {
                        requests
                        bytes
                        cachedRequests
                        cachedBytes
                    }
                    dimensions {
                        date
                    }
                }
            }
        }
    }
    """
    
    variables = {
        "zoneTag": zone_id,
        "since": start_date.strftime("%Y-%m-%d"),
        "until": end_date.strftime("%Y-%m-%d")
    }
    
    payload = {
        "query": query,
        "variables": variables
    }
    
    response = requests.post(CF_GRAPHQL_ENDPOINT, headers=headers, json=payload)
    
    if response.status_code != 200:
        return None, f"HTTP {response.status_code}"
    
    data = response.json()
    
    if data.get("errors"):
        return None, data["errors"][0].get("message", "Unknown GraphQL error")
    
    try:
        zones_data = data["data"]["viewer"]["zones"]
        if not zones_data:
            return {"requests": 0, "bytes": 0, "cached_requests": 0, "cached_bytes": 0}, None
        
        http_requests = zones_data[0].get("httpRequests1dGroups", [])
        
        total_requests = 0
        total_bytes = 0
        total_cached_requests = 0
        total_cached_bytes = 0
        
        for group in http_requests:
            sum_data = group.get("sum", {})
            total_requests += sum_data.get("requests", 0)
            total_bytes += sum_data.get("bytes", 0)
            total_cached_requests += sum_data.get("cachedRequests", 0)
            total_cached_bytes += sum_data.get("cachedBytes", 0)
        
        return {
            "requests": total_requests,
            "bytes": total_bytes,
            "cached_requests": total_cached_requests,
            "cached_bytes": total_cached_bytes
        }, None
    except (KeyError, IndexError, TypeError) as e:
        return None, str(e)


def format_bytes(bytes_value):
    """Format bytes to human-readable string."""
    if bytes_value == 0:
        return "0 B"
    
    units = ["B", "KB", "MB", "GB", "TB", "PB"]
    unit_index = 0
    value = float(bytes_value)
    
    while value >= 1024 and unit_index < len(units) - 1:
        value /= 1024
        unit_index += 1
    
    return f"{value:.2f} {units[unit_index]}"


def format_number(num):
    """Format number with thousand separators."""
    return f"{num:,}"


def get_target_month():
    """Get the target month from user input."""
    now = datetime.now()
    
    # Default to previous month
    if now.month == 1:
        default_year = now.year - 1
        default_month = 12
    else:
        default_year = now.year
        default_month = now.month - 1
    
    print("\n" + "=" * 60)
    print("Select Month for Analytics")
    print("=" * 60)
    print(f"Default: {default_year}-{default_month:02d} (previous month)")
    
    user_input = input("\nEnter month (YYYY-MM) or press Enter for default: ").strip()
    
    if not user_input:
        return default_year, default_month
    
    try:
        parts = user_input.split("-")
        if len(parts) == 2:
            year = int(parts[0])
            month = int(parts[1])
            if 1 <= month <= 12 and 2000 <= year <= 2100:
                return year, month
        print(f"Invalid format. Using default: {default_year}-{default_month:02d}")
        return default_year, default_month
    except ValueError:
        print(f"Invalid format. Using default: {default_year}-{default_month:02d}")
        return default_year, default_month


def main():
    print("\n" + "=" * 70)
    print("   CLOUDFLARE ANALYTICS - Zone Data Transfer & Requests Report")
    print("=" * 70)
    
    # Detect timezone
    tz_string, tz_offset = get_local_timezone()
    print(f"\n✓ Detected timezone: {tz_string}")
    
    # Load existing config
    config = load_config()
    
    # Get API token
    api_token = get_api_token(config)
    
    # Get account tag
    account_tag = get_account_tag(config)
    
    # Fetch and display account name if not cached
    if not config.get("account_name") or config.get("account_name") == "Unknown":
        print("\nFetching account information...")
        account_name = fetch_account_name(api_token, account_tag)
        if account_name:
            config["account_name"] = account_name
            print(f"✓ Account Name: {account_name}")
        else:
            print("⚠ Could not fetch account name. Please verify your API token and account ID.")
            config["account_name"] = "Unknown"
    
    # Save config for reuse
    save_config(config)
    
    # Get target month
    year, month = get_target_month()
    start_date, end_date = get_month_range(year, month, tz_offset)
    
    month_name = start_date.strftime("%B %Y")
    
    print("\n" + "=" * 70)
    print(f"   Fetching Analytics for: {month_name}")
    print(f"   Account: {config.get('account_name', 'Unknown')}")
    print(f"   Period: {start_date.strftime('%Y-%m-%d')} to {end_date.strftime('%Y-%m-%d')}")
    print(f"   Timezone: {tz_string}")
    print("=" * 70)
    
    # Fetch all zones
    print("\nFetching zones...")
    zones = fetch_all_zones(api_token, account_tag)
    print(f"✓ Found {len(zones)} zone(s)")
    
    if not zones:
        print("\nNo zones found in this account.")
        sys.exit(0)
    
    # Fetch analytics for each zone
    print("\nFetching analytics for each zone...\n")
    
    results = []
    total_requests = 0
    total_bytes = 0
    total_cached_requests = 0
    total_cached_bytes = 0
    
    for i, zone in enumerate(zones, 1):
        zone_id = zone["id"]
        zone_name = zone["name"]
        print(f"  [{i}/{len(zones)}] {zone_name}...", end=" ", flush=True)
        
        analytics, error = fetch_zone_analytics(api_token, zone_id, zone_name, start_date, end_date)
        
        if error:
            print(f"Error: {error}")
            results.append({
                "name": zone_name,
                "id": zone_id,
                "error": error
            })
        else:
            print("OK")
            results.append({
                "name": zone_name,
                "id": zone_id,
                "requests": analytics["requests"],
                "bytes": analytics["bytes"],
                "cached_requests": analytics["cached_requests"],
                "cached_bytes": analytics["cached_bytes"]
            })
            total_requests += analytics["requests"]
            total_bytes += analytics["bytes"]
            total_cached_requests += analytics["cached_requests"]
            total_cached_bytes += analytics["cached_bytes"]
    
    # Print results
    print("\n" + "=" * 100)
    print(f"   ANALYTICS REPORT - {month_name}")
    print(f"   Account: {config.get('account_name', 'Unknown')}")
    print("=" * 100)
    
    # Header
    print(f"\n{'Zone Name':<40} {'Requests':>15} {'Data Transfer':>18} {'Cached Req':>15} {'Cached Data':>15}")
    print("-" * 105)
    
    # Sort by requests (descending)
    results.sort(key=lambda x: x.get("requests", 0), reverse=True)
    
    for result in results:
        if "error" in result:
            print(f"{result['name']:<40} {'ERROR: ' + result['error']}")
        else:
            print(f"{result['name']:<40} {format_number(result['requests']):>15} {format_bytes(result['bytes']):>18} {format_number(result['cached_requests']):>15} {format_bytes(result['cached_bytes']):>15}")
    
    # Totals
    print("-" * 105)
    print(f"{'TOTAL':<40} {format_number(total_requests):>15} {format_bytes(total_bytes):>18} {format_number(total_cached_requests):>15} {format_bytes(total_cached_bytes):>15}")
    print("=" * 100)
    
    # Summary
    print("\n" + "=" * 50)
    print("   SUMMARY")
    print("=" * 50)
    print(f"   Total Zones:           {len(zones)}")
    print(f"   Total Requests:        {format_number(total_requests)}")
    print(f"   Total Data Transfer:   {format_bytes(total_bytes)}")
    print(f"   Cached Requests:       {format_number(total_cached_requests)}")
    print(f"   Cached Data:           {format_bytes(total_cached_bytes)}")
    
    if total_requests > 0:
        cache_hit_ratio = (total_cached_requests / total_requests) * 100
        print(f"   Cache Hit Ratio:       {cache_hit_ratio:.2f}%")
    
    if total_bytes > 0:
        bandwidth_saved = (total_cached_bytes / total_bytes) * 100
        print(f"   Bandwidth Saved:       {bandwidth_saved:.2f}%")
    
    print("=" * 50)
    print(f"\nReport generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ({tz_string})")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nOperation cancelled by user.")
        sys.exit(0)
    except requests.exceptions.RequestException as e:
        print(f"\nNetwork error: {e}")
        sys.exit(1)
