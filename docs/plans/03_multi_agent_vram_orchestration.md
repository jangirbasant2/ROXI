# Skill Guide 03: Multi-Agent Orchestration on Constrained 4 GB VRAM

**Hardware Target:** NVIDIA GeForce RTX 3050 Laptop GPU (`4,096 MiB` total VRAM), 16 GB System RAM  
**Available Local Models (Verified in `~/.ollama/models`):** `qwen2.5:1.5b`, `qwen3:4b`, `qwen2.5-coder:7b`, `nomic-embed-text:latest`

---

## 1. The Constrained-VRAM Multi-Agent Principle

Six independent AI agents **cannot** each run their own persistent LLM in 4 GB VRAM:
- `qwen2.5:1.5b` (Q4) uses ~1.1–1.4 GB VRAM
- `qwen3:4b` (Q4) uses ~2.7–3.1 GB VRAM
- `qwen2.5-coder:7b` (Q4) uses ~4.5+ GB (exceeds 4 GB alone, relies on hybrid CPU/GPU layers)

Trying to load multiple models concurrently forces Ollama thrashing, extreme latency spikes, or CUDA OOM failures.

### Solution: Logical Agent Isolation + Shared Physical Model Pool
Every specialist agent is **logically independent**:
1. Unique **Identity & Color Signature**
2. Isolated **System Prompt** tailored to domain & Basant's profile
3. Isolated **Conversation Transcript History** (`data/sessions/agents/<agent_id>.json`)
4. Isolated **Private SQLite Memory Namespace** (`namespace = agent_id`) + access to **Shared Global Memory** (`namespace = "shared"`)
5. Strict **Tool Whitelist** (`allowed_tools: frozenset[str]`) so ATLAS cannot run `process_kill` or `file_delete`, and JARVIS-DEV cannot trigger phone calls.

Physically, all agents share a single [`ModelRouter`](file:///c:/Users/jangi/OneDrive/Desktop/roxy/app/models/router.py) mediated by [`GPUResourceManager`](file:///c:/Users/jangi/OneDrive/Desktop/roxy/app/models/gpu_manager.py):
- **Fast / Conversational Tier (`qwen2.5:1.5b`):** Intent triage, quick replies from ROXI, ATLAS nudges, simple FRIDAY status responses (~1.2 GB VRAM).
- **Reasoning / Teacher / Creator Tier (`qwen3:4b`):** Multi-step planning, ATHENA deep explanations, NOVA video storyboarding (~2.9 GB VRAM).
- **On-Demand Heavy Coding Tier (`qwen2.5-coder:7b`):** Only leased by JARVIS-DEV for heavy code synthesis/debugging after `GPUResourceManager.unload_idle_models(keep_models=["qwen2.5-coder:7b"])` clears the 1.5B/4B weights cleanly.

---

## 2. Central Jarvis Orchestrator & 5 Specialist Ecosystem

```text
User Input (Voice / Quick Bubble / Hotkey / Telegram)
       │
       ▼
┌─────────────────────────────────────────────┐
│ ROXI — Jarvis Head Orchestrator (#00D4FF)   │
│ - Direct fast routing + compound planning   │
│ - Dispatches sub-tasks to specialists       │
│ - Synthesizes unified response & animations │
└──────┬──────┬──────┬──────┬─────────┬───────┘
       │      │      │      │         │
       ▼      ▼      ▼      ▼         ▼
    ATLAS  JARVIS-  ATHENA  NOVA    FRIDAY
   Career    DEV    Teacher Creator System
  #10B981  #6366F1 #A855F7 #EC4899 #F97316
```

### Routing & Delegation Modes
1. **Direct Handling:** Simple greetings, casual questions, status queries → ROXI responds immediately in Jarvis persona (`qwen2.5:1.5b`).
2. **Single-Agent Delegation:** Clear specialist query (e.g., *"write a Python script to..."* → **JARVIS-DEV**, *"teach me Carnot cycle"* → **ATHENA**, *"create an explainer video on..."* → **NOVA**, *"open Chrome and check..."* → **FRIDAY**, *"plan my GATE prep this week"* → **ATLAS**).
3. **Multi-Agent Delegation:** Compound request (e.g., *"explain Rankine cycle and make an explainer video for it"* → **ATHENA** generates structured technical notes + **NOVA** builds the narrated `.mp4` explainer video; ROXI synthesizes the final reply).
4. **Manual Pinning:** Right-click menu lets user lock a specific agent until switched back to Auto (`roxi`).

---

## 3. SQLite Per-Agent + Shared Vector/Hybrid Memory

Using standard library `sqlite3` (WAL mode, zero VRAM required) stored at `data/memory/jarvis_memory.db`:
- **Schema (`memories` table):** `id`, `namespace` (`shared`, `roxi`, `atlas`, `jarvis_dev`, `athena`, `nova`, `friday`), `kind`, `content`, `embedding_json`, `tags`, `importance`, `created_at`.
- **Embedding Engine:** Uses local `nomic-embed-text:latest` via Ollama `/api/embeddings` when Ollama is reachable; falls back deterministically to normalized n-gram TF-IDF / token-overlap scoring when offline so memory search **always** succeeds with zero crash risk.
- **Query Merge:** When agent $A$ queries memory for query $Q$, retrieve top-$K_1$ from `namespace = A` + top-$K_2$ from `namespace = 'shared'`, de-duplicate, and enforce secret redaction (`_SECRET_RE`) on every write.

---

## 4. Proactive Career Coach (ATLAS) Startup Trigger Design

- Persisted state in `data/atlas_checkin_state.json`: tracks `last_checkin_ts`, `last_prompt_index`, `daily_count`, `enabled`.
- **Anti-Spam Guardrails:**
  - Startup check-in schedules with a **randomized delay window** (e.g., `15–75` seconds after launch; unit tests can pass custom bounds/seed).
  - Enforces minimum cooldown (e.g., max 2 proactive nudges per 12h or >= 4 hours apart) so restarting the app during coding doesn't spam Basant.
  - Selects from varied, practical themes grounded in `master_context.md` (GATE Mechanical consistency, RTU semester revision, coding/AI shipping progress, avoiding overengineering) + avoids repeating the previous prompt index.
