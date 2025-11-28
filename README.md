# Cloudflare Analytics Script

Fetches data transfer and request counts for all zones in a Cloudflare account for a specific month.

## Features

- **Persistent Configuration**: API token and account ID are stored locally for reuse
- **Account Name Display**: Fetches and displays account name for better visual identification
- **Timezone Detection**: Automatically detects your local timezone
- **Monthly Analytics**: Query any month (defaults to previous month)
- **Comprehensive Metrics**: Shows requests, data transfer, cached requests, and cached data
- **Cache Statistics**: Calculates cache hit ratio and bandwidth saved

## Requirements

- Python 3.7+
- `requests` library

## Installation

```bash
pip install -r requirements.txt
```

## Usage

```bash
python cloudflare_analytics.py
```

### First Run

On first run, the script will prompt for:

1. **API Token**: Create one at https://dash.cloudflare.com/profile/api-tokens
   - Required permissions:
     - Account Settings: Read
     - Account Analytics: Read
     - Zone: Read (for all zones)

2. **Account ID**: Found in Cloudflare Dashboard > Any zone > Overview > Right sidebar

These credentials are saved to `.cloudflare_config.json` for future use.

### Selecting a Month

- Press Enter to use the default (previous month)
- Or enter a specific month in `YYYY-MM` format (e.g., `2024-10`)

## Output

The script displays:

- Per-zone statistics:
  - Total requests
  - Data transfer (bandwidth)
  - Cached requests
  - Cached data

- Summary totals:
  - Total zones
  - Total requests across all zones
  - Total data transfer
  - Cache hit ratio
  - Bandwidth saved percentage

## Configuration File

Credentials are stored in `.cloudflare_config.json`:

```json
{
  "api_token": "your-api-token",
  "account_tag": "your-account-id",
  "account_name": "Your Account Name"
}
```

**Security Note**: Keep this file secure and do not commit it to version control.

## License

MIT
