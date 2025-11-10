# Freshservice to Azure AI Search Pipeline

Data extraction and indexing pipeline that syncs Freshservice tickets, problems, and changes to Azure AI Search with full conversation history. Microsoft Copilot Studio Agent linked.

## Features

- Full conversation history indexing
- Incremental updates with checkpoint system
- Rate limiting and retry logic
- Semantic search support
- Batch processing optimization

## Requirements

- Python 3.8+
- Azure AI Search service
- Freshservice API credentials

## Installation

```bash
pip install -r requirements.txt
```

## Configuration

Copy the example config and add your credentials:

```bash
cp config.example.json config.json
```

Edit `config.json`:

```json
{
  "freshservice": {
    "api_key": "your-api-key",
    "domain": "your-domain.freshservice.com"
  },
  "azure_search": {
    "endpoint": "https://your-resource.search.windows.net",
    "api_key": "your-azure-api-key"
  }
}
```

## Usage

Run the complete pipeline:

```bash
python run_all.py
```

Or run individual steps:

```bash
python extract_data.py    # Extract from Freshservice API
python prepare_data.py     # Process and combine data
python create_index.py     # Create Azure search indices
python index_data.py       # Upload to Azure
```

## Pipeline Overview

```
Freshservice API → Extract → Prepare → Create Index → Upload to Azure
                      ↓          ↓           ↓              ↓
                   data/    prepared/    schemas      indexed docs
```

### 1. Extract

Pulls data from Freshservice API with:
- Configurable date filters (`updated_since`)
- Rate limiting (default: 0.3s between requests)
- Checkpoint system (saves progress every 100 tickets)
- Automatic retry on failures

### 2. Prepare

Processes raw data:
- Combines tickets with conversations
- Converts HTML to markdown
- Flattens nested structures
- Validates required fields

### 3. Create Index

Generates Azure AI Search schemas with:
- Searchable fields (subject, description, conversations)
- Filterable fields (status, priority, category)
- Facetable fields (tags, type)
- Custom field support

### 4. Index

Uploads documents in batches:
- Default batch size: 100
- Automatic retry on failures
- Progress tracking

## Configuration Options

### Date Filtering

Extract only recent data:

```json
{
  "settings": {
    "updated_since": "2025-01-01T00:00:00Z"
  }
}
```

### Rate Limiting

Adjust API request delay:

```json
{
  "settings": {
    "rate_limit_delay": 0.3
  }
}
```

Values:
- `0.3`: Safe (recommended)
- `0.2`: Moderate
- `0.1`: Aggressive (dev note: expect rate limit errors; consult API documentation)

### Checkpoint System

Enable progress saving:

```json
{
  "settings": {
    "checkpoint_enabled": true
  }
}
```

If interrupted, rerun the same command to resume from last checkpoint.

## Data Structure

### Indexed Fields

**Tickets:**
- `id` - Unique identifier
- `subject` - Ticket title
- `description` - Ticket body
- `conversations` - Full conversation history
- `status`, `priority`, `ticket_type` - Metadata
- `created_at`, `updated_at` - Timestamps
- `custom_fields` - Freshservice custom fields

**Problems & Changes:**
Similar structure with entity-specific fields.

## Troubleshooting

**Rate limit errors (429):**
- Increase `rate_limit_delay` to 0.5 or higher

**Checkpoint not resuming:**
- Check for `.checkpoint.json` in `data/tickets/`
- Ensure `checkpoint_enabled: true` in config

**Missing conversations:**
- Verify API has access to conversations endpoint
- Check `data/tickets/conversations.json` exists

**Azure indexing fails:**
- Verify API key has write permissions
- Check index name matches config
- Review schema compatibility

## Performance

Typical processing times (10,000 tickets):

| Step | Time | Notes |
|------|------|-------|
| Extract | 6-8h | Limited by API rate (0.3s) |
| Prepare | 30s | CPU bound |
| Create Index | 5s | Azure API call |
| Index | 2min | Batch uploads |

## Project Structure

```
.
├── config.json               # Your credentials (gitignored per default)
├── config.example.json       # Configuration template
├── extract_data.py           # API extraction logic
├── prepare_data.py           # Data processing
├── create_index.py           # Schema generation
├── index_data.py             # Azure upload
├── run_all.py                # Full pipeline runner
├── requirements.txt          # Python dependencies
├── data/                     # Extracted raw data
├── prepared_data/            # Processed data
└── logs/                     # Execution logs
```

## License

MIT
