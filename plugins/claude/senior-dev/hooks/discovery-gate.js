#!/usr/bin/env node
/**
 * Discovery gate (Claude Code, PreToolUse on Agent): denies an implementer brief once when the
 * change skips the discovery it needs.
 *
 * Measured usage showed the orchestrator going straight to code: of 151 tasks with an implementer,
 * 6 had the architect and 2 the UI/UX designer, even for new pages. When `code-implementer` or
 * `flutter-implementer` is dispatched, this hook reads the current change (the last row of the
 * `## Changes` table) in the feature's PLAN.md and the feature's spec.md:
 * - the brief lists UI files, design is `SKIP`, the cell does not say `covered by DESIGN.md` and
 *   spec.md has no `## Design` text -> run ui-ux-designer first;
 * - the brief spans UI and backend files, or touches schemas or migrations, architecture is `SKIP`
 *   and spec.md has no `## Architecture` text -> run architect-engineer first.
 * Each finding is denied once per change, so an orchestrator that has a reason can go on. A missing
 * plan, a plan without a change table or any read error never blocks.
 */
'use strict';

const fs = require('fs');
const os = require('os');
const path = require('path');
const crypto = require('crypto');
const g = require('./shared/gate-utils');

const IMPLEMENTER = /(^|:)(code-implementer|flutter-implementer)$/;
const PATH_TOKEN = /[\w@.\-/]*[\w-]\.[A-Za-z]{1,8}\b|(?:^|[\s`'"(,])((?:[\w.-]+\/)*migrations?\/)/g;
const UI_FILE = /\.(tsx|jsx|vue|svelte|html|css|scss|dart)$/i;
const TEST_FILE = /(^|\/)(tests?|__tests__|e2e|integration_test|test_driver)\/|\.(test|spec|stories)\.|_test\.(dart|go|py)$|(^|\/)test_[^/]+\.py$/;
const DART_UI = /(^|\/)(screens?|pages?|views?|widgets?|ui|presentation)\//;
const SERVER_DIR = /(^|\/)(api|server|backend|functions|routes|controllers|handlers|services|repositories|db|database|migrations?)\//;
const SERVER_FILE = /\.(py|go|rs|java|kt|rb|php|sql)$/i;
const SCHEMA_FILE = /(^|\/)(migrations?|alembic|prisma)\/|\.sql$|(^|\/)schema\.(prisma|graphql|sql|ts|py)$|(^|\/)firestore\.rules$/;

function allow() {
  process.exit(0);
}

function deny(reason) {
  process.stdout.write(JSON.stringify({
    hookSpecificOutput: { hookEventName: 'PreToolUse', permissionDecision: 'deny', permissionDecisionReason: reason },
  }));
  process.exit(0);
}

function filesIn(brief) {
  const files = new Set();
  for (const match of brief.matchAll(PATH_TOKEN)) files.add((match[1] || match[0]).replace(/^\.\//, ''));
  return [...files];
}

function isUi(file) {
  if (!UI_FILE.test(file) || TEST_FILE.test(file)) return false;
  return !/\.dart$/i.test(file) || DART_UI.test(file);
}

function isServer(file) {
  if (TEST_FILE.test(file) || isUi(file) || /\.(md|txt|json|ya?ml|lock)$/i.test(file)) return false;
  return SERVER_FILE.test(file) || SERVER_DIR.test(file);
}

/** The feature plan the brief names (`docs/<feature>/`), else the most recently changed one. */
function planFor(root, brief) {
  const plans = [];
  try {
    for (const entry of fs.readdirSync(path.join(root, 'docs'), { withFileTypes: true })) {
      const file = path.join(root, 'docs', entry.name, 'PLAN.md');
      if (entry.isDirectory() && fs.existsSync(file)) plans.push({ name: entry.name, file });
    }
  } catch (err) {
    return null;
  }
  const named = plans.find((plan) => brief.includes(`docs/${plan.name}/`) || brief.includes(`docs/${plan.name} `));
  if (named) return named.file;
  plans.sort((a, b) => fs.statSync(b.file).mtimeMs - fs.statSync(a.file).mtimeMs);
  return plans.length ? plans[0].file : null;
}

function cellsOf(line) {
  return line.trim().replace(/^\||\|$/g, '').split('|').map((cell) => cell.trim());
}

/** The current change of a PLAN.md: its id and its design and architecture cells, or null. */
function currentChange(planText) {
  const lines = planText.split('\n');
  const start = lines.findIndex((line) => /^#{2,3}\s+Changes\b/i.test(line));
  if (start < 0) return null;
  let header = null;
  let last = null;
  for (const line of lines.slice(start + 1)) {
    if (/^#{1,3}\s/.test(line)) break;
    if (!line.trim().startsWith('|')) continue;
    const cells = cellsOf(line);
    if (cells.every((cell) => /^:?-{2,}:?$/.test(cell))) continue;
    if (!header) header = cells.map((cell) => cell.toLowerCase());
    else last = cells;
  }
  if (!header || !last) return null;
  const design = header.findIndex((cell) => cell.includes('design'));
  const arch = header.findIndex((cell) => cell.startsWith('arch'));
  return { id: last[0], design: design >= 0 ? last[design] || '' : '', arch: arch >= 0 ? last[arch] || '' : '' };
}

/** True when spec.md has text (not only the heading) under `## <name>`. */
function hasSection(specText, name) {
  const lines = specText.split('\n');
  const start = lines.findIndex((line) => new RegExp(`^##\\s+${name}\\b`, 'i').test(line));
  if (start < 0) return false;
  for (const line of lines.slice(start + 1)) {
    if (/^##\s/.test(line)) return false;
    if (line.trim() && !/^<!--.*-->$/.test(line.trim())) return true;
  }
  return false;
}

function isSkip(cell) {
  return /^skip\b/i.test(cell.trim());
}

/** True the first time this finding is seen for this change; later dispatches go through. */
function firstTime(payload, planFile, changeId, kind) {
  const key = crypto.createHash('sha1').update(`${payload.session_id || ''}\0${planFile}\0${changeId}\0${kind}`)
    .digest('hex').slice(0, 16);
  const marker = path.join(os.tmpdir(), `claude-discovery-gate-${key}`);
  if (fs.existsSync(marker)) return false;
  try {
    fs.writeFileSync(marker, new Date().toISOString());
  } catch (err) {
    process.stderr.write(`[discovery-gate] could not save ${marker}: ${err.message}\n`);
  }
  return true;
}

function main() {
  const payload = g.readStdinJson();
  if (!/^(Agent|Task)$/.test(String(payload.tool_name || ''))) allow();
  const input = payload.tool_input || {};
  if (!IMPLEMENTER.test(String(input.subagent_type || ''))) allow();
  const brief = `${input.description || ''}\n${input.prompt || ''}`;
  const root = g.workspaceOf(payload);
  const planFile = planFor(root, brief);
  if (!planFile) allow();
  const change = currentChange(fs.readFileSync(planFile, 'utf8'));
  if (!change) allow();
  const specFile = path.join(path.dirname(planFile), 'spec.md');
  const spec = fs.existsSync(specFile) ? fs.readFileSync(specFile, 'utf8') : '';
  const files = filesIn(brief);
  const ui = files.filter(isUi);
  const server = files.filter(isServer);
  const schema = files.filter((file) => SCHEMA_FILE.test(file));
  const where = path.relative(root, planFile);
  const reasons = [];

  if (ui.length && isSkip(change.design) && !/covered by DESIGN\.md/i.test(change.design) && !hasSection(spec, 'Design')
    && firstTime(payload, planFile, change.id, 'design')) {
    reasons.push(`This brief builds UI (${ui.slice(0, 3).join(', ')}) but ${change.id} in ${where} skips design ` +
      `("${change.design}") and spec.md has no ## Design. Dispatch ui-ux-designer first for the screen delta ` +
      '(<= 30 lines), or, when the screen only reuses existing patterns, write `SKIP: covered by DESIGN.md §<section>` ' +
      'in the design cell.');
  }
  if ((schema.length || (ui.length && server.length)) && isSkip(change.arch) && !hasSection(spec, 'Architecture')
    && firstTime(payload, planFile, change.id, 'arch')) {
    const what = schema.length ? `touches schemas or migrations (${schema.slice(0, 3).join(', ')})`
      : `spans UI and backend (${[ui[0], server[0]].join(', ')})`;
    reasons.push(`This brief ${what} but ${change.id} in ${where} skips architecture ("${change.arch}") and spec.md ` +
      'has no ## Architecture. Dispatch architect-engineer first for the data flow, contracts and wiring map ' +
      '(an ADR only for a structural decision).');
  }
  if (reasons.length) deny(`[discovery gate] ${reasons.join('\n\n')}\nThis is said once per change.`);
  allow();
}

try {
  main();
} catch (err) {
  // The gate advises the orchestrator; a hook error must never stop a dispatch.
  process.stderr.write(`[discovery-gate] skipped: ${err.message}\n`);
  process.exit(0);
}
