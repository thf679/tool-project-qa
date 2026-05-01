# Modular Tools Framework Architecture

## Overview

This document describes the architecture for a modular tools framework that enables individual tools to live in their own GitHub repositories and be composed into larger projects. The framework prioritizes loose coupling, explicit contracts, and reproducible builds.

---

## 1. Repo-Per-Tool Pattern and Conventions

### Philosophy
Each tool is an independent, versioned unit with its own lifecycle, issues, and release schedule. Treating tools as first-class packages prevents monolithic coupling and allows selective adoption.

### Repository Naming
- **Pattern**: `tool-{name}` or `{org}/tool-{name}`
- Examples: `acme/tool-linter`, `acme/tool-deployer`
- Names must be unique within a registry namespace.

### Directory Layout (Single Tool Repo)

```
tool-{name}/
├── README.md                  # Tool purpose, usage, and integration guide
├── CHANGELOG.md               # Version history following Keep a Changelog
├── LICENSE
├── tool.yaml                  # Tool manifest (see Section 3)
├── src/                       # Implementation source
│   ├── __init__.py            # Entry point exposing the Tool class/contract
│   └── ...
├── tests/                     # Tool-specific tests
│   └── ...
├── schemas/                   # Input/output JSON schemas (optional but recommended)
│   └── ...
└── examples/                  # Example configurations or invocations
    └── ...
```

### Versioning
- All tools follow [Semantic Versioning](https://semver.org/) (`MAJOR.MINOR.PATCH`).
- Tags must be prefixed with `v`, e.g., `v1.2.0`.
- Breaking changes to the tool contract require a major version bump.

### Ownership and Lifecycle
- Each repo has a single `OWNER` file containing the maintainers and support contact.
- CI/CD pipelines in each repo run the tool's own tests and validate the manifest.
- Releases are published as GitHub Releases with attached artifacts if needed.

---

## 2. Tool Discovery and Loading

The framework supports three complementary discovery mechanisms, listed in order of preference:

### 2.1 Registry File (Recommended)

A composite project declares its tools in a root-level `tools.lock` file (or `tools.yaml`). This is the preferred method for reproducible builds.

```yaml
# tools.lock
schema_version: 1
registry:
  - name: linter
    source: github.com/acme/tool-linter
    version: v2.1.0
    path: tools/linter
  - name: deployer
    source: github.com/acme/tool-deployer
    version: v1.5.3
    path: tools/deployer
```

A `tools.lock` file pins exact versions. During setup, the framework:
1. Reads the lock file.
2. Clones or fetches each tool repo at the specified version into the local `path`.
3. Validates each tool's manifest against the framework's supported schema version.
4. Loads the tool into the runtime.

### 2.2 Git Submodules

For projects that prefer native Git semantics, tools can be included as Git submodules.

```bash
git submodule add https://github.com/acme/tool-linter.git tools/linter
cd tools/linter && git checkout v2.1.0
cd ../.. && git add .gitmodules tools/linter && git commit -m "Add tool-linter v2.1.0"
```

The framework scans `.gitmodules` and treats any path matching `tools/*` as a tool submodule. It reads the checked-out commit, resolves it to a tag if possible, and loads the tool.

### 2.3 Local Overrides

Developers can override registry or submodule sources with local directories for rapid iteration. A `tools.local.yaml` file (gitignored) takes precedence:

```yaml
# tools.local.yaml
overrides:
  linter:
    path: /home/dev/acme/tool-linter
```

### Loading Sequence

At runtime, the framework executes the following loading sequence:

1. **Collect**: Gather all tool references from `tools.lock`, submodules, and local overrides.
2. **Resolve**: Build a dependency graph (see Section 4).
3. **Validate**: Ensure every tool's `tool.yaml` is present and schema-valid.
4. **Initialize**: Invoke each tool's registered entry point with a shared context object.
5. **Wire**: Connect tools based on declared dependency contracts.

---

## 3. Tool Interface and Contract

Every tool must expose a well-defined contract so the framework can integrate it without knowledge of its internal implementation.

### 3.1 Tool Manifest (`tool.yaml`)

Each tool repo contains a `tool.yaml` manifest at its root:

```yaml
# tool.yaml
schema_version: 1
name: linter
version: 1.2.0
description: Static analysis and linting for project source files.

entry:
  # The framework imports/calls this to instantiate the tool
  module: src
  class: LinterTool

# Contracts this tool implements and/or consumes
contracts:
  provides:
    - name: lint
      schema: schemas/lint-input.json
      description: Accepts source files and returns diagnostic reports.
  consumes:
    - name: logger
      required: false
      description: Optional structured logging from the framework.

# Runtime requirements
runtime:
  min_python: "3.10"
  dependencies:
    - name: logger
      version: ">=1.0.0"
    - name: git-hooks
      version: ">=0.5.0"
      required: false
```

### 3.2 Runtime Contract (Code Interface)

Regardless of language, each tool must expose an object matching the following interface:

```python
class BaseTool(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        """Unique tool name matching the manifest."""

    @property
    def version(self) -> str:
        """Tool version string."""
        return "0.0.0"

    @abstractmethod
    def configure(self, config: dict) -> None:
        """Called once at load time with tool-specific configuration."""

    @abstractmethod
    def start(self, context: ToolContext) -> None:
        """Called after all tools are configured. Context provides access to other tools."""

    def stop(self) -> None:
        """Optional cleanup hook called on framework shutdown."""
        pass
```

The `ToolContext` provided at `start()` allows a tool to look up dependencies by contract name:

```python
class ToolContext:
    def get_tool(self, name: str) -> BaseTool:
        """Return a loaded tool by name, or raise ToolNotFoundError."""

    def get_contract(self, contract_name: str) -> BaseTool:
        """Return the first tool that provides the named contract."""
```

### 3.3 CLI Contract (Optional)

Tools may also expose a CLI interface for standalone usage. When present, the framework delegates subcommands to the tool:

```yaml
entry:
  cli: src/cli.py
```

The composite project's CLI can then expose:

```bash
./myproject tool linter --help
```

### 3.4 Claude Code Skill Contract (Optional)

Tools can expose themselves as **Claude Code skills** by including a `SKILL.md` file at the repository root. Claude Code loads skills from markdown files with YAML frontmatter and invokes them via the `Skill` tool. When a tool declares a skill, Claude Code can route user requests to the tool without the user needing to know the underlying CLI or API.

#### `SKILL.md` Convention

`SKILL.md` follows the Claude Code skill format: YAML frontmatter plus a markdown body that explains when and how to use the skill.

```yaml
---
name: linter
description: Lint source files for style violations, potential bugs, and formatting issues.
type: skill
args:
  paths:
    type: string
    description: Comma-separated files or directories to lint.
    required: true
  fix:
    type: boolean
    description: Automatically fix fixable issues.
    required: false
---

## When to use

Invoke this skill when the user asks to:
- Lint, check style, or analyze source code
- Find bugs or formatting issues
- Auto-fix style violations

## How to use

1. Parse the user's request to extract target paths and whether auto-fix is desired.
2. Call the skill via the CLI entry point:
   ```bash
   python -m src.cli lint <paths> [--fix]
   ```
3. Return the diagnostics output to the user.
4. If `--fix` was used, summarize which files were modified.

## Rules
- Always run the linter before requesting a code review.
- If `fix=true`, verify the changes in a diff before committing.
```

#### Manifest Integration

A tool advertises its Claude Code skill by referencing `SKILL.md` in `tool.yaml`:

```yaml
contracts:
  provides:
    - name: lint
    - name: claude:skill       # Declares this tool exposes a Claude Code skill
      manifest: SKILL.md
```

#### Discovery and Loading in Claude Code

When the composite project is loaded in Claude Code, the framework can register each tool's skill so Claude Code routes matching prompts to the correct tool:

1. **Scan**: For each loaded tool, check for `contracts.provides` entries with `name: claude:skill`.
2. **Install**: Copy or symlink `SKILL.md` into the project's `.claude/skills/` directory (or return it to Claude Code's skill loader).
3. **Route**: Claude Code matches user prompts against the skill's `description` and markdown body.
4. **Invoke**: Claude Code calls the `Skill` tool with `skill: linter` and the parsed arguments. The framework delegates to the tool's CLI or programmatic entry point.

