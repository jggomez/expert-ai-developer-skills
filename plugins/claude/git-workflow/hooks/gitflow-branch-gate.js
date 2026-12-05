#!/usr/bin/env node
/**
 * gitflow-branch-gate PreToolUse hook for Claude Code.
 * 1. Force-Push Safety: Blocks `git push` with `--force`, `-f`, or `--force-with-lease` on any branch.
 * 2. Human-Merge-Only Safety: Blocks `gh pr merge` so agents open Draft PRs for human review only.
 * 3. Conventional Commits: Validates that git commit -m messages follow Conventional Commits format.
 * 4. Gitflow Branch Safety: Denies running git add/commit/push/merge directly on main, master, develop, or dev.
 */
const { execSync } = require('child_process');
const fs = require('fs');

function allow() {
  process.exit(0);
}

function deny(reason) {
  console.log(JSON.stringify({
    hookSpecificOutput: {
      hookEventName: 'PreToolUse',
      permissionDecision: 'deny',
      permissionDecisionReason: reason,
    },
  }));
  process.exit(0);
}

function parseShellCommands(commandLine) {
  const segments = [];
  let tokens = [];
  let current = '';
  let inSingle = false;
  let inDouble = false;
  let escaped = false;

  const pushToken = () => {
    if (current.length > 0) {
      tokens.push(current);
      current = '';
    }
  };
  const pushSegment = () => {
    pushToken();
    if (tokens.length > 0) {
      segments.push(tokens);
      tokens = [];
    }
  };

  for (let i = 0; i < commandLine.length; i++) {
    const ch = commandLine[i];
    if (escaped) {
      current += ch;
      escaped = false;
      continue;
    }
    if (ch === '\\' && !inSingle) {
      escaped = true;
      continue;
    }
    if (ch === "'" && !inDouble) {
      inSingle = !inSingle;
      continue;
    }
    if (ch === '"' && !inSingle) {
      inDouble = !inDouble;
      continue;
    }
    if (!inSingle && !inDouble) {
      if (ch === ';' || ch === '\n') {
        pushSegment();
        continue;
      }
      if ((ch === '&' && commandLine[i + 1] === '&') || (ch === '|' && commandLine[i + 1] === '|')) {
        pushSegment();
        i++;
        continue;
      }
      if (ch === '|') {
        pushSegment();
        continue;
      }
      if (/\s/.test(ch)) {
        pushToken();
        continue;
      }
    }
    current += ch;
  }
  pushSegment();
  return segments;
}

function skipEnvPrefix(tokens) {
  let i = 0;
  while (i < tokens.length && (/^[A-Za-z_][A-Za-z0-9_]*=/.test(tokens[i]) || tokens[i] === 'env')) {
    i++;
  }
  return i;
}

function isForcePushCommand(segments) {
  const GIT_OPTS_WITH_VALUE = new Set(['-C', '-c', '--git-dir', '--work-tree', '--namespace', '--super-prefix']);
  for (const tokens of segments) {
    let i = skipEnvPrefix(tokens);
    if (i >= tokens.length) continue;
    if (tokens[i].split('/').pop() !== 'git') continue;
    i++;
    while (i < tokens.length && tokens[i].startsWith('-')) {
      const opt = tokens[i];
      i++;
      if (GIT_OPTS_WITH_VALUE.has(opt) && i < tokens.length) i++;
    }
    if (i >= tokens.length || tokens[i] !== 'push') continue;
    for (let j = i + 1; j < tokens.length; j++) {
      const arg = tokens[j];
      if (arg === '--') break;
      if (arg === '--force' || arg === '--force-with-lease' || arg.startsWith('--force-with-lease=')) {
        return true;
      }
      if (/^-[a-zA-Z]*f[a-zA-Z]*$/.test(arg)) {
        return true;
      }
    }
  }
  return false;
}

function isGhPrMergeCommand(segments) {
  const GH_OPTS_WITH_VALUE = new Set(['-R', '--repo']);
  for (const tokens of segments) {
    let i = skipEnvPrefix(tokens);
    if (i >= tokens.length) continue;
    if (tokens[i].split('/').pop() !== 'gh') continue;
    const subcommands = [];
    for (let j = i + 1; j < tokens.length && subcommands.length < 2; j++) {
      const tok = tokens[j];
      if (tok.startsWith('-')) {
        if (GH_OPTS_WITH_VALUE.has(tok)) j++;
        continue;
      }
      subcommands.push(tok.toLowerCase());
    }
    if (subcommands[0] === 'pr' && subcommands[1] === 'merge') {
      return true;
    }
  }
  return false;
}

