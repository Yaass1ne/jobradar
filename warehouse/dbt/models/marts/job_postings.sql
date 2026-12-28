with history as (
  select
    source,
    company,
    posting_id,
    min(ingest_date) as first_seen_date,
    max(ingest_date) as last_seen_date
  from {{ ref('stg_postings') }}
  group by source, company, posting_id
),

latest as (
  select
    postings.*,
    history.first_seen_date,
    history.last_seen_date,
    history.last_seen_date
      = max(history.last_seen_date) over (partition by postings.source) as is_active,
    -- Lower case, no accents, and without US codes such as "US-CA-Dublin".
    regexp_replace(
      regexp_replace(normalize(lower(postings.location_text), NFD), r'\pM', ''),
      r'\bus-[a-z]{2}-[a-z ]+', 'united states'
    ) as clean_location
  from {{ ref('stg_postings') }} as postings
  inner join history
    on postings.source = history.source
    and postings.company = history.company
    and postings.posting_id = history.posting_id
    and postings.ingest_date = history.last_seen_date
),

-- Which European places does each location text mention?
regions as (
  select
    latest.source,
    latest.company,
    latest.posting_id,
    string_agg(distinct locations.country_code, ',' order by locations.country_code)
      as country_codes,
    logical_or(locations.region = 'eu') as in_eu,
    logical_or(locations.region = 'other_europe') as in_other_europe
  from latest
  cross join {{ ref('locations') }} as locations
  where regexp_contains(latest.clean_location, concat(r'\b', locations.pattern, r'\b'))
  group by latest.source, latest.company, latest.posting_id
),

classified as (
  select
    latest.*,
    regions.country_codes,
    case
      when regions.in_eu then 'eu'
      when regexp_contains(latest.clean_location, r'\b(worldwide|global)\b')
        or regexp_contains(latest.clean_location, r'^[\s;,]*remote[\s;,]*$') then 'remote_global'
      when regions.in_other_europe then 'other_europe'
      else 'rest_of_world'
    end as region
  from latest
  left join regions
    on latest.source = regions.source
    and latest.company = regions.company
    and latest.posting_id = regions.posting_id
)

select
  to_hex(md5(concat(source, '|', company, '|', posting_id))) as posting_key,
  source,
  company,
  posting_id,
  title,
  url,
  department,
  employment_type,
  workplace_type,
  location_text,
  country_codes,
  region,
  region in ('eu', 'remote_global') as is_in_scope,
  salary_text,
  description,
  published_at,
  first_seen_date,
  last_seen_date,
  is_active
from classified
