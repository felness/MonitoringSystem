INSERT INTO source (name, type, base_url, is_active, fetch_interval_sec, config)
VALUES (
    'Интерфакс',
    'html',
    'https://www.interfax.ru',
    true,
    300,
    '{
        "urls": ["https://www.interfax.ru/business/"],
        "item_sel": "div.timeline__group",
        "link_sel": "a",
        "title_sel": "h1",
        "text_sel": "article",
        "date_sel": "time[datetime]",
        "date_attr": "datetime",
        "lang": "ru"
    }'::jsonb
)
ON CONFLICT (name) DO UPDATE SET
    is_active = EXCLUDED.is_active,
    type = EXCLUDED.type,
    config = EXCLUDED.config;
