# Database Refactoring Catalog

From Ambler & Sadalage, *Refactoring Databases* (2006), catalog at
agiledata.org and databaserefactoring.com. A **refactoring** preserves both
behavioural and informational semantics. A **transformation** (last section)
changes semantics by adding something.

Every refactoring is applied across three dimensions together: schema, data,
access code. Destructive ones (rename, drop, split, merge, NOT NULL) need a
transition period; see `patterns.md`.

## Structural refactorings (change table structure)

| Refactoring | What it does | Destructive? |
|---|---|---|
| Drop Column | Remove a column no longer needed | yes |
| Drop Table | Remove an unused table | yes |
| Drop View | Remove an unused view | yes |
| Introduce Calculated Column | Add a column derived from other data | no |
| Introduce Surrogate Key | Replace a natural (often composite) key with a system-generated ID to reduce coupling and stabilise joins | yes |
| Merge Columns | Combine several columns into one | yes |
| Merge Tables | Combine several tables into one | yes |
| Move Column | Move a column to another table (normalise/denormalise) | yes |
| Rename Column | Improve naming; canonical worked example in `patterns.md` | yes |
| Rename Table | Rename a table, usually with a transition view under the old name | yes |
| Rename View | Rename a view | yes |
| Replace LOB With Table | Replace a large-object column holding structured data with a table | yes |
| Replace Column | Replace one column with another (e.g. type change) via transition period | yes |
| Replace One-to-Many With Associative Table | Introduce a join table | yes |
| Replace Surrogate Key With Natural Key | Inverse of Introduce Surrogate Key | yes |
| Split Column | Split an overloaded column into several (e.g. inventory code -> location_code, batch_number, serial_number) | yes |
| Split Table | Split one table into several | yes |

## Referential integrity refactorings

| Refactoring | What it does |
|---|---|
| Add Foreign Key Constraint | Enforce a reference between tables |
| Add Trigger for Calculated Column | Keep a calculated column current via trigger |
| Drop Foreign Key Constraint | Remove a FK constraint (e.g. enforce in app) |
| Introduce Cascading Delete | Automatically delete dependent rows |
| Introduce Hard Delete | Physically remove rows |
| Introduce Soft Delete | Mark rows deleted with a flag instead of removing |
| Introduce Trigger for History | Capture change history via trigger |

## Architectural refactorings (how external programs interact)

| Refactoring | What it does |
|---|---|
| Add CRUD Methods | Add create/read/update/delete stored procedures |
| Add Mirror Table | Maintain a copy for performance or availability |
| Add Read Method | Add a read/query method |
| Encapsulate Table With View | Access a table only through a view |
| Introduce Calculation Method | Add a method returning a calculated value |
| Introduce Index | Add an index for performance |
| Introduce Read Only Table | A read-only replica or table |
| Migrate Method From Database | Move logic out of the database |
| Migrate Method To Database | Move logic into the database |
| Replace Method(s) With View | Swap stored methods for a view |
| Replace View With Method(s) | Swap a view for stored methods |
| Use Official Data Source | Point at the authoritative source for data |

## Method refactorings (stored procedures, functions, triggers)

Mirror the code-refactoring catalog: Add Parameter; Consolidate Conditional
Expression; Decompose Conditional; Extract Method; Introduce Variable;
Parameterize Methods; Remove Control Flag; Remove Middleman; Remove
Parameter; Rename Method; Reorder Parameters; Replace Literal With Table
Lookup; Replace Nested Expression With Guard Clauses; Replace Parameter With
Specific Methods; Split Temporary Variable; Substitute Algorithm.

## Non-refactoring transformations (change semantics)

Insert Data; Introduce New Column; Introduce New Table; Introduce View;
Update Data. These add elements and can usually ship in a single migration
without touching all access code (an unused column is simply unused).

## Special cases

- **Make Column Non Nullable**: assign a default to existing NULL rows first,
  then either set a column default or update the application to always
  supply a value, then add the constraint.
- **Split Table / Rename Table**: destructive; always via transition view or
  sync triggers.

## Ambler's refactoring lifecycle (per sandbox)

Development sandbox -> integration sandbox(es) -> production. Inside a
sandbox:

1. Verify a refactoring is required.
2. Choose the refactoring by name.
3. Deprecate the original schema (assign a removal date).
4. Write unit tests.
5. Modify the schema.
6. Migrate the source data.
7. Update external access programs.
8. Update data-migration scripts.
9. Run regression tests.
10. Announce the refactoring.
11. Version-control the work.

Transition period follows the "3 C" pattern: **Coordinate** (get it into the
org change process), **Collaborate** (coupled teams change their code),
**Conclude** (remove original schema and scaffolding).
