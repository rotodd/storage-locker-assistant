import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from mcp.server.fastmcp import FastMCP

# Configure logging (stderr only — stdout is reserved for MCP protocol)
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize FastMCP server
mcp = FastMCP("storage-locker")

# Database path — sits alongside this server file
DB_PATH = Path(__file__).parent / "inventory.db"


def get_connection() -> sqlite3.Connection:
    """Create a connection to the SQLite database."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # Access columns by name
    return conn


def init_db():
    """Create the inventory table if it doesn't exist."""
    conn = get_connection()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS inventory (
            row_key TEXT PRIMARY KEY,
            item_name TEXT NOT NULL,
            box_container TEXT DEFAULT 'Unknown',
            location_zone TEXT DEFAULT 'Unknown',
            location_description TEXT DEFAULT 'Unknown',
            access_difficulty TEXT DEFAULT 'Unknown',
            quantity INTEGER DEFAULT 1,
            notes TEXT DEFAULT 'None',
            source TEXT DEFAULT 'Added via MCP',
            last_modified TEXT
        )
    """)
    conn.commit()
    conn.close()


def format_item(row: sqlite3.Row) -> str:
    """Format a database row into a readable string."""
    return (
        f"RowKey: {row['row_key']}\n"
        f"ItemName: {row['item_name']}\n"
        f"BoxContainer: {row['box_container']}\n"
        f"LocationZone: {row['location_zone']}\n"
        f"LocationDescription: {row['location_description']}\n"
        f"AccessDifficulty: {row['access_difficulty']}\n"
        f"Quantity: {row['quantity']}\n"
        f"Notes: {row['notes']}"
    )


@mcp.tool()
async def search_items(
    search_term: str = "",
    box: str = "",
    zone: str = "",
) -> str:
    """Find items in the storage locker inventory.

    Args:
        search_term: Keyword to search in item names and notes (optional)
        box: Filter by box container, e.g. "Box 7", "Camping Box" (optional)
        zone: Filter by location zone, e.g. "Front-Right", "Back" (optional)

    Call with no parameters to list all items.

    If filters are provided but no exact matches are found, all items are
    returned so you can apply fuzzy reasoning. For example, searching for
    "frisbee" might not match any item names, but you may notice it could
    be in a box labelled "Active Gear" based on context.

    Returns item details including RowKey (needed for updates and removals),
    ItemName, BoxContainer, LocationZone, AccessDifficulty, and Quantity.

    Examples:
        "Where's my winter coat?" -> search_items(search_term="winter coat")
        "What's in Box 7?" -> search_items(box="Box 7")
        "What's at the back?" -> search_items(zone="Back")
        "List everything" -> search_items()
    """
    try:
        conn = get_connection()

        # Build query with optional filters using SQLite's LIKE for
        # case-insensitive substring matching
        has_filters = bool(search_term or box or zone)
        conditions = []
        params = []

        if search_term:
            conditions.append("(item_name LIKE ? OR notes LIKE ?)")
            params.extend([f"%{search_term}%", f"%{search_term}%"])

        if box:
            conditions.append("box_container LIKE ?")
            params.append(f"%{box}%")

        if zone:
            conditions.append("location_zone LIKE ?")
            params.append(f"%{zone}%")

        if conditions:
            query = f"SELECT * FROM inventory WHERE {' AND '.join(conditions)}"
            filtered = conn.execute(query, params).fetchall()
        else:
            filtered = conn.execute("SELECT * FROM inventory").fetchall()

        # If filters were applied but nothing matched, return everything
        # so Claude can apply fuzzy reasoning across all items
        if has_filters and not filtered:
            all_items = conn.execute("SELECT * FROM inventory").fetchall()
            conn.close()
            formatted = [format_item(row) for row in all_items]
            return (
                f"No exact matches found. "
                f"Here are all {len(all_items)} items — check for related matches:\n\n"
                + "\n---\n".join(formatted)
            )

        conn.close()

        if not filtered:
            return "No items found in inventory."

        formatted = [format_item(row) for row in filtered]
        return f"Found {len(filtered)} item(s):\n\n" + "\n---\n".join(formatted)

    except Exception as e:
        logger.error(f"Error searching items: {e}")
        return f"Error searching items: {str(e)}"


@mcp.tool()
async def add_item(
    item_name: str,
    box_container: str = "Unknown",
    location_zone: str = "Unknown",
    location_description: str = "Unknown",
    access_difficulty: str = "Unknown",
    quantity: int = 1,
    notes: str = "None",
) -> str:
    """Add a new item to the storage locker inventory.

    Args:
        item_name: Name of the item (required)
        box_container: Box label (e.g. "Box 7"), "None" if not in a box, or "Unknown"
        location_zone: One of: Back, Middle-Left, Middle-Right, Front-Left, Front-Right, Front-Center
        location_description: Detailed position description (e.g. "On top of bathroom trolley")
        access_difficulty: Easy, Medium, or Hard with explanation (e.g. "Easy - immediately accessible")
        quantity: Number of items (default 1)
        notes: Additional details about the item, or "None"
    """
    try:
        conn = get_connection()
        row_key = f"INV-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
        now = datetime.now(timezone.utc).isoformat()

        conn.execute(
            """INSERT INTO inventory
            (row_key, item_name, box_container, location_zone,
             location_description, access_difficulty, quantity,
             notes, source, last_modified)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                row_key, item_name, box_container, location_zone,
                location_description, access_difficulty, quantity,
                notes, "Added via MCP", now,
            ),
        )
        conn.commit()
        conn.close()

        return (
            f"Successfully added '{item_name}' to inventory.\n"
            f"RowKey: {row_key}\n"
            f"Box: {box_container}\n"
            f"Zone: {location_zone}\n"
            f"Access: {access_difficulty}"
        )

    except Exception as e:
        logger.error(f"Error adding item: {e}")
        return f"Error adding item: {str(e)}"