#### Tool Entry Point for Claude Code

Tools should expose a thin wrapper that accepts skill arguments and returns structured text for Claude Code to present to the user:

```python
# src/skill_adapter.py
import sys
import json
from .cli import run_linter

def skill_main(args: dict) -> str:
    paths = args.get("paths", "").split(",")
    fix = args.get("fix", False)
    result = run_linter(paths, fix=fix)
    return json.dumps(result, indent=2)

if __name__ == "__main__":
    skill_main(json.load(sys.stdin))
```

The `SKILL.md` can then reference this adapter in its body so Claude Code knows how to invoke it.

#### Composite Project Skill Aggregation

A composite project can install all tool skills into Claude Code at once:

```bash
# 1. Symlink or copy every tool's SKILL.md into .claude/skills/
python -m platform_core install-skills

# 2. Resulting structure
.claude/
└── skills/
    ├── linter.md       # symlink to tools/linter/SKILL.md
    ├── deployer.md     # symlink to tools/deployer/SKILL.md
    └── logger.md       # symlink to tools/logger/SKILL.md
```

This makes every tool in the composite project immediately available as a native Claude Code skill without manual configuration.

---

## 4. Declaring Dependencies Between Tools

Tools depend on each other at two levels: **build-time** (manifest) and **runtime** (contract).

### 4.1 Build-Time Dependencies

Declared in `tool.yaml` under `runtime.dependencies`. These inform the framework's load order and version compatibility checks.

```yaml
runtime:
  dependencies:
    - name: logger
      version: ">=1.0.0,<2.0.0"
      required: true
    - name: git-hooks
      version: ">=0.5.0"
      required: false
```

Rules:
- The framework loads required dependencies before the dependent tool.
- If a required dependency is missing or its version is incompatible, the framework raises an error during initialization.
- Optional dependencies that are missing are ignored; if present, they must satisfy the version constraint.
- Circular build-time dependencies are forbidden and detected during the resolve phase.

