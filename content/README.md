# Reusable agent context

This is the main catalog of reusable components. Skills and plugins can be installed or packaged for the clients that support them. Some skill families have their own source trees in the [repository layout](../README.md#repository-layout).

| Directory | Contents |
| --- | --- |
| [agents/](agents/) | Agent definitions and responsibilities |
| [commands/](commands/) | Named workflows invoked as slash commands |
| [hooks/](hooks/) | Hook event bindings, templates, and setup guidance |
| [output-styles/](output-styles/) | Response formatting and presentation |
| [plugins/](plugins/) | Bundles of components and their packaging metadata |
| [rules/](rules/) | Instruction files for recurring conventions |
| [skills/](skills/) | Skill bundles grouped by subject where applicable. Use the skill directory name when installing or validating a skill. |
| [settings/mcp/](./settings/mcp/README.md) | Reusable MCP server catalog and presets |
| [_reference/](_reference/) | Shared factual reference and lookup data |
| [_scripts/](_scripts/) | Small scripts shared across components |
| [personas/](personas/) | Persona scaffolding |

The [authoring guide](AGENTS.md) describes where to add components, how to publish portable skills, and how to check Claude marketplace plugins.
