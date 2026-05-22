# Local Workspace Context Optimizer

An advanced, privacy-first context lifecycle manager designed specifically to optimize developer workflows when building with the **Anthropic Claude 3.5 Sonnet API**. By combining a local background filesystem watcher with **Anthropic's Prompt Caching** and **Strict Tool Use (Structured Output)**, this engine eliminates redundant token consumption, dramatically lowers API costs, stabilizes rate limits (TPM/RPM), and maintains a highly accurate, dynamic contextual state of your local project environment.

---

## The Hook

> **"We all go through rate limits, right? We’ve all watched our token budgets vanish into thin air while repeatedly passing huge context blocks or entire codebases. Well, after today, we’re about to worry about that a whole lot less."**

---

## Project Overview

When building complex agentic workflows, we frequently hit a wall: **Context Inflation vs. API Constraints**.
To make Claude truly effective at assisting with local development, it needs to see your file schemas, codebase architecture, recent git logs, and terminal states. However, sending hundreds of thousands of tokens over and over with every minor query triggers `429 Too Many Requests` (Rate Limits), maximizes latency, and burns through your wallet.

**Local Persona Sync** solves this by converting context from a static, throwaway payload into a dynamic, locally synced server-cached memory loop.

### Core Value Pillars
1. **Prompt Caching Mastery:** Leverages Anthropic's ephemeral prompt caching (`"type": "ephemeral"`) to checkpoint massive files and repository architectures directly on Anthropic's edge servers. This drops subsequent request latencies by up to **80-90%** and slashes token costs.
2. **Context Compression:** Continuously distills raw, messy local logs and file mutations into clean, highly structured JSON "Context Capsules" via Claude's strict tool calling mechanisms.
3. **Agentic Execution:** Provides a zero-overhead CLI tool to immediately dispatch commands to an agent equipped with your precise, pre-cached project state.

---

## 🛠️ Architecture & Workflow

```text
       +---------------------------------------------+
       |             LOCAL ENVIRONMENT               |
       |  [Obsidian Notes] [Git Repo] [Logs/State]   |
       +---------------------------------------------+
                              │
                              ▼  (Watchdog / Mutation Triggers)
       +---------------------------------------------+
       |           LOCAL PYTHON CORE                 |
       |  - Compiles raw diffs / context strings     |
       |  - Manages checkpoint markers               |
       +---------------------------------------------+
                              │
                              ▼  (First Call: Full Context + Cache Control)
       +---------------------------------------------+
       |          ANTHROPIC CLAUDE API               |
       |  - Matches / Warms Ephemeral Cache          |
       |  - Parses chaos using Strict Tool Output    |
       +---------------------------------------------+
                              │
                              ▼  (Returns Structured State)
       +---------------------------------------------+
       |        [ .sync/context_capsule.json ]       |
       |   Ready for lightning-fast Agent Dispatch   |
       +---------------------------------------------+
```

---

## Current Build Slice

This repository now has a working Python scaffold:

- Local scanner that walks a workspace and writes `.sync/context_snapshot.json`
- Privacy guardrails that exclude `.sync`, dependency folders, caches, and secret-like files
- Deterministic local capsule generation for offline use
- Anthropic integration layer for prompt caching plus strict tool output
- Usage ledger and savings report for provable cache-hit results
- Extra context sources for adding external repos, directories, Markdown files, or single files
- Local web UI for Markdown uploads, source management, scan/capsule actions, and results
- Polling watcher that refreshes the snapshot and capsule when files change
- CLI entrypoint with `init`, `scan`, `capsule`, `warm`, `ask`, `watch`, `metrics`, `sources`, `ui`, and `doctor`

The Anthropic path is intentionally import-lazy, so local scanning and capsule creation work before the Anthropic SDK is installed.

## Quickstart

Run without installing the package:

```bash
PYTHONPATH=src python3 -m lwco init
PYTHONPATH=src python3 -m lwco scan
PYTHONPATH=src python3 -m lwco capsule
PYTHONPATH=src python3 -m lwco watch --once
```

