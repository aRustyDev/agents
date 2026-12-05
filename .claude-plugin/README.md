# Claude Code marketplace

The [marketplace manifest](marketplace.json) lists the repository's published Claude Code plugins. Plugin source directories and their Claude manifests live under [content/plugins/](../content/plugins/).

Run these checks from the repository root.

```sh
just agents plugin validate-all
just agents plugin validate-marketplace
```

See the [content authoring guide](../content/AGENTS.md) for source layout and portable Agent Plugins packaging.
