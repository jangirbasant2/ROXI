# ROXI Autonomous Personal AI Operating System — Implementation Roadmap

**Date:** 2026-11-14  
**Project:** ROXI — Autonomous Personal AI Operating System  
**Author:** Principal AI Systems Architect  
**Status:** ACTIVE EXECUTION ROADMAP

---

## 1. Roadmap Overview & Phased Milestones

To ensure high reliability, zero regressions, and continuous verified progress, the implementation is structured into 10 sequential phases following the **Continuous Engineering Loop** (Inspect $\rightarrow$ Plan $\rightarrow$ Implement $\rightarrow$ Test $\rightarrow$ Analyze $\rightarrow$ Fix $\rightarrow$ Retest $\rightarrow$ Verify $\rightarrow$ Document).

```
Phase 0: Technology Research & Architecture Baseline [DONE]
   │
   ▼
Phase 1: Autonomous Computer Control Engine
   │  ├─ 1.1 Screen Perception (mss, DPI awareness, coordinate mapping)
   │  ├─ 1.2 Windows & Process Management (win32gui, psutil, app launcher)
   │  ├─ 1.3 Mouse & Keyboard Synthesis (pyautogui fail-safe, shortcuts)
   │  └─ 1.4 Automated Tests (tests/test_computer.py)
   │
   ▼
Phase 2: Autonomous Web & Browser Agent
   │  ├─ 2.1 Async Playwright Engine & Context Pool
   │  ├─ 2.2 Navigation, Content Extraction & File Handling
   │  ├─ 2.3 Form Automation & Permission Guardrails
   │  └─ 2.4 Automated Tests (tests/test_browser.py)
   │
   ▼
Phase 3: Complete Google Ecosystem Integration
   │  ├─ 3.1 OAuth 2.0 Loopback & Windows DPAPI Encrypted Storage
   │  ├─ 3.2 Modular Services (Gmail, Drive, Docs, Sheets, Slides)
   │  ├─ 3.3 Productivity Services (Calendar, Tasks, Contacts, Meet, Maps, Search)
   │  └─ 3.4 Automated Tests (tests/test_google.py)
   │
   ▼
Phase 4: Autonomous Coding Engine & Multi-Agent Collaboration
   │  ├─ 4.1 Project Inspector & Dependency Analyzer
   │  ├─ 4.2 Git Checkpointing & Rollback Guard
   │  ├─ 4.3 Subprocess Test Harness & Self-Healing Bug Fixer
   │  ├─ 4.4 Multi-Agent Roles (Planner, Frontend, Backend, QA, Reviewer)
   │  └─ 4.5 Automated Tests (tests/test_coding_agent.py)
   │
   ▼
Phase 5: Universal Tool Registry & Schema Expansion
   │  ├─ 5.1 Tool Definition Expansion (Schemas, Timeouts, Verification)
   │  └─ 5.2 Tool Registration & Permission Mapping
   │
   ▼
Phase 6: Autonomous Task Execution Engine & Persistent State Machine
   │  ├─ 6.1 Task State Machine (PLANNING to COMPLETED)
   │  ├─ 6.2 Persistent Queue & Recovery across Restarts
   │  └─ 6.3 Automated Tests (tests/test_autonomous_tasks.py)
   │
   ▼
Phase 7: Security & Permission Gateway Enforcement
   │  ├─ 7.1 Strict L0-L3 Enforcement & Auto-Approval Block for High-Risk
   │  ├─ 7.2 Emergency Stop Kill-Switch
   │  └─ 7.3 Automated Tests (tests/test_security_gate.py)
   │
   ▼
Phase 8: Memory & Personal Context Synthesis
   │  ├─ 8.1 Long-term User Profile & Episodic Task Memory
   │  └─ 8.2 Working Context Window Management
   │
   ▼
Phase 9: Workstation Frontend Integration
   │  ├─ 9.1 Dedicated Subsystem Panes (Computer, Browser, Google, Coding, Tasks)
   │  ├─ 9.2 Real-time WebSocket Telemetry & Approval Modals
   │  └─ 9.3 Zero-Scroll & Minimalist Ergonomics Preservation
   │
   ▼
Phase 10: Complete System Integration & Final Acceptance Verification
      └─ All 115+ tests green, multi-step autonomous workflows verified
```

