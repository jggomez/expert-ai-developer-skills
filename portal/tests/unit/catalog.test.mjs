import { describe, expect, it } from 'vitest';
import { mkdtempSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { buildCatalog, readFrontmatter } from '../../scripts/build-catalog.mjs';

const REPO = resolve(import.meta.dirname, '..', '..', '..');

describe('buildCatalog on the real repository', () => {
  const catalog = buildCatalog(REPO);

  it('finds every kind the kit ships', () => {
    // Arrange / Act done above. Assert:
    expect(catalog.counts).toMatchObject({ plugin: 10, skill: 40, agent: 19, rule: 11, workflow: 17, sidecar: 3, tool: 2 });
    expect(catalog.counts.hook).toBeGreaterThan(0);
  });

  it('gives every item a unique id, a source link and at least one host', () => {
    const ids = catalog.items.map((i) => i.id);
    expect(new Set(ids).size).toBe(ids.length);
    for (const item of catalog.items) {
      expect(item.source, item.id).toMatch(/^https:\/\/github\.com\/jggomez\/expert-ai-developer-skills\//);
      expect(item.hosts.length, item.id).toBeGreaterThan(0);
    }
  });

  it('links senior-dev to its agents, skills and hooks', () => {
    const plugin = catalog.items.find((i) => i.id === 'plugin/senior-dev');
    expect(plugin.contains.agent).toContain('senior-dev-orchestrator');
    expect(plugin.contains.skill).toContain('qa-tester');
    expect(plugin.contains.hook).toContain('orchestrator-role-gate');
    expect(plugin.install.claude).toBe('claude plugin install senior-dev@expert-ai-developer-skills');
    expect(plugin.install.antigravity).toBe('agy plugin install ./plugins/antigravity/senior-dev');
  });

  it('records which plugins bundle a skill and how to install it alone', () => {
    const skill = catalog.items.find((i) => i.id === 'skill/context-capture');
    expect(skill.includedIn).toEqual(expect.arrayContaining(['senior-dev', 'shared-context']));
    expect(skill.install.skills).toBe('npx skills add jggomez/expert-ai-developer-skills --skill context-capture');
  });

  it('extracts slash commands from workflow headings', () => {
    const wf = catalog.items.find((i) => i.id === 'workflow/ship-workflow');
    expect(wf.command).toBe('/ship');
  });

  it('extracts agent color, Claude default model, and Antigravity default model for every agent', () => {
    const validColors = new Set(['red', 'blue', 'green', 'yellow', 'purple', 'orange', 'pink', 'cyan']);
    const agents = catalog.items.filter((i) => i.type === 'agent');
    expect(agents.length).toBeGreaterThan(0);
    for (const agent of agents) {
      expect(validColors.has(agent.color), `${agent.id} color=${agent.color}`).toBe(true);
      expect(agent.model, `${agent.id} model`).toBeTruthy();
      expect(agent.antigravityModel, `${agent.id} antigravityModel`).toBeTruthy();
    }
    const keeper = catalog.items.find((i) => i.id === 'agent/context-keeper');
    expect(keeper).toMatchObject({
      color: 'pink',
      model: 'haiku',
      antigravityModel: 'flash_lite',
    });
  });

  it('extracts least-privilege tool lists for every agent across both hosts', () => {
    const agents = catalog.items.filter((i) => i.type === 'agent');
    for (const agent of agents) {
      expect(agent.tools?.claude?.length, `${agent.id} claude tools`).toBeGreaterThan(0);
      expect(agent.tools?.antigravity?.length, `${agent.id} antigravity tools`).toBeGreaterThan(0);
    }
    for (const slug of ['critic', 'compliance-verifier', 'flutter-reviewer']) {
      const reviewer = catalog.items.find((i) => i.id === `agent/${slug}`);
      expect(reviewer.tools.claude).not.toContain('Write');
      expect(reviewer.tools.claude).not.toContain('Edit');
      expect(reviewer.tools.antigravity).not.toContain('write_to_file');
      expect(reviewer.tools.antigravity).not.toContain('replace_file_content');
    }
    const analyst = catalog.items.find((i) => i.id === 'agent/product-analyst');
    expect(analyst.tools.claude).not.toContain('Bash');
    expect(analyst.tools.antigravity).not.toContain('run_command');
  });
});

describe('buildCatalog on a minimal fixture', () => {
  it('reads a skill and a plugin from an arbitrary repo root', () => {
    // Arrange
    const root = mkdtempSync(join(tmpdir(), 'catalog-'));
    mkdirSync(join(root, 'skills', 'demo'), { recursive: true });
    writeFileSync(join(root, 'skills', 'demo', 'SKILL.md'), '---\nname: demo\ndescription: Demo skill.\n---\n# Demo\n');
    mkdirSync(join(root, 'plugins', 'claude', 'p1', '.claude-plugin'), { recursive: true });
    mkdirSync(join(root, 'plugins', 'claude', 'p1', 'skills', 'demo'), { recursive: true });
    writeFileSync(join(root, 'plugins', 'claude', 'p1', '.claude-plugin', 'plugin.json'), '{"name":"p1","description":"Plugin one."}');
    // Act
    const catalog = buildCatalog(root);
    // Assert
    expect(catalog.counts).toEqual({ plugin: 1, skill: 1 });
    expect(catalog.items.find((i) => i.id === 'skill/demo').includedIn).toEqual(['p1']);
  });

  it('fails loudly on broken frontmatter', () => {
    const root = mkdtempSync(join(tmpdir(), 'catalog-'));
    const file = join(root, 'bad.md');
    writeFileSync(file, '---\nname: [unclosed\n---\nbody');
    expect(() => readFrontmatter(file)).toThrow(/Invalid frontmatter/);
  });

  it('merges Claude color/model and Antigravity model for dual-host agents', () => {
    // Arrange
    const root = mkdtempSync(join(tmpdir(), 'catalog-'));
    mkdirSync(join(root, 'plugins', 'claude', 'p1', '.claude-plugin'), { recursive: true });
    mkdirSync(join(root, 'plugins', 'claude', 'p1', 'agents'), { recursive: true });
    writeFileSync(join(root, 'plugins', 'claude', 'p1', '.claude-plugin', 'plugin.json'), '{"name":"p1","description":"Plugin one."}');
    writeFileSync(
      join(root, 'plugins', 'claude', 'p1', 'agents', 'helper.md'),
      '---\nname: helper\ndescription: Claude helper.\nmodel: haiku\ncolor: cyan\ntools:\n  - Read\n  - Grep\n---\n# Helper\n',
    );
    mkdirSync(join(root, 'plugins', 'antigravity', 'p1', 'agents'), { recursive: true });
    writeFileSync(join(root, 'plugins', 'antigravity', 'p1', 'plugin.json'), '{"name":"p1","description":"Plugin one."}');
    writeFileSync(
      join(root, 'plugins', 'antigravity', 'p1', 'agents', 'helper.md'),
      '---\nname: helper\ndescription: AGY helper.\nmodel: flash_lite\ntools:\n  - view_file\n  - grep_search\n---\n# Helper\n',
    );
    // Act
    const catalog = buildCatalog(root);
    // Assert
    const agent = catalog.items.find((i) => i.id === 'agent/helper');
    expect(agent).toMatchObject({
      model: 'haiku',
      antigravityModel: 'flash_lite',
      color: 'cyan',
      tools: {
        claude: ['Read', 'Grep'],
        antigravity: ['view_file', 'grep_search'],
      },
      hosts: ['antigravity', 'claude'],
    });
  });
});

describe('Firebase Hosting cache headers', () => {
  const firebaseConfig = JSON.parse(readFileSync(resolve(REPO, 'portal', 'firebase.json'), 'utf8'));
  const rules = firebaseConfig.hosting.headers;
  const headerOf = (rule, key) => rule?.headers?.find((h) => h.key === key)?.value;

  it('applies a short max-age=60 Cache-Control and security headers on ** for clean URLs', () => {
    const fallbackIndex = rules.findIndex((r) => r.source === '**');
    expect(fallbackIndex).toBeGreaterThanOrEqual(0);
    const fallback = rules[fallbackIndex];
    expect(headerOf(fallback, 'Cache-Control')).toBe('public, max-age=60, must-revalidate');
    expect(headerOf(fallback, 'X-Content-Type-Options')).toBe('nosniff');
    expect(headerOf(fallback, 'Referrer-Policy')).toBe('strict-origin-when-cross-origin');
    expect(headerOf(fallback, 'X-Frame-Options')).toBe('DENY');
    expect(rules.some((r) => r.source === '**/*.html')).toBe(false);
  });

  it('overrides Cache-Control with immutable for /_astro/** and 1-day cache for /media/**', () => {
    const fallbackIndex = rules.findIndex((r) => r.source === '**');
    const astroIndex = rules.findIndex((r) => r.source === '/_astro/**');
    const mediaIndex = rules.findIndex((r) => r.source === '/media/**');
    expect(astroIndex).toBeGreaterThan(fallbackIndex);
    expect(mediaIndex).toBeGreaterThan(fallbackIndex);
    expect(headerOf(rules[astroIndex], 'Cache-Control')).toBe('public, max-age=31536000, immutable');
    expect(headerOf(rules[mediaIndex], 'Cache-Control')).toBe('public, max-age=86400');
  });
});
