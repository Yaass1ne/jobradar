select
  source,
  company,
  posting_id,
  title,
  url,
  ingest_date,
  timestamp(json_value(payload, '$.first_published')) as published_at,
  json_value(payload, '$.departments[0].name') as department,
  cast(null as string) as employment_type,
  -- Greenhouse has no workplace field, so "remote" is only known when the location says it.
  if(
    regexp_contains(lower(json_value(payload, '$.location.name')), r'remote|home based'),
    'remote', null
  ) as workplace_type,
  json_value(payload, '$.location.name') as location_text,
  -- The API returns HTML that is itself escaped: decode it once to get HTML, then clean that.
  {{ html_to_text(decode_entities("json_value(payload, '$.content')")) }} as description,
  cast(null as string) as salary_text
from {{ source('raw', 'job_postings') }}
where source = 'greenhouse'
