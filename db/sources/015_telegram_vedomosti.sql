INSERT INTO source (name, type, base_url, is_active, fetch_interval_sec, config)
VALUES (
    'Ведомости (Telegram)',
    'telegram',
    'https://t.me/vedomosti',
    true,
    300,
    '{
        "channels": ["vedomosti"],
        "limit": 50,
        "min_id": 0,
        "media_text": true
    }'::jsonb
)
ON CONFLICT (name) DO NOTHING;
