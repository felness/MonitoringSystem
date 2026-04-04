INSERT INTO source (name, type, base_url, is_active, fetch_interval_sec, config)
VALUES (
    'Известия',
    'rss',
    'https://iz.ru',
    true,
    600,
    '{
        "urls": ["https://iz.ru/rss/"],
        "follow_links": false,
        "lang": "ru"
    }'::jsonb
)
ON CONFLICT (name) DO UPDATE SET
    is_active = EXCLUDED.is_active,
    type = EXCLUDED.type,
    config = EXCLUDED.config;
