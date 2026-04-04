INSERT INTO source (name, type, base_url, is_active, fetch_interval_sec, config)
VALUES (
    'Банки.ру (Telegram)',
    'telegram',
    'https://t.me/bankiru',
    true,
    600,
    '{
        "channels": ["bankiru"],
        "limit": 50,
        "min_id": 0,
        "media_text": true
    }'::jsonb
)
ON CONFLICT (name) DO NOTHING;
