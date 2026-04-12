INSERT INTO source (name, type, base_url, is_active, fetch_interval_sec, config)
VALUES (
    'Ведомости',
    'rss',
    'https://www.vedomosti.ru',
    true,
    600,
    '{
        "urls": ["https://www.vedomosti.ru/rss/news"],
        "follow_links": false,
        "lang": "ru"
    }'::jsonb
)
ON CONFLICT (name) DO UPDATE SET
    is_active = EXCLUDED.is_active,
    type = EXCLUDED.type,
    config = EXCLUDED.config;
