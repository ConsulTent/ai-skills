---
name: evolutionary-database-design
description: Design, review, and write database schema and data changes the evolutionary way (Sadalage/Fowler/Ambler). Use whenever the task touches a schema, migration, ALTER TABLE, column rename/split/move, data backfill, zero-downtime deploy, shared database, NoSQL document versioning (schemaVersion), event upcasting, or a migration tool (Flyway, Liquibase, ActiveRecord, Django, Alembic, Prisma, migrate-mongo, Mongock, Flamingock, cassandra-migrate). Also use when asked to "refactor the database", "add a migration", "rename a column safely", or "make this change backward compatible".
---

# Evolutionary Database Design

Treat the database as evolvable code: every schema or data change is a small,
version-controlled migration applied automatically through CI, and any change
that could break a live consumer is done as expand -> migrate -> contract.

Source: Sadalage & Fowler, *Evolutionary Database Design* (martinfowler.com,
2016); Ambler & Sadalage, *Refactoring Databases* (2006) and the catalog at
agiledata.org / databaserefactoring.com. Full source list in
`references/sources.md`.

## When this skill applies

- Adding, renaming, splitting, merging, moving, or dropping a column or table.
- Writing or reviewing a migration file for any tool.
- Backfilling or transforming production data.
- Changing a document/event shape in MongoDB, Cassandra, DynamoDB, or an
  event store.
- Planning a zero-downtime or multi-version (canary, rolling) deploy that
  touches storage.

## Non-negotiable rules

1. **Every change is a migration.** Never edit a schema by hand or run ad-hoc
   DDL/DML against a shared or production database. The migration file is the
   first-class artifact and lives in the same repo as the app code.
2. **One small change per migration.** If a change does two things, split it.
   Small migrations compose; large ones hide errors.
3. **A refactoring spans three dimensions at once:** schema change + data
   migration + access-code change. Do not ship one without the others.
4. **Never remove something until nothing depends on it. Never force
   adoption of something that does not yet exist.** This is expand-contract.
5. **Applied migrations are immutable.** Fix a bad migration with a new one.
   Flyway/Liquibase checksum applied files and will refuse a modified one.
6. **Schedule the contract step when you open the expand step.** Leave a
   removal date on the deprecated structure (comment, ticket, or follow-up
   migration file). An expand with no planned contract is tech debt.

## Workflow for a schema change

1. **Classify the change.** Additive and non-destructive (new nullable
   column, new table, new index) can ship in one migration. Destructive
   (rename, drop, type change, NOT NULL, split/merge table) must use the
   expand-contract sequence below.
2. **Find the refactoring by name** in `references/catalog.md` and follow
   its mechanics. Say the name in the PR ("Rename Column", "Introduce
   Surrogate Key") so reviewers know the recipe.
3. **Write the migration** with the project's tool. Check numbering with
   `scripts/next_migration.py` (see below) before naming the file.
4. **Update access code** in the data-source layer in the same commit.
5. **Add or update a test** that proves behaviour and data semantics are
   preserved. Database refactoring without a regression test is unsafe.
6. **Run the migration from scratch** on a throw-away database (the
   "phoenix" environment) before pushing: drop, rebuild, migrate, seed, test.

### Expand-contract for a destructive change

| Phase | What ships | Compatible with |
|---|---|---|
| Expand | Add new column/table/index; keep old. Optional sync trigger or view so both shapes stay consistent. | old code and new code |
| Migrate | Backfill in batches. Dual-write old + new. Shadow-read to compare. Cut reads over to new. | old code and new code |
| Contract | Drop old structure, triggers, views, scaffolding. Separate migration, after the transition period. | new code only |

Worked example (Rename Column, the canonical case) is in
`references/patterns.md`. Read it before doing any rename, split, or move.

## Helper: allocate the next migration number

`scripts/next_migration.py` scans a migrations directory, reports the highest
sequence number, flags duplicate numbers (two developers both took `0008`),
and prints the next filename. Run it from the repo:

```bash
python3 scripts/next_migration.py db/migrations "add_insurance_value_to_equipment_type"
```

It understands `0007_name.sql`, `V7__name.sql` (Flyway), and
`20260909120000_name.rb` (timestamp) styles. Non-zero exit on duplicates, so
it can run in CI.

## NoSQL is not exempt

"Schemaless" stores have an implicit schema in the reading code. Version it:

- Put a `schemaVersion` field on every document/event.
- Additive changes only; never rename or change the meaning of a field in
  place. Model it as a new field or a new event type.
- Migrate lazily on read (write back the upgraded shape), in the background,
  or dual-write + backfill for a cutover. Every transform must be idempotent
  and restartable.
- Event-sourced systems: versioned events + tolerant reader first, upcasters
  as drift accumulates.
- Cassandra: primary key and clustering order are fixed. Remodel by creating
  a new table and migrating.

Details and tool names in `references/nosql.md`.

## Review checklist (use when reviewing someone else's migration)

- [ ] One logical change; file name says what it does.
- [ ] Sequence number unique and higher than every applied one.
- [ ] Destructive change uses expand-contract, not an in-place ALTER.
- [ ] Data backfill is batched and idempotent (safe to re-run).
- [ ] Access code updated in the same change.
- [ ] Test covers the new shape and, during transition, the old one.
- [ ] Old structure has a removal date and a follow-up contract migration.
- [ ] Large table on MySQL/Postgres: checked `ALGORITHM=INSTANT` /
      `CREATE INDEX CONCURRENTLY` first; otherwise gh-ost or
      pt-online-schema-change.
- [ ] Shared database: consumer-driven contract tests still pass.

## References

- `references/catalog.md` - the named refactorings, grouped by category.
- `references/patterns.md` - expand-contract, transition period, sync
  triggers, dual-write/backfill, Rename Column worked example.
- `references/nosql.md` - document versioning, migration strategies, event
  upcasting, Cassandra rules.
- `references/tooling.md` - migration tools, their history tables, online
  schema-change tools, testing tools.
- `references/sources.md` - primary sources, caveats, validation sources.
