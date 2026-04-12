INSERT INTO source (name, type, base_url, is_active, fetch_interval_sec, config)
VALUES (
    'Деловой Петербург (Telegram)',
    'telegram',
    'https://t.me/dp_ru',
    true,
    600,
    '{
        "channels": ["dp_ru"],
        "limit": 50,
        "min_id": 0,
        "media_text": true
    }'::jsonb
)
ON CONFLICT (name) DO NOTHING;
