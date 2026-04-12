INSERT INTO source (name, type, base_url, is_active, fetch_interval_sec, config)
VALUES (
    'РИА Новости (Telegram)',
    'telegram',
    'https://t.me/rian_ru',
    true,
    300,
    '{
        "channels": ["rian_ru"],
        "limit": 50,
        "min_id": 0,
        "media_text": true
    }'::jsonb
)
ON CONFLICT (name) DO NOTHING;