let inputData = '';
try {
  inputData = fs.readFileSync(0, 'utf-8');
} catch (e) {
  allow();
}

if (!inputData.trim()) allow();

let payload;
try {
  payload = JSON.parse(inputData);
} catch (e) {
  allow();
}

const toolName = payload.tool_name || '';
const toolInput = payload.tool_input || {};
const commandLine = toolInput.command || '';
const cwd = payload.cwd || (payload.workspacePaths && payload.workspacePaths[0]) || process.cwd();

if (toolName !== 'Bash' || !commandLine) {
  allow();
}

const segments = parseShellCommands(commandLine);

// --- 1. Force-Push Guard (any branch) ---
if (isForcePushCommand(segments)) {
  deny(
    `[GITFLOW FORCE-PUSH VIOLATION]: Force-pushing with \`--force\`, \`-f\`, or \`--force-with-lease\` is prohibited on any branch.\n` +
    `Why: Force-pushing rewrites shared branch history and can destroy teammate or CI commits.\n` +
    `Fix: Run a regular \`git push -u origin <branch>\` (or ask a human if history rewrite is truly needed).`
  );
}

// --- 2. Human-Merge-Only Guard (any branch) ---
if (isGhPrMergeCommand(segments)) {
  deny(
    `[GITFLOW HUMAN-MERGE-ONLY VIOLATION]: Running \`gh pr merge\` is prohibited for agents.\n` +
    `Why: Agents must open Draft PRs only; humans review and merge pull requests.\n` +
    `Fix: Open or update a Draft PR via \`gh pr create --draft\` (or \`python3 skills/pull-request-expert/scripts/open_draft_pr.py --create\`) and report status \`pr-draft\` for human review.`
  );
}

// --- 3. Conventional Commits Validation ---
const isCommitCommand = /\bgit\s+commit\b/i.test(commandLine);
if (isCommitCommand) {
  // Extract commit message
  let commitMessage = null;
  const quotedMatch = /(?:-m\s+|--message=|-m["']|--message\s+)["']([^"']+)["']/.exec(commandLine);
  if (quotedMatch) {
    commitMessage = quotedMatch[1];
  } else {
    const unquotedMatch = /(?:-m|--message)\s+([^-\s][^\s]*)/.exec(commandLine);
    if (unquotedMatch) {
      commitMessage = unquotedMatch[1];
    }
  }

  if (commitMessage) {
    const conventionalCommitRegex =
      /^(feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)(?:\([a-zA-Z0-9_\-\./ ]+\))?!?: .+/;

    if (!conventionalCommitRegex.test(commitMessage.trim())) {
      deny(
        `[CONVENTIONAL COMMIT VIOLATION]: Commit message "${commitMessage}" does not follow Conventional Commits specification.\n` +
        `Why: Automated changelogs, SemVer bumps, and release pipelines depend on Conventional Commits.\n` +
        `Fix: Rewrite the commit message as "<type>(<optional scope>): <description>" (types: feat, fix, docs, style, refactor, perf, test, build, ci, chore, revert).\n` +
        `Examples:\n` +
        `  - feat(auth): implement oauth2 token refresh\n` +
        `  - fix(cart): prevent duplicate checkout submission\n` +
        `  - test(user): add unit tests for password hashing`
      );
    }
  }
}

// --- 4. Gitflow Branch Safety Gate ---
const gitWriteRegex = /\b(git\s+commit|git\s+push|git\s+add|git\s+merge)\b/i;
if (gitWriteRegex.test(commandLine)) {
  try {
    const activeBranch = execSync('git symbolic-ref --short HEAD', { cwd, encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }).trim();
    if (['main', 'master', 'develop', 'dev'].includes(activeBranch)) {
      deny(
        `[GITFLOW SAFETY VIOLATION]: Directly executing git add/commit/push/merge on "${activeBranch}" is prohibited.\n` +
        `Why: Direct writes to protected branches bypass peer review and CI checks.\n` +
        `Fix: Create and switch to a dedicated branch with \`git checkout -b feat/<slug>\` (or \`fix/<slug>\`), then commit, push, and open a Draft PR.`
      );
    }
  } catch (e) {
    // Not a git repository or detached HEAD — proceed
  }
}

allow();
