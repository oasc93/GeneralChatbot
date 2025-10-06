#!/usr/bin/env python3
"""
Add performance indexes to the database for common queries

Usage:
    python scripts/add_indexes.py
"""

import asyncio
import sys
from pathlib import Path

# Add src to path so we can import our modules
sys.path.append(str(Path(__file__).parent.parent / "src"))

from dotenv import load_dotenv
from database.connection import engine
from sqlalchemy import text

load_dotenv()


async def add_performance_indexes():
    """Add performance indexes for common query patterns"""

    indexes = [
        # Index for listing conversations by user and update time
        """
        CREATE INDEX IF NOT EXISTS idx_conversations_user_updated
        ON general_conversations(user_id, updated_at DESC)
        """,

        # Index for messages by conversation and sequence number
        """
        CREATE INDEX IF NOT EXISTS idx_messages_conversation_seq
        ON general_messages(conversation_id, sequence_number)
        """,

        # Index for token usage by user and creation time
        """
        CREATE INDEX IF NOT EXISTS idx_token_usage_user_created
        ON token_usage(user_id, created_at DESC)
        """,

        # Index for token usage by conversation and creation time
        """
        CREATE INDEX IF NOT EXISTS idx_token_usage_conversation
        ON token_usage(conversation_id, created_at DESC)
        """,

        # Index for active conversations
        """
        CREATE INDEX IF NOT EXISTS idx_conversations_active
        ON general_conversations(is_active, updated_at DESC)
        """,

        # Index for message content length (for optimization)
        """
        CREATE INDEX IF NOT EXISTS idx_messages_content_length
        ON general_messages(content_length)
        """,
    ]

    print("Adding performance indexes...")

    try:
        async with engine.begin() as conn:
            for i, index_sql in enumerate(indexes, 1):
                try:
                    print(f"  [{i}/{len(indexes)}] Adding index...")
                    await conn.execute(text(index_sql))
                    print(f"    ✅ Index {i} added successfully")
                except Exception as e:
                    print(f"    ⚠️  Index {i} already exists or failed: {e}")

        print("✅ Database optimization completed!")
        print("\nIndexes added for:")
        print("  - User conversation listings")
        print("  - Message retrieval by conversation")
        print("  - Token usage analytics")
        print("  - Active conversation filtering")
        print("  - Message content optimization")

    except Exception as e:
        print(f"❌ Error adding indexes: {e}")
        return False

    return True


async def analyze_table_stats():
    """Analyze table statistics after adding indexes"""

    stats_queries = [
        ("Conversations", "SELECT COUNT(*) as total, COUNT(*) FILTER (WHERE is_active = true) as active FROM general_conversations"),
        ("Messages", "SELECT COUNT(*) as total, AVG(content_length) as avg_length FROM general_messages"),
        ("Token Usage", "SELECT COUNT(*) as total, SUM(total_tokens) as total_tokens, SUM(total_cost) as total_cost FROM token_usage"),
    ]

    print("\n📊 Database Statistics:")

    try:
        async with engine.begin() as conn:
            for table_name, query in stats_queries:
                try:
                    result = await conn.execute(text(query))
                    row = result.fetchone()
                    print(f"  {table_name}: {dict(row._mapping)}")
                except Exception as e:
                    print(f"  {table_name}: Error - {e}")

    except Exception as e:
        print(f"❌ Error getting statistics: {e}")


async def main():
    """Main script execution"""
    try:
        success = await add_performance_indexes()
        if success:
            await analyze_table_stats()

        print(f"\n🎯 Database optimization {'completed' if success else 'failed'}")

    except KeyboardInterrupt:
        print("\n⏹️ Operation cancelled by user")
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())