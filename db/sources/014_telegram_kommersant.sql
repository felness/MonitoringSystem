INSERT INTO source (name, type, base_url, is_active, fetch_interval_sec, config)
VALUES (
    'Коммерсантъ (Telegram)',
    'telegram',
    'https://t.me/kommersant',
    true,
    300,
    '{
        "channels": ["kommersant"],
        "limit": 50,
        "min_id": 0,
        "media_text": true
    }'::jsonb
)
ON CONFLICT (name) DO NOTHING;
