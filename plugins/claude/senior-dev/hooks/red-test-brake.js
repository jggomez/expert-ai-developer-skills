#!/usr/bin/env node
/**
 * Red-test brake (Claude Code, PostToolUse + PostToolUseFailure on Bash): never blocks a tool call.
 *
 * Measured runs showed implementers re-running failing tests five or more times, each attempt
 * costlier than the last (flutter-implementer: 13.5 test runs and 4.7 failures per run). This hook
 * counts consecutive failed test commands per agent (the main session counts as one agent) and,
 * from the third, tells the agent to stop, report the failing test and what blocks it. A passing
 * test run resets the count.
 *
 * It also spends less on tests overall:
 * - an implementer gets a test budget: from its 7th test run it is asked to hand back, since red,
 *   green and a final run are usually enough and qa-tester runs the rest;
 * - an implementer running the whole suite is pointed to its scoped tests;
 * - a passing whole-suite run (the command a Stop gate would run) is recorded as that gate's green
 *   state, so the gate does not run the same suite again on the same files.
 * The exit code comes from gate-utils `commandExitCode`, which also reads the `exit=N` printed by
 * the `...; code=$?; ...; echo "exit=$code"` logging wrapper the agents use.
 *
 * Per the hooks reference, a Bash call that exits non-zero fires PostToolUseFailure, whose `error`
 * starts with `Exit code N`; inside a subagent the payload carries `agent_id` and `agent_type`.
 */
'use strict';

const fs = require('fs');
const os = require('os');
const path = require('path');
const crypto = require('crypto');
const g = require('./shared/gate-utils');

const LIMIT = 3;
const BUDGET = 7;
const BUDGET_EVERY = 5;
const IMPLEMENTER = /implementer$/;
// A test runner at the start of the command or after `&&`, `;`, `|` or `cd dir &&`.
const TEST_COMMAND = new RegExp(
  '(?:^|&&|;|\\|\\|?)\\s*(?:[A-Z_]+=\\S+\\s+)*' +
  '(?:(?:uv|poetry|pipenv|pdm|hatch)\\s+run\\s+)?(?:python3?\\s+-m\\s+)?(?:npx\\s+|pnpm\\s+(?:exec\\s+)?|yarn\\s+)?' +
  '(?:pytest|flutter\\s+test|dart\\s+test|go\\s+test|cargo\\s+test|vitest|jest|mocha|' +
  'npm\\s+(?:run\\s+)?test|pnpm\\s+(?:run\\s+)?test|yarn\\s+(?:run\\s+)?test|gradle\\w*\\s+test|\\./gradlew\\s+test|' +
  'mvn\\s+test|swift\\s+test|xcodebuild\\s+test|bun\\s+test|deno\\s+test|tox|nox)\\b',
);

function isTestCommand(command) {
  return typeof command === 'string' && TEST_COMMAND.test(command.trim());
}

function stateFile(payload) {
  const key = crypto.createHash('sha1').update(`${payload.session_id || ''}\0${payload.agent_id || 'main'}`)
    .digest('hex').slice(0, 16);
  return path.join(os.tmpdir(), `claude-red-test-brake-${key}.json`);
}

function readState(file) {
  try {
    const state = JSON.parse(fs.readFileSync(file, 'utf8'));
    return { failures: state.failures || 0, runs: state.runs || 0, warnedFullSuite: Boolean(state.warnedFullSuite) };
  } catch (err) {
    return { failures: 0, runs: 0, warnedFullSuite: false };
  }
}

function writeState(file, state) {
  try {
    fs.writeFileSync(file, JSON.stringify({ ...state, at: new Date().toISOString() }));
  } catch (err) {
    process.stderr.write(`[red-test-brake] could not save ${file}: ${err.message}\n`);
  }
}

function overBudget(runs) {
  return runs >= BUDGET && (runs - BUDGET) % BUDGET_EVERY === 0;
}

function main() {
  const payload = g.readStdinJson();
  const command = payload.tool_input && payload.tool_input.command;
  if (payload.tool_name !== 'Bash' || !isTestCommand(command)) return;
  const code = g.commandExitCode(payload);
  if (code === null) return;
  const file = stateFile(payload);
  const state = readState(file);
  const implementer = IMPLEMENTER.test(String(payload.agent_type || ''));
  const suiteGate = g.fullSuiteGate(command);
  const notes = [];

  state.runs += 1;
  state.failures = code === 0 ? 0 : state.failures + 1;
  if (code === 0 && suiteGate) g.recordGreenRun(payload, suiteGate);
  if (state.failures >= LIMIT) {
    notes.push(`[red-test brake] ${state.failures} test runs in a row failed. Stop changing code to make them ` +
      'pass. Report the failing test, the error, what you tried and what blocks you (missing setup, unclear spec, ' +
      'a bug outside your files), and hand back. Do not weaken or delete assertions.');
  }
  if (implementer && suiteGate && !state.warnedFullSuite) {
    state.warnedFullSuite = true;
    notes.push('[test budget] That was the whole suite. Run only your scoped tests (the test files for your ' +
      'Owned Files): qa-tester runs the full suite once per change, after every track is done.');
  }
  if (implementer && overBudget(state.runs)) {
    notes.push(`[test budget] ${state.runs} test runs in this task. Red, green and a final run are usually enough: ` +
      'finish this step, write your handoff and hand back with the scoped test command and its exit code. ' +
      'qa-tester verifies the rest.');
  }
  writeState(file, state);
  if (!notes.length) return;
  process.stdout.write(JSON.stringify({
    hookSpecificOutput: { hookEventName: payload.hook_event_name || 'PostToolUse', additionalContext: notes.join('\n\n') },
  }));
}

try {
  main();
} catch (err) {
  // The brake is advice: it must never turn a tool call into an error.
  process.stderr.write(`[red-test-brake] skipped: ${err.message}\n`);
}
process.exit(0);
