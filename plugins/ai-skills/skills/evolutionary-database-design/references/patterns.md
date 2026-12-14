# Change Patterns: Expand-Contract, Transition Period, Live Data

## Parallel Change (expand and contract)

Named by Danilo Sato; Fowler's bliki "ParallelChange" (2011/2014). Breaks a
backward-incompatible change into three phases so old and new code can run
against the same database at once.

| Phase | Action | Rule |
|---|---|---|
| Expand | Add the new structure. Do not remove the old. Both shapes coexist. Adding a nullable column is backward compatible and needs no app change. | Never force adoption of something that does not yet exist. |
| Migrate | Backfill existing data into the new shape. Update app code to dual-write both shapes, then read from the new one. | Keep both shapes consistent; sync triggers or app-level dual writes. |
| Contract | Remove the old shape once nothing depends on it. Separate migration. | Never remove something until nothing depends on it. |

The contract step is not optional. Schedule it (follow-up migration, ticket,
or removal date) when you open the expand change. Otherwise the database
accumulates dead columns and scaffolding.

## Transition (deprecation) period

For shared databases or any consumer you do not control. The database
supports both the old and new access pattern simultaneously so consumers
migrate at their own pace. Can last months or years.

Enabling techniques:

- **Views**: rename table `customer` -> `client`, then `CREATE VIEW customer
  AS SELECT ... FROM client` so old code keeps working.
- **Synchronisation triggers**: keep old and new columns in step on every
  INSERT/UPDATE. Ambler calls these *database scaffolding code*. They get the
  same removal date as the deprecated column.
- **Removal date**: mark the deprecated structure (e.g. `COMMENT ON COLUMN
  ... 'drop after 2026-12-31'`). When it expires, drop the original schema
  and all scaffolding, then retest.

Track two logs:

- **Database change log**: changes that run now (add column, add trigger).
- **Update log**: changes that run after the transition period (drop old
  column, drop trigger).

## Worked example: Rename Column

`Customer.FName` -> `Customer.FirstName`. Canonical mechanics from
agiledata.org.

```sql
-- 1. Expand: introduce the new column
ALTER TABLE Customer ADD FirstName VARCHAR(40);

-- 2. Scaffolding: sync trigger copying both directions on every row change
--    (syntax varies; shown for illustration)
CREATE TRIGGER SynchronizeFirstName
BEFORE INSERT OR UPDATE ON Customer
FOR EACH ROW
BEGIN
  IF NEW.FirstName IS NULL THEN SET NEW.FirstName = NEW.FName; END IF;
  IF NEW.FName IS NULL THEN SET NEW.FName = NEW.FirstName; END IF;
END;

-- 3. Migrate existing data
UPDATE Customer SET FirstName = FName WHERE FirstName IS NULL;
```

4. Update access programs to reference `FirstName`.
5. Recursively rename foreign-key copies elsewhere for consistency
   (e.g. `Account.CustomerNumber` -> `Account.CustomerID`).
6. **Contract**, after the transition period, in a separate migration:

```sql
DROP TRIGGER SynchronizeFirstName;
ALTER TABLE Customer DROP COLUMN FName;
```

## Migrating live production data (zero downtime)

Fowler & Sadalage's article only states that keeping the app live during a
migration "is possible". The playbook below is industry practice (Stripe,
Mercari, LaunchDarkly, GitHub, Percona), not from the primary source.

1. **Expand**: add the new column/table.
2. **Dual-write**: app writes to old and new on every change.
3. **Backfill**: a batched job populates historical rows. Run it during the
   dual-write phase so migrated rows do not go stale. Batches must be
   idempotent and restartable.
4. **Shadow-read**: for the same query, read both shapes and compare; log
   divergence. Dual writes are not atomic, so expect a divergence window
   and run reconciliation.
5. **Cut over** reads to the new shape.
6. **Contract**: stop dual-writing, drop the old structure.

### Large-table ALTERs

Check first whether the engine can do it instantly:

- MySQL 8.0 `ALTER TABLE ... ALGORITHM=INSTANT` for add-nullable-column,
  rename column, change default.
- PostgreSQL: `CREATE INDEX CONCURRENTLY`; adding a nullable column is
  instant.

Otherwise use an online schema-change tool:

- **gh-ost** (GitHub): triggerless, reads the binlog as a fake replica,
  throttleable. Needs row-based binlog.
- **pt-online-schema-change** (Percona): shadow table `_name_new` + AFTER
  triggers mirroring writes, chunked copy, atomic swap. Trigger overhead,
  no stacked triggers, foreign keys complicate it.

## Multiple app versions in production

Canary, rolling, A/B deploys mean several app releases hit one database. The
schema must be compatible with **every live release**, which is exactly what
expand-contract provides. Do not contract until the last old release is gone.

## Shared database (several apps, one schema)

- Extract the database into its own repository consumed by all apps.
- Guard cross-app contracts with automated behaviour tests and
  Consumer-Driven Contracts that fail the build when a dependent app would
  break.
- Channel all DB access through a data-source layer per app so the impact of
  a refactoring is visible and confined.

## Continuous integration for the database

Developer writes migration in a private sandbox -> runs tests locally ->
pulls mainline and rebuilds from scratch -> pushes migration + app code -> CI
applies the migration to its own database copy, runs the tests -> on green,
packages the migration scripts with the app artifacts so the **same scripts**
flow through QA, staging, production.

Rebuild the schema, stored code, reference data, and test data from scratch
in every sandbox except production. Every developer gets their own database
instance (container, VM, or private schema). Integrate at least daily.
