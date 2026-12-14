# Evolutionary Design for NoSQL

## The implicit schema

"Schemaless" only means the store does not validate shape at write time
(schema-on-read). The schema still exists, implied by every piece of code
that reads the data. It must be managed with the same discipline as a
relational schema: migrations in the repo, applied through the pipeline,
tracked in a metadata table or collection.

What NoSQL adds: because the store does not enforce one shape, you can keep
**multiple read strategies** for different document versions alive at once.

## Versioning documents

**Schema Versioning Pattern** (MongoDB terminology): put a `schemaVersion`
field on every document. Differently shaped documents coexist in one
collection; the application normalises each one on read based on its
version. Use when downtime is not an option, when updating every document
would take hours to weeks, or when full convergence is not required.

Do not confuse with the **Document Versioning Pattern**, which keeps
historical revisions of a document (usually in a separate collection) for
audit or compliance.

## Migration strategies (pick by data temperature and cost)

| Strategy | When | Watch out for |
|---|---|---|
| Eager | Small datasets; migrate everything when the new version ships | Read/write cost in cloud-billed stores |
| Lazy / on-read (upgrade-on-read) | Large, mostly cold data. First read transforms and writes back | First-read latency spikes; old shapes live in prod a long time; concurrent writes need idempotent transforms and conditional write-back |
| Upgrade-on-write | Migrate only when a document is updated | Cold documents never converge |
| Predictive / incremental | Proactively migrate at chosen points (e.g. each release) to bound accumulated legacy shapes | Balancing migration cost vs read latency |
| Background / batch | A job walks the collection and updates old documents; combine with `schemaVersion` so reads stay correct meanwhile | Throttling; restartability |
| Dual-write + backfill | Zero-downtime cutover to a new collection or shape; verify with shadow reads, then cut over | Not atomic; needs reconciliation |

All transforms must be **idempotent and restartable**.

## Compatibility rules

- Additive changes only: add a new optional field. Old code ignores unknown
  fields (tolerant reader); new code supplies defaults for missing ones.
- Never rename a field or change its meaning in place. Model it as a new
  field (parallel change) and deprecate the old one.
- Protobuf and Avro enforce this style of weak schema natively.

## Event-sourced systems

Events are immutable and must stay readable for years. From Overeem, Spoor,
Jansen & Brinkkemper, "An Empirical Characterization of Event Sourced Systems
and Their Schema Evolution" (JSS 2021), five tactics, in the order to adopt
them:

1. **Versioned events**: a new version must be convertible from the old
   one. If it is not convertible, it is a new event, not a new version.
2. **Weak schema / tolerant reader**: serialise as JSON/XML and map rather
   than strictly deserialise. Do not rename; do not change semantics.
3. **Upcasting**: middleware between deserialisation and application logic
   that transforms an old event into the newest shape on read or replay
   (Marten stores CLR type + mapped event-type name for this).
4. **In-place transformation**: rewrite events in the store.
5. **Copy-and-transform**: copy the stream, transforming as you go.

Start with 1 and 2; add 3 as drift accumulates; reserve 4 and 5 for cases
where replay cost becomes unacceptable.

## Cassandra

- Changes should be additive only. `ALTER TABLE` can add or drop columns and
  change options.
- Primary key and clustering order are effectively fixed after creation.
  Structural remodelling means creating a new query-optimised table and
  migrating into it.
- Query-driven modelling duplicates the same data across tables; every copy
  must be updated.
- DDL is asynchronous; migration tools must wait for schema agreement. Use
  `IF EXISTS` / `IF NOT EXISTS` for idempotency.

## Tooling

Validated against current repos, registries, and docs on 9 September 2026.
Re-check before adopting; the status column is the part that goes stale.

### MongoDB

| Tool | Status (Sep 2026) | Verified details |
|---|---|---|
| migrate-mongo (Node) | Active. v14.0.7, Node >= 20, MongoDB 4.x-7.x | Commands: `init`, `create`, `up`, `down`, `status`. Versioned migrations only (timestamp-prefixed files); no repeatable migrations. `useFileHash` re-runs a file whose contents changed. Tracks in the `changelog` collection (`changelogCollectionName`) with a `changelog_lock` collection for locking. |
| Flamingock (Java) | Active; the recommended choice for new Java projects | Successor to Mongock by the same authors. Targets MongoDB, DynamoDB, Couchbase and other systems ("Change-as-Code"), with audit and rollback. Existing Mongock ChangeUnits migrate by adding one dependency and one annotation. |
| Mongock (Java) | **Deprecated.** Maintenance mode, end-of-life end of 2026, critical bug and security fixes only | v5. Pessimistic distributed lock persisted in the database so one node runs migrations; rollback/undo via CLI. Supports MongoDB, CosmosDB, DocumentDB, Couchbase, DynamoDB. Repo now lives at `flamingock/mongock-legacy`. Do not start new work on it. |
| Liquibase MongoDB extension | Active. v5.0.4 (Aug 2026); versions track Liquibase core | Same changelog model as relational Liquibase: tracking collections `DATABASECHANGELOG` and `DATABASECHANGELOGLOCK`. Changesets map to Java-driver operations (create/drop collection, indexes, insert, `runCommand`, `adminCommand`). Licence is FSL-1.1-ALv2, not Apache. |
| mongoengine-migrate (Python) | **Alpha, stale.** v0.0.3 (May 2022), "Development Status :: 3 - Alpha", README warns to back up data first | Django-style `makemigrations` / `migrate` for MongoEngine document classes. Treat as experimental. |
| mongo-migration-stream (Kotlin, Allegro) | Active | A **data-move** tool, not a schema-migration tool: mongodump/mongorestore plus change events to keep source and destination in sync for a zero-downtime cluster cutover. Source must be a replica set or sharded cluster, MongoDB 3.6+. |

MongoDB's own Schema Versioning pattern article uses the field name
`schema_version`; `schemaVersion` is equally common. Pick one per codebase.

### Cassandra

| Tool | Status (Sep 2026) | Verified details |
|---|---|---|
| patka/cassandra-migration (Java) | Maintained in the author's spare time. v2.6.0_v4; DataStax driver 4 and 5 (driver 3 dropped end of 2021) | Tracks applied versions in `schema_migration` (prefixable, e.g. `myApp_schema_migration`). Blocks until schema agreement or `maxSchemaAgreementWaitSeconds`. Docs recommend `IF EXISTS` / `IF NOT EXISTS` so scripts are re-runnable. |
| cassandra-migrate (Python, Cobliteam) | **Stale.** v0.3.4 (Sep 2021), no release since | YAML config (keyspace, replication profiles, migrations path). Locks concurrent runs with lightweight transactions (CAS). Stores content, checksum, date and state of every migration in `database_migrations`. |
| cstar-migrate (Python) | Fork of cassandra-migrate. v1.0.0rc2 (Aug 2023) | Same design; slightly newer but still a release candidate. |
| smartcat cassandra-migration-tool-java | **Unmaintained.** Last commit December 2016 | Tracks in a `schema_version` table (not `schema_migration`). Historical reference only. |

Cassandra DDL propagates asynchronously; the driver waits for schema
agreement with a default timeout of 10 seconds and warns if it is not
reached. Any tool you write yourself must do the same wait.

CI/CD is the same shape as relational (migrations in version control, applied
automatically, tracked in metadata) with more weight on application-level
compatibility, lazy or background migration instead of one blocking DDL, and
idempotent restartable transforms.
