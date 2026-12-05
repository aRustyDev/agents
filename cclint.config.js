// cclint configuration for AI context repository
// Run just setup-claude-project before linting the repository in Claude layout.
// Use --follow-symlinks to follow the generated links into content/.

export default {
  agentSchema: {
    extend: {
      // AskUserQuestion is a valid Claude Code tool not in cclint's built-in list
    },
  },

  commandSchema: {
    extend: {
      // AskUserQuestion is a valid Claude Code tool not in cclint's built-in list
    },
  },

  rules: {
    unknownFields: 'warning',
    excludePatterns: [
      '**/README.md',
      '**/TODO.md',
      '**/claude-code-dev-kit/**',
      '**/01-*/**',
      '**/02-*/**',
      '**/03-*/**',
      '**/04-*/**',
      '**/05-*/**',
      '**/06-*/**',
      '**/07-*/**',
      '**/08-*/**',
      '**/09-*/**',
      '**/10-*/**',
    ],
  },
}
