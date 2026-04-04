INSERT INTO source (name, type, base_url, is_active, fetch_interval_sec, config)
VALUES (
    'Frank Media (Telegram)',
    'telegram',
    'https://t.me/frank_media',
    true,
    600,
    '{
        "channels": ["frank_media"],
        "limit": 50,
        "min_id": 0,
        "media_text": true
    }'::jsonb
)
ON CONFLICT (name) DO NOTHING;
