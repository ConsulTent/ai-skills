# Sources

## Primary sources

- Pramod Sadalage & Martin Fowler, "Evolutionary Database Design",
  martinfowler.com, rewritten May 2016.
  https://martinfowler.com/articles/evodb.html
- Scott Ambler & Pramod Sadalage, *Refactoring Databases: Evolutionary
  Database Design*, Addison-Wesley, 2006.
- Refactoring catalog: https://www.agiledata.org/essays/databaseRefactoringCatalog.html
  (mirrored at databaserefactoring.com)
- Martin Fowler, "ParallelChange" bliki (Danilo Sato, 2011; expanded 2014).
  https://martinfowler.com/bliki/ParallelChange.html
- Sadalage & Fowler, *NoSQL Distilled*, 2012.
- Michiel Overeem, Marten Spoor, Slinger Jansen, Sjaak Brinkkemper, "An
  Empirical Characterization of Event Sourced Systems and Their Schema
  Evolution: Lessons from Industry", Journal of Systems and Software, 2021.
- Greg Young, *Versioning in an Event Sourced System*.

## Caveats

- Zero-downtime live migration mechanics (dual-write, backfill, shadow
  reads) come from practitioner sources (Stripe, Mercari, LaunchDarkly,
  GitHub, Percona), not the martinfowler.com article.
- Dual writes are not atomic; production use needs reconciliation.
- The online catalog gives full mechanics for only some refactorings
  (Rename Column); others are one-liners with details in the book.
- NoSQL tool details in `nosql.md` were validated against current repos,
  npm/PyPI registries, and vendor docs on 9 September 2026. Corrections made
  at that time: migrate-mongo has no repeatable migrations; Mongock is
  deprecated (EOL end of 2026) in favour of Flamingock; mongoengine-migrate
  is alpha and stale; cassandra-migrate has had no release since 2021; the
  smartcat Cassandra tool is unmaintained since 2016 and uses a
  `schema_version` table. Re-validate before adopting.
- The NoSQL taxonomy blends academic (Scherzinger, Stoerl) and vendor
  sources, and terminology varies ("upgrade-on-read" ~ "lazy migration" ~
  "incremental migration").

## Validation sources (9 September 2026)

- https://github.com/seppevs/migrate-mongo and
  https://registry.npmjs.org/migrate-mongo/latest
- https://docs.mongock.io/ , https://github.com/flamingock/mongock-legacy ,
  https://flamingock.io/blog/sunsetting-mongock/ ,
  https://docs.flamingock.io/resources/coming-from-mongock
- https://github.com/liquibase/liquibase-mongodb (releases page) and
  https://contribute.liquibase.com/extensions-integrations/directory/database-tutorials/mongodb/
- https://pypi.org/pypi/mongoengine-migrate/json
- https://github.com/allegro/mongo-migration-stream
- https://github.com/Cobliteam/cassandra-migrate ,
  https://pypi.org/pypi/cassandra-migrate/json ,
  https://pypi.org/pypi/cstar-migrate/json
- https://github.com/patka/cassandra-migration
- https://github.com/smartcat-labs/cassandra-migration-tool-java/commits/develop
- https://www.mongodb.com/blog/post/building-with-patterns-the-schema-versioning-pattern
- https://cassandra.apache.org/doc/latest/cassandra/reference/cql-commands/alter-table.html
