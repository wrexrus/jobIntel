-- Read-only. Run via setup.sql or directly as jobintel_user in jobintel.
\set ON_ERROR_STOP on
\x on
SELECT current_database() AS database_name, current_user AS login,
       pg_get_userbyid(d.datdba) AS database_owner,
       pg_get_userbyid(n.nspowner) AS schema_owner,
       r.rolcanlogin AS can_login, r.rolsuper AS superuser,
       r.rolcreatedb AS create_database, r.rolcreaterole AS manage_roles,
       r.rolreplication AS replication, r.rolbypassrls AS bypass_rls,
       has_database_privilege(d.oid, 'CONNECT') AS db_connect,
       has_database_privilege(d.oid, 'CREATE') AS db_create,
       has_database_privilege(d.oid, 'TEMP') AS db_temp,
       has_database_privilege(d.oid, 'CONNECT WITH GRANT OPTION') AS grant_connect,
       has_schema_privilege(n.oid, 'USAGE') AS ingestion_usage,
       has_schema_privilege(n.oid, 'CREATE') AS ingestion_create,
       has_schema_privilege(n.oid, 'USAGE WITH GRANT OPTION') AS grant_usage,
       has_schema_privilege('public', 'CREATE') AS public_create,
       NOT EXISTS (SELECT FROM aclexplode(d.datacl) a WHERE a.grantee = 0)
           AS public_database_grants_removed,
       (SELECT count(*) FROM pg_tables WHERE schemaname = 'ingestion') AS ingestion_tables
FROM pg_database d, pg_namespace n, pg_roles r
WHERE d.datname = current_database() AND n.nspname = 'ingestion' AND r.rolname = current_user;
