-- All sources stacked: they share the same columns, in the same order.
select * from {{ ref('stg_ashby__postings') }}
union all
select * from {{ ref('stg_greenhouse__postings') }}
union all
select * from {{ ref('stg_lever__postings') }}
