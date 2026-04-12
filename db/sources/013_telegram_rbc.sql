INSERT INTO source (name, type, base_url, is_active, fetch_interval_sec, config)
VALUES (
    'РБК (Telegram)',
    'telegram',
    'https://t.me/rbc_news',
    true,
    300,
    '{
        "channels": ["rbc_news"],
        "limit": 50,
        "min_id": 0,
        "media_text": true
    }'::jsonb
)
ON CONFLICT (name) DO NOTHING;
