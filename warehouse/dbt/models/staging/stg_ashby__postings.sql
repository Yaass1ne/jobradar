select
  source,
  company,
  posting_id,
  title,
  url,
  ingest_date,
  timestamp(json_value(payload, '$.publishedAt')) as published_at,
  json_value(payload, '$.department') as department,
  json_value(payload, '$.employmentType') as employment_type,
  lower(json_value(payload, '$.workplaceType')) as workplace_type,
  -- Main location plus every secondary one, each with its country.
  array_to_string(
    array_concat(
      [
        json_value(payload, '$.location'),
        json_value(payload, '$.address.postalAddress.addressCountry')
      ],
      array(
        select concat(
          coalesce(json_value(place, '$.location'), ''),
          ', ',
          coalesce(json_value(place, '$.address.postalAddress.addressCountry'), '')
        )
        from unnest(json_query_array(payload, '$.secondaryLocations')) as place
      )
    ),
    '; '
  ) as location_text,
  json_value(payload, '$.descriptionPlain') as description,
  json_value(payload, '$.compensation.scrapeableCompensationSalarySummary') as salary_text
from {{ source('raw', 'job_postings') }}
where source = 'ashby'
