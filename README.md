# Agents — AI Context Library

Reusable skills, agents, commands, hooks, rules, output styles, plugins, and MCP configurations, with tools to manage and validate them.

## Quick start

Run these commands from the repository root.

```bash
bun install --frozen-lockfile
just agents --help
```

Use `just init` for the complete local environment, including the knowledge graph.

`just install` links reusable components into `~/.claude/`. Manage personal settings in `~/.claude/settings.json`.

To enable this checkout's Claude Code project settings and components, run `just setup-claude-project` and start a new Claude Code session. The recipe creates ignored links under `.claude/` and links each skill by name from its catalog directory. Rerun it in existing checkouts to refresh the links after the catalog move. If it reports a conflicting path, move that file or directory aside before retrying. Keep project-specific personal overrides in `.claude/settings.local.json`. [Claude Code settings](https://code.claude.com/docs/en/settings)

## Repository layout

| Path | Purpose |
| --- | --- |
| [content/](content/README.md) | Reusable component catalog, shared factual reference and lookup data, and scripts shared across components |
| [packages/](packages/) | Bun workspace for shared skill tools and repository tooling, including the CLI, SDK, core utilities, knowledge graph, graph viewer, and MatrixNG |
| [.agents/plans/](.agents/plans/) | Versioned project plans and archived planning history |
| [.agents/research/](.agents/research/) | Repository research notes |
| [.agents/config/claude/](.agents/config/claude/) | Source of the opt-in Claude Code project settings |
| [.agents/skills/](.agents/skills/) | Workspace discovery links for the published Wasm skill family |
| [content/settings/mcp/](content/settings/mcp/README.md) | Reusable MCP server catalog and presets |
| [settings/](settings/) | Client settings presets |
| [.data/mcp/](.data/mcp/) | Tracked SQLite schema and SQL snapshots, with ignored local database files |
| [.data/graphs/](.data/graphs/) | Graph viewer manifest, schema, sample graph data, and graph lock files |
| [Wasm skills and QA](tests/wasm/README.md) | Eleven role-specific Wasm skills with local references, examples, and verification evidence |
| [microservices/](microservices/) | Microservice workflow examples and evidence, including the [Indexer recovery plan](microservices/indexer-recovery/plan/index.md) and its diagnosis, fixtures, and service seams |
| [docs/](docs/src/) | Repository documentation, architecture decisions, and the planning schema |

Start with [AGENTS.md](AGENTS.md) for the repository workflow or the [content authoring guide](content/AGENTS.md) to contribute a component.

## CLI Commands

### Skill Management

```bash
just agents skill add owner/repo@skill   # Install a skill
just agents skill find "kubernetes"       # Search registries
just agents skill list                    # List installed skills
just agents skill list --agent claude-code # Filter by agent
just agents skill outdated                # Check for updates
just agents skill update                  # Update outdated skills
just agents skill remove skill-name       # Remove a skill
just agents skill info skill-name         # Detailed metadata
just agents skill init my-skill           # Scaffold new skill
```

### MCP Server Management

```bash
just agents mcp search "postgres"                        # Search Smithery registry
just agents mcp add smithery://ns/server --client cursor  # Add to client config
just agents mcp list --client claude-desktop              # List in client config
just agents mcp remove server-name --client cursor        # Remove from client
just agents mcp info ns/server-name                       # Server details
just agents mcp publish --name ns/server --url https://...# Publish to Smithery
```

### Cross-Type Component Search

```bash
just agents component search "kubernetes"   # Search all types
just agents component list                  # List all installed
just agents component list --type agent     # Filter by type
```

### Other Commands

```bash
just agents plugin check <name>    # Verify plugin source hashes
just agents skill validate <name>  # Validate skill frontmatter
just kg-search "query"             # Semantic search (knowledge graph)
```

## Component Model

All entity types flow through a universal `ComponentProvider` interface:

| Provider | ID | Entity Types | Backend |
|----------|----|-------------|---------|
| LocalProvider | `local` | skill | Filesystem (wraps skill-* modules) |
| LocalAgentProvider | `local-agent` | agent | `content/agents/**/*.md` |
| LocalPluginProvider | `local-plugin` | plugin | `content/plugins/**/.claude-plugin/` |
| LocalRuleProvider | `local-rule` | rule | `content/rules/**/*.md` |
| LocalCommandProvider | `local-command` | command | `content/commands/**/*.md` |
| LocalOutputStyleProvider | `local-output-style` | output-style | `content/output-styles/**/*.md` |
| SmitheryProvider | `smithery` | mcp-server | registry.smithery.ai API |

The `ComponentManager` aggregates search across all providers, deduplicates results, and handles pagination.

## AI Client Config Support

MCP servers can be installed to 19 AI client config files:

| Client | Method | Format |
|--------|--------|--------|
| Claude Desktop | file | JSON |
| Claude Code | command | `claude mcp add` |
| Cursor | file | JSON |
| Windsurf | file | JSON |
| VS Code | command | `code --add-mcp` |
| Cline, Roo Code, Continue, Zed, Goose, OpenCode, ... | file | JSON/YAML/JSONC |

## Plugin Marketplace

The [Claude marketplace manifest](.claude-plugin/marketplace.json) registers these bundles. The [content authoring guide](content/AGENTS.md) also covers the portable Agent Plugins layout.

| Plugin | Description |
|--------|-------------|
| `homebrew-dev` | Homebrew formula development |
| `browser-extension-dev` | Cross-browser extension development |
| `blog-workflow` | Technical blog post creation |
| `job-hunting` | Job hunting toolkit |
| `swiftui-dev` | SwiftUI development |
| `design-to-code` | Design-to-code conversion |
| [`wasm-engineering`](content/plugins/wasm-engineering/) | Eleven WebAssembly engineering skills in one install |

## Dependencies

| Layer | Tool | Config |
|-------|------|--------|
| System tools | Homebrew | `brewfile` |
| TypeScript | Bun | `packages/cli/package.json` |
| Python (KG only) | uv | `pyproject.toml` |
| Task runner | just | `justfile` |
| Issue tracking | beads (bd) | `.beads/config.yaml` |

## Development

```bash
bun test packages/cli packages/core packages/kg packages/sdk
just agents lint skill <name>
just agents lint plugin <name>
just agents plugin validate-marketplace
```

## License

[AGPL-3.0](LICENSE)
