INSERT INTO source (name, type, base_url, is_active, fetch_interval_sec, config)
VALUES (
    'Фонтанка',
    'html',
    'https://www.fontanka.ru',
    true,
    600,
    '{
        "urls": ["https://www.fontanka.ru/business/"],
        "item_sel": "a[title][href*=\"fontanka.ru/20\"]",
        "title_sel": "h1",
        "text_sel": "#articleBody",
        "date_sel": "time[datetime]",
        "date_attr": "datetime",
        "lang": "ru"
    }'::jsonb
)
ON CONFLICT (name) DO UPDATE SET
    is_active = EXCLUDED.is_active,
    type = EXCLUDED.type,
    config = EXCLUDED.config;