Or install it as an editable CLI:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[anthropic]'
lwco doctor
```

Set API credentials before calling Claude:

```bash
export ANTHROPIC_API_KEY="your-key"
export ANTHROPIC_MODEL="claude-sonnet-4-6"
lwco warm
lwco ask "What changed in this project and what should I build next?"
lwco metrics
```

`ANTHROPIC_MODEL` is configurable. The project idea works with Claude 3.5 Sonnet-era APIs, while the default in `.env.example` follows the current Claude docs model naming as of May 22, 2026.

## CLI Commands

```bash
lwco init              # Create .lwco.json and .sync/.gitignore
lwco scan              # Write .sync/context_snapshot.json
lwco capsule           # Build .sync/context_capsule.json locally
lwco warm              # Build capsule through Claude and warm prompt cache
lwco ask "..."         # Ask Claude using the cached capsule
lwco watch             # Poll for file changes and refresh local context
lwco metrics           # Show cache-hit tokens, baseline cost, and savings
lwco sources add PATH  # Add an external repo, directory, Markdown file, or file
lwco sources list      # Show configured extra context sources
lwco sources remove ID # Remove an extra context source
lwco ui                # Run the local web UI
lwco doctor            # Check Python, API key, SDK, model, and paths
```

## Local Web UI

Run:

```bash
lwco ui
```

Then open:

```text
http://127.0.0.1:8765
```

The UI supports:

- uploading Markdown files into LWCO-managed local storage
- adding an existing local repo, directory, Markdown file, or single file by path
- listing and removing extra context sources
- running local scan and local capsule actions
- warming Claude prompt cache when `ANTHROPIC_API_KEY` is configured
- viewing capsule, source, and token-savings results

Markdown uploads are stored under `.sync/uploads/`, which stays local and ignored by source control.

## Adding Extra Context Sources

Use sources when you want Claude to retain reusable context from another local repo, a design/spec Markdown file, an Obsidian note, or a shared library.

```bash
lwco sources add ../some-other-repo --name backend
lwco sources add ~/notes/product-spec.md --name product-spec
lwco sources list
lwco warm
```

After `lwco warm`, those sources are included in the cacheable workspace snapshot. Future `lwco ask ...` calls can reuse that cached source context instead of resending the same repo or Markdown file as fresh input every time.

To remove a source:

```bash
lwco sources remove backend
lwco warm
```

Secret-like files are still filtered from added sources using the same privacy rules as the primary workspace.

## Generated Files

- `.lwco.json`: local optimizer config, including ignore lists and default model
- `.sync/context_snapshot.json`: raw local scan with file hashes, excerpts, and metadata
- `.sync/context_capsule.json`: compressed state ready for agent dispatch
- `.sync/last_anthropic_usage.json`: usage metadata from the last Claude call
- `.sync/usage_ledger.jsonl`: append-only usage records for savings reports

`.sync/` is ignored by default so generated local state does not accidentally enter source control.

## Proving Token Savings

Every Claude response includes real Anthropic usage counters. LWCO records those counters after each API call and compares actual cached usage against a no-cache baseline for the same request sequence.

Run:

```bash
lwco warm
lwco ask "Summarize the workspace."
lwco ask "What files changed most recently?"
lwco metrics
```

The report includes:

- `cache_creation_input_tokens`: tokens written into Anthropic's prompt cache
- `cache_read_input_tokens`: tokens Anthropic says were read from cache on later calls
- equivalent uncached input tokens
- cache hit ratio
- estimated cached cost vs. no-cache baseline

The dollar estimate uses built-in Claude family pricing from Anthropic's public docs. The token counters themselves come directly from the API response and are the important proof.

## Anthropic Integration Notes

The Claude integration lives in `src/lwco/anthropic_api.py`.

- `cache_control: {"type": "ephemeral"}` is placed on the strict capsule tool definition.
- The stable workspace snapshot/capsule is placed in a system content block with its own explicit cache breakpoint.
- `tool_choice={"type": "tool", "name": "write_context_capsule"}` forces Claude to return a structured capsule through the strict tool.
- The strict tool schema is defined in `src/lwco/capsule.py` as `CAPSULE_SCHEMA`.

This matches Anthropic's current guidance that cacheable prefixes are ordered as `tools -> system -> messages`, and that changing tool definitions invalidates the full downstream cache. Keep the tool schema stable whenever possible.

Useful docs:

- [Anthropic prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)
- [Anthropic strict tool use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/strict-tool-use)
- [Tool use with prompt caching](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-use-with-prompt-caching)
