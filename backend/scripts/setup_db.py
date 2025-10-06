#!/usr/bin/env python3
"""
Database setup and management script for AI Platform Demo

Usage:
    python scripts/setup_db.py create    # Create all tables
    python scripts/setup_db.py drop      # Drop all tables (DANGER!)
    python scripts/setup_db.py reset     # Drop and recreate all tables
    python scripts/setup_db.py status    # Check database connection and tables
"""

import asyncio
import sys
from pathlib import Path

# Add src to path so we can import our modules
sys.path.append(str(Path(__file__).parent.parent / "src"))

from dotenv import load_dotenv
from database.connection import engine
from database.models import Base
from sqlalchemy import text

load_dotenv()

async def create_tables():
    """Create all database tables"""
    print("Creating database tables...")
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        print("✅ Database tables created successfully!")
        print("   - general_conversations (with memory optimization fields & unique constraint)")
        print("   - general_messages (with token tracking)")
        print("   - general_traces")
        print("   - token_usage (comprehensive cost tracking with message IDs)")
        print("")
        print("🧠 Memory features added:")
        print("   - Conversation message counts and previews")
        print("   - Token tracking for context management")
        print("   - Performance indexes for fast memory queries")
        print("")
        print("💰 Token tracking features:")
        print("   - Official Google API token counting")
        print("   - Per-message cost tracking")
        print("   - User usage analytics")
        print("   - Conversation-level cost summaries")
    except Exception as e:
        print(f"❌ Error creating tables: {e}")
        return False
    return True

async def drop_tables():
    """Drop all database tables"""
    print("⚠️  WARNING: This will delete ALL data!")
    confirm = input("Type 'yes' to confirm: ")
    if confirm.lower() != 'yes':
        print("Operation cancelled.")
        return False
    
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        print("✅ Database tables dropped successfully!")
    except Exception as e:
        print(f"❌ Error dropping tables: {e}")
        return False
    return True

async def reset_tables():
    """Drop and recreate all tables"""
    print("Resetting database (drop + create)...")
    if await drop_tables():
        return await create_tables()
    return False

async def check_status():
    """Check database connection and table status"""
    print("Checking database status...")
    
    try:
        async with engine.begin() as conn:
            # Check connection
            result = await conn.execute(text("SELECT version()"))
            version = result.scalar()
            print("✅ PostgreSQL connection successful")
            print(f"   Version: {version}")
            
            # Check if pgvector extension exists
            result = await conn.execute(text(
                "SELECT EXISTS(SELECT 1 FROM pg_extension WHERE extname = 'vector')"
            ))
            has_vector = result.scalar()
            if has_vector:
                print("✅ pgvector extension is installed")
            else:
                print("⚠️  pgvector extension not found")
                print("   To install: CREATE EXTENSION vector;")
            
            # Check tables
            result = await conn.execute(text("""
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public'
                AND table_name IN ('general_conversations', 'general_messages', 'general_traces', 'token_usage')
                ORDER BY table_name
            """))
            tables = [row[0] for row in result.fetchall()]

            expected_tables = ['general_conversations', 'general_messages', 'general_traces', 'token_usage']
            if set(tables) == set(expected_tables):
                print("✅ All required tables exist:")
                for table in tables:
                    print(f"   - {table}")

                # Check if memory optimization columns exist
                memory_check = await conn.execute(text("""
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_name = 'general_conversations'
                    AND column_name IN ('message_count', 'last_message_preview', 'token_count_estimate')
                """))
                memory_columns = [row[0] for row in memory_check.fetchall()]

                if len(memory_columns) == 3:
                    print("✅ Memory optimization columns present")
                else:
                    print("⚠️  Memory columns missing. Run: python scripts/setup_db.py reset")
                    print(f"   Found: {memory_columns}")
                    print("   Expected: ['message_count', 'last_message_preview', 'token_count_estimate']")

                # Check TokenUsage table message ID columns
                token_usage_check = await conn.execute(text("""
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_name = 'token_usage'
                    AND column_name IN ('user_message_id', 'assistant_message_id')
                """))
                token_usage_columns = [row[0] for row in token_usage_check.fetchall()]

                if len(token_usage_columns) == 2:
                    print("✅ Token usage message ID tracking columns present")
                else:
                    print("⚠️  Token usage message ID columns missing. Run: python scripts/setup_db.py reset")
                    print(f"   Found: {token_usage_columns}")
                    print("   Expected: ['user_message_id', 'assistant_message_id']")

                # Check conversation ID unique constraint
                unique_check = await conn.execute(text("""
                    SELECT COUNT(*)
                    FROM information_schema.table_constraints tc
                    JOIN information_schema.constraint_column_usage ccu ON tc.constraint_name = ccu.constraint_name
                    WHERE tc.table_name = 'general_conversations'
                    AND ccu.column_name = 'id'
                    AND tc.constraint_type = 'UNIQUE'
                """))
                unique_constraints = unique_check.scalar()

                if unique_constraints > 0:
                    print("✅ Conversation ID unique constraint present")
                else:
                    print("⚠️  Conversation ID unique constraint missing. Run: python scripts/setup_db.py reset")

            else:
                missing = set(expected_tables) - set(tables)
                if missing:
                    print(f"❌ Missing tables: {list(missing)}")
                    print("   Run: python scripts/setup_db.py create")
                if tables:
                    print(f"✅ Existing tables: {tables}")
                
    except Exception as e:
        print(f"❌ Database connection failed: {e}")
        print("Make sure your .env file has DATABASE_URL set correctly")
        print("Example: DATABASE_URL=postgresql+asyncpg://postgres:your_password@localhost:5432/vectordb")
        return False
    
    return True

async def main():
    """Main script execution"""
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)
    
    command = sys.argv[1].lower()
    
    try:
        if command == "create":
            success = await create_tables()
        elif command == "drop":
            success = await drop_tables()
        elif command == "reset":
            success = await reset_tables()
        elif command == "status":
            success = await check_status()
        else:
            print("Unknown command:", command)
            print(__doc__)
            sys.exit(1)
            
        sys.exit(0 if success else 1)
        
    except KeyboardInterrupt:
        print("\n⏹️ Operation cancelled by user")
        sys.exit(1)
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        sys.exit(1)
    finally:
        await engine.dispose()

if __name__ == "__main__":
    asyncio.run(main())