# ConsulTent ai-skills

AI agent skills from [ConsulTent Pte. Ltd.](https://consultent.ltd) — installable as a
Claude Code plugin, a ZCode plugin, or copied into any agent that supports the
[SKILL.md](https://code.claude.com/docs/en/plugins) convention.

## Skills

| Skill | What it does |
|---|---|
| `homebrew-publishing` | Publish, update, or debug Homebrew packages: taps, formula authoring (Go CLIs and others), tap CI with `brew test-bot`, version bumps, homebrew-core eligibility and submission, the AI/LLM disclosure policy |
| `evolutionary-database-design` | Schema and data changes the evolutionary way (Sadalage/Fowler/Ambler): one small migration per change, expand → migrate → contract for anything destructive, the named database refactorings, NoSQL document versioning and event upcasting, a review checklist, and `scripts/next_migration.py` to allocate migration numbers and catch duplicates |
| `sirivision-config` | Configure Sirivision managed switches over their Cisco-lookalike CLI: the two-stage SSH login, management IP, the silent `ip default-gateway` trap, VLANs, trunk/hybrid/QinQ ports, port isolation, LAG, backup — verified on an SR-S25G3420F (firmware 3.5.0.10), with `show info` to identify your unit and a read-only `scripts/probe.py` |
| `sccgo` | **SCCGO — Software Convergence Crafting for Go.** The golang software factory: drive a golang plan from root-caused intent to a CONVERGED, reviewed state via the used-skills protocol, then hand off to SDD execution. Ships `workflows/update-skills.dwf.ts` — a ZCode dynamic workflow that syncs its skill families (samber-cc golang, impeccable, ponytail, hallmark) from their upstream git repos |
| `mobile-convergence` | The Android software factory: drive a Flutter/Dart plan from root-caused intent to a CONVERGED, reviewed state via the used-skills protocol, then hand off to SDD execution. Battery: the official 25 flutter/dart skills from [flutter/agent-plugins](https://github.com/flutter/agent-plugins) and [dart-lang/skills](https://github.com/dart-lang/skills) |
| `golang-decompose` | Break a large golang project into SOLID domains sized for independent work: a survey with read-only sub-agents, a domain map for the operator's ruling, a carve with one sub-agent per domain in its own worktree, Dockerfiles generated or updated, end-to-end parity with the original proven by a side-by-side Docker run, cleanup, one README per section, and a new major tag — tracked in a ledger, with hooks that keep a carve resumable and un-shippable until done |
| `golang-compose` | Scaffold a new golang project from an approved implementation plan — or from an idea, through brainstorming — in the shape `golang-decompose` carves toward: domains with model, repository, service and handler layers, role interfaces, stubs, wiring, a test per package, the repo files and the doc set, written by the coordinator with `golang-how-to` and `golang-code-style` — tracked in a ledger, with hooks that keep a scaffold resumable and un-shippable until done |

### Factory modes and vendored batteries

The sccgo plugin ships three skills: `$sccgo` (full — every samber-cc golang skill is seeded
into USED_SKILLS.json; each seeded skill's own run reports its fit), `$sccgo-partial`
(the samber/* core runs always; the rest join as the plan's surfaces demand), and
`$sccgo-lite` (five review skills seeded always — golang-samber-do, golang-samber-oops,
golang-samber-ro, golang-concurrency, golang-database — a small plan converges in ~5 runs).
Claude Code qualifies with `:` (`sccgo:sccgo`, `sccgo:sccgo-partial`, `sccgo:sccgo-lite`);
ZCode flattens with `-`.

The mobile-convergence plugin ships the same pair for Android: `$mobile-convergence`
(full — all 25 official flutter/dart skills seeded) and `$mobile-convergence-partial`
(the flutter/* core runs always; the dart/* skills join as the plan's surfaces demand) —
`mobile-convergence:mobile-convergence` and `mobile-convergence:mobile-convergence-partial`
in Claude Code; `-` in ZCode.

The batteries' upstream repos are vendored as git submodules (`plugins/sccgo/vendor/`,
`plugins/mobile-convergence/vendor/`) — provenance reference only, not installed as plugin
skills; clone with `--recurse-submodules`. A weekly workflow
(`.github/workflows/update-3p-skills.yml`) bumps the submodule pins to upstream tips and
patch-bumps the moved plugin's version.

## Install

### Claude Code

```
/plugin marketplace add ConsulTent/ai-skills
/plugin install ai-skills@consultent-ai-skills
/plugin install sccgo@consultent-ai-skills
/plugin install mobile-convergence@consultent-ai-skills
/plugin install golang-project-restructuring@consultent-ai-skills
```

### ZCode

Settings → Plugin Management → Discover → **+** → paste
`https://github.com/ConsulTent/ai-skills` → add the marketplace → install **ai-skills**,
**sccgo**, **mobile-convergence** and/or **golang-project-restructuring**.

### Generic agents

Copy `plugins/ai-skills/skills/*`, `plugins/sccgo/skills/*`,
`plugins/mobile-convergence/skills/*` and/or
`plugins/golang-project-restructuring/skills/*` into your agent's
skills directory (for example `~/.agents/skills/`). Each skill is a folder with a
`SKILL.md` and optional `references/` — no runtime or manifests required.

### npx skills (any agent)

```
npx skills add ConsulTent/ai-skills -s homebrew-publishing -s evolutionary-database-design -s sirivision-config -g -a <agent> -y
```

The [skills CLI](https://github.com/vercel-labs/skills) indexes the repo's first `skills/`
directory, which covers `homebrew-publishing`, `evolutionary-database-design` and
`sirivision-config` — keep a `-s` for each one you want, or use `-s '*'` for all three.
`sccgo` sits one plugin deeper than the scan reaches — add it from a local clone:

```
git clone https://github.com/ConsulTent/ai-skills && npx skills add ./ai-skills/plugins/sccgo/skills/sccgo -g -a <agent> -y
```

Pick your agent(s) with `-a` (`zcode`, `claude-code`, …); drop `-g` to install project-local.

## Contributing

Skills must be generic: no project-specific paths, credentials, or environment
assumptions — placeholder names (`OWNER/REPO`) and portable commands only.

## License

[MIT](LICENSE) — Copyright (c) 2026 ConsulTent Pte. Ltd.
