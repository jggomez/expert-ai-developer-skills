#!/usr/bin/env node
/**
 * Gitflow Branch & Commit Safety Gate (PreToolUse)
 * 1. Blocks `git push` with `--force`, `-f`, or `--force-with-lease` on any branch.
 * 2. Blocks `gh pr merge` so agents open Draft PRs for human review only.
 * 3. Blocks direct git add/commit/push/merge on protected branches (main, master, develop, dev).
 * 4. Enforces Conventional Commits format on git commit messages.
 */
const { execSync } = require('child_process');
const fs = require('fs');

const isClaudeCode = Boolean(process.env.CLAUDE_PLUGIN_ROOT);

function allow() {
  if (!isClaudeCode) {
    console.log(JSON.stringify({ decision: 'allow' }));
  }
  process.exit(0);
}

function deny(reason) {
  if (isClaudeCode) {
    console.log(JSON.stringify({
      hookSpecificOutput: {
        hookEventName: 'PreToolUse',
        permissionDecision: 'deny',
        permissionDecisionReason: reason,
      },
    }));
  } else {
    console.log(JSON.stringify({ decision: 'deny', reason }));
  }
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

const toolCall = payload.toolCall || {};
const toolName = toolCall.name || payload.tool_name || '';
const toolInput = toolCall.args || payload.tool_input || {};
const commandLine = toolInput.CommandLine || toolInput.command || '';
const cwd = payload.workspacePaths?.[0] || payload.cwd || toolInput.Cwd || process.cwd();

const isShellTool = toolName === 'run_command' || toolName === 'Bash';
if (!isShellTool || !commandLine) allow();

const segments = parseShellCommands(commandLine);

// 1. GATE: Force-Push Guard (any branch)
if (isForcePushCommand(segments)) {
  deny(
    `[GITFLOW FORCE-PUSH VIOLATION]: Force-pushing with \`--force\`, \`-f\`, or \`--force-with-lease\` is prohibited on any branch.\n` +
    `Why: Force-pushing rewrites shared branch history and can destroy teammate or CI commits.\n` +
    `Fix: Run a regular \`git push -u origin <branch>\` (or ask a human if history rewrite is truly needed).`
  );
}

// 2. GATE: Human-Merge-Only Guard (any branch)
if (isGhPrMergeCommand(segments)) {
  deny(
    `[GITFLOW HUMAN-MERGE-ONLY VIOLATION]: Running \`gh pr merge\` is prohibited for agents.\n` +
    `Why: Agents must open Draft PRs only; humans review and merge pull requests.\n` +
    `Fix: Open or update a Draft PR via \`gh pr create --draft\` (or \`python3 skills/pull-request-expert/scripts/open_draft_pr.py --create\`) and report status \`pr-draft\` for human review.`
  );
}

// 3. GATE: Gitflow Branch Safety Gate (never commit/push directly on main, master, develop or dev)
const gitWriteRegex = /\b(git\s+commit|git\s+push|git\s+add|git\s+merge)\b/i;
if (gitWriteRegex.test(commandLine)) {
  try {
    const activeBranch = execSync('git symbolic-ref --short HEAD', { cwd, encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }).trim();
    if (['main', 'master', 'develop', 'dev'].includes(activeBranch)) {
      deny(
        `Gitflow Safety Blocked: directly running git add/commit/push/merge on "${activeBranch}" is prohibited.\n` +
        `Why: Direct writes to protected branches bypass peer review and CI checks.\n` +
        `Fix: Create and switch to a dedicated branch with \`git checkout -b feat/<slug>\` (or \`fix/<slug>\`), then commit, push, and open a Draft PR.`
      );
    }
  } catch (e) {
    // Not a git repository
  }
}

// 4. GATE: Conventional Commits Validation
const commitMsgMatch = commandLine.match(/\bgit\s+commit\b.*-m\s+["']([^"']+)["']/i);
if (commitMsgMatch) {
  const commitMsg = commitMsgMatch[1].trim();
  const conventionalRegex = /^(feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)(\([a-zA-Z0-9_\-\.\/]+\))?!?: .+/;

  if (!conventionalRegex.test(commitMsg)) {
    deny(
      `[CONVENTIONAL COMMITS VIOLATION]: Commit message "${commitMsg}" does not follow Conventional Commits.\n` +
      `Why: Automated changelogs, SemVer bumps, and release pipelines depend on Conventional Commits.\n` +
      `Fix: Rewrite the message as '<type>(<scope>): <subject>' (types: feat, fix, docs, style, refactor, perf, test, build, ci, chore, revert).\n` +
      `Example: git commit -m "feat(auth): implement token refresh flow"`
    );
  }
}

allow();
