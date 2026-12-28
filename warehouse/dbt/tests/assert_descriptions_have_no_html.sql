-- Fails if cleaning left tags or escaped tags in a description.
select posting_key
from {{ ref('job_postings') }}
where regexp_contains(description, r'</?(p|div|li|ul|strong|span)\b|&(lt|gt|amp|nbsp|mdash|ndash);')
