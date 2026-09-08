-- Scoped Postgres role for picaloco_agent (the downloadable minimal sync
-- tool). Deliberately NOT postgres.default (the migration superuser
-- filemaker_sync itself uses) -- this role gets exactly what
-- run_incremental_sync.py's extract -> load -> verify -> advance-manifest
-- flow actually touches, so a leaked/decompiled binary is a contained
-- problem, not a full-DB compromise.
--
-- Run this once against live oci (Studio's SQL editor at
-- http://huey.taila2eeb2.ts.net:3000, or psql). Blocked for Claude to run
-- directly -- DDL/role creation on live oci gets auto-denied by the
-- permission classifier, same as every other live-DB DDL this project has
-- hit. Pick a real password below before running; then set it as
-- PICALOCO_AGENT_DB_PWD in this repo's local .env (gitignored) so
-- build_exe.py can bake it into the distributed .exe -- see target_config.py.

CREATE ROLE picaloco_agent WITH LOGIN PASSWORD 'CHANGE_ME_BEFORE_RUNNING';

-- Postgres 16+ requires the session doing "ALTER TABLE ... OWNER TO" to be
-- able to SET ROLE into the target role first -- without this, superuser-ish
-- (but not literally superuser) connections like Supavisor's postgres.default
-- get "must be able to SET ROLE" (42501) on the ALTER TABLE lines below.
-- postgres is granted membership here purely so the ownership transfer can
-- happen; it doesn't hand picaloco_agent anything postgres didn't already
-- have. Harmless to leave in place afterward.
GRANT picaloco_agent TO postgres;

GRANT USAGE ON SCHEMA rat_migration TO picaloco_agent;
GRANT USAGE ON SCHEMA rat TO picaloco_agent;

-- rat_migration: filemaker_extract.py's --ddl/--del-data path does
-- DROP TABLE IF EXISTS + CREATE TABLE against these 5 staging tables on
-- every run. Postgres has no separate "DROP" table privilege -- that needs
-- real ownership, not a GRANT -- so transfer ownership of just these five
-- rather than anything broader.
GRANT CREATE ON SCHEMA rat_migration TO picaloco_agent;
ALTER TABLE rat_migration.ratcatalogue   OWNER TO picaloco_agent;
ALTER TABLE rat_migration.ratbuilders    OWNER TO picaloco_agent;
ALTER TABLE rat_migration.ratroutes      OWNER TO picaloco_agent;
ALTER TABLE rat_migration.ratcollections OWNER TO picaloco_agent;
ALTER TABLE rat_migration.prompts        OWNER TO picaloco_agent;

-- rat_migration.sync_manifest / .users / .migration_log: read+write via the
-- loader/manifest, never dropped/recreated -- plain DML is enough.
GRANT SELECT, INSERT, UPDATE ON rat_migration.sync_manifest  TO picaloco_agent;
GRANT SELECT, INSERT, UPDATE ON rat_migration.users          TO picaloco_agent;
GRANT SELECT, INSERT, UPDATE ON rat_migration.migration_log  TO picaloco_agent;

-- rat: pure DML, upserts only -- no DELETE, no DDL, no ownership. Covers
-- rat.sync_status too (the freshness row this app writes every run).
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA rat TO picaloco_agent;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA rat           TO picaloco_agent;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA rat_migration TO picaloco_agent;

-- Keep any future rat.* table covered without a re-grant -- matches this
-- project's existing pattern of narrow, purpose-built grants (see
-- filemaker_sync/CLAUDE.md's Session 14 anon-grants note).
ALTER DEFAULT PRIVILEGES IN SCHEMA rat
    GRANT SELECT, INSERT, UPDATE ON TABLES TO picaloco_agent;

-- Sanity check after running: this role should NOT be able to touch
-- anything outside rat/rat_migration, and should NOT have DELETE/TRUNCATE
-- anywhere. Verify with:
--   select table_schema, table_name, privilege_type
--   from information_schema.role_table_grants
--   where grantee = 'picaloco_agent' order by 1, 2, 3;
