INSERT INTO source (name, type, base_url, is_active, fetch_interval_sec, config)
VALUES (
    'Хабр',
    'html',
    'https://habr.com',
    true,
    600,
    '{
        "urls": ["https://habr.com/ru/articles/"],
        "item_sel": "article.tm-articles-list__item",
        "link_sel": "a.tm-title__link",
        "title_sel": "a.tm-title__link span",
        "text_sel": "div.article-formatted-body",
        "date_sel": "time",
        "date_attr": "datetime",
        "lang": "ru"
    }'::jsonb
)
ON CONFLICT (name) DO NOTHING;