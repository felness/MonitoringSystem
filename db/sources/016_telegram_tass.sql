INSERT INTO source (name, type, base_url, is_active, fetch_interval_sec, config)
VALUES (
    'ТАСС (Telegram)',
    'telegram',
    'https://t.me/tass_agency',
    true,
    300,
    '{
        "channels": ["tass_agency"],
        "limit": 50,
        "min_id": 0,
        "media_text": true
    }'::jsonb
)
ON CONFLICT (name) DO NOTHING;
