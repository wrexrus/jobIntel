-- Called only inside the setup transactions.
CREATE ROLE jobintel_api LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
    NOINHERIT NOREPLICATION NOBYPASSRLS;
GRANT CONNECT ON DATABASE jobintel TO jobintel_api;
GRANT USAGE ON SCHEMA analytics TO jobintel_api;
GRANT SELECT ON analytics.mart_market_overview, analytics.mart_skill_demand,
    analytics.mart_skill_combinations, analytics.mart_company_hiring,
    analytics.mart_location_demand, analytics.mart_job_trends,
    analytics.mart_job_search TO jobintel_api;
