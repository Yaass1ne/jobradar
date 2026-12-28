{#- Turn HTML into readable text: line breaks for blocks, drop other tags, decode entities. -#}
{% macro html_to_text(html) -%}
trim(regexp_replace(
  {{ decode_entities(
    "regexp_replace(regexp_replace(" ~ html ~ ", r'(?i)<br\\s*/?>|</(p|div|li|h[1-6]|ul|ol)>', '\\n'), r'<[^>]*>', '')"
  ) }},
  r'\n\s*\n+', '\n\n'
))
{%- endmacro %}

{#- &amp; goes last, so that "&amp;lt;" becomes "&lt;" and not "<". -#}
{% macro decode_entities(text) -%}
replace(replace(replace(replace(replace(replace(replace(replace(
  {{ text }},
  '&lt;', '<'), '&gt;', '>'), '&quot;', '"'), '&#39;', "'"), '&nbsp;', ' '),
  '&mdash;', '—'), '&ndash;', '–'), '&amp;', '&')
{%- endmacro %}
