INSERT INTO source (name, type, base_url, is_active, fetch_interval_sec, config)
VALUES (
    'Коммерсантъ',
    'html',
    'https://www.kommersant.ru',
    true,
    600,
    '{
        "urls": ["https://www.kommersant.ru/section/economics"],
        "item_sel": "article.uho",
        "link_sel": "a.uho__link",
        "title_sel": "h1.doc__title",
        "text_sel": "div.doc__body",
        "date_sel": "time",
        "date_attr": "datetime",
        "lang": "ru"
    }'::jsonb
)
ON CONFLICT (name) DO NOTHING;