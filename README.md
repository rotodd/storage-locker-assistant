# Storage Locker MCP Server

An MCP (Model Context Protocol) server that lets you manage a personal storage locker inventory through natural language using Claude. Ask questions like "where's my winter coat?" or "what's in Box 7?" and Claude will search, add, update, and remove items for you.

## What is MCP?

[Model Context Protocol](https://modelcontextprotocol.io) is an open standard created by Anthropic that lets AI models connect to external tools and data sources. This server exposes your inventory as a set of tools that Claude can call during a conversation.

## Setup

### Prerequisites

- Python 3.10+
- [uv](https://docs.astral.sh/uv/) package manager
- [Claude Desktop](https://claude.ai/download) or [Claude Code](https://docs.anthropic.com/en/docs/claude-code)

### Install

```bash
git clone https://github.com/rotodd/storage-locker-assistant.git
cd storage-locker-assistant
uv venv
source .venv/bin/activate
uv add "mcp[cli]"
```

### Prepare your inventory

The server expects a SQLite database called `inventory.db` in the project root. On first run, the server creates an empty database automatically. Just start chatting with Claude and add items naturally: "I put a blue suitcase in the front right area."

If you already have inventory data, you can populate the database using any SQLite tool. The table schema is:

| Column | Description | Example |
|--------|-------------|---------|
| row_key | Unique item ID | `INV-0042` |
| item_name | Name of the item | `Shoe Rack` |
| box_container | Box label, "None", or "Unknown" | `Box 7` |
| location_zone | Zone in storage locker | `Front-Right` |
| location_description | Detailed position | `On top of bathroom trolley` |
| access_difficulty | How hard to reach | `Easy - immediately accessible` |
| quantity | Number of items | `1` |
| notes | Additional details | `From IKEA` |
| source | Where the data came from | `Photos of storage locker contents` |
| last_modified | Last update timestamp | `2025-12-05T14:30:00Z` |

### Connect to Claude

**Claude Code:**

```bash
claude mcp add storage-locker-assistant -- uv --directory /path/to/storage-locker-assistant run server.py
```

Verify with `/mcp` inside Claude Code.

**Claude Desktop:**

Add to `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "storage-locker": {
      "command": "/path/to/uv",
      "args": [
        "--directory",
        "/path/to/storage-locker-assistant",
        "run",
        "server.py"
      ]
    }
  }
}
```

Restart Claude Desktop after saving.

## Tools

The server exposes four tools:

| Tool | Description |
|------|-------------|
| `search_items` | Find items by name, box, or zone. Returns all items if no filters match, so Claude can apply fuzzy matching. |
| `add_item` | Add a new item to the inventory. |
| `update_item` | Update an item's details. First calls `search_items` to find the item's unique ID. |
| `remove_item` | Remove an item. First calls `search_items` to find the item's unique ID. |

## Example queries

- "What items are hard to access?"
- "I moved the yoga mats to the front left"
- "I took out the sleeping mat"
- "I added a new lamp to Box 10"

