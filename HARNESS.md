# Claude Code Harness Concepts

This document explains the key concepts of the Claude Code harness that tools and skills interact with.

---

## Agent Loop

The **agent loop** is the core execution cycle of Claude Code. It works as follows:

1. **Receive prompt** — The harness captures user input (text, files, or tool results).
2. **Plan** — Claude analyzes the request, decides which tools or skills to invoke, and formulates a plan.
3. **Act** — The harness executes tool calls (Bash, Read, Edit, etc.) on behalf of the agent.
4. **Observe** — Tool results are fed back into the context.
5. **Iterate** — Steps 2-4 repeat until the task is complete or the user intervenes.

The loop is driven by the model's reasoning and constrained by the harness's permission system. Long-running loops can be managed with `/loop` commands or scheduled wakeups.

### Loop Control Commands

- `/loop <interval> <prompt>` — Run a prompt on a recurring interval (e.g., `/loop 5m check status`).
- `/loop` without an interval enters dynamic mode where the agent self-paces iterations.
- `ScheduleWakeup` — Used programmatically to resume after a delay (60-3600 seconds).

---

## Memory

Claude Code provides a **persistent, file-based memory system** scoped to the working directory. It lives at `.claude/projects/<project-slug>/memory/`.

### Memory Types

| Type | Purpose | When to Save |
|------|---------|--------------|
| **user** | User's role, goals, knowledge | When you learn details about the user |
| **feedback** | Guidance on how to approach work | Corrections or confirmed approaches |
| **project** | Ongoing work, goals, deadlines | Context not derivable from code/git |
| **reference** | Pointers to external systems | Resources in external systems |

### Memory Format

Each memory is its own markdown file with YAML frontmatter:

```markdown
---
name: user_role
description: User is a senior backend engineer
type: user
---

User has deep Go expertise but is new to React.
```

An index file `MEMORY.md` (no frontmatter) points to all memory files:

```markdown
- [User Role](user_role.md) — Senior backend engineer, Go expert
```

### Rules

- `MEMORY.md` is always loaded into context (truncated after 200 lines).
- Verify memory against current code before acting on it — memories can go stale.
- Do not save code patterns, git history, or ephemeral task details.

---

## Skills

**Skills** are specialized capabilities that Claude Code can invoke via the `Skill` tool. They appear in the system prompt and are triggered by user prompts matching their descriptions.

### Skill Format

Skills are defined in markdown files with YAML frontmatter:

```yaml
---
name: my-skill
description: What this skill does and when to use it.
args:
  param1:
    type: string
    description: What this parameter does
    required: true
---

## When to use

Invoke when the user asks to ...

## How to use

1. Step one
2. Step two
```

### Skill Discovery

Skills are listed in system-reminder messages. Claude Code matches user prompts against skill `description` fields. When a match is found, Claude invokes the skill via the `Skill` tool.

### Built-in Skills

- `update-config` — Configure settings.json, hooks, permissions, env vars
- `keybindings-help` — Customize keyboard shortcuts
- `simplify` — Review changed code for reuse and quality
- `fewer-permission-prompts` — Add allowlists to reduce permission prompts
- `loop` — Recurring tasks and polling
- `claude-api` — Build/debug Claude API / Anthropic SDK apps
- `init` — Initialize CLAUDE.md files
- `review` — Review pull requests
- `security-review` — Security review of pending changes

### Custom Skills

Projects can define custom skills in `.claude/skills/*.md`. The framework can also install tool skills automatically via `python -m platform_core install-skills`.

---

## Hooks

**Hooks** are shell commands configured in `settings.json` that execute in response to events. They are executed by the harness, not Claude.

### Hook Types

- `user-prompt-submit-hook` — Runs when the user submits a prompt
- `pre-tool-use-hook` — Runs before a tool is invoked
- `post-tool-use-hook` — Runs after a tool completes
- `claude-stop-hook` — Runs when Claude stops responding

### Configuration

Hooks are defined in `.claude/settings.json` or `~/.claude/settings.json`:

```json
{
  "hooks": {
    "user-prompt-submit-hook": ["echo", "Prompt submitted"]
  }
}
```

### Rules

- Hooks run in the shell environment initialized from the user's profile.
- If a hook fails, the harness may block the associated action.
- Do not use hooks for logic that belongs in skills or tools.

---

## Context Management

The harness manages context windows automatically:

1. **Prior messages are compressed** as the conversation approaches context limits.
2. **Skill files** are loaded into context when relevant.
3. **Memory files** are loaded when the conversation starts.
4. **Tool results** may be summarized if they are very large.

### Context Window Tips

- Write concise tool results — the harness may truncate long outputs.
- Use `run_in_background` for long-running tasks to avoid blocking.
- Parallelize independent tool calls in a single message.

---

## Permission System

The harness operates in a user-selected permission mode:

- **Auto-allow** — Certain tools are allowed without prompting.
- **Prompt** — The user is asked before executing sensitive operations.
- **Denied** — Some actions are blocked by default.

Tools can request permissions in `settings.json`:

```json
{
  "permissions": {
    "allow": [
      {"command": "npm test", "when": "always"}
    ]
  }
}
```

### Permission Best Practices

- Do not bypass safety checks with `--no-verify` or similar flags.
- Respect hook failures — fix the underlying issue rather than skipping hooks.
- For risky actions (pushing code, destructive operations), ask the user first.