### 4.2 Runtime Dependencies (Contracts)

Build-time dependencies specify *which* tools to load. Runtime contracts specify *how* tools interact.

A tool declares:
- **`contracts.provides`**: Capabilities it offers to other tools.
- **`contracts.consumes`**: Capabilities it expects from other tools.

The framework matches `consumes` entries to `provides` entries by contract name. A tool may consume a contract without a build-time dependency if the contract is provided by the framework itself or by an optional integration.

### 4.3 Dependency Resolution Example

```yaml
# tool-deployer/tool.yaml
contracts:
  provides:
    - name: deploy
  consumes:
    - name: build-artifact
      required: true

runtime:
  dependencies:
    - name: packager
      required: true
```

In this example:
1. `packager` must be loaded before `deployer`.
2. At runtime, `deployer` uses `context.get_contract("build-artifact")` to locate the tool providing built artifacts.
3. If no tool provides `build-artifact`, initialization fails because it is `required: true`.

---

## 5. Example Project Structures

### 5.1 Single Tool Repository

```
tool-linter/
├── README.md
├── CHANGELOG.md
├── LICENSE
├── tool.yaml
├── SKILL.md                     # AI agent skill definition (optional)
├── pyproject.toml               # Python packaging metadata
├── src/
│   ├── __init__.py              # Exports LinterTool
│   ├── linter.py                # Core implementation
│   └── cli.py                   # Optional standalone CLI
├── tests/
│   ├── test_linter.py
│   └── test_contract.py
├── schemas/
│   └── lint-input.json
└── examples/
    └── basic-config.yaml
```

**`tool.yaml`**:
```yaml
schema_version: 1
name: linter
version: 2.1.0
description: Lint source files for style and correctness.

entry:
  module: src
  class: LinterTool

contracts:
  provides:
    - name: lint
      schema: schemas/lint-input.json

runtime:
  min_python: "3.10"
```

### 5.2 Composite Project Consuming Multiple Tools

```
my-platform/
├── README.md
├── tools.lock                   # Pinned tool versions
├── .gitmodules                  # If using submodules
├── tools/
│   ├── linter/                  # github.com/acme/tool-linter @ v2.1.0
│   │   ├── tool.yaml
│   │   └── src/
│   ├── deployer/                # github.com/acme/tool-deployer @ v1.5.3
│   │   ├── tool.yaml
│   │   └── src/
│   └── logger/                  # github.com/acme/tool-logger @ v1.0.0
│       ├── tool.yaml
│       └── src/
├── config/
│   ├── linter.yaml
│   └── deployer.yaml
├── src/
│   └── platform_core.py         # Framework bootstrap and orchestration
├── tests/
│   └── integration/
│       └── test_tools_loaded.py
└── scripts/
    └── bootstrap.py             # Clones tools based on tools.lock
```

**`tools.lock`**:
```yaml
schema_version: 1
registry:
  - name: logger
    source: github.com/acme/tool-logger
    version: v1.0.0
    path: tools/logger
  - name: linter
    source: github.com/acme/tool-linter
    version: v2.1.0
    path: tools/linter
  - name: deployer
    source: github.com/acme/tool-deployer
    version: v1.5.3
    path: tools/deployer
```

**Bootstrap workflow**:

```bash
# 1. Clone and pin tools
python scripts/bootstrap.py

# 2. Verify all manifests and dependencies
python -m platform_core validate

# 3. Run the composite platform
python -m platform_core run
```

---

## 6. Framework Bootstrap Pseudocode

```python
class Framework:
    def __init__(self, lock_file: str):
        self.tools: dict[str, BaseTool] = {}
        self.lock = load_yaml(lock_file)

    def load(self):
        refs = self.lock["registry"]
        graph = DependencyGraph()

        for ref in refs:
            manifest = load_yaml(Path(ref["path"]) / "tool.yaml")
            graph.add_node(ref["name"], manifest)

        for node in graph.nodes:
            for dep in node.manifest.get("runtime", {}).get("dependencies", []):
                if dep["required"]:
                    graph.add_edge(node.name, dep["name"])

        order = graph.topological_sort()  # raises on cycles

        for name in order:
            manifest = graph.get_manifest(name)
            module = import_module(manifest["entry"]["module"])
            cls = getattr(module, manifest["entry"]["class"])
            instance = cls()
            instance.configure(load_config(name))
            self.tools[name] = instance

        context = ToolContext(self.tools)
        for tool in self.tools.values():
            tool.start(context)

    def shutdown(self):
        for tool in reversed(self.tools.values()):
            tool.stop()
```

---

## Appendix A: Glossary

| Term | Definition |
|------|------------|
| **Tool** | An independently versioned unit of functionality hosted in its own repository. |
| **Manifest** | The `tool.yaml` file declaring a tool's metadata, entry point, contracts, and dependencies. |
| **Contract** | A named capability (`provides`/`consumes`) that defines how tools interact at runtime. |
| **Lock File** | A `tools.lock` file that pins exact versions of all tools in a composite project. |
| **Registry** | The list of tool sources and versions in a lock file or remote registry service. |