---

## 2. Phase-by-Phase Acceptance Criteria

### Phase 1: Computer Control Engine
- [ ] Screen perception captures multi-monitor displays in $<20\text{ms}$ with correct DPI scaling.
- [ ] Windows management enumerates open windows, locates target apps, brings them to focus, and launches applications via Windows Registry paths.
- [ ] Mouse and keyboard actions execute safely with active fail-safe corner protection.
- [ ] System telemetry monitors CPU, GPU, RAM, VRAM, and process lists reliably.
- [ ] `tests/test_computer.py` passes 100%.

### Phase 2: Web & Browser Agent
- [ ] Async Playwright launches headless and headful Chromium instances without blocking ROXI's event loop.
- [ ] Navigates to arbitrary URLs, waits for network stabilization, and extracts clean markdown/text content.
- [ ] Interacts with buttons, inputs, dropdowns, and file upload/download dialogues.
- [ ] Correctly distinguishes L0 read actions from L2/L3 consequential submissions.
- [ ] `tests/test_browser.py` passes 100%.

### Phase 3: Google Ecosystem Integration
- [ ] Local loopback OAuth 2.0 flow works cleanly on `127.0.0.1:8085`.
- [ ] Credentials encrypted via Windows DPAPI (`win32crypt`) with zero plaintext tokens on disk.
- [ ] Gmail module supports search, thread reading, draft creation, attachment handling, and verified sending.
- [ ] Google Drive module supports search, metadata listing, file upload, file download, and folder creation.
- [ ] Docs, Sheets, Slides, Calendar, Tasks, Contacts, Meet, Maps, Search modules provide verified operations with appropriate permission checks.
- [ ] `tests/test_google.py` passes 100%.

### Phase 4: Autonomous Coding Engine
- [ ] Project scanner detects language, architecture, and dependencies.
- [ ] Git checkpoints are created automatically before substantial code changes and can rollback cleanly.
- [ ] Executes test suites in subprocesses with timeout protection.
- [ ] Self-healing loop parses error logs, identifies root causes, applies edits, and retests automatically.
- [ ] Multi-agent collaboration coordinates Planner, Frontend, Backend, QA, and Reviewer.
- [ ] `tests/test_coding_agent.py` passes 100%.

### Phase 5 & 6: Tool Registry & Task State Machine
- [ ] All tools expose standard input/output schemas, permission levels, and verification methods.
- [ ] Task execution state machine tracks multi-step tasks across all 8 states (`PLANNING` to `COMPLETED`).
- [ ] Tasks persist in `data/tasks/task_queue.json` across process restarts.
- [ ] `tests/test_autonomous_tasks.py` passes 100%.

### Phase 7: Security Gateway
- [ ] L0-L3 permissions enforced universally on tools.
- [ ] AI system is strictly blocked from auto-approving L2/L3 actions.
- [ ] Emergency stop terminates active subprocesses, browser pages, and task loops within $500\text{ms}$.
- [ ] `tests/test_security_gate.py` passes 100%.

### Phase 8 & 9: Memory & Frontend Integration
- [ ] Long-term memory stores facts, preferences, and project context without unbounded growth.
- [ ] Web workstation includes clean dedicated screens for Computer Control, Browser Control, Google Services, Coding Workspace, Task History, and Security.
- [ ] Zero page-level scrolling preserved.

### Phase 10: Final Acceptance
- [ ] Complete test suite passes with zero regressions.
- [ ] End-to-end multi-step user requests executed reliably.

---

## 3. Execution Schedule & Next Steps

1. Commit architecture and roadmap documentation.
2. Initialize `docs/ROXI_IMPLEMENTATION_STATUS.md`.
3. Begin Phase 1: Implement `app/computer/` and author `tests/test_computer.py`.
