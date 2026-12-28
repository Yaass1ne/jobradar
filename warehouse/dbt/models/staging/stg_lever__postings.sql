select
  source,
  company,
  posting_id,
  title,
  url,
  ingest_date,
  timestamp_millis(cast(json_value(payload, '$.createdAt') as int64)) as published_at,
  json_value(payload, '$.categories.department') as department,
  json_value(payload, '$.categories.commitment') as employment_type,
  lower(json_value(payload, '$.workplaceType')) as workplace_type,
  array_to_string(
    array_concat(
      coalesce(json_value_array(payload, '$.categories.allLocations'), []),
      [json_value(payload, '$.categories.location')]
    ),
    '; '
  ) as location_text,
  -- Lever splits a post into an intro, titled lists (the requirements) and a closing part.
  array_to_string(
    array_concat(
      [json_value(payload, '$.descriptionPlain')],
      array(
        select concat(
          coalesce(json_value(section, '$.text'), ''),
          '\n',
          {{ html_to_text("coalesce(json_value(section, '$.content'), '')") }}
        )
        from unnest(json_query_array(payload, '$.lists')) as section with offset as position
        order by position
      ),
      [json_value(payload, '$.additionalPlain')]
    ),
    '\n\n'
  ) as description,
  cast(null as string) as salary_text
from {{ source('raw', 'job_postings') }}
where source = 'lever'
