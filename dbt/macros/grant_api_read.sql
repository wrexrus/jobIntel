{% macro grant_api_read() %}
    {# Keep fresh installations buildable before the API role is provisioned. #}
    {% set approved = [
        'mart_market_overview', 'mart_skill_demand', 'mart_skill_combinations',
        'mart_company_hiring', 'mart_location_demand', 'mart_job_trends',
        'mart_job_search'
    ] %}
    {% if this.schema == 'analytics' and this.identifier in approved %}
        do $grant$
        begin
            if to_regrole('jobintel_api') is not null then
                grant select on {{ this }} to jobintel_api;
            end if;
        end $grant$
    {% endif %}
{% endmacro %}
