# Claude Code Hooks

Reusable Claude Code hook fragments and templates. The hook commands used by this repository live in [content/_scripts/](../_scripts/).

## Available Hooks

### skill-feedback.sh

**Purpose**: Log session data for offline skill effectiveness analysis.

**Events**: `Stop`, `SessionEnd`

**Features**:
- Logs session end timestamps
- Tracks pending skill gap issues
- Non-blocking (always exits 0)

### skill-feedback.json

**Purpose**: Template for prompt-based skill analysis hooks.

**Contains configurations for**:

1. **Stop Hook (Skill Review)**
   - Runs LLM analysis at task completion
   - Identifies which skills were used
   - Detects unused context (over-broad skills)
   - Notes missing information (coverage gaps)
   - Suggests improvements

2. **UserPromptSubmit Hook (Gap Detection)**
   - Analyzes user prompts for domains
   - Checks skill coverage for each domain
   - Flags gaps before task begins
   - Can output warnings to user

## Installation

### This repository

Run `just setup-claude-project` and merge the events you want from [skill-feedback.json](skill-feedback.json) into `.claude/settings.local.json` under the top-level `hooks` key. Its command hook uses `$CLAUDE_PROJECT_DIR` to resolve the shared script in this checkout. Follow the same pattern for the [context injection](context-injection.json), [MCP scanning](mcp-security.json), and [notification](notification.json) fragments.

### Other repositories

Copy the required script and resources into the consuming project or bundle them with a plugin. Point the hook command to the installed script and merge the fragment's events into the client's settings.

### Verify skill feedback

```bash
echo '{}' | bash content/_scripts/skill-feedback.sh
cat ~/.claude/logs/skill-feedback.log
```

## Configuration Options

### Prompt-Based Hooks

The `type: "prompt"` hooks use LLM analysis for intelligent decisions:

```json
{
  "type": "prompt",
  "prompt": "Your analysis prompt with $ARGUMENTS placeholder",
  "timeout": 30
}
```

**Response format** (JSON):
```json
{
  "decision": "allow",           // or "block"
  "reason": "Why this decision",
  "output": "Optional user message",
  // Custom fields for logging
  "skills_used": [...],
  "gaps": [...]
}
```

### Command-Based Hooks

The `type: "command"` hooks run bash scripts:

```json
{
  "type": "command",
  "command": "bash \"$CLAUDE_PROJECT_DIR/content/_scripts/script.sh\"",
  "timeout": 5
}
```

**Exit codes**:
- `0` = Allow (continue)
- `2` = Block (stop)

## Log Files

Logs are written to `~/.claude/logs/`:

| File | Content |
|------|---------|
| `skill-feedback.log` | Session events, timestamps |
| `skill-gaps.json` | Pending gap issues to create |

## Integration with Rules & Skills

This hook system works with:

- **Rule**: `rules/skill-gap-detection.md` - Always-loaded trigger
- **Skill**: `meta-skill-gaps-dev` - Detailed methodology

The hooks automate what the rule describes; the skill provides the methodology when deeper analysis is needed.

## Customization

### Adjust Prompt Analysis

Edit the `prompt` field in settings to:
- Change domain detection patterns
- Modify response format
- Add project-specific domains

### Add Custom Logging

Extend `skill-feedback.sh` to:
- Log to external services
- Create GitHub issues automatically
- Send notifications

### Disable Specific Hooks

Comment out or remove hook configurations you don't need:
- Remove `UserPromptSubmit` if gap detection is too noisy
- Remove `Stop` prompt hook if review is too slow
- Keep only command hook for lightweight logging
