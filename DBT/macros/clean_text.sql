{# Undoes HTML escaping, which was applied up to five times (&amp;amp;#39; is an apostrophe), and
   gives every line break the same form. #}
{% macro clean_text(column) %}
    replace(
        replace(
            replace(
                regexp_replace({{ column }}, '&(amp;)+', '&'),
                '&#39;', ''''
            ),
            '&quot;', '"'
        ),
        '\r\n', '\n'
    )
{% endmacro %}
