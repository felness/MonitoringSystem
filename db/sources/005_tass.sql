INSERT INTO source (name, type, base_url, is_active, fetch_interval_sec, config)
VALUES (
    'ТАСС',
    'rss',
    'https://tass.ru',
    true,
    300,
    '{
        "urls": ["https://tass.ru/rss/v2.xml"],
        "category_filter": ["экономик", "бизнес", "финанс"],
        "follow_links": false,
        "lang": "ru"
    }'::jsonb
)
ON CONFLICT (name) DO UPDATE SET
    is_active = EXCLUDED.is_active,
    type = EXCLUDED.type,
    config = EXCLUDED.config;
