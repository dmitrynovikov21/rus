
import asyncio
import os
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy import text

async def test_db():
    url = "postgresql+asyncpg://botuser:botpass@localhost:5432/tg_bots"
    print(f"Testing DB connection to: {url}")
    
    try:
        engine = create_async_engine(url, echo=True)
        async with engine.connect() as conn:
            print("✅ Connection Successful!")
            
            result = await conn.execute(text("SELECT 1"))
            print(f"Simple Query Result: {result.scalar()}")
            
            # Check if tables exist
            result = await conn.execute(text("SELECT table_name FROM information_schema.tables WHERE table_schema='public'"))
            tables = result.fetchall()
            print(f"Existing Tables: {tables}")
            
    except Exception as e:
        print(f"❌ DB Connection Failed: {e}")
    finally:
        await engine.dispose()

if __name__ == "__main__":
    asyncio.run(test_db())