@mcp.tool()
async def update_item(
    item_id: str,
    box_container: str = "",
    location_zone: str = "",
    location_description: str = "",
    access_difficulty: str = "",
    quantity: str = "",
    notes: str = "",
) -> str:
    """Update an existing item's details in the storage locker inventory.

    Always call search_items first to get the item's RowKey before updating.

    Args:
        item_id: The RowKey from search_items results (required, e.g. "INV-0042")
        box_container: New box value (leave empty to keep current)
        location_zone: New zone value (leave empty to keep current)
        location_description: New location description (leave empty to keep current)
        access_difficulty: New access difficulty (leave empty to keep current)
        quantity: New quantity (leave empty to keep current)
        notes: New notes (leave empty to keep current)

    Example workflow:
        1. search_items(search_term="scuba") -> find RowKey "INV-0015"
        2. update_item(item_id="INV-0015", box_container="Box 2")
    """
    try:
        conn = get_connection()

        # Check item exists and get current name for confirmation
        existing = conn.execute(
            "SELECT item_name FROM inventory WHERE row_key = ?",
            (item_id,),
        ).fetchone()

        if not existing:
            conn.close()
            return f"Item '{item_id}' not found. Use search_items to find the correct RowKey."

        # Build update dynamically — only set fields that were provided
        updates = []
        params = []

        if box_container:
            updates.append("box_container = ?")
            params.append(box_container)
        if location_zone:
            updates.append("location_zone = ?")
            params.append(location_zone)
        if location_description:
            updates.append("location_description = ?")
            params.append(location_description)
        if access_difficulty:
            updates.append("access_difficulty = ?")
            params.append(access_difficulty)
        if quantity:
            updates.append("quantity = ?")
            params.append(int(quantity))
        if notes:
            updates.append("notes = ?")
            params.append(notes)

        if not updates:
            conn.close()
            return "No fields to update. Provide at least one field to change."

        updates.append("last_modified = ?")
        params.append(datetime.now(timezone.utc).isoformat())
        params.append(item_id)

        conn.execute(
            f"UPDATE inventory SET {', '.join(updates)} WHERE row_key = ?",
            params,
        )
        conn.commit()
        conn.close()

        updated_fields = [u.split(" = ")[0] for u in updates if u != "last_modified = ?"]
        return (
            f"Successfully updated '{existing['item_name']}' ({item_id}).\n"
            f"Updated fields: {', '.join(updated_fields)}"
        )

    except Exception as e:
        logger.error(f"Error updating item: {e}")
        return f"Error updating item: {str(e)}"


@mcp.tool()
async def remove_item(item_id: str) -> str:
    """Remove an item from the storage locker inventory.

    Always call search_items first to find the item and get its RowKey before removing.

    Args:
        item_id: The RowKey from search_items results (required, e.g. "INV-0042")

    Example workflow:
        1. search_items(search_term="floor lamp") -> find RowKey "INV-0023"
        2. remove_item(item_id="INV-0023")
    """
    try:
        conn = get_connection()

        # Fetch item name before deleting for the confirmation message
        existing = conn.execute(
            "SELECT item_name FROM inventory WHERE row_key = ?",
            (item_id,),
        ).fetchone()

        if not existing:
            conn.close()
            return f"Item '{item_id}' not found. Use search_items to find the correct RowKey."

        conn.execute(
            "DELETE FROM inventory WHERE row_key = ?",
            (item_id,),
        )
        conn.commit()
        conn.close()

        return f"Successfully removed '{existing['item_name']}' ({item_id}) from inventory."

    except Exception as e:
        logger.error(f"Error removing item: {e}")
        return f"Error removing item: {str(e)}"


# Initialize the database on import
init_db()


def main():
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
