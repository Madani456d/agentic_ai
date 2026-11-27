"""Manual end-to-end smoke test for the lead-gen agent (spends real API budget).

Run from the backend/ folder:
    python scripts/smoke_agent.py "Find B2B SaaS developer tools startups with 10-200 employees"
"""
import asyncio
import sys
import uuid
from pathlib import Path

# Make `app.*` importable when run as a plain script.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# psycopg async requires the selector loop on Windows.
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from app.agent.graph import build_graph  # noqa: E402
from app.db.cache import init_cache_table  # noqa: E402
from app.db.memory import init_memory_table, log_agent_run  # noqa: E402
from app.db.supabase_client import close_db_pool, get_checkpointer  # noqa: E402

DEFAULT_QUERY = "Find B2B SaaS developer tools startups with 10-200 employees"


async def main(query: str) -> None:
    try:
        await init_cache_table()
        await init_memory_table()

        graph = build_graph(checkpointer=await get_checkpointer())
        run_id = str(uuid.uuid4())

        result = await graph.ainvoke(
            {
                "run_id": run_id,
                "user_query": query,
                "budget_spent_usd": 0.0,
                "hitl_approved": True,  # skips the human approval step for this test
                "errors": [],
            },
            config={"configurable": {"thread_id": run_id}},
        )

        scored = result.get("scored_leads", [])
        spent = result.get("budget_spent_usd", 0.0)
        print(f"\nRun ID: {run_id}\nBudget spent: ${spent:.4f}\nScored leads ({len(scored)}):")
        for lead in scored:
            print(f"  - [{lead.fit_score}/100] {lead.company_name} ({lead.email})")
            print(f"    Angle: {lead.outreach_angle}")
        if result.get("errors"):
            print("\nErrors reported by the agent:")
            for err in result["errors"]:
                print(f"  - {err}")

        await log_agent_run(run_id, query, {"lead_count": len(scored), "budget_spent_usd": spent})
    finally:
        await close_db_pool()  # always release the pool, even on failure


if __name__ == "__main__":
    asyncio.run(main(" ".join(sys.argv[1:]) or DEFAULT_QUERY))
