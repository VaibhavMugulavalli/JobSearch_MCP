# Demo Prompt

Use the Bengaluru AI Job Radar MCP server to complete this full workflow.

First, use the MCP internet search tool `search_ai_jobs` to find companies currently hiring AI Interns, ML Interns, GenAI Interns, LLM Engineer Interns, AI Implementation Engineer Interns, or Junior AI Engineers in Bengaluru.

Prioritize roles involving Python, LLMs, RAG, AI agents, embeddings, prompt engineering, fine-tuning, model training, NLP, or AI backend development.

Save at least 5 relevant job leads to the local SQLite job tracker using the MCP CRUD tool `job_tracker_db`.

Then read the saved records back using `job_tracker_db` with the `list_jobs` operation.

Finally, render the saved results using the FastMCP Prefab UI tool `render_job_dashboard`.

Do not answer from memory. Do not skip any step. You must call all 3 tools:

1. `search_ai_jobs`
2. `job_tracker_db`
3. `render_job_dashboard`
